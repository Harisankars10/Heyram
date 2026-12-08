"""
Buyer Profile Router

Endpoints for buyer profile management.
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, require_buyer
from app.models.user import User
from app.services.user_service import UserService
from app.schemas.buyer import (
    BuyerProfileUpdateRequest,
    BuyerProfileResponseDetailed,
    BuyerSubscriptionStatus,
    UnlockedContactsResponse,
    SavedVehiclesResponse,
)
from app.utils.response import success_response


router = APIRouter(tags=["Buyers"])


@router.get(
    "/profile",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Get buyer profile",
    description="""
    Get the authenticated buyer's profile information.
    
    **Returns:**
    - Full profile details including:
      - Full name, phone
      - Preferred brands (comma-separated)
      - Budget range (min and max)
      - Preferred fuel type
    - Profile timestamps
    
    **Authorization:**
    - Requires BUYER role
    - Only returns own profile
    
    **Use Cases:**
    - Profile viewing
    - Account settings
    - Preference management
    """
)
async def get_buyer_profile(
    current_user: User = Depends(require_buyer),
    db: Session = Depends(get_db)
):
    """
    Get buyer's own profile.
    
    Returns complete profile information.
    Only accessible by the buyer themselves.
    """
    profile = UserService.get_buyer_profile(current_user.id, db)
    
    return success_response(
        data=profile.model_dump(),
        message="Profile retrieved successfully"
    )


@router.put(
    "/profile",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Update buyer profile",
    description="""
    Update the authenticated buyer's profile information.
    
    **Accepts (all optional):**
    - full_name: Buyer's full name (2-255 chars)
    - phone: Phone number (10+ digits, digits only)
    - preferred_brands: Comma-separated brand list (e.g., "Toyota, Honda, Maruti")
    - budget_min: Minimum budget in rupees (non-negative)
    - budget_max: Maximum budget in rupees (must be > budget_min)
    - preferred_fuel_type: Preferred fuel type (PETROL, DIESEL, CNG, ELECTRIC)
    
    **Partial Updates:**
    - Only send fields you want to update
    - Omitted fields remain unchanged
    - Empty strings are ignored
    
    **Validation:**
    - budget_max must be greater than budget_min
    - Phone must be digits only, min 10 characters
    
    **Returns:**
    - Updated profile details
    
    **Authorization:**
    - Requires BUYER role
    - Can only update own profile
    """
)
async def update_buyer_profile(
    profile_data: BuyerProfileUpdateRequest,
    current_user: User = Depends(require_buyer),
    db: Session = Depends(get_db)
):
    """
    Update buyer's profile information.
    
    Allows partial updates - only provided fields are updated.
    """
    updated_profile = UserService.update_buyer_profile(
        current_user.id,
        profile_data,
        db
    )
    
    return success_response(
        data=updated_profile.model_dump(),
        message="Profile updated successfully"
    )


@router.get(
    "/subscription/status",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Get subscription status",
    description="""
    Get current subscription status for the authenticated buyer.
    
    **Returns when subscription is ACTIVE:**
    - has_active_subscription: true
    - subscription_id: ID of current subscription
    - start_date: When subscription started
    - end_date: When subscription expires
    - days_remaining: Days left in subscription
    - max_contacts: Maximum unique sellers allowed (5)
    - used_contacts: Number of unique sellers unlocked
    - remaining_contacts: Remaining contact unlocks available
    
    **Returns when NO active subscription:**
    - has_active_subscription: false
    - All other fields: null
    
    **Business Rules:**
    - Subscription costs ₹1,000
    - Duration: 7 days from payment
    - Max contacts: 5 unique sellers (not vehicles)
    - Same seller across multiple vehicles = 1 count
    
    **Use Cases:**
    - Check if can unlock contacts
    - Display subscription status in UI
    - Show remaining unlocks
    - Prompt for renewal
    
    **Authorization:**
    - Requires BUYER role
    - Only own subscription status
    """
)
async def get_subscription_status(
    current_user: User = Depends(require_buyer),
    db: Session = Depends(get_db)
):
    """
    Get buyer's current subscription status.
    
    Shows active subscription details or indicates no active subscription.
    """
    status_data = UserService.get_buyer_subscription_status(current_user.id, db)
    
    return success_response(
        data=status_data.model_dump(),
        message="Subscription status retrieved successfully"
    )


@router.get(
    "/unlocked-contacts",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Get unlocked contacts",
    description="""
    Get list of all seller contacts unlocked by the authenticated buyer.
    
    **Returns:**
    - subscription_status: Current subscription details
    - total_unique_sellers: Count of unique sellers unlocked
    - unlocked_contacts: List of vehicles with seller contact info:
      - Vehicle details (brand, model, year, price)
      - Seller contact info (name, phone, city, state)
      - Unlock timestamp
    
    **Ordering:**
    - Most recently unlocked first
    
    **Business Logic:**
    - Shows all unlocked contacts (even from expired subscriptions)
    - Contact info includes: full_name, phone, city, state
    - Groups by vehicle (not seller)
    - Same seller may appear multiple times if unlocked from different vehicles
    
    **Use Cases:**
    - View contact information
    - Re-contact sellers
    - Track unlocked vehicles
    - Contact management
    
    **Security:**
    - Contact info ONLY visible after unlock
    - Requires payment to unlock
    - Protected endpoint (requires BUYER role)
    
    **Authorization:**
    - Requires BUYER role
    - Only own unlocked contacts
    """
)
async def get_unlocked_contacts(
    current_user: User = Depends(require_buyer),
    db: Session = Depends(get_db)
):
    """
    Get all unlocked seller contacts for buyer.
    
    Returns contacts with vehicle context and subscription status.
    """
    contacts = UserService.get_unlocked_contacts(current_user.id, db)
    
    return success_response(
        data=contacts.model_dump(),
        message=f"Retrieved {len(contacts.unlocked_contacts)} unlocked contacts"
    )


@router.get(
    "/saved-vehicles",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Get saved vehicles",
    description="""
    Get list of vehicles saved/favorited by the authenticated buyer.
    
    **Returns:**
    - total_count: Total number of saved vehicles
    - saved_vehicles: List of saved vehicles with:
      - Vehicle details (brand, model, year, price, etc.)
      - Listing status (ACTIVE, SOLD, EXPIRED)
      - Seller location (city, state) - NO contact info
      - Saved timestamp
    
    **Ordering:**
    - Most recently saved first
    
    **Vehicle Information:**
    - Basic details: brand, model, variant, year
    - Price and kilometers driven
    - Fuel type and transmission
    - Current listing status
    
    **Seller Information (Public Only):**
    - City and state (location)
    - NO phone, email, or other contact info
    - Contact info only via unlocking
    
    **Use Cases:**
    - Favorites list
    - Quick access to interested vehicles
    - Compare saved vehicles
    - Track listing status changes
    
    **Authorization:**
    - Requires BUYER role
    - Only own saved vehicles
    """
)
async def get_saved_vehicles(
    current_user: User = Depends(require_buyer),
    db: Session = Depends(get_db)
):
    """
    Get buyer's saved/favorite vehicles.
    
    Returns vehicle list with public seller information (no contact details).
    """
    saved = UserService.get_saved_vehicles(current_user.id, db)
    
    return success_response(
        data=saved.model_dump(),
        message=f"Retrieved {saved.total_count} saved vehicles"
    )


# Interview Explanation:
# ---------------------
# 
# 1. Why separate router for buyers?
#    - Different concerns from sellers
#    - Different authorization (require_buyer)
#    - Buyer-specific features (subscriptions, saved vehicles)
#    - Clean separation of concerns
# 
# 2. require_buyer dependency:
#    - Verifies JWT token
#    - Checks user role is BUYER
#    - Returns authenticated User object
#    - Automatic rejection of non-buyers (403)
# 
# 3. Subscription status endpoint:
#    - Critical for contact unlocking feature
#    - Shows remaining unlocks
#    - Days remaining calculation
#    - Helps buyer understand subscription value
# 
# 4. Why return subscription_status in unlocked_contacts?
#    - Context: Buyer sees how many unlocks remaining
#    - UX: Shows "You have 3 unlocks left"
#    - Business: Encourages subscription renewal
#    - Convenience: One API call instead of two
# 
# 5. total_unique_sellers vs unlocked_contacts length:
#    - unique_sellers: Business rule (5 max)
#    - unlocked_contacts: May be more (same seller, different vehicles)
#    - Example: 2 unique sellers, 5 vehicles = 5 contacts, 2 unique
# 
# 6. Why show expired subscription contacts?
#    - Buyer already paid for them
#    - Contact info doesn't expire
#    - Customer value: Keep access to unlocked contacts
#    - Business logic: Subscription for unlocking, not viewing
# 
# 7. saved_vehicles NO contact info:
#    - Security: Contact protected behind paywall
#    - Only city/state (public)
#    - Buyer must unlock to get contact
#    - Business model enforcement
# 
# 8. listing_status in saved vehicles:
#    - Buyer sees if still available
#    - Shows SOLD, EXPIRED, ACTIVE
#    - Prevents wasted time
#    - Better UX
# 
# 9. Order by saved_at desc:
#    - Most recent first
#    - Common user expectation
#    - Standard pattern
# 
# 10. Why no POST /profile?
#     - Profile created during registration
#     - Only update (PUT) needed
#     - Consistent with sellers router
# 
# 11. Partial updates (exclude_unset=True):
#     - PATCH semantics via PUT
#     - Don't require all fields
#     - Better UX (send only changes)
# 
# 12. budget_min and budget_max:
#     - Used for search preferences
#     - Future feature: Personalized recommendations
#     - User convenience
# 
# 13. preferred_brands comma-separated:
#     - Simple format (not array)
#     - Easy to store in database (string)
#     - Future: Convert to array in service layer if needed
# 
# 14. Tags for grouping:
#     - OpenAPI documentation
#     - Swagger UI "Buyers" section
#     - Clean API organization
# 
# 15. Comprehensive docstrings:
#     - Self-documenting API
#     - Swagger UI shows all details
#     - Business rules explained
#     - Interview preparation: Shows understanding of requirements

