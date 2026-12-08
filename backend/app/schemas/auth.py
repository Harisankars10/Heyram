"""
Authentication Schemas

Pydantic models for authentication requests and responses.
"""

from pydantic import BaseModel, EmailStr, Field, validator
from typing import Optional
from datetime import datetime

from app.models.user import UserRole


# ==================== REGISTRATION ====================

class UserRegister(BaseModel):
    """
    User registration request.
    
    Used for POST /api/v1/auth/register
    
    Fields:
    - email: Valid email address
    - password: Min 8 characters, 1 uppercase, 1 lowercase, 1 number
    - role: BUYER or SELLER
    - full_name: User's full name (stored in profile, not user table)
    - phone: Phone number (stored in profile, not user table)
    """
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=100)
    role: UserRole
    full_name: str = Field(..., min_length=2, max_length=255)
    phone: str = Field(..., min_length=10, max_length=20)
    
    # Optional seller-specific fields
    city: Optional[str] = Field(None, max_length=100)
    state: Optional[str] = Field(None, max_length=100)
    
    # Optional buyer-specific fields
    budget_min: Optional[float] = Field(None, ge=0)
    budget_max: Optional[float] = Field(None, ge=0)
    
    @validator('password')
    def password_strength(cls, v):
        """
        Validate password strength.
        
        Requirements:
        - At least 8 characters
        - At least 1 uppercase letter
        - At least 1 lowercase letter
        - At least 1 digit
        """
        if len(v) < 8:
            raise ValueError('Password must be at least 8 characters long')
        if not any(c.isupper() for c in v):
            raise ValueError('Password must contain at least one uppercase letter')
        if not any(c.islower() for c in v):
            raise ValueError('Password must contain at least one lowercase letter')
        if not any(c.isdigit() for c in v):
            raise ValueError('Password must contain at least one digit')
        return v
    
    @validator('budget_max')
    def budget_max_greater_than_min(cls, v, values):
        """Validate budget_max > budget_min."""
        if v is not None and 'budget_min' in values and values['budget_min'] is not None:
            if v <= values['budget_min']:
                raise ValueError('budget_max must be greater than budget_min')
        return v
    
    @validator('phone')
    def phone_format(cls, v):
        """Validate phone number format (digits only, 10-20 chars)."""
        # Remove common separators
        cleaned = v.replace('-', '').replace(' ', '').replace('(', '').replace(')', '')
        if not cleaned.isdigit():
            raise ValueError('Phone number must contain only digits')
        if len(cleaned) < 10 or len(cleaned) > 20:
            raise ValueError('Phone number must be 10-20 digits')
        return cleaned
    
    class Config:
        json_schema_extra = {
            "example": {
                "email": "seller@example.com",
                "password": "SecurePass123",
                "role": "SELLER",
                "full_name": "John Doe",
                "phone": "9876543210",
                "city": "Mumbai",
                "state": "Maharashtra"
            }
        }


# ==================== LOGIN ====================

class UserLogin(BaseModel):
    """
    User login request.
    
    Used for POST /api/v1/auth/login
    
    Fields:
    - email: User's email
    - password: User's password
    """
    email: EmailStr
    password: str
    
    class Config:
        json_schema_extra = {
            "example": {
                "email": "user@example.com",
                "password": "SecurePass123"
            }
        }


# ==================== TOKEN ====================

class Token(BaseModel):
    """
    JWT token response.
    
    Returned after successful login or token refresh.
    
    Fields:
    - access_token: JWT access token
    - refresh_token: JWT refresh token (optional, for future use)
    - token_type: Always "bearer"
    - expires_in: Seconds until token expires
    """
    access_token: str
    refresh_token: Optional[str] = None
    token_type: str = "bearer"
    expires_in: int  # Seconds
    
    class Config:
        json_schema_extra = {
            "example": {
                "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
                "token_type": "bearer",
                "expires_in": 3600
            }
        }


class TokenData(BaseModel):
    """
    Data extracted from JWT token.
    
    Used internally for token validation.
    
    Fields:
    - user_id: User's database ID
    - email: User's email
    - role: User's role
    """
    user_id: int
    email: str
    role: UserRole


# ==================== USER RESPONSE ====================

class UserResponse(BaseModel):
    """
    User information response.
    
    Returned after registration, login, or GET /me.
    Never includes password_hash.
    
    Fields:
    - id: User ID
    - email: User's email
    - role: User's role
    - is_active: Account active status
    - is_verified: Account verification status
    - created_at: Account creation timestamp
    - profile: User profile data (seller or buyer)
    """
    id: int
    email: str
    role: UserRole
    is_active: bool
    is_verified: bool
    created_at: datetime
    
    # Profile information
    profile: Optional[dict] = None
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "id": 1,
                "email": "user@example.com",
                "role": "SELLER",
                "is_active": True,
                "is_verified": False,
                "created_at": "2024-01-01T00:00:00",
                "profile": {
                    "full_name": "John Doe",
                    "phone": "9876543210",
                    "city": "Mumbai",
                    "state": "Maharashtra"
                }
            }
        }


