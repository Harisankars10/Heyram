"""
Refund Management Router

Handles seller refund requests and status tracking.
"""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_seller
from app.models.user import User
from app.services.refund_service import RefundService
from app.schemas.refund import (
    RefundRequestResponse,
    RefundStatusResponse,
    RefundHistoryResponse,
    RefundDetailResponse
)

router = APIRouter(prefix="/refunds", tags=["Refunds"])


@router.post(
    "/request/{vehicle_id}",
    response_model=RefundRequestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Request refund for sold vehicle",
    description="""
    Request refund after vehicle has been marked as sold.
    
    **Prerequisites:**
    1. Vehicle must be marked as sold (use mark-sold endpoint first)
    2. Refund amount must be > 0
    3. No existing refund request for this vehicle
    
    **Workflow:**
    1. Verify vehicle is sold
    2. Check refund eligibility (amount > 0)
    3. Create Refund record
    4. Initiate payment gateway refund (Razorpay)
    5. Update status to INITIATED
    6. Return refund details with gateway ID
    
    **Payment Gateway Integration:**
    Currently using mock implementation for demonstration.
    
    Real implementation (Razorpay):
    ```python
    client = razorpay.Client(auth=(key_id, key_secret))
    refund = client.payment.refund(payment_id, {
        "amount": int(refund_amount * 100),  # Convert to paise
        "speed": "normal"
    })
    gateway_refund_id = refund['id']  # e.g., "rfnd_MNopQrStUv5678"
    ```
    
    **Refund Timeline:**
    - Initiated: Immediate
    - Processing: 1-2 days
    - Completed: 5-7 business days
    - Bank processing: May add 1-2 days
    
    **Authorization:** Seller role required (must own vehicle)
    
    **Interview Explanation:**
    After marking vehicle as sold:
    1. Seller sees refund amount in mark-sold response
    2. If refund_amount > 0, seller can request refund
    3. This endpoint initiates actual payment gateway refund
    4. Razorpay processes refund to original payment method
    5. Seller receives money in bank account within 5-7 days
    
    **Why separate from mark-sold?**
    - Admin review workflow (can review before refund)
    - Fraud prevention (verify sale is legitimate)
    - Seller flexibility (mark sold now, request refund later)
    - Business control (can hold refunds if needed)
    
    Alternative: Auto-refund in mark-sold endpoint
    Current: Manual trigger for more control
    """,
)
async def request_refund(
    vehicle_id: int,
    current_user: User = Depends(require_seller),
    db: Session = Depends(get_db)
):
    """
    Request refund for sold vehicle.
    
    Args:
        vehicle_id: Vehicle that was sold
        current_user: Authenticated seller
        db: Database session
    
    Returns:
        Refund request response with gateway information
    
    Raises:
        404: Vehicle not sold
        403: Not vehicle owner
        400: Refund not eligible or already requested
    """
    service = RefundService(db)
    return await service.request_refund(
        vehicle_id=vehicle_id,
        seller_id=current_user.seller_profile.id
    )


@router.get(
    "/{refund_id}/status",
    response_model=RefundStatusResponse,
    summary="Get refund status",
    description="""
    Get current refund status and progress tracking.
    
    **Returns:**
    - Current refund status (PENDING, INITIATED, PROCESSING, COMPLETED, FAILED, CANCELLED)
    - Gateway refund ID (Razorpay ID)
    - Days since initiation
    - Expected completion timeline
    - Failure reason (if failed)
    - Status message (user-friendly)
    
    **Status Flow:**
    ```
    PENDING → INITIATED → PROCESSING → COMPLETED
                                    ↘ FAILED
    ```
    
    **Status Descriptions:**
    - **PENDING**: Refund request received, not yet sent to gateway
    - **INITIATED**: Sent to payment gateway, waiting confirmation
    - **PROCESSING**: Gateway processing refund (5-7 days)
    - **COMPLETED**: Money transferred to seller's account
    - **FAILED**: Refund failed (see failure_reason)
    - **CANCELLED**: Refund cancelled by admin or seller
    
    **Authorization:** Seller role required (must own refund)
    
    **Interview Explanation:**
    Seller can track refund progress:
    - "Day 2 of 7" → Progress indicator
    - "Expected completion within 5 days" → Clear timeline
    - Gateway ID for reference with customer support
    - Failure reason if something goes wrong
    
    **Real-time Updates:**
    In production:
    - Razorpay sends webhooks for status updates
    - Status automatically updated in database
    - Seller can check anytime without calling Razorpay API
    
    **Use Cases:**
    - Seller: "Where's my refund?"
    - Customer support: "Let me check status..."
    - Admin dashboard: Monitor all refunds
    - Frontend: Show progress bar
    """,
)
async def get_refund_status(
    refund_id: int,
    current_user: User = Depends(require_seller),
    db: Session = Depends(get_db)
):
    """
    Get current refund status.
    
    Args:
        refund_id: Refund record ID
        current_user: Authenticated seller
        db: Database session
    
    Returns:
        Current refund status with progress tracking
    
    Raises:
        404: Refund not found
        403: Not authorized to view this refund
    """
    service = RefundService(db)
    return await service.get_refund_status(
        refund_id=refund_id,
        seller_id=current_user.seller_profile.id
    )


