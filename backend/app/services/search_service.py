"""
Search Service

Handles vehicle search, filtering, sorting, and pagination.
"""

from sqlalchemy.orm import Session, joinedload
from sqlalchemy import or_, and_, func, desc, asc
from typing import List, Tuple
from datetime import datetime, timedelta
import math

from app.models.vehicle import Vehicle, ListingStatus
from app.models.seller import SellerProfile
from app.models.document import VehicleImage
from app.schemas.search import (
    SearchRequest,
    SearchFilters,
    SortBy,
    VehicleSearchResult,
    SearchResponse,
    FeaturedVehiclesResponse,
)


class SearchService:
    """
    Service for vehicle search operations.
    
    Security: Only returns ACTIVE vehicles in public search.
    Privacy: Never exposes seller contact information (phone/email).
    """
    
    def __init__(self, db: Session):
        self.db = db
    
    def search_vehicles(self, search_request: SearchRequest) -> SearchResponse:
        """
        Search vehicles with filters, sorting, and pagination.
        
        Args:
            search_request: Search parameters including filters, sort, and pagination
        
        Returns:
            SearchResponse with results and pagination metadata
        
        Security:
            - Only returns ACTIVE listings
            - Excludes seller contact info
        """
        
        # Build base query
        query = self._build_base_query()
        
        # Apply filters
        query = self._apply_filters(query, search_request.filters)
        
        # Get total count BEFORE pagination
        total_count = query.count()
        
        # Apply sorting
        query = self._apply_sorting(query, search_request.sort_by)
        
        # Apply pagination
        offset = (search_request.page - 1) * search_request.page_size
        query = query.offset(offset).limit(search_request.page_size)
        
        # Execute query
        vehicles = query.all()
        
        # Convert to response format
        results = [self._build_search_result(vehicle) for vehicle in vehicles]
        
        # Calculate pagination metadata
        total_pages = math.ceil(total_count / search_request.page_size) if total_count > 0 else 0
        has_next = search_request.page < total_pages
        has_prev = search_request.page > 1
        
        return SearchResponse(
            success=True,
            message=f"Found {total_count} vehicles",
            data=results,
            total_count=total_count,
            page=search_request.page,
            page_size=search_request.page_size,
            total_pages=total_pages,
            has_next=has_next,
            has_prev=has_prev,
        )
    
    def get_featured_vehicles(self, limit: int = 10) -> FeaturedVehiclesResponse:
        """
        Get featured/recommended vehicles.
        
        Logic: Returns recently listed ACTIVE vehicles with images.
        Can be enhanced with ML recommendations later.
        
        Args:
            limit: Maximum number of featured vehicles
        
        Returns:
            FeaturedVehiclesResponse with featured vehicles
        """
        
        # Base query for featured vehicles
        query = (
            self.db.query(Vehicle)
            .join(SellerProfile)
            .filter(Vehicle.listing_status == ListingStatus.ACTIVE)
            .filter(Vehicle.activated_at.isnot(None))
            .order_by(desc(Vehicle.activated_at))  # Recently activated first
            .limit(limit)
        )
        
        vehicles = query.all()
        results = [self._build_search_result(vehicle) for vehicle in vehicles]
        
        return FeaturedVehiclesResponse(
            success=True,
            message="Featured vehicles retrieved successfully",
            data=results,
            total_count=len(results),
        )
    
    def _build_base_query(self):
        """
        Build base query with necessary joins and filters.
        
        Returns:
            Query object with Vehicle and SellerProfile joined
        """
        
        return (
            self.db.query(Vehicle)
            .join(SellerProfile)  # Join seller for location and name
            .options(
                joinedload(Vehicle.seller),  # Eager load seller
                joinedload(Vehicle.images),  # Eager load images for thumbnail
            )
            .filter(Vehicle.listing_status == ListingStatus.ACTIVE)  # SECURITY: Only active listings
        )
    
    def _apply_filters(self, query, filters: SearchFilters):
        """
        Apply search filters to query.
        
        Args:
            query: Base query object
            filters: SearchFilters with filter parameters
        
        Returns:
            Query with filters applied
        """
        
        # Text search (brand, model, variant)
        if filters.query:
            search_term = f"%{filters.query}%"
            query = query.filter(
                or_(
                    Vehicle.brand.ilike(search_term),
                    Vehicle.model.ilike(search_term),
                    Vehicle.variant.ilike(search_term),
                )
            )
        
        # Brand filter (exact match, case-insensitive)
        if filters.brand:
            query = query.filter(Vehicle.brand.ilike(filters.brand))
        
        # Model filter (exact match, case-insensitive)
        if filters.model:
            query = query.filter(Vehicle.model.ilike(filters.model))
        
        # Price range
        if filters.price_min is not None:
            query = query.filter(Vehicle.selling_price >= filters.price_min)
        if filters.price_max is not None:
            query = query.filter(Vehicle.selling_price <= filters.price_max)
        
        # Year range
        if filters.year_min is not None:
            query = query.filter(Vehicle.manufacturing_year >= filters.year_min)
        if filters.year_max is not None:
            query = query.filter(Vehicle.manufacturing_year <= filters.year_max)
        
        # Kilometers range
        if filters.km_min is not None:
            query = query.filter(Vehicle.kilometers_driven >= filters.km_min)
        if filters.km_max is not None:
            query = query.filter(Vehicle.kilometers_driven <= filters.km_max)
        
        # Fuel type (exact match)
        if filters.fuel_type:
            query = query.filter(Vehicle.fuel_type == filters.fuel_type.upper())
        
        # Transmission (exact match)
        if filters.transmission:
            query = query.filter(Vehicle.transmission == filters.transmission.upper())
        
        # Number of owners
        if filters.num_owners is not None:
            query = query.filter(Vehicle.num_owners == filters.num_owners)
        
        # Location filters (case-insensitive partial match)
        if filters.city:
            query = query.filter(SellerProfile.city.ilike(f"%{filters.city}%"))
        if filters.state:
            query = query.filter(SellerProfile.state.ilike(f"%{filters.state}%"))
        
        return query
    
    def _apply_sorting(self, query, sort_by: SortBy):
        """
        Apply sorting to query.
        
        Args:
            query: Query object with filters
            sort_by: SortBy enum value
        
        Returns:
            Query with sorting applied
        """
        
        if sort_by == SortBy.PRICE_LOW:
            # Lowest price first
            return query.order_by(asc(Vehicle.selling_price))
        
        elif sort_by == SortBy.PRICE_HIGH:
            # Highest price first
            return query.order_by(desc(Vehicle.selling_price))
        
        elif sort_by == SortBy.YEAR_NEW:
            # Newest vehicles first
            return query.order_by(desc(Vehicle.manufacturing_year))
        
        elif sort_by == SortBy.YEAR_OLD:
            # Oldest vehicles first
            return query.order_by(asc(Vehicle.manufacturing_year))
        
        elif sort_by == SortBy.KM_LOW:
            # Lowest kilometers first
            return query.order_by(asc(Vehicle.kilometers_driven))
        
        elif sort_by == SortBy.KM_HIGH:
            # Highest kilometers first
            return query.order_by(desc(Vehicle.kilometers_driven))
        
        elif sort_by == SortBy.RECENT:
            # Recently listed first
            return query.order_by(desc(Vehicle.activated_at))
        
        else:  # SortBy.RELEVANT (default)
            # Default: Recently activated, then by price
            return query.order_by(
                desc(Vehicle.activated_at),
                asc(Vehicle.selling_price),
            )
    
    def _build_search_result(self, vehicle: Vehicle) -> VehicleSearchResult:
        """
        Convert Vehicle model to VehicleSearchResult.
        
        Args:
            vehicle: Vehicle ORM object with seller and images loaded
        
        Returns:
            VehicleSearchResult with public information only
        
        Security:
            - Excludes seller phone and email
            - Only includes public seller info (name, city, state)
        """
        
        # Get primary image or first image
        thumbnail_url = None
        image_count = 0
        
        if vehicle.images:
            image_count = len(vehicle.images)
            # Try to get primary image first
            primary_image = next((img for img in vehicle.images if img.is_primary), None)
            if primary_image:
                thumbnail_url = primary_image.file_url
            elif vehicle.images:
                # Fallback to first image
                thumbnail_url = vehicle.images[0].file_url
        
        return VehicleSearchResult(
            # Vehicle basic info
            id=vehicle.id,
            brand=vehicle.brand,
            model=vehicle.model,
            variant=vehicle.variant,
            manufacturing_year=vehicle.manufacturing_year,
            registration_year=vehicle.registration_year,
            
            # Specifications
            fuel_type=vehicle.fuel_type.value,
            transmission=vehicle.transmission.value,
            kilometers_driven=vehicle.kilometers_driven,
            num_owners=vehicle.num_owners,
            color=vehicle.color,
            
            # Pricing
            selling_price=vehicle.selling_price,
            
            # Location (from vehicle)
            location=vehicle.location,
            
            # Seller public info (NO CONTACT)
            seller_name=vehicle.seller.full_name,
            seller_city=vehicle.seller.city,
            seller_state=vehicle.seller.state,
            # NOTE: seller.phone and seller.email are NEVER exposed here
            
            # Images
            thumbnail_url=thumbnail_url,
            image_count=image_count,
            
            # Metadata
            listed_at=vehicle.activated_at.isoformat() if vehicle.activated_at else vehicle.created_at.isoformat(),
        )