class LoginResponse(BaseModel):
    """
    Login success response.
    
    Returned after successful login.
    Includes both token and user information.
    """
    token: Token
    user: UserResponse
    
    class Config:
        json_schema_extra = {
            "example": {
                "token": {
                    "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
                    "token_type": "bearer",
                    "expires_in": 3600
                },
                "user": {
                    "id": 1,
                    "email": "user@example.com",
                    "role": "SELLER",
                    "is_active": True,
                    "is_verified": False,
                    "created_at": "2024-01-01T00:00:00"
                }
            }
        }


# ==================== PASSWORD RESET ====================

class PasswordResetRequest(BaseModel):
    """
    Request password reset.
    
    Used for POST /api/v1/auth/forgot-password
    
    Sends reset token to user's email.
    """
    email: EmailStr
    
    class Config:
        json_schema_extra = {
            "example": {
                "email": "user@example.com"
            }
        }


class PasswordResetConfirm(BaseModel):
    """
    Confirm password reset with token.
    
    Used for POST /api/v1/auth/reset-password
    
    Fields:
    - token: Reset token from email
    - new_password: New password (must meet strength requirements)
    """
    token: str
    new_password: str = Field(..., min_length=8, max_length=100)
    
    @validator('new_password')
    def password_strength(cls, v):
        """Validate new password strength (same as registration)."""
        if len(v) < 8:
            raise ValueError('Password must be at least 8 characters long')
        if not any(c.isupper() for c in v):
            raise ValueError('Password must contain at least one uppercase letter')
        if not any(c.islower() for c in v):
            raise ValueError('Password must contain at least one lowercase letter')
        if not any(c.isdigit() for c in v):
            raise ValueError('Password must contain at least one digit')
        return v
    
    class Config:
        json_schema_extra = {
            "example": {
                "token": "reset_token_from_email",
                "new_password": "NewSecurePass123"
            }
        }


class PasswordChange(BaseModel):
    """
    Change password (authenticated user).
    
    Used for POST /api/v1/auth/change-password
    
    Fields:
    - current_password: User's current password
    - new_password: New password (must meet strength requirements)
    """
    current_password: str
    new_password: str = Field(..., min_length=8, max_length=100)
    
    @validator('new_password')
    def password_strength(cls, v):
        """Validate new password strength."""
        if len(v) < 8:
            raise ValueError('Password must be at least 8 characters long')
        if not any(c.isupper() for c in v):
            raise ValueError('Password must contain at least one uppercase letter')
        if not any(c.islower() for c in v):
            raise ValueError('Password must contain at least one lowercase letter')
        if not any(c.isdigit() for c in v):
            raise ValueError('Password must contain at least one digit')
        return v
    
    @validator('new_password')
    def passwords_different(cls, v, values):
        """Ensure new password is different from current."""
        if 'current_password' in values and v == values['current_password']:
            raise ValueError('New password must be different from current password')
        return v
    
    class Config:
        json_schema_extra = {
            "example": {
                "current_password": "OldPass123",
                "new_password": "NewSecurePass123"
            }
        }


# ==================== REFRESH TOKEN ====================

class TokenRefresh(BaseModel):
    """
    Refresh token request.
    
    Used for POST /api/v1/auth/refresh
    
    Fields:
    - refresh_token: Valid refresh token
    """
    refresh_token: str
    
    class Config:
        json_schema_extra = {
            "example": {
                "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
            }
        }


# Interview Explanation:
# ---------------------
# 
# 1. Why separate UserRegister and UserLogin schemas?
#    - Different fields required
#    - Registration needs profile data (name, phone)
#    - Login only needs email/password
#    - Clear API contracts
# 
# 2. Password validation:
#    - Min 8 characters
#    - 1 uppercase, 1 lowercase, 1 digit
#    - Prevents weak passwords
#    - Applied at schema level (before database)
# 
# 3. Why EmailStr instead of str?
#    - Automatic email validation
#    - Pydantic built-in type
#    - Prevents invalid emails
#    - Better error messages
# 
# 4. Token response structure:
#    - access_token: Short-lived (1 hour)
#    - refresh_token: Long-lived (optional, for future)
#    - token_type: "bearer" (OAuth 2.0 standard)
#    - expires_in: Client knows when to refresh
# 
# 5. UserResponse never includes password:
#    - Security best practice
#    - Even hashed passwords shouldn't be exposed
#    - Use separate internal models for DB operations
# 
# 6. Why TokenData schema?
#    - Internal use only (not API response)
#    - Extracted from JWT payload
#    - Used in dependencies for auth checks
#    - Type-safe token data handling
# 
# 7. Password reset flow:
#    - User requests reset (email)
#    - System sends token to email
#    - User submits token + new password
#    - System verifies token and updates password
#    - 2-step process for security
# 
# 8. Validators vs database constraints:
#    - Validators: User-friendly errors (before DB)
#    - Constraints: Data integrity (at DB level)
#    - Both are needed for complete validation
# 
# 9. Why Config.json_schema_extra?
#    - Provides example in Swagger UI
#    - Helps frontend developers
#    - Documents expected format
#    - Makes API self-documenting
# 
# 10. Phone number validation:
#     - Remove formatting (-, spaces, etc.)
#     - Check digits only
#     - Length validation (10-20)
#     - International numbers supported
