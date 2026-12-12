"""
Sold Vehicle Service

Handles vehicle sold workflow and financial closure calculations.
"""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_, func
from fastapi import HTTPException, status

from app.models.vehicle import Vehicle, ListingStatus
from app.models.sold_vehicle import SoldVehicle, RefundStatus
from app.models.financial import SellerAdvance, MonthlyCharge, SellerBalance
from app.models.payment import PaymentTransaction, TransactionType, TransactionStatus
from app.core.config import settings
from app.services.notification_service import NotificationService
from app.schemas.sold_vehicle import (
    MarkAsSoldRequest,
    MarkAsSoldResponse,
    SoldVehicleResponse,
    FinancialBreakdown,
    SoldVehicleStatusResponse
)


class SoldVehicleService:
    """
    Service for sold vehicle management and financial closure.
    
    Interview Explanation:
    Handles complete workflow when seller marks vehicle as sold:
    1. Verify ownership and vehicle status
    2. Calculate closing charge (3-5% of original advance)
    3. Calculate refund amount
    4. Update vehicle status to SOLD
    5. Create SoldVehicle record
    6. Remove from public search (SOLD status automatically excludes)
    7. Initiate refund if amount > 0
    """
    
    def __init__(self, db: Session):
        self.db = db
    
    async def mark_as_sold(
        self,
        vehicle_id: int,
        seller_id: int,
        request: MarkAsSoldRequest
    ) -> MarkAsSoldResponse:
        """
        Mark vehicle as sold and calculate financial closure.
        
        Interview Explanation - Complete Workflow:
        
        Step 1: Verify Ownership
        - Check vehicle exists
        - Check seller owns vehicle
        - Check vehicle is ACTIVE (not already sold)
        
        Step 2: Get Financial Data
        - Find original advance payment transaction
        - Calculate total monthly deductions
        
        Step 3: Calculate Closing Charge
        - Formula: original_advance * closing_charge_percentage / 100
        - Example: ₹1,00,000 * 3 / 100 = ₹3,000
        
        Step 4: Calculate Refund
        - Formula: original_advance - total_deductions - closing_charge
        - Example: ₹1,00,000 - ₹50,000 - ₹3,000 = ₹47,000
        
        Step 5: Update Vehicle Status
        - Status: ACTIVE → SOLD
        - Automatically removed from public search
        
        Step 6: Create SoldVehicle Record
        - Store complete financial closure
        - Audit trail
        
        Step 7: Initiate Refund (if amount > 0)
        - Handled separately by RefundService
        
        Args:
            vehicle_id: Vehicle to mark as sold
            seller_id: Seller marking vehicle as sold
            request: Mark as sold request with selling price
        
        Returns:
            Complete sold vehicle response with financial breakdown
        
        Raises:
            404: Vehicle not found
            403: Not vehicle owner
            400: Vehicle already sold or invalid status
            400: No advance payment found
        """
        # Step 1: Verify Ownership and Status
        vehicle = self.db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Vehicle with ID {vehicle_id} not found"
            )
        
        if vehicle.seller_id != seller_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not the owner of this vehicle"
            )
        
        if vehicle.listing_status == ListingStatus.SOLD:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Vehicle is already marked as sold"
            )
        
        if vehicle.listing_status not in [ListingStatus.ACTIVE, ListingStatus.PENDING_APPROVAL]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot mark vehicle with status '{vehicle.listing_status}' as sold"
            )
        
        existing_sold = self.db.query(SoldVehicle).filter(
            SoldVehicle.vehicle_id == vehicle_id
        ).first()
        if existing_sold:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Vehicle already has a sold record"
            )
        
        # Step 2: Get Financial Data from SellerAdvance / MonthlyCharge / SellerBalance
        advance_record = self.db.query(SellerAdvance).filter(
            SellerAdvance.vehicle_id == vehicle_id,
            SellerAdvance.payment_status.in_(["PAID", "COMPLETED"]),
        ).first()

        if advance_record:
            original_advance = Decimal(str(advance_record.advance_amount))
        else:
            # Fallback: search completed SELLER_ADVANCE PaymentTransaction metadata for this vehicle
            advance_txs = self.db.query(PaymentTransaction).filter(
                PaymentTransaction.transaction_type == TransactionType.SELLER_ADVANCE,
                PaymentTransaction.payment_status.in_([TransactionStatus.COMPLETED, TransactionStatus.PAID, "COMPLETED"]),
            ).all()
            matched_tx = next(
                (tx for tx in advance_txs if tx.get_metadata().get("vehicle_id") == vehicle_id),
                None,
            )
            if not matched_tx:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="No advance payment found for this vehicle"
                )
            original_advance = Decimal(str(matched_tx.amount))

        monthly_deduction_sum = self.db.query(func.sum(MonthlyCharge.charge_amount)).filter(
            MonthlyCharge.vehicle_id == vehicle_id,
            MonthlyCharge.payment_status.in_(["COMPLETED", "PAID"]),
        ).scalar()
        total_monthly_deductions = Decimal(str(monthly_deduction_sum or 0))
        if total_monthly_deductions == 0 and vehicle.seller_balance:
            total_monthly_deductions = Decimal(str(vehicle.seller_balance.total_deductions or 0))
        
        # Step 3: Calculate Closing Charge
        # Platform-controlled business rule (CLOSING_CHARGE_PERCENTAGE, 3-5%);
        # the seller must not be able to choose their own closing charge.
        closing_charge_percentage = settings.CLOSING_CHARGE_PERCENTAGE
        closing_charge_amount = (
            original_advance * Decimal(str(closing_charge_percentage)) / Decimal("100")
        )
        
        # Step 4: Calculate Refund
        refund_amount = original_advance - total_monthly_deductions - closing_charge_amount
        if refund_amount < 0:
            refund_amount = Decimal("0")
        
        # Step 5: Update Vehicle Status
        sold_date = request.sold_date if request.sold_date else datetime.now(timezone.utc).replace(tzinfo=None)
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        vehicle.listing_status = ListingStatus.SOLD
        vehicle.sold_at = sold_date
        if vehicle.seller_balance:
            vehicle.seller_balance.remaining_balance = Decimal("0.00")
            vehicle.seller_balance.last_updated_at = now
        
        sold_vehicle = SoldVehicle(
            vehicle_id=vehicle_id,
            seller_id=seller_id,
            selling_price=request.selling_price,
            original_advance=original_advance,
            total_monthly_deductions=total_monthly_deductions,
            closing_charge_percentage=closing_charge_percentage,
            closing_charge_amount=closing_charge_amount,
            refund_amount=refund_amount,
            refund_status=RefundStatus.PENDING if refund_amount > 0 else RefundStatus.COMPLETED,
            sold_date=sold_date,
            closure_date=now
        )
        
        self.db.add(sold_vehicle)
        self.db.commit()
        self.db.refresh(sold_vehicle)

        # Notify seller of vehicle sold closure
        if vehicle.seller and vehicle.seller.user_id:
            try:
                vehicle_title = f"{vehicle.brand} {vehicle.model} {vehicle.manufacturing_year}"
                NotificationService(self.db).notify_vehicle_sold_sync(
                    user_id=vehicle.seller.user_id,
                    vehicle_id=vehicle.id,
                    vehicle_title=vehicle_title,
                    refund_amount=float(refund_amount),
                )
            except Exception:
                pass
        
        # Step 7: Build Response
        financial_breakdown = FinancialBreakdown(
            original_advance=original_advance,
            total_monthly_deductions=total_monthly_deductions,
            closing_charge_percentage=closing_charge_percentage,
            closing_charge_amount=closing_charge_amount,
            refund_amount=refund_amount
        )
        
        # Dynamic message based on refund amount
        if refund_amount > 0:
            message = (
                f"Vehicle marked as sold successfully. "
                f"Refund of ₹{refund_amount:,.2f} will be processed within 5-7 business days."
            )
            refund_initiated = True
        else:
            message = (
                "Vehicle marked as sold successfully. "
                "No refund due (advance amount fully utilized)."
            )
            refund_initiated = False
        
        sold_vehicle_response = SoldVehicleResponse.model_validate(sold_vehicle)
        
        return MarkAsSoldResponse(
            success=True,
            message=message,
            sold_vehicle=sold_vehicle_response,
            financial_breakdown=financial_breakdown,
            refund_initiated=refund_initiated
        )
    
    async def get_sold_vehicle_status(
        self,
        sold_vehicle_id: int,
        seller_id: int
    ) -> SoldVehicleStatusResponse:
        """
        Get sold vehicle status and refund progress.
        
        Interview Explanation:
        Allows seller to check:
        - Financial closure details
        - Refund status
        - Expected completion time
        
        Args:
            sold_vehicle_id: Sold vehicle record ID
            seller_id: Seller requesting status
        
        Returns:
            Sold vehicle status with refund information
        
        Raises:
            404: Sold vehicle not found
            403: Not the seller of this vehicle
        """
        sold_vehicle = self.db.query(SoldVehicle).filter(
            SoldVehicle.id == sold_vehicle_id
        ).first()
        
        if not sold_vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Sold vehicle record with ID {sold_vehicle_id} not found"
            )
        
        if sold_vehicle.seller_id != seller_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not the seller of this vehicle"
            )
        
        # Build status message based on refund status
        refund_status = sold_vehicle.refund_status
        refund_amount = sold_vehicle.refund_amount
        
        if refund_amount == 0:
            refund_message = "No refund applicable (advance amount fully utilized)."
        elif refund_status == RefundStatus.PENDING:
            refund_message = f"Refund of ₹{refund_amount:,.2f} will be initiated shortly."
        elif refund_status == RefundStatus.INITIATED:
            refund_message = f"Refund of ₹{refund_amount:,.2f} has been initiated. Expected completion: 5-7 business days."
        elif refund_status == RefundStatus.PROCESSING:
            refund_message = f"Refund of ₹{refund_amount:,.2f} is being processed by payment gateway. Expected completion: 2-5 business days."
        elif refund_status == RefundStatus.COMPLETED:
            refund_message = f"Refund of ₹{refund_amount:,.2f} has been completed successfully."
        elif refund_status == RefundStatus.FAILED:
            refund_message = f"Refund of ₹{refund_amount:,.2f} failed. Our team will contact you shortly."
        elif refund_status == RefundStatus.CANCELLED:
            refund_message = "Refund was cancelled. Contact support for details."
        else:
            refund_message = f"Refund status: {refund_status}"
        
        sold_vehicle_response = SoldVehicleResponse.model_validate(sold_vehicle)
        
        return SoldVehicleStatusResponse(
            sold_vehicle=sold_vehicle_response,
            refund_status=refund_status,
            refund_message=refund_message
        )
    
    async def get_sold_vehicle_by_vehicle_id(
        self,
        vehicle_id: int,
        seller_id: int
    ) -> Optional[SoldVehicleStatusResponse]:
        """
        Get sold vehicle record by vehicle ID.
        
        Interview Explanation:
        Convenience method to check if vehicle is sold and get status.
        Useful when seller has vehicle_id but not sold_vehicle_id.
        
        Args:
            vehicle_id: Original vehicle ID
            seller_id: Seller requesting status
        
        Returns:
            Sold vehicle status or None if not sold
        
        Raises:
            403: Not the seller of this vehicle
        """
        # Verify ownership
        vehicle = self.db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Vehicle with ID {vehicle_id} not found"
            )
        
        if vehicle.seller_id != seller_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not the owner of this vehicle"
            )
        
        # Find sold vehicle record
        sold_vehicle = self.db.query(SoldVehicle).filter(
            SoldVehicle.vehicle_id == vehicle_id
        ).first()
        
        if not sold_vehicle:
            return None
        
        return await self.get_sold_vehicle_status(sold_vehicle.id, seller_id)


