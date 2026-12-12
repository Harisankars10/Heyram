"""
Sold Vehicle Management Schemas

Handles vehicle sold workflow and financial closure calculations.
"""

from datetime import datetime
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, Field, field_validator

from app.models.sold_vehicle import RefundStatus


# ============================================================================
# MARK AS SOLD SCHEMAS
# ============================================================================

class MarkAsSoldRequest(BaseModel):
    """
    Request to mark vehicle as sold.
    
    Interview Explanation:
    - Seller provides actual selling price
    - System calculates closing charge automatically
    - Optional closing_charge_percentage (3-5%, default 3%)
    - sold_date defaults to current time if not provided
    """
    selling_price: Decimal = Field(..., gt=0, description="Actual selling price of the vehicle")
    closing_charge_percentage: Optional[int] = Field(
        default=None, ge=3, le=5,
        description="Deprecated and ignored: the closing charge is set by the platform (CLOSING_CHARGE_PERCENTAGE)",
        json_schema_extra={"deprecated": True},
    )
    sold_date: Optional[datetime] = Field(default=None, description="Date when vehicle was sold (defaults to now)")
    
    @field_validator('selling_price')
    @classmethod
    def validate_selling_price(cls, v):
        """Ensure selling price is reasonable."""
        if v < 10000:
            raise ValueError("Selling price must be at least ₹10,000")
        if v > 100000000:  # 10 crore
            raise ValueError("Selling price cannot exceed ₹10,00,00,000")
        return v
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "selling_price": 850000,
                "closing_charge_percentage": 3,
                "sold_date": "2026-12-09T10:30:00"
            }
        }


# ============================================================================
# FINANCIAL CALCULATION SCHEMAS
# ============================================================================

class FinancialBreakdown(BaseModel):
    """
    Detailed financial breakdown for sold vehicle.
    
    Interview Explanation:
    - Shows complete financial closure calculation
    - Transparent to seller
    - Used in mark-as-sold response
    """
    original_advance: Decimal = Field(..., description="Original 10% advance payment")
    total_monthly_deductions: Decimal = Field(..., description="Total monthly charges deducted")
    closing_charge_percentage: int = Field(..., description="Closing charge percentage applied")
    closing_charge_amount: Decimal = Field(..., description="Calculated closing charge amount")
    refund_amount: Decimal = Field(..., description="Amount to be refunded to seller")
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "original_advance": 100000,
                "total_monthly_deductions": 50000,
                "closing_charge_percentage": 3,
                "closing_charge_amount": 3000,
                "refund_amount": 47000
            }
        }


class RefundCalculation(BaseModel):
    """
    Refund calculation details.
    
    Interview Explanation:
    Formula: refund_amount = original_advance - total_monthly_deductions - closing_charge_amount
    
    Example:
    - Original Advance: ₹1,00,000
    - Monthly Deductions (5 months × ₹10,000): ₹50,000
    - Closing Charge (3% of ₹1,00,000): ₹3,000
    - Refund: ₹1,00,000 - ₹50,000 - ₹3,000 = ₹47,000
    """
    original_advance: Decimal = Field(..., description="Original advance amount")
    total_deductions: Decimal = Field(..., description="Total monthly deductions")
    closing_charge: Decimal = Field(..., description="Closing charge amount")
    refund_amount: Decimal = Field(..., description="Final refund amount (may be 0)")
    is_refund_eligible: bool = Field(..., description="Whether seller is eligible for refund")
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "original_advance": 100000,
                "total_deductions": 50000,
                "closing_charge": 3000,
                "refund_amount": 47000,
                "is_refund_eligible": True
            }
        }


# ============================================================================
# SOLD VEHICLE RESPONSE SCHEMAS
# ============================================================================

class SoldVehicleResponse(BaseModel):
    """
    Complete sold vehicle record with financial details.
    
    Interview Explanation:
    - Returned after marking vehicle as sold
    - Shows complete financial closure
    - Includes refund status tracking
    """
    id: int
    vehicle_id: int
    seller_id: int
    selling_price: Decimal
    
    # Financial Information
    original_advance: Decimal
    total_monthly_deductions: Decimal
    closing_charge_percentage: int
    closing_charge_amount: Decimal
    refund_amount: Decimal
    refund_status: RefundStatus
    
    # Dates
    sold_date: datetime
    closure_date: datetime
    created_at: datetime
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "id": 1,
                "vehicle_id": 123,
                "seller_id": 456,
                "selling_price": 850000,
                "original_advance": 100000,
                "total_monthly_deductions": 50000,
                "closing_charge_percentage": 3,
                "closing_charge_amount": 3000,
                "refund_amount": 47000,
                "refund_status": "PENDING",
                "sold_date": "2026-12-09T10:30:00",
                "closure_date": "2026-12-09T10:30:05",
                "created_at": "2026-12-09T10:30:05"
            }
        }


