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


# Interview Explanation:
# ---------------------
# 
# Payment Schema Design:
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

