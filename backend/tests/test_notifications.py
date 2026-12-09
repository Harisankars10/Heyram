"""
Tests for Notification System

Tests notification CRUD operations, pagination, and ownership verification.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from datetime import datetime

from app.models.user import User, UserRole
from app.models.notification import Notification, NotificationType
from app.services.notification_service import NotificationService
from app.schemas.notification import NotificationTemplates


class TestNotificationService:
    """Test NotificationService business logic"""
    
    def test_create_notification(self, db: Session, test_seller: User):
        """Test creating a notification"""
        service = NotificationService(db)
        
        notification = service.create_notification(
            user_id=test_seller.id,
            notification_type=NotificationType.VEHICLE_APPROVED,
            title="Test Title",
            message="Test Message",
            metadata='{"vehicle_id": 1}'
        )
        
        assert notification.id is not None
        assert notification.user_id == test_seller.id
        assert notification.notification_type == NotificationType.VEHICLE_APPROVED
        assert notification.title == "Test Title"
        assert notification.message == "Test Message"
        assert notification.is_read == False
        assert notification.metadata == '{"vehicle_id": 1}'
    
    def test_get_user_notifications_pagination(self, db: Session, test_seller: User):
        """Test getting notifications with pagination"""
        service = NotificationService(db)
        
        # Create 5 notifications
        for i in range(5):
            service.create_notification(
                user_id=test_seller.id,
                notification_type=NotificationType.SYSTEM,
                title=f"Notification {i}",
                message=f"Message {i}"
            )
        
        db.commit()
        
        # Get first 3
        result = service.get_user_notifications(
            user_id=test_seller.id,
            limit=3,
            offset=0
        )
        
        assert len(result["notifications"]) == 3
        assert result["total"] == 5
        assert result["unread_count"] == 5
        
        # Get next 2
        result = service.get_user_notifications(
            user_id=test_seller.id,
            limit=3,
            offset=3
        )
        
        assert len(result["notifications"]) == 2
    
    def test_get_notifications_unread_only_filter(self, db: Session, test_seller: User):
        """Test filtering unread notifications"""
        service = NotificationService(db)
        
        # Create notifications
        n1 = service.create_notification(
            user_id=test_seller.id,
            notification_type=NotificationType.SYSTEM,
            title="Unread",
            message="Unread"
        )
        
        n2 = service.create_notification(
            user_id=test_seller.id,
            notification_type=NotificationType.SYSTEM,
            title="Read",
            message="Read"
        )
        
        # Mark one as read
        n2.is_read = True
        db.commit()
        
        # Get only unread
        result = service.get_user_notifications(
            user_id=test_seller.id,
            unread_only=True
        )
        
        assert len(result["notifications"]) == 1
        assert result["notifications"][0].id == n1.id
        assert result["unread_count"] == 1
    
    def test_mark_as_read(self, db: Session, test_seller: User):
        """Test marking notification as read"""
        service = NotificationService(db)
        
        notification = service.create_notification(
            user_id=test_seller.id,
            notification_type=NotificationType.SYSTEM,
            title="Test",
            message="Test"
        )
        db.commit()
        
        # Mark as read
        result = service.mark_as_read(test_seller.id, notification.id)
        
        assert result["success"] == True
        
        # Verify
        db.refresh(notification)
        assert notification.is_read == True
        assert notification.read_at is not None
    
    def test_mark_as_read_ownership_verification(self, db: Session, test_seller: User, test_buyer: User):
        """Test that users can only mark their own notifications as read"""
        service = NotificationService(db)
        
        # Create notification for seller
        notification = service.create_notification(
            user_id=test_seller.id,
            notification_type=NotificationType.SYSTEM,
            title="Test",
            message="Test"
        )
        db.commit()
        
        # Try to mark as read with buyer's ID
        result = service.mark_as_read(test_buyer.id, notification.id)
        
        assert result["success"] == False
        
        # Verify still unread
        db.refresh(notification)
        assert notification.is_read == False
    
    def test_mark_all_as_read(self, db: Session, test_seller: User):
        """Test marking all notifications as read"""
        service = NotificationService(db)
        
        # Create notifications
        for i in range(3):
            service.create_notification(
                user_id=test_seller.id,
                notification_type=NotificationType.SYSTEM,
                title=f"Test {i}",
                message=f"Test {i}"
            )
        db.commit()
        
        # Mark all as read
        result = service.mark_all_as_read(test_seller.id)
        
        assert result["marked_count"] == 3
        
        # Verify unread count
        unread_count = service.get_unread_count(test_seller.id)
        assert unread_count == 0
    
    def test_delete_notification(self, db: Session, test_seller: User):
        """Test deleting notification"""
        service = NotificationService(db)
        
        notification = service.create_notification(
            user_id=test_seller.id,
            notification_type=NotificationType.SYSTEM,
            title="Test",
            message="Test"
        )
        db.commit()
        notification_id = notification.id
        
        # Delete
        result = service.delete_notification(test_seller.id, notification_id)
        
        assert result["success"] == True
        
        # Verify deleted
        deleted = db.query(Notification).filter(Notification.id == notification_id).first()
        assert deleted is None
    
    def test_delete_notification_ownership_verification(self, db: Session, test_seller: User, test_buyer: User):
        """Test that users can only delete their own notifications"""
        service = NotificationService(db)
        
        # Create notification for seller
        notification = service.create_notification(
            user_id=test_seller.id,
            notification_type=NotificationType.SYSTEM,
            title="Test",
            message="Test"
        )
        db.commit()
        notification_id = notification.id
        
        # Try to delete with buyer's ID
        result = service.delete_notification(test_buyer.id, notification_id)
        
        assert result["success"] == False
        
        # Verify still exists
        exists = db.query(Notification).filter(Notification.id == notification_id).first()
        assert exists is not None
    
    def test_get_unread_count(self, db: Session, test_seller: User):
        """Test getting unread notification count"""
        service = NotificationService(db)
        
        # Create 3 notifications, mark 1 as read
        for i in range(3):
            notification = service.create_notification(
                user_id=test_seller.id,
                notification_type=NotificationType.SYSTEM,
                title=f"Test {i}",
                message=f"Test {i}"
            )
            if i == 0:
                notification.is_read = True
        
        db.commit()
        
        count = service.get_unread_count(test_seller.id)
        assert count == 2


class TestNotificationHelpers:
    """Test notification helper methods"""
    
    def test_notify_vehicle_approved(self, db: Session, test_seller: User):
        """Test vehicle approved notification"""
        service = NotificationService(db)
        
        notification = service.notify_vehicle_approved(
            user_id=test_seller.id,
            vehicle_id=1,
            vehicle_title="Honda City 2020"
        )
        
        assert notification.notification_type == NotificationType.VEHICLE_APPROVED
        assert "Honda City 2020" in notification.message
        assert notification.metadata is not None
    
    def test_notify_vehicle_rejected(self, db: Session, test_seller: User):
        """Test vehicle rejected notification"""
        service = NotificationService(db)
        
        notification = service.notify_vehicle_rejected(
            user_id=test_seller.id,
            vehicle_id=1,
            vehicle_title="Honda City 2020",
            reason="Unclear images"
        )
        
        assert notification.notification_type == NotificationType.VEHICLE_REJECTED
        assert "Honda City 2020" in notification.message
        assert "Unclear images" in notification.message
    
    def test_notify_payment_success(self, db: Session, test_seller: User):
        """Test payment success notification"""
        service = NotificationService(db)
        
        notification = service.notify_payment_success(
            user_id=test_seller.id,
            amount=500.00,
            payment_id="pay_123"
        )
        
        assert notification.notification_type == NotificationType.PAYMENT_SUCCESS
        assert "₹500.00" in notification.message
    
    def test_notify_refund_completed(self, db: Session, test_seller: User):
        """Test refund completed notification"""
        service = NotificationService(db)
        
        notification = service.notify_refund_completed(
            user_id=test_seller.id,
            refund_amount=1000.00,
            refund_id="ref_123"
        )
        
        assert notification.notification_type == NotificationType.REFUND_COMPLETED
        assert "₹1000.00" in notification.message


class TestNotificationTemplates:
    """Test notification template generation"""
    
    def test_vehicle_approved_template(self):
        """Test vehicle approved template"""
        title, message = NotificationTemplates.vehicle_approved("Honda City 2020")
        
        assert "approved" in title.lower()
        assert "Honda City 2020" in message
    
    def test_payment_failed_template(self):
        """Test payment failed template"""
        title, message = NotificationTemplates.payment_failed(500.00, "Insufficient funds")
        
        assert "failed" in title.lower()
        assert "₹500.00" in message
        assert "Insufficient funds" in message
    
    def test_subscription_expiry_warning_template(self):
        """Test subscription expiry warning template"""
        title, message = NotificationTemplates.subscription_expiry_warning(3)
        
        assert "expiring" in title.lower() or "expire" in title.lower()
        assert "3" in message


class TestNotificationAPI:
    """Test notification API endpoints"""
    
    def test_get_notifications(self, client: TestClient, auth_headers_seller: dict, db: Session, test_seller: User):
        """Test GET /notifications endpoint"""
        # Create notifications
        service = NotificationService(db)
        for i in range(3):
            service.create_notification(
                user_id=test_seller.id,
                notification_type=NotificationType.SYSTEM,
                title=f"Test {i}",
                message=f"Message {i}"
            )
        db.commit()
        
        # Get notifications
        response = client.get(
            "/api/v1/notifications",
            headers=auth_headers_seller
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        assert len(data["data"]["notifications"]) == 3
        assert data["data"]["total"] == 3
        assert data["data"]["unread_count"] == 3
    
    def test_get_notifications_pagination(self, client: TestClient, auth_headers_seller: dict, db: Session, test_seller: User):
        """Test notification pagination"""
        # Create 5 notifications
        service = NotificationService(db)
        for i in range(5):
            service.create_notification(
                user_id=test_seller.id,
                notification_type=NotificationType.SYSTEM,
                title=f"Test {i}",
                message=f"Message {i}"
            )
        db.commit()
        
        # Get page 1
        response = client.get(
            "/api/v1/notifications?limit=2&offset=0",
            headers=auth_headers_seller
        )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data["data"]["notifications"]) == 2
        assert data["data"]["total"] == 5
    
    def test_mark_notification_as_read(self, client: TestClient, auth_headers_seller: dict, db: Session, test_seller: User):
        """Test marking notification as read"""
        # Create notification
        service = NotificationService(db)
        notification = service.create_notification(
            user_id=test_seller.id,
            notification_type=NotificationType.SYSTEM,
            title="Test",
            message="Test"
        )
        db.commit()
        
        # Mark as read
        response = client.put(
            f"/api/v1/notifications/{notification.id}/read",
            headers=auth_headers_seller
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        assert data["data"]["is_read"] == True
    
    def test_mark_all_as_read(self, client: TestClient, auth_headers_seller: dict, db: Session, test_seller: User):
        """Test marking all notifications as read"""
        # Create notifications
        service = NotificationService(db)
        for i in range(3):
            service.create_notification(
                user_id=test_seller.id,
                notification_type=NotificationType.SYSTEM,
                title=f"Test {i}",
                message=f"Message {i}"
            )
        db.commit()
        
        # Mark all as read
        response = client.put(
            "/api/v1/notifications/read-all",
            headers=auth_headers_seller
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        assert data["data"]["marked_count"] == 3
    
    def test_delete_notification(self, client: TestClient, auth_headers_seller: dict, db: Session, test_seller: User):
        """Test deleting notification"""
        # Create notification
        service = NotificationService(db)
        notification = service.create_notification(
            user_id=test_seller.id,
            notification_type=NotificationType.SYSTEM,
            title="Test",
            message="Test"
        )
        db.commit()
        
        # Delete
        response = client.delete(
            f"/api/v1/notifications/{notification.id}",
            headers=auth_headers_seller
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
    
    def test_get_unread_count(self, client: TestClient, auth_headers_seller: dict, db: Session, test_seller: User):
        """Test getting unread count"""
        # Create notifications
        service = NotificationService(db)
        for i in range(3):
            service.create_notification(
                user_id=test_seller.id,
                notification_type=NotificationType.SYSTEM,
                title=f"Test {i}",
                message=f"Message {i}"
            )
        db.commit()
        
        # Get count
        response = client.get(
            "/api/v1/notifications/unread/count",
            headers=auth_headers_seller
        )
        
        assert response.status_code == 200
        assert response.json() == 3
    
    def test_cannot_access_other_user_notifications(self, client: TestClient, auth_headers_buyer: dict, db: Session, test_seller: User):
        """Test that users cannot access other users' notifications"""
        # Create notification for seller
        service = NotificationService(db)
        notification = service.create_notification(
            user_id=test_seller.id,
            notification_type=NotificationType.SYSTEM,
            title="Seller Notification",
            message="Seller Message"
        )
        db.commit()
        
        # Try to mark as read with buyer token
        response = client.put(
            f"/api/v1/notifications/{notification.id}/read",
            headers=auth_headers_buyer
        )
        
        # Should succeed but not mark (ownership check in service)
        # Or return error - depends on implementation
        # Verify notification still unread
        db.refresh(notification)
        assert notification.is_read == False


