"""
Vehicle Service

Business logic for vehicle CRUD operations.
"""

from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func
from fastapi import HTTPException, status
from typing import Optional, List
from datetime import datetime

from app.models.vehicle import Vehicle, ListingStatus
from app.models.seller import SellerProfile
from app.models.document import VehicleImage, VehicleDocument
from app.schemas.vehicle import (
    VehicleCreateRequest,
    VehicleUpdateRequest,
    VehicleDetailResponse,
    VehicleListItem,
    VehicleListResponse,
    VehicleStatusUpdate,
)


class VehicleService:
    """Service for vehicle operations."""
    
    # ==================== CREATE OPERATIONS ====================
    
    @staticmethod
    def create_vehicle(
        user_id: int,
        vehicle_data: VehicleCreateRequest,
        db: Session
    ) -> VehicleDetailResponse:
        """
        Create a new vehicle listing.
        
        Creates vehicle in DRAFT status. Seller can submit for verification later.
        
        Args:
            user_id: ID of the seller (authenticated user)
            vehicle_data: Vehicle information
            db: Database session
            
        Returns:
            VehicleDetailResponse: Created vehicle details
            
        Raises:
            HTTPException: If seller profile not found or registration number duplicate
        """
        # Get seller profile
        seller_profile = db.query(SellerProfile).filter(
            SellerProfile.user_id == user_id
        ).first()
        
        if not seller_profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Seller profile not found"
            )
        
        # Check for duplicate registration number
        if vehicle_data.registration_number:
            existing = db.query(Vehicle).filter(
                Vehicle.registration_number == vehicle_data.registration_number
            ).first()
            
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="A vehicle with this registration number already exists"
                )
        
        # Create vehicle
        vehicle = Vehicle(
            seller_id=seller_profile.id,
            brand=vehicle_data.brand,
            model=vehicle_data.model,
            variant=vehicle_data.variant,
            manufacturing_year=vehicle_data.manufacturing_year,
            registration_year=vehicle_data.registration_year,
            registration_number=vehicle_data.registration_number,
            fuel_type=vehicle_data.fuel_type,
            transmission=vehicle_data.transmission,
            kilometers_driven=vehicle_data.kilometers_driven,
            num_owners=vehicle_data.num_owners,
            color=vehicle_data.color,
            selling_price=vehicle_data.selling_price,
            location=vehicle_data.location,
            engine_condition=vehicle_data.engine_condition,
            exterior_condition=vehicle_data.exterior_condition,
            interior_condition=vehicle_data.interior_condition,
            accident_history=vehicle_data.accident_history,
            service_history=vehicle_data.service_history,
            modifications=vehicle_data.modifications,
            description=vehicle_data.description,
            listing_status=ListingStatus.DRAFT
        )
        
        try:
            db.add(vehicle)
            db.commit()
            db.refresh(vehicle)
            
            # Return with seller info
            return VehicleService._build_detail_response(vehicle, seller_profile, db)
        
        except Exception as e:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to create vehicle: {str(e)}"
            )
    
    # ==================== READ OPERATIONS ====================
    
    @staticmethod
    def get_vehicle_by_id(
        vehicle_id: int,
        db: Session,
        user_id: Optional[int] = None
    ) -> VehicleDetailResponse:
        """
        Get vehicle by ID.
        
        Public can view ACTIVE listings.
        Sellers can view their own vehicles in any status.
        
        Args:
            vehicle_id: ID of the vehicle
            db: Database session
            user_id: ID of requesting user (optional for public access)
            
        Returns:
            VehicleDetailResponse: Vehicle details
            
        Raises:
            HTTPException: If vehicle not found or access denied
        """
        # Get vehicle with seller info
        vehicle = db.query(Vehicle).filter(
            Vehicle.id == vehicle_id
        ).first()
        
        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Vehicle not found"
            )
        
        # Get seller profile
        seller_profile = db.query(SellerProfile).filter(
            SellerProfile.id == vehicle.seller_id
        ).first()
        
        # Authorization check
        if user_id:
            # Authenticated user - check if owner
            if seller_profile and seller_profile.user_id == user_id:
                # Owner can see any status
                return VehicleService._build_detail_response(vehicle, seller_profile, db)
        
        # Public access - only ACTIVE listings
        if vehicle.listing_status != ListingStatus.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Vehicle not found or not available"
            )
        
        return VehicleService._build_detail_response(vehicle, seller_profile, db)
    
    @staticmethod
    def get_vehicles_by_seller(
        user_id: int,
        db: Session
    ) -> VehicleListResponse:
        """
        Get all vehicles for a seller.
        
        Args:
            user_id: ID of the seller (authenticated user)
            db: Database session
            
        Returns:
            VehicleListResponse: List of seller's vehicles
        """
        # Get seller profile
        seller_profile = db.query(SellerProfile).filter(
            SellerProfile.user_id == user_id
        ).first()
        
        if not seller_profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Seller profile not found"
            )
        
        # Get all vehicles
        vehicles = db.query(Vehicle).filter(
            Vehicle.seller_id == seller_profile.id
        ).order_by(Vehicle.created_at.desc()).all()
        
        # Build list items
        vehicle_list = [
            VehicleService._build_list_item(v, seller_profile, db)
            for v in vehicles
        ]
        
        return VehicleListResponse(
            total_count=len(vehicle_list),
            vehicles=vehicle_list
        )
    
    # ==================== UPDATE OPERATIONS ====================
    
    @staticmethod
    def update_vehicle(
        vehicle_id: int,
        user_id: int,
        vehicle_data: VehicleUpdateRequest,
        db: Session
    ) -> VehicleDetailResponse:
        """
        Update vehicle information.
        
        Only owner can update. Some fields may be restricted based on status.
        
        Args:
            vehicle_id: ID of the vehicle
            user_id: ID of the seller (authenticated user)
            vehicle_data: Updated vehicle information
            db: Database session
            
        Returns:
            VehicleDetailResponse: Updated vehicle details
            
        Raises:
            HTTPException: If vehicle not found or not owned
        """
        # Get vehicle
        vehicle = db.query(Vehicle).filter(
            Vehicle.id == vehicle_id
        ).first()
        
        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Vehicle not found"
            )
        
        # Get seller profile
        seller_profile = db.query(SellerProfile).filter(
            SellerProfile.id == vehicle.seller_id
        ).first()
        
        # Verify ownership
        if not seller_profile or seller_profile.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to update this vehicle"
            )
        
        # Check if updates allowed based on status
        if vehicle.listing_status in [ListingStatus.SOLD, ListingStatus.REMOVED]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot update vehicle in {vehicle.listing_status} status"
            )
        
        # Check for duplicate registration number if being updated
        if vehicle_data.registration_number and vehicle_data.registration_number != vehicle.registration_number:
            existing = db.query(Vehicle).filter(
                Vehicle.registration_number == vehicle_data.registration_number,
                Vehicle.id != vehicle_id
            ).first()
            
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="A vehicle with this registration number already exists"
                )
        
        # Update only provided fields
        update_data = vehicle_data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(vehicle, field, value)
        
        vehicle.updated_at = datetime.utcnow()
        
        try:
            db.commit()
            db.refresh(vehicle)
            return VehicleService._build_detail_response(vehicle, seller_profile, db)
        
        except Exception as e:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to update vehicle: {str(e)}"
            )
    
    @staticmethod
    def change_vehicle_status(
        vehicle_id: int,
        user_id: int,
        status_update: VehicleStatusUpdate,
        db: Session
    ) -> VehicleDetailResponse:
        """
        Change vehicle listing status.
        
        Validates status transitions and permissions.
        
        Args:
            vehicle_id: ID of the vehicle
            user_id: ID of the seller (authenticated user)
            status_update: New status and reason
            db: Database session
            
        Returns:
            VehicleDetailResponse: Updated vehicle details
            
        Raises:
            HTTPException: If invalid transition or not authorized
        """
        # Get vehicle
        vehicle = db.query(Vehicle).filter(
            Vehicle.id == vehicle_id
        ).first()
        
        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Vehicle not found"
            )
        
        # Get seller profile
        seller_profile = db.query(SellerProfile).filter(
            SellerProfile.id == vehicle.seller_id
        ).first()
        
        # Verify ownership
        if not seller_profile or seller_profile.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to update this vehicle"
            )
        
        # Validate status transition
        new_status = status_update.new_status
        current_status = vehicle.listing_status
        
        # Define allowed transitions for seller
        allowed_transitions = {
            ListingStatus.DRAFT: [ListingStatus.PENDING_VERIFICATION, ListingStatus.REMOVED],
            ListingStatus.PENDING_VERIFICATION: [ListingStatus.DRAFT],
            ListingStatus.PENDING_APPROVAL: [ListingStatus.DRAFT],
            ListingStatus.ACTIVE: [ListingStatus.REMOVED],
            ListingStatus.REJECTED: [ListingStatus.DRAFT],
            ListingStatus.SUSPENDED: [],
            ListingStatus.EXPIRED: [],
            ListingStatus.SOLD: [],
            ListingStatus.REMOVED: []
        }
        
        if new_status not in allowed_transitions.get(current_status, []):
            # Convert new_status to string for error message
            new_status_str = new_status.value if hasattr(new_status, 'value') else new_status
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot transition from {current_status} to {new_status_str}"
            )
        
        # Update status
        vehicle.listing_status = new_status
        
        # Update timestamp based on status
        if new_status == ListingStatus.PENDING_VERIFICATION:
            vehicle.submitted_at = datetime.utcnow()
        
        vehicle.updated_at = datetime.utcnow()
        
        try:
            db.commit()
            db.refresh(vehicle)
            return VehicleService._build_detail_response(vehicle, seller_profile, db)
        
        except Exception as e:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to update status: {str(e)}"
            )
    
    # ==================== DELETE OPERATIONS ====================
    
    @staticmethod
    def delete_vehicle(
        vehicle_id: int,
        user_id: int,
        db: Session
    ) -> dict:
        """
        Delete vehicle listing.
        
        Only allowed for DRAFT status. Use REMOVED status for other cases.
        
        Args:
            vehicle_id: ID of the vehicle
            user_id: ID of the seller (authenticated user)
            db: Database session
            
        Returns:
            dict: Success message
            
        Raises:
            HTTPException: If vehicle not found, not owned, or cannot be deleted
        """
        # Get vehicle
        vehicle = db.query(Vehicle).filter(
            Vehicle.id == vehicle_id
        ).first()
        
        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Vehicle not found"
            )
        
        # Get seller profile
        seller_profile = db.query(SellerProfile).filter(
            SellerProfile.id == vehicle.seller_id
        ).first()
        
        # Verify ownership
        if not seller_profile or seller_profile.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to delete this vehicle"
            )
        
        # Only allow deletion of DRAFT status
        if vehicle.listing_status != ListingStatus.DRAFT:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot delete vehicle in {vehicle.listing_status} status. Use REMOVED status instead."
            )
        
        try:
            db.delete(vehicle)
            db.commit()
            return {"message": "Vehicle deleted successfully"}
        
        except Exception as e:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to delete vehicle: {str(e)}"
            )
    
    # ==================== HELPER METHODS ====================
    
    @staticmethod
    def _build_detail_response(
        vehicle: Vehicle,
        seller_profile: SellerProfile,
        db: Session
    ) -> VehicleDetailResponse:
        """
        Build detailed vehicle response with seller info and counts.
        
        Args:
            vehicle: Vehicle model
            seller_profile: Seller profile model
            db: Database session
            
        Returns:
            VehicleDetailResponse: Complete vehicle details
        """
        # Count images and documents
        image_count = db.query(func.count(VehicleImage.id)).filter(
            VehicleImage.vehicle_id == vehicle.id
        ).scalar() or 0
        
        document_count = db.query(func.count(VehicleDocument.id)).filter(
            VehicleDocument.vehicle_id == vehicle.id
        ).scalar() or 0
        
        return VehicleDetailResponse(
            id=vehicle.id,
            seller_id=vehicle.seller_id,
            brand=vehicle.brand,
            model=vehicle.model,
            variant=vehicle.variant,
            manufacturing_year=vehicle.manufacturing_year,
            registration_year=vehicle.registration_year,
            registration_number=vehicle.registration_number,
            fuel_type=vehicle.fuel_type,
            transmission=vehicle.transmission,
            kilometers_driven=vehicle.kilometers_driven,
            num_owners=vehicle.num_owners,
            color=vehicle.color,
            selling_price=vehicle.selling_price,
            location=vehicle.location,
            engine_condition=vehicle.engine_condition if vehicle.engine_condition else None,
            exterior_condition=vehicle.exterior_condition if vehicle.exterior_condition else None,
            interior_condition=vehicle.interior_condition if vehicle.interior_condition else None,
            accident_history=vehicle.accident_history,
            service_history=vehicle.service_history,
            modifications=vehicle.modifications,
            description=vehicle.description,
            listing_status=vehicle.listing_status,
            created_at=vehicle.created_at,
            updated_at=vehicle.updated_at,
            submitted_at=vehicle.submitted_at,
            approved_at=vehicle.approved_at,
            activated_at=vehicle.activated_at,
            sold_at=vehicle.sold_at,
            seller_name=seller_profile.full_name,
            seller_city=seller_profile.city,
            seller_state=seller_profile.state,
            image_count=image_count,
            document_count=document_count
        )
    
    @staticmethod
    def _build_list_item(
        vehicle: Vehicle,
        seller_profile: SellerProfile,
        db: Session
    ) -> VehicleListItem:
        """
        Build lightweight vehicle list item.
        
        Args:
            vehicle: Vehicle model
            seller_profile: Seller profile model
            db: Database session
            
        Returns:
            VehicleListItem: Lightweight vehicle info
        """
        # Get first image URL if available
        first_image = db.query(VehicleImage).filter(
            VehicleImage.vehicle_id == vehicle.id
        ).order_by(VehicleImage.image_order).first()
        
        thumbnail_url = first_image.image_url if first_image else None
        
        return VehicleListItem(
            id=vehicle.id,
            brand=vehicle.brand,
            model=vehicle.model,
            variant=vehicle.variant,
            manufacturing_year=vehicle.manufacturing_year,
            kilometers_driven=vehicle.kilometers_driven,
            fuel_type=vehicle.fuel_type,
            transmission=vehicle.transmission,
            selling_price=vehicle.selling_price,
            location=vehicle.location,
            listing_status=vehicle.listing_status,
            created_at=vehicle.created_at,
            seller_city=seller_profile.city,
            seller_state=seller_profile.state,
            thumbnail_url=thumbnail_url
        )


