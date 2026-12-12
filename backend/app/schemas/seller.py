"""
Seller Schemas

Pydantic models for seller-specific operations.
"""

from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
from decimal import Decimal

from app.models.seller import VerificationStatus


# ==================== SELLER PROFILE OPERATION SCHEMAS ====================

class SellerProfileUpdateRequest(BaseModel):
    """
    Request schema for updating seller profile.
    
    All fields optional - only provided fields will be updated.
    Used by PUT /api/v1/sellers/profile endpoint.
    """
    full_name: Optional[str] = Field(None, min_length=2, max_length=255, description="Seller's full name")
    phone: Optional[str] = Field(None, min_length=10, max_length=20, description="Phone number (digits only)")
    city: Optional[str] = Field(None, min_length=2, max_length=100, description="City")
    state: Optional[str] = Field(None, min_length=2, max_length=100, description="State")
    address: Optional[str] = Field(None, max_length=500, description="Full address")
    pincode: Optional[str] = Field(None, min_length=6, max_length=6, description="6-digit pincode")
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "full_name": "John Doe",
                "phone": "9876543210",
                "city": "Mumbai",
                "state": "Maharashtra",
                "address": "123 Main St, Andheri West",
                "pincode": "400058"
            }
        }


class SellerProfileResponseDetailed(BaseModel):
    """
    Detailed seller profile response.
    
    Returned to seller when viewing their own profile.
    Includes all profile information and verification status.
    """
    id: int
    user_id: int
    full_name: str
    phone: str
    city: str
    state: str
    address: Optional[str] = None
    pincode: Optional[str] = None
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
                "address": "123 Main St, Andheri West",
                "pincode": "400058",
                "verification_status": "VERIFIED",
                "verified_at": "2024-01-15T10:30:00",
                "created_at": "2024-01-01T00:00:00",
                "updated_at": "2024-01-10T15:00:00"
            }
        }


# ==================== SELLER VEHICLE SCHEMAS ====================

class VehicleBasicInfo(BaseModel):
    """
    Basic vehicle information for seller's vehicle list.
    
    Lightweight schema for listing seller's own vehicles.
    """
    id: int
    brand: str
    model: str
    variant: Optional[str] = None
    year: int
    selling_price: Decimal
    listing_status: str
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "id": 1,
                "brand": "Toyota",
                "model": "Innova",
                "variant": "GX 8 STR",
                "year": 2020,
                "selling_price": 1850000,
                "listing_status": "ACTIVE",
                "created_at": "2024-01-01T00:00:00",
                "updated_at": "2024-01-10T00:00:00"
            }
        }


class SellerVehiclesResponse(BaseModel):
    """
    Response containing list of seller's vehicles.
    
    Used by GET /api/v1/sellers/vehicles endpoint.
    """
    total_count: int = Field(..., description="Total number of vehicles")
    vehicles: List[VehicleBasicInfo] = Field(..., description="List of vehicles")
    
    class Config:
        json_schema_extra = {
            "example": {
                "total_count": 2,
                "vehicles": [
                    {
                        "id": 1,
                        "brand": "Toyota",
                        "model": "Innova",
                        "variant": "GX 8 STR",
                        "year": 2020,
                        "selling_price": 1850000,
                        "listing_status": "ACTIVE",
                        "created_at": "2024-01-01T00:00:00",
                        "updated_at": "2024-01-10T00:00:00"
                    },
                    {
                        "id": 2,
                        "brand": "Honda",
                        "model": "City",
                        "variant": "VX CVT",
                        "year": 2021,
                        "selling_price": 1200000,
                        "listing_status": "PENDING_APPROVAL",
                        "created_at": "2024-02-01T00:00:00",
                        "updated_at": "2024-02-01T00:00:00"
                    }
                ]
            }
        }


# ==================== SELLER FINANCIAL SCHEMAS ====================

class SellerFinancialSummary(BaseModel):
    """
    Financial summary for a seller.
    
    Shows total advances paid, total deductions, and current balances
    across all vehicles.
    """
    total_vehicles: int = Field(..., description="Total number of vehicles")
    total_advance_paid: Decimal = Field(..., description="Total advance amount paid across all vehicles")
    total_monthly_charges: Decimal = Field(..., description="Total monthly charges deducted")
    total_current_balance: Decimal = Field(..., description="Sum of current balances across all vehicles")
    active_vehicles: int = Field(..., description="Number of active vehicles")
    expired_vehicles: int = Field(..., description="Number of expired vehicles (balance exhausted)")
    
    class Config:
        json_schema_extra = {
            "example": {
                "total_vehicles": 3,
                "total_advance_paid": 300000.00,
                "total_monthly_charges": 15000.00,
                "total_current_balance": 285000.00,
                "active_vehicles": 2,
                "expired_vehicles": 1
            }
        }