@router.get(
    "/history",
    response_model=RefundHistoryResponse,
    summary="Get refund history",
    description="""
    Get seller's complete refund history across all sold vehicles.
    
    **Returns:**
    - List of all refunds (paginated)
    - Total refund count
    - Sum of all completed refunds
    - Count of pending refunds
    
    **Pagination:**
    - Default: 50 records per page
    - Use limit and offset for pagination
    - Example: Page 1 (offset=0), Page 2 (offset=50)
    
    **Sorting:**
    - Most recent first (initiated_at DESC)
    
    **Statistics:**
    - total_refunded: Sum of COMPLETED refunds only
    - pending_refunds: Count of PENDING + INITIATED + PROCESSING
    
    **Authorization:** Seller role required
    
    **Interview Explanation:**
    Seller can view:
    - All vehicles they've sold over time
    - How much refund for each vehicle
    - Current status of each refund
    - Total money received in refunds
    - Pending refunds waiting to complete
    
    **Use Cases:**
    - Financial tracking: "How much have I received?"
    - Tax preparation: Need records of all refunds
    - Dispute resolution: "I didn't receive refund for Vehicle X"
    - Business analytics: Track selling patterns
    
    **Response Example:**
    - Vehicle 1: Honda City → ₹47,000 (COMPLETED)
    - Vehicle 2: Toyota Innova → ₹85,000 (PROCESSING)
    - Vehicle 3: Maruti Swift → ₹28,000 (COMPLETED)
    - Total Refunded: ₹75,000 (only completed)
    - Pending: 1 refund
    
    **Why vehicle_title in response?**
    Better UX: "Honda City 2020" vs "Vehicle ID 123"
    Seller quickly identifies which vehicle.
    """,
)
async def get_refund_history(
    current_user: User = Depends(require_seller),
    limit: int = Query(50, ge=1, le=100, description="Max records per page"),
    offset: int = Query(0, ge=0, description="Number of records to skip"),
    db: Session = Depends(get_db)
):
    """
    Get seller's complete refund history.
    
    Args:
        current_user: Authenticated seller
        limit: Max records to return (1-100, default 50)
        offset: Pagination offset (default 0)
        db: Database session
    
    Returns:
        Complete refund history with statistics
    """
    service = RefundService(db)
    return await service.get_refund_history(
        seller_id=current_user.seller_profile.id,
        limit=limit,
        offset=offset
    )


@router.get(
    "/{refund_id}/details",
    response_model=RefundDetailResponse,
    summary="Get complete refund details",
    description="""
    Get complete refund details with original financial breakdown.
    
    **Returns:**
    - Current refund status (from RefundStatusResponse)
    - Original financial closure details:
      - Original advance amount
      - Total monthly deductions
      - Closing charge amount
      - Selling price
    
    **Why this endpoint?**
    Combines refund status + financial context in single response.
    
    **Use Case:**
    Seller: "Why is my refund ₹47,000 and not ₹1,00,000?"
    
    Response shows:
    - Original advance: ₹1,00,000
    - Monthly deductions: ₹50,000 (5 months × ₹10,000)
    - Closing charge: ₹3,000 (3%)
    - Refund: ₹47,000
    
    Clear breakdown → No confusion → Fewer support tickets
    
    **Authorization:** Seller role required (must own refund)
    
    **Interview Explanation:**
    Complete transparency:
    - Shows HOW refund was calculated
    - Shows WHERE money went (deductions, closing charge)
    - Shows CURRENT status of refund
    - All in one API call
    
    **Customer Support Scenario:**
    Seller calls: "I paid ₹1,00,000, why refund only ₹47,000?"
    
    Agent checks this endpoint:
    - "You were charged ₹10,000/month for 5 months = ₹50,000"
    - "Platform closing charge 3% = ₹3,000"
    - "So: ₹1,00,000 - ₹50,000 - ₹3,000 = ₹47,000"
    
    Clear explanation, issue resolved.
    
    **Transparency = Trust = Fewer Disputes**
    """,
)
async def get_refund_details(
    refund_id: int,
    current_user: User = Depends(require_seller),
    db: Session = Depends(get_db)
):
    """
    Get complete refund details with financial breakdown.
    
    Args:
        refund_id: Refund record ID
        current_user: Authenticated seller
        db: Database session
    
    Returns:
        Complete refund information with financial context
    
    Raises:
        404: Refund not found
        403: Not authorized to view this refund
    """
    service = RefundService(db)
    return await service.get_refund_detail(
        refund_id=refund_id,
        seller_id=current_user.seller_profile.id
    )


# ============================================================================
# INTERVIEW EXPLANATIONS
# ============================================================================

