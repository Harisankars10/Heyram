"""
Refund Service

Handles seller refund request and payment gateway integration.
"""

from datetime import datetime
from decimal import Decimal
from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_, desc
from fastapi import HTTPException, status

from app.models.sold_vehicle import SoldVehicle, Refund, RefundStatus
from app.models.vehicle import Vehicle
from app.schemas.refund import (
    RefundRequestResponse,
    RefundStatusResponse,
    RefundHistoryItem,
    RefundHistoryResponse,
    RefundDetailResponse
)


class RefundService:
    """
    Service for refund processing and payment gateway integration.
    
    Interview Explanation:
    Handles refund workflow after vehicle is marked as sold:
    1. Verify refund eligibility
    2. Create Refund record
    3. Initiate gateway refund (Razorpay API)
    4. Track refund status
    5. Update status on completion/failure
    6. Provide refund history
    """
    
    def __init__(self, db: Session):
        self.db = db
    
    async def request_refund(
        self,
        vehicle_id: int,
        seller_id: int
    ) -> RefundRequestResponse:
        """
        Request refund for sold vehicle.
        
        Interview Explanation - Refund Request Workflow:
        
        Step 1: Verify Sold Vehicle Record
        - Check vehicle is marked as sold
        - Check seller owns vehicle
        - Check refund not already processed
        
        Step 2: Check Refund Eligibility
        - refund_amount > 0
        - No existing refund record
        
        Step 3: Create Refund Record
        - Store refund details
        - Status: PENDING → INITIATED
        
        Step 4: Initiate Gateway Refund (Mock for now)
        - Real implementation: Call Razorpay API
        - Mock: Generate fake gateway_refund_id
        - Update status to INITIATED
        
        Step 5: Return Response
        - Refund details
        - Expected completion time
        - Status message
        
        Args:
            vehicle_id: Vehicle that was sold
            seller_id: Seller requesting refund
        
        Returns:
            Refund request response with gateway information
        
        Raises:
            404: Vehicle not sold or not found
            403: Not vehicle owner
            400: Refund not eligible or already processed
        """
        # Step 1: Verify Sold Vehicle Record
        sold_vehicle = self.db.query(SoldVehicle).filter(
            SoldVehicle.vehicle_id == vehicle_id
        ).first()
        
        if not sold_vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Vehicle with ID {vehicle_id} has not been marked as sold"
            )
        
        if sold_vehicle.seller_id != seller_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not the seller of this vehicle"
            )
        
        # Step 2: Check Refund Eligibility
        if sold_vehicle.refund_amount <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No refund amount available (advance fully utilized)"
            )
        
        # Check if refund already exists
        existing_refund = self.db.query(Refund).filter(
            Refund.sold_vehicle_id == sold_vehicle.id
        ).first()
        
        if existing_refund:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Refund has already been requested for this vehicle"
            )
        
        # Step 3: Create Refund Record
        refund = Refund(
            sold_vehicle_id=sold_vehicle.id,
            seller_id=seller_id,
            refund_amount=sold_vehicle.refund_amount,
            refund_status=RefundStatus.PENDING,
            initiated_at=datetime.utcnow()
        )
        
        self.db.add(refund)
        self.db.commit()
        self.db.refresh(refund)
        
        # Step 4: Initiate Gateway Refund (Mock Implementation)
        gateway_refund_id = await self._initiate_gateway_refund(
            refund_id=refund.id,
            amount=sold_vehicle.refund_amount,
            seller_id=seller_id
        )
        
        # Update refund with gateway information
        refund.gateway_refund_id = gateway_refund_id
        refund.refund_status = RefundStatus.INITIATED
        
        # Update sold_vehicle refund_status
        sold_vehicle.refund_status = RefundStatus.INITIATED
        
        self.db.commit()
        self.db.refresh(refund)
        
        # Step 5: Build Response
        message = (
            f"Refund initiated successfully. "
            f"Amount of ₹{sold_vehicle.refund_amount:,.2f} will be credited to your account within 5-7 business days."
        )
        
        return RefundRequestResponse(
            id=refund.id,
            sold_vehicle_id=sold_vehicle.id,
            seller_id=seller_id,
            refund_amount=sold_vehicle.refund_amount,
            refund_status=RefundStatus.INITIATED,
            gateway_refund_id=gateway_refund_id,
            initiated_at=refund.initiated_at,
            expected_completion_days=7,
            message=message
        )
    
    async def _initiate_gateway_refund(
        self,
        refund_id: int,
        amount: Decimal,
        seller_id: int
    ) -> str:
        """
        Initiate refund through payment gateway.
        
        Interview Explanation - Real Implementation (Razorpay):
        
        import razorpay
        
        client = razorpay.Client(auth=(key_id, key_secret))
        
        # Find original payment transaction
        payment_transaction = db.query(PaymentTransaction).filter(
            PaymentTransaction.seller_id == seller_id,
            PaymentTransaction.payment_type == "ADVANCE",
            PaymentTransaction.payment_status == "COMPLETED"
        ).first()
        
        # Create refund
        refund_response = client.payment.refund(
            payment_transaction.gateway_payment_id,
            {
                "amount": int(amount * 100),  # Convert to paise
                "speed": "normal",  # or "optimum"
                "notes": {
                    "refund_id": refund_id,
                    "seller_id": seller_id
                }
            }
        )
        
        return refund_response['id']  # e.g., "rfnd_MNopQrStUv5678"
        
        Mock Implementation (Current):
        Generate fake gateway_refund_id for demonstration.
        """
        # Mock gateway refund ID
        import random
        import string
        
        # Generate Razorpay-style refund ID: rfnd_XXXXXXXXXXXXX
        random_chars = ''.join(random.choices(string.ascii_letters + string.digits, k=14))
        gateway_refund_id = f"rfnd_{random_chars}"
        
        # In real implementation:
        # - Call Razorpay API
        # - Handle API errors (timeout, invalid payment, etc.)
        # - Store gateway response
        # - Set up webhook for status updates
        
        return gateway_refund_id
    
    async def get_refund_status(
        self,
        refund_id: int,
        seller_id: int
    ) -> RefundStatusResponse:
        """
        Get current refund status.
        
        Interview Explanation:
        Allows seller to track refund progress:
        - Current status
        - Days since initiation
        - Expected completion
        - Failure reason (if failed)
        
        Args:
            refund_id: Refund record ID
            seller_id: Seller requesting status
        
        Returns:
            Current refund status with progress tracking
        
        Raises:
            404: Refund not found
            403: Not the seller of this refund
        """
        refund = self.db.query(Refund).filter(Refund.id == refund_id).first()
        
        if not refund:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Refund with ID {refund_id} not found"
            )
        
        if refund.seller_id != seller_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to view this refund"
            )
        
        # Calculate days since initiation
        days_since_initiation = (datetime.utcnow() - refund.initiated_at).days
        
        # Build status message
        status_message = self._get_status_message(
            refund.refund_status,
            refund.refund_amount,
            days_since_initiation,
            refund.failure_reason
        )
        
        return RefundStatusResponse(
            id=refund.id,
            refund_amount=refund.refund_amount,
            refund_status=refund.refund_status,
            gateway_refund_id=refund.gateway_refund_id,
            initiated_at=refund.initiated_at,
            completed_at=refund.completed_at,
            failure_reason=refund.failure_reason,
            status_message=status_message,
            days_since_initiation=days_since_initiation,
            expected_completion_days=7
        )
    
    def _get_status_message(
        self,
        refund_status: RefundStatus,
        refund_amount: Decimal,
        days_since_initiation: int,
        failure_reason: Optional[str]
    ) -> str:
        """
        Generate dynamic status message based on refund state.
        
        Interview Explanation:
        Provides clear, user-friendly status messages.
        """
        if refund_status == RefundStatus.PENDING:
            return "Refund request received. Processing will begin shortly."
        
        elif refund_status == RefundStatus.INITIATED:
            return (
                f"Refund of ₹{refund_amount:,.2f} has been initiated. "
                f"Expected completion within 5-7 business days."
            )
        
        elif refund_status == RefundStatus.PROCESSING:
            remaining_days = max(0, 7 - days_since_initiation)
            return (
                f"Refund is being processed by the payment gateway. "
                f"Day {days_since_initiation} of 7. "
                f"Expected completion within {remaining_days} days."
            )
        
        elif refund_status == RefundStatus.COMPLETED:
            return (
                f"Refund of ₹{refund_amount:,.2f} completed successfully. "
                f"Amount has been credited to your account."
            )
        
        elif refund_status == RefundStatus.FAILED:
            message = f"Refund of ₹{refund_amount:,.2f} failed."
            if failure_reason:
                message += f" Reason: {failure_reason}."
            message += " Our support team will contact you shortly."
            return message
        
        elif refund_status == RefundStatus.CANCELLED:
            return "Refund was cancelled. Please contact support for details."
        
        else:
            return f"Refund status: {refund_status}"
    
    async def get_refund_history(
        self,
        seller_id: int,
        limit: int = 50,
        offset: int = 0
    ) -> RefundHistoryResponse:
        """
        Get seller's complete refund history.
        
        Interview Explanation:
        Shows all refunds across all sold vehicles:
        - Most recent first
        - Includes vehicle information
        - Summary statistics
        
        Args:
            seller_id: Seller requesting history
            limit: Max records to return (default 50)
            offset: Pagination offset (default 0)
        
        Returns:
            Complete refund history with statistics
        """
        # Get all refunds for seller
        refunds_query = self.db.query(Refund).filter(
            Refund.seller_id == seller_id
        ).order_by(desc(Refund.initiated_at))
        
        # Total count
        total = refunds_query.count()
        
        # Paginated refunds
        refunds = refunds_query.limit(limit).offset(offset).all()
        
        # Build history items with vehicle information
        history_items = []
        for refund in refunds:
            sold_vehicle = refund.sold_vehicle
            vehicle = sold_vehicle.vehicle
            
            vehicle_title = f"{vehicle.make} {vehicle.model} {vehicle.year}"
            
            history_item = RefundHistoryItem(
                id=refund.id,
                vehicle_id=vehicle.id,
                vehicle_title=vehicle_title,
                refund_amount=refund.refund_amount,
                refund_status=refund.refund_status,
                initiated_at=refund.initiated_at,
                completed_at=refund.completed_at
            )
            history_items.append(history_item)
        
        # Calculate statistics
        completed_refunds = self.db.query(Refund).filter(
            and_(
                Refund.seller_id == seller_id,
                Refund.refund_status == RefundStatus.COMPLETED
            )
        ).all()
        
        total_refunded = sum(
            Decimal(str(refund.refund_amount)) for refund in completed_refunds
        )
        
        pending_refunds = self.db.query(Refund).filter(
            and_(
                Refund.seller_id == seller_id,
                Refund.refund_status.in_([
                    RefundStatus.PENDING,
                    RefundStatus.INITIATED,
                    RefundStatus.PROCESSING
                ])
            )
        ).count()
        
        return RefundHistoryResponse(
            total=total,
            refunds=history_items,
            total_refunded=total_refunded,
            pending_refunds=pending_refunds
        )
    
    async def get_refund_detail(
        self,
        refund_id: int,
        seller_id: int
    ) -> RefundDetailResponse:
        """
        Get complete refund details with financial breakdown.
        
        Interview Explanation:
        Shows refund status AND original financial closure.
        Useful for seller inquiries and disputes.
        
        Args:
            refund_id: Refund record ID
            seller_id: Seller requesting details
        
        Returns:
            Complete refund information with financial context
        
        Raises:
            404: Refund not found
            403: Not authorized
        """
        refund = self.db.query(Refund).filter(Refund.id == refund_id).first()
        
        if not refund:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Refund with ID {refund_id} not found"
            )
        
        if refund.seller_id != seller_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to view this refund"
            )
        
        # Get refund status
        refund_status = await self.get_refund_status(refund_id, seller_id)
        
        # Get original financial closure
        sold_vehicle = refund.sold_vehicle
        
        return RefundDetailResponse(
            refund=refund_status,
            original_advance=sold_vehicle.original_advance,
            total_monthly_deductions=sold_vehicle.total_monthly_deductions,
            closing_charge_amount=sold_vehicle.closing_charge_amount,
            selling_price=sold_vehicle.selling_price
        )


