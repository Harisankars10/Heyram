"""
Phase 4 Features Test Suite

Tests for:
- OTP verification system
- Scheduler service (APScheduler)
- Email service (aiosmtplib)
- Rate limiting (slowapi)
"""

import pytest
from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import Mock, patch, AsyncMock

from app.models.otp import OTPVerification
from app.models.user import User
from app.models.subscription import BuyerSubscription
from app.services.otp_service import OTPService
from app.services.scheduler_service import SchedulerService
from app.services.email_service import EmailService


# ==============================================================================
# OTP SERVICE TESTS
# ==============================================================================

class TestOTPService:
    """Test OTP generation and verification."""
    
    def test_generate_otp_code(self):
        """Test OTP code generation."""
        otp_code = OTPService.generate_otp_code()
        
        assert len(otp_code) == 6
        assert otp_code.isdigit()
        assert 0 <= int(otp_code) <= 999999
    
    @pytest.mark.asyncio
    async def test_create_otp_success(self, db_session, test_buyer):
        """Test successful OTP creation."""
        # Create OTP
        with patch('app.services.otp_service.email_service.send_otp_email', new_callable=AsyncMock):
            otp_record = await OTPService.create_otp(
                user_id=test_buyer.id,
                otp_type="EMAIL",
                db=db_session
            )
        
        assert otp_record.id is not None
        assert otp_record.user_id == test_buyer.id
        assert otp_record.otp_type == "EMAIL"
        assert len(otp_record.otp_code) == 6
        assert otp_record.is_verified is False
        assert otp_record.is_expired is False
        assert otp_record.expires_at > datetime.utcnow()
    
    @pytest.mark.asyncio
    async def test_create_otp_invalidates_old_otps(self, db_session, test_buyer):
        """Test that creating new OTP invalidates old ones."""
        # Create first OTP
        with patch('app.services.otp_service.email_service.send_otp_email', new_callable=AsyncMock):
            otp1 = await OTPService.create_otp(
                user_id=test_buyer.id,
                otp_type="EMAIL",
                db=db_session
            )
        
        # Create second OTP
        with patch('app.services.otp_service.email_service.send_otp_email', new_callable=AsyncMock):
            otp2 = await OTPService.create_otp(
                user_id=test_buyer.id,
                otp_type="EMAIL",
                db=db_session
            )
        
        # Refresh first OTP from database
        db_session.refresh(otp1)
        
        # First OTP should be expired
        assert otp1.is_expired is True
        # Second OTP should be active
        assert otp2.is_expired is False
    
    def test_verify_otp_success(self, db_session, test_buyer):
        """Test successful OTP verification."""
        # Create OTP directly in database
        otp_code = "123456"
        otp_record = OTPVerification(
            user_id=test_buyer.id,
            otp_code=otp_code,
            otp_type="EMAIL",
            expires_at=datetime.utcnow() + timedelta(minutes=10)
        )
        db_session.add(otp_record)
        db_session.commit()
        
        # Verify OTP
        is_valid = OTPService.verify_otp(
            user_id=test_buyer.id,
            otp_code=otp_code,
            otp_type="EMAIL",
            db=db_session
        )
        
        assert is_valid is True
        
        # Check OTP is marked as verified
        db_session.refresh(otp_record)
        assert otp_record.is_verified is True
        assert otp_record.verified_at is not None
    
    def test_verify_otp_wrong_code(self, db_session, test_buyer):
        """Test OTP verification with wrong code."""
        # Create OTP
        otp_record = OTPVerification(
            user_id=test_buyer.id,
            otp_code="123456",
            otp_type="EMAIL",
            expires_at=datetime.utcnow() + timedelta(minutes=10)
        )
        db_session.add(otp_record)
        db_session.commit()
        
        # Try to verify with wrong code - should raise HTTPException
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc_info:
            OTPService.verify_otp(
                user_id=test_buyer.id,
                otp_code="654321",  # Wrong code
                otp_type="EMAIL",
                db=db_session
            )
        
        assert exc_info.value.status_code == 400
        assert "Invalid OTP" in str(exc_info.value.detail)
    
    def test_verify_otp_expired(self, db_session, test_buyer):
        """Test OTP verification with expired code."""
        # Create expired OTP
        otp_record = OTPVerification(
            user_id=test_buyer.id,
            otp_code="123456",
            otp_type="EMAIL",
            expires_at=datetime.utcnow() - timedelta(minutes=1)  # Already expired
        )
        db_session.add(otp_record)
        db_session.commit()
        
        # Try to verify expired OTP - should raise HTTPException
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc_info:
            OTPService.verify_otp(
                user_id=test_buyer.id,
                otp_code="123456",
                otp_type="EMAIL",
                db=db_session
            )
        
        assert exc_info.value.status_code == 400
        assert "expired" in str(exc_info.value.detail).lower()
    
    def test_verify_otp_already_used(self, db_session, test_buyer):
        """Test OTP verification with already used code."""
        # Create verified OTP
        otp_record = OTPVerification(
            user_id=test_buyer.id,
            otp_code="123456",
            otp_type="EMAIL",
            expires_at=datetime.utcnow() + timedelta(minutes=10),
            is_verified=True,
            verified_at=datetime.utcnow()
        )
        db_session.add(otp_record)
        db_session.commit()
        
        # Try to verify again - should raise HTTPException
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc_info:
            OTPService.verify_otp(
                user_id=test_buyer.id,
                otp_code="123456",
                otp_type="EMAIL",
                db=db_session
            )
        
        assert exc_info.value.status_code == 400
        assert "Invalid OTP" in str(exc_info.value.detail)


