"""
Buyer Schemas

Pydantic models for buyer-specific operations.
"""

from pydantic import BaseModel, Field, validator
from typing import Optional, List
from datetime import datetime
from decimal import Decimal


# ==================== BUYER PROFILE OPERATION SCHEMAS ====================

class BuyerProfileUpdateRequest(BaseModel):
    """
    Request schema for updating buyer profile.
    
    All fields optional - only provided fields will be updated.
    Used by PUT /api/v1/buyers/profile endpoint.
    """
    full_name: Optional[str] = Field(None, min_length=2, max_length=255, description="Buyer's full name")
    phone: Optional[str] = Field(None, min_length=10, max_length=20, description="Phone number (digits only)")
    preferred_brands: Optional[str] = Field(None, max_length=500, description="Comma-separated list of preferred brands")
    budget_min: Optional[Decimal] = Field(None, ge=0, le=100000000, description="Minimum budget in rupees")
    budget_max: Optional[Decimal] = Field(None, ge=0, le=100000000, description="Maximum budget in rupees")
    preferred_fuel_type: Optional[str] = Field(None, max_length=50, description="Preferred fuel type (PETROL, DIESEL, CNG, ELECTRIC)")
    
    @validator('budget_max')
    def budget_max_greater_than_min(cls, v, values):
        """Validate budget_max > budget_min."""
        if v is not None and 'budget_min' in values and values['budget_min'] is not None:
            if v <= values['budget_min']:
                raise ValueError('budget_max must be greater than budget_min')
        return v
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "full_name": "Jane Smith",
                "phone": "9876543210",
                "preferred_brands": "Toyota, Honda, Maruti",
                "budget_min": 300000,
                "budget_max": 600000,
                "preferred_fuel_type": "PETROL"
            }
        }


class BuyerProfileResponseDetailed(BaseModel):
    """
    Detailed buyer profile response.
    
    Returned to buyer when viewing their own profile.
    Includes all profile information.
    """
    id: int
    user_id: int
    full_name: str
    phone: Optional[str] = None
    preferred_brands: Optional[str] = None
    budget_min: Optional[Decimal] = None
    budget_max: Optional[Decimal] = None
    preferred_fuel_type: Optional[str] = None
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
                "updated_at": "2024-01-10T15:00:00"
            }
        }


# ==================== BUYER SUBSCRIPTION SCHEMAS ====================

class BuyerSubscriptionStatus(BaseModel):
    """
    Current subscription status for buyer.
    
    Shows if buyer has active subscription, expiry date,
    and remaining contact unlocks.
    """
    has_active_subscription: bool = Field(..., description="Whether buyer has an active subscription")
    subscription_id: Optional[int] = Field(None, description="ID of current subscription (if active)")
    start_date: Optional[datetime] = Field(None, description="Subscription start date")
    end_date: Optional[datetime] = Field(None, description="Subscription end date")
    days_remaining: Optional[int] = Field(None, description="Days remaining in subscription")
    max_contacts: Optional[int] = Field(None, description="Maximum unique sellers allowed (5)")
    used_contacts: Optional[int] = Field(None, description="Number of unique sellers unlocked")
    remaining_contacts: Optional[int] = Field(None, description="Remaining contact unlocks available")
    
    class Config:
        json_schema_extra = {
            "example_active": {
                "has_active_subscription": True,
                "subscription_id": 1,
                "start_date": "2024-06-01T10:00:00",
                "end_date": "2024-06-08T10:00:00",
                "days_remaining": 3,
                "max_contacts": 5,
                "used_contacts": 2,
                "remaining_contacts": 3
            },
            "example_inactive": {
                "has_active_subscription": False,
                "subscription_id": None,
                "start_date": None,
                "end_date": None,
                "days_remaining": None,
                "max_contacts": None,
                "used_contacts": None,
                "remaining_contacts": None
            }
        }


# ==================== UNLOCKED CONTACT SCHEMAS ====================

