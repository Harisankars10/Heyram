"""
Schemas Package

Pydantic models for request/response validation.
"""

from app.schemas.auth import (
    UserRegister,
    UserLogin,
    Token,
    TokenData,
    UserResponse,
    LoginResponse,
    PasswordResetRequest,
    PasswordResetConfirm,
    PasswordChange,
    TokenRefresh,
)

from app.schemas.user import (
    UserBase,
    UserCreate,
    UserUpdate,
    UserInDB,
    SellerProfileBase,
    SellerProfileCreate,
    SellerProfileUpdate,
    SellerProfileResponse,
    SellerPublicInfo,
    SellerContactInfo,
    BuyerProfileBase,
    BuyerProfileCreate,
    BuyerProfileUpdate,
    BuyerProfileResponse,
    UserWithProfile,
)

__all__ = [
    # Auth schemas
    "UserRegister",
    "UserLogin",
    "Token",
    "TokenData",
    "UserResponse",
    "LoginResponse",
    "PasswordResetRequest",
    "PasswordResetConfirm",
    "PasswordChange",
    "TokenRefresh",
    # User schemas
    "UserBase",
    "UserCreate",
    "UserUpdate",
    "UserInDB",
    "SellerProfileBase",
    "SellerProfileCreate",
    "SellerProfileUpdate",
    "SellerProfileResponse",
    "SellerPublicInfo",
    "SellerContactInfo",
    "BuyerProfileBase",
    "BuyerProfileCreate",
    "BuyerProfileUpdate",
    "BuyerProfileResponse",
    "UserWithProfile",
]
