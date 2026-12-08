"""
User Schemas

Pydantic models for user and profile operations.
"""

from pydantic import BaseModel, EmailStr, Field, validator
from typing import Optional
from datetime import datetime
from decimal import Decimal

from app.models.user import UserRole
from app.models.seller import VerificationStatus


# ==================== BASE USER SCHEMAS ====================

class UserBase(BaseModel):
    """Base user schema with common fields."""
    email: EmailStr
    
    class Config:
        from_attributes = True


class UserCreate(BaseModel):
    """
    Internal schema for creating user in database.
    Used by service layer, not directly by API.
    """
    email: EmailStr
    password_hash: str
    role: UserRole
    
    class Config:
        from_attributes = True


class UserUpdate(BaseModel):
    """
    Update user account information.
    
    Optional fields - only provided fields will be updated.
    """
    email: Optional[EmailStr] = None
    is_active: Optional[bool] = None
    is_verified: Optional[bool] = None
    
    class Config:
        from_attributes = True


class UserInDB(BaseModel):
    """
    User as stored in database.
    
    Internal use only - includes password_hash.
    NEVER expose this schema in API responses.
    """
    id: int
    email: str
    password_hash: str
    role: UserRole
    is_active: bool
    is_verified: bool
    created_at: datetime
    updated_at: datetime
    last_login_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True


# ==================== SELLER PROFILE SCHEMAS ====================

class SellerProfileBase(BaseModel):
    """Base seller profile fields."""
    full_name: str = Field(..., min_length=2, max_length=255)
    phone: str = Field(..., min_length=10, max_length=20)
    city: str = Field(..., min_length=2, max_length=100)
    state: str = Field(..., min_length=2, max_length=100)
    address: Optional[str] = Field(None, max_length=500)
    pincode: Optional[str] = Field(None, min_length=6, max_length=10)
    
    @validator('phone')
    def phone_format(cls, v):
        """Validate phone number format."""
        cleaned = v.replace('-', '').replace(' ', '').replace('(', '').replace(')', '')
        if not cleaned.isdigit():
            raise ValueError('Phone number must contain only digits')
        if len(cleaned) < 10:
            raise ValueError('Phone number must be at least 10 digits')
        return cleaned
    
    @validator('pincode')
    def pincode_format(cls, v):
        """Validate pincode format (digits only)."""
        if v is not None:
            cleaned = v.replace(' ', '')
            if not cleaned.isdigit():
                raise ValueError('Pincode must contain only digits')
            if len(cleaned) != 6:
                raise ValueError('Pincode must be 6 digits')
            return cleaned
        return v
    
    class Config:
        from_attributes = True


class SellerProfileCreate(SellerProfileBase):
    """Create seller profile (internal use)."""
    user_id: int


class SellerProfileUpdate(BaseModel):
    """Update seller profile."""
    full_name: Optional[str] = Field(None, min_length=2, max_length=255)
    phone: Optional[str] = Field(None, min_length=10, max_length=20)
    city: Optional[str] = Field(None, min_length=2, max_length=100)
    state: Optional[str] = Field(None, min_length=2, max_length=100)
    address: Optional[str] = Field(None, max_length=500)
    pincode: Optional[str] = Field(None, min_length=6, max_length=10)
    
    @validator('phone')
    def phone_format(cls, v):
        """Validate phone number format."""
        if v is not None:
            cleaned = v.replace('-', '').replace(' ', '').replace('(', '').replace(')', '')
            if not cleaned.isdigit():
                raise ValueError('Phone number must contain only digits')
            if len(cleaned) < 10:
                raise ValueError('Phone number must be at least 10 digits')
            return cleaned
        return v
    
    @validator('pincode')
    def pincode_format(cls, v):
        """Validate pincode format."""
        if v is not None:
            cleaned = v.replace(' ', '')
            if not cleaned.isdigit():
                raise ValueError('Pincode must contain only digits')
            if len(cleaned) != 6:
                raise ValueError('Pincode must be 6 digits')
            return cleaned
        return v
    
    class Config:
        from_attributes = True


