"""
Vehicle Schemas

Pydantic models for vehicle CRUD operations.
"""

from pydantic import BaseModel, Field, validator
from typing import Optional, List
from datetime import datetime
from decimal import Decimal

from app.models.vehicle import (
    ListingStatus,
    FuelType,
    TransmissionType,
    ConditionRating
)


# ==================== VEHICLE CREATE/UPDATE SCHEMAS ====================

class VehicleCreateRequest(BaseModel):
    """
    Request schema for creating a new vehicle listing.
    
    Used by sellers to create draft listings.
    """
    # Basic Information (Required)
    brand: str = Field(..., min_length=2, max_length=100, description="Vehicle brand (e.g., Toyota, Honda)")
    model: str = Field(..., min_length=2, max_length=100, description="Vehicle model (e.g., Innova, City)")
    variant: Optional[str] = Field(None, max_length=100, description="Vehicle variant (e.g., GX 8 STR)")
    
    # Year Information (Required)
    manufacturing_year: int = Field(..., ge=1980, le=2030, description="Manufacturing year")
    registration_year: int = Field(..., ge=1980, le=2030, description="Registration year")
    registration_number: Optional[str] = Field(None, max_length=50, description="Registration number (unique)")
    
    # Technical Specifications (Required)
    fuel_type: FuelType = Field(..., description="Fuel type")
    transmission: TransmissionType = Field(..., description="Transmission type")
    kilometers_driven: int = Field(..., ge=0, le=10000000, description="Total kilometers driven")
    num_owners: int = Field(..., ge=1, le=10, description="Number of previous owners")
    
    # Physical Attributes
    color: Optional[str] = Field(None, max_length=50, description="Vehicle color")
    
    # Pricing (Required)
    selling_price: Decimal = Field(..., ge=0, le=100000000, description="Selling price in rupees")
    
    # Location (Required)
    location: str = Field(..., min_length=2, max_length=255, description="City/Area where vehicle is located")
    
    # Condition Information
    engine_condition: Optional[ConditionRating] = Field(None, description="Engine condition rating")
    exterior_condition: Optional[ConditionRating] = Field(None, description="Exterior condition rating")
    interior_condition: Optional[ConditionRating] = Field(None, description="Interior condition rating")
    
    # History (Optional)
    accident_history: Optional[str] = Field(None, max_length=5000, description="Accident history description")
    service_history: Optional[str] = Field(None, max_length=5000, description="Service/maintenance history")
    modifications: Optional[str] = Field(None, max_length=5000, description="Any modifications made")
    
    # Description
    description: Optional[str] = Field(None, max_length=5000, description="Detailed vehicle description")
    
    @validator('registration_year')
    def registration_year_valid(cls, v, values):
        """Validate registration year >= manufacturing year."""
        if 'manufacturing_year' in values and v < values['manufacturing_year']:
            raise ValueError('registration_year must be >= manufacturing_year')
        return v
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "brand": "Toyota",
                "model": "Innova",
                "variant": "GX 8 STR",
                "manufacturing_year": 2020,
                "registration_year": 2020,
                "registration_number": "MH12AB1234",
                "fuel_type": "DIESEL",
                "transmission": "MANUAL",
                "kilometers_driven": 45000,
                "num_owners": 1,
                "color": "Silver",
                "selling_price": 1850000,
                "location": "Mumbai, Andheri West",
                "engine_condition": "EXCELLENT",
                "exterior_condition": "GOOD",
                "interior_condition": "GOOD",
                "accident_history": "No accidents",
                "service_history": "Regular service at authorized dealer",
                "modifications": "None",
                "description": "Well-maintained Toyota Innova with full service history"
            }
        }


