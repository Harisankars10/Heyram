"""
Notification Service

Handles creation and management of in-app notifications.
"""

import asyncio
import html
import logging
import threading
from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import desc, and_

from app.models.notification import Notification, NotificationType
from app.schemas.notification import (
    NotificationCreate,
    NotificationResponse,
    NotificationListResponse,
    MarkAsReadResponse,
    MarkAllAsReadResponse,
    DeleteNotificationResponse,
    NotificationTemplates
)

logger = logging.getLogger(__name__)


def _deliver_email_in_background(to_email: str, title: str, message: str) -> None:
    """Send the notification as an email without blocking the request (best-effort)."""
    from app.services.email_service import email_service

    safe_title, safe_msg = html.escape(title), html.escape(message)
    html_body = (
        f"<div style='font-family:Arial,sans-serif;max-width:560px'>"
        f"<h2 style='color:#1f2937'>{safe_title}</h2><p style='color:#374151'>{safe_msg}</p>"
        f"<p style='color:#9ca3af;font-size:12px'>You are receiving this because of activity on your "
        f"Car Marketplace account.</p></div>"
    )

    def _run():
        try:
            asyncio.run(email_service._send_email(to_email, title, html_body, message))
        except Exception as exc:  # never let email failures affect business flows
            logger.warning("Notification email to user failed: %s", exc)

    threading.Thread(target=_run, daemon=True).start()


