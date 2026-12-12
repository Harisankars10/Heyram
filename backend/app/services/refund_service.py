"""
Refund Service

Handles seller refund request and payment gateway integration.
"""

from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_, desc
from fastapi import HTTPException, status

from app.core.config import settings
from app.models.sold_vehicle import SoldVehicle, Refund, RefundStatus
from app.models.vehicle import Vehicle
from app.models.financial import SellerAdvance
from app.models.payment import PaymentTransaction, TransactionType, TransactionStatus
from app.services.notification_service import NotificationService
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
        
        # Step 4: Initiate Gateway Refund (live Razorpay when configured & real payment_id exists)
        try:
            gateway_refund_id, payment_tx_id = await self._initiate_gateway_refund(
                refund_id=refund.id,
                vehicle_id=vehicle_id,
                amount=sold_vehicle.refund_amount,
                seller_id=seller_id
            )
        except HTTPException as exc:
            self._mark_refund_failed(refund, sold_vehicle, str(exc.detail))
            raise
        except Exception as exc:  # gateway/network errors from the Razorpay SDK
            reason = f"Gateway refund failed: {exc.__class__.__name__}: {exc}".strip()
            self._mark_refund_failed(refund, sold_vehicle, reason)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=reason,
            )
        
        refund.gateway_refund_id = gateway_refund_id
        refund.payment_transaction_id = payment_tx_id
        refund.refund_status = RefundStatus.INITIATED
        
        sold_vehicle.refund_status = RefundStatus.INITIATED
        
        self.db.commit()
        self.db.refresh(refund)

        if sold_vehicle.vehicle and sold_vehicle.vehicle.seller and sold_vehicle.vehicle.seller.user_id:
            try:
                NotificationService(self.db).notify_refund_initiated_sync(
                    user_id=sold_vehicle.vehicle.seller.user_id,
                    refund_id=refund.id,
                    refund_amount=float(sold_vehicle.refund_amount),
                )
            except Exception:
                pass
        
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
        vehicle_id: int,
        amount: Decimal,
        seller_id: int
    ) -> tuple[str, Optional[int]]:
        """Initiate refund via Razorpay when real payment exists, otherwise mock ID in test/dev."""
        advance_txs = self.db.query(PaymentTransaction).filter(
            PaymentTransaction.transaction_type == TransactionType.SELLER_ADVANCE,
            PaymentTransaction.payment_status.in_([TransactionStatus.COMPLETED, TransactionStatus.PAID, "COMPLETED"]),
        ).all()
        original_tx = next(
            (tx for tx in advance_txs if tx.get_metadata().get("vehicle_id") == vehicle_id),
            None,
        )
        payment_tx_id = original_tx.id if original_tx else None

        if (
            original_tx
            and original_tx.gateway_payment_id
            and not original_tx.gateway_payment_id.startswith("pay_mock")
            and settings.RAZORPAY_KEY_ID
            and settings.RAZORPAY_KEY_SECRET
        ):
            import razorpay
            client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
            refund_response = client.payment.refund(
                original_tx.gateway_payment_id,
                {
                    "amount": int(amount * 100),
                    "speed": "normal",
                    "notes": {
                        "refund_id": str(refund_id),
                        "vehicle_id": str(vehicle_id),
                        "seller_id": str(seller_id),
                    }
                }
            )
            return refund_response["id"], payment_tx_id

        if settings.is_production:
            # Never fabricate a gateway reference in production.
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="No captured advance payment found to refund against",
            )

        import random
        import string
        random_chars = ''.join(random.choices(string.ascii_letters + string.digits, k=14))
        return f"rfnd_mock_{random_chars}", payment_tx_id

    def _mark_refund_failed(self, refund, sold_vehicle, reason: str) -> None:
        """Persist a FAILED refund so it is visible to admins and can be retried."""
        refund.refund_status = RefundStatus.FAILED
        refund.failure_reason = reason[:500]
        sold_vehicle.refund_status = RefundStatus.FAILED
        self.db.commit()
    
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
            
            vehicle_title = f"{vehicle.brand} {vehicle.model} {vehicle.manufacturing_year}"
            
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