class VehicleFinancialBalance(BaseModel):
    """
    Financial balance details for a specific vehicle.
    
    Shows advance paid, charges deducted, and remaining balance.
    """
    vehicle_id: int
    vehicle_brand: str
    vehicle_model: str
    selling_price: Decimal
    
    # Advance details
    advance_amount: Decimal = Field(..., description="Original advance paid (10-12% of selling price)")
    advance_percentage: int = Field(..., description="Percentage paid as advance")
    advance_paid_at: datetime = Field(..., description="When advance was paid")
    
    # Deductions
    total_monthly_charges: Decimal = Field(..., description="Total monthly charges deducted so far")
    months_charged: int = Field(..., description="Number of months charged")
    
    # Current status
    current_balance: Decimal = Field(..., description="Remaining balance after deductions")
    is_active: bool = Field(..., description="Whether listing is still active")
    expired_at: Optional[datetime] = Field(None, description="When the listing expired (if it did)")
    status_reason: Optional[str] = Field(None, description="Expiry/rejection/suspension reason")
    monthly_charge_amount: Optional[Decimal] = Field(None, description="Current monthly listing charge")
    listing_status: str = Field(..., description="Current listing status")
    
    class Config:
        json_schema_extra = {
            "example": {
                "vehicle_id": 1,
                "vehicle_brand": "Toyota",
                "vehicle_model": "Innova",
                "selling_price": 1850000.00,
                "advance_amount": 185000.00,
                "advance_percentage": 10,
                "advance_paid_at": "2024-01-01T10:00:00",
                "total_monthly_charges": 9250.00,
                "months_charged": 5,
                "current_balance": 175750.00,
                "is_active": True,
                "listing_status": "ACTIVE"
            }
        }


# Interview Explanation:
# ---------------------
# 
# 1. Why separate UpdateRequest from Update schema in user.py?
#    - UpdateRequest: API layer (what client sends)
#    - Update: Service layer (after validation)
#    - Separation allows different validation rules at different layers
# 
# 2. SellerProfileResponseDetailed vs SellerProfileResponse:
#    - Detailed: More explicit naming for seller's own profile
#    - Response: Generic for internal use
#    - Both same content, but Detailed has better API documentation
# 
# 3. VehicleBasicInfo vs full Vehicle model:
#    - BasicInfo: Lightweight (only essential fields)
#    - Full Vehicle: Heavy (all details)
#    - Performance: Don't load unnecessary data
# 
# 4. Why List[VehicleBasicInfo] wrapped in SellerVehiclesResponse?
#    - Allows adding metadata (total_count)
#    - Future-proof (can add pagination, filters)
#    - Consistent API response structure
# 
# 5. SellerFinancialSummary aggregation:
#    - Business logic: Show overall financial picture
#    - Calculated from multiple tables (seller_advances, monthly_charges, seller_balances)
#    - Performance: Pre-calculated in service layer
# 
# 6. VehicleFinancialBalance detail level:
#    - Per-vehicle breakdown
#    - Shows advance, charges, balance
#    - Transparency for seller
#    - Helps seller track listing costs
# 
# 7. Why include vehicle_brand and vehicle_model in balance?
#    - User-friendly: Seller knows which vehicle
#    - Avoid extra lookup
#    - Denormalization for read performance
# 
# 8. advance_percentage field:
#    - Shows what percentage was paid (10% or 12%)
#    - Important for transparency
#    - Configuration may change over time
# 
# 9. months_charged vs total_monthly_charges:
#    - months_charged: Count of charges
#    - total_monthly_charges: Sum of amounts
#    - Both useful: Count shows duration, amount shows cost
# 
# 10. is_active vs listing_status:
#     - is_active: Quick boolean check
#     - listing_status: Detailed state (ACTIVE, EXPIRED, SOLD, etc.)
#     - Convenience field for client
# 
# 11. Field descriptions:
#     - Improves OpenAPI documentation
#     - Self-documenting API
#     - Better developer experience
# 
# 12. Decimal for all money fields:
#     - Exact precision required for financial data
#     - No rounding errors
#     - Industry standard for money

