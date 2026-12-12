"""
Payment Router

Endpoints for Razorpay payment gateway integration.
Handles seller advance payments, buyer subscriptions, refunds, and webhooks.
"""

from fastapi import APIRouter, Depends, HTTPException, status, Query, Request, Header
from sqlalchemy.orm import Session
from typing import Annotated, Optional

from app.core.database import get_db
from app.core.dependencies import get_current_active_user, require_seller, require_buyer, require_admin
from app.models.user import User
from app.services.financial_service import FinancialService
from app.services.payment_service import PaymentService
from app.schemas.payment import (
    # Old schemas (keep for compatibility)
    AdvanceCalculationRequest,
    AdvanceCalculationResponse,
    PaymentOrderRequest,
    PaymentOrderResponse,
    PaymentVerificationRequest,
    PaymentVerificationResponse,
    VehicleBalanceResponse,
    MonthlyChargeBatchRequest,
    MonthlyChargeBatchResponse,
    # New Razorpay schemas
    RazorpayOrderCreateRequest,
    RazorpayOrderResponse,
    RazorpayPaymentVerificationRequest,
    RazorpayPaymentVerificationResponse,
    SubscriptionOrderCreateRequest,
    SubscriptionOrderResponse,
    SubscriptionPaymentVerificationRequest,
    SubscriptionPaymentVerificationResponse,
    RazorpayWebhookEvent,
    WebhookVerificationResponse,
    TransactionHistoryResponse,
    RefundInitiateRequest,
    RefundInitiateResponse,
    RefundStatusResponse,
)

router = APIRouter(prefix="/payments", tags=["Payments"])


# ========== RAZORPAY SELLER ADVANCE ENDPOINTS ==========

@router.post(
    "/seller-advance/create-order",
    response_model=RazorpayOrderResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Razorpay order for seller advance",
    description="Create Razorpay payment order for vehicle listing activation."
)
def create_seller_advance_order(
    request: RazorpayOrderCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_seller)
):
    """
    Create Razorpay order for seller advance payment.
    
    **Business Flow:**
    1. Seller's vehicle approved by admin (PENDING_APPROVAL status)
    2. Seller clicks "Activate Listing"
    3. Backend creates Razorpay order
    4. Frontend shows Razorpay checkout
    5. Seller completes payment
    6. Frontend calls verify endpoint
    7. Backend activates listing (ACTIVE status)
    
    **Payment Details:**
    - Amount: 10% of selling price
    - Example: ₹10,00,000 vehicle → ₹1,00,000 advance
    - Duration: ~10 months (1% monthly deduction)
    
    **Response includes:**
    - `order_id`: Pass to Razorpay checkout
    - `amount`: In paise (100 paise = ₹1)
    - `razorpay_key_id`: Your Razorpay public key
    
    **Security:**
    - Only seller can activate own vehicle
    - Vehicle must be in PENDING_APPROVAL status
    - Idempotency: returns existing order if pending
    
    **Authorization:** Seller role required
    """
    
    service = PaymentService(db)
    order_data, transaction_id = service.create_seller_advance_order(
        vehicle_id=request.vehicle_id,
        seller_id=current_user.seller_profile.id
    )
    
    return RazorpayOrderResponse(
        order_id=order_data["order_id"],
        amount=order_data["amount"],
        currency=order_data["currency"],
        razorpay_key_id=order_data["razorpay_key_id"],
        vehicle_id=order_data["vehicle_id"],
        seller_id=order_data["seller_id"],
        transaction_id=transaction_id
    )


