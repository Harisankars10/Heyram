"""
FastAPI Dependencies for Authentication and Authorization
"""

from typing import List
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.core.database import get_db  # Import from database.py
from app.services.auth_service import AuthService
from app.models.user import User, UserRole


from typing import Optional

security = HTTPBearer()
optional_security = HTTPBearer(auto_error=False)


def _load_active_token_user(token: str, db: Session) -> User:
    """Verify JWT signature, revocation status, password change invalidation, and load user."""
    from datetime import datetime, timezone
    from app.core.security import decode_token
    from app.models.user import RevokedToken

    payload = decode_token(token)
    token_data = AuthService.verify_token(token)

    jti = payload.get("jti") if payload else None
    if jti:
        is_revoked = db.query(RevokedToken).filter(RevokedToken.jti == jti).first()
        if is_revoked:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token has been revoked",
                headers={"WWW-Authenticate": "Bearer"},
            )

    user = AuthService.get_user_by_id(db, token_data.user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Invalidate tokens issued before the most recent password change/reset
    if user.last_password_change_at and payload and payload.get("iat"):
        iat_dt = datetime.fromtimestamp(payload["iat"], tz=timezone.utc).replace(tzinfo=None)
        if iat_dt < user.last_password_change_at.replace(microsecond=0):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token invalidated due to password change",
                headers={"WWW-Authenticate": "Bearer"},
            )

    return user


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(optional_security),
    db: Session = Depends(get_db)
) -> User:
    """Extract and verify JWT token, return authenticated user.

    A missing/malformed Authorization header is a 401 (not authenticated),
    not a 403, regardless of the FastAPI version's HTTPBearer default.
    """
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _load_active_token_user(credentials.credentials, db)


async def get_optional_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(optional_security),
    db: Session = Depends(get_db)
) -> Optional[User]:
    """Return authenticated user if valid Bearer token provided, otherwise None for public routes."""
    if not credentials or not credentials.credentials:
        return None
    try:
        return _load_active_token_user(credentials.credentials, db)
    except HTTPException:
        return None


async def get_current_active_user(
    current_user: User = Depends(get_current_user)
) -> User:
    """Verify user account is active."""
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user account"
        )
    return current_user


async def get_current_verified_user(
    current_user: User = Depends(get_current_active_user)
) -> User:
    """Verify user email is verified."""
    if not current_user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email verification required"
        )
    return current_user


class RoleChecker:
    """Role-based access control dependency."""
    
    def __init__(self, allowed_roles: List[UserRole]):
        self.allowed_roles = allowed_roles
    
    async def __call__(
        self,
        current_user: User = Depends(get_current_active_user)
    ) -> User:
        if current_user.role not in self.allowed_roles:
            roles_str = ", ".join([role.value for role in self.allowed_roles])
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required roles: {roles_str}"
            )
        return current_user


# Pre-configured role checkers
require_seller = RoleChecker([UserRole.SELLER])
require_buyer = RoleChecker([UserRole.BUYER])
require_admin = RoleChecker([UserRole.ADMIN])
require_seller_or_buyer = RoleChecker([UserRole.SELLER, UserRole.BUYER])
require_any_role = RoleChecker([UserRole.SELLER, UserRole.BUYER, UserRole.ADMIN])