class SellerProfileResponse(SellerProfileBase):
    """
    Seller profile response.
    
    IMPORTANT: This is PRIVATE information.
    Only return to the seller themselves or admin.
    NEVER expose in public vehicle listings.
    """
    id: int
    user_id: int
    verification_status: VerificationStatus
    verified_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "id": 1,
                "user_id": 1,
                "full_name": "John Doe",
                "phone": "9876543210",
                "city": "Mumbai",
                "state": "Maharashtra",
                "address": "123 Main St, Andheri",
                "pincode": "400058",
                "verification_status": "PENDING",
                "verified_at": None,
                "created_at": "2024-01-01T00:00:00",
                "updated_at": "2024-01-01T00:00:00"
            }
        }


class SellerPublicInfo(BaseModel):
    """
    Public seller information for vehicle listings.
    
    DOES NOT include phone, email, or other contact info.
    Contact info only unlocked after buyer pays subscription.
    """
    id: int
    full_name: str
    city: str
    state: str
    verification_status: VerificationStatus
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "id": 1,
                "full_name": "John Doe",
                "city": "Mumbai",
                "state": "Maharashtra",
                "verification_status": "VERIFIED"
            }
        }


class SellerContactInfo(BaseModel):
    """
    Seller contact information.
    
    ONLY returned after buyer unlocks contact.
    Requires active subscription with available contacts.
    """
    full_name: str
    phone: str
    city: str
    state: str
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "full_name": "John Doe",
                "phone": "9876543210",
                "city": "Mumbai",
                "state": "Maharashtra"
            }
        }


# ==================== BUYER PROFILE SCHEMAS ====================

class BuyerProfileBase(BaseModel):
    """Base buyer profile fields."""
    full_name: str = Field(..., min_length=2, max_length=255)
    phone: Optional[str] = Field(None, min_length=10, max_length=20)
    preferred_brands: Optional[str] = Field(None, max_length=500)
    budget_min: Optional[Decimal] = Field(None, ge=0, le=100000000)
    budget_max: Optional[Decimal] = Field(None, ge=0, le=100000000)
    preferred_fuel_type: Optional[str] = Field(None, max_length=50)
    
    @validator('phone')
    def phone_format(cls, v):
        """Validate phone number format."""
        if v is not None:
            cleaned = v.replace('-', '').replace(' ', '').replace('(', '').replace(')', '')
            if not cleaned.isdigit():
                raise ValueError('Phone number must contain only digits')
            if len(cleaned) < 10:
                raise ValueError('Phone number must be at least 10 digits')
            return cleaned
        return v
    
    @validator('budget_max')
    def budget_max_greater_than_min(cls, v, values):
        """Validate budget_max > budget_min."""
        if v is not None and 'budget_min' in values and values['budget_min'] is not None:
            if v <= values['budget_min']:
                raise ValueError('budget_max must be greater than budget_min')
        return v
    
    class Config:
        from_attributes = True


class BuyerProfileCreate(BuyerProfileBase):
    """Create buyer profile (internal use)."""
    user_id: int


class BuyerProfileUpdate(BaseModel):
    """Update buyer profile."""
    full_name: Optional[str] = Field(None, min_length=2, max_length=255)
    phone: Optional[str] = Field(None, min_length=10, max_length=20)
    preferred_brands: Optional[str] = Field(None, max_length=500)
    budget_min: Optional[Decimal] = Field(None, ge=0, le=100000000)
    budget_max: Optional[Decimal] = Field(None, ge=0, le=100000000)
    preferred_fuel_type: Optional[str] = Field(None, max_length=50)
    
    @validator('phone')
    def phone_format(cls, v):
        """Validate phone number format."""
        if v is not None:
            cleaned = v.replace('-', '').replace(' ', '').replace('(', '').replace(')', '')
            if not cleaned.isdigit():
                raise ValueError('Phone number must contain only digits')
            if len(cleaned) < 10:
                raise ValueError('Phone number must be at least 10 digits')
            return cleaned
        return v
    
    @validator('budget_max')
    def budget_max_greater_than_min(cls, v, values):
        """Validate budget_max > budget_min."""
        if v is not None and 'budget_min' in values and values['budget_min'] is not None:
            if v <= values['budget_min']:
                raise ValueError('budget_max must be greater than budget_min')
        return v
    
    class Config:
        from_attributes = True