class UnlockedContactInfo(BaseModel):
    """
    Information about an unlocked seller contact.
    
    Returned to buyer after successful contact unlock.
    """
    seller_id: int = Field(..., description="Seller profile ID")
    full_name: str = Field(..., description="Seller's full name")
    phone: str = Field(..., description="Seller's phone number")
    city: str = Field(..., description="Seller's city")
    state: str = Field(..., description="Seller's state")
    unlocked_at: datetime = Field(..., description="When contact was unlocked")
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "seller_id": 1,
                "full_name": "John Doe",
                "phone": "9876543210",
                "city": "Mumbai",
                "state": "Maharashtra",
                "unlocked_at": "2024-06-02T14:30:00"
            }
        }


class VehicleWithUnlockedContact(BaseModel):
    """
    Vehicle information with unlocked seller contact.
    
    Shows which vehicle the contact was unlocked from.
    """
    vehicle_id: int = Field(..., description="Vehicle ID")
    vehicle_brand: str = Field(..., description="Vehicle brand")
    vehicle_model: str = Field(..., description="Vehicle model")
    vehicle_year: int = Field(..., description="Manufacturing year")
    selling_price: Decimal = Field(..., description="Selling price")
    seller_contact: UnlockedContactInfo = Field(..., description="Unlocked seller contact information")
    
    class Config:
        json_schema_extra = {
            "example": {
                "vehicle_id": 1,
                "vehicle_brand": "Toyota",
                "vehicle_model": "Innova",
                "vehicle_year": 2020,
                "selling_price": 1850000.00,
                "seller_contact": {
                    "seller_id": 1,
                    "full_name": "John Doe",
                    "phone": "9876543210",
                    "city": "Mumbai",
                    "state": "Maharashtra",
                    "unlocked_at": "2024-06-02T14:30:00"
                }
            }
        }


class UnlockedContactsResponse(BaseModel):
    """
    Response containing list of all unlocked contacts.
    
    Used by GET /api/v1/buyers/unlocked-contacts endpoint.
    Groups contacts by unique seller (not by vehicle).
    """
    subscription_status: BuyerSubscriptionStatus = Field(..., description="Current subscription status")
    total_unique_sellers: int = Field(..., description="Total unique sellers unlocked")
    unlocked_contacts: List[VehicleWithUnlockedContact] = Field(..., description="List of vehicles with unlocked contacts")
    
    class Config:
        json_schema_extra = {
            "example": {
                "subscription_status": {
                    "has_active_subscription": True,
                    "subscription_id": 1,
                    "start_date": "2024-06-01T10:00:00",
                    "end_date": "2024-06-08T10:00:00",
                    "days_remaining": 3,
                    "max_contacts": 5,
                    "used_contacts": 2,
                    "remaining_contacts": 3
                },
                "total_unique_sellers": 2,
                "unlocked_contacts": [
                    {
                        "vehicle_id": 1,
                        "vehicle_brand": "Toyota",
                        "vehicle_model": "Innova",
                        "vehicle_year": 2020,
                        "selling_price": 1850000.00,
                        "seller_contact": {
                            "seller_id": 1,
                            "full_name": "John Doe",
                            "phone": "9876543210",
                            "city": "Mumbai",
                            "state": "Maharashtra",
                            "unlocked_at": "2024-06-02T14:30:00"
                        }
                    },
                    {
                        "vehicle_id": 5,
                        "vehicle_brand": "Honda",
                        "vehicle_model": "City",
                        "vehicle_year": 2021,
                        "selling_price": 1200000.00,
                        "seller_contact": {
                            "seller_id": 3,
                            "full_name": "Jane Doe",
                            "phone": "9876543211",
                            "city": "Pune",
                            "state": "Maharashtra",
                            "unlocked_at": "2024-06-03T16:45:00"
                        }
                    }
                ]
            }
        }


# ==================== SAVED VEHICLES SCHEMAS ====================

