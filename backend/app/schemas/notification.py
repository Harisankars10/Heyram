"""
Notification Schemas

Handles in-app notifications for marketplace events.
"""

from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field

from app.models.notification import NotificationType


# ============================================================================
# NOTIFICATION SCHEMAS
# ============================================================================

class NotificationCreate(BaseModel):
    """
    Create notification request (internal use).
    
    Interview Explanation:
    - Used internally by services to create notifications
    - Not exposed as API endpoint (notifications auto-created by events)
    - notification_metadata stores JSON for additional context
    """
    user_id: int
    notification_type: NotificationType
    title: str = Field(..., max_length=255)
    message: str
    notification_metadata: Optional[str] = None
    
    class Config:
        from_attributes = True


class NotificationResponse(BaseModel):
    """
    Single notification response.
    
    Interview Explanation:
    - Returned when fetching user notifications
    - Shows read/unread status
    - Includes sent_at and read_at timestamps
    """
    id: int
    user_id: int
    notification_type: NotificationType
    title: str
    message: str
    is_read: bool
    notification_metadata: Optional[str] = None
    sent_at: datetime
    read_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "id": 1,
                "user_id": 123,
                "notification_type": "VEHICLE",
                "title": "Vehicle Approved",
                "message": "Your Honda City 2020 has been approved and is now live on the marketplace.",
                "is_read": False,
                "notification_metadata": '{"vehicle_id": 456, "vehicle_title": "Honda City 2020"}',
                "sent_at": "2026-12-09T10:30:00",
                "read_at": None
            }
        }


class NotificationListResponse(BaseModel):
    """
    List of notifications with counts.
    
    Interview Explanation:
    - Returns all user notifications with pagination
    - Includes unread_count for badge display
    - Sorted by most recent first
    """
    total: int
    unread_count: int
    notifications: List[NotificationResponse]
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "total": 10,
                "unread_count": 3,
                "notifications": [
                    {
                        "id": 3,
                        "user_id": 123,
                        "notification_type": "PAYMENT",
                        "title": "Payment Successful",
                        "message": "Your advance payment of ₹1,00,000 has been received successfully.",
                        "is_read": False,
                        "notification_metadata": '{"payment_id": 789, "amount": 100000}',
                        "sent_at": "2026-12-09T14:20:00",
                        "read_at": None
                    },
                    {
                        "id": 2,
                        "user_id": 123,
                        "notification_type": "VEHICLE",
                        "title": "Vehicle Submitted",
                        "message": "Your vehicle listing has been submitted for verification.",
                        "is_read": True,
                        "notification_metadata": '{"vehicle_id": 456}',
                        "sent_at": "2026-12-08T16:45:00",
                        "read_at": "2026-12-09T09:00:00"
                    }
                ]
            }
        }


class MarkAsReadResponse(BaseModel):
    """
    Response after marking notification as read.
    
    Interview Explanation:
    - Simple success response
    - Updates read status and read_at timestamp
    """
    success: bool
    message: str
    notification_id: int
    
    class Config:
        json_schema_extra = {
            "example": {
                "success": True,
                "message": "Notification marked as read",
                "notification_id": 1
            }
        }


class MarkAllAsReadResponse(BaseModel):
    """
    Response after marking all notifications as read.
    
    Interview Explanation:
    - Bulk operation response
    - Shows count of notifications updated
    """
    success: bool
    message: str
    marked_count: int
    
    class Config:
        json_schema_extra = {
            "example": {
                "success": True,
                "message": "All notifications marked as read",
                "marked_count": 5
            }
        }


class DeleteNotificationResponse(BaseModel):
    """
    Response after deleting notification.
    
    Interview Explanation:
    - Soft delete or hard delete based on requirements
    - Current implementation: Hard delete
    """
    success: bool
    message: str
    
    class Config:
        json_schema_extra = {
            "example": {
                "success": True,
                "message": "Notification deleted successfully"
            }
        }


# ============================================================================
# NOTIFICATION TEMPLATES
# ============================================================================

