"""
Security Module - Authentication and Authorization

This module handles:
- Password hashing and verification using bcrypt
- JWT token creation and verification
- Security utilities
"""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any
from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings


def utc_now() -> datetime:
    """Return current UTC timestamp (naive UTC for cross-dialect SQLite/PostgreSQL consistency)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


# Use low cost factor in automated tests so bcrypt stays fast while preserving real hashing
_bcrypt_rounds = 4 if settings.APP_ENV == "testing" else getattr(settings, "BCRYPT_ROUNDS", 12)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=_bcrypt_rounds)


def hash_password(password: str) -> str:
    """
    Hash a plain text password using bcrypt.
    
    Bcrypt automatically:
    - Generates a unique salt for each password
    - Applies multiple rounds of hashing (default: 12)
    - Makes rainbow table attacks ineffective
    
    Args:
        password: Plain text password
        
    Returns:
        str: Hashed password string
        
    Example:
        >>> hashed = hash_password("mypassword123")
        >>> print(hashed)
        $2b$12$KIXxKj8YZ9Z0Z... (60 chars)
    """
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify a plain text password against a hashed password.
    
    Args:
        plain_password: The password to check
        hashed_password: The hashed password from database
        
    Returns:
        bool: True if password matches, False otherwise
        
    Example:
        >>> hashed = hash_password("mypassword123")
        >>> verify_password("mypassword123", hashed)
        True
        >>> verify_password("wrongpassword", hashed)
        False
    """
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(
    data: Dict[str, Any],
    expires_delta: Optional[timedelta] = None
) -> str:
    """
    Create a JWT access token.
    
    JWT (JSON Web Token) contains:
    - Header: Algorithm and token type
    - Payload: User data (sub, email, role, exp)
    - Signature: Ensures token hasn't been tampered with
    
    Args:
        data: Dictionary containing user information (user_id, email, role)
        expires_delta: Optional custom expiration time
        
    Returns:
        str: Encoded JWT token
        
    Example:
        >>> token = create_access_token(
        ...     data={"sub": "123", "email": "user@example.com", "role": "SELLER"}
        ... )
        >>> print(token)
        eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
    """
    to_encode = data.copy()
    now_utc = datetime.now(timezone.utc)
    
    if expires_delta:
        expire = now_utc + expires_delta
    else:
        expire = now_utc + timedelta(
            minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES
        )
    
    to_encode.update({
        "exp": expire,
        "iat": now_utc,
        "jti": str(uuid.uuid4())
    })
    
    # Encode and sign the token
    encoded_jwt = jwt.encode(
        to_encode,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM
    )
    
    return encoded_jwt


def create_refresh_token(data: Dict[str, Any]) -> str:
    """
    Create a JWT refresh token with longer expiration.
    
    Refresh tokens are used to get new access tokens without
    requiring the user to log in again.
    
    Args:
        data: Dictionary containing user information
        
    Returns:
        str: Encoded JWT refresh token
    """
    expires_delta = timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)
    return create_access_token(data, expires_delta)


def decode_token(token: str) -> Optional[Dict[str, Any]]:
    """
    Decode and verify a JWT token.
    
    This function:
    1. Verifies the token signature
    2. Checks if token has expired
    3. Returns the payload if valid
    
    Args:
        token: JWT token string
        
    Returns:
        Dict containing token payload if valid, None otherwise
        
    Example:
        >>> token = create_access_token({"sub": "123", "role": "BUYER"})
        >>> payload = decode_token(token)
        >>> print(payload["sub"])
        123
        >>> print(payload["role"])
        BUYER
    """
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM]
        )
        return payload
    except JWTError:
        # Token is invalid, expired, or tampered with
        return None


def get_user_id_from_token(token: str) -> Optional[str]:
    """
    Extract user ID from JWT token.
    
    Args:
        token: JWT token string
        
    Returns:
        str: User ID if token is valid, None otherwise
    """
    payload = decode_token(token)
    if payload:
        return payload.get("sub")
    return None


def get_user_role_from_token(token: str) -> Optional[str]:
    """
    Extract user role from JWT token.
    
    Args:
        token: JWT token string
        
    Returns:
        str: User role (SELLER/BUYER/ADMIN) if token is valid, None otherwise
    """
    payload = decode_token(token)
    if payload:
        return payload.get("role")
    return None
