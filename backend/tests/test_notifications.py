"""
Tests for Notification System

Tests notification CRUD operations, pagination, and ownership verification.
"""

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.user import User
from app.models.notification import Notification, NotificationType
from app.services.notification_service import NotificationService
from app.schemas.notification import NotificationTemplates


class TestNotificationService:
    """Test NotificationService business logic"""

    @pytest.mark.asyncio
    async def test_create_notification(self, db: Session, test_seller: User):
        """Test creating a notification"""
        service = NotificationService(db)

        notification = await service.create_notification(
            user_id=test_seller.id,
            notification_type=NotificationType.VEHICLE,
            title="Test Title",
            message="Test Message",
            notification_metadata='{"vehicle_id": 1}',
        )

        assert notification.id is not None
        assert notification.user_id == test_seller.id
        assert notification.notification_type == NotificationType.VEHICLE
        assert notification.title == "Test Title"
        assert notification.message == "Test Message"
        assert notification.is_read is False
        assert notification.notification_metadata == '{"vehicle_id": 1}'

    @pytest.mark.asyncio
    async def test_get_user_notifications_pagination(self, db: Session, test_seller: User):
        """Test getting notifications with pagination"""
        service = NotificationService(db)

        for i in range(5):
            await service.create_notification(
                user_id=test_seller.id,
                notification_type=NotificationType.SYSTEM,
                title=f"Notification {i}",
                message=f"Message {i}",
            )

        db.commit()

        result = await service.get_user_notifications(
            user_id=test_seller.id, limit=3, offset=0
        )

        assert len(result.notifications) == 3
        assert result.total == 5
        assert result.unread_count == 5

        result = await service.get_user_notifications(
            user_id=test_seller.id, limit=3, offset=3
        )

        assert len(result.notifications) == 2

    @pytest.mark.asyncio
    async def test_get_notifications_unread_only_filter(self, db: Session, test_seller: User):
        """Test filtering unread notifications"""
        service = NotificationService(db)

        n1 = await service.create_notification(
            user_id=test_seller.id,
            notification_type=NotificationType.SYSTEM,
            title="Unread",
            message="Unread",
        )
        n2 = await service.create_notification(
            user_id=test_seller.id,
            notification_type=NotificationType.SYSTEM,
            title="Read",
            message="Read",
        )

        n2.is_read = True
        db.commit()

        result = await service.get_user_notifications(
            user_id=test_seller.id, unread_only=True
        )

        assert len(result.notifications) == 1
        assert result.notifications[0].id == n1.id
        assert result.unread_count == 1

    @pytest.mark.asyncio
    async def test_mark_as_read(self, db: Session, test_seller: User):
        """Test marking notification as read"""
        service = NotificationService(db)

        notification = await service.create_notification(
            user_id=test_seller.id,
            notification_type=NotificationType.SYSTEM,
            title="Test",
            message="Test",
        )
        db.commit()

        result = await service.mark_as_read(notification.id, test_seller.id)

        assert result.success is True

        db.refresh(notification)
        assert notification.is_read is True
        assert notification.read_at is not None

    @pytest.mark.asyncio
    async def test_mark_as_read_ownership_verification(self, db: Session, test_seller: User, test_buyer: User):
        """Test that users can only mark their own notifications as read"""
        service = NotificationService(db)

        notification = await service.create_notification(
            user_id=test_seller.id,
            notification_type=NotificationType.SYSTEM,
            title="Test",
            message="Test",
        )
        db.commit()

        with pytest.raises(HTTPException) as exc_info:
            await service.mark_as_read(notification.id, test_buyer.id)

        assert exc_info.value.status_code == 403

        db.refresh(notification)
        assert notification.is_read is False

    @pytest.mark.asyncio
    async def test_mark_all_as_read(self, db: Session, test_seller: User):
        """Test marking all notifications as read"""
        service = NotificationService(db)

        for i in range(3):
            await service.create_notification(
                user_id=test_seller.id,
                notification_type=NotificationType.SYSTEM,
                title=f"Test {i}",
                message=f"Test {i}",
            )
        db.commit()

        result = await service.mark_all_as_read(test_seller.id)

        assert result.marked_count == 3

        unread_count = await service.get_unread_count(test_seller.id)
        assert unread_count == 0

    @pytest.mark.asyncio
    async def test_delete_notification(self, db: Session, test_seller: User):
        """Test deleting notification"""
        service = NotificationService(db)

        notification = await service.create_notification(
            user_id=test_seller.id,
            notification_type=NotificationType.SYSTEM,
            title="Test",
            message="Test",
        )
        db.commit()
        notification_id = notification.id

        result = await service.delete_notification(notification_id, test_seller.id)

        assert result.success is True

        deleted = db.query(Notification).filter(Notification.id == notification_id).first()
        assert deleted is None

    @pytest.mark.asyncio
    async def test_delete_notification_ownership_verification(self, db: Session, test_seller: User, test_buyer: User):
        """Test that users can only delete their own notifications"""
        service = NotificationService(db)

        notification = await service.create_notification(
            user_id=test_seller.id,
            notification_type=NotificationType.SYSTEM,
            title="Test",
            message="Test",
        )
        db.commit()
        notification_id = notification.id

        with pytest.raises(HTTPException) as exc_info:
            await service.delete_notification(notification_id, test_buyer.id)

        assert exc_info.value.status_code == 403

        exists = db.query(Notification).filter(Notification.id == notification_id).first()
        assert exists is not None

    @pytest.mark.asyncio
    async def test_get_unread_count(self, db: Session, test_seller: User):
        """Test getting unread notification count"""
        service = NotificationService(db)

        for i in range(3):
            notification = await service.create_notification(
                user_id=test_seller.id,
                notification_type=NotificationType.SYSTEM,
                title=f"Test {i}",
                message=f"Test {i}",
            )
            if i == 0:
                notification.is_read = True

        db.commit()

        count = await service.get_unread_count(test_seller.id)
        assert count == 2