# ==============================================================================
# OTP API ENDPOINT TESTS
# ==============================================================================

class TestOTPEndpoints:
    """Test OTP API endpoints."""
    
    @pytest.mark.asyncio
    async def test_generate_otp_success(self, client, auth_headers_buyer):
        """Test OTP generation endpoint."""
        with patch('app.services.otp_service.email_service.send_otp_email', new_callable=AsyncMock):
            response = client.post(
                "/api/v1/otp/generate",
                json={"otp_type": "EMAIL"},
                headers=auth_headers_buyer
            )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "otp_id" in data["data"]
        assert data["data"]["otp_type"] == "EMAIL"
        assert "expires_at" in data["data"]
    
    def test_generate_otp_unauthorized(self, client):
        """Test OTP generation without authentication."""
        response = client.post(
            "/api/v1/otp/generate",
            json={"otp_type": "EMAIL"}
        )
        
        assert response.status_code == 401  # Unauthorized (no auth header)
    
    def test_generate_otp_invalid_type(self, client, auth_headers_buyer):
        """Test OTP generation with invalid type."""
        response = client.post(
            "/api/v1/otp/generate",
            json={"otp_type": "INVALID"},
            headers=auth_headers_buyer
        )
        
        assert response.status_code == 400
    
    @pytest.mark.asyncio
    async def test_verify_otp_success(self, client, auth_headers_buyer, db_session, test_buyer):
        """Test OTP verification endpoint."""
        # Create OTP first
        with patch('app.services.otp_service.email_service.send_otp_email', new_callable=AsyncMock):
            otp_record = await OTPService.create_otp(
                user_id=test_buyer.id,
                otp_type="EMAIL",
                db=db_session
            )
        
        # Verify OTP
        response = client.post(
            "/api/v1/otp/verify",
            json={
                "otp_code": otp_record.otp_code,
                "otp_type": "EMAIL"
            },
            headers=auth_headers_buyer
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["verified"] is True
    
    def test_verify_otp_wrong_code(self, client, auth_headers_buyer, db_session, test_buyer):
        """Test OTP verification with wrong code."""
        # Create OTP
        otp_record = OTPVerification(
            user_id=test_buyer.id,
            otp_code="123456",
            otp_type="EMAIL",
            expires_at=datetime.utcnow() + timedelta(minutes=10)
        )
        db_session.add(otp_record)
        db_session.commit()
        
        # Try to verify with wrong code
        response = client.post(
            "/api/v1/otp/verify",
            json={
                "otp_code": "654321",  # Wrong
                "otp_type": "EMAIL"
            },
            headers=auth_headers_buyer
        )
        
        assert response.status_code == 400


# ==============================================================================
# EMAIL SERVICE TESTS
# ==============================================================================

class TestEmailService:
    """Test email service functionality."""
    
    @pytest.mark.asyncio
    async def test_send_otp_email_mock_mode(self, capsys):
        """Test OTP email in mock mode (no SMTP configured)."""
        email_service = EmailService()
        
        await email_service.send_otp_email(
            to_email="test@example.com",
            otp_code="123456",
            purpose="email verification"
        )
        
        # In mock mode, should log to console
        captured = capsys.readouterr()
        assert "MOCK EMAIL" in captured.out
        assert "123456" in captured.out
    
    @pytest.mark.asyncio
    async def test_send_seller_advance_confirmation_mock(self, capsys):
        """Test seller payment confirmation email."""
        email_service = EmailService()
        
        await email_service.send_seller_advance_confirmation(
            to_email="seller@example.com",
            seller_name="John Doe",
            vehicle_model="Honda City VX",
            amount_paid=Decimal("100000"),
            payment_id="pay_test123",
            activated_at=datetime.utcnow()
        )
        
        captured = capsys.readouterr()
        assert "MOCK EMAIL" in captured.out
        assert "Payment Successful" in captured.out or "seller@example.com" in captured.out
    
    @pytest.mark.asyncio
    async def test_send_buyer_subscription_confirmation_mock(self, capsys):
        """Test buyer subscription confirmation email."""
        email_service = EmailService()
        
        await email_service.send_buyer_subscription_confirmation(
            to_email="buyer@example.com",
            buyer_name="Jane Doe",
            amount_paid=Decimal("1000"),
            payment_id="pay_sub123",
            end_date=datetime.utcnow() + timedelta(days=7),
            max_contacts=5
        )
        
        captured = capsys.readouterr()
        assert "MOCK EMAIL" in captured.out
    
    @pytest.mark.asyncio
    async def test_send_vehicle_approved_email_mock(self, capsys):
        """Test vehicle approval notification email."""
        email_service = EmailService()
        
        await email_service.send_vehicle_approved_email(
            to_email="seller@example.com",
            seller_name="John Doe",
            vehicle_model="Honda City",
            advance_amount=Decimal("100000")
        )
        
        captured = capsys.readouterr()
        assert "MOCK EMAIL" in captured.out

    @pytest.mark.asyncio
    async def test_send_email_smtp_port_modes(self, monkeypatch):
        """Test port 465 uses implicit TLS and port 587 uses STARTTLS."""
        from app.core.config import settings

        monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.com")
        monkeypatch.setattr(settings, "SMTP_USER", "user@example.com")
        monkeypatch.setattr(settings, "SMTP_PASSWORD", "app_secret")
        monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "user@example.com")

        calls = []

        class DummySMTP:
            def __init__(self, hostname, port, use_tls=False, start_tls=False):
                calls.append((hostname, port, use_tls, start_tls))

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return False

            async def login(self, user, password):
                return None

            async def send_message(self, msg):
                return None

        monkeypatch.setattr("app.services.email_service.aiosmtplib.SMTP", DummySMTP)

        monkeypatch.setattr(settings, "SMTP_PORT", 465)
        svc_465 = EmailService()
        await svc_465.send_otp_email("target@example.com", "111222", "verification")

        monkeypatch.setattr(settings, "SMTP_PORT", 587)
        svc_587 = EmailService()
        await svc_587.send_password_reset_email("target@example.com", "reset_tok")

        assert calls[0] == ("smtp.example.com", 465, True, False)
        assert calls[1] == ("smtp.example.com", 587, False, True)