# Interview Explanation:
# ---------------------
# 
# Search Service Architecture:
# 
# 1. Why separate _build_base_query?
#    - Reusable: Both search and featured use same base
#    - Security: Ensures only ACTIVE listings returned
#    - Performance: Eager loading with joinedload
#    - Maintainability: Single place to update base query
# 
# 2. Why count BEFORE pagination?
#    - Total count needed for pagination metadata
#    - Pagination changes result set, not count
#    - User needs to know "50 out of 1000 results"
# 
# 3. Why ILIKE for text search?
#    - Case-insensitive search (Toyota = toyota = TOYOTA)
#    - PostgreSQL specific (use LIKE for other DBs)
#    - Better UX: Users don't need exact case
# 
# 4. Why OR for query search?
#    - Search across brand, model, variant
#    - Example: "Innova" matches model
#    - Example: "Crysta" matches variant
#    - Flexible search
# 
# 5. Why separate price_min and price_max?
#    - Flexible: Can set only min, only max, or both
#    - Better UX: "Under 10 lakhs" (only max)
#    - Better UX: "Above 5 lakhs" (only min)
# 
# 6. Why eager loading with joinedload?
#    - Prevents N+1 queries
#    - Loads seller and images in single query
#    - Performance: 1 query vs 100+ queries
# 
# 7. Why math.ceil for total_pages?
#    - 45 results ÷ 20 per page = 2.25 → 3 pages
#    - Always round up
#    - Last page may be partial
# 
# 8. Why has_next and has_prev?
#    - Frontend can enable/disable buttons
#    - Better UX than calculating client-side
#    - Clear API contract
# 
# 9. Featured vehicles logic:
#    - Currently: Recently activated vehicles
#    - Future: ML recommendations based on user behavior
#    - Easy to swap out algorithm
# 
# 10. Security - Contact Exposure:
#     - Vehicle search results NEVER include seller phone
#     - Only public info: name, city, state
#     - Contact requires subscription unlock (Phase 9)
#     - Critical for business model
# 
# Sort Options Implementation:
# 
# - PRICE_LOW: asc(selling_price) - Budget buyers
# - PRICE_HIGH: desc(selling_price) - Luxury buyers
# - YEAR_NEW: desc(manufacturing_year) - Latest models
# - YEAR_OLD: asc(manufacturing_year) - Vintage/budget
# - KM_LOW: asc(kilometers_driven) - Low mileage
# - KM_HIGH: desc(kilometers_driven) - High mileage OK
# - RECENT: desc(activated_at) - Latest listings
# - RELEVANT: Default multi-field sort
# 
# Performance Considerations:
# 
# 1. Indexes needed (already have):
#    - listing_status (filter ACTIVE)
#    - brand, model (filter + search)
#    - selling_price (sort + filter)
#    - manufacturing_year (sort + filter)
#    - kilometers_driven (sort + filter)
#    - fuel_type, transmission (filter)
# 
# 2. Query optimization:
#    - Eager loading prevents N+1
#    - Count before pagination
#    - Limit results with page_size
# 
# 3. Future improvements:
#    - Full-text search with Elasticsearch
#    - Caching popular searches with Redis
#    - Search analytics for recommendations