class VehicleUpdateRequest(BaseModel):
    """
    Request schema for updating a vehicle listing.
    
    All fields optional - only provided fields will be updated.
    """
    # Basic Information
    brand: Optional[str] = Field(None, min_length=2, max_length=100)
    model: Optional[str] = Field(None, min_length=2, max_length=100)
    variant: Optional[str] = Field(None, max_length=100)
    
    # Year Information
    manufacturing_year: Optional[int] = Field(None, ge=1980, le=2030)
    registration_year: Optional[int] = Field(None, ge=1980, le=2030)
    registration_number: Optional[str] = Field(None, max_length=50)
    
    # Technical Specifications
    fuel_type: Optional[FuelType] = None
    transmission: Optional[TransmissionType] = None
    kilometers_driven: Optional[int] = Field(None, ge=0, le=10000000)
    num_owners: Optional[int] = Field(None, ge=1, le=10)
    
    # Physical Attributes
    color: Optional[str] = Field(None, max_length=50)
    
    # Pricing
    selling_price: Optional[Decimal] = Field(None, ge=0, le=100000000)
    
    # Location
    location: Optional[str] = Field(None, min_length=2, max_length=255)
    
    # Condition Information
    engine_condition: Optional[ConditionRating] = None
    exterior_condition: Optional[ConditionRating] = None
    interior_condition: Optional[ConditionRating] = None
    
    # History
    accident_history: Optional[str] = Field(None, max_length=5000)
    service_history: Optional[str] = Field(None, max_length=5000)
    modifications: Optional[str] = Field(None, max_length=5000)
    
    # Description
    description: Optional[str] = Field(None, max_length=5000)
    
    class Config:
        from_attributes = True


# ==================== VEHICLE RESPONSE SCHEMAS ====================

class VehicleDetailResponse(BaseModel):
    """
    Detailed vehicle information response.
    
    Returned when viewing a specific vehicle.
    Includes seller information based on who is viewing.
    """
    # IDs
    id: int
    seller_id: int
    
    # Basic Information
    brand: str
    model: str
    variant: Optional[str] = None
    
    # Year Information
    manufacturing_year: int
    registration_year: int
    registration_number: Optional[str] = None
    
    # Technical Specifications
    fuel_type: str
    transmission: str
    kilometers_driven: int
    num_owners: int
    
    # Physical Attributes
    color: Optional[str] = None
    
    # Pricing
    selling_price: Decimal
    
    # Location
    location: str
    
    # Condition Information
    engine_condition: Optional[str] = None
    exterior_condition: Optional[str] = None
    interior_condition: Optional[str] = None
    
    # History
    accident_history: Optional[str] = None
    service_history: Optional[str] = None
    modifications: Optional[str] = None
    
    # Description
    description: Optional[str] = None
    
    # Status
    listing_status: str
    
    # Dates
    created_at: datetime
    updated_at: datetime
    submitted_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    activated_at: Optional[datetime] = None
    sold_at: Optional[datetime] = None
    
    # Seller Information (populated from join)
    seller_name: Optional[str] = None
    seller_city: Optional[str] = None
    seller_state: Optional[str] = None
    
    # Image count (populated separately)
    image_count: int = 0
    document_count: int = 0
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "id": 1,
                "seller_id": 1,
                "brand": "Toyota",
                "model": "Innova",
                "variant": "GX 8 STR",
                "manufacturing_year": 2020,
                "registration_year": 2020,
                "registration_number": "MH12AB1234",
                "fuel_type": "DIESEL",
                "transmission": "MANUAL",
                "kilometers_driven": 45000,
                "num_owners": 1,
                "color": "Silver",
                "selling_price": 1850000.00,
                "location": "Mumbai, Andheri West",
                "engine_condition": "EXCELLENT",
                "exterior_condition": "GOOD",
                "interior_condition": "GOOD",
                "listing_status": "ACTIVE",
                "created_at": "2024-01-01T00:00:00",
                "updated_at": "2024-01-10T00:00:00",
                "seller_name": "John Doe",
                "seller_city": "Mumbai",
                "seller_state": "Maharashtra",
                "image_count": 8,
                "document_count": 4
            }
        }


class VehicleListItem(BaseModel):
    """
    Lightweight vehicle information for list views.
    
    Used in search results, seller's vehicle list, etc.
    """
    id: int
    brand: str
    model: str
    variant: Optional[str] = None
    manufacturing_year: int
    kilometers_driven: int
    fuel_type: str
    transmission: str
    selling_price: Decimal
    location: str
    listing_status: str
    created_at: datetime
    
    # Seller public info (NO contact)
    seller_city: Optional[str] = None
    seller_state: Optional[str] = None
    
    # Thumbnail (first image URL if available)
    thumbnail_url: Optional[str] = None
    
    class Config:
        from_attributes = True