class NotificationService:
    """
    Service for notification management.
    
    Interview Explanation:
    Handles all notification operations:
    1. Create notifications (triggered by events)
    2. Fetch user notifications (paginated)
    3. Mark as read (single or bulk)
    4. Delete notifications
    5. Count unread notifications
    
    Notifications are created automatically by other services
    when important events occur (payment success, vehicle approval, etc.)
    """
    
    def __init__(self, db: Session):
        self.db = db
    
    def create_notification_sync(
        self,
        user_id: int,
        notification_type: NotificationType,
        title: str,
        message: str,
        notification_metadata: Optional[str] = None
    ) -> Notification:
        """Create and persist a notification synchronously."""
        notif_type = notification_type.value if hasattr(notification_type, "value") else notification_type
        notification = Notification(
            user_id=user_id,
            notification_type=notif_type,
            title=title,
            message=message,
            notification_metadata=notification_metadata,
            is_read=False,
            sent_at=datetime.now(timezone.utc).replace(tzinfo=None)
        )
        self.db.add(notification)
        self.db.commit()
        self.db.refresh(notification)
        self._maybe_email(user_id, title, message)
        return notification

    def _maybe_email(self, user_id: int, title: str, message: str) -> None:
        """Mirror the in-app notification to email when SMTP is configured."""
        from app.core.config import settings
        if not (settings.EMAIL_NOTIFICATIONS_ENABLED and settings.is_smtp_configured):
            return
        try:
            from app.models.user import User
            user = self.db.query(User).filter(User.id == user_id).first()
            if user and user.email:
                _deliver_email_in_background(user.email, title, message)
        except Exception as exc:
            logger.warning("Could not queue notification email: %s", exc)

    async def create_notification(
        self,
        user_id: int,
        notification_type: NotificationType,
        title: str,
        message: str,
        notification_metadata: Optional[str] = None
    ) -> Notification:
        """Create a new notification."""
        return self.create_notification_sync(
            user_id=user_id,
            notification_type=notification_type,
            title=title,
            message=message,
            notification_metadata=notification_metadata,
        )
    
    async def get_user_notifications(
        self,
        user_id: int,
        limit: int = 50,
        offset: int = 0,
        unread_only: bool = False
    ) -> NotificationListResponse:
        """
        Get user's notifications with pagination.
        
        Interview Explanation:
        Fetches notifications for a user:
        - Paginated (limit/offset)
        - Optional filter for unread only
        - Sorted by most recent first
        - Includes unread count
        
        Args:
            user_id: User ID
            limit: Max notifications to return (default 50)
            offset: Number of notifications to skip (default 0)
            unread_only: If True, return only unread notifications
        
        Returns:
            Notification list with counts
        """
        # Build query
        query = self.db.query(Notification).filter(Notification.user_id == user_id)
        
        if unread_only:
            query = query.filter(Notification.is_read == False)
        
        # Sort by most recent first
        query = query.order_by(desc(Notification.sent_at))
        
        # Get total count
        total = query.count()
        
        # Get unread count
        unread_count = self.db.query(Notification).filter(
            and_(
                Notification.user_id == user_id,
                Notification.is_read == False
            )
        ).count()
        
        # Apply pagination
        notifications = query.limit(limit).offset(offset).all()
        
        # Convert to response models
        notification_responses = [
            NotificationResponse.model_validate(notification)
            for notification in notifications
        ]
        
        return NotificationListResponse(
            total=total,
            unread_count=unread_count,
            notifications=notification_responses
        )
    
    async def mark_as_read(
        self,
        notification_id: int,
        user_id: int
    ) -> MarkAsReadResponse:
        """
        Mark a single notification as read.
        
        Interview Explanation:
        Called when user clicks on a notification:
        - Updates is_read to True
        - Sets read_at timestamp
        - Verifies ownership (notification belongs to user)
        
        Args:
            notification_id: Notification ID to mark as read
            user_id: User ID (for ownership verification)
        
        Returns:
            Success response
        
        Raises:
            404: Notification not found
            403: Notification doesn't belong to user
        """
        from fastapi import HTTPException, status
        
        notification = self.db.query(Notification).filter(
            Notification.id == notification_id
        ).first()
        
        if not notification:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Notification with ID {notification_id} not found"
            )
        
        if notification.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to access this notification"
            )
        
        # Mark as read
        notification.is_read = True
        notification.read_at = datetime.utcnow()
        
        self.db.commit()
        
        return MarkAsReadResponse(
            success=True,
            message="Notification marked as read",
            notification_id=notification_id
        )
    
    async def mark_all_as_read(
        self,
        user_id: int
    ) -> MarkAllAsReadResponse:
        """
        Mark all user's notifications as read.
        
        Interview Explanation:
        Bulk operation for "Mark all as read" button:
        - Updates all unread notifications for user
        - Sets is_read = True
        - Sets read_at = current timestamp
        - Returns count of notifications marked
        
        Args:
            user_id: User ID
        
        Returns:
            Response with count of marked notifications
        """
        # Get all unread notifications
        unread_notifications = self.db.query(Notification).filter(
            and_(
                Notification.user_id == user_id,
                Notification.is_read == False
            )
        ).all()
        
        # Mark all as read
        current_time = datetime.utcnow()
        marked_count = 0
        
        for notification in unread_notifications:
            notification.is_read = True
            notification.read_at = current_time
            marked_count += 1
        
        self.db.commit()
        
        return MarkAllAsReadResponse(
            success=True,
            message="All notifications marked as read",
            marked_count=marked_count
        )
    
    async def delete_notification(
        self,
        notification_id: int,
        user_id: int
    ) -> DeleteNotificationResponse:
        """
        Delete a notification.
        
        Interview Explanation:
        Hard delete (permanent removal):
        - Removes notification from database
        - Verifies ownership before deletion
        - Cannot be undone
        
        Alternative approach: Soft delete
        - Set deleted=True flag instead of removing
        - Keeps data for analytics
        - Can be recovered
        
        Current: Hard delete (simpler, cleaner database)
        
        Args:
            notification_id: Notification ID to delete
            user_id: User ID (for ownership verification)
        
        Returns:
            Success response
        
        Raises:
            404: Notification not found
            403: Notification doesn't belong to user
        """
        from fastapi import HTTPException, status
        
        notification = self.db.query(Notification).filter(
            Notification.id == notification_id
        ).first()
        
        if not notification:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Notification with ID {notification_id} not found"
            )
        
        if notification.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to delete this notification"
            )
        
        # Delete notification
        self.db.delete(notification)
        self.db.commit()
        
        return DeleteNotificationResponse(
            success=True,
            message="Notification deleted successfully"
        )
    
    async def get_unread_count(self, user_id: int) -> int:
        """
        Get count of unread notifications for user.
        
        Interview Explanation:
        Quick count query for notification badge:
        - Returns integer count
        - Only unread notifications
        - Used for badge display: "🔔 (3)"
        
        Frontend polling:
        - Poll every 30 seconds
        - Update badge if count changes
        - Lightweight query
        
        Args:
            user_id: User ID
        
        Returns:
            Count of unread notifications
        """
        return self.db.query(Notification).filter(
            and_(
                Notification.user_id == user_id,
                Notification.is_read == False
            )
        ).count()
    
    # ========================================================================
    # HELPER METHODS - Using NotificationTemplates
    # ========================================================================
    
    async def notify_seller_registration(self, user_id: int, seller_name: str):
        """Notify seller upon registration."""
        title, message = NotificationTemplates.seller_registration(seller_name)
        await self.create_notification(
            user_id=user_id,
            notification_type=NotificationType.ACCOUNT,
            title=title,
            message=message
        )
    
    async def notify_vehicle_submitted(self, user_id: int, vehicle_id: int, vehicle_title: str):
        """Notify seller when vehicle is submitted."""
        title, message = NotificationTemplates.vehicle_submitted(vehicle_title)
        await self.create_notification(
            user_id=user_id,
            notification_type=NotificationType.VEHICLE,
            title=title,
            message=message,
            notification_metadata=f'{{"vehicle_id": {vehicle_id}}}'
        )
    
    async def notify_vehicle_approved(self, user_id: int, vehicle_id: int, vehicle_title: str):
        """Notify seller when vehicle is approved."""
        title, message = NotificationTemplates.vehicle_approved(vehicle_title)
        await self.create_notification(
            user_id=user_id,
            notification_type=NotificationType.VEHICLE,
            title=title,
            message=message,
            notification_metadata=f'{{"vehicle_id": {vehicle_id}}}'
        )
    
    async def notify_vehicle_rejected(self, user_id: int, vehicle_id: int, vehicle_title: str, reason: str):
        """Notify seller when vehicle is rejected."""
        title, message = NotificationTemplates.vehicle_rejected(vehicle_title, reason)
        await self.create_notification(
            user_id=user_id,
            notification_type=NotificationType.VEHICLE,
            title=title,
            message=message,
            notification_metadata=f'{{"vehicle_id": {vehicle_id}, "reason": "{reason}"}}'
        )
    
    async def notify_payment_success(self, user_id: int, payment_id: int, amount: float, payment_type: str):
        """Notify user of successful payment."""
        title, message = NotificationTemplates.payment_success(amount, payment_type)
        await self.create_notification(
            user_id=user_id,
            notification_type=NotificationType.PAYMENT,
            title=title,
            message=message,
            notification_metadata=f'{{"payment_id": {payment_id}, "amount": {amount}}}'
        )
    
    async def notify_payment_failed(self, user_id: int, amount: float, payment_type: str):
        """Notify user of failed payment."""
        title, message = NotificationTemplates.payment_failed(amount, payment_type)
        await self.create_notification(
            user_id=user_id,
            notification_type=NotificationType.PAYMENT,
            title=title,
            message=message
        )
    
    async def notify_monthly_charge(self, user_id: int, vehicle_id: int, amount: float, remaining_balance: float):
        """Notify seller of monthly charge deduction."""
        title, message = NotificationTemplates.monthly_charge_deducted(amount, remaining_balance)
        await self.create_notification(
            user_id=user_id,
            notification_type=NotificationType.PAYMENT,
            title=title,
            message=message,
            notification_metadata=f'{{"vehicle_id": {vehicle_id}, "amount": {amount}, "remaining_balance": {remaining_balance}}}'
        )
    
    async def notify_balance_warning(self, user_id: int, vehicle_id: int, remaining_balance: float, days_remaining: int):
        """Notify seller of low balance."""
        title, message = NotificationTemplates.balance_low_warning(remaining_balance, days_remaining)
        await self.create_notification(
            user_id=user_id,
            notification_type=NotificationType.PAYMENT,
            title=title,
            message=message,
            notification_metadata=f'{{"vehicle_id": {vehicle_id}, "remaining_balance": {remaining_balance}, "days_remaining": {days_remaining}}}'
        )
    
    async def notify_listing_expired(self, user_id: int, vehicle_id: int, vehicle_title: str):
        """Notify seller that listing has expired."""
        title, message = NotificationTemplates.listing_expired(vehicle_title)
        await self.create_notification(
            user_id=user_id,
            notification_type=NotificationType.VEHICLE,
            title=title,
            message=message,
            notification_metadata=f'{{"vehicle_id": {vehicle_id}}}'
        )
    
    async def notify_subscription_activated(self, user_id: int, subscription_id: int, expiry_date: str, contacts_remaining: int):
        """Notify buyer of subscription activation."""
        title, message = NotificationTemplates.subscription_activated(expiry_date, contacts_remaining)
        await self.create_notification(
            user_id=user_id,
            notification_type=NotificationType.SUBSCRIPTION,
            title=title,
            message=message,
            notification_metadata=f'{{"subscription_id": {subscription_id}}}'
        )
    
    async def notify_subscription_expiry_warning(self, user_id: int, subscription_id: int, hours_remaining: int, contacts_remaining: int):
        """Notify buyer that subscription is expiring soon."""
        title, message = NotificationTemplates.subscription_expiry_warning(hours_remaining, contacts_remaining)
        await self.create_notification(
            user_id=user_id,
            notification_type=NotificationType.SUBSCRIPTION,
            title=title,
            message=message,
            notification_metadata=f'{{"subscription_id": {subscription_id}}}'
        )
    
    async def notify_subscription_expired(self, user_id: int):
        """Notify buyer that subscription has expired."""
        title, message = NotificationTemplates.subscription_expired()
        await self.create_notification(
            user_id=user_id,
            notification_type=NotificationType.SUBSCRIPTION,
            title=title,
            message=message
        )
    
    async def notify_contact_unlocked(self, user_id: int, vehicle_id: int, vehicle_title: str, contacts_remaining: int):
        """Notify buyer that seller contact has been unlocked."""
        title, message = NotificationTemplates.contact_unlocked(vehicle_title, contacts_remaining)
        await self.create_notification(
            user_id=user_id,
            notification_type=NotificationType.SUBSCRIPTION,
            title=title,
            message=message,
            notification_metadata=f'{{"vehicle_id": {vehicle_id}}}'
        )
    
    async def notify_vehicle_sold(self, user_id: int, vehicle_id: int, vehicle_title: str, refund_amount: float):
        """Notify seller that vehicle has been marked as sold."""
        title, message = NotificationTemplates.vehicle_sold(vehicle_title, refund_amount)
        await self.create_notification(
            user_id=user_id,
            notification_type=NotificationType.VEHICLE,
            title=title,
            message=message,
            notification_metadata=f'{{"vehicle_id": {vehicle_id}, "refund_amount": {refund_amount}}}'
        )
    
    async def notify_refund_initiated(self, user_id: int, refund_id: int, refund_amount: float, expected_days: int):
        """Notify seller that refund has been initiated."""
        title, message = NotificationTemplates.refund_initiated(refund_amount, expected_days)
        await self.create_notification(
            user_id=user_id,
            notification_type=NotificationType.REFUND,
            title=title,
            message=message,
            notification_metadata=f'{{"refund_id": {refund_id}, "refund_amount": {refund_amount}}}'
        )
    
    async def notify_refund_completed(self, user_id: int, refund_id: int, refund_amount: float):
        """Notify seller that refund has been completed."""
        title, message = NotificationTemplates.refund_completed(refund_amount)
        await self.create_notification(
            user_id=user_id,
            notification_type=NotificationType.REFUND,
            title=title,
            message=message,
            notification_metadata=f'{{"refund_id": {refund_id}}}'
        )
    
    async def notify_refund_failed(self, user_id: int, refund_id: int, refund_amount: float, reason: str):
        """Notify seller that refund has failed."""
        title, message = NotificationTemplates.refund_failed(refund_amount, reason)
        await self.create_notification(
            user_id=user_id,
            notification_type=NotificationType.REFUND,
            title=title,
            message=message,
            notification_metadata=f'{{"refund_id": {refund_id}, "reason": "{reason}"}}'
        )
    
    async def notify_admin_action(self, user_id: int, action: str, entity: str):
        """Notify user of admin action."""
        title, message = NotificationTemplates.admin_action(action, entity)
        await self.create_notification(
            user_id=user_id,
            notification_type=NotificationType.ADMIN,
            title=title,
            message=message
        )

    def notify_vehicle_approved_sync(self, user_id: int, vehicle_id: int, vehicle_title: str):
        title, message = NotificationTemplates.vehicle_approved(vehicle_title)
        return self.create_notification_sync(user_id, NotificationType.VEHICLE, title, message, f'{{"vehicle_id": {vehicle_id}}}')

    def notify_vehicle_rejected_sync(self, user_id: int, vehicle_id: int, vehicle_title: str, reason: str):
        import json
        title, message = NotificationTemplates.vehicle_rejected(vehicle_title, reason)
        return self.create_notification_sync(user_id, NotificationType.VEHICLE, title, message, json.dumps({"vehicle_id": vehicle_id, "reason": reason}))

    def notify_admin_action_sync(self, user_id: int, action: str, entity: str):
        title, message = NotificationTemplates.admin_action(action, entity)
        return self.create_notification_sync(user_id, NotificationType.ADMIN, title, message)

    def notify_payment_success_sync(self, user_id: int, payment_id: int, amount: float, payment_type: str):
        import json
        title, message = NotificationTemplates.payment_success(amount, payment_type)
        return self.create_notification_sync(user_id, NotificationType.PAYMENT, title, message, json.dumps({"payment_id": payment_id, "amount": amount}))

    def notify_subscription_activated_sync(self, user_id: int, subscription_id: int, expiry_date: str, contacts_remaining: int):
        import json
        title, message = NotificationTemplates.subscription_activated(expiry_date, contacts_remaining)
        return self.create_notification_sync(user_id, NotificationType.SUBSCRIPTION, title, message, json.dumps({"subscription_id": subscription_id}))

    def notify_refund_initiated_sync(self, user_id: int, refund_id: int, refund_amount: float, expected_days: int = 5):
        import json
        title, message = NotificationTemplates.refund_initiated(refund_amount, expected_days)
        return self.create_notification_sync(user_id, NotificationType.REFUND, title, message, json.dumps({"refund_id": refund_id, "refund_amount": refund_amount}))

    def notify_vehicle_sold_sync(self, user_id: int, vehicle_id: int, vehicle_title: str, refund_amount: float):
        import json
        title, message = NotificationTemplates.vehicle_sold(vehicle_title, refund_amount)
        return self.create_notification_sync(user_id, NotificationType.VEHICLE, title, message, json.dumps({"vehicle_id": vehicle_id, "refund_amount": refund_amount}))


