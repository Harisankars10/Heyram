"""
Favourites Router
Handles saved vehicles (favourites) for buyers.

Interview Explanation:
- Simple bookmark/favorite feature for buyers
- Prevents duplicates at database level (unique constraint)
- Shows vehicle status (ACTIVE, SOLD, EXPIRED)
- Only buyers can save vehicles
- Cannot save non-existent vehicles
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from typing import List

from app.core.dependencies import get_db, require_buyer
from app.models.user import User
from app.models.vehicle import Vehicle, ListingStatus
from app.models.subscription import SavedVehicle
from app.schemas.buyer import SavedVehicleInfo, SavedVehiclesResponse

router = APIRouter(prefix="/favourites", tags=["Favourites"])


@router.get(
    "/",
    response_model=SavedVehiclesResponse,
    summary="Get all saved vehicles",
    description="Retrieve all vehicles saved by the authenticated buyer with current status",
)
def get_saved_vehicles(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_buyer),
) -> SavedVehiclesResponse:
    """
    Get all saved vehicles for the authenticated buyer.
    
    Returns:
    - List of saved vehicles with current status
    - Shows if vehicle is SOLD, EXPIRED, or ACTIVE
    - Includes basic vehicle info and public seller location
    - NO seller contact information (phone protected)
    
    Interview Points:
    - JOIN saved_vehicles with vehicles and seller_profiles
    - Orders by saved_at DESC (most recent first)
    - Shows vehicle status changes (may be SOLD after saving)
    - Preserves saved vehicles even if status changes
    """
    # Get buyer profile
    buyer = db.query(User).filter(User.id == current_user.id).first()
    if not buyer or not buyer.buyer_profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Buyer profile not found"
        )
    
    buyer_id = buyer.buyer_profile.id
    
    # Get saved vehicles with vehicle and seller data
    saved_vehicles = (
        db.query(SavedVehicle)
        .filter(SavedVehicle.buyer_id == buyer_id)
        .order_by(SavedVehicle.saved_at.desc())
        .all()
    )
    
    # Build response
    vehicle_list = []
    for saved in saved_vehicles:
        vehicle = saved.vehicle
        seller = vehicle.seller
        
        vehicle_info = SavedVehicleInfo(
            id=vehicle.id,
            brand=vehicle.brand,
            model=vehicle.model,
            variant=vehicle.variant,
            manufacturing_year=vehicle.manufacturing_year,
            registration_year=vehicle.registration_year,
            fuel_type=vehicle.fuel_type,
            transmission_type=vehicle.transmission,
            kilometers_driven=vehicle.kilometers_driven,
            selling_price=vehicle.selling_price,
            status=vehicle.listing_status,
            city=seller.city,
            state=seller.state,
            saved_at=saved.saved_at,
        )
        vehicle_list.append(vehicle_info)
    
    return SavedVehiclesResponse(
        saved_vehicles=vehicle_list,
        total_count=len(vehicle_list)
    )


@router.post(
    "/{vehicle_id}",
    status_code=status.HTTP_201_CREATED,
    response_model=dict,
    summary="Save a vehicle to favourites",
    description="Add a vehicle to the buyer's saved/favourites list",
)
def save_vehicle(
    vehicle_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_buyer),
) -> dict:
    """
    Save a vehicle to the buyer's favourites list.
    
    Business Rules:
    - Only buyers can save vehicles
    - Vehicle must exist and be ACTIVE
    - Cannot save the same vehicle twice (database unique constraint)
    - Returns 409 Conflict if already saved
    
    Interview Points:
    - Database unique constraint: (buyer_id, vehicle_id)
    - IntegrityError caught for duplicate attempts
    - Validates vehicle exists before saving
    - Only ACTIVE vehicles can be saved (buyers shouldn't save drafts)
    """
    # Get buyer profile
    buyer = db.query(User).filter(User.id == current_user.id).first()
    if not buyer or not buyer.buyer_profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Buyer profile not found"
        )
    
    buyer_id = buyer.buyer_profile.id
    
    # Check vehicle exists and is ACTIVE
    vehicle = db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
    if not vehicle:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Vehicle not found"
        )
    
    # Only allow saving ACTIVE vehicles
    if vehicle.listing_status != ListingStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot save vehicle with status {vehicle.listing_status.value}. Only ACTIVE vehicles can be saved."
        )
    
    # Try to save vehicle
    try:
        saved_vehicle = SavedVehicle(
            buyer_id=buyer_id,
            vehicle_id=vehicle_id
        )
        db.add(saved_vehicle)
        db.commit()
        
        return {
            "success": True,
            "message": "Vehicle saved to favourites",
            "vehicle_id": vehicle_id
        }
    
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Vehicle already saved to favourites"
        )


@router.delete(
    "/{vehicle_id}",
    status_code=status.HTTP_200_OK,
    response_model=dict,
    summary="Remove a vehicle from favourites",
    description="Remove a saved vehicle from the buyer's favourites list",
)
def remove_saved_vehicle(
    vehicle_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_buyer),
) -> dict:
    """
    Remove a vehicle from the buyer's saved list.
    
    Business Rules:
    - Only buyers can remove saved vehicles
    - Can only remove vehicles they have saved
    - Returns 404 if vehicle not in saved list
    
    Interview Points:
    - DELETE operation requires ownership check (buyer_id match)
    - Returns clear error if not saved
    - Soft delete not needed (simple remove from list)
    """
    # Get buyer profile
    buyer = db.query(User).filter(User.id == current_user.id).first()
    if not buyer or not buyer.buyer_profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Buyer profile not found"
        )
    
    buyer_id = buyer.buyer_profile.id
    
    # Find saved vehicle record
    saved_vehicle = (
        db.query(SavedVehicle)
        .filter(
            SavedVehicle.buyer_id == buyer_id,
            SavedVehicle.vehicle_id == vehicle_id
        )
        .first()
    )
    
    if not saved_vehicle:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Vehicle not found in your saved list"
        )
    
    # Remove from saved list
    db.delete(saved_vehicle)
    db.commit()
    
    return {
        "success": True,
        "message": "Vehicle removed from favourites",
        "vehicle_id": vehicle_id
    }


"""
Interview Summary - Favourites Feature:

1. **Simple Bookmark Feature**:
   - Buyers can save vehicles they're interested in
   - Similar to e-commerce "wishlist" or "favorites"
   - Quick access to saved vehicles

2. **Duplicate Prevention**:
   - Database unique constraint: (buyer_id, vehicle_id)
   - IntegrityError caught → 409 Conflict response
   - Prevents multiple saves of same vehicle

3. **Status Awareness**:
   - Shows current vehicle status (ACTIVE, SOLD, EXPIRED)
   - Vehicle may change status after being saved
   - Buyer can see if saved vehicle was sold

4. **Authorization**:
   - require_buyer dependency on all endpoints
   - Only authenticated buyers can save vehicles
   - Each buyer sees only their own saved vehicles

5. **Business Rules**:
   - Can only save ACTIVE vehicles (not DRAFT, REMOVED, etc.)
   - Saved vehicles persist even if status changes later
   - Removing requires vehicle to be in saved list

6. **Contact Protection**:
   - SavedVehicleInfo schema shows city/state only
   - NO phone number or email in saved list
   - Contact info only via subscription unlock (Phase 9)

7. **Database Design**:
   - saved_vehicles table with foreign keys
   - buyer_id → buyer_profiles
   - vehicle_id → vehicles
   - saved_at timestamp for ordering

8. **Response Format**:
   - GET returns list with total_count
   - POST returns success confirmation
   - DELETE returns success confirmation
   - Consistent error responses (404, 409, 400)
"""