class NotificationTemplates:
    """
    Notification message templates.
    
    Interview Explanation:
    Centralized templates for consistent messaging across the platform.
    Each template is a function that takes relevant data and returns (title, message).
    
    Benefits:
    - Consistency: All notifications use same format
    - Maintainability: Update in one place
    - Localization: Easy to add multi-language support
    - Testing: Easy to test message generation
    """
    
    @staticmethod
    def seller_registration(seller_name: str) -> tuple[str, str]:
        """Welcome notification for new sellers."""
        title = "Welcome to the Marketplace!"
        message = f"Hello {seller_name}, welcome to our platform! You can now start listing your vehicles for sale."
        return title, message
    
    @staticmethod
    def vehicle_submitted(vehicle_title: str) -> tuple[str, str]:
        """Vehicle submission confirmation."""
        title = "Vehicle Submitted"
        message = f"Your vehicle listing '{vehicle_title}' has been submitted for verification. We'll notify you once it's reviewed."
        return title, message
    
    @staticmethod
    def vehicle_approved(vehicle_title: str) -> tuple[str, str]:
        """Vehicle approval notification."""
        title = "Vehicle Approved"
        message = f"Great news! Your '{vehicle_title}' has been approved and is now live on the marketplace."
        return title, message
    
    @staticmethod
    def vehicle_rejected(vehicle_title: str, reason: str) -> tuple[str, str]:
        """Vehicle rejection notification."""
        title = "Vehicle Rejected"
        message = f"Your vehicle listing '{vehicle_title}' could not be approved. Reason: {reason}. Please update and resubmit."
        return title, message
    
    @staticmethod
    def payment_success(amount: float, payment_type: str) -> tuple[str, str]:
        """Payment success notification."""
        title = "Payment Successful"
        message = f"Your {payment_type} payment of ₹{amount:,.2f} has been received successfully."
        return title, message
    
    @staticmethod
    def payment_failed(amount: float, payment_type: str) -> tuple[str, str]:
        """Payment failure notification."""
        title = "Payment Failed"
        message = f"Your {payment_type} payment of ₹{amount:,.2f} could not be processed. Please try again."
        return title, message
    
    @staticmethod
    def monthly_charge_deducted(amount: float, remaining_balance: float) -> tuple[str, str]:
        """Monthly charge deduction notification."""
        title = "Monthly Charge Deducted"
        message = f"Monthly charge of ₹{amount:,.2f} has been deducted. Remaining balance: ₹{remaining_balance:,.2f}."
        return title, message
    
    @staticmethod
    def balance_low_warning(remaining_balance: float, days_remaining: int) -> tuple[str, str]:
        """Low balance warning notification."""
        title = "Low Balance Warning"
        message = f"Your listing balance is low (₹{remaining_balance:,.2f}). Your listing will expire in approximately {days_remaining} days unless you top up."
        return title, message
    
    @staticmethod
    def listing_expired(vehicle_title: str) -> tuple[str, str]:
        """Listing expiry notification."""
        title = "Listing Expired"
        message = f"Your vehicle listing '{vehicle_title}' has expired due to insufficient balance. Add funds to reactivate."
        return title, message
    
    @staticmethod
    def subscription_activated(expiry_date: str, contacts_remaining: int) -> tuple[str, str]:
        """Subscription activation notification."""
        title = "Subscription Activated"
        message = f"Your 7-day subscription is now active! You have {contacts_remaining} seller contacts remaining. Expires: {expiry_date}."
        return title, message
    
    @staticmethod
    def subscription_expiry_warning(hours_remaining: int, contacts_remaining: int) -> tuple[str, str]:
        """Subscription expiry warning."""
        title = "Subscription Expiring Soon"
        message = f"Your subscription expires in {hours_remaining} hours. You have {contacts_remaining} contacts remaining. Renew to continue accessing seller information."
        return title, message
    
    @staticmethod
    def subscription_expired() -> tuple[str, str]:
        """Subscription expired notification."""
        title = "Subscription Expired"
        message = "Your subscription has expired. Purchase a new subscription to unlock seller contact information."
        return title, message
    
    @staticmethod
    def contact_unlocked(vehicle_title: str, contacts_remaining: int) -> tuple[str, str]:
        """Contact unlock notification."""
        title = "Seller Contact Unlocked"
        message = f"You've unlocked seller contact for '{vehicle_title}'. {contacts_remaining} contacts remaining in your subscription."
        return title, message
    
    @staticmethod
    def vehicle_sold(vehicle_title: str, refund_amount: float) -> tuple[str, str]:
        """Vehicle sold confirmation."""
        title = "Vehicle Marked as Sold"
        message = f"Your '{vehicle_title}' has been marked as sold. Refund amount: ₹{refund_amount:,.2f}. You can request refund from the refunds section."
        return title, message
    
    @staticmethod
    def refund_initiated(refund_amount: float, expected_days: int) -> tuple[str, str]:
        """Refund initiation notification."""
        title = "Refund Initiated"
        message = f"Your refund of ₹{refund_amount:,.2f} has been initiated. Amount will be credited within {expected_days} business days."
        return title, message
    
    @staticmethod
    def refund_completed(refund_amount: float) -> tuple[str, str]:
        """Refund completion notification."""
        title = "Refund Completed"
        message = f"Your refund of ₹{refund_amount:,.2f} has been completed successfully. Amount has been credited to your account."
        return title, message
    
    @staticmethod
    def refund_failed(refund_amount: float, reason: str) -> tuple[str, str]:
        """Refund failure notification."""
        title = "Refund Failed"
        message = f"Your refund of ₹{refund_amount:,.2f} could not be processed. Reason: {reason}. Our team will contact you shortly."
        return title, message
    
    @staticmethod
    def admin_action(action: str, entity: str) -> tuple[str, str]:
        """Admin action notification."""
        title = "Admin Action"
        message = f"Admin has performed action: {action} on {entity}."
        return title, message


