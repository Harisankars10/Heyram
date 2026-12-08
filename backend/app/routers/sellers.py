"""
Seller Profile Router

Endpoints for seller profile management.
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, require_seller
from app.models.user import User
from app.services.user_service import UserService
from app.schemas.seller import (
    SellerProfileUpdateRequest,
    SellerProfileResponseDetailed,
    SellerVehiclesResponse,
    SellerFinancialSummary,
    VehicleFinancialBalance,
)
from app.utils.response import success_response


router = APIRouter(tags=["Sellers"])


@router.get(
    "/profile",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Get seller profile",
    description="""
    Get the authenticated seller's profile information.
    
    **Returns:**
    - Full profile details including contact information
    - Verification status
    - Profile timestamps
    
    **Authorization:**
    - Requires SELLER role
    - Only returns own profile
    
    **Security:**
    - Contact information is private
    - Only visible to the seller themselves
    """
)
async def get_seller_profile(
    current_user: User = Depends(require_seller),
    db: Session = Depends(get_db)
):
    """
    Get seller's own profile.
    
    Returns complete profile information including contact details.
    Only accessible by the seller themselves.
    """
    profile = UserService.get_seller_profile(current_user.id, db)
    
    return success_response(
        data=profile.model_dump(),
        message="Profile retrieved successfully"
    )


@router.put(
    "/profile",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Update seller profile",
    description="""
    Update the authenticated seller's profile information.
    
    **Accepts (all optional):**
    - full_name: Seller's full name (2-255 chars)
    - phone: Phone number (10+ digits, digits only)
    - city: City name (2-100 chars)
    - state: State name (2-100 chars)
    - address: Full address (max 500 chars)
    - pincode: 6-digit pincode
    
    **Partial Updates:**
    - Only send fields you want to update
    - Omitted fields remain unchanged
    - Empty strings are ignored
    
    **Returns:**
    - Updated profile details
    
    **Authorization:**
    - Requires SELLER role
    - Can only update own profile
    """
)
async def update_seller_profile(
    profile_data: SellerProfileUpdateRequest,
    current_user: User = Depends(require_seller),
    db: Session = Depends(get_db)
):
    """
    Update seller's profile information.
    
    Allows partial updates - only provided fields are updated.
    """
    updated_profile = UserService.update_seller_profile(
        current_user.id,
        profile_data,
        db
    )
    
    return success_response(
        data=updated_profile.model_dump(),
        message="Profile updated successfully"
    )


@router.get(
    "/vehicles",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Get seller's vehicles",
    description="""
    Get list of all vehicles listed by the authenticated seller.
    
    **Returns:**
    - Total vehicle count
    - List of vehicles with basic information:
      - Brand, model, variant
      - Year, price
      - Listing status (DRAFT, ACTIVE, EXPIRED, etc.)
      - Creation and update timestamps
    
    **Ordering:**
    - Most recently created vehicles first
    
    **Authorization:**
    - Requires SELLER role
    - Only returns own vehicles
    
    **Use Cases:**
    - Seller dashboard
    - Vehicle management interface
    - Quick overview of listings
    """
)
async def get_seller_vehicles(
    current_user: User = Depends(require_seller),
    db: Session = Depends(get_db)
):
    """
    Get all vehicles for the authenticated seller.
    
    Returns lightweight vehicle information for seller's dashboard.
    """
    vehicles = UserService.get_seller_vehicles(current_user.id, db)
    
    return success_response(
        data=vehicles.model_dump(),
        message=f"Retrieved {vehicles.total_count} vehicles"
    )


@router.get(
    "/financial-summary",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Get financial summary",
    description="""
    Get aggregated financial summary across all seller's vehicles.
    
    **Returns:**
    - total_vehicles: Total number of vehicles
    - total_advance_paid: Sum of all advance payments made
    - total_monthly_charges: Sum of all monthly charges deducted
    - total_current_balance: Sum of remaining balances
    - active_vehicles: Count of ACTIVE vehicles
    - expired_vehicles: Count of EXPIRED vehicles (balance exhausted)
    
    **Financial Flow:**
    1. Seller pays advance (10-12% of selling price)
    2. Monthly charges deducted (1% per month)
    3. Balance decreases over time
    4. Listing expires when balance reaches zero
    
    **Use Cases:**
    - Financial dashboard
    - Overall account status
    - Business analytics
    
    **Authorization:**
    - Requires SELLER role
    - Only own financial data
    """
)
async def get_financial_summary(
    current_user: User = Depends(require_seller),
    db: Session = Depends(get_db)
):
    """
    Get seller's financial summary.
    
    Aggregates financial data across all vehicles.
    """
    summary = UserService.get_seller_financial_summary(current_user.id, db)
    
    return success_response(
        data=summary.model_dump(),
        message="Financial summary retrieved successfully"
    )


@router.get(
    "/balance/{vehicle_id}",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Get vehicle financial balance",
    description="""
    Get detailed financial information for a specific vehicle.
    
    **Path Parameter:**
    - vehicle_id: ID of the vehicle
    
    **Returns:**
    - Vehicle basic info (brand, model, selling price)
    - Advance payment details:
      - Amount paid
      - Percentage (10% or 12%)
      - Payment date
    - Monthly charges:
      - Total amount deducted
      - Number of months charged
    - Current balance remaining
    - Listing status and activity
    
    **Financial Calculations:**
    - Advance = selling_price * percentage / 100
    - Monthly charge = selling_price * 1 / 100
    - Current balance = advance - total_monthly_charges
    
    **Use Cases:**
    - Per-vehicle financial tracking
    - Understanding deductions
    - Planning renewals
    
    **Authorization:**
    - Requires SELLER role
    - Only own vehicles
    - 404 if vehicle not found or not owned
    """
)
async def get_vehicle_balance(
    vehicle_id: int,
    current_user: User = Depends(require_seller),
    db: Session = Depends(get_db)
):
    """
    Get financial balance for a specific vehicle.
    
    Verifies ownership before returning data.
    """
    balance = UserService.get_vehicle_financial_balance(
        current_user.id,
        vehicle_id,
        db
    )
    
    return success_response(
        data=balance.model_dump(),
        message="Vehicle balance retrieved successfully"
    )


# Interview Explanation:
# ---------------------
# 
# 1. Why separate router for sellers?
#    - Different concerns from buyers
#    - Different authorization (require_seller)
#    - Cleaner code organization
#    - Easier to maintain and test
# 
# 2. require_seller dependency:
#    - Automatically verifies JWT token
#    - Checks user role is SELLER
#    - Returns User object
#    - Rejects non-sellers with 403 Forbidden
# 
# 3. Why return current_user from dependency?
#    - Avoid re-querying database
#    - Type-safe (User object)
#    - Convenience for route handlers
# 
# 4. success_response wrapper:
#    - Consistent API response format
#    - Always includes success, message, data
#    - Makes client code predictable
# 
# 5. model_dump() instead of dict():
#    - Pydantic v2 method
#    - Properly serializes Decimal, datetime, enums
#    - Handles nested models
# 
# 6. Why detailed docstrings?
#    - OpenAPI documentation
#    - Swagger UI shows this text
#    - Self-documenting API
#    - Better developer experience
# 
# 7. Status codes:
#    - 200 OK: Successful GET/PUT
#    - Service layer raises HTTPException for errors
#    - FastAPI automatically converts to HTTP response
# 
# 8. Response model=dict:
#    - success_response returns dict
#    - FastAPI validates structure
#    - Alternative: Create response schema
# 
# 9. Authorization flow:
#    - require_seller checks role
#    - Service layer checks ownership (vehicle_id)
#    - Defense in depth
# 
# 10. Why pass current_user.id not current_user?
#     - Service layer doesn't need full User object
#     - Clearer what's being used (just ID)
#     - Less coupling
# 
# 11. Financial summary aggregation:
#     - Business logic in service layer
#     - Router just calls service
#     - Thin controller pattern
# 
# 12. Path parameter vehicle_id:
#     - RESTful design
#     - GET /balance/{vehicle_id}
#     - FastAPI auto-validates integer
# 
# 13. Why no POST /profile?
#     - Profile created during registration
#     - Only update (PUT) needed
#     - GET for retrieval
# 
# 14. Tags for grouping:
#     - OpenAPI groups endpoints
#     - Swagger UI shows "Sellers" section
#     - Better API documentation
# 
# 15. Async handlers:
#     - FastAPI best practice
#     - Even if service is sync
#     - Allows future async operations

