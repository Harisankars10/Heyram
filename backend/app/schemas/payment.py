"""
Payment Schemas

Pydantic schemas for seller advance payments, monthly charges, and payment gateway integration.
"""

from pydantic import BaseModel, Field, field_validator
from typing import Optional
from decimal import Decimal
from datetime import datetime


# ===== ADVANCE PAYMENT SCHEMAS =====

class AdvanceCalculationRequest(BaseModel):
    """
    Request to calculate advance amount for a vehicle.
    
    Optional advance_percentage allows flexibility (10-12%).
    If not provided, uses system default (10%).
    """
    
    advance_percentage: Optional[int] = Field(10, ge=10, le=12, description="Advance percentage (10-12%)")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "advance_percentage": 10
            }
        }
    }


class AdvanceCalculationResponse(BaseModel):
    """
    Response with calculated advance amount.
    """
    
    success: bool = True
    message: str = "Advance calculated successfully"
    
    # Vehicle Information
    vehicle_id: int
    selling_price: Decimal
    
    # Calculation
    advance_percentage: int
    advance_amount: Decimal
    
    # Balance Projection
    monthly_charge_percentage: int = Field(1, description="Monthly charge percentage (1%)")
    monthly_charge_amount: Decimal
    estimated_months: int = Field(..., description="How many months the advance will last")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "message": "Advance calculated successfully",
                "vehicle_id": 123,
                "selling_price": "1000000.00",
                "advance_percentage": 10,
                "advance_amount": "100000.00",
                "monthly_charge_percentage": 1,
                "monthly_charge_amount": "10000.00",
                "estimated_months": 10
            }
        }
    }


class PaymentOrderRequest(BaseModel):
    """
    Request to create payment order.
    
    Backend creates Razorpay order and returns order_id to frontend.
    """
    
    advance_percentage: Optional[int] = Field(10, ge=10, le=12, description="Advance percentage (10-12%)")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "advance_percentage": 10
            }
        }
    }


class PaymentOrderResponse(BaseModel):
    """
    Response with payment order details.
    
    Frontend uses this to show Razorpay checkout.
    """
    
    success: bool = True
    message: str = "Payment order created successfully"
    
    # Order Information
    order_id: str = Field(..., description="Razorpay order ID")
    amount: Decimal = Field(..., description="Amount in rupees")
    currency: str = "INR"
    
    # For Frontend
    razorpay_key_id: str = Field(..., description="Razorpay key ID for checkout")
    
    # Metadata
    vehicle_id: int
    seller_id: int
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "message": "Payment order created successfully",
                "order_id": "order_MNopQrStUv1234",
                "amount": "100000.00",
                "currency": "INR",
                "razorpay_key_id": "rzp_test_xxxxxxxxxxx",
                "vehicle_id": 123,
                "seller_id": 45
            }
        }
    }


class PaymentVerificationRequest(BaseModel):
    """
    Request to verify payment.
    
    Sent from frontend after payment completion.
    Contains Razorpay response data.
    """
    
    razorpay_order_id: str = Field(..., description="Razorpay order ID")
    razorpay_payment_id: str = Field(..., description="Razorpay payment ID")
    razorpay_signature: str = Field(..., description="Razorpay signature for verification")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "razorpay_order_id": "order_MNopQrStUv1234",
                "razorpay_payment_id": "pay_XyZaBcDeF56789",
                "razorpay_signature": "a1b2c3d4e5f6..."
            }
        }
    }


class PaymentVerificationResponse(BaseModel):
    """
    Response after payment verification.
    
    If successful, vehicle is activated and seller balance is created.
    """
    
    success: bool
    message: str
    
    # Payment Details
    transaction_id: int = Field(..., description="Internal transaction ID")
    payment_id: str = Field(..., description="Razorpay payment ID")
    
    # Vehicle Status
    vehicle_id: int
    vehicle_status: str = Field(..., description="Vehicle listing status after payment")
    activated_at: Optional[datetime] = None
    
    # Balance Information
    initial_advance: Decimal
    remaining_balance: Decimal
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "message": "Payment verified successfully. Vehicle listing is now ACTIVE.",
                "transaction_id": 789,
                "payment_id": "pay_XyZaBcDeF56789",
                "vehicle_id": 123,
                "vehicle_status": "ACTIVE",
                "activated_at": "2026-01-15T10:30:00",
                "initial_advance": "100000.00",
                "remaining_balance": "100000.00"
            }
        }
    }