# ============================================================================
# INTERVIEW EXPLANATIONS
# ============================================================================

"""
PHASE 12 - NOTIFICATION SERVICE: DESIGN PATTERNS

1. Service Layer Pattern:
   NotificationService handles all notification logic:
   - Create notifications
   - Fetch notifications
   - Mark as read
   - Delete notifications
   - Helper methods for each notification type
   
   Separation: Router handles HTTP, Service handles business logic

2. Helper Methods:
   Each notification type has dedicated helper method:
   - notify_payment_success()
   - notify_vehicle_approved()
   - notify_refund_initiated()
   
   Benefits:
   - Type-safe parameters
   - Consistent metadata format
   - Easy to call from other services
   - Self-documenting

3. Usage in Other Services:
   Example in PaymentService:
   ```python
   notification_service = NotificationService(db)
   await notification_service.notify_payment_success(
       user_id=seller_id,
       payment_id=payment.id,
       amount=payment.amount,
       payment_type="Advance"
   )
   ```
   
   Clean, simple integration.

4. Metadata Format:
   JSON string with relevant IDs and data:
   ```json
   {
       "vehicle_id": 456,
       "refund_id": 789,
       "amount": 100000
   }
   ```
   
   Frontend can:
   - Parse metadata
   - Create clickable links
   - Show additional context

5. Pagination Strategy:
   - limit: Max notifications per page (default 50)
   - offset: Skip first N notifications
   - Total count returned
   - Unread count returned
   
   Frontend implementation:
   - Initial: Load 20 notifications
   - Scroll: Load next 20
   - Badge: Show unread count

6. Query Optimization:
   Indexes on:
   - user_id (find user's notifications)
   - is_read (filter unread)
   - sent_at (sort by recent)
   
   Fast queries even with thousands of notifications.

7. Ownership Verification:
   Every operation verifies:
   - Notification exists
   - Notification belongs to user
   - Prevents unauthorized access
   
   Security critical.

8. Mark All as Read:
   Bulk operation in single transaction:
   - Query all unread notifications
   - Update all at once
   - Single commit
   
   Efficient for large counts.

9. Hard Delete vs Soft Delete:
   Current: Hard delete (db.delete())
   Alternative: Soft delete (deleted=True)
   
   Trade-offs:
   - Hard: Clean database, no recovery
   - Soft: Audit trail, can recover
   
   Current choice: Hard delete
   Reason: Notifications not critical data

10. Unread Count Query:
    Lightweight query for badge:
    - COUNT(*) with WHERE conditions
    - No data loaded, just count
    - Fast response
    - Poll every 30 seconds

11. Async Methods:
    All methods are async:
    - Consistent with FastAPI
    - Future-proof for async database
    - Non-blocking I/O
    
    Current: SQLAlchemy sync wrapped in async
    Future: Native async database driver

12. Error Handling:
    HTTPException for errors:
    - 404: Not found
    - 403: Forbidden (wrong owner)
    
    Clear, standard HTTP status codes.

13. Template Integration:
    Uses NotificationTemplates:
    - Centralized messages
    - Consistent formatting
    - Easy to update
    
    title, message = NotificationTemplates.payment_success(...)

14. Metadata JSON Format:
    Manual JSON string construction:
    notification_metadata=f'{{"vehicle_id": {vehicle_id}}}'
    
    Alternative: Use json.dumps()
    Current: Simple cases, manual is clearer
    
    For complex metadata, use json.dumps().

15. Future Enhancements:
    - Email notifications
    - Push notifications
    - WebSocket real-time updates
    - Notification preferences
    - Mute specific types
    
    Service architecture supports these additions.
"""
