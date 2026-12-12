"""
Admin Service

Handles administrative operations for platform management.
"""

import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import desc, func
from fastapi import HTTPException, status

from app.core.config import settings
from app.models.user import User
from app.models.vehicle import Vehicle, ListingStatus
from app.models.document import VehicleDocument, DocumentVerification
from app.models.financial import SellerAdvance
from app.models.payment import PaymentTransaction
from app.models.sold_vehicle import SoldVehicle, Refund, RefundStatus
from app.models.notification import AuditLog
from app.schemas.admin import (
    UserListResponse,
    UserListItem,
    UserStatusUpdateResponse,
    PendingVehiclesResponse,
    PendingVehicleItem,
    VehicleActionResponse,
    PendingDocumentsResponse,
    PendingDocumentItem,
    DocumentVerifyResponse,
    PaymentTransactionsResponse,
    PaymentTransactionItem,
    PendingRefundsResponse,
    PendingRefundItem,
    RefundProcessResponse,
    AuditLogsResponse,
    AuditLogItem,
    DashboardStats
)
from app.services.notification_service import NotificationService


class AdminService:
    """Service for administrative operations and moderation workflows."""

    def __init__(self, db: Session):
        self.db = db
        self.notification_service = NotificationService(db)

    @staticmethod
    def _utcnow() -> datetime:
        """Return naive UTC timestamp matching SQLAlchemy DateTime columns."""
        return datetime.now(timezone.utc).replace(tzinfo=None)

    @staticmethod
    def _parse_ai_issues(raw: Optional[str]) -> Optional[List[str]]:
        if not raw:
            return None
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return [str(item) for item in parsed]
        except Exception:
            pass
        return [raw]
    
    # ========================================================================
    # USER MANAGEMENT
    # ========================================================================
    
    def get_users(
        self,
        limit: int = 50,
        offset: int = 0,
        role: Optional[str] = None,
        is_active: Optional[bool] = None
    ) -> UserListResponse:
        """
        Get list of users with filtering.
        
        Interview Explanation:
        Admin can view all platform users:
        - Filter by role (SELLER, BUYER, ADMIN)
        - Filter by status (active/inactive)
        - Paginated results
        
        Args:
            limit: Max users to return
            offset: Pagination offset
            role: Filter by role
            is_active: Filter by status
        
        Returns:
            User list with pagination
        """
        query = self.db.query(User)
        
        if role:
            query = query.filter(User.role == role)
        
        if is_active is not None:
            query = query.filter(User.is_active == is_active)
        
        total = query.count()
        users = query.order_by(desc(User.created_at)).limit(limit).offset(offset).all()
        
        # Build response with profile info
        user_items = []
        for user in users:
            full_name = None
            phone = None
            
            if user.role == "SELLER" and user.seller_profile:
                full_name = user.seller_profile.full_name
                phone = user.seller_profile.phone
            elif user.role == "BUYER" and user.buyer_profile:
                full_name = user.buyer_profile.full_name
                phone = user.buyer_profile.phone
            
            user_items.append(UserListItem(
                id=user.id,
                email=user.email,
                role=user.role,
                is_active=user.is_active,
                created_at=user.created_at,
                full_name=full_name,
                phone=phone
            ))
        
        return UserListResponse(total=total, users=user_items)
    
    def update_user_status(
        self,
        user_id: int,
        is_active: bool,
        admin_id: int,
        reason: Optional[str] = None
    ) -> UserStatusUpdateResponse:
        """
        Update user active status.
        
        Interview Explanation:
        Admin can activate or suspend users:
        - Suspend: Prevents login
        - Activate: Restores access
        - Logs action for audit
        - Notifies user
        
        Args:
            user_id: User to update
            is_active: New status
            admin_id: Admin performing action
            reason: Reason for change
        
        Returns:
            Status update response
        
        Raises:
            404: User not found
        """
        user = self.db.query(User).filter(User.id == user_id).first()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with ID {user_id} not found"
            )
        
        old_status = user.is_active
        user.is_active = is_active
        
        # Log audit
        self._log_audit(
            admin_id=admin_id,
            action=f"{'ACTIVATED' if is_active else 'SUSPENDED'}_USER",
            entity_type="USER",
            entity_id=user_id,
            old_value=str(old_status),
            new_value=str(is_active),
            notes=reason
        )
        
        # Notify user
        self.notification_service.notify_admin_action_sync(
            user_id=user_id,
            action="Account " + ("activated" if is_active else "suspended"),
            entity="Your account",
        )

        self.db.commit()

        return UserStatusUpdateResponse(
            success=True,
            message=f"User {'activated' if is_active else 'suspended'} successfully",
            user_id=user_id,
            new_status=is_active,
        )

    # ========================================================================
    # VEHICLE MANAGEMENT
    # ========================================================================

    def get_pending_vehicles(
        self,
        limit: int = 50,
        offset: int = 0,
    ) -> PendingVehiclesResponse:
        """Get vehicles waiting in PENDING_VERIFICATION or PENDING_APPROVAL."""
        query = self.db.query(Vehicle).filter(
            Vehicle.listing_status.in_(
                [ListingStatus.PENDING_VERIFICATION, ListingStatus.PENDING_APPROVAL]
            )
        )

        total = query.count()
        vehicles = query.order_by(Vehicle.created_at).limit(limit).offset(offset).all()

        vehicle_items = []
        for vehicle in vehicles:
            seller = vehicle.seller
            seller_user = seller.user if seller else None

            vehicle_items.append(
                PendingVehicleItem(
                    id=vehicle.id,
                    seller_id=vehicle.seller_id,
                    seller_name=seller.full_name if seller else "Unknown",
                    seller_email=seller_user.email if seller_user else "Unknown",
                    brand=vehicle.brand,
                    model=vehicle.model,
                    variant=vehicle.variant,
                    manufacturing_year=vehicle.manufacturing_year,
                    price=vehicle.selling_price,
                    kilometers_driven=vehicle.kilometers_driven,
                    status=vehicle.listing_status,
                    submitted_at=vehicle.submitted_at or vehicle.created_at,
                    image_count=len(vehicle.images),
                    document_count=len(vehicle.documents),
                )
            )

        return PendingVehiclesResponse(total=total, vehicles=vehicle_items)

    def approve_vehicle(
        self,
        vehicle_id: int,
        admin_id: int,
        admin_notes: Optional[str] = None,
    ) -> VehicleActionResponse:
        """Approve a vehicle: PENDING_APPROVAL until advance is paid, or ACTIVE if already paid."""
        vehicle = self.db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()

        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Vehicle with ID {vehicle_id} not found",
            )

        old_status = vehicle.listing_status
        if old_status not in (ListingStatus.PENDING_VERIFICATION, ListingStatus.PENDING_APPROVAL):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Only submitted listings (PENDING_VERIFICATION/PENDING_APPROVAL) can be approved "
                    f"(current: {getattr(old_status, 'value', old_status)})"
                ),
            )
        now = self._utcnow()

        paid_advance = (
            self.db.query(SellerAdvance)
            .filter(
                SellerAdvance.vehicle_id == vehicle_id,
                SellerAdvance.payment_status.in_(["PAID", "COMPLETED"]),
            )
            .first()
        )
        if paid_advance:
            new_status = ListingStatus.ACTIVE
            vehicle.activated_at = now
            message = "Vehicle approved and activated"
        else:
            new_status = ListingStatus.PENDING_APPROVAL
            message = "Vehicle approved and awaiting seller advance payment"

        vehicle.listing_status = new_status
        vehicle.approved_at = now

        self._log_audit(
            admin_id=admin_id,
            action="APPROVED_VEHICLE",
            entity_type="VEHICLE",
            entity_id=vehicle_id,
            old_value=old_status,
            new_value=new_status,
            notes=admin_notes,
        )

        if vehicle.seller:
            vehicle_title = f"{vehicle.brand} {vehicle.model} {vehicle.manufacturing_year}"
            self.notification_service.notify_vehicle_approved_sync(
                user_id=vehicle.seller.user_id,
                vehicle_id=vehicle_id,
                vehicle_title=vehicle_title,
            )

        self.db.commit()

        return VehicleActionResponse(
            success=True,
            message=message,
            vehicle_id=vehicle_id,
            new_status=new_status,
        )

    def reject_vehicle(
        self,
        vehicle_id: int,
        admin_id: int,
        rejection_reason: str,
        admin_notes: Optional[str] = None,
    ) -> VehicleActionResponse:
        """Reject vehicle listing and notify seller with feedback."""
        vehicle = self.db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()

        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Vehicle with ID {vehicle_id} not found",
            )

        old_status = vehicle.listing_status
        vehicle.listing_status = ListingStatus.REJECTED
        vehicle.status_reason = f"Rejected: {rejection_reason}"

        self._log_audit(
            admin_id=admin_id,
            action="REJECTED_VEHICLE",
            entity_type="VEHICLE",
            entity_id=vehicle_id,
            old_value=old_status,
            new_value=ListingStatus.REJECTED,
            notes=f"{rejection_reason} | {admin_notes or ''}",
        )

        if vehicle.seller:
            vehicle_title = f"{vehicle.brand} {vehicle.model} {vehicle.manufacturing_year}"
            self.notification_service.notify_vehicle_rejected_sync(
                user_id=vehicle.seller.user_id,
                vehicle_id=vehicle_id,
                vehicle_title=vehicle_title,
                reason=rejection_reason,
            )

        self.db.commit()

        return VehicleActionResponse(
            success=True,
            message="Vehicle rejected",
            vehicle_id=vehicle_id,
            new_status=ListingStatus.REJECTED,
        )

    def request_vehicle_correction(
        self,
        vehicle_id: int,
        admin_id: int,
        correction_notes: str,
        admin_notes: Optional[str] = None,
    ) -> VehicleActionResponse:
        """Return a listing to DRAFT so the seller can correct requested issues."""
        vehicle = self.db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()

        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Vehicle with ID {vehicle_id} not found",
            )

        old_status = vehicle.listing_status
        vehicle.listing_status = ListingStatus.DRAFT

        self._log_audit(
            admin_id=admin_id,
            action="REQUESTED_VEHICLE_CORRECTION",
            entity_type="VEHICLE",
            entity_id=vehicle_id,
            old_value=old_status,
            new_value=ListingStatus.DRAFT,
            notes=f"{correction_notes} | {admin_notes or ''}",
        )

        if vehicle.seller:
            self.notification_service.notify_admin_action_sync(
                user_id=vehicle.seller.user_id,
                action=f"Correction requested: {correction_notes}",
                entity=f"{vehicle.brand} {vehicle.model}",
            )

        self.db.commit()

        return VehicleActionResponse(
            success=True,
            message="Correction requested; listing returned to DRAFT",
            vehicle_id=vehicle_id,
            new_status=ListingStatus.DRAFT,
        )

    def suspend_vehicle(
        self,
        vehicle_id: int,
        admin_id: int,
        suspension_reason: str,
        admin_notes: Optional[str] = None,
    ) -> VehicleActionResponse:
        """Suspend an active vehicle listing and notify seller."""
        vehicle = self.db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()

        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Vehicle with ID {vehicle_id} not found",
            )

        old_status = vehicle.listing_status
        vehicle.listing_status = ListingStatus.SUSPENDED
        vehicle.status_reason = f"Suspended: {suspension_reason}"

        self._log_audit(
            admin_id=admin_id,
            action="SUSPENDED_VEHICLE",
            entity_type="VEHICLE",
            entity_id=vehicle_id,
            old_value=old_status,
            new_value=ListingStatus.SUSPENDED,
            notes=f"{suspension_reason} | {admin_notes or ''}",
        )

        if vehicle.seller:
            self.notification_service.notify_admin_action_sync(
                user_id=vehicle.seller.user_id,
                action=f"Vehicle suspended: {suspension_reason}",
                entity=f"{vehicle.brand} {vehicle.model}",
            )

        self.db.commit()

        return VehicleActionResponse(
            success=True,
            message="Vehicle suspended",
            vehicle_id=vehicle_id,
            new_status=ListingStatus.SUSPENDED,
        )
    
    # ========================================================================
    # DASHBOARD STATISTICS
    # ========================================================================
    
    def get_dashboard_stats(self) -> DashboardStats:
        """
        Get admin dashboard statistics.
        
        Interview Explanation:
        Single API call returns all key metrics:
        - User counts
        - Vehicle counts
        - Financial totals
        - Pending items
        
        Efficient queries using COUNT and SUM.
        
        Returns:
            Dashboard statistics
        """
        # User counts
        total_users = self.db.query(User).count()
        active_sellers = self.db.query(User).filter(
            User.role == "SELLER",
            User.is_active == True
        ).count()
        active_buyers = self.db.query(User).filter(
            User.role == "BUYER",
            User.is_active == True
        ).count()
        
        today_start = self._utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        new_users_today = self.db.query(User).filter(
            User.created_at >= today_start
        ).count()
        
        # Vehicle counts
        total_vehicles = self.db.query(Vehicle).count()
        active_listings = self.db.query(Vehicle).filter(
            Vehicle.listing_status == ListingStatus.ACTIVE
        ).count()
        pending_approval = self.db.query(Vehicle).filter(
            Vehicle.listing_status.in_(
                [ListingStatus.PENDING_VERIFICATION, ListingStatus.PENDING_APPROVAL]
            )
        ).count()
        sold_vehicles = self.db.query(SoldVehicle).count()
        
        # Financial totals
        total_revenue = self.db.query(
            func.sum(PaymentTransaction.amount)
        ).filter(
            PaymentTransaction.payment_status == "COMPLETED"
        ).scalar() or Decimal("0")
        
        pending_refunds_amount = self.db.query(
            func.sum(Refund.refund_amount)
        ).filter(
            Refund.refund_status.in_([
                RefundStatus.PENDING,
                RefundStatus.INITIATED,
                RefundStatus.PROCESSING
            ])
        ).scalar() or Decimal("0")
        
        today_revenue = self.db.query(
            func.sum(PaymentTransaction.amount)
        ).filter(
            PaymentTransaction.payment_status == "COMPLETED",
            PaymentTransaction.created_at >= today_start
        ).scalar() or Decimal("0")
        
        # Activity counts
        pending_documents = self.db.query(VehicleDocument).filter(
            VehicleDocument.verification_status == "PENDING"
        ).count()
        
        pending_refunds = self.db.query(Refund).filter(
            Refund.refund_status == RefundStatus.PENDING
        ).count()
        
        return DashboardStats(
            total_users=total_users,
            active_sellers=active_sellers,
            active_buyers=active_buyers,
            new_users_today=new_users_today,
            total_vehicles=total_vehicles,
            active_listings=active_listings,
            pending_approval=pending_approval,
            sold_vehicles=sold_vehicles,
            total_revenue=total_revenue,
            pending_refunds_amount=pending_refunds_amount,
            today_revenue=today_revenue,
            pending_documents=pending_documents,
            pending_refunds=pending_refunds
        )
    
    # ========================================================================
    # HELPER METHODS
    # ========================================================================
    
    def _log_audit(
        self,
        admin_id: int,
        action: str,
        entity_type: Optional[str] = None,
        entity_id: Optional[int] = None,
        old_value: Optional[str] = None,
        new_value: Optional[str] = None,
        notes: Optional[str] = None
    ):
        """
        Log admin action for audit trail.
        
        Interview Explanation:
        Records all admin actions:
        - Who: admin_id
        - What: action
        - When: created_at (automatic)
        - Where: entity_type, entity_id
        - How: old_value → new_value
        
        Critical for:
        - Compliance
        - Security
        - Troubleshooting
        - Accountability
        
        Args:
            admin_id: Admin performing action
            action: Action performed
            entity_type: Type of entity (USER, VEHICLE, etc.)
            entity_id: ID of entity
            old_value: Previous value
            new_value: New value
            notes: Additional notes
        """
        audit_log = AuditLog(
            user_id=admin_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            old_value=old_value,
            new_value=new_value,
            created_at=self._utcnow(),
        )
        self.db.add(audit_log)

    # ========================================================================
    # DOCUMENT, PAYMENT, REFUND & AUDIT MANAGEMENT
    # ========================================================================

    def get_pending_documents(
        self,
        limit: int = 50,
        offset: int = 0,
    ) -> PendingDocumentsResponse:
        """List documents awaiting admin verification along with AI scores."""
        query = self.db.query(VehicleDocument).filter(
            VehicleDocument.verification_status == "PENDING"
        )
        total = query.count()
        docs = query.order_by(VehicleDocument.uploaded_at).limit(limit).offset(offset).all()

        items = []
        for doc in docs:
            vehicle = doc.vehicle
            seller = vehicle.seller if vehicle else None
            ai_ver = (
                self.db.query(DocumentVerification)
                .filter(DocumentVerification.vehicle_document_id == doc.id)
                .order_by(desc(DocumentVerification.processed_at))
                .first()
            )
            items.append(
                PendingDocumentItem(
                    id=doc.id,
                    vehicle_id=doc.vehicle_id,
                    seller_id=vehicle.seller_id if vehicle else 0,
                    seller_name=seller.full_name if seller else "Unknown",
                    document_type=doc.document_type,
                    document_url=doc.document_url,
                    upload_date=doc.uploaded_at,
                    ai_verified=(ai_ver.verification_status == "VERIFIED") if ai_ver else None,
                    ai_confidence=(
                        Decimal(str(ai_ver.confidence_score))
                        if ai_ver and ai_ver.confidence_score is not None
                        else None
                    ),
                    ai_issues=self._parse_ai_issues(ai_ver.issues_found) if ai_ver else None,
                )
            )
        return PendingDocumentsResponse(total=total, documents=items)

    def verify_document(
        self,
        document_id: int,
        admin_id: int,
        is_verified: bool,
        admin_notes: Optional[str] = None,
    ) -> DocumentVerifyResponse:
        """Mark a pending document as VERIFIED or REJECTED and audit-log the action."""
        doc = self.db.query(VehicleDocument).filter(VehicleDocument.id == document_id).first()
        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document with ID {document_id} not found",
            )

        old_status = doc.verification_status
        new_status = "VERIFIED" if is_verified else "REJECTED"
        doc.verification_status = new_status
        doc.verified_at = self._utcnow()
        doc.verified_by = admin_id

        self._log_audit(
            admin_id=admin_id,
            action="VERIFIED_DOCUMENT" if is_verified else "REJECTED_DOCUMENT",
            entity_type="DOCUMENT",
            entity_id=document_id,
            old_value=old_status,
            new_value=new_status,
            notes=admin_notes,
        )

        if doc.vehicle and doc.vehicle.seller:
            self.notification_service.notify_admin_action_sync(
                user_id=doc.vehicle.seller.user_id,
                action=f"Document {doc.document_type} {new_status.lower()}",
                entity=f"{doc.vehicle.brand} {doc.vehicle.model}",
            )

        self.db.commit()

        return DocumentVerifyResponse(
            success=True,
            message="Document verified successfully" if is_verified else "Document rejected",
            document_id=document_id,
            is_verified=is_verified,
        )

    def get_payment_transactions(
        self,
        limit: int = 50,
        offset: int = 0,
        payment_status: Optional[str] = None,
        transaction_type: Optional[str] = None,
    ) -> PaymentTransactionsResponse:
        """List payment transactions for admin monitoring with totals."""
        query = self.db.query(PaymentTransaction)
        if payment_status:
            query = query.filter(PaymentTransaction.payment_status == payment_status)
        if transaction_type:
            query = query.filter(PaymentTransaction.transaction_type == transaction_type)

        total = query.count()
        total_amount = (
            query.with_entities(func.sum(PaymentTransaction.amount)).scalar()
            or Decimal("0")
        )
        txs = query.order_by(desc(PaymentTransaction.created_at)).limit(limit).offset(offset).all()

        items = []
        for tx in txs:
            meta = tx.get_metadata() if hasattr(tx, "get_metadata") else {}
            vehicle_id = meta.get("vehicle_id") if isinstance(meta, dict) else None
            if vehicle_id is not None:
                try:
                    vehicle_id = int(vehicle_id)
                except (TypeError, ValueError):
                    vehicle_id = None
            user = tx.user
            items.append(
                PaymentTransactionItem(
                    id=tx.id,
                    user_id=tx.user_id,
                    user_email=user.email if user else "Unknown",
                    vehicle_id=vehicle_id,
                    payment_type=tx.transaction_type,
                    amount=tx.amount,
                    payment_status=tx.payment_status,
                    gateway_payment_id=tx.gateway_payment_id,
                    created_at=tx.created_at,
                    completed_at=tx.paid_at,
                )
            )
        return PaymentTransactionsResponse(
            total=total,
            total_amount=total_amount,
            transactions=items,
        )

    def get_pending_refunds(
        self,
        limit: int = 50,
        offset: int = 0,
    ) -> PendingRefundsResponse:
        """List refunds awaiting admin processing or completion."""
        pending_statuses = [
            RefundStatus.PENDING,
            RefundStatus.INITIATED,
            RefundStatus.PROCESSING,
        ]
        query = self.db.query(Refund).filter(Refund.refund_status.in_(pending_statuses))
        total = query.count()
        total_amount = (
            query.with_entities(func.sum(Refund.refund_amount)).scalar()
            or Decimal("0")
        )
        refunds = query.order_by(Refund.initiated_at).limit(limit).offset(offset).all()

        items = []
        for refund in refunds:
            sold = refund.sold_vehicle
            vehicle = sold.vehicle if sold else None
            seller = refund.seller
            seller_user = seller.user if seller else None
            items.append(
                PendingRefundItem(
                    id=refund.id,
                    seller_id=refund.seller_id,
                    seller_name=seller.full_name if seller else "Unknown",
                    seller_email=seller_user.email if seller_user else "Unknown",
                    vehicle_id=sold.vehicle_id if sold else 0,
                    vehicle_title=(
                        f"{vehicle.brand} {vehicle.model} {vehicle.manufacturing_year}"
                        if vehicle
                        else "Unknown Vehicle"
                    ),
                    refund_amount=refund.refund_amount,
                    refund_status=refund.refund_status,
                    gateway_refund_id=refund.gateway_refund_id,
                    initiated_at=refund.initiated_at,
                )
            )
        return PendingRefundsResponse(total=total, total_amount=total_amount, refunds=items)

    def process_refund(
        self,
        refund_id: int,
        admin_id: int,
        action: str,
        admin_notes: Optional[str] = None,
    ) -> RefundProcessResponse:
        """Approve or reject a pending refund and initiate Razorpay refund when configured."""
        normalized_action = (action or "").strip().lower()
        if normalized_action not in ("approve", "reject"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid action. Must be 'approve' or 'reject'.",
            )

        refund = self.db.query(Refund).filter(Refund.id == refund_id).first()
        if not refund:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Refund with ID {refund_id} not found",
            )

        if refund.refund_status in (RefundStatus.COMPLETED, RefundStatus.CANCELLED):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Refund {refund_id} is already finalized ({refund.refund_status})",
            )

        old_status = refund.refund_status
        now = self._utcnow()

        if normalized_action == "approve":
            payment_tx = (
                self.db.query(PaymentTransaction)
                .filter(PaymentTransaction.id == refund.payment_transaction_id)
                .first()
                if refund.payment_transaction_id
                else None
            )
            gateway_payment_id = payment_tx.gateway_payment_id if payment_tx else None
            has_live_razorpay = (
                gateway_payment_id
                and not str(gateway_payment_id).startswith("pay_mock_")
                and settings.RAZORPAY_KEY_ID
                and settings.RAZORPAY_KEY_SECRET
                and not settings.RAZORPAY_KEY_SECRET.startswith("your-")
            )

            if Decimal(str(refund.refund_amount)) <= Decimal("0"):
                refund.refund_status = RefundStatus.COMPLETED
                refund.completed_at = now
                message = "Zero-balance refund marked completed"
            elif has_live_razorpay:
                try:
                    import razorpay

                    rzp = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
                    result = rzp.payment.refund(
                        gateway_payment_id,
                        {
                            "amount": int(Decimal(str(refund.refund_amount)) * 100),
                            "notes": {"refund_id": str(refund.id), "admin_id": str(admin_id)},
                        },
                    )
                    refund.gateway_refund_id = result.get("id")
                    refund.refund_status = (
                        RefundStatus.COMPLETED
                        if result.get("status") == "processed"
                        else RefundStatus.INITIATED
                    )
                    if refund.refund_status == RefundStatus.COMPLETED:
                        refund.completed_at = now
                    message = "Refund approved and submitted to payment gateway"
                except Exception as exc:
                    refund.refund_status = RefundStatus.FAILED
                    refund.failure_reason = str(exc)
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail=f"Payment gateway refund failed: {exc}",
                    )
            else:
                refund.gateway_refund_id = refund.gateway_refund_id or f"rfnd_mock_{int(now.timestamp())}_{refund.id}"
                refund.refund_status = RefundStatus.COMPLETED
                refund.completed_at = now
                message = "Refund approved and processed"

            if refund.sold_vehicle:
                refund.sold_vehicle.refund_status = refund.refund_status
        else:
            refund.refund_status = RefundStatus.CANCELLED
            refund.failure_reason = admin_notes or "Rejected by admin"
            if refund.sold_vehicle:
                refund.sold_vehicle.refund_status = RefundStatus.CANCELLED
            message = "Refund rejected"

        self._log_audit(
            admin_id=admin_id,
            action="APPROVED_REFUND" if normalized_action == "approve" else "REJECTED_REFUND",
            entity_type="REFUND",
            entity_id=refund.id,
            old_value=old_status,
            new_value=refund.refund_status,
            notes=admin_notes,
        )

        if refund.seller:
            self.notification_service.notify_admin_action_sync(
                user_id=refund.seller.user_id,
                action=f"Refund {refund.refund_status.lower()} (INR {refund.refund_amount})",
                entity=f"Refund #{refund.id}",
            )

        self.db.commit()

        return RefundProcessResponse(
            success=True,
            message=message,
            refund_id=refund.id,
            action_taken=normalized_action,
        )

    def get_audit_logs(
        self,
        limit: int = 100,
        offset: int = 0,
        entity_type: Optional[str] = None,
        action: Optional[str] = None,
    ) -> AuditLogsResponse:
        """Retrieve filtered audit log entries ordered newest first."""
        query = self.db.query(AuditLog)
        if entity_type:
            query = query.filter(AuditLog.entity_type == entity_type)
        if action:
            query = query.filter(AuditLog.action == action)

        total = query.count()
        logs = query.order_by(desc(AuditLog.created_at)).limit(limit).offset(offset).all()

        items = []
        for entry in logs:
            items.append(
                AuditLogItem(
                    id=entry.id,
                    user_id=entry.user_id,
                    user_email=entry.user.email if entry.user else None,
                    action=entry.action,
                    entity_type=entry.entity_type,
                    entity_id=entry.entity_id,
                    old_value=entry.old_value,
                    new_value=entry.new_value,
                    ip_address=entry.ip_address,
                    user_agent=entry.user_agent,
                    created_at=entry.created_at,
                )
            )
        return AuditLogsResponse(total=total, logs=items)