# ===== MONTHLY CHARGE SCHEMAS =====

class MonthlyChargeInfo(BaseModel):
    """
    Information about a single monthly charge.
    """
    
    id: int
    vehicle_id: int
    charge_month: int = Field(..., ge=1, le=12)
    charge_year: int
    charge_amount: Decimal
    deducted_at: datetime
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "id": 456,
                "vehicle_id": 123,
                "charge_month": 2,
                "charge_year": 2026,
                "charge_amount": "10000.00",
                "deducted_at": "2026-02-01T00:00:00"
            }
        }
    }


class MonthlyChargeResponse(BaseModel):
    """
    Response with monthly charge details.
    """
    
    success: bool = True
    message: str = "Monthly charge processed successfully"
    charge: MonthlyChargeInfo
    
    # Updated Balance
    remaining_balance: Decimal
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "message": "Monthly charge processed successfully",
                "charge": {
                    "id": 456,
                    "vehicle_id": 123,
                    "charge_month": 2,
                    "charge_year": 2026,
                    "charge_amount": "10000.00",
                    "deducted_at": "2026-02-01T00:00:00"
                },
                "remaining_balance": "90000.00"
            }
        }
    }


class VehicleBalanceInfo(BaseModel):
    """
    Current balance information for a vehicle.
    """
    
    vehicle_id: int
    initial_advance: Decimal
    total_deductions: Decimal
    remaining_balance: Decimal
    
    # Charge History
    total_months_charged: int = Field(..., description="Number of months charged so far")
    last_charged_month: Optional[int] = None
    last_charged_year: Optional[int] = None
    
    # Projections
    monthly_charge_amount: Decimal
    estimated_months_remaining: int = Field(..., description="Estimated months before balance exhausted")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "vehicle_id": 123,
                "initial_advance": "100000.00",
                "total_deductions": "30000.00",
                "remaining_balance": "70000.00",
                "total_months_charged": 3,
                "last_charged_month": 3,
                "last_charged_year": 2026,
                "monthly_charge_amount": "10000.00",
                "estimated_months_remaining": 7
            }
        }
    }


class VehicleBalanceResponse(BaseModel):
    """
    Response with vehicle balance details.
    """
    
    success: bool = True
    message: str = "Balance retrieved successfully"
    balance: VehicleBalanceInfo
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "message": "Balance retrieved successfully",
                "balance": {
                    "vehicle_id": 123,
                    "initial_advance": "100000.00",
                    "total_deductions": "30000.00",
                    "remaining_balance": "70000.00",
                    "total_months_charged": 3,
                    "monthly_charge_amount": "10000.00",
                    "estimated_months_remaining": 7
                }
            }
        }
    }


# ===== BATCH PROCESSING SCHEMAS =====

class MonthlyChargeBatchRequest(BaseModel):
    """
    Request to process monthly charges for all active vehicles.
    
    Typically called by scheduled job on 1st of each month.
    Admin-only endpoint.
    """
    
    charge_month: int = Field(..., ge=1, le=12, description="Month to charge (1-12)")
    charge_year: int = Field(..., ge=2020, le=2100, description="Year to charge")
    dry_run: bool = Field(False, description="If true, calculate but don't deduct")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "charge_month": 2,
                "charge_year": 2026,
                "dry_run": False
            }
        }
    }


class MonthlyChargeBatchResult(BaseModel):
    """
    Result of batch monthly charge processing.
    """
    
    vehicle_id: int
    seller_id: int
    charge_amount: Decimal
    success: bool
    message: str
    remaining_balance: Optional[Decimal] = None
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "vehicle_id": 123,
                "seller_id": 45,
                "charge_amount": "10000.00",
                "success": True,
                "message": "Charge deducted successfully",
                "remaining_balance": "90000.00"
            }
        }
    }


