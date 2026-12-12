"""
Search Service

Handles vehicle search, filtering, sorting, and pagination.
"""

from sqlalchemy.orm import Session, joinedload
from sqlalchemy import or_, and_, func, desc, asc
from typing import List, Tuple, Optional, Dict, Any
from datetime import datetime, timedelta
import math
import re

from app.core.config import settings
from app.models.vehicle import Vehicle, ListingStatus
from app.models.seller import SellerProfile
from app.models.document import VehicleImage
from app.services.groq_client import GroqAIClient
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
            primary_image = next((img for img in vehicle.images if img.is_primary), None)
            if primary_image:
                thumbnail_url = primary_image.image_url
            elif vehicle.images:
                thumbnail_url = vehicle.images[0].image_url
        
        return VehicleSearchResult(
            # Vehicle basic info
            id=vehicle.id,
            brand=vehicle.brand,
            model=vehicle.model,
            variant=vehicle.variant,
            manufacturing_year=vehicle.manufacturing_year,
            registration_year=vehicle.registration_year,
            
            # Specifications
            fuel_type=vehicle.fuel_type,
            transmission=vehicle.transmission,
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

    def parse_natural_language_query(self, query_text: str) -> SearchFilters:
        """Convert a natural-language search query into structured SearchFilters."""
        text = (query_text or "").strip()
        lower = text.lower()
        filters = SearchFilters()

        # Fuel type detection
        for fuel in ["petrol", "diesel", "electric", "hybrid", "cng"]:
            if re.search(rf"\b{fuel}\b", lower):
                filters.fuel_type = fuel.upper()
                break

        # Transmission detection
        if re.search(r"\bautomatic\b|\bauto\b|\bcvt\b|\bamt\b|\bdct\b", lower):
            filters.transmission = "AUTOMATIC"
        elif re.search(r"\bmanual\b", lower):
            filters.transmission = "MANUAL"

        # Price detection: "under 10 lakhs", "below 500000", "between 5 and 10 lakh"
        under_lakh = re.search(r"(?:under|below|less than|max)\s+(\d+(?:\.\d+)?)\s*(?:lakh|lakhs|lac|lacs)\b", lower)
        under_num = re.search(r"(?:under|below|less than|max)\s+(?:rs\.?|inr|₹)?\s*(\d{5,8})\b", lower)
        above_lakh = re.search(r"(?:above|over|min|more than)\s+(\d+(?:\.\d+)?)\s*(?:lakh|lakhs|lac|lacs)\b", lower)
        if under_lakh:
            filters.price_max = int(float(under_lakh.group(1)) * 100000)
        elif under_num:
            filters.price_max = int(under_num.group(1))
        if above_lakh:
            filters.price_min = int(float(above_lakh.group(1)) * 100000)

        # Year detection: "2020+", "after 2019", "from 2018"
        year_match = re.search(r"\b(20\d{2}|199\d)\b", lower)
        if year_match:
            yr = int(year_match.group(1))
            if "before" in lower or "older" in lower:
                filters.year_max = yr
            else:
                filters.year_min = yr

        # Owner count detection
        if re.search(r"\b(?:first|1st|single)\s+owner\b", lower):
            filters.num_owners = 1
        elif re.search(r"\b(?:second|2nd)\s+owner\b", lower):
            filters.num_owners = 2

        # City extraction: "in Mumbai", "at Bangalore"
        city_match = re.search(r"\bin\s+([a-zA-Z]{3,30})\b", lower)
        if city_match:
            candidate = city_match.group(1).strip()
            if candidate not in {"good", "excellent", "fair", "petrol", "diesel", "automatic", "manual"}:
                filters.city = candidate.title()

        # Brand matching
        known_brands = ["maruti suzuki", "maruti", "hyundai", "honda", "toyota", "tata", "mahindra", "kia", "bmw", "audi", "mercedes"]
        for brand in known_brands:
            if re.search(rf"\b{re.escape(brand)}\b", lower):
                filters.brand = "Maruti Suzuki" if brand == "maruti" else brand.title()
                break

        return filters

    def parse_natural_language_with_groq(self, query_text: str) -> Tuple[SearchFilters, SortBy]:
        """Use Groq JSON mode to extract structured vehicle filters from natural language."""
        groq = GroqAIClient()
        groq.ensure_configured()

        prompt = (
            "Convert this car marketplace search query into structured filter JSON. "
            "Use null for unmentioned fields, convert lakhs/crores to integer INR (1 lakh = 100000, 1 crore = 10000000), "
            "and respond ONLY as valid JSON. Only set 'query' to a single variant/trim keyword if needed; leave 'query' null when brand or model already captures the vehicle name.\n"
            "{\n"
            '  "query": string or null,\n'
            '  "brand": string or null,\n'
            '  "model": string or null,\n'
            '  "price_min": int or null,\n'
            '  "price_max": int or null,\n'
            '  "year_min": int or null,\n'
            '  "year_max": int or null,\n'
            '  "km_min": int or null,\n'
            '  "km_max": int or null,\n'
            '  "fuel_type": "PETROL"|"DIESEL"|"CNG"|"ELECTRIC"|"HYBRID"|null,\n'
            '  "transmission": "MANUAL"|"AUTOMATIC"|"AMT"|"CVT"|"DCT"|null,\n'
            '  "num_owners": int or null,\n'
            '  "city": string or null,\n'
            '  "state": string or null,\n'
            '  "sort_by": "price_low"|"price_high"|"year_new"|"year_old"|"km_low"|"km_high"|"recent"|"relevant"\n'
            "}\n"
            f"User query: {query_text}"
        )
        parsed, _ = groq.chat_json(messages=[{"role": "user", "content": prompt}], max_tokens=600)

        allowed_fuels = {"PETROL", "DIESEL", "CNG", "ELECTRIC", "HYBRID"}
        allowed_trans = {"MANUAL", "AUTOMATIC", "AMT", "CVT", "DCT"}
        fuel = str(parsed.get("fuel_type") or "").strip().upper()
        trans = str(parsed.get("transmission") or "").strip().upper()

        def _opt_int(val: Any, minimum: int = 0, maximum: Optional[int] = None) -> Optional[int]:
            if val is None:
                return None
            try:
                num = int(round(float(val)))
            except (TypeError, ValueError):
                return None
            if num < minimum or (maximum is not None and num > maximum):
                return None
            return num

        def _opt_str(val: Any, max_len: int) -> Optional[str]:
            if not val:
                return None
            s = str(val).strip()
            return s[:max_len] if s else None

        brand_val = _opt_str(parsed.get("brand"), 50)
        model_val = _opt_str(parsed.get("model"), 50)
        query_val = _opt_str(parsed.get("query"), 200)
        if query_val and (brand_val or model_val):
            combined = f"{brand_val or ''} {model_val or ''}".strip().lower()
            if query_val.lower() in {
                (brand_val or "").lower(),
                (model_val or "").lower(),
                combined,
                (query_text or "").strip().lower(),
            } or len(query_val.split()) > 2:
                query_val = None

        filters = SearchFilters(
            query=query_val,
            brand=brand_val,
            model=model_val,
            price_min=_opt_int(parsed.get("price_min"), minimum=0),
            price_max=_opt_int(parsed.get("price_max"), minimum=0),
            year_min=_opt_int(parsed.get("year_min"), minimum=1900, maximum=2100),
            year_max=_opt_int(parsed.get("year_max"), minimum=1900, maximum=2100),
            km_min=_opt_int(parsed.get("km_min"), minimum=0),
            km_max=_opt_int(parsed.get("km_max"), minimum=0),
            fuel_type=fuel if fuel in allowed_fuels else None,
            transmission=trans if trans in allowed_trans else None,
            num_owners=_opt_int(parsed.get("num_owners"), minimum=1, maximum=10),
            city=_opt_str(parsed.get("city"), 100),
            state=_opt_str(parsed.get("state"), 100),
        )
        raw_sort = str(parsed.get("sort_by") or "relevant").strip().lower()
        try:
            suggested_sort = SortBy(raw_sort)
        except ValueError:
            suggested_sort = SortBy.RELEVANT
        return filters, suggested_sort

    def natural_language_search(
        self,
        query_text: str,
        sort_by: SortBy = SortBy.RELEVANT,
        page: int = 1,
        page_size: int = 20,
    ) -> Dict[str, Any]:
        """Parse natural language query, execute structured search, and return results + interpreted filters."""
        if not settings.USE_MOCK_AI:
            interpreted_filters, suggested_sort = self.parse_natural_language_with_groq(query_text)
            effective_sort = sort_by if sort_by != SortBy.RELEVANT else suggested_sort
            is_mock = False
        else:
            interpreted_filters = self.parse_natural_language_query(query_text)
            effective_sort = sort_by
            is_mock = True

        search_res = self.search_vehicles(
            SearchRequest(filters=interpreted_filters, sort_by=effective_sort, page=page, page_size=page_size)
        )
        return {
            "is_mock": is_mock,
            "raw_query": query_text,
            "interpreted_filters": interpreted_filters.model_dump(exclude_none=True),
            "search_results": search_res.model_dump(),
        }