class TestNotificationHelpers:
    """Test async and sync notification helper methods"""

    @pytest.mark.asyncio
    async def test_notify_vehicle_approved(self, db: Session, test_seller: User):
        """Test vehicle approved notification"""
        service = NotificationService(db)

        await service.notify_vehicle_approved(
            user_id=test_seller.id,
            vehicle_id=1,
            vehicle_title="Honda City 2020",
        )
        db.commit()

        notification = (
            db.query(Notification)
            .filter(
                Notification.user_id == test_seller.id,
                Notification.notification_type == NotificationType.VEHICLE,
            )
            .first()
        )
        assert notification is not None
        assert "Honda City 2020" in notification.message
        assert notification.notification_metadata is not None

    @pytest.mark.asyncio
    async def test_notify_vehicle_rejected(self, db: Session, test_seller: User):
        """Test vehicle rejected notification"""
        service = NotificationService(db)

        await service.notify_vehicle_rejected(
            user_id=test_seller.id,
            vehicle_id=1,
            vehicle_title="Honda City 2020",
            reason="Unclear images",
        )
        db.commit()

        notification = (
            db.query(Notification)
            .filter(
                Notification.user_id == test_seller.id,
                Notification.notification_type == NotificationType.VEHICLE,
            )
            .first()
        )
        assert notification is not None
        assert "Honda City 2020" in notification.message
        assert "Unclear images" in notification.message

    @pytest.mark.asyncio
    async def test_notify_payment_success(self, db: Session, test_seller: User):
        """Test payment success notification"""
        service = NotificationService(db)

        await service.notify_payment_success(
            user_id=test_seller.id,
            payment_id=123,
            amount=500.00,
            payment_type="SELLER_ADVANCE",
        )
        db.commit()

        notification = (
            db.query(Notification)
            .filter(
                Notification.user_id == test_seller.id,
                Notification.notification_type == NotificationType.PAYMENT,
            )
            .first()
        )
        assert notification is not None
        assert "500.00" in notification.message

    @pytest.mark.asyncio
    async def test_notify_refund_completed(self, db: Session, test_seller: User):
        """Test refund completed notification"""
        service = NotificationService(db)

        await service.notify_refund_completed(
            user_id=test_seller.id,
            refund_id=123,
            refund_amount=1000.00,
        )
        db.commit()

        notification = (
            db.query(Notification)
            .filter(
                Notification.user_id == test_seller.id,
                Notification.notification_type == NotificationType.REFUND,
            )
            .first()
        )
        assert notification is not None
        assert "1,000.00" in notification.message

    def test_sync_notification_helpers(self, db: Session, test_seller: User):
        """Test synchronous notification helpers used in sync services"""
        service = NotificationService(db)
        service.notify_payment_success_sync(
            user_id=test_seller.id,
            payment_id=45,
            amount=1500.0,
            payment_type="advance",
        )
        db.commit()

        saved = (
            db.query(Notification)
            .filter(
                Notification.user_id == test_seller.id,
                Notification.notification_type == NotificationType.PAYMENT,
            )
            .first()
        )
        assert saved is not None
        assert "1,500.00" in saved.message