class MonthlyChargeBatchResponse(BaseModel):
    """
    Response from batch monthly charge processing.
    """
    
    success: bool = True
    message: str
    charge_month: Optional[int] = None
    charge_year: Optional[int] = None
    dry_run: bool = False
    total_amount_charged: Decimal = Decimal("0")
    
    # Summary
    total_vehicles_processed: int
    successful_charges: int
    failed_charges: int
    expired_listings: int
    
    # Details
    results: list[MonthlyChargeBatchResult]
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "message": "Monthly charges processed for February 2026",
                "total_vehicles_processed": 100,
                "successful_charges": 95,
                "failed_charges": 2,
                "expired_listings": 3,
                "results": []
            }
        }
    }


# ===== RAZORPAY ORDER SCHEMAS =====

class RazorpayOrderCreateRequest(BaseModel):
    """
    Request to create Razorpay order for seller advance.
    
    After vehicle approval, seller needs to pay advance to activate listing.
    """
    
    vehicle_id: int = Field(..., description="Vehicle ID to activate")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "vehicle_id": 123
            }
        }
    }


class RazorpayOrderResponse(BaseModel):
    """
    Response with Razorpay order details for checkout.
    
    Frontend uses this to initialize Razorpay checkout modal.
    """
    
    success: bool = True
    message: str = "Razorpay order created successfully"
    
    # Razorpay Order Details
    order_id: str = Field(..., description="Razorpay order ID (starts with 'order_')")
    amount: int = Field(..., description="Amount in paise (100 paise = 1 rupee)")
    currency: str = "INR"
    
    # For Frontend Razorpay Checkout
    razorpay_key_id: str = Field(..., description="Razorpay Key ID (public, safe to expose)")
    
    # Context
    vehicle_id: int
    seller_id: int
    transaction_id: int = Field(..., description="Internal transaction ID")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "message": "Razorpay order created successfully",
                "order_id": "order_MNopQrStUv1234",
                "amount": 10000000,
                "currency": "INR",
                "razorpay_key_id": "rzp_test_xxxxxxxxxxx",
                "vehicle_id": 123,
                "seller_id": 45,
                "transaction_id": 789
            }
        }
    }


class RazorpayPaymentVerificationRequest(BaseModel):
    """
    Request to verify Razorpay payment completion.
    
    Sent from frontend after Razorpay checkout succeeds.
    Contains Razorpay signature for backend verification.
    """
    
    razorpay_order_id: str = Field(..., description="Razorpay order ID")
    razorpay_payment_id: str = Field(..., description="Razorpay payment ID (starts with 'pay_')")
    razorpay_signature: str = Field(..., description="HMAC SHA256 signature for verification")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "razorpay_order_id": "order_MNopQrStUv1234",
                "razorpay_payment_id": "pay_XyZaBcDeF56789",
                "razorpay_signature": "a1b2c3d4e5f6g7h8i9j0..."
            }
        }
    }


class RazorpayPaymentVerificationResponse(BaseModel):
    """
    Response after payment verification and vehicle activation.
    
    If successful, vehicle is ACTIVE and seller can receive buyer contacts.
    """
    
    success: bool
    message: str
    
    # Payment Details
    transaction_id: int
    payment_id: str = Field(..., description="Razorpay payment ID")
    amount_paid: Decimal = Field(..., description="Amount paid in rupees")
    
    # Vehicle Activation
    vehicle_id: int
    vehicle_status: str = Field(..., description="ACTIVE if payment successful")
    activated_at: Optional[datetime] = None
    
    # Financial Details
    initial_advance: Decimal
    remaining_balance: Decimal
    monthly_charge_amount: Decimal
    estimated_months: int = Field(..., description="How many months listing will stay active")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "message": "Payment verified successfully. Your vehicle listing is now ACTIVE!",
                "transaction_id": 789,
                "payment_id": "pay_XyZaBcDeF56789",
                "amount_paid": "100000.00",
                "vehicle_id": 123,
                "vehicle_status": "ACTIVE",
                "activated_at": "2026-01-15T10:30:00",
                "initial_advance": "100000.00",
                "remaining_balance": "100000.00",
                "monthly_charge_amount": "10000.00",
                "estimated_months": 10
            }
        }
    }


# ===== BUYER SUBSCRIPTION SCHEMAS =====