@router.post(
    "/seller-advance/verify",
    response_model=RazorpayPaymentVerificationResponse,
    summary="Verify seller advance payment",
    description="Verify Razorpay payment signature and activate vehicle listing."
)
def verify_seller_advance_payment(
    request: RazorpayPaymentVerificationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_seller)
):
    """
    Verify Razorpay payment and activate vehicle listing.
    
    **Critical Security Step:**
    - Verifies HMAC-SHA256 signature
    - Formula: `hmac_sha256(order_id|payment_id, KEY_SECRET)`
    - Only backend knows KEY_SECRET
    - Prevents payment fraud
    
    **On Success:**
    1. ✅ Signature verified
    2. 💰 Payment transaction updated (PENDING → SUCCESS)
    3. 📊 SellerAdvance record created
    4. 💵 SellerBalance initialized
    5. 🚗 Vehicle status changed (PENDING_APPROVAL → ACTIVE)
    6. 📧 Notification sent to seller
    7. ✨ Vehicle appears in public search
    
    **Frontend Integration:**
    ```javascript
    const razorpay = new Razorpay({
      key: order.razorpay_key_id,
      order_id: order.order_id,
      handler: function(response) {
        // Send these 3 values to verify endpoint
        fetch('/api/v1/payments/seller-advance/verify', {
          method: 'POST',
          body: JSON.stringify({
            razorpay_order_id: response.razorpay_order_id,
            razorpay_payment_id: response.razorpay_payment_id,
            razorpay_signature: response.razorpay_signature
          })
        });
      }
    });
    ```
    
    **Error Cases:**
    - 403 Forbidden: Invalid signature (fraud attempt)
    - 404 Not Found: Transaction not found
    - 400 Bad Request: Already verified (duplicate)
    - 400 Bad Request: Payment not captured by Razorpay
    
    **Authorization:** Seller role required
    """
    
    service = PaymentService(db)
    result = service.verify_seller_advance_payment(
        razorpay_order_id=request.razorpay_order_id,
        razorpay_payment_id=request.razorpay_payment_id,
        razorpay_signature=request.razorpay_signature,
        seller_id=current_user.seller_profile.id
    )
    
    return RazorpayPaymentVerificationResponse(**result)


# ========== RAZORPAY BUYER SUBSCRIPTION ENDPOINTS ==========

@router.post(
    "/subscription/create-order",
    response_model=SubscriptionOrderResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Razorpay order for buyer subscription",
    description="Create Razorpay payment order for contact-access subscription."
)
def create_subscription_order(
    request: SubscriptionOrderCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_buyer)
):
    """
    Create Razorpay order for buyer subscription purchase.
    
    **Subscription Details:**
    - **Cost:** ₹1,000
    - **Duration:** 7 days
    - **Benefit:** Unlock contacts of 5 unique sellers
    
    **Business Rules:**
    - Same seller across multiple vehicles = 1 count
    - Different sellers = separate counts
    - After 5 unique sellers: cannot unlock more
    - After 7 days: subscription expires
    
    **Example:**
    ```
    Day 1: Unlock Seller A (Vehicle 1) → 1/5 used
    Day 2: Unlock Seller A (Vehicle 2) → Still 1/5 (same seller!)
    Day 3: Unlock Seller B (Vehicle 3) → 2/5 used
    Day 4: Unlock Seller C (Vehicle 4) → 3/5 used
    Day 5: Unlock Seller D (Vehicle 5) → 4/5 used
    Day 6: Unlock Seller E (Vehicle 6) → 5/5 used (LIMIT REACHED)
    Day 7: Cannot unlock Seller F → "Contact limit exceeded"
    Day 8: Subscription expired → Need new subscription
    ```
    
    **Prevents Duplicate:**
    - Cannot buy if active subscription exists
    - Wait for expiry or use current subscription
    
    **Authorization:** Buyer role required
    """
    
    service = PaymentService(db)
    order_data, transaction_id = service.create_subscription_order(
        buyer_id=current_user.buyer_profile.id
    )
    
    return SubscriptionOrderResponse(
        order_id=order_data["order_id"],
        amount=order_data["amount"],
        currency=order_data["currency"],
        razorpay_key_id=order_data["razorpay_key_id"],
        buyer_id=order_data["buyer_id"],
        transaction_id=transaction_id,
        subscription_amount=order_data["subscription_amount"],
        duration_days=order_data["duration_days"],
        max_contacts=order_data["max_contacts"]
    )


