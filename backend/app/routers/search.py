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


# Interview Explanation:
# ---------------------
# 
# API Design Decisions:
# 
# 1. Why POST for search instead of GET?
#    - Request body can be complex (many filters)
#    - Cleaner than long query strings
#    - Better for complex filter objects
#    - Standard practice for advanced search
# 
# 2. Why separate /featured endpoint?
#    - Different use case (homepage vs search page)
#    - Simpler interface (no filters needed)
#    - Can cache featured results
#    - Different business logic (recommendations)
# 
# 3. Why limit parameter for featured?
#    - Flexible: Different pages need different counts
#    - Homepage: 10 vehicles
#    - Carousel: 5 vehicles
#    - Recommendations section: 20 vehicles
# 
# 4. Why Query with ge/le validation?
#    - Type safety: Must be integer
#    - Range validation: 1-50
#    - Prevents abuse (limit=10000)
#    - FastAPI auto-generates docs with constraints
# 
# 5. Why detailed docstrings?
#    - Auto-generated API docs (Swagger/ReDoc)
#    - Examples help frontend developers
#    - Shows expected request/response format
#    - Documents business rules
# 
# 6. Why no authentication required?
#    - Public search (like OLX, Cars24)
#    - Anyone can browse vehicles
#    - Authentication only for seller actions
#    - Contact unlock requires auth (Phase 9)
# 
# Search Endpoint Design:
# 
# Request Flow:
# 1. Client sends POST /api/v1/search/vehicles
# 2. FastAPI validates SearchRequest schema
# 3. SearchService builds query with filters
# 4. Query executes with pagination
# 5. Results converted to VehicleSearchResult
# 6. Response includes pagination metadata
# 
# Example Response:
# {
#   "success": true,
#   "message": "Found 45 vehicles",
#   "data": [
#     {
#       "id": 123,
#       "brand": "Toyota",
#       "model": "Innova",
#       "selling_price": 1850000,
#       "seller_name": "John Doe",
#       "seller_city": "Mumbai",
#       "thumbnail_url": "/static/vehicles/123/images/abc.jpg"
#     }
#   ],
#   "total_count": 45,
#   "page": 1,
#   "page_size": 20,
#   "total_pages": 3,
#   "has_next": true,
#   "has_prev": false
# }
# 
# Featured Endpoint Design:
# 
# Request Flow:
# 1. Client sends GET /api/v1/search/featured?limit=10
# 2. SearchService gets recent ACTIVE vehicles
# 3. Results converted to VehicleSearchResult
# 4. Response includes vehicle list and count
# 
# Future ML Enhancement:
# - Track user interactions (views, saves, searches)
# - Build recommendation model
# - Personalized featured vehicles
# - A/B test recommendation algorithms
# 
# Security Considerations:
# 
# 1. No seller contact exposure:
#    - VehicleSearchResult excludes phone/email
#    - Only public info: name, city, state
#    - Critical for business model
# 
# 2. Only ACTIVE listings:
#    - DRAFT listings not visible
#    - Prevents data leakage
#    - Security in service layer
# 
# 3. Rate limiting (future):
#    - Prevent scraping
#    - Protect database
#    - Use Redis for rate limiting
# 
# Performance Considerations:
# 
# 1. Eager loading in service:
#    - Prevents N+1 queries
#    - Loads seller and images together
#    - Single database round trip
# 
# 2. Pagination:
#    - Limits result set size
#    - Better response times
#    - Reduces memory usage
# 
# 3. Caching opportunities (future):
#    - Cache featured vehicles (5 min)
#    - Cache popular searches (Redis)
#    - Cache search results for common filters
# 
# Frontend Integration:
# 
# Search Page Flow:
# 1. User visits /search
# 2. Frontend shows filters (brand, price, etc.)
# 3. User applies filters
# 4. Frontend calls POST /search/vehicles
# 5. Display results with pagination
# 6. User clicks next page
# 7. Frontend calls with page=2
# 
# Homepage Flow:
# 1. User visits homepage
# 2. Frontend calls GET /search/featured?limit=10
# 3. Display featured vehicles in carousel
# 4. No filters needed, simple request
# 
# Testing Considerations:
# 
# 1. Search endpoint tests:
#    - No filters (all vehicles)
#    - Single filter (brand only)
#    - Multiple filters (brand + price range)
#    - Each sort option
#    - Pagination (page 1, 2, last)
#    - Empty results
# 
# 2. Featured endpoint tests:
#    - Default limit
#    - Custom limit
#    - No vehicles (empty database)
#    - Validation (limit > 50)
# 
# 3. Security tests:
#    - Verify no seller contact in response
#    - Verify only ACTIVE vehicles returned
#    - Verify DRAFT vehicles excluded