class SavedVehicleInfo(BaseModel):
    """
    Basic information about a saved vehicle.
    
    Used for buyer's favorites list.
    """
    vehicle_id: int
    brand: str
    model: str
    variant: Optional[str] = None
    year: int
    selling_price: Decimal
    kilometers_driven: Optional[int] = None
    fuel_type: Optional[str] = None
    transmission: Optional[str] = None
    listing_status: str
    saved_at: datetime = Field(..., description="When vehicle was saved")
    
    # Seller public info (no contact)
    seller_city: str
    seller_state: str
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "vehicle_id": 1,
                "brand": "Toyota",
                "model": "Innova",
                "variant": "GX 8 STR",
                "year": 2020,
                "selling_price": 1850000.00,
                "kilometers_driven": 45000,
                "fuel_type": "DIESEL",
                "transmission": "MANUAL",
                "listing_status": "ACTIVE",
                "saved_at": "2024-06-01T12:00:00",
                "seller_city": "Mumbai",
                "seller_state": "Maharashtra"
            }
        }


class SavedVehiclesResponse(BaseModel):
    """
    Response containing buyer's saved vehicles.
    
    Used by GET /api/v1/buyers/saved-vehicles endpoint.
    """
    total_count: int = Field(..., description="Total number of saved vehicles")
    saved_vehicles: List[SavedVehicleInfo] = Field(..., description="List of saved vehicles")
    
    class Config:
        json_schema_extra = {
            "example": {
                "total_count": 2,
                "saved_vehicles": [
                    {
                        "vehicle_id": 1,
                        "brand": "Toyota",
                        "model": "Innova",
                        "year": 2020,
                        "selling_price": 1850000.00,
                        "listing_status": "ACTIVE",
                        "saved_at": "2024-06-01T12:00:00",
                        "seller_city": "Mumbai",
                        "seller_state": "Maharashtra"
                    }
                ]
            }
        }


# Interview Explanation:
# ---------------------
# 
# 1. BuyerSubscriptionStatus structure:
#    - Shows complete subscription state
#    - Includes expiry calculation (days_remaining)
#    - Shows contact usage (used vs remaining)
#    - Nullable fields when no active subscription
# 
# 2. Why days_remaining instead of just end_date?
#    - Better UX: "3 days left" vs "expires on 2024-06-08"
#    - Calculated field (not stored in DB)
#    - Service layer computes: (end_date - now).days
# 
# 3. max_contacts always 5:
#    - Business rule: Fixed at 5 unique sellers
#    - Could be configurable in future
#    - Makes limit clear to buyer
# 
# 4. used_contacts vs remaining_contacts:
#    - used: COUNT(DISTINCT seller_id) from unlocked_contacts
#    - remaining: max_contacts - used_contacts
#    - Both useful for different UI displays
# 
# 5. UnlockedContactInfo schema:
#    - Critical: Only contains seller contact info
#    - Security: Only accessible with active subscription
#    - Business value: This is what buyer pays ₹1,000 for
# 
# 6. VehicleWithUnlockedContact nesting:
#    - Shows vehicle context
#    - Buyer remembers: "I unlocked contact from that Toyota Innova"
#    - Better than just list of phone numbers
# 
# 7. UnlockedContactsResponse includes subscription_status:
#    - Context: Buyer sees how many unlocks remaining
#    - Prevents confusion: "Why can't I unlock more?"
#    - Encourages renewal when contacts exhausted
# 
# 8. total_unique_sellers count:
#    - Business logic: Same seller across multiple vehicles = 1 count
#    - Transparency: Shows actual count used
#    - Could differ from len(unlocked_contacts) if same seller twice
# 
# 9. SavedVehicleInfo includes seller location:
#    - Buyer can filter saved vehicles by location
#    - No contact info (phone, email) exposed
#    - Just city/state (public info)
# 
# 10. saved_at timestamp:
#     - Allows sorting by recency
#     - "Recently saved" feature
#     - User convenience
# 
# 11. listing_status in saved vehicles:
#     - Shows if vehicle still available
#     - Buyer sees: "SOLD" or "EXPIRED"
#     - Prevents wasted time
# 
# 12. Why separate SavedVehiclesResponse wrapper?
#     - Consistency with other list endpoints
#     - total_count useful for pagination (future)
#     - Extensible (can add filters, sorting)
# 
# 13. Field descriptions for all schemas:
#     - Self-documenting API
#     - OpenAPI/Swagger quality
#     - Better developer experience
# 
# 14. Example data with realistic values:
#     - Helps API consumers understand format
#     - Shows Indian context (rupees, locations)
#     - Interview preparation: Shows attention to detail

