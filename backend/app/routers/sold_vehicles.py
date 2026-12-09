"""
Sold Vehicle Management Router

Handles vehicle sold workflow and financial closure.
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_seller
from app.models.user import User
from app.services.sold_vehicle_service import SoldVehicleService
from app.schemas.sold_vehicle import (
    MarkAsSoldRequest,
    MarkAsSoldResponse,
    SoldVehicleStatusResponse
)

router = APIRouter(prefix="/sold-vehicles", tags=["Sold Vehicles"])


@router.post(
    "/vehicles/{vehicle_id}/mark-sold",
    response_model=MarkAsSoldResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Mark vehicle as sold",
    description="""
    Mark a vehicle as sold and calculate financial closure.
    
    **Workflow:**
    1. Verify seller owns vehicle
    2. Verify vehicle is ACTIVE
    3. Calculate closing charge (3-5% of original advance)
    4. Calculate refund = original_advance - monthly_deductions - closing_charge
    5. Update vehicle status to SOLD
    6. Create SoldVehicle record
    7. Return financial breakdown
    
    **Financial Calculation Example:**
    - Vehicle: Honda City
    - Selling Price: ₹8,50,000
    - Original Advance (10%): ₹1,00,000
    - Monthly Charges (5 months × ₹10,000): ₹50,000
    - Closing Charge (3%): ₹3,000
    - Refund: ₹1,00,000 - ₹50,000 - ₹3,000 = ₹47,000
    
    **Authorization:** Seller role required
    
    **Interview Explanation:**
    When seller marks vehicle as sold, we calculate complete financial closure:
    - Original advance payment is retrieved from payment_transactions table
    - All monthly charges are summed from payment_transactions
    - Closing charge is calculated as percentage of original advance
    - Refund amount is what's left after all deductions
    - Vehicle status changes to SOLD (automatically removed from search)
    - If refund > 0, seller can request refund through refund endpoints
    
    **Why closing charge?**
    - Platform service fee for successful sale
    - Covers transaction costs, platform maintenance
    - Configurable: 3-5% (currently 3% default)
    - Lower than advance forfeiture (100%) if vehicle not sold
    
    **What happens after?**
    - Vehicle removed from public search (SOLD status)
    - Seller can request refund if refund_amount > 0
    - Financial records stored for audit trail
    - Seller can view sold vehicle history
    """,
)
async def mark_vehicle_as_sold(
    vehicle_id: int,
    request: MarkAsSoldRequest,
    current_user: User = Depends(require_seller),
    db: Session = Depends(get_db)
):
    """
    Mark vehicle as sold and calculate financial closure.
    
    Args:
        vehicle_id: Vehicle to mark as sold
        request: Mark as sold request with selling price
        current_user: Authenticated seller
        db: Database session
    
    Returns:
        Complete sold vehicle response with financial breakdown
    
    Raises:
        404: Vehicle not found
        403: Not vehicle owner
        400: Vehicle already sold or invalid status
        400: No advance payment found
    """
    service = SoldVehicleService(db)
    return await service.mark_as_sold(
        vehicle_id=vehicle_id,
        seller_id=current_user.seller_profile.id,
        request=request
    )


@router.get(
    "/{sold_vehicle_id}",
    response_model=SoldVehicleStatusResponse,
    summary="Get sold vehicle status",
    description="""
    Get sold vehicle status and refund progress.
    
    **Returns:**
    - Complete financial closure details
    - Current refund status
    - Status message with expected timeline
    
    **Refund Status Values:**
    - PENDING: Refund will be initiated shortly
    - INITIATED: Refund sent to payment gateway
    - PROCESSING: Gateway processing refund (5-7 days)
    - COMPLETED: Money transferred to seller's account
    - FAILED: Refund failed (support will contact)
    - CANCELLED: Refund cancelled by admin
    
    **Authorization:** Seller role required (must own vehicle)
    
    **Interview Explanation:**
    Seller can check:
    - When vehicle was marked as sold
    - Complete financial breakdown (advance, deductions, closing, refund)
    - Current refund status
    - Expected refund completion time
    
    Use Cases:
    - "Where's my refund?" → Check status
    - "How much will I get?" → See refund_amount
    - "When will I get it?" → See status_message
    - Customer support → Reference for queries
    """,
)
async def get_sold_vehicle_status(
    sold_vehicle_id: int,
    current_user: User = Depends(require_seller),
    db: Session = Depends(get_db)
):
    """
    Get sold vehicle status and refund progress.
    
    Args:
        sold_vehicle_id: Sold vehicle record ID
        current_user: Authenticated seller
        db: Database session
    
    Returns:
        Sold vehicle status with refund information
    
    Raises:
        404: Sold vehicle not found
        403: Not the seller of this vehicle
    """
    service = SoldVehicleService(db)
    return await service.get_sold_vehicle_status(
        sold_vehicle_id=sold_vehicle_id,
        seller_id=current_user.seller_profile.id
    )


@router.get(
    "/vehicles/{vehicle_id}/status",
    response_model=SoldVehicleStatusResponse,
    summary="Get sold vehicle status by vehicle ID",
    description="""
    Get sold vehicle status using original vehicle ID.
    
    **Convenience Endpoint:**
    Sometimes seller has vehicle_id but not sold_vehicle_id.
    This endpoint allows checking status directly with vehicle_id.
    
    **Returns:**
    - Same as GET /sold-vehicles/{sold_vehicle_id}
    - Or 404 if vehicle not sold yet
    
    **Authorization:** Seller role required (must own vehicle)
    
    **Interview Explanation:**
    Frontend convenience:
    - Seller viewing their vehicles list
    - Each vehicle has vehicle_id
    - To check if sold: Use this endpoint
    - No need to first query sold_vehicles table
    
    Alternative without this endpoint:
    1. GET /vehicles/{id} → Check if status = SOLD
    2. GET /sold-vehicles?vehicle_id={id} → Get sold_vehicle_id
    3. GET /sold-vehicles/{sold_vehicle_id} → Get status
    
    With this endpoint:
    1. GET /sold-vehicles/vehicles/{vehicle_id}/status → Done!
    
    Better UX, fewer API calls.
    """,
)
async def get_sold_vehicle_status_by_vehicle(
    vehicle_id: int,
    current_user: User = Depends(require_seller),
    db: Session = Depends(get_db)
):
    """
    Get sold vehicle status by vehicle ID.
    
    Args:
        vehicle_id: Original vehicle ID
        current_user: Authenticated seller
        db: Database session
    
    Returns:
        Sold vehicle status or 404 if not sold
    
    Raises:
        404: Vehicle not found or not sold
        403: Not the owner of this vehicle
    """
    service = SoldVehicleService(db)
    result = await service.get_sold_vehicle_by_vehicle_id(
        vehicle_id=vehicle_id,
        seller_id=current_user.seller_profile.id
    )
    
    if not result:
        from fastapi import HTTPException
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Vehicle with ID {vehicle_id} has not been marked as sold"
        )
    
    return result


# ============================================================================
# INTERVIEW EXPLANATIONS
# ============================================================================

"""
PHASE 11 - SOLD VEHICLE ROUTER: API DESIGN