class BuyerProfileResponse(BuyerProfileBase):
    """Buyer profile response."""
    id: int
    user_id: int
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "id": 1,
                "user_id": 2,
                "full_name": "Jane Smith",
                "phone": "9876543210",
                "preferred_brands": "Toyota, Honda, Maruti",
                "budget_min": 300000,
                "budget_max": 600000,
                "preferred_fuel_type": "PETROL",
                "created_at": "2024-01-01T00:00:00",
                "updated_at": "2024-01-01T00:00:00"
            }
        }


# ==================== COMBINED USER WITH PROFILE ====================

class UserWithProfile(BaseModel):
    """
    User with associated profile.
    
    Used for complete user information responses.
    Profile type depends on user role (seller or buyer).
    """
    id: int
    email: str
    role: UserRole
    is_active: bool
    is_verified: bool
    created_at: datetime
    last_login_at: Optional[datetime] = None
    
    # Profile data (seller or buyer)
    profile: Optional[SellerProfileResponse | BuyerProfileResponse] = None
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "id": 1,
                "email": "seller@example.com",
                "role": "SELLER",
                "is_active": True,
                "is_verified": False,
                "created_at": "2024-01-01T00:00:00",
                "last_login_at": None,
                "profile": {
                    "id": 1,
                    "user_id": 1,
                    "full_name": "John Doe",
                    "phone": "9876543210",
                    "city": "Mumbai",
                    "state": "Maharashtra",
                    "verification_status": "PENDING"
                }
            }
        }


# Interview Explanation:
# ---------------------
# 
# 1. Why separate Create, Update, and Response schemas?
#    - Create: Fields required when creating
#    - Update: All fields optional (partial updates)
#    - Response: What client receives (includes IDs, timestamps)
#    - Clear separation of concerns
# 
# 2. UserInDB vs UserResponse:
#    - UserInDB: Includes password_hash (internal only)
#    - UserResponse: No password_hash (safe for API)
#    - Security: Never expose password_hash
# 
# 3. SellerPublicInfo vs SellerProfileResponse:
#    - Public: Safe for vehicle listings (no contact info)
#    - Full: Private (only for seller/admin)
#    - Critical security distinction
# 
# 4. SellerContactInfo:
#    - Returned ONLY after buyer unlocks
#    - Requires subscription check
#    - Business logic enforcement at schema level
# 
# 5. Phone number validation:
#    - Remove formatting characters
#    - Digits only check
#    - Minimum 10 digits
#    - Stored without formatting
# 
# 6. Budget validation:
#    - Non-negative (ge=0)
#    - Max must be greater than min
#    - Reasonable upper limit (100M)
#    - Prevents invalid searches
# 
# 7. Optional vs Required fields:
#    - Required: Essential for functionality
#    - Optional: Nice-to-have or updatable later
#    - Update schemas: All optional (partial updates)
# 
# 8. from_attributes = True:
#    - Allows creation from ORM models
#    - Pydantic can read SQLAlchemy objects
#    - Automatic conversion
# 
# 9. Field(...) vs Field(None):
#    - ...: Required field
#    - None: Optional field (default value)
#    - Clear intent in code
# 
# 10. Decimal vs float for money:
#     - Decimal: Exact precision
#     - float: Rounding errors
#     - Financial data must use Decimal
# 
# 11. UserWithProfile schema:
#     - Combines user and profile data
#     - Type hint: SellerProfileResponse | BuyerProfileResponse
#     - Python 3.10+ union syntax
#     - Single response for complete user data
# 
# 12. Why validators at schema level?
#     - Early validation (before service layer)
#     - User-friendly error messages
#     - FastAPI automatic validation
#     - Reduces service layer complexity
