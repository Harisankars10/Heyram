"""
Refund Management Schemas

Handles seller refund request and status tracking.
"""

from datetime import datetime
from decimal import Decimal
from typing import Optional, List
from pydantic import BaseModel, Field

from app.models.sold_vehicle import RefundStatus


# ============================================================================
# REFUND REQUEST SCHEMAS
# ============================================================================

class RefundRequestResponse(BaseModel):
    """
    Response after refund request is initiated.
    
    Interview Explanation:
    - Created after vehicle marked as sold
    - Tracks refund through payment gateway
    - Provides transparency to seller
    """
    id: int
    sold_vehicle_id: int
    seller_id: int
    refund_amount: Decimal
    refund_status: RefundStatus
    gateway_refund_id: Optional[str] = None
    initiated_at: datetime
    expected_completion_days: int = Field(default=7, description="Expected days for refund completion")
    message: str
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "id": 1,
                "sold_vehicle_id": 1,
                "seller_id": 456,
                "refund_amount": 47000,
                "refund_status": "INITIATED",
                "gateway_refund_id": "rfnd_MNopQrStUv5678",
                "initiated_at": "2026-12-09T10:30:10",
                "expected_completion_days": 7,
                "message": "Refund initiated successfully. Amount will be credited to your account within 5-7 business days."
            }
        }


# ============================================================================
# REFUND STATUS SCHEMAS
# ============================================================================

class RefundStatusResponse(BaseModel):
    """
    Current refund status.
    
    Interview Explanation:
    - Check refund progress
    - Know when to expect money
    - Handle failures gracefully
    """
    id: int
    refund_amount: Decimal
    refund_status: RefundStatus
    gateway_refund_id: Optional[str] = None
    initiated_at: datetime
    completed_at: Optional[datetime] = None
    failure_reason: Optional[str] = None
    status_message: str
    
    # Time tracking
    days_since_initiation: int
    expected_completion_days: int = 7
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "id": 1,
                "refund_amount": 47000,
                "refund_status": "PROCESSING",
                "gateway_refund_id": "rfnd_MNopQrStUv5678",
                "initiated_at": "2026-12-09T10:30:10",
                "completed_at": None,
                "failure_reason": None,
                "status_message": "Refund is being processed by the payment gateway. Expected completion within 2-5 days.",
                "days_since_initiation": 2,
                "expected_completion_days": 7
            }
        }


class RefundHistoryItem(BaseModel):
    """
    Single refund record in history.
    
    Interview Explanation:
    - Seller can view all past refunds
    - Track multiple vehicles sold over time
    - Financial records for tax purposes
    """
    id: int
    vehicle_id: int
    vehicle_title: str = Field(..., description="Vehicle make and model for reference")
    refund_amount: Decimal
    refund_status: RefundStatus
    initiated_at: datetime
    completed_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "id": 1,
                "vehicle_id": 123,
                "vehicle_title": "Honda City 2020 VX CVT",
                "refund_amount": 47000,
                "refund_status": "COMPLETED",
                "initiated_at": "2026-12-01T10:30:10",
                "completed_at": "2026-12-06T14:20:00"
            }
        }


class RefundHistoryResponse(BaseModel):
    """
    List of all seller refunds.
    
    Interview Explanation:
    - Complete refund history
    - Shows all vehicles seller has sold
    - Useful for financial tracking
    """
    total: int
    refunds: List[RefundHistoryItem]
    total_refunded: Decimal = Field(..., description="Sum of all completed refunds")
    pending_refunds: int = Field(..., description="Count of pending/processing refunds")
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "total": 3,
                "refunds": [
                    {
                        "id": 3,
                        "vehicle_id": 125,
                        "vehicle_title": "Toyota Fortuner 2019",
                        "refund_amount": 125000,
                        "refund_status": "COMPLETED",
                        "initiated_at": "2026-12-05T14:20:00",
                        "completed_at": "2026-12-09T09:15:00"
                    },
                    {
                        "id": 2,
                        "vehicle_id": 124,
                        "vehicle_title": "Maruti Swift 2021",
                        "refund_amount": 32000,
                        "refund_status": "PROCESSING",
                        "initiated_at": "2026-12-07T16:45:00",
                        "completed_at": None
                    },
                    {
                        "id": 1,
                        "vehicle_id": 123,
                        "vehicle_title": "Honda City 2020 VX CVT",
                        "refund_amount": 47000,
                        "refund_status": "COMPLETED",
                        "initiated_at": "2026-12-01T10:30:10",
                        "completed_at": "2026-12-06T14:20:00"
                    }
                ],
                "total_refunded": 172000,
                "pending_refunds": 1
            }
        }


# ============================================================================
# REFUND DETAILS SCHEMA
# ============================================================================

class RefundDetailResponse(BaseModel):
    """
    Complete refund details with financial breakdown.
    
    Interview Explanation:
    - Shows refund AND original financial closure
    - Complete transparency
    - Useful for disputes or inquiries
    """
    refund: RefundStatusResponse
    
    # Original Financial Closure
    original_advance: Decimal
    total_monthly_deductions: Decimal
    closing_charge_amount: Decimal
    selling_price: Decimal
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "refund": {
                    "id": 1,
                    "refund_amount": 47000,
                    "refund_status": "COMPLETED",
                    "gateway_refund_id": "rfnd_MNopQrStUv5678",
                    "initiated_at": "2026-12-01T10:30:10",
                    "completed_at": "2026-12-06T14:20:00",
                    "failure_reason": None,
                    "status_message": "Refund completed successfully. Amount credited to your account.",
                    "days_since_initiation": 5,
                    "expected_completion_days": 7
                },
                "original_advance": 100000,
                "total_monthly_deductions": 50000,
                "closing_charge_amount": 3000,
                "selling_price": 850000
            }
        }