@router.post(
    "/subscription/verify",
    response_model=SubscriptionPaymentVerificationResponse,
    summary="Verify subscription payment",
    description="Verify Razorpay payment and activate buyer subscription."
)
def verify_subscription_payment(
    request: SubscriptionPaymentVerificationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_buyer)
):
    """
    Verify subscription payment and activate access.
    
    **On Success:**
    1. ✅ Signature verified
    2. 💰 Payment transaction updated
    3. 📅 BuyerSubscription created:
       - start_date = now
       - end_date = now + 7 days
       - is_active = True
       - max_contacts = 5
       - used_contacts = 0
    4. 📧 Notification sent
    5. 🔓 Buyer can unlock seller contacts
    
    **Response includes:**
    - Subscription ID
    - Start and end dates
    - Days remaining
    - Contacts remaining (5)
    
    **Same signature verification as advance payment**
    
    **Authorization:** Buyer role required
    """
    
    service = PaymentService(db)
    result = service.verify_subscription_payment(
        razorpay_order_id=request.razorpay_order_id,
        razorpay_payment_id=request.razorpay_payment_id,
        razorpay_signature=request.razorpay_signature,
        buyer_id=current_user.buyer_profile.id
    )
    
    return SubscriptionPaymentVerificationResponse(**result)


# ========== RAZORPAY WEBHOOK ENDPOINT ==========

@router.post(
    "/webhook",
    response_model=WebhookVerificationResponse,
    summary="Razorpay webhook handler",
    description="Handle webhook events from Razorpay."
)
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: Annotated[str, Header()] = None,
    db: Session = Depends(get_db)
):
    """
    Handle Razorpay webhook events.
    
    **Why Webhooks?**
    - User completes payment on Razorpay
    - User closes browser before frontend calls verify
    - Payment succeeds but listing not activated
    - Webhook ensures backend gets notified
    
    **Webhook Events:**
    - `payment.captured`: Payment successful
    - `payment.failed`: Payment failed
    - `refund.created`: Refund initiated
    - `refund.processed`: Refund completed
    
    **Security:**
    - Verifies X-Razorpay-Signature header
    - Different secret than payment verification
    - Webhook secret configured in Razorpay dashboard
    
    **Idempotency:**
    - Checks if already processed
    - Safe to receive same event multiple times
    - Razorpay retries if we return error
    
    **Configuration:**
    1. Login to Razorpay Dashboard
    2. Settings → Webhooks
    3. Add webhook URL: `https://yourdomain.com/api/v1/payments/webhook`
    4. Enter webhook secret
    5. Select events: payment.captured, payment.failed
    6. Save
    
    **Testing:**
    - Use Razorpay test mode
    - Dashboard has "Test Webhook" button
    - Verify signature validation works
    
    **No authentication required** (signature is authentication)
    """
    
    # Get raw request body
    body_bytes = await request.body()
    webhook_body = body_bytes.decode('utf-8')
    
    # Get signature from header
    if not x_razorpay_signature:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="X-Razorpay-Signature header missing"
        )
    
    service = PaymentService(db)
    result = service.process_webhook(
        webhook_body=webhook_body,
        webhook_signature=x_razorpay_signature
    )
    
    return WebhookVerificationResponse(**result)


# ========== TRANSACTION HISTORY ENDPOINT ==========

