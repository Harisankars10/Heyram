"""
Search Schemas

Pydantic schemas for vehicle search and filtering.
"""

from pydantic import BaseModel, Field, field_validator
from typing import Optional, List
from enum import Enum
from decimal import Decimal


class SortBy(str, Enum):
    """Sort options for search results."""
    PRICE_LOW = "price_low"  # Lowest price first
    PRICE_HIGH = "price_high"  # Highest price first
    YEAR_NEW = "year_new"  # Newest first
    YEAR_OLD = "year_old"  # Oldest first
    KM_LOW = "km_low"  # Lowest kilometers first
    KM_HIGH = "km_high"  # Highest kilometers first
    RECENT = "recent"  # Recently listed first
    RELEVANT = "relevant"  # Most relevant (default)


class SearchFilters(BaseModel):
    """
    Filter options for vehicle search.
    
    All filters are optional and can be combined.
    """
    
    # Text search
    query: Optional[str] = Field(None, max_length=200, description="Search text (brand, model, variant)")
    
    # Basic filters
    brand: Optional[str] = Field(None, max_length=50, description="Vehicle brand (e.g., Toyota, Honda)")
    model: Optional[str] = Field(None, max_length=50, description="Vehicle model (e.g., Innova, City)")
    
    # Price range
    price_min: Optional[int] = Field(None, ge=0, description="Minimum price in rupees")
    price_max: Optional[int] = Field(None, ge=0, description="Maximum price in rupees")
    
    # Year range
    year_min: Optional[int] = Field(None, ge=1900, le=2100, description="Minimum manufacturing year")
    year_max: Optional[int] = Field(None, ge=1900, le=2100, description="Maximum manufacturing year")
    
    # Kilometers range
    km_min: Optional[int] = Field(None, ge=0, description="Minimum kilometers driven")
    km_max: Optional[int] = Field(None, ge=0, description="Maximum kilometers driven")
    
    # Vehicle specifications
    fuel_type: Optional[str] = Field(None, description="Fuel type (PETROL, DIESEL, CNG, ELECTRIC, HYBRID)")
    transmission: Optional[str] = Field(None, description="Transmission type (MANUAL, AUTOMATIC, AMT, CVT, DCT)")
    
    # Ownership
    num_owners: Optional[int] = Field(None, ge=1, le=10, description="Number of previous owners")
    
    # Location
    city: Optional[str] = Field(None, max_length=100, description="City location")
    state: Optional[str] = Field(None, max_length=100, description="State location")
    
    @field_validator("query")
    @classmethod
    def validate_query(cls, v):
        """Validate and clean search query."""
        if v:
            v = v.strip()
            if not v:
                return None
        return v
    
    @field_validator("price_min", "price_max")
    @classmethod
    def validate_price_range(cls, v):
        """Validate price values."""
        if v is not None and v < 0:
            raise ValueError("Price must be positive")
        return v
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "query": "Toyota Innova",
                "brand": "Toyota",
                "price_min": 500000,
                "price_max": 2000000,
                "year_min": 2015,
                "fuel_type": "DIESEL",
                "transmission": "MANUAL",
                "city": "Mumbai"
            }
        }
    }


class SearchRequest(BaseModel):
    """
    Vehicle search request with filters and pagination.
    """
    
    filters: SearchFilters = Field(default_factory=SearchFilters, description="Search filters")
    sort_by: SortBy = Field(SortBy.RELEVANT, description="Sort order")
    page: int = Field(1, ge=1, description="Page number (1-indexed)")
    page_size: int = Field(20, ge=1, le=100, description="Results per page")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "filters": {
                    "brand": "Toyota",
                    "price_min": 500000,
                    "price_max": 2000000,
                    "year_min": 2015,
                    "fuel_type": "DIESEL"
                },
                "sort_by": "price_low",
                "page": 1,
                "page_size": 20
            }
        }
    }