class SubscriptionOrderCreateRequest(BaseModel):
    """
    Request to create Razorpay order for buyer subscription.
    
    Buyer pays ₹1,000 for 7-day access to unlock 5 unique sellers.
    """
    
    # Optional: Future extension for different subscription tiers
    # For now, all subscriptions are ₹1,000 / 7 days / 5 contacts
    
    model_config = {
        "json_schema_extra": {
            "example": {}
        }
    }


class SubscriptionOrderResponse(BaseModel):
    """
    Response with Razorpay order for subscription purchase.
    """
    
    success: bool = True
    message: str = "Subscription order created successfully"
    
    # Razorpay Order
    order_id: str
    amount: int = Field(..., description="Amount in paise (100000 paise = ₹1,000)")
    currency: str = "INR"
    razorpay_key_id: str
    
    # Context
    buyer_id: int
    transaction_id: int
    
    # Subscription Details
    subscription_amount: Decimal = Field(..., description="Amount in rupees")
    duration_days: int = Field(7, description="Subscription duration in days")
    max_contacts: int = Field(5, description="Maximum unique sellers to unlock")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "message": "Subscription order created successfully",
                "order_id": "order_SubXyZ123456",
                "amount": 100000,
                "currency": "INR",
                "razorpay_key_id": "rzp_test_xxxxxxxxxxx",
                "buyer_id": 67,
                "transaction_id": 890,
                "subscription_amount": "1000.00",
                "duration_days": 7,
                "max_contacts": 5
            }
        }
    }


class SubscriptionPaymentVerificationRequest(BaseModel):
    """
    Request to verify subscription payment.
    
    Same signature verification as advance payment.
    """
    
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "razorpay_order_id": "order_SubXyZ123456",
                "razorpay_payment_id": "pay_SubPayAbc789",
                "razorpay_signature": "signature_hash_here"
            }
        }
    }


class SubscriptionPaymentVerificationResponse(BaseModel):
    """
    Response after subscription payment verification.
    
    If successful, buyer can unlock seller contacts.
    """
    
    success: bool
    message: str
    
    # Payment Details
    transaction_id: int
    payment_id: str
    amount_paid: Decimal
    
    # Subscription Details
    subscription_id: int
    start_date: datetime
    end_date: datetime
    is_active: bool = True
    max_contacts: int
    used_contacts: int = 0
    remaining_contacts: int
    days_remaining: int
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "message": "Subscription activated successfully!",
                "transaction_id": 890,
                "payment_id": "pay_SubPayAbc789",
                "amount_paid": "1000.00",
                "subscription_id": 123,
                "start_date": "2026-01-15T10:30:00",
                "end_date": "2026-01-22T10:30:00",
                "is_active": True,
                "max_contacts": 5,
                "used_contacts": 0,
                "remaining_contacts": 5,
                "days_remaining": 7
            }
        }
    }


# ===== WEBHOOK SCHEMAS =====

class RazorpayWebhookEvent(BaseModel):
    """
    Razorpay webhook event payload.
    
    Razorpay sends this to our webhook endpoint on payment events.
    """
    
    entity: str = Field(..., description="Event type: 'event'")
    account_id: str = Field(..., description="Razorpay account ID")
    event: str = Field(..., description="Event name: payment.captured, payment.failed, etc.")
    contains: list[str] = Field(..., description="Entities in payload: ['payment']")
    payload: dict = Field(..., description="Event payload with payment details")
    created_at: int = Field(..., description="Unix timestamp")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "entity": "event",
                "account_id": "acc_xxxxxxxxxxx",
                "event": "payment.captured",
                "contains": ["payment"],
                "payload": {
                    "payment": {
                        "entity": {
                            "id": "pay_XyZaBcDeF56789",
                            "order_id": "order_MNopQrStUv1234",
                            "amount": 10000000,
                            "currency": "INR",
                            "status": "captured",
                            "method": "card"
                        }
                    }
                },
                "created_at": 1737801000
            }
        }
    }


class WebhookVerificationResponse(BaseModel):
    """
    Response from webhook processing.
    
    Returns success to Razorpay to acknowledge receipt.
    """
    
    success: bool = True
    message: str = "Webhook processed successfully"
    event_id: Optional[str] = None
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "message": "Webhook processed successfully",
                "event_id": "evt_123456"
            }
        }
    }


# ===== TRANSACTION HISTORY SCHEMAS =====