# Interview Explanation:
# ---------------------
# 
# 1. Why separate service from router?
#    - Business logic separate from HTTP layer
#    - Reusable (can call from other services)
#    - Easier to test (no HTTP mocking needed)
#    - Clean separation of concerns
# 
# 2. create_vehicle always DRAFT:
#    - Seller can edit before submitting
#    - Prevents incomplete listings going live
#    - Clear workflow: DRAFT → submit → verify → approve → pay → ACTIVE
# 
# 3. Duplicate registration number check:
#    - Each vehicle unique by registration
#    - Prevents fraud (same vehicle listed twice)
#    - Check in create AND update
# 
# 4. get_vehicle_by_id authorization:
#    - Public: Only ACTIVE listings
#    - Owner: Any status (can see own DRAFT, REJECTED, etc.)
#    - Security: Others can't see non-ACTIVE listings
# 
# 5. update_vehicle restrictions:
#    - Cannot update SOLD or REMOVED
#    - Makes sense: Sold cars shouldn't change
#    - REMOVED cars are archived
# 
# 6. Partial updates (exclude_unset=True):
#    - Only update provided fields
#    - Frontend can send just {"selling_price": 1800000}
#    - PATCH semantics via PUT
# 
# 7. change_vehicle_status transitions:
#    - allowed_transitions dict defines rules
#    - DRAFT → PENDING_VERIFICATION (seller submits)
#    - DRAFT → REMOVED (seller cancels)
#    - REJECTED → DRAFT (seller can resubmit)
#    - Prevents invalid transitions
# 
# 8. delete_vehicle only for DRAFT:
#    - Permanent deletion only if never submitted
#    - Other statuses: use REMOVED (soft delete)
#    - Preserves history for financial records
# 
# 9. _build_detail_response helper:
#    - Count images/documents separately
#    - Populate seller info
#    - Convert enums to strings
#    - Reusable across methods
# 
# 10. _build_list_item helper:
#     - Lightweight for lists
#     - Includes thumbnail (first image)
#     - Seller location (no contact)
#     - Performance: Don't load full details
# 
# 11. Why check seller_profile.user_id == user_id?
#     - Ownership verification
#     - seller_id is profile ID, not user ID
#     - Need to join through profile to user
# 
# 12. submitted_at timestamp:
#     - Set when status changes to PENDING_VERIFICATION
#     - Tracks when seller submitted
#     - Useful for SLA tracking
# 
# 13. Error handling pattern:
#     - Try-except on db operations
#     - db.rollback() on failure
#     - HTTPException with appropriate status codes
#     - User-friendly error messages
# 
# 14. Why raise 404 for non-ACTIVE if not owner?
#     - Security through obscurity
#     - Don't reveal existence of private listings
#     - Consistent with "not found"
# 
# 15. func.count() for image/document count:
#     - Database aggregation (fast)
#     - Single query
#     - Don't load all images just to count