# ==============================================================================
# SCHEDULER SERVICE TESTS
# ==============================================================================

class TestSchedulerService:
    """Test scheduler service functionality."""
    
    def test_scheduler_initialization(self):
        """Test scheduler can be initialized."""
        scheduler = SchedulerService()
        assert scheduler.scheduler is None
        assert scheduler._is_running is False
    
    @pytest.mark.asyncio
    async def test_scheduler_start_stop(self):
        """Test scheduler start and stop."""
        scheduler = SchedulerService()
        
        # Start scheduler
        scheduler.start()
        assert scheduler._is_running is True
        assert scheduler.scheduler is not None
        
        # Check jobs are scheduled
        jobs = scheduler.scheduler.get_jobs()
        assert len(jobs) == 3  # monthly_billing, subscription_cleanup, otp_cleanup
        
        job_ids = [job.id for job in jobs]
        assert "monthly_billing" in job_ids
        assert "subscription_cleanup" in job_ids
        assert "otp_cleanup" in job_ids
        
        # Stop scheduler
        scheduler.stop()
        assert scheduler._is_running is False
    
    @pytest.mark.asyncio
    async def test_scheduler_get_job_status(self):
        """Test getting scheduler status."""
        scheduler = SchedulerService()
        scheduler.start()
        
        status = scheduler.get_job_status()
        
        assert status["scheduler_running"] is True
        assert status["timezone"] == "Asia/Kolkata"
        assert len(status["jobs"]) == 3
        
        # Check job details
        job_names = [job["name"] for job in status["jobs"]]
        assert "Process Monthly Charges for Active Vehicles" in job_names
        
        scheduler.stop()
    
    @pytest.mark.asyncio
    async def test_cleanup_expired_subscriptions(self, db_session, test_buyer):
        """Test subscription cleanup job."""
        # Create expired subscription
        expired_sub = BuyerSubscription(
            buyer_id=test_buyer.buyer_profile.id,
            subscription_amount=Decimal("1000"),
            start_date=datetime.utcnow() - timedelta(days=10),
            end_date=datetime.utcnow() - timedelta(days=3),  # Expired 3 days ago
            is_active=True,  # Still marked as active (should be deactivated)
            max_contacts=5,
            used_contacts=2
        )
        db_session.add(expired_sub)
        db_session.commit()
        sub_id = expired_sub.id
        
        # Create a session factory that returns the test session
        def test_session_factory():
            return db_session
        
        # Run cleanup job with test database session
        scheduler = SchedulerService(db_session_factory=test_session_factory)
        try:
            await scheduler._cleanup_expired_subscriptions()
            
            # Verify subscription was deactivated
            db_session.expire_all()  # Refresh from database
            updated_sub = db_session.query(BuyerSubscription).get(sub_id)
            assert updated_sub is not None
            assert updated_sub.is_active is False
            
        except Exception as e:
            pytest.fail(f"Cleanup job failed: {str(e)}")
    
    @pytest.mark.asyncio
    async def test_cleanup_expired_otps(self, db_session, test_buyer):
        """Test OTP cleanup job."""
        # Create expired OTP
        expired_otp = OTPVerification(
            user_id=test_buyer.id,
            otp_code="123456",
            otp_type="EMAIL",
            expires_at=datetime.utcnow() - timedelta(hours=1)  # Expired 1 hour ago
        )
        db_session.add(expired_otp)
        db_session.commit()
        otp_id = expired_otp.id
        
        # Create a session factory that returns the test session
        def test_session_factory():
            return db_session
        
        # Run cleanup job with test database session
        scheduler = SchedulerService(db_session_factory=test_session_factory)
        try:
            await scheduler._cleanup_expired_otps()
            
            # Verify OTP was deleted
            db_session.expire_all()  # Refresh from database
            deleted_otp = db_session.query(OTPVerification).get(otp_id)
            assert deleted_otp is None
            
        except Exception as e:
            pytest.fail(f"Cleanup job failed: {str(e)}")