class TransactionListItem(BaseModel):
    """
    Single transaction in history.
    """
    
    id: int
    transaction_type: str = Field(..., description="SELLER_ADVANCE, BUYER_SUBSCRIPTION, MONTHLY_CHARGE, REFUND")
    amount: Decimal
    currency: str = "INR"
    payment_status: str = Field(..., description="PENDING, SUCCESS, FAILED")
    
    # Razorpay Details
    gateway_order_id: Optional[str] = None
    gateway_payment_id: Optional[str] = None
    payment_method: Optional[str] = None
    
    # Timestamps
    created_at: datetime
    paid_at: Optional[datetime] = None
    
    # Context
    vehicle_id: Optional[int] = None
    subscription_id: Optional[int] = None
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "id": 789,
                "transaction_type": "SELLER_ADVANCE",
                "amount": "100000.00",
                "currency": "INR",
                "payment_status": "SUCCESS",
                "gateway_order_id": "order_MNopQrStUv1234",
                "gateway_payment_id": "pay_XyZaBcDeF56789",
                "payment_method": "card",
                "created_at": "2026-01-15T10:25:00",
                "paid_at": "2026-01-15T10:30:00",
                "vehicle_id": 123,
                "subscription_id": None
            }
        }
    }


class TransactionHistoryResponse(BaseModel):
    """
    Response with user's transaction history.
    """
    
    success: bool = True
    message: str = "Transaction history retrieved successfully"
    
    # Pagination
    transactions: list[TransactionListItem]
    total_count: int
    page: int = 1
    page_size: int = 20
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "message": "Transaction history retrieved successfully",
                "transactions": [],
                "total_count": 10,
                "page": 1,
                "page_size": 20
            }
        }
    }


# ===== REFUND SCHEMAS =====

class RefundInitiateRequest(BaseModel):
    """
    Request to initiate refund for sold vehicle.
    
    Automatically calculated: advance - monthly_charges - closing_charge
    """
    
    vehicle_id: int = Field(..., description="Vehicle ID that was sold")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "vehicle_id": 123
            }
        }
    }


class RefundInitiateResponse(BaseModel):
    """
    Response after refund initiation.
    
    Refund processed through Razorpay.
    """
    
    success: bool
    message: str
    
    # Refund Details
    refund_id: int = Field(..., description="Internal refund ID")
    gateway_refund_id: Optional[str] = Field(None, description="Razorpay refund ID")
    refund_amount: Decimal
    refund_status: str = Field(..., description="INITIATED, PROCESSING, COMPLETED, FAILED")
    
    # Financial Breakdown
    original_advance: Decimal
    total_monthly_deductions: Decimal
    closing_charge: Decimal
    
    # Timeline
    initiated_at: datetime
    expected_completion_days: int = Field(5, description="Razorpay refunds take 5-7 business days")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "message": "Refund initiated successfully",
                "refund_id": 456,
                "gateway_refund_id": "rfnd_XyZaBcDeF12345",
                "refund_amount": "67000.00",
                "refund_status": "INITIATED",
                "original_advance": "100000.00",
                "total_monthly_deductions": "30000.00",
                "closing_charge": "3000.00",
                "initiated_at": "2026-04-15T14:00:00",
                "expected_completion_days": 5
            }
        }
    }


class RefundStatusResponse(BaseModel):
    """
    Response with current refund status.
    """
    
    success: bool = True
    message: str = "Refund status retrieved successfully"
    
    # Refund Details
    refund_id: int
    gateway_refund_id: Optional[str]
    refund_amount: Decimal
    refund_status: str
    
    # Timeline
    initiated_at: datetime
    completed_at: Optional[datetime] = None
    failure_reason: Optional[str] = None
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "message": "Refund status retrieved successfully",
                "refund_id": 456,
                "gateway_refund_id": "rfnd_XyZaBcDeF12345",
                "refund_amount": "67000.00",
                "refund_status": "COMPLETED",
                "initiated_at": "2026-04-15T14:00:00",
                "completed_at": "2026-04-20T10:30:00",
                "failure_reason": None
            }
        }
    }


