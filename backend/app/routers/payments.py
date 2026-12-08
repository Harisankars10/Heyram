"""
Payment Router

Endpoints for seller advance payments, monthly charges, and balance management.
"""

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import Annotated

from app.core.database import get_db
from app.core.dependencies import get_current_active_user, require_seller, require_admin
from app.models.user import User
from app.services.financial_service import FinancialService
from app.schemas.payment import (
    AdvanceCalculationRequest,
    AdvanceCalculationResponse,
    PaymentOrderRequest,
    PaymentOrderResponse,
    PaymentVerificationRequest,
    PaymentVerificationResponse,
    VehicleBalanceResponse,
    MonthlyChargeBatchRequest,
    MonthlyChargeBatchResponse,
)

router = APIRouter(prefix="/payments", tags=["Payments"])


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
def verify_advance_payment(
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
    5. Returns activation details
    
    **Frontend sends:**
    - razorpay_order_id: From create order response
    - razorpay_payment_id: From Razorpay checkout
    - razorpay_signature: From Razorpay checkout
    
    **Authorization:** Seller role required
    """
    
    service = FinancialService(db)
    return service.verify_payment(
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
def process_monthly_charges(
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
    results = service.process_monthly_charges_batch(
        charge_month=request.charge_month,
        charge_year=request.charge_year,
        dry_run=request.dry_run
    )
    
    # Calculate summary statistics
    total_vehicles = len(results)
    successful_charges = sum(1 for r in results if r.success)
    failed_charges = total_vehicles - successful_charges
    total_amount_charged = sum(r.charge_amount for r in results if r.success)
    
    return MonthlyChargeBatchResponse(
        charge_month=request.charge_month,
        charge_year=request.charge_year,
        dry_run=request.dry_run,
        total_vehicles=total_vehicles,
        successful_charges=successful_charges,
        failed_charges=failed_charges,
        total_amount_charged=total_amount_charged,
        results=results
    )


# Interview Explanation:
# ---------------------
# 
# Payment Router Design:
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