@router.get(
    "/transactions",
    response_model=TransactionHistoryResponse,
    summary="Get payment transaction history",
    description="Get user's payment transaction history with pagination."
)
def get_transaction_history(
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Get user's payment transaction history.
    
    **Returns:**
    - All user transactions (seller advances, subscriptions, refunds)
    - Transaction type, amount, status
    - Razorpay payment IDs
    - Created and paid timestamps
    - Vehicle/subscription context
    
    **Pagination:**
    - Default: page=1, page_size=20
    - Max page_size: 100
    - Ordered by created_at desc (newest first)
    
    **Use Cases:**
    - User payment history page
    - Transaction receipt lookup
    - Financial reconciliation
    - Troubleshooting payment issues
    
    **Transaction Types:**
    - `SELLER_ADVANCE`: Advance payment for vehicle
    - `BUYER_SUBSCRIPTION`: Subscription purchase
    - `MONTHLY_CHARGE`: Monthly listing charge (system)
    - `REFUND`: Refund processing
    
    **Transaction Status:**
    - `PENDING`: Order created, payment not completed
    - `SUCCESS`: Payment captured successfully
    - `FAILED`: Payment failed or cancelled
    
    **Authorization:** Any authenticated user
    """
    
    service = PaymentService(db)
    result = service.get_transaction_history(
        user_id=current_user.id,
        page=page,
        page_size=page_size
    )
    
    return TransactionHistoryResponse(**result)


# ========== REFUND ENDPOINTS ==========

@router.post(
    "/refund/initiate",
    response_model=RefundInitiateResponse,
    summary="Initiate refund for sold vehicle",
    description="Initiate refund process through Razorpay for sold vehicle."
)
def initiate_refund(
    request: RefundInitiateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_seller)
):
    """
    Initiate refund for sold vehicle.
    
    **Refund Calculation:**
    ```
    Original Advance:        ₹1,00,000
    - Monthly Deductions:    ₹30,000  (3 months × ₹10,000)
    - Closing Charge (3%):   ₹3,000   (3% of ₹1,00,000)
    = Refund Amount:         ₹67,000
    ```
    
    **Closing Charge Tiers:**
    - 3%: Vehicle sold quickly (within advance period)
    - 5%: Maximum closing charge
    - Configurable in settings
    
    **Process:**
    1. Seller marks vehicle as SOLD (Phase 11)
    2. System calculates refund (in sold_vehicles table)
    3. Seller calls this endpoint
    4. Backend initiates Razorpay refund
    5. Refund status: INITIATED → PROCESSING → COMPLETED
    6. Money refunded to original payment method
    
    **Timeline:**
    - Razorpay processes refunds in 5-7 business days
    - Actual credit depends on bank/card issuer
    - Status can be tracked via GET /refund/{id}/status
    
    **Eligibility:**
    - Vehicle must be marked as SOLD
    - Only if refund_amount > 0
    - Cannot initiate duplicate refund
    
    **Authorization:** Seller role required (own vehicles only)
    """
    
    service = PaymentService(db)
    result = service.initiate_refund(
        vehicle_id=request.vehicle_id,
        seller_id=current_user.seller_profile.id
    )
    
    return RefundInitiateResponse(**result)


@router.get(
    "/refund/{refund_id}/status",
    response_model=RefundStatusResponse,
    summary="Get refund status",
    description="Get current status of a refund."
)
def get_refund_status(
    refund_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_seller)
):
    """
    Get current refund status.
    
    **Refund Statuses:**
    - `INITIATED`: Refund request sent to Razorpay
    - `PROCESSING`: Razorpay processing refund
    - `COMPLETED`: Money refunded successfully
    - `FAILED`: Refund failed (see failure_reason)
    
    **Response includes:**
    - Refund ID and gateway refund ID
    - Refund amount
    - Current status
    - Initiated and completed timestamps
    - Failure reason (if failed)
    
    **Use Cases:**
    - Track refund progress
    - Seller dashboard: "Refund Status: Processing"
    - Customer support: Check refund details
    
    **Authorization:** Seller role required (own refunds only)
    """
    
    service = PaymentService(db)
    result = service.get_refund_status(
        refund_id=refund_id,
        seller_id=current_user.seller_profile.id
    )
    
    return RefundStatusResponse(**result)



# ========== ADVANCE PAYMENT ENDPOINTS ==========

@router.get(
    "/vehicles/{vehicle_id}/advance/calculate",
    response_model=AdvanceCalculationResponse,
    summary="Calculate advance payment",
    description="Calculate advance amount for a vehicle. Shows cost before payment."
)
def calculate_advance_payment(
    vehicle_id: int,
    advance_percentage: Annotated[int, Query(ge=10, le=12)] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_seller)
):
    """
    Calculate advance payment for vehicle listing activation.
    
    **Business Logic:**
    - Advance: 10-12% of selling price (configurable)
    - Monthly charge: 1% of selling price
    - Shows estimated months the advance will last
    
    **Example:**
    - Selling price: ₹10,00,000
    - Advance (10%): ₹1,00,000
    - Monthly charge (1%): ₹10,000
    - Estimated months: 10
    
    **Authorization:** Seller role required
    """
    
    service = FinancialService(db)
    return service.calculate_advance(
        vehicle_id=vehicle_id,
        seller_id=current_user.seller_profile.id,
        advance_percentage=advance_percentage
    )


@router.post(
    "/vehicles/{vehicle_id}/advance/pay",
    response_model=PaymentOrderResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create payment order",
    description="Create Razorpay payment order for advance payment."
)
def create_advance_payment_order(
    vehicle_id: int,
    request: PaymentOrderRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_seller)
):
    """
    Create Razorpay payment order for advance payment.
    
    **Flow:**
    1. Backend creates Razorpay order
    2. Returns order_id to frontend
    3. Frontend shows Razorpay checkout
    4. User completes payment on Razorpay
    5. Frontend calls verify endpoint
    
    **Response includes:**
    - order_id: Pass to Razorpay checkout
    - razorpay_key_id: Your Razorpay key
    - amount: Amount to charge
    
    **Authorization:** Seller role required
    """
    
    service = FinancialService(db)
    return service.create_payment_order(
        vehicle_id=vehicle_id,
        seller_id=current_user.seller_profile.id,
        advance_percentage=request.advance_percentage
    )


@router.post(
    "/verify",
    response_model=PaymentVerificationResponse,
    summary="Verify payment",
    description="Verify Razorpay payment and activate vehicle listing."
)
async def verify_advance_payment(
    request: PaymentVerificationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_seller)
):
    """
    Verify Razorpay payment signature and activate vehicle listing.
    
    **Critical Security:**
    - Verifies HMAC-SHA256 signature
    - Only Razorpay knows the secret key
    - Prevents payment fraud
    
    **On Success:**
    1. Updates payment transaction
    2. Updates seller advance record
    3. Creates seller balance
    4. Activates vehicle (PENDING_APPROVAL → ACTIVE)
    5. Sends notifications to seller
    6. Returns activation details
    
    **Frontend sends:**
    - razorpay_order_id: From create order response
    - razorpay_payment_id: From Razorpay checkout
    - razorpay_signature: From Razorpay checkout
    
    **Authorization:** Seller role required
    """
    
    service = FinancialService(db)
    return await service.verify_payment(
        razorpay_order_id=request.razorpay_order_id,
        razorpay_payment_id=request.razorpay_payment_id,
        razorpay_signature=request.razorpay_signature,
        seller_id=current_user.seller_profile.id
    )


# ========== BALANCE MANAGEMENT ENDPOINTS ==========

@router.get(
    "/vehicles/{vehicle_id}/balance",
    response_model=VehicleBalanceResponse,
    summary="Get vehicle balance",
    description="Get current balance and projections for a vehicle."
)
def get_vehicle_balance(
    vehicle_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_seller)
):
    """
    Get current balance information for seller's vehicle.
    
    **Returns:**
    - Initial advance paid
    - Total deductions so far
    - Remaining balance
    - Months charged count
    - Last charged month/year
    - Monthly charge amount
    - Estimated months remaining
    
    **Use case:**
    - Seller dashboard
    - Balance tracking
    - Recharge planning
    
    **Authorization:** Seller role required (own vehicles only)
    """
    
    service = FinancialService(db)
    balance_info = service.get_vehicle_balance(
        vehicle_id=vehicle_id,
        seller_id=current_user.seller_profile.id
    )
    
    return VehicleBalanceResponse(balance=balance_info)


# ========== ADMIN ENDPOINTS ==========

@router.post(
    "/admin/monthly-charges/process",
    response_model=MonthlyChargeBatchResponse,
    summary="Process monthly charges (Admin)",
    description="Process monthly charges for all ACTIVE vehicles. Admin only."
)
async def process_monthly_charges(
    request: MonthlyChargeBatchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    """
    Process monthly charges for all ACTIVE vehicles.
    
    **Scheduled Job:**
    - Runs on 1st of each month at 00:00
    - Deducts 1% from all active vehicle balances
    - Expires listings with insufficient balance
    - Sends notifications to sellers
    
    **Batch Processing:**
    - Processes all vehicles
    - Returns individual results
    - One failure doesn't stop others
    
    **Dry Run Mode:**
    - dry_run=true: Calculate without deducting
    - Preview charges before execution
    - Admin verification
    
    **Example:**
    ```json
    {
      "charge_month": 12,
      "charge_year": 2026,
      "dry_run": false
    }
    ```
    
    **Authorization:** Admin role required
    """
    
    service = FinancialService(db)
    results = await service.process_monthly_charges_batch(
        charge_month=request.charge_month,
        charge_year=request.charge_year,
        dry_run=request.dry_run
    )
    
    # Calculate summary statistics
    total_vehicles = len(results)
    successful_charges = sum(1 for r in results if r.success)
    failed_charges = total_vehicles - successful_charges
    total_amount_charged = sum(r.charge_amount for r in results if r.success)
    
    expired_listings = sum(
        1 for r in results if not r.success and "expired" in (r.message or "").lower()
    )
    mode = "Dry run" if request.dry_run else "Processed"
    return MonthlyChargeBatchResponse(
        message=(
            f"{mode} monthly charges for {request.charge_month:02d}/{request.charge_year}: "
            f"{successful_charges} charged, {failed_charges} failed/skipped"
        ),
        charge_month=request.charge_month,
        charge_year=request.charge_year,
        dry_run=request.dry_run,
        total_vehicles_processed=total_vehicles,
        successful_charges=successful_charges,
        failed_charges=failed_charges,
        expired_listings=expired_listings,
        total_amount_charged=total_amount_charged,
        results=results
    )


# Interview Explanation:
# ---------------------
# 
# Razorpay Payment Router Design:
# 
# 1. Endpoint Organization (11 total endpoints):
#    
#    **Seller Advance (2 endpoints):**
#    - POST /seller-advance/create-order
#    - POST /seller-advance/verify
#    
#    **Buyer Subscription (2 endpoints):**
#    - POST /subscription/create-order
#    - POST /subscription/verify
#    
#    **Webhook (1 endpoint):**
#    - POST /webhook (no auth, signature verification)
#    
#    **Transaction History (1 endpoint):**
#    - GET /transactions (paginated)
#    
#    **Refunds (2 endpoints):**
#    - POST /refund/initiate
#    - GET /refund/{id}/status
#    
#    **Legacy (3 endpoints, Phase 8):**
#    - GET /vehicles/{id}/advance/calculate
#    - POST /vehicles/{id}/advance/pay
#    - POST /verify
#    
#    **Admin (1 endpoint):**
#    - POST /admin/monthly-charges/process
# 
# 2. Why async def for webhook?
#    
#    async def razorpay_webhook(request: Request):
#        body_bytes = await request.body()
#    
#    Reason:
#    - Request.body() is async method
#    - Must use await
#    - Other endpoints use def (not async)
#    
#    Why?
#    - Webhooks receive raw body
#    - Need to verify signature on exact bytes
#    - JSON parsing would alter body
#    - FastAPI Body(...) would parse prematurely
# 
# 3. Payment Flow Comparison:
#    
#    **Seller Advance Flow:**
#    1. POST /seller-advance/create-order → order_id
#    2. Frontend: Razorpay checkout
#    3. POST /seller-advance/verify → vehicle ACTIVE
#    
#    **Buyer Subscription Flow:**
#    1. POST /subscription/create-order → order_id
#    2. Frontend: Razorpay checkout
#    3. POST /subscription/verify → subscription active
#    
#    **Same pattern, different business logic**
# 
# 4. Authorization Strategy:
#    
#    require_seller:
#    - create_seller_advance_order
#    - verify_seller_advance_payment
#    - initiate_refund
#    - get_refund_status
#    
#    require_buyer:
#    - create_subscription_order
#    - verify_subscription_payment
#    
#    get_current_active_user (any role):
#    - get_transaction_history
#    
#    No auth (signature verification):
#    - razorpay_webhook
#    
#    require_admin:
#    - process_monthly_charges
# 
# 5. Webhook Security:
#    
#    Why no authentication dependency?
#    - Called by Razorpay, not frontend
#    - No JWT token available
#    - Signature IS the authentication
#    
#    Verification:
#    expected = hmac_sha256(webhook_body, WEBHOOK_SECRET)
#    if header_signature != expected:
#        return 401 Unauthorized
#    
#    If signature invalid:
#    - Razorpay sees 401
#    - Marks webhook as failed
#    - Retries later
# 
# 6. Idempotency Implementation:
#    
#    **In create_order:**
#    existing = find_pending_transaction(vehicle_id)
#    if existing and existing.gateway_order_id:
#        return existing.gateway_order_id  # Reuse
#    
#    **In verify_payment:**
#    if transaction.payment_status == SUCCESS:
#        raise HTTPException(400, "Already verified")
#    
#    **In webhook:**
#    if transaction.payment_status == SUCCESS:
#        return {"success": True, "message": "Already processed"}
#    
#    Result: Safe to retry any endpoint
# 
# 7. Error Response Patterns:
#    
#    Service layer raises HTTPException:
#    
#    404 Not Found:
#    - Transaction not found
#    - Vehicle not found
#    - Refund not found
#    
#    403 Forbidden:
#    - Invalid signature (fraud)
#    - Wrong ownership
#    - Unauthorized access
#    
#    400 Bad Request:
#    - Already verified
#    - Already have subscription
#    - Payment not captured
#    - Vehicle wrong status
#    
#    500 Internal Server Error:
#    - Razorpay API failure
#    - Database errors
#    
#    Router doesn't catch, FastAPI handles
# 
# 8. Response Model Benefits:
#    
#    response_model=RazorpayOrderResponse
#    
#    Benefits:
#    - Type checking at runtime
#    - OpenAPI documentation
#    - Frontend code generation
#    - Data validation
#    - Serialization (Decimal → str)
#    
#    Example:
#    Service returns: {"order_id": "...", "amount": 10000000}
#    FastAPI validates against RazorpayOrderResponse
#    JSON response: {"order_id": "...", "amount": 10000000, ...}
# 
# 9. Transaction History Pagination:
#    
#    @router.get("/transactions")
#    def get_transaction_history(
#        page: Annotated[int, Query(ge=1)] = 1,
#        page_size: Annotated[int, Query(ge=1, le=100)] = 20
#    ):
#    
#    URL Examples:
#    - /transactions → page=1, page_size=20 (default)
#    - /transactions?page=2 → page=2, page_size=20
#    - /transactions?page_size=50 → page=1, page_size=50
#    - /transactions?page=3&page_size=10 → page=3, page_size=10
#    
#    Validation:
#    - page >= 1 (Query(ge=1))
#    - page_size 1-100 (Query(ge=1, le=100))
#    - FastAPI validates automatically
#    
#    Service returns:
#    - transactions: List[TransactionListItem]
#    - total_count: int
#    - page: int
#    - page_size: int
#    
#    Frontend calculates:
#    - total_pages = ceil(total_count / page_size)
#    - has_next = page < total_pages
#    - has_prev = page > 1
# 
# 10. Refund Flow:
#     
#     Step 1: Mark vehicle as SOLD (Phase 11)
#     POST /vehicles/{id}/mark-sold
#     Creates: SoldVehicle record with refund_amount
#     
#     Step 2: Initiate refund (Phase 13)
#     POST /refund/initiate
#     - Calls Razorpay refund API
#     - Creates Refund record
#     - Status: INITIATED
#     
#     Step 3: Track status
#     GET /refund/{id}/status
#     - INITIATED → PROCESSING → COMPLETED
#     - Or: INITIATED → FAILED
#     
#     Timeline: 5-7 business days (Razorpay SLA)
# 
# 11. OpenAPI Documentation:
#     
#     Every endpoint has:
#     - summary: Short title
#     - description: What it does
#     - Docstring: Detailed explanation
#     
#     Swagger UI shows:
#     - Request body schema
#     - Response schema
#     - Example values
#     - Authorization requirements
#     - Try it out functionality
#     
#     Access at: http://localhost:8000/docs
# 
# 12. Frontend Integration Example:
#     
#     ```javascript
#     // Seller activating listing
#     async function activateListing(vehicleId) {
#       // Step 1: Create order
#       const orderResp = await fetch('/api/v1/payments/seller-advance/create-order', {
#         method: 'POST',
#         headers: {
#           'Authorization': `Bearer ${token}`,
#           'Content-Type': 'application/json'
#         },
#         body: JSON.stringify({ vehicle_id: vehicleId })
#       });
#       const order = await orderResp.json();
#       
#       // Step 2: Show Razorpay checkout
#       const razorpay = new Razorpay({
#         key: order.razorpay_key_id,
#         amount: order.amount,
#         currency: order.currency,
#         order_id: order.order_id,
#         name: 'Car Marketplace',
#         description: 'Vehicle Listing Activation',
#         handler: async function(response) {
#           // Step 3: Verify payment
#           const verifyResp = await fetch('/api/v1/payments/seller-advance/verify', {
#             method: 'POST',
#             headers: {
#               'Authorization': `Bearer ${token}`,
#               'Content-Type': 'application/json'
#             },
#             body: JSON.stringify({
#               razorpay_order_id: response.razorpay_order_id,
#               razorpay_payment_id: response.razorpay_payment_id,
#               razorpay_signature: response.razorpay_signature
#             })
#           });
#           const result = await verifyResp.json();
#           
#           if (result.success) {
#             alert('Vehicle listing activated!');
#             // Redirect to vehicle page
#           }
#         }
#       });
#       razorpay.open();
#     }
#     ```
# 
# Old Payment Router Design (kept for compatibility):
# 
# 1. Endpoint Organization:
#    - Advance payment: 3 endpoints (calculate, pay, verify)
#    - Balance: 1 endpoint (get balance)
#    - Admin: 1 endpoint (batch processing)
#    
#    Total: 5 payment endpoints
# 
# 2. Why GET for calculate?
#    - Read-only operation
#    - No side effects
#    - Can be cached
#    - RESTful design
# 
# 3. Why POST for pay?
#    - Creates Razorpay order
#    - Creates database records
#    - Has side effects
#    - Returns 201 CREATED
# 
# 4. Payment Flow (3-Step):
#    Step 1: GET /vehicles/{id}/advance/calculate
#    - User sees cost before payment
#    - Can compare 10% vs 12%
#    
#    Step 2: POST /vehicles/{id}/advance/pay
#    - Backend creates Razorpay order
#    - Frontend opens Razorpay checkout
#    
#    Step 3: POST /payments/verify
#    - Backend verifies signature
#    - Activates listing
#    - Returns success
# 
# 5. Authorization:
#    require_seller:
#    - Only sellers can pay advance
#    - Only for own vehicles
#    - Prevents unauthorized activation
#    
#    require_admin:
#    - Only admins process monthly charges
#    - Prevents seller manipulation
#    - Scheduled job uses admin token
# 
# 6. Razorpay Integration:
#    Frontend code (example):
#    ```javascript
#    // Step 1: Create order
#    const order = await fetch('/api/v1/payments/vehicles/123/advance/pay', {
#      method: 'POST',
#      body: JSON.stringify({ advance_percentage: 10 })
#    });
#    
#    // Step 2: Show Razorpay checkout
#    const razorpay = new Razorpay({
#      key: order.razorpay_key_id,
#      order_id: order.order_id,
#      handler: function(response) {
#        // Step 3: Verify payment
#        fetch('/api/v1/payments/verify', {
#          method: 'POST',
#          body: JSON.stringify({
#            razorpay_order_id: response.razorpay_order_id,
#            razorpay_payment_id: response.razorpay_payment_id,
#            razorpay_signature: response.razorpay_signature
#          })
#        });
#      }
#    });
#    ```
# 
# 7. Balance Endpoint:
#    Use case: Seller dashboard
#    
#    Shows:
#    - How much paid initially
#    - How much deducted so far
#    - How much remaining
#    - How many months left
#    
#    Helps seller:
#    - Track spending
#    - Plan recharge
#    - Avoid expiry
# 
# 8. Admin Batch Processing:
#    Scheduled cron job:
#    ```bash
#    0 0 1 * * * curl -X POST http://localhost:8000/api/v1/payments/admin/monthly-charges/process \
#      -H "Authorization: Bearer $ADMIN_TOKEN" \
#      -d '{"charge_month": 1, "charge_year": 2027, "dry_run": false}'
#    ```
#    
#    Returns:
#    - Total vehicles processed
#    - Success count
#    - Failure count
#    - Total amount charged
#    - Individual results
# 
# 9. Dry Run:
#    Before production run:
#    1. Admin calls with dry_run=true
#    2. Reviews what WOULD happen
#    3. Checks for issues
#    4. Then calls with dry_run=false
#    
#    Prevents:
#    - Unexpected expirations
#    - Charge errors
#    - Business disruption
# 
# 10. Error Handling:
#     Service layer raises HTTPException:
#     - 404: Vehicle/balance not found
#     - 403: Not authorized
#     - 400: Business rule violation
#     
#     Router catches and returns:
#     - Proper HTTP status code
#     - Error message
#     - Frontend can show to user