# ============================================================================
# INTERVIEW EXPLANATIONS
# ============================================================================

"""
PHASE 12 - NOTIFICATION SCHEMAS: DESIGN PATTERNS

1. Why In-App Notifications?
   Benefits:
   - Real-time user feedback
   - No dependency on email delivery
   - Better user engagement
   - Track read status
   - Persistent history
   
   vs Email:
   - Email: May go to spam, delayed, requires email service
   - In-app: Instant, reliable, controlled

2. NotificationType Enum:
   Categories:
   - ACCOUNT: Registration, profile updates
   - VEHICLE: Submission, approval, rejection
   - PAYMENT: Success, failure, deductions
   - SUBSCRIPTION: Activation, expiry
   - REFUND: Initiation, completion, failure
   - ADMIN: Admin actions
   - SYSTEM: System maintenance, updates
   
   Why categorize?
   - Filter by type
   - Different styling in UI
   - Priority levels
   - User preferences (mute certain types)

3. notification_metadata Field:
   Stores JSON string with additional context:
   
   Example:
   {
       "vehicle_id": 456,
       "vehicle_title": "Honda City 2020",
       "payment_id": 789,
       "amount": 100000
   }
   
   Why JSON string not separate columns?
   - Flexible structure per notification type
   - Avoid many nullable columns
   - Easy to extend
   - Frontend can parse and use

4. is_read and read_at:
   - is_read: Boolean for quick filtering
   - read_at: Timestamp for analytics
   
   Use Cases:
   - Show unread count badge
   - Mark notification as read
   - Analytics: Notification engagement
   - User behavior tracking

5. NotificationTemplates Class:
   Centralized message generation:
   
   Benefits:
   - Consistency across platform
   - Easy to update messages
   - Multi-language support ready
   - Testable
   - Reusable
   
   Pattern:
   @staticmethod
   def template_name(params) -> tuple[str, str]:
       title = "..."
       message = f"...{params}..."
       return title, message

6. Why Static Methods?
   - No instance needed
   - Pure functions (input → output)
   - Easy to test
   - Clear intent
   
   Usage:
   title, message = NotificationTemplates.payment_success(100000, "Advance")

7. Notification Pagination:
   NotificationListResponse includes:
   - total: Total notifications count
   - unread_count: For badge display
   - notifications: Paginated list
   
   Frontend implementation:
   - Initial load: 20 notifications
   - Infinite scroll: Load more
   - Badge: Shows unread_count

8. Mark as Read Operations:
   Two operations:
   - Single: Mark one notification
   - Bulk: Mark all notifications
   
   Why both?
   - Single: User clicks notification
   - Bulk: User clicks "Mark all as read"
   
   Both common UX patterns.

9. Delete Operation:
   Current: Hard delete (permanent)
   Alternative: Soft delete (flag deleted)
   
   Trade-offs:
   - Hard: Clean database, true deletion
   - Soft: Recoverable, audit trail
   
   Current choice: Hard delete
   Reason: Notifications are not critical data

10. Response Schemas:
    Every operation has response schema:
    - MarkAsReadResponse
    - MarkAllAsReadResponse
    - DeleteNotificationResponse
    
    Consistency:
    - success: bool
    - message: str
    - additional fields
    
    Clear API contracts.

11. Template Parameters:
    Each template receives relevant data:
    - vehicle_submitted(vehicle_title)
    - payment_success(amount, payment_type)
    - balance_low_warning(balance, days)
    
    Only what's needed, nothing more.

12. Indian Currency Format:
    ₹{amount:,.2f}
    
    Examples:
    - ₹1,00,000.00 (1 lakh)
    - ₹47,000.00
    
    Familiar to Indian users.

13. Notification Lifecycle:
    1. Event occurs (payment success)
    2. Service creates notification
    3. User fetches notifications
    4. User clicks notification (mark read)
    5. User deletes notification (optional)
    
    Simple, clear flow.

14. Unread Count Badge:
    Frontend shows: "🔔 (3)"
    
    Fetches from: unread_count in list response
    
    Real-time updates:
    - Poll every 30 seconds
    - Or WebSocket (future)

15. Future Enhancements:
    - Email notifications (optional)
    - Push notifications (mobile app)
    - Notification preferences
    - Mute specific types
    - Notification sounds
    - Desktop notifications
    
    Architecture supports these.
"""