1. POST /sold-vehicles/vehicles/{vehicle_id}/mark-sold
   Path: /sold-vehicles/vehicles/{vehicle_id}/mark-sold
   
   Why not: /vehicles/{vehicle_id}/mark-sold?
   - Sold vehicles are separate domain
   - Different authorization rules
   - Different business logic
   - Clearer API organization
   
   Alternative: Could be nested under /vehicles
   Current: Separate /sold-vehicles prefix for clarity

2. 201 Created Status Code:
   POST mark-sold returns 201 CREATED
   
   Why 201 not 200?
   - Creates new resource (SoldVehicle record)
   - REST best practice
   - Semantic correctness
   - API consumer expectations
   
   200 OK: Resource already exists, updated
   201 CREATED: New resource created

3. Request Body vs Path Parameter:
   Path: vehicle_id (which vehicle)
   Body: selling_price, closing_charge_percentage (how sold)
   
   Design principle:
   - Path: Resource identification
   - Body: Resource data
   - Query: Filtering/options
   
   Alternative designs considered:
   - All in body: Less RESTful
   - All in path: Too long, unreadable

4. Response Model Design:
   MarkAsSoldResponse includes:
   - success: bool
   - message: str (dynamic, user-friendly)
   - sold_vehicle: Complete record
   - financial_breakdown: Detailed calculations
   - refund_initiated: bool
   
   Why so much information?
   - Single API call gets everything
   - Transparent to user
   - Reduces follow-up queries
   - Better UX