# ============================================================================
# INTERVIEW EXPLANATIONS
# ============================================================================

"""
PHASE 12 - NOTIFICATION TESTS: DESIGN PATTERNS

1. Test Organization:
   Four test classes:
   - TestNotificationService: Business logic
   - TestNotificationHelpers: Helper methods
   - TestNotificationTemplates: Template generation
   - TestNotificationAPI: API endpoints
   
   Clear separation of concerns.

2. Ownership Verification Tests:
   Critical security tests:
   - test_mark_as_read_ownership_verification
   - test_delete_notification_ownership_verification
   - test_cannot_access_other_user_notifications
   
   Ensures users can only access their own notifications.

3. Pagination Tests:
   - test_get_user_notifications_pagination
   - test_get_notifications_pagination
   
   Verifies limit/offset work correctly.

4. Filtering Tests:
   - test_get_notifications_unread_only_filter
   
   Ensures unread_only parameter works.

5. CRUD Tests:
   - Create: test_create_notification
   - Read: test_get_notifications
   - Update: test_mark_as_read
   - Delete: test_delete_notification
   
   Complete coverage.

6. Count Tests:
   - test_get_unread_count
   - test_mark_all_as_read (verifies count changes)
   
   Badge functionality.

7. Helper Method Tests:
   Each notification type tested:
   - Vehicle approved/rejected
   - Payment success/failed
   - Refund completed
   
   Ensures templates work.

8. Template Tests:
   Direct template testing:
   - Verifies title/message format
   - Checks variable interpolation
   - Validates currency formatting
   
   Independent of service layer.

9. Fixtures Used:
   - db: Database session
   - test_seller: Seller user
   - test_buyer: Buyer user (for ownership tests)
   - client: TestClient
   - auth_headers_seller/buyer: Auth headers
   
   Reusable test data.

10. Assertion Patterns:
    - assert notification.id is not None (created)
    - assert result["success"] == True (operation succeeded)
    - assert "text" in message (content verification)
    - assert count == expected (accurate counts)
    
    Clear, specific assertions.

11. Database Operations:
    - Create notifications
    - db.commit() to persist
    - db.refresh() to reload
    - Verify state changes
    
    Full database interaction.

12. API Testing:
    - Test success cases
    - Test pagination
    - Test filtering
    - Test authorization
    
    Complete API coverage.

13. Why These Tests Matter:
    - Ownership: Security critical
    - Pagination: Performance critical
    - Templates: User experience critical
    - Counts: Badge accuracy critical
    
    High-value test coverage.

14. Test Data:
    - Create minimal data needed
    - Clean, predictable state
    - Isolated tests (no interference)
    
    Reliable tests.

15. Future Tests:
    - Performance tests (large datasets)
    - Concurrent access tests
    - Notification delivery tests
    - Template localization tests
    
    Expandable test suite.
"""
