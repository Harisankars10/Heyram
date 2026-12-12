"""
Search Router

API endpoints for vehicle search and discovery.
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services.search_service import SearchService
from app.schemas.search import (
    SearchRequest,
    SearchResponse,
    FeaturedVehiclesResponse,
    NaturalLanguageSearchRequest,
)


router = APIRouter(prefix="/search", tags=["Search"])


@router.post("/vehicles", response_model=SearchResponse)
def search_vehicles(
    search_request: SearchRequest,
    db: Session = Depends(get_db),
):
    """
    Advanced vehicle search with filters, sorting, and pagination.
    
    **Features:**
    - Text search across brand, model, variant
    - Filter by: brand, model, price range, year range, kilometers, fuel type, transmission, owners, location
    - Sort by: price (low/high), year (new/old), kilometers (low/high), recent, relevant
    - Pagination with metadata
    
    **Security:**
    - Only returns ACTIVE listings
    - Excludes seller contact information (phone/email)
    - Seller contact requires subscription unlock
    
    **Filter Examples:**
    
    1. Search "Toyota Innova" under 20 lakhs:
    ```json
    {
      "filters": {
        "query": "Toyota Innova",
        "price_max": 2000000
      },
      "sort_by": "price_low",
      "page": 1,
      "page_size": 20
    }
    ```
    
    2. Diesel cars in Mumbai, 2015-2020, manual transmission:
    ```json
    {
      "filters": {
        "fuel_type": "DIESEL",
        "city": "Mumbai",
        "year_min": 2015,
        "year_max": 2020,
        "transmission": "MANUAL"
      },
      "sort_by": "year_new",
      "page": 1,
      "page_size": 20
    }
    ```
    
    3. Cars under 50k kilometers, single owner:
    ```json
    {
      "filters": {
        "km_max": 50000,
        "num_owners": 1
      },
      "sort_by": "km_low",
      "page": 1,
      "page_size": 20
    }
    ```
    
    **Sort Options:**
    - `price_low`: Lowest price first
    - `price_high`: Highest price first
    - `year_new`: Newest vehicles first
    - `year_old`: Oldest vehicles first
    - `km_low`: Lowest kilometers first
    - `km_high`: Highest kilometers first
    - `recent`: Recently listed first
    - `relevant`: Most relevant (default)
    
    **Response includes:**
    - Vehicle details (brand, model, specs, price)
    - Public seller info (name, city, state - NO contact)
    - Thumbnail image and image count
    - Pagination metadata (total_count, pages, has_next/prev)
    
    **Notes:**
    - All filters are optional and can be combined
    - No filters = show all ACTIVE vehicles
    - Maximum page_size is 100
    - Page numbers start at 1
    """
    
    service = SearchService(db)
    return service.search_vehicles(search_request)


@router.get("/featured", response_model=FeaturedVehiclesResponse)
def get_featured_vehicles(
    limit: int = Query(10, ge=1, le=50, description="Number of featured vehicles"),
    db: Session = Depends(get_db),
):
    """
    Get featured/recommended vehicles.
    
    Returns recently listed ACTIVE vehicles. Can be enhanced with
    ML-based recommendations in future phases.
    
    **Current Logic:**
    - Recently activated vehicles
    - Sorted by activation date (newest first)
    - Only ACTIVE listings
    
    **Future Enhancements:**
    - Personalized recommendations based on user behavior
    - Popular vehicles (most viewed/saved)
    - Similar to recently viewed
    - Based on user's search history
    
    **Security:**
    - Only returns ACTIVE listings
    - Excludes seller contact information
    
    **Use Cases:**
    - Homepage featured section
    - "You might like" recommendations
    - Landing page vehicle carousel
    
    **Parameters:**
    - `limit`: Number of vehicles to return (1-50, default 10)
    
    **Response includes:**
    - Same format as search results
    - Vehicle details with public seller info
    - Thumbnail images
    """
    
    service = SearchService(db)
    return service.get_featured_vehicles(limit)


@router.post("/natural-language", summary="AI natural-language vehicle search")
def natural_language_search(
    request: NaturalLanguageSearchRequest,
    db: Session = Depends(get_db),
):
    """Interpret a natural-language query into structured filters and search ACTIVE vehicles."""
    service = SearchService(db)
    return service.natural_language_search(
        query_text=request.query,
        sort_by=request.sort_by,
        page=request.page,
        page_size=request.page_size,
    )