5. Authorization Pattern:
   require_seller dependency:
   - Checks user is authenticated
   - Checks user has seller profile
   - Extracts seller_id from profile
   
   Alternative: Check in service
   Current: Dependency injection, cleaner

6. GET Endpoints - Two Approaches:
   Approach 1: GET /sold-vehicles/{sold_vehicle_id}
   - Standard REST: Resource ID in path
   - Requires knowing sold_vehicle_id
   
   Approach 2: GET /sold-vehicles/vehicles/{vehicle_id}/status
   - Convenience: Use vehicle_id directly
   - Saves extra API call
   
   Why both?
   - Different use cases
   - Frontend flexibility
   - Better developer experience

7. Error Response Consistency:
   All endpoints use HTTPException:
   - 404: Not found
   - 403: Forbidden (not owner)
   - 400: Bad request (business logic)
   
   FastAPI automatically formats:
   {
       "detail": "Error message"
   }
   
   Consistent error handling across API.

8. OpenAPI Documentation:
   Comprehensive docstrings:
   - summary: Short description
   - description: Detailed explanation with examples
   - Interview explanations
   - Business logic
   - Financial calculations
   
   Benefits:
   - Swagger UI self-documenting
   - Frontend developers understand API
   - Interview preparation
   - Onboarding new developers

9. Async Endpoint Handlers:
   async def mark_vehicle_as_sold():
   
   Why async?
   - FastAPI best practice
   - Non-blocking I/O
   - Service methods are async
   - Future-proof for async database
   
   Note: SQLAlchemy operations still sync,
   but wrapped in async for consistency.

10. Service Layer Pattern:
    Router: HTTP concerns (request/response)
    Service: Business logic (calculations)
    
    Router responsibilities:
    - Route definition
    - Request validation (Pydantic)
    - Dependency injection
    - Response formatting
    
    Service responsibilities:
    - Business logic
    - Database operations
    - Calculations
    - Error handling
    
    Clean separation of concerns.

11. Dynamic Messages in Responses:
    Service returns different messages:
    - Refund > 0: "Refund will be processed..."
    - Refund = 0: "No refund due..."
    
    Why in service not router?
    - Business logic belongs in service
    - Testable independently
    - Reusable across endpoints
    - Cleaner code

12. Status Endpoint Use Cases:
    Seller workflows:
    1. Mark as sold → Get immediate response
    2. Later check status → Use status endpoint
    3. Check if vehicle sold → Use vehicle_id endpoint
    4. Customer support → Reference sold_vehicle_id
    
    Different endpoints for different workflows.

13. Tag Organization:
    tags=["Sold Vehicles"]
    
    Swagger UI groups:
    - Auth
    - Vehicles
    - Sold Vehicles
    - Refunds
    - etc.
    
    Easier API navigation.

14. Path Parameter Naming:
    /vehicles/{vehicle_id}/mark-sold
    Not: /vehicles/{id}/mark-sold
    
    Explicit naming:
    - Clearer intent
    - Self-documenting
    - Avoids confusion with other IDs
    
    Especially important when multiple IDs in path.

15. Financial Example in Docs:
    Real numbers in documentation:
    - Original: ₹1,00,000
    - Deductions: ₹50,000
    - Closing: ₹3,000
    - Refund: ₹47,000
    
    Why Indian notation (₹1,00,000)?
    - Target market: India
    - Familiar to users
    - Reduces confusion
    - Cultural appropriateness

16. Response Status Codes Summary:
    201: Created (mark-sold)
    200: OK (get status)
    404: Not found
    403: Forbidden
    400: Bad request
    
    RESTful conventions followed.
"""