class VehicleListResponse(BaseModel):
    """
    Response containing list of vehicles.
    
    Used for search results, seller's vehicles, etc.
    """
    total_count: int = Field(..., description="Total number of vehicles")
    vehicles: List[VehicleListItem] = Field(..., description="List of vehicles")
    
    class Config:
        json_schema_extra = {
            "example": {
                "total_count": 2,
                "vehicles": [
                    {
                        "id": 1,
                        "brand": "Toyota",
                        "model": "Innova",
                        "manufacturing_year": 2020,
                        "kilometers_driven": 45000,
                        "fuel_type": "DIESEL",
                        "transmission": "MANUAL",
                        "selling_price": 1850000.00,
                        "location": "Mumbai, Andheri West",
                        "listing_status": "ACTIVE",
                        "seller_city": "Mumbai",
                        "seller_state": "Maharashtra"
                    }
                ]
            }
        }


# ==================== VEHICLE STATUS SCHEMAS ====================

class VehicleStatusUpdate(BaseModel):
    """
    Request schema for updating vehicle listing status.
    
    Used by sellers and admins to change status.
    """
    new_status: ListingStatus = Field(..., description="New status to set")
    reason: Optional[str] = Field(None, max_length=500, description="Reason for status change (optional)")
    
    class Config:
        json_schema_extra = {
            "example": {
                "new_status": "PENDING_VERIFICATION",
                "reason": "Submitting for verification"
            }
        }


class VehicleMarkSoldRequest(BaseModel):
    """
    Request schema for marking vehicle as sold.
    
    Triggers financial calculations (closing charge, refund).
    """
    buyer_name: Optional[str] = Field(None, max_length=255, description="Name of buyer (optional)")
    buyer_phone: Optional[str] = Field(None, max_length=20, description="Buyer phone (optional)")
    final_selling_price: Optional[Decimal] = Field(None, ge=0, description="Actual selling price (optional)")
    notes: Optional[str] = Field(None, max_length=1000, description="Additional notes (optional)")
    
    class Config:
        json_schema_extra = {
            "example": {
                "buyer_name": "Buyer Name",
                "buyer_phone": "9876543210",
                "final_selling_price": 1800000.00,
                "notes": "Sold after negotiation"
            }
        }


# Interview Explanation:
# ---------------------
# 
# 1. Create vs Update schemas:
#    - Create: All required fields specified
#    - Update: All fields optional (partial updates)
#    - Separation prevents validation issues
# 
# 2. Why validate registration_year >= manufacturing_year?
#    - Cars registered same year or after manufacture
#    - Prevents invalid data (e.g., registered 2019, manufactured 2020)
#    - Cross-field validation at schema level
# 
# 3. Field constraints:
#    - manufacturing_year: 1980-2030 (reasonable range)
#    - kilometers_driven: 0-10M (most cars don't exceed)
#    - num_owners: 1-10 (more than 10 is unusual)
#    - selling_price: 0-100M (covers all vehicle prices)
#    - Text fields: 5000 char limit (enough for descriptions)
# 
# 4. VehicleDetailResponse vs VehicleListItem:
#    - Detail: Complete information for single vehicle view
#    - List: Lightweight for search results, listings
#    - Performance: Don't load all details for lists
# 
# 5. Why seller_name, seller_city in response?
#    - Avoid N+1 query problem
#    - Populated via JOIN in service layer
#    - Denormalization for read performance
# 
# 6. image_count, document_count:
#    - Shows how many images/docs available
#    - Populated via COUNT query
#    - Better UX (buyer knows what to expect)
# 
# 7. VehicleListResponse wrapper:
#    - Consistent response structure
#    - total_count useful for pagination
#    - Extensible (can add filters, sorting info)
# 
# 8. VehicleStatusUpdate separate:
#    - Status changes are significant actions
#    - May require reason (audit trail)
#    - Different permissions than regular update
# 
# 9. VehicleMarkSoldRequest:
#    - Captures buyer information
#    - final_selling_price may differ from listing
#    - Triggers financial workflows (Phase 11)
#    - Optional fields (seller may not have all info)
# 
# 10. Enum fields as strings in response:
#     - fuel_type: str (not FuelType enum)
#     - Easier for frontend
#     - JSON serialization automatic
#     - FastAPI converts enum to string
# 
# 11. thumbnail_url in list:
#     - Quick preview in search results
#     - First image URL
#     - Service layer populates
# 
# 12. registration_number optional:
#     - Some sellers may not want to share publicly
#     - Required for verification, not for listing
#     - Privacy consideration