class TestNotificationTemplates:
    """Test notification template generation"""

    def test_vehicle_approved_template(self):
        """Test vehicle approved template"""
        title, message = NotificationTemplates.vehicle_approved("Honda City 2020")

        assert "approved" in title.lower()
        assert "Honda City 2020" in message

    def test_payment_failed_template(self):
        """Test payment failed template"""
        title, message = NotificationTemplates.payment_failed(500.00, "advance")

        assert "failed" in title.lower()
        assert "500.00" in message
        assert "advance" in message

    def test_subscription_expiry_warning_template(self):
        """Test subscription expiry warning template"""
        title, message = NotificationTemplates.subscription_expiry_warning(3, 2)

        assert "expiring" in title.lower() or "expire" in title.lower()
        assert "3" in message
        assert "2" in message


class TestNotificationAPI:
    """Test notification API endpoints"""

    def test_get_notifications(self, client: TestClient, auth_headers_seller: dict, db: Session, test_seller: User):
        """Test GET /notifications endpoint"""
        service = NotificationService(db)
        for i in range(3):
            service.create_notification_sync(
                user_id=test_seller.id,
                notification_type=NotificationType.SYSTEM,
                title=f"Test {i}",
                message=f"Message {i}",
            )
        db.commit()

        response = client.get(
            "/api/v1/notifications/",
            headers=auth_headers_seller,
        )

        assert response.status_code == 200
        data = response.json()
        assert len(data["notifications"]) == 3
        assert data["total"] == 3
        assert data["unread_count"] == 3

    def test_get_notifications_pagination(self, client: TestClient, auth_headers_seller: dict, db: Session, test_seller: User):
        """Test notification pagination"""
        service = NotificationService(db)
        for i in range(5):
            service.create_notification_sync(
                user_id=test_seller.id,
                notification_type=NotificationType.SYSTEM,
                title=f"Test {i}",
                message=f"Message {i}",
            )
        db.commit()

        response = client.get(
            "/api/v1/notifications/?limit=2&offset=0",
            headers=auth_headers_seller,
        )

        assert response.status_code == 200
        data = response.json()
        assert len(data["notifications"]) == 2
        assert data["total"] == 5

    def test_mark_notification_as_read(self, client: TestClient, auth_headers_seller: dict, db: Session, test_seller: User):
        """Test marking notification as read"""
        service = NotificationService(db)
        notification = service.create_notification_sync(
            user_id=test_seller.id,
            notification_type=NotificationType.SYSTEM,
            title="Test",
            message="Test",
        )
        db.commit()

        response = client.put(
            f"/api/v1/notifications/{notification.id}/read",
            headers=auth_headers_seller,
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True

    def test_mark_all_as_read(self, client: TestClient, auth_headers_seller: dict, db: Session, test_seller: User):
        """Test marking all notifications as read"""
        service = NotificationService(db)
        for i in range(3):
            service.create_notification_sync(
                user_id=test_seller.id,
                notification_type=NotificationType.SYSTEM,
                title=f"Test {i}",
                message=f"Message {i}",
            )
        db.commit()

        response = client.put(
            "/api/v1/notifications/read-all",
            headers=auth_headers_seller,
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["marked_count"] == 3

    def test_delete_notification(self, client: TestClient, auth_headers_seller: dict, db: Session, test_seller: User):
        """Test deleting notification"""
        service = NotificationService(db)
        notification = service.create_notification_sync(
            user_id=test_seller.id,
            notification_type=NotificationType.SYSTEM,
            title="Test",
            message="Test",
        )
        db.commit()

        response = client.delete(
            f"/api/v1/notifications/{notification.id}",
            headers=auth_headers_seller,
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True

    def test_get_unread_count(self, client: TestClient, auth_headers_seller: dict, db: Session, test_seller: User):
        """Test getting unread count"""
        service = NotificationService(db)
        for i in range(3):
            service.create_notification_sync(
                user_id=test_seller.id,
                notification_type=NotificationType.SYSTEM,
                title=f"Test {i}",
                message=f"Message {i}",
            )
        db.commit()

        response = client.get(
            "/api/v1/notifications/unread/count",
            headers=auth_headers_seller,
        )

        assert response.status_code == 200
        assert response.json() == 3

    def test_cannot_access_other_user_notifications(self, client: TestClient, auth_headers_buyer: dict, db: Session, test_seller: User):
        """Test that users cannot access other users' notifications"""
        service = NotificationService(db)
        notification = service.create_notification_sync(
            user_id=test_seller.id,
            notification_type=NotificationType.SYSTEM,
            title="Seller Notification",
            message="Seller Message",
        )
        db.commit()

        response = client.put(
            f"/api/v1/notifications/{notification.id}/read",
            headers=auth_headers_buyer,
        )

        assert response.status_code == 403
        db.refresh(notification)
        assert notification.is_read is False