# Interview Explanation:
# ---------------------
# 
# Razorpay Integration Schema Design:
# 
# 1. Seller Advance Payment Flow:
#    
#    Step 1: Create Order
#    POST /api/v1/payments/seller-advance/create-order
#    Request: { vehicle_id: 123 }
#    Response: {
#      order_id: "order_MNopQrStUv1234",
#      amount: 10000000 (paise, not rupees!),
#      razorpay_key_id: "rzp_test_xxx"
#    }
#    
#    Step 2: Frontend shows Razorpay checkout
#    var options = {
#      key: response.razorpay_key_id,
#      amount: response.amount,
#      currency: "INR",
#      order_id: response.order_id,
#      handler: function(razorpay_response) {
#        // Send to backend for verification
#      }
#    }
#    
#    Step 3: Verify Payment
#    POST /api/v1/payments/seller-advance/verify
#    Request: {
#      razorpay_order_id: "order_xxx",
#      razorpay_payment_id: "pay_yyy",
#      razorpay_signature: "signature_zzz"
#    }
#    
#    Backend:
#    - Verify signature (CRITICAL!)
#    - Update vehicle status to ACTIVE
#    - Create seller_balances record
#    - Create notification
#    - Return success
# 
# 2. Why amount in PAISE not RUPEES?
#    
#    Razorpay API requirement: All amounts in PAISE
#    ₹100,000 = 10,000,000 paise
#    
#    Conversion:
#    rupees_to_paise = int(rupees * 100)
#    paise_to_rupees = Decimal(paise / 100)
#    
#    Why int()?
#    - Razorpay requires integer
#    - No decimal points in paise
#    - Avoids floating point errors
# 
# 3. Signature Verification (SECURITY CRITICAL):
#    
#    Razorpay sends 3 values after payment:
#    - razorpay_order_id: "order_xxx"
#    - razorpay_payment_id: "pay_yyy"
#    - razorpay_signature: "signature_zzz"
#    
#    Backend verification:
#    import hmac
#    import hashlib
#    
#    message = f"{razorpay_order_id}|{razorpay_payment_id}"
#    secret = RAZORPAY_KEY_SECRET
#    
#    generated_signature = hmac.new(
#        secret.encode(),
#        message.encode(),
#        hashlib.sha256
#    ).hexdigest()
#    
#    if generated_signature == razorpay_signature:
#        # Payment is genuine!
#    else:
#        # Fraud attempt!
#    
#    WHY CRITICAL?
#    - Frontend can be manipulated
#    - Attacker could send fake payment_id
#    - Signature proves payment came from Razorpay
#    - Only Razorpay knows the secret key
# 
# 4. Buyer Subscription Flow:
#    
#    Same 3-step process:
#    
#    Step 1: Create Order
#    POST /api/v1/payments/subscription/create-order
#    Response: { order_id, amount: 100000 paise = ₹1,000 }
#    
#    Step 2: Razorpay checkout
#    
#    Step 3: Verify & Activate
#    POST /api/v1/payments/subscription/verify
#    Backend:
#    - Verify signature
#    - Create buyer_subscriptions record:
#      start_date = now
#      end_date = now + 7 days
#      is_active = True
#      max_contacts = 5
#      used_contacts = 0
#    - Return subscription details
# 
# 5. Webhook Integration:
#    
#    Why webhooks?
#    - User closes browser after payment
#    - Payment completes but frontend never calls verify
#    - Webhook ensures backend gets notified
#    
#    Razorpay sends POST to our webhook URL:
#    POST /api/v1/payments/webhook
#    Headers:
#      X-Razorpay-Signature: webhook_signature
#    Body:
#      {
#        event: "payment.captured",
#        payload: {
#          payment: {
#            entity: {
#              id: "pay_xxx",
#              order_id: "order_yyy",
#              status: "captured"
#            }
#          }
#        }
#      }
#    
#    Backend:
#    1. Verify webhook signature (different from payment signature!)
#    2. Extract payment_id and order_id
#    3. Find transaction by order_id
#    4. Update payment_status = SUCCESS
#    5. Activate vehicle or subscription
#    6. Return 200 OK to Razorpay
# 
# 6. Webhook Signature Verification:
#    
#    Razorpay sends:
#    Header: X-Razorpay-Signature
#    
#    Verification:
#    expected_signature = hmac.new(
#        RAZORPAY_WEBHOOK_SECRET.encode(),
#        request_body.encode(),
#        hashlib.sha256
#    ).hexdigest()
#    
#    if header_signature == expected_signature:
#        # Webhook is genuine
#    
#    Why different secret?
#    - Payment verification uses KEY_SECRET
#    - Webhook verification uses WEBHOOK_SECRET
#    - Webhook secret configured in Razorpay dashboard
#    - Provides additional security layer
# 
# 7. Idempotency:
#    
#    Problem: User clicks "Pay" twice
#    Result: Two orders created for same vehicle
#    
#    Solution 1: Check existing transaction
#    Before creating order:
#    existing = find_transaction(
#        user_id=user_id,
#        vehicle_id=vehicle_id,
#        transaction_type="SELLER_ADVANCE",
#        payment_status="PENDING"
#    )
#    if existing:
#        return existing.gateway_order_id
#    
#    Solution 2: Razorpay idempotency key
#    headers = {
#        "X-Razorpay-Idempotency-Key": f"vehicle_{vehicle_id}_{timestamp}"
#    }
#    
#    If same key sent twice, Razorpay returns same order
# 
# 8. Transaction History:
#    
#    GET /api/v1/payments/transactions?page=1&page_size=20
#    
#    Returns:
#    - All user transactions
#    - Type: SELLER_ADVANCE, BUYER_SUBSCRIPTION, MONTHLY_CHARGE, REFUND
#    - Status: PENDING, SUCCESS, FAILED
#    - Razorpay IDs (order_id, payment_id)
#    - Timestamps
#    
#    Use cases:
#    - User payment history
#    - Troubleshooting failed payments
#    - Financial reconciliation
#    - Tax reporting
# 
# 9. Refund Processing:
#    
#    POST /api/v1/payments/refund/initiate
#    Request: { vehicle_id: 123 }
#    
#    Backend:
#    1. Find vehicle in sold_vehicles
#    2. Calculate refund:
#       original_advance: ₹100,000
#       total_deductions: ₹30,000 (3 months × ₹10,000)
#       closing_charge: ₹3,000 (3% of ₹100,000)
#       refund_amount: ₹100,000 - ₹30,000 - ₹3,000 = ₹67,000
#    
#    3. Find original payment transaction
#    4. Call Razorpay refund API:
#       POST /v1/payments/{payment_id}/refund
#       {
#         amount: 6700000 paise,
#         notes: { vehicle_id: 123, reason: "Vehicle sold" }
#       }
#    
#    5. Create refunds record
#    6. Update refund_status: INITIATED → PROCESSING → COMPLETED
#    
#    Timeline: 5-7 business days (Razorpay SLA)
# 
# 10. Error Handling:
#     
#     Payment Failures:
#     - Insufficient funds → payment_status = FAILED
#     - Card declined → payment_status = FAILED
#     - 3D Secure failed → payment_status = FAILED
#     
#     Vehicle stays in PENDING_APPROVAL
#     User can retry payment
#     
#     Verification Failures:
#     - Invalid signature → HTTPException(403, "Invalid signature")
#     - Order not found → HTTPException(404, "Order not found")
#     - Already verified → HTTPException(400, "Payment already processed")
#     
#     Webhook Failures:
#     - Invalid signature → Return 401, Razorpay retries
#     - Processing error → Return 500, Razorpay retries
#     - Success → Return 200, Razorpay stops retrying
# 
# 11. Test Mode vs Production:
#     
#     Test Mode:
#     - Key ID: rzp_test_xxxxxxxxxxx
#     - Key Secret: test_secret_xxxxxxxxxxx
#     - Test cards: 4111 1111 1111 1111
#     - No real money charged
#     - Full Razorpay dashboard access
#     
#     Production:
#     - Key ID: rzp_live_xxxxxxxxxxx
#     - Key Secret: live_secret_xxxxxxxxxxx
#     - Real cards
#     - Real money charged
#     - Business verification required
#     
#     Configuration:
#     .env file determines mode via key type
# 
# 12. Why transaction_id in order response?
#     
#     Payment flow:
#     1. Create PaymentTransaction (status=PENDING)
#     2. Create Razorpay order
#     3. Store order_id in transaction
#     4. Return transaction_id to frontend
#     
#     Verification:
#     1. Find transaction by order_id
#     2. Verify payment
#     3. Update transaction (status=SUCCESS, payment_id)
#     4. Return transaction_id in response
#     
#     Use cases:
#     - Track payment lifecycle
#     - Debug payment issues
#     - Reconciliation
#     - Audit trail
# 
# Old Payment Schema Design (kept for reference):
# 
# 1. Why separate Calculate and Pay endpoints?
#    Calculate: Shows seller cost BEFORE payment
#    Pay: Creates actual payment order
#    
#    UX Flow:
#    1. Seller clicks "Activate Listing"
#    2. Backend calculates advance (₹1,00,000)
#    3. Shows: "Pay ₹1,00,000 to activate (lasts 10 months)"
#    4. Seller clicks "Pay Now"
#    5. Backend creates Razorpay order
#    6. Frontend shows Razorpay checkout
# 
# 2. Advance Calculation Formula:
#    selling_price = ₹10,00,000
#    advance_percentage = 10%
#    advance_amount = 10,00,000 × 10 / 100 = ₹1,00,000
#    
#    monthly_charge = 10,00,000 × 1 / 100 = ₹10,000
#    estimated_months = 1,00,000 / 10,000 = 10 months
# 
# 3. Payment Verification Flow:
#    Frontend receives from Razorpay:
#    - razorpay_order_id: "order_123"
#    - razorpay_payment_id: "pay_456"
#    - razorpay_signature: "abc123..."
#    
#    Frontend sends to backend: PaymentVerificationRequest
#    
#    Backend:
#    1. Verify signature (CRITICAL - prevents fraud)
#    2. Fetch payment from Razorpay
#    3. Check payment status = "captured"
#    4. Create SellerAdvance record
#    5. Create SellerBalance record
#    6. Update Vehicle.listing_status = ACTIVE
#    7. Set Vehicle.activated_at = now
#    8. Create PaymentTransaction record
#    9. Return PaymentVerificationResponse
# 
# 4. Monthly Charge Batch Processing:
#    Scheduled Job (runs on 1st of each month):
#    
#    1. Find all ACTIVE vehicles
#    2. For each vehicle:
#       a. Check if already charged this month (unique constraint)
#       b. Calculate charge (1% of selling_price)
#       c. Check seller_balance.remaining_balance
#       d. If sufficient:
#          - Deduct charge
#          - Create MonthlyCharge record
#          - Update SellerBalance
#       e. If insufficient:
#          - Set vehicle.listing_status = EXPIRED
#          - Create notification
#    3. Return summary
# 
# 5. Balance Projection:
#    Current balance: ₹70,000
#    Monthly charge: ₹10,000
#    Estimated months: 70,000 / 10,000 = 7 months
#    
#    Use case:
#    - Seller dashboard: "Your listing will expire in 7 months"
#    - Proactive notification: "Only 2 months remaining, top up?"
# 
# 6. Dry Run Mode:
#    dry_run = True:
#    - Calculate charges
#    - Don't deduct
#    - Return what WOULD happen
#    
#    Use cases:
#    - Testing
#    - Preview before execution
#    - Admin verification
# 
# 7. Error Handling:
#    Failed charge reasons:
#    - Balance already exhausted
#    - Duplicate charge (same month)
#    - Vehicle not ACTIVE
#    - Database error
#    
#    Response includes:
#    - success: False
#    - message: Error description
#    - Vehicle not deactivated (manual review)
# 
# 8. Why track last_charged_month/year?
#    Prevents duplicate charges
#    Example: Charge applied on Feb 1
#    Job runs again same day (error)
#    Check: last_charged = Feb 2026
#    Skip: Already charged this month
# 
# 9. estimated_months_remaining:
#    If balance = ₹5,000
#    Monthly charge = ₹10,000
#    Result: 0 months (< 1 full month)
#    
#    Calculation:
#    estimated_months = int(remaining_balance / monthly_charge_amount)
#    
#    Use for seller warnings
# 
# 10. Razorpay Key ID in Response:
#     Frontend needs razorpay_key_id to initialize checkout
#     
#     Razorpay.configure({
#       key_id: response.razorpay_key_id,
#       order_id: response.order_id,
#       ...
#     })
#     
#     Security: Key ID is public (not secret)