# ============================================================================
# INTERVIEW EXPLANATIONS
# ============================================================================

"""
PHASE 11 - SOLD VEHICLE SERVICE: DESIGN PATTERNS

1. Why Async Methods?
   Even though database operations are synchronous (SQLAlchemy),
   we use async for:
   - Consistency with FastAPI async endpoints
   - Future-proofing for async database drivers
   - Non-blocking I/O when integrated with other async services
   
   Note: await keyword used even though operations are sync.
   FastAPI handles this correctly.

2. Ownership Verification First:
   Always check ownership BEFORE any operations:
   - Security: Prevent unauthorized access
   - User experience: Clear error messages
   - Audit: Know who attempted what
   
   Pattern:
   if vehicle.seller_id != seller_id:
       raise HTTPException(403, "Not owner")

3. Status Checks:
   Cannot mark as SOLD if:
   - Already SOLD (prevents duplicate)
   - REJECTED or EXPIRED (business logic)
   
   Can mark as SOLD if:
   - ACTIVE (normal case)
   - PENDING (admin hasn't approved yet, but seller wants to mark sold)
   
   This flexibility accommodates real-world scenarios.

4. Existing Sold Record Check:
   Double-check for existing sold_vehicle record:
   
   Why needed?
   - Database constraints might fail
   - Race condition (two simultaneous requests)
   - Data integrity
   
   Better to check explicitly than rely on constraint error.

5. Financial Calculation Precision:
   Use Decimal for all money calculations:
   
   original_advance = Decimal(str(advance_payment.amount))
   
   Why Decimal?
   - Exact decimal representation
   - No floating-point errors
   - Critical for financial accuracy
   
   Example error with float:
   0.1 + 0.2 = 0.30000000000000004 (float)
   0.1 + 0.2 = 0.3 (Decimal)

6. Total Monthly Deductions:
   Sum all MONTHLY_CHARGE transactions:
   
   monthly_deductions = db.query(PaymentTransaction).filter(
       payment_type == "MONTHLY_CHARGE",
       payment_status == "COMPLETED"
   ).all()
   
   Why only COMPLETED?
   - Don't count PENDING charges
   - Don't count FAILED charges
   - Only actual deductions
   
   Financial accuracy critical.

7. Negative Refund Prevention:
   if refund_amount < 0:
       refund_amount = Decimal("0")
   
   Shouldn't happen in normal flow, but:
   - Safety check
   - Database corruption
   - Manual adjustments
   - Business rule changes
   
   Never refund negative (seller owes money).

8. Sold Date Flexibility:
   sold_date = request.sold_date or datetime.utcnow()
   
   Use Cases:
   - Seller marks immediately: Use current time
   - Seller marks later: Use provided date
   - Admin marks on seller's behalf: Use actual sold date
   
   Flexibility for real-world scenarios.

9. RefundStatus Logic:
   if refund_amount > 0:
       refund_status = RefundStatus.PENDING
   else:
       refund_status = RefundStatus.COMPLETED
   
   Why COMPLETED for zero refund?
   - No refund to process
   - Workflow complete
   - No further action needed
   - Clear to seller

10. Dynamic Response Messages:
    Message changes based on refund_amount:
    - > 0: "Refund will be processed..."
    - = 0: "No refund due..."
    
    User Experience:
    - Clear communication
    - Set expectations
    - Reduce confusion
    - Better than generic "Success"

11. Commit and Refresh Pattern:
    db.add(sold_vehicle)
    db.commit()
    db.refresh(sold_vehicle)
    
    Why refresh?
    - Get auto-generated fields (id, timestamps)
    - Ensure latest data
    - Build accurate response
    
    Pattern used throughout application.

12. Error Handling Strategy:
    Specific HTTPException for each case:
    - 404: Resource not found
    - 403: Permission denied
    - 400: Business logic violation
    
    Specific errors help:
    - Frontend show appropriate message
    - Debugging
    - API documentation
    - User experience

13. get_sold_vehicle_by_vehicle_id Method:
    Convenience for frontend:
    
    Frontend has: vehicle_id
    Frontend needs: sold_vehicle status
    
    Without this method:
    - Frontend must first query sold_vehicle_id
    - Then query status
    - Two API calls
    
    With this method:
    - One API call
    - Better UX
    - Less bandwidth

14. Status Message Generation:
    Different message per RefundStatus:
    - PENDING: "Will be initiated..."
    - PROCESSING: "Being processed..."
    - COMPLETED: "Completed successfully"
    - FAILED: "Failed, we'll contact you"
    
    Transparency builds trust.

15. Financial Breakdown Response:
    Show complete calculation:
    - Original advance: ₹1,00,000
    - Monthly deductions: ₹50,000
    - Closing charge: ₹3,000
    - Refund: ₹47,000
    
    Why transparent?
    - Builds trust
    - Reduces support queries
    - Seller understands exactly what happened
    - Educational for seller

16. Transaction Boundaries:
    Single commit for:
    - Vehicle status update
    - SoldVehicle record creation
    
    Why single transaction?
    - Atomic operation
    - Both succeed or both fail
    - No inconsistent state
    - Database integrity

17. No Refund Initiation Here:
    SoldVehicleService creates record.
    RefundService handles actual refund.
    
    Separation of Concerns:
    - SoldVehicleService: Financial closure calculation
    - RefundService: Payment gateway integration
    
    Each service has single responsibility.
"""
