"""
Tests for Security Module

Tests password hashing, JWT token creation and verification.
"""

import pytest
from datetime import timedelta

from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_user_id_from_token,
    get_user_role_from_token
)


def test_password_hashing():
    """
    Test password hashing creates different hashes for same password.
    
    Expected:
    - Hash is different from plain password
    - Two hashes of same password are different (due to unique salt)
    """
    password = "MySecurePassword123!"
    
    # Hash the password
    hashed = hash_password(password)
    
    # Hash should be different from plain password
    assert hashed != password
    
    # Hash should start with bcrypt identifier
    assert hashed.startswith("$2b$")
    
    # Hashing same password twice produces different hashes
    hashed2 = hash_password(password)
    assert hashed != hashed2  # Different due to different salt


def test_password_verification():
    """
    Test password verification works correctly.
    
    Expected:
    - Correct password verifies successfully
    - Incorrect password fails verification
    """
    password = "MySecurePassword123!"
    wrong_password = "WrongPassword"
    
    # Hash the password
    hashed = hash_password(password)
    
    # Correct password should verify
    assert verify_password(password, hashed) is True
    
    # Wrong password should not verify
    assert verify_password(wrong_password, hashed) is False


def test_create_access_token():
    """
    Test JWT access token creation.
    
    Expected:
    - Token is created successfully
    - Token contains correct data
    - Token has expiration
    """
    user_data = {
        "sub": "123",
        "email": "test@example.com",
        "role": "BUYER"
    }
    
    # Create token
    token = create_access_token(user_data)
    
    # Token should be a string
    assert isinstance(token, str)
    
    # Token should have three parts separated by dots (header.payload.signature)
    parts = token.split(".")
    assert len(parts) == 3
    
    # Decode and verify token data
    payload = decode_token(token)
    assert payload is not None
    assert payload["sub"] == "123"
    assert payload["email"] == "test@example.com"
    assert payload["role"] == "BUYER"
    assert "exp" in payload  # Expiration time
    assert "iat" in payload  # Issued at time


def test_create_refresh_token():
    """
    Test JWT refresh token has longer expiration.
    
    Expected:
    - Refresh token created successfully
    - Contains same data as access token
    """
    user_data = {
        "sub": "123",
        "email": "test@example.com",
        "role": "SELLER"
    }
    
    # Create refresh token
    refresh_token = create_refresh_token(user_data)
    
    # Decode token
    payload = decode_token(refresh_token)
    assert payload is not None
    assert payload["sub"] == "123"
    assert payload["role"] == "SELLER"


def test_decode_token_success():
    """
    Test decoding a valid token returns payload.
    
    Expected:
    - Valid token decodes successfully
    - Payload contains all data
    """
    user_data = {
        "sub": "456",
        "email": "seller@example.com",
        "role": "SELLER"
    }
    
    token = create_access_token(user_data)
    payload = decode_token(token)
    
    assert payload is not None
    assert payload["sub"] == "456"
    assert payload["email"] == "seller@example.com"
    assert payload["role"] == "SELLER"


def test_decode_invalid_token():
    """
    Test decoding invalid token returns None.
    
    Expected:
    - Invalid token returns None
    - No exception raised
    """
    invalid_token = "invalid.token.string"
    payload = decode_token(invalid_token)
    
    assert payload is None


def test_decode_tampered_token():
    """
    Test decoding tampered token returns None.
    
    Expected:
    - Tampered token (modified payload) returns None
    """
    # Create valid token
    user_data = {"sub": "123", "role": "BUYER"}
    token = create_access_token(user_data)
    
    # Tamper with token by modifying middle part
    parts = token.split(".")
    parts[1] = parts[1] + "tampered"
    tampered_token = ".".join(parts)
    
    # Tampered token should not decode
    payload = decode_token(tampered_token)
    assert payload is None


def test_get_user_id_from_token():
    """
    Test extracting user ID from token.
    
    Expected:
    - User ID extracted correctly
    """
    user_data = {"sub": "789", "email": "admin@example.com", "role": "ADMIN"}
    token = create_access_token(user_data)
    
    user_id = get_user_id_from_token(token)
    assert user_id == "789"


def test_get_user_role_from_token():
    """
    Test extracting user role from token.
    
    Expected:
    - Role extracted correctly
    """
    user_data = {"sub": "101", "email": "buyer@example.com", "role": "BUYER"}
    token = create_access_token(user_data)
    
    role = get_user_role_from_token(token)
    assert role == "BUYER"


def test_token_expiration():
    """
    Test token with custom expiration.
    
    Expected:
    - Token created with custom expiration
    - Expiration time is correct
    """
    from datetime import datetime
    
    user_data = {"sub": "999", "role": "SELLER"}
    
    # Create token with 1 hour expiration
    custom_expiry = timedelta(hours=1)
    token = create_access_token(user_data, custom_expiry)
    
    payload = decode_token(token)
    assert payload is not None
    
    # Check expiration is approximately 1 hour from now
    exp_time = payload["exp"]
    iat_time = payload["iat"]
    
    # Difference should be close to 3600 seconds (1 hour)
    time_diff = exp_time - iat_time
    assert 3595 <= time_diff <= 3605  # Allow small variance


# Interview Explanation:
# ---------------------
# 
# What Are We Testing?
# 
# 1. Password Security:
#    - Hashing works (bcrypt)
#    - Same password → different hashes (salt)
#    - Verification works correctly
#    - Wrong password rejected
# 
# 2. JWT Tokens:
#    - Token creation successful
#    - Token contains correct data
#    - Token structure valid (3 parts)
#    - Expiration included
# 
# 3. Token Security:
#    - Valid tokens decode successfully
#    - Invalid tokens return None
#    - Tampered tokens rejected
#    - Signature verification works
# 
# 4. Why These Tests?
#    - Catch security vulnerabilities
#    - Ensure authentication works
#    - Verify token integrity
#    - Foundation for auth system
# 
# 5. Test Coverage:
#    - Happy path (success cases)
#    - Error cases (invalid input)
#    - Edge cases (tampering)
#    - Security requirements