# ============================================================================
# INTERVIEW EXPLANATIONS
# ============================================================================

"""
PHASE 11 - REFUND MANAGEMENT: SCHEMA DESIGN

1. Why Separate Refund from SoldVehicle Schemas?
   SoldVehicle: Financial closure calculation (always exists)
   Refund: Payment gateway processing (only if refund_amount > 0)
   
   Different concerns:
   - SoldVehicle: What was calculated
   - Refund: How it's being processed
   
   Seller might query:
   - "How much is my refund?" → SoldVehicle
   - "When will I get my refund?" → Refund
   - "What's the status?" → Refund

2. Gateway Refund ID:
   Example: "rfnd_MNopQrStUv5678" (Razorpay format)
   
   Purpose:
   - Track refund in Razorpay dashboard
   - Query status via API
   - Customer support reference
   - Reconciliation with bank statements
   
   Nullable because:
   - Might be PENDING (not yet sent to gateway)
   - Only set after API call succeeds

3. Refund Status Messages (Dynamic):
   PENDING: "Refund will be initiated shortly. Please wait..."
   INITIATED: "Refund initiated. Amount will be credited within 5-7 business days."
   PROCESSING: "Refund is being processed by payment gateway. Expected completion within 2-5 days."
   COMPLETED: "Refund completed successfully. Amount credited to your account."
   FAILED: "Refund failed: {failure_reason}. Our team will contact you shortly."
   CANCELLED: "Refund was cancelled. Contact support for details."
   
   User Experience:
   - Clear communication
   - Set expectations
   - Reduce anxiety
   - Minimize support queries

4. Days Since Initiation Tracking:
   Calculated: (datetime.utcnow() - initiated_at).days
   
   Use Cases:
   - Show progress: "Day 2 of 7"
   - Alert if delayed: "Day 10 of 7 - Contact support"
   - Customer support: "Refund initiated 5 days ago"
   - SLA tracking
   
   Frontend can show progress bar based on this.

5. Expected Completion Days:
   Default: 7 days
   Actual: 5-7 business days (Razorpay normal speed)
   
   Why 7 not 5?
   - Buffer for weekends
   - Bank processing delays
   - Better to under-promise, over-deliver
   - Reduces "where's my money?" queries

6. Failure Reason Field:
   Examples:
   - "Invalid bank account details"
   - "Payment ID not found"
   - "Gateway timeout"
   - "Insufficient balance in merchant account"
   
   Critical for:
   - Customer support
   - Troubleshooting
   - Automatic retries (if error is temporary)
   - Admin intervention (if error needs manual fix)

7. Refund History Schema:
   Shows all seller's refunds across all sold vehicles
   
   Sorted: Most recent first (initiated_at DESC)
   
   Use Cases:
   - Tax preparation
   - Financial tracking
   - Verify past payments
   - Dispute resolution
   
   Includes vehicle_title:
   - "Honda City 2020" more user-friendly than "vehicle_id: 123"
   - Seller can quickly identify which vehicle
   - Better UX

8. Total Refunded Calculation:
   Sum of all COMPLETED refunds only
   Doesn't include:
   - PENDING (not yet processed)
   - PROCESSING (in progress)
   - FAILED (never received)
   - CANCELLED (didn't happen)
   
   Why only COMPLETED?
   - Actual money received
   - Financial accuracy
   - Tax reporting

9. Pending Refunds Count:
   Count of (PENDING + INITIATED + PROCESSING)
   
   Frontend can show:
   - "You have 2 refunds pending"
   - Alert if any stuck in PROCESSING > 10 days
   - Customer support: Know active refund count

10. RefundDetailResponse - Complete Picture:
    Combines:
    - Current refund status
    - Original financial closure details
    
    Use Case:
    Seller calls support: "Why is my refund ₹47,000?"
    
    Support agent sees:
    - Original advance: ₹1,00,000
    - Monthly deductions: ₹50,000 (5 months)
    - Closing charge: ₹3,000 (3%)
    - Refund: ₹47,000
    
    Can explain clearly: "You paid ₹1,00,000 advance. We deducted ₹50,000 
    for 5 months listing and ₹3,000 closing charge. So refund is ₹47,000."
    
    Transparency = Trust = Fewer disputes

11. Why Not Auto-Retry Failed Refunds?
    Some failures are permanent:
    - Invalid bank account (need seller to update)
    - Payment expired (need new payment flow)
    
    Some failures are temporary:
    - Gateway timeout (can retry)
    - Network error (can retry)
    
    Strategy:
    - Log failure_reason
    - Admin dashboard shows failures
    - Manual review before retry
    - Contact seller if needed
    
    Prevents:
    - Multiple failed attempts
    - Gateway penalties
    - Seller frustration

12. Expected Completion Date (Not Stored):
    Frontend can calculate:
    expected_date = initiated_at + expected_completion_days
    
    Show: "Expected by: Dec 16, 2026"
    
    Why not store?
    - Can change (gateway delays)
    - Calculated on-the-fly is more flexible
    - Avoids stale data
    
    If stored, need to update when status changes.
"""