"""
PHASE 11 - REFUND ROUTER: API DESIGN

1. POST /refunds/request/{vehicle_id}
   Why vehicle_id not sold_vehicle_id?
   
   Seller perspective:
   - Seller knows: "I sold my Honda City (vehicle_id: 123)"
   - Seller doesn't know: sold_vehicle_id
   
   Alternative: /refunds/request/{sold_vehicle_id}
   Current: Use vehicle_id (more intuitive)
   
   Service layer handles conversion to sold_vehicle_id.

2. 201 Created Status Code:
   POST request-refund returns 201 CREATED
   
   Creates new resource: Refund record
   REST best practice for resource creation.
   
   200 OK would be semantically incorrect here.

3. Query Parameters for Pagination:
   limit: Max records (default 50, max 100)
   offset: Skip first N records
   
   FastAPI Query validation:
   - ge=1: Greater than or equal to 1
   - le=100: Less than or equal to 100
   - ge=0: Greater than or equal to 0
   
   Prevents invalid values:
   - limit=0: Invalid (at least 1)
   - limit=1000: Invalid (max 100)
   - offset=-5: Invalid (can't be negative)

4. History Endpoint - No Parameters:
   GET /refunds/history
   
   Returns current seller's history only.
   Seller ID from authentication token.
   
   Alternative: /sellers/{seller_id}/refunds
   Current: Implicit seller from auth token
   
   Simpler, cleaner, more secure.

5. Response Model Hierarchy:
   RefundRequestResponse: Initial refund creation
   RefundStatusResponse: Current status check
   RefundDetailResponse: Complete picture
   RefundHistoryResponse: Multiple refunds
   
   Each response tailored to specific use case.
   Not one-size-fits-all response model.

6. Status vs Details Endpoints:
   GET /refunds/{id}/status: Just status
   GET /refunds/{id}/details: Status + financial breakdown
   
   Why separate?
   - Status: Quick check, minimal data
   - Details: Complete context, more data
   
   Different endpoints for different needs.

7. Authorization Pattern:
   All endpoints: require_seller
   
   Ensures:
   - User is authenticated
   - User has seller role
   - User has seller profile
   
   Service layer verifies ownership:
   - Refund belongs to this seller
   
   Two-layer security: Router + Service

8. Error Handling Consistency:
   404: Resource not found
   403: Not authorized (wrong owner)
   400: Business logic violation
   
   Clear, specific error messages:
   - "Vehicle not sold"
   - "Refund already requested"
   - "No refund amount available"

9. Mock Gateway Integration:
   Currently: Fake gateway_refund_id
   Production: Real Razorpay API call
   
   Architecture ready for real integration:
   - Just replace _initiate_gateway_refund()
   - No other code changes needed
   
   Clean abstraction, easy to swap.

10. Webhook Support (Future):
    Razorpay sends webhooks:
    POST /webhooks/razorpay
    {
        "event": "refund.processed",
        "payload": {...}
    }
    
    Update refund status automatically.
    No polling needed.
    
    Not implemented in Phase 11, but architecture supports it.

11. Pagination Best Practices:
    Default limit: 50 (reasonable page size)
    Max limit: 100 (prevent large queries)
    
    Why not unlimited?
    - Performance (database query time)
    - Bandwidth (response size)
    - User experience (too much data overwhelming)
    
    Frontend can implement infinite scroll or pagination.

12. Statistics in History:
    total_refunded: Sum of completed only
    pending_refunds: Count of active refunds
    
    Why in same response?
    - Single API call
    - Better performance
    - Useful context for user
    
    Alternative: Separate /refunds/stats endpoint
    Current: Combined for convenience

13. Vehicle Title in History:
    "Honda City 2020" vs "Vehicle ID 123"
    
    Much better UX:
    - User-friendly
    - Quickly identify vehicle
    - No need to look up ID
    
    Join query: refund → sold_vehicle → vehicle
    Small performance cost, big UX gain.

14. Dynamic Status Messages:
    Calculated in service, not router:
    - "Day 2 of 7"
    - "Expected completion within 5 days"
    
    Business logic in service layer.
    Router just passes through.

15. Tag Organization:
    tags=["Refunds"]
    
    Swagger UI grouping:
    - Sold Vehicles (mark-sold, status)
    - Refunds (request, status, history)
    
    Clear separation of concerns.

16. Real-World Integration Notes:
    Razorpay Refund API:
    - Endpoint: POST /payments/{payment_id}/refund
    - Auth: Basic (key_id, key_secret)
    - Amount: In paise (₹47,000 = 4700000 paise)
    - Speed: "normal" (5-7 days) or "optimum" (instant/normal)
    
    Response:
    {
        "id": "rfnd_MNopQrStUv5678",
        "entity": "refund",
        "amount": 4700000,
        "currency": "INR",
        "payment_id": "pay_ABcdEFghIJkl",
        "status": "processed",
        "created_at": 1672531200
    }
    
    Store:
    - gateway_refund_id: "rfnd_MNopQrStUv5678"
    - refund_status: "processed" → PROCESSING
    
    Webhook updates status to COMPLETED when done.
"""