# ==============================================================================
# SCHEDULER API ENDPOINT TESTS
# ==============================================================================

class TestSchedulerEndpoints:
    """Test scheduler management endpoints."""
    
    def test_get_scheduler_status_success(self, client, auth_headers_admin):
        """Test getting scheduler status as admin."""
        response = client.get(
            "/api/v1/admin/scheduler/status",
            headers=auth_headers_admin
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "scheduler_running" in data["data"]
    
    def test_get_scheduler_status_unauthorized(self, client, auth_headers_buyer):
        """Test getting scheduler status as non-admin."""
        response = client.get(
            "/api/v1/admin/scheduler/status",
            headers=auth_headers_buyer
        )
        
        assert response.status_code == 403  # Forbidden
    
    @pytest.mark.asyncio
    async def test_trigger_otp_cleanup_job(self, client, auth_headers_admin, db_session, monkeypatch):
        """Test manually triggering OTP cleanup job."""
        from app.services.scheduler_service import scheduler_service
        
        # Create a session factory that returns the test session
        def test_session_factory():
            return db_session
        
        # Replace the scheduler's session factory with the test one
        monkeypatch.setattr(scheduler_service, '_db_session_factory', test_session_factory)
        
        response = client.post(
            "/api/v1/admin/scheduler/jobs/otp_cleanup/trigger",
            headers=auth_headers_admin
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["job_id"] == "otp_cleanup"
        assert data["data"]["status"] == "completed"
    
    def test_trigger_invalid_job(self, client, auth_headers_admin):
        """Test triggering non-existent job."""
        response = client.post(
            "/api/v1/admin/scheduler/jobs/invalid_job/trigger",
            headers=auth_headers_admin
        )
        
        assert response.status_code == 400


# ==============================================================================
# RATE LIMITING TESTS
# ==============================================================================

class TestRateLimiting:
    """Test rate limiting functionality."""
    
    @pytest.mark.skip(reason="Rate limiting disabled in test environment")
    def test_login_rate_limit(self, client):
        """Test login endpoint rate limiting."""
        # Try to login 6 times (limit is 5 per 15 minutes)
        for i in range(6):
            response = client.post(
                "/api/v1/auth/login",
                data={
                    "username": "test@example.com",
                    "password": "wrong_password"
                }
            )
            
            if i < 5:
                # First 5 should work (may return 401 for wrong credentials)
                assert response.status_code in [401, 422]  # Unauthorized or Validation Error
            else:
                # 6th should be rate limited
                assert response.status_code == 429  # Too Many Requests
                data = response.json()
                assert "rate limit" in data["detail"].lower()


# ==============================================================================
# INTEGRATION TESTS
# ==============================================================================

class TestPhase4Integration:
    """Integration tests for Phase 4 features."""
    
    @pytest.mark.asyncio
    async def test_otp_complete_flow(self, client, auth_headers_buyer, db_session, test_buyer):
        """Test complete OTP flow: generate → receive email → verify."""
        # 1. Generate OTP
        with patch('app.services.otp_service.email_service.send_otp_email', new_callable=AsyncMock) as mock_email:
            gen_response = client.post(
                "/api/v1/otp/generate",
                json={"otp_type": "EMAIL"},
                headers=auth_headers_buyer
            )
        
        assert gen_response.status_code == 200
        otp_data = gen_response.json()["data"]
        
        # Check email was "sent"
        mock_email.assert_called_once()
        
        # 2. Get OTP code from database (simulating receiving email)
        otp_record = db_session.query(OTPVerification).filter(
            OTPVerification.id == otp_data["otp_id"]
        ).first()
        
        # 3. Verify OTP
        verify_response = client.post(
            "/api/v1/otp/verify",
            json={
                "otp_code": otp_record.otp_code,
                "otp_type": "EMAIL"
            },
            headers=auth_headers_buyer
        )
        
        assert verify_response.status_code == 200
        verify_data = verify_response.json()
        assert verify_data["data"]["verified"] is True
    
    @pytest.mark.asyncio
    async def test_scheduler_jobs_registered(self):
        """Test that all required jobs are registered in scheduler."""
        scheduler = SchedulerService()
        scheduler.start()
        
        jobs = scheduler.scheduler.get_jobs()
        job_ids = [job.id for job in jobs]
        
        # Check all 3 jobs are present
        assert "monthly_billing" in job_ids
        assert "subscription_cleanup" in job_ids
        assert "otp_cleanup" in job_ids
        
        # Check job schedules
        for job in jobs:
            assert job.next_run_time is not None
            assert job.trigger is not None
        
        scheduler.stop()


# ==============================================================================
# PHASE 4 SUMMARY TESTS
# ==============================================================================

def test_phase4_all_features_present():
    """Meta-test: Verify all Phase 4 features are testable."""
    # This test ensures all Phase 4 components exist and are importable
    
    # OTP System
    from app.models.otp import OTPVerification
    from app.services.otp_service import OTPService
    from app.routers.otp import router as otp_router
    
    # Scheduler System
    from app.services.scheduler_service import SchedulerService, scheduler_service
    
    # Email System
    from app.services.email_service import EmailService, email_service
    
    # Rate Limiting
    from app.middleware.rate_limit import limiter
    
    # Webhook (from Phase 4.3)
    from app.services.payment_service import PaymentService
    
    assert OTPService is not None
    assert SchedulerService is not None
    assert EmailService is not None
    assert limiter is not None
    assert PaymentService is not None
    
    print("✅ All Phase 4 features are present and importable")