class MarkAsSoldResponse(BaseModel):
    """
    Response after successfully marking vehicle as sold.
    
    Interview Explanation:
    - Comprehensive response showing complete workflow result
    - Includes financial breakdown for transparency
    - Tells seller next steps (refund initiated or not)
    """
    success: bool
    message: str
    sold_vehicle: SoldVehicleResponse
    financial_breakdown: FinancialBreakdown
    refund_initiated: bool = Field(..., description="Whether refund was automatically initiated")
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "success": True,
                "message": "Vehicle marked as sold successfully. Refund of ₹47,000 will be processed within 5-7 business days.",
                "sold_vehicle": {
                    "id": 1,
                    "vehicle_id": 123,
                    "seller_id": 456,
                    "selling_price": 850000,
                    "original_advance": 100000,
                    "total_monthly_deductions": 50000,
                    "closing_charge_percentage": 3,
                    "closing_charge_amount": 3000,
                    "refund_amount": 47000,
                    "refund_status": "PENDING",
                    "sold_date": "2026-12-09T10:30:00",
                    "closure_date": "2026-12-09T10:30:05",
                    "created_at": "2026-12-09T10:30:05"
                },
                "financial_breakdown": {
                    "original_advance": 100000,
                    "total_monthly_deductions": 50000,
                    "closing_charge_percentage": 3,
                    "closing_charge_amount": 3000,
                    "refund_amount": 47000
                },
                "refund_initiated": True
            }
        }


class SoldVehicleStatusResponse(BaseModel):
    """
    Sold vehicle status check.
    
    Interview Explanation:
    - Check status of sold vehicle
    - Track refund progress
    - View financial closure details
    """
    sold_vehicle: SoldVehicleResponse
    refund_status: RefundStatus
    refund_message: str
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "sold_vehicle": {
                    "id": 1,
                    "vehicle_id": 123,
                    "seller_id": 456,
                    "selling_price": 850000,
                    "original_advance": 100000,
                    "total_monthly_deductions": 50000,
                    "closing_charge_percentage": 3,
                    "closing_charge_amount": 3000,
                    "refund_amount": 47000,
                    "refund_status": "PROCESSING",
                    "sold_date": "2026-12-09T10:30:00",
                    "closure_date": "2026-12-09T10:30:05",
                    "created_at": "2026-12-09T10:30:05"
                },
                "refund_status": "PROCESSING",
                "refund_message": "Refund is being processed by payment gateway. Expected completion: 5-7 business days."
            }
        }


# ============================================================================
# INTERVIEW EXPLANATIONS
# ============================================================================

"""
PHASE 11 - SOLD VEHICLE MANAGEMENT: SCHEMA DESIGN

1. Why separate MarkAsSoldRequest and MarkAsSoldResponse?
   Request: Input from seller (selling_price, optional closing_charge_percentage)
   Response: Complete result with calculations and next steps
   
   Separation provides:
   - Clear API contract
   - Input validation
   - Comprehensive feedback
   - Transparent calculations

2. Financial Breakdown Schema:
   Purpose: Show seller exactly how refund was calculated
   
   Transparency is critical:
   - Seller sees original advance
   - Seller sees monthly deductions
   - Seller sees closing charge
   - Seller understands refund amount
   
   Builds trust and reduces support queries.

3. Closing Charge Percentage Validation:
   Range: 3-5% (configurable)
   Default: 3%
   
   Why configurable?
   - Business might adjust based on market
   - Premium sellers might get lower rate (3%)
   - Standard sellers might pay higher (5%)
   - Stored per transaction for audit trail

4. Refund Amount Calculation:
   Formula: original_advance - total_monthly_deductions - closing_charge_amount
   
   Edge Cases:
   - Result = 0: No refund, still create SoldVehicle record
   - Result < 0: Shouldn't happen (monthly charges stop at 0 balance)
   - Result > 0: Initiate refund automatically
   
   The is_refund_eligible flag helps frontend show appropriate message.

5. Selling Price Validation:
   Min: ₹10,000 (prevents data entry errors)
   Max: ₹10,00,00,000 (10 crore - reasonable upper limit)
   
   Why validate?
   - Data quality
   - Prevent accidents (typo: ₹85,000,000 instead of ₹850,000)
   - Business intelligence accuracy

6. Sold Date Handling:
   Optional: Defaults to current time
   
   Use Cases:
   - Seller marks immediately: Use current time
   - Seller marks later: Provide actual sold date
   - Important for:
     * Financial reporting
     * Performance metrics (time to sell)
     * Audit trail

7. RefundStatus Enum Integration:
   Values: PENDING, INITIATED, PROCESSING, COMPLETED, FAILED, CANCELLED
   
   Imported from model: Ensures consistency
   - Same enum in model and schema
   - No string mismatch errors
   - Type safety
   - Frontend can rely on exact values

8. Response Messages:
   Dynamic based on refund amount:
   - Refund > 0: "Refund of ₹X will be processed within 5-7 business days"
   - Refund = 0: "Vehicle marked as sold. No refund due (advance fully utilized)"
   
   User Experience:
   - Clear expectations
   - No confusion
   - Reduced support tickets

9. from_attributes = True:
   Allows Pydantic to create response from SQLAlchemy model:
   
   sold_vehicle = SoldVehicle(...)  # SQLAlchemy model
   response = SoldVehicleResponse.from_orm(sold_vehicle)  # Works!
   
   Critical for FastAPI ORM mode.

10. JSON Schema Examples:
    Help with:
    - API documentation (Swagger UI)
    - Frontend development (see expected format)
    - Testing (copy examples for test data)
    - Developer onboarding (self-documenting)
    
    Example values should be realistic:
    - ₹8,50,000 selling price (mid-range car)
    - ₹1,00,000 advance (10%)
    - ₹50,000 deductions (5 months)
    - ₹3,000 closing charge (3%)
    - ₹47,000 refund
"""