class VehicleSearchResult(BaseModel):
    """
    Single vehicle in search results.
    
    Includes vehicle info and public seller info (NO contact details).
    """
    
    # Vehicle basic info
    id: int = Field(..., description="Vehicle ID")
    brand: str = Field(..., description="Vehicle brand")
    model: str = Field(..., description="Vehicle model")
    variant: Optional[str] = Field(None, description="Vehicle variant")
    manufacturing_year: int = Field(..., description="Manufacturing year")
    registration_year: int = Field(..., description="Registration year")
    
    # Specifications
    fuel_type: str = Field(..., description="Fuel type")
    transmission: str = Field(..., description="Transmission type")
    kilometers_driven: int = Field(..., description="Kilometers driven")
    num_owners: int = Field(..., description="Number of owners")
    color: Optional[str] = Field(None, description="Vehicle color")
    
    # Pricing
    selling_price: Decimal = Field(..., description="Selling price in rupees")
    
    # Location (public info only)
    location: str = Field(..., description="General location (city, area)")
    
    # Seller public info (NO contact details)
    seller_name: str = Field(..., description="Seller name")
    seller_city: str = Field(..., description="Seller city")
    seller_state: str = Field(..., description="Seller state")
    
    # Images
    thumbnail_url: Optional[str] = Field(None, description="Primary image URL")
    image_count: int = Field(0, description="Total number of images")
    
    # Metadata
    listed_at: str = Field(..., description="Listing date (ISO format)")
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "id": 123,
                "brand": "Toyota",
                "model": "Innova",
                "variant": "GX 8 STR",
                "manufacturing_year": 2020,
                "registration_year": 2020,
                "fuel_type": "DIESEL",
                "transmission": "MANUAL",
                "kilometers_driven": 45000,
                "num_owners": 1,
                "color": "Silver",
                "selling_price": 1850000,
                "location": "Mumbai, Andheri West",
                "seller_name": "John Doe",
                "seller_city": "Mumbai",
                "seller_state": "Maharashtra",
                "thumbnail_url": "/static/vehicles/123/images/abc.jpg",
                "image_count": 5,
                "listed_at": "2024-01-15T10:30:00"
            }
        }
    }


class SearchResponse(BaseModel):
    """
    Vehicle search results with pagination.
    """
    
    success: bool = True
    message: str = "Search results retrieved successfully"
    data: List[VehicleSearchResult] = Field(default_factory=list, description="Search results")
    
    # Pagination metadata
    total_count: int = Field(..., description="Total matching vehicles")
    page: int = Field(..., description="Current page number")
    page_size: int = Field(..., description="Results per page")
    total_pages: int = Field(..., description="Total number of pages")
    has_next: bool = Field(..., description="Has next page")
    has_prev: bool = Field(..., description="Has previous page")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "message": "Found 45 vehicles",
                "data": [
                    {
                        "id": 123,
                        "brand": "Toyota",
                        "model": "Innova",
                        "selling_price": 1850000,
                        "location": "Mumbai"
                    }
                ],
                "total_count": 45,
                "page": 1,
                "page_size": 20,
                "total_pages": 3,
                "has_next": True,
                "has_prev": False
            }
        }
    }


class FeaturedVehiclesResponse(BaseModel):
    """
    Response for featured/recommended vehicles.
    """
    
    success: bool = True
    message: str = "Featured vehicles retrieved successfully"
    data: List[VehicleSearchResult] = Field(default_factory=list, description="Featured vehicles")
    total_count: int = Field(..., description="Total featured vehicles")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "message": "Featured vehicles retrieved successfully",
                "data": [],
                "total_count": 10
            }
        }
    }


class NaturalLanguageSearchRequest(BaseModel):
    """Request schema for natural-language vehicle search endpoints."""

    query: str = Field(..., min_length=2, max_length=300, description="Natural language search prompt")
    sort_by: SortBy = Field(default=SortBy.RELEVANT)
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


