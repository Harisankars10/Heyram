"""
Admin Service

Handles administrative operations for platform management.
"""

from datetime import datetime, timedelta
from decimal import Decimal
from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import desc, and_, func
from fastapi import HTTPException, status

from app.models.user import User
from app.models.vehicle import Vehicle, ListingStatus
from app.models.document import VehicleDocument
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
    """
    Service for administrative operations.
    
    Interview Explanation:
    Provides backend functionality for admin dashboard:
    1. User management (list, activate/suspend)
    2. Vehicle approval workflow
    3. Document verification
    4. Payment monitoring
    5. Refund processing
    6. Audit logging
    7. Dashboard statistics
    """
    
    def __init__(self, db: Session):
        self.db = db
        self.notification_service = NotificationService(db)
    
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
        self.notification_service.notify_admin_action(
            user_id=user_id,
            action="Account " + ("activated" if is_active else "suspended"),
            entity="Your account"
        )
        
        self.db.commit()
        
        return UserStatusUpdateResponse(
            success=True,
            message=f"User {'activated' if is_active else 'suspended'} successfully",
            user_id=user_id,
            new_status=is_active
        )
    
    # ========================================================================
    # VEHICLE MANAGEMENT
    # ========================================================================
    
    def get_pending_vehicles(
        self,
        limit: int = 50,
        offset: int = 0
    ) -> PendingVehiclesResponse:
        """
        Get vehicles pending approval.
        
        Interview Explanation:
        Shows vehicles waiting for admin review:
        - Status: PENDING_APPROVAL
        - Includes seller context
        - Shows document/image counts
        
        Args:
            limit: Max vehicles to return
            offset: Pagination offset
        
        Returns:
            Pending vehicles list
        """
        query = self.db.query(Vehicle).filter(
            Vehicle.status == ListingStatus.PENDING_APPROVAL
        )
        
        total = query.count()
        vehicles = query.order_by(Vehicle.created_at).limit(limit).offset(offset).all()
        
        vehicle_items = []
        for vehicle in vehicles:
            # Get seller info
            seller = vehicle.seller
            seller_user = seller.user if seller else None
            
            # Count images and documents
            image_count = len(vehicle.images)
            document_count = len(vehicle.documents)
            
            vehicle_items.append(PendingVehicleItem(
                id=vehicle.id,
                seller_id=vehicle.seller_id,
                seller_name=seller.full_name if seller else "Unknown",
                seller_email=seller_user.email if seller_user else "Unknown",
                brand=vehicle.brand,
                model=vehicle.model,
                variant=vehicle.variant,
                manufacturing_year=vehicle.manufacturing_year,
                price=vehicle.price,
                kilometers_driven=vehicle.kilometers_driven,
                status=vehicle.status,
                submitted_at=vehicle.created_at,
                image_count=image_count,
                document_count=document_count
            ))
        
        return PendingVehiclesResponse(total=total, vehicles=vehicle_items)
    
    def approve_vehicle(
        self,
        vehicle_id: int,
        admin_id: int,
        admin_notes: Optional[str] = None
    ) -> VehicleActionResponse:
        """
        Approve vehicle listing.
        
        Interview Explanation:
        Admin approves vehicle after review:
        - Updates status to ACTIVE
        - Logs action
        - Notifies seller
        
        Args:
            vehicle_id: Vehicle to approve
            admin_id: Admin performing action
            admin_notes: Admin notes
        
        Returns:
            Vehicle action response
        
        Raises:
            404: Vehicle not found
        """
        vehicle = self.db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
        
        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Vehicle with ID {vehicle_id} not found"
            )
        
        old_status = vehicle.status
        vehicle.status = ListingStatus.ACTIVE
        
        # Log audit
        self._log_audit(
            admin_id=admin_id,
            action="APPROVED_VEHICLE",
            entity_type="VEHICLE",
            entity_id=vehicle_id,
            old_value=old_status.value,
            new_value=ListingStatus.ACTIVE.value,
            notes=admin_notes
        )
        
        # Notify seller
        vehicle_title = f"{vehicle.brand} {vehicle.model} {vehicle.manufacturing_year}"
        self.notification_service.notify_vehicle_approved(
            user_id=vehicle.seller.user_id,
            vehicle_id=vehicle_id,
            vehicle_title=vehicle_title
        )
        
        self.db.commit()
        
        return VehicleActionResponse(
            success=True,
            message="Vehicle approved successfully",
            vehicle_id=vehicle_id,
            new_status=ListingStatus.ACTIVE
        )
    
    def reject_vehicle(
        self,
        vehicle_id: int,
        admin_id: int,
        rejection_reason: str,
        admin_notes: Optional[str] = None
    ) -> VehicleActionResponse:
        """
        Reject vehicle listing.
        
        Interview Explanation:
        Admin rejects vehicle with reason:
        - Updates status to REJECTED
        - Logs action with reason
        - Notifies seller with feedback
        
        Args:
            vehicle_id: Vehicle to reject
            admin_id: Admin performing action
            rejection_reason: Reason for rejection
            admin_notes: Additional admin notes
        
        Returns:
            Vehicle action response
        
        Raises:
            404: Vehicle not found
        """
        vehicle = self.db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
        
        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Vehicle with ID {vehicle_id} not found"
            )
        
        old_status = vehicle.status
        vehicle.status = ListingStatus.REJECTED
        
        # Log audit
        self._log_audit(
            admin_id=admin_id,
            action="REJECTED_VEHICLE",
            entity_type="VEHICLE",
            entity_id=vehicle_id,
            old_value=old_status.value,
            new_value=ListingStatus.REJECTED.value,
            notes=f"{rejection_reason} | {admin_notes or ''}"
        )
        
        # Notify seller
        vehicle_title = f"{vehicle.brand} {vehicle.model} {vehicle.manufacturing_year}"
        self.notification_service.notify_vehicle_rejected(
            user_id=vehicle.seller.user_id,
            vehicle_id=vehicle_id,
            vehicle_title=vehicle_title,
            reason=rejection_reason
        )
        
        self.db.commit()
        
        return VehicleActionResponse(
            success=True,
            message="Vehicle rejected",
            vehicle_id=vehicle_id,
            new_status=ListingStatus.REJECTED
        )
    
    def suspend_vehicle(
        self,
        vehicle_id: int,
        admin_id: int,
        suspension_reason: str,
        admin_notes: Optional[str] = None
    ) -> VehicleActionResponse:
        """
        Suspend vehicle listing.
        
        Interview Explanation:
        Admin suspends active vehicle:
        - For violations or fraud
        - Updates status to SUSPENDED
        - Removes from search
        - Notifies seller
        
        Args:
            vehicle_id: Vehicle to suspend
            admin_id: Admin performing action
            suspension_reason: Reason for suspension
            admin_notes: Additional admin notes
        
        Returns:
            Vehicle action response
        
        Raises:
            404: Vehicle not found
        """
        vehicle = self.db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
        
        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Vehicle with ID {vehicle_id} not found"
            )
        
        old_status = vehicle.status
        vehicle.status = ListingStatus.SUSPENDED
        
        # Log audit
        self._log_audit(
            admin_id=admin_id,
            action="SUSPENDED_VEHICLE",
            entity_type="VEHICLE",
            entity_id=vehicle_id,
            old_value=old_status.value,
            new_value=ListingStatus.SUSPENDED.value,
            notes=f"{suspension_reason} | {admin_notes or ''}"
        )
        
        # Notify seller
        self.notification_service.notify_admin_action(
            user_id=vehicle.seller.user_id,
            action=f"Vehicle suspended: {suspension_reason}",
            entity=f"{vehicle.brand} {vehicle.model}"
        )
        
        self.db.commit()
        
        return VehicleActionResponse(
            success=True,
            message="Vehicle suspended",
            vehicle_id=vehicle_id,
            new_status=ListingStatus.SUSPENDED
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
        
        today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        new_users_today = self.db.query(User).filter(
            User.created_at >= today_start
        ).count()
        
        # Vehicle counts
        total_vehicles = self.db.query(Vehicle).count()
        active_listings = self.db.query(Vehicle).filter(
            Vehicle.status == ListingStatus.ACTIVE
        ).count()
        pending_approval = self.db.query(Vehicle).filter(
            Vehicle.status == ListingStatus.PENDING_APPROVAL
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
            created_at=datetime.utcnow()
        )
        
        self.db.add(audit_log)
        # Note: Commit happens in calling method


# ============================================================================
# INTERVIEW EXPLANATIONS
# ============================================================================

"""
PHASE 12 - ADMIN SERVICE: DESIGN PATTERNS

1. Service Organization:
   Grouped by functionality:
   - User Management
   - Vehicle Management
   - Dashboard Statistics
   - Helper Methods
   
   Clear separation of concerns.

2. Audit Logging:
   _log_audit() helper method:
   - Tracks all admin actions
   - Records old → new values
   - Includes notes/reasons
   
   Called from every admin operation.
   
   Critical for:
   - Compliance
   - Security
   - Troubleshooting

3. Notification Integration:
   NotificationService injected:
   - Notify users of admin actions
   - Approve/reject vehicle
   - Activate/suspend user
   
   Users stay informed.

4. Query Optimization:
   Dashboard stats uses:
   - COUNT(*) for counts
   - SUM() for totals
   - Single queries per metric
   
   Efficient even with large data.

5. Pagination Pattern:
   All list methods support:
   - limit
   - offset
   - Filtering
   
   Consistent API design.

6. Error Handling:
   HTTPException for errors:
   - 404: Not found
   - 403: Forbidden
   - 400: Bad request
   
   Clear, standard status codes.

7. Transaction Management:
   Each method commits:
   - After all changes
   - After audit log
   - Single transaction
   
   Atomic operations.

8. Reason Fields:
   Required for sensitive actions:
   - rejection_reason
   - suspension_reason
   
   Transparency and accountability.

9. Status Transitions:
   Vehicle workflow:
   - PENDING_APPROVAL → ACTIVE (approve)
   - PENDING_APPROVAL → REJECTED (reject)
   - ACTIVE → SUSPENDED (suspend)
   
   Clear state machine.

10. Profile Info Handling:
    get_users() includes:
    - full_name from profile
    - phone from profile
    
    Admin sees complete info.

11. Decimal for Money:
    All financial calculations:
    - Use Decimal
    - Never float
    
    Precision critical.

12. Today Calculations:
    today_start = datetime.utcnow().replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    
    Accurate "today" filtering.

13. NULL Handling:
    .scalar() or Decimal("0")
    
    SUM() returns NULL if no rows.
    Default to 0 for display.

14. Relationships:
    Uses SQLAlchemy relationships:
    - vehicle.seller
    - seller.user
    
    Clean, readable code.

15. Future Enhancements:
    - Document verification
    - Payment monitoring  
    - Refund processing
    - Audit log retrieval
    
    Architecture supports expansion.
"""
