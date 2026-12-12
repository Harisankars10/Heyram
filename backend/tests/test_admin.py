"""
Tests for Admin System

Tests admin operations, authorization, and audit logging.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from decimal import Decimal

from app.models.user import User, UserRole
from app.models.vehicle import Vehicle, ListingStatus
from app.models.notification import AuditLog, Notification, NotificationType
from app.models.payment import PaymentTransaction
from app.services.admin_service import AdminService


class TestAdminService:
    """Test AdminService business logic"""
    
    def test_get_users(self, db: Session, test_seller: User, test_buyer: User):
        """Test getting all users"""
        service = AdminService(db)
        
        result = service.get_users(limit=50, offset=0)
        
        assert result.total >= 2  # At least seller and buyer
        assert len(result.users) >= 2
    
    def test_get_users_filter_by_role(self, db: Session, test_seller: User, test_buyer: User):
        """Test filtering users by role"""
        service = AdminService(db)
        
        # Get only sellers
        result = service.get_users(role="SELLER")
        
        assert result.total >= 1
        for user in result.users:
            assert user.role == "SELLER"
    
    def test_get_users_filter_by_status(self, db: Session, test_seller: User):
        """Test filtering users by active status"""
        service = AdminService(db)
        
        # Suspend seller
        test_seller.is_active = False
        db.commit()
        
        # Get inactive users
        result = service.get_users(is_active=False)
        
        assert result.total >= 1
        assert any(user.id == test_seller.id for user in result.users)
    
    def test_get_users_pagination(self, db: Session):
        """Test user pagination"""
        service = AdminService(db)
        
        # Get page 1
        result1 = service.get_users(limit=1, offset=0)
        
        # Get page 2
        result2 = service.get_users(limit=1, offset=1)
        
        # Should be different users
        if result1.total > 1:
            assert result1.users[0].id != result2.users[0].id
    
    def test_update_user_status_suspend(self, db: Session, test_seller: User, test_admin: User):
        """Test suspending user"""
        service = AdminService(db)
        
        result = service.update_user_status(
            user_id=test_seller.id,
            is_active=False,
            admin_id=test_admin.id,
            reason="Terms violation"
        )
        
        assert result.success == True
        assert result.new_status == False
        
        # Verify user suspended
        db.refresh(test_seller)
        assert test_seller.is_active == False
        
        # Verify audit log created
        audit = db.query(AuditLog).filter(
            AuditLog.user_id == test_admin.id,
            AuditLog.action == "SUSPENDED_USER"
        ).first()
        assert audit is not None
        assert audit.entity_id == test_seller.id
        
        # Verify notification sent
        notification = db.query(Notification).filter(
            Notification.user_id == test_seller.id,
            Notification.notification_type == NotificationType.ADMIN
        ).first()
        assert notification is not None
    
    def test_update_user_status_activate(self, db: Session, test_seller: User, test_admin: User):
        """Test activating user"""
        service = AdminService(db)
        
        # First suspend
        test_seller.is_active = False
        db.commit()
        
        # Then activate
        result = service.update_user_status(
            user_id=test_seller.id,
            is_active=True,
            admin_id=test_admin.id,
            reason="Issue resolved"
        )
        
        assert result.success == True
        assert result.new_status == True
        
        # Verify user activated
        db.refresh(test_seller)
        assert test_seller.is_active == True
    
    def test_get_pending_vehicles(self, db: Session, test_vehicle: Vehicle):
        """Test getting pending vehicles"""
        service = AdminService(db)
        
        # Set vehicle to pending
        test_vehicle.listing_status = ListingStatus.PENDING_APPROVAL
        db.commit()
        
        result = service.get_pending_vehicles(limit=50, offset=0)
        
        assert result.total >= 1
        assert any(v.id == test_vehicle.id for v in result.vehicles)
    
    def test_approve_vehicle(self, db: Session, test_vehicle: Vehicle, test_admin: User):
        """Test approving vehicle without advance moves to PENDING_APPROVAL and with paid advance moves to ACTIVE."""
        from app.models.financial import SellerAdvance, PaymentStatus

        service = AdminService(db)
        
        # Set to pending verification without paid advance
        test_vehicle.listing_status = ListingStatus.PENDING_VERIFICATION
        db.commit()
        
        # Approve without paid advance -> PENDING_APPROVAL
        result = service.approve_vehicle(
            vehicle_id=test_vehicle.id,
            admin_id=test_admin.id,
            admin_notes="All documents verified"
        )
        
        assert result.success == True
        assert result.new_status == ListingStatus.PENDING_APPROVAL
        
        db.refresh(test_vehicle)
        assert test_vehicle.listing_status == ListingStatus.PENDING_APPROVAL

        # Approve with paid SellerAdvance -> ACTIVE
        advance = SellerAdvance(
            seller_id=test_vehicle.seller_id,
            vehicle_id=test_vehicle.id,
            selling_price=test_vehicle.selling_price,
            advance_percentage=10,
            advance_amount=test_vehicle.selling_price * Decimal("0.10"),
            payment_status=PaymentStatus.COMPLETED,
        )
        db.add(advance)
        db.commit()

        result_paid = service.approve_vehicle(
            vehicle_id=test_vehicle.id,
            admin_id=test_admin.id,
            admin_notes="Advance confirmed"
        )
        assert result_paid.new_status == ListingStatus.ACTIVE
        db.refresh(test_vehicle)
        assert test_vehicle.listing_status == ListingStatus.ACTIVE
        
        # Verify audit log
        audit = db.query(AuditLog).filter(
            AuditLog.action == "APPROVED_VEHICLE"
        ).first()
        assert audit is not None
        
        # Verify notification sent to seller
        notification = db.query(Notification).filter(
            Notification.user_id == test_vehicle.seller.user_id,
            Notification.notification_type == NotificationType.VEHICLE
        ).first()
        assert notification is not None
    
    def test_reject_vehicle(self, db: Session, test_vehicle: Vehicle, test_admin: User):
        """Test rejecting vehicle"""
        service = AdminService(db)
        
        # Set to pending
        test_vehicle.listing_status = ListingStatus.PENDING_APPROVAL
        db.commit()
        
        # Reject
        result = service.reject_vehicle(
            vehicle_id=test_vehicle.id,
            admin_id=test_admin.id,
            rejection_reason="Unclear images",
            admin_notes="Photos too dark"
        )
        
        assert result.success == True
        assert result.new_status == ListingStatus.REJECTED
        
        # Verify vehicle rejected
        db.refresh(test_vehicle)
        assert test_vehicle.listing_status == ListingStatus.REJECTED
        
        # Verify audit log
        audit = db.query(AuditLog).filter(
            AuditLog.action == "REJECTED_VEHICLE"
        ).first()
        assert audit is not None
        assert audit.new_value == ListingStatus.REJECTED
        
        # Verify notification with reason
        notification = db.query(Notification).filter(
            Notification.user_id == test_vehicle.seller.user_id,
            Notification.notification_type == NotificationType.VEHICLE
        ).first()
        assert notification is not None
        assert "Unclear images" in notification.message
    
    def test_suspend_vehicle(self, db: Session, test_vehicle: Vehicle, test_admin: User):
        """Test suspending vehicle"""
        service = AdminService(db)
        
        # Set to active
        test_vehicle.listing_status = ListingStatus.ACTIVE
        db.commit()
        
        # Suspend
        result = service.suspend_vehicle(
            vehicle_id=test_vehicle.id,
            admin_id=test_admin.id,
            suspension_reason="Fraud detected",
            admin_notes="Fake documents"
        )
        
        assert result.success == True
        assert result.new_status == ListingStatus.SUSPENDED
        
        # Verify vehicle suspended
        db.refresh(test_vehicle)
        assert test_vehicle.listing_status == ListingStatus.SUSPENDED
        
        # Verify audit log
        audit = db.query(AuditLog).filter(
            AuditLog.action == "SUSPENDED_VEHICLE"
        ).first()
        assert audit is not None
    
    def test_get_dashboard_stats(self, db: Session, test_seller: User, test_buyer: User, test_vehicle: Vehicle):
        """Test getting dashboard statistics"""
        service = AdminService(db)
        
        stats = service.get_dashboard_stats()
        
        # User metrics
        assert stats.total_users >= 2
        assert stats.active_sellers >= 0
        assert stats.active_buyers >= 0
        
        # Vehicle metrics
        assert stats.total_vehicles >= 0
        assert stats.active_listings >= 0
        assert stats.pending_approval >= 0
        
        # Financial metrics
        assert isinstance(stats.total_revenue, Decimal)
        assert isinstance(stats.today_revenue, Decimal)
        assert isinstance(stats.pending_refunds_amount, Decimal)
        
        # Activity metrics
        assert stats.pending_documents >= 0
        assert stats.pending_refunds >= 0
    
    def test_audit_logging(self, db: Session, test_seller: User, test_admin: User):
        """Test that admin actions are logged"""
        service = AdminService(db)
        
        # Perform admin action
        service.update_user_status(
            user_id=test_seller.id,
            is_active=False,
            admin_id=test_admin.id,
            reason="Test suspension"
        )
        
        # Verify audit log
        audit = db.query(AuditLog).filter(
            AuditLog.user_id == test_admin.id,
            AuditLog.action == "SUSPENDED_USER",
            AuditLog.entity_type == "USER",
            AuditLog.entity_id == test_seller.id
        ).first()
        
        assert audit is not None
        assert audit.old_value == "True"
        assert audit.new_value == "False"
        assert audit.entity_type == "USER"


class TestAdminAPI:
    """Test admin API endpoints"""
    
    def test_get_users_requires_admin(self, client: TestClient, auth_headers_seller: dict):
        """Test that non-admin cannot access admin endpoints"""
        response = client.get(
            "/api/v1/admin/users",
            headers=auth_headers_seller
        )
        
        assert response.status_code == 403
    
    def test_get_users_as_admin(self, client: TestClient, auth_headers_admin: dict, db: Session):
        """Test getting users as admin"""
        response = client.get(
            "/api/v1/admin/users",
            headers=auth_headers_admin
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        assert "users" in data["data"]
        assert "total" in data["data"]
    
    def test_get_users_with_filters(self, client: TestClient, auth_headers_admin: dict):
        """Test filtering users"""
        response = client.get(
            "/api/v1/admin/users?role=SELLER&is_active=true",
            headers=auth_headers_admin
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
    
    def test_update_user_status(self, client: TestClient, auth_headers_admin: dict, test_seller: User):
        """Test updating user status"""
        response = client.patch(
            f"/api/v1/admin/users/{test_seller.id}/status",
            headers=auth_headers_admin,
            json={
                "is_active": False,
                "reason": "Terms violation"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        assert data["data"]["new_status"] == False
    
    def test_cannot_update_own_status(self, client: TestClient, auth_headers_admin: dict, test_admin: User):
        """Test that admin cannot modify own status"""
        response = client.patch(
            f"/api/v1/admin/users/{test_admin.id}/status",
            headers=auth_headers_admin,
            json={
                "is_active": False,
                "reason": "Test"
            }
        )
        
        assert response.status_code == 400
    
    def test_get_pending_vehicles(self, client: TestClient, auth_headers_admin: dict, db: Session, test_vehicle: Vehicle):
        """Test getting pending vehicles"""
        # Set vehicle to pending
        test_vehicle.listing_status = ListingStatus.PENDING_APPROVAL
        db.commit()
        
        response = client.get(
            "/api/v1/admin/vehicles/pending",
            headers=auth_headers_admin
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        assert "vehicles" in data["data"]
    
    def test_approve_vehicle(self, client: TestClient, auth_headers_admin: dict, db: Session, test_vehicle: Vehicle):
        """Test approving vehicle"""
        # Set to pending
        test_vehicle.listing_status = ListingStatus.PENDING_APPROVAL
        db.commit()
        
        response = client.post(
            f"/api/v1/admin/vehicles/{test_vehicle.id}/approve",
            headers=auth_headers_admin,
            json={
                "admin_notes": "All good"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
    
    def test_reject_vehicle(self, client: TestClient, auth_headers_admin: dict, db: Session, test_vehicle: Vehicle):
        """Test rejecting vehicle"""
        # Set to pending
        test_vehicle.listing_status = ListingStatus.PENDING_APPROVAL
        db.commit()
        
        response = client.post(
            f"/api/v1/admin/vehicles/{test_vehicle.id}/reject",
            headers=auth_headers_admin,
            json={
                "rejection_reason": "Poor quality images",
                "admin_notes": "Resubmit with better photos"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
    
    def test_suspend_vehicle(self, client: TestClient, auth_headers_admin: dict, db: Session, test_vehicle: Vehicle):
        """Test suspending vehicle"""
        # Set to active
        test_vehicle.listing_status = ListingStatus.ACTIVE
        db.commit()
        
        response = client.post(
            f"/api/v1/admin/vehicles/{test_vehicle.id}/suspend",
            headers=auth_headers_admin,
            json={
                "suspension_reason": "Multiple fraud reports",
                "admin_notes": "Investigation pending"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
    
    def test_get_dashboard_stats(self, client: TestClient, auth_headers_admin: dict):
        """Test getting dashboard statistics"""
        response = client.get(
            "/api/v1/admin/dashboard/stats",
            headers=auth_headers_admin
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        
        # Verify all metrics present
        stats = data["data"]
        assert "total_users" in stats
        assert "active_sellers" in stats
        assert "active_buyers" in stats
        assert "total_vehicles" in stats
        assert "active_listings" in stats
        assert "pending_approval" in stats
        assert "total_revenue" in stats
        assert "today_revenue" in stats
    
    def test_non_admin_cannot_approve_vehicle(self, client: TestClient, auth_headers_seller: dict, test_vehicle: Vehicle):
        """Test that non-admin cannot approve vehicles"""
        response = client.post(
            f"/api/v1/admin/vehicles/{test_vehicle.id}/approve",
            headers=auth_headers_seller,
            json={
                "admin_notes": "Trying to approve"
            }
        )
        
        assert response.status_code == 403


class TestAdminAuthorization:
    """Test admin authorization"""
    
    def test_seller_cannot_access_admin_endpoints(self, client: TestClient, auth_headers_seller: dict):
        """Test seller cannot access admin endpoints"""
        endpoints = [
            "/api/v1/admin/users",
            "/api/v1/admin/vehicles/pending",
            "/api/v1/admin/dashboard/stats"
        ]
        
        for endpoint in endpoints:
            response = client.get(endpoint, headers=auth_headers_seller)
            assert response.status_code == 403
    
    def test_buyer_cannot_access_admin_endpoints(self, client: TestClient, auth_headers_buyer: dict):
        """Test buyer cannot access admin endpoints"""
        response = client.get(
            "/api/v1/admin/users",
            headers=auth_headers_buyer
        )
        
        assert response.status_code == 403
    
    def test_unauthenticated_cannot_access_admin_endpoints(self, client: TestClient):
        """Test unauthenticated users cannot access admin endpoints"""
        response = client.get("/api/v1/admin/users")
        
        assert response.status_code == 401


class TestAdminWorkflow:
    """Test complete admin workflows"""
    
    def test_vehicle_approval_workflow(self, client: TestClient, auth_headers_admin: dict, db: Session, test_vehicle: Vehicle):
        """Test complete vehicle approval workflow"""
        from app.models.financial import SellerAdvance, PaymentStatus

        # 1. Set vehicle to pending verification and pay advance
        test_vehicle.listing_status = ListingStatus.PENDING_VERIFICATION
        advance = SellerAdvance(
            seller_id=test_vehicle.seller_id,
            vehicle_id=test_vehicle.id,
            selling_price=test_vehicle.selling_price,
            advance_percentage=10,
            advance_amount=test_vehicle.selling_price * Decimal("0.10"),
            payment_status=PaymentStatus.COMPLETED,
        )
        db.add(advance)
        db.commit()
        
        # 2. Admin views pending vehicles
        response = client.get(
            "/api/v1/admin/vehicles/pending",
            headers=auth_headers_admin
        )
        assert response.status_code == 200
        
        # 3. Admin approves vehicle (paid advance -> ACTIVE)
        response = client.post(
            f"/api/v1/admin/vehicles/{test_vehicle.id}/approve",
            headers=auth_headers_admin,
            json={"admin_notes": "Approved"}
        )
        assert response.status_code == 200
        
        # 4. Verify vehicle is active
        db.refresh(test_vehicle)
        assert test_vehicle.listing_status == ListingStatus.ACTIVE
        
        # 5. Verify no longer in pending list
        response = client.get(
            "/api/v1/admin/vehicles/pending",
            headers=auth_headers_admin
        )
        data = response.json()
        vehicle_ids = [v["id"] for v in data["data"]["vehicles"]]
        assert test_vehicle.id not in vehicle_ids
    
    def test_user_suspension_workflow(self, client: TestClient, auth_headers_admin: dict, db: Session, test_seller: User):
        """Test complete user suspension workflow"""
        # 1. Admin views users
        response = client.get(
            "/api/v1/admin/users",
            headers=auth_headers_admin
        )
        assert response.status_code == 200
        
        # 2. Admin suspends user
        response = client.patch(
            f"/api/v1/admin/users/{test_seller.id}/status",
            headers=auth_headers_admin,
            json={
                "is_active": False,
                "reason": "Fraud detected"
            }
        )
        assert response.status_code == 200
        
        # 3. Verify user suspended
        db.refresh(test_seller)
        assert test_seller.is_active == False
        
        # 4. Verify appears in inactive filter
        response = client.get(
            "/api/v1/admin/users?is_active=false",
            headers=auth_headers_admin
        )
        data = response.json()
        user_ids = [u["id"] for u in data["data"]["users"]]
        assert test_seller.id in user_ids


class TestExtendedAdminEndpoints:
    """Test newly implemented admin moderation, financial, refund, and audit endpoints."""

    def test_request_correction_and_document_verification(
        self,
        client: TestClient,
        auth_headers_admin: dict,
        db: Session,
        test_vehicle: Vehicle,
        test_document,
    ):
        test_vehicle.listing_status = ListingStatus.PENDING_VERIFICATION
        db.commit()

        corr_resp = client.post(
            f"/api/v1/admin/vehicles/{test_vehicle.id}/request-correction",
            headers=auth_headers_admin,
            json={"correction_notes": "Upload clearer RC copy", "admin_notes": "Blurry"},
        )
        assert corr_resp.status_code == 200
        assert corr_resp.json()["data"]["new_status"] == ListingStatus.DRAFT

        docs_resp = client.get("/api/v1/admin/documents/pending", headers=auth_headers_admin)
        assert docs_resp.status_code == 200
        assert any(d["id"] == test_document.id for d in docs_resp.json()["data"]["documents"])

        ver_resp = client.post(
            f"/api/v1/admin/documents/{test_document.id}/verify",
            headers=auth_headers_admin,
            json={"is_verified": True, "admin_notes": "Verified RC"},
        )
        assert ver_resp.status_code == 200
        assert ver_resp.json()["data"]["is_verified"] is True

    def test_admin_payments_refunds_and_audit_logs(
        self,
        client: TestClient,
        auth_headers_admin: dict,
        db: Session,
        test_seller: User,
        test_vehicle: Vehicle,
    ):
        from datetime import datetime, timezone
        from app.models.payment import PaymentTransaction, TransactionType, TransactionStatus
        from app.models.sold_vehicle import SoldVehicle, Refund, RefundStatus

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        tx = PaymentTransaction(
            user_id=test_seller.id,
            transaction_type=TransactionType.SELLER_ADVANCE,
            amount=Decimal("50000.00"),
            currency="INR",
            payment_gateway="razorpay",
            gateway_order_id="order_mock_adm_1",
            gateway_payment_id="pay_mock_adm_1",
            payment_status=TransactionStatus.COMPLETED,
        )
        tx.set_metadata({"vehicle_id": test_vehicle.id})
        db.add(tx)
        db.flush()

        sold = SoldVehicle(
            vehicle_id=test_vehicle.id,
            seller_id=test_vehicle.seller_id,
            selling_price=test_vehicle.selling_price,
            original_advance=Decimal("50000.00"),
            total_monthly_deductions=Decimal("0.00"),
            closing_charge_percentage=3,
            closing_charge_amount=Decimal("1500.00"),
            refund_amount=Decimal("48500.00"),
            refund_status=RefundStatus.PENDING,
            sold_date=now,
            closure_date=now,
        )
        db.add(sold)
        db.flush()

        refund = Refund(
            sold_vehicle_id=sold.id,
            seller_id=test_vehicle.seller_id,
            payment_transaction_id=tx.id,
            refund_amount=Decimal("48500.00"),
            refund_status=RefundStatus.PENDING,
            initiated_at=now,
        )
        db.add(refund)
        db.commit()

        pay_resp = client.get("/api/v1/admin/payments", headers=auth_headers_admin)
        assert pay_resp.status_code == 200
        assert pay_resp.json()["data"]["total"] >= 1

        ref_list = client.get("/api/v1/admin/refunds/pending", headers=auth_headers_admin)
        assert ref_list.status_code == 200
        assert any(r["id"] == refund.id for r in ref_list.json()["data"]["refunds"])

        proc_resp = client.post(
            f"/api/v1/admin/refunds/{refund.id}/process",
            headers=auth_headers_admin,
            json={"action": "approve", "admin_notes": "Approved mock refund"},
        )
        assert proc_resp.status_code == 200
        assert proc_resp.json()["data"]["action_taken"] == "approve"

        logs_resp = client.get("/api/v1/admin/audit-logs?entity_type=REFUND", headers=auth_headers_admin)
        assert logs_resp.status_code == 200
        assert logs_resp.json()["data"]["total"] >= 1