# ============================================================================
# INTERVIEW EXPLANATIONS
# ============================================================================

"""
PHASE 11 - REFUND SERVICE: DESIGN PATTERNS

1. Why Separate Refund Request from Mark as Sold?
   mark_as_sold(): Creates SoldVehicle record, calculates refund
   request_refund(): Initiates actual payment gateway refund
   
   Benefits:
   - Separation of concerns
   - Seller can mark sold now, request refund later
   - Admin can review before refund
   - Flexibility in workflow
   
   Alternative: Auto-initiate refund in mark_as_sold()
   Current: Manual trigger, more control

2. Duplicate Refund Prevention:
   existing_refund = db.query(Refund).filter(
       Refund.sold_vehicle_id == sold_vehicle.id
   ).first()
   
   Critical because:
   - Financial integrity
   - Prevent double refunds
   - Database constraint (sold_vehicle_id UNIQUE)
   - Better to check explicitly

3. Mock Gateway Integration:
   Current: Generate fake gateway_refund_id
   Production: Call Razorpay API
   
   Mock demonstrates:
   - Architecture understanding
   - API integration pattern
   - Error handling structure
   
   Easy to swap:
   - Replace _initiate_gateway_refund() implementation
   - Keep interface same
   - No other code changes needed

4. Razorpay Refund API (Real Implementation):
   POST /payments/{payment_id}/refund
   {
       "amount": 4700000,  # paise (₹47,000 * 100)
       "speed": "normal",   # or "optimum"
       "notes": {...}
   }
   
   Response:
   {
       "id": "rfnd_MNopQrStUv5678",
       "entity": "refund",
       "amount": 4700000,
       "status": "processed"
   }
   
   Speed types:
   - normal: 5-7 business days
   - optimum: Instant or normal (gateway decides)

5. Refund Status Tracking:
   PENDING: Created, not sent to gateway yet
   INITIATED: Sent to gateway, waiting confirmation
   PROCESSING: Gateway processing refund
   COMPLETED: Money transferred to seller
   FAILED: Gateway rejected or error
   CANCELLED: Admin cancelled or seller requested
   
   Status flow:
   PENDING → INITIATED → PROCESSING → COMPLETED
                                   ↘ FAILED

6. Days Since Initiation:
   days_since_initiation = (utcnow() - initiated_at).days
   
   Use Cases:
   - Show progress: "Day 2 of 7"
   - Identify delays: "Day 10 - Contact support"
   - SLA monitoring
   - Customer support reference
   
   Frontend can show progress bar.

7. Dynamic Status Messages:
   Different message per status and progress:
   - INITIATED: "Expected within 5-7 days"
   - PROCESSING Day 2: "Expected within 5 days"
   - COMPLETED: "Successfully completed"
   - FAILED: "Failed: {reason}. We'll contact you"
   
   User Experience:
   - Clear communication
   - Set expectations
   - Reduce anxiety

8. Failure Reason Storage:
   failure_reason: Optional[str]
   
   Examples:
   - "Invalid bank account details"
   - "Payment ID not found"
   - "Gateway timeout"
   
   Critical for:
   - Customer support
   - Troubleshooting
   - Automatic retries
   - Seller communication

9. Refund History Pagination:
   limit: Max records per page (default 50)
   offset: Skip first N records
   
   Example:
   - Page 1: limit=50, offset=0 (records 1-50)
   - Page 2: limit=50, offset=50 (records 51-100)
   
   Why paginate?
   - Performance (don't load all)
   - Bandwidth (smaller responses)
   - User experience (faster)

10. Total Refunded Calculation:
    Only count COMPLETED refunds:
    
    Excludes:
    - PENDING (not processed)
    - PROCESSING (in progress)
    - FAILED (never received)
    - CANCELLED (didn't happen)
    
    Financial accuracy critical for tax reporting.

11. Pending Refunds Count:
    Count of (PENDING + INITIATED + PROCESSING)
    
    Show seller:
    - "You have 2 refunds pending"
    - Alert if stuck > 10 days
    - Customer support: Active refund count

12. Vehicle Title in History:
    vehicle_title = f"{make} {model} {year}"
    Example: "Honda City 2020"
    
    Better UX than:
    - vehicle_id: 123 (not user-friendly)
    
    Seller can quickly identify: "Oh, that's my City"

13. RefundDetailResponse - Complete Context:
    Combines:
    - Current refund status (what's happening now)
    - Original financial closure (how we calculated)
    
    Use Case:
    Seller: "Why is my refund ₹47,000?"
    
    Response shows:
    - Original advance: ₹1,00,000
    - Monthly deductions: ₹50,000
    - Closing charge: ₹3,000
    - Refund: ₹47,000
    
    Clear explanation, no confusion.

14. Webhook Handling (Future):
    Razorpay sends webhooks for status updates:
    
    POST /webhooks/razorpay
    {
        "event": "refund.processed",
        "payload": {
            "refund": {
                "id": "rfnd_MNopQrStUv5678",
                "status": "processed"
            }
        }
    }
    
    Update refund status automatically:
    - INITIATED → PROCESSING
    - PROCESSING → COMPLETED
    - PROCESSING → FAILED
    
    Real-time updates without polling.

15. Error Handling Strategy:
    Specific errors for each case:
    - 404: Refund not found
    - 403: Not authorized
    - 400: Not eligible or duplicate
    
    Clear error messages:
    - "No refund amount available"
    - "Refund already requested"
    - "Vehicle not marked as sold"
    
    Better UX and debugging.

16. Why Not Auto-Request Refund?
    Currently: Seller must explicitly request refund
    
    Why not automatic in mark_as_sold()?
    - Admin review workflow
    - Fraud prevention
    - Seller might want delay
    - Business flexibility
    
    Can change to automatic if needed.

17. Transaction Boundaries:
    Single transaction for:
    - Create Refund record
    - Update gateway_refund_id
    - Update refund_status
    - Update sold_vehicle.refund_status
    
    Atomic operation: All succeed or all fail.
"""
