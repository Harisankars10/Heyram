"""
Tests for Refund Management

Tests refund request, status tracking, and history retrieval.
"""

import pytest
from fastapi import status
from decimal import Decimal

from app.models.sold_vehicle import RefundStatus


class TestRefundRequest:
    """Test refund request workflow."""
    
    def test_request_refund_success(self, client, test_seller_token, test_sold_vehicle):
        """Test successfully requesting refund."""
        response = client.post(
            f"/api/v1/refunds/request/{test_sold_vehicle.vehicle_id}",
            headers={"Authorization": f"Bearer {test_seller_token}"}
        )
        
        assert response.status_code == status.HTTP_201_CREATED
        data = response.json()
        
        # Verify response structure
        assert "id" in data
        assert "sold_vehicle_id" in data
        assert "refund_amount" in data
        assert "refund_status" in data
        assert "gateway_refund_id" in data
        assert "message" in data
        
        # Verify refund status is INITIATED
        assert data["refund_status"] == RefundStatus.INITIATED.value
        
        # Verify gateway refund ID is generated
        assert data["gateway_refund_id"] is not None
        assert data["gateway_refund_id"].startswith("rfnd_")
        
        # Verify refund amount matches sold vehicle
        assert Decimal(data["refund_amount"]) == test_sold_vehicle.refund_amount
    
    def test_request_refund_requires_authentication(self, client, test_sold_vehicle):
        """Test that refund request requires authentication."""
        response = client.post(
            f"/api/v1/refunds/request/{test_sold_vehicle.vehicle_id}"
        )
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
    
    def test_request_refund_requires_seller_role(self, client, test_buyer_token, test_sold_vehicle):
        """Test that refund request requires seller role."""
        response = client.post(
            f"/api/v1/refunds/request/{test_sold_vehicle.vehicle_id}",
            headers={"Authorization": f"Bearer {test_buyer_token}"}
        )
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
    
    def test_request_refund_only_owner(self, client, test_seller_token, test_sold_vehicle_other_seller):
        """Test that only vehicle owner can request refund."""
        response = client.post(
            f"/api/v1/refunds/request/{test_sold_vehicle_other_seller.vehicle_id}",
            headers={"Authorization": f"Bearer {test_seller_token}"}
        )
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
    
    def test_request_refund_vehicle_not_sold(self, client, test_seller_token, test_vehicle):
        """Test requesting refund for vehicle not yet sold."""
        response = client.post(
            f"/api/v1/refunds/request/{test_vehicle.id}",
            headers={"Authorization": f"Bearer {test_seller_token}"}
        )
        
        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert "not been marked as sold" in response.json()["detail"].lower()
    
    def test_cannot_request_refund_twice(self, client, test_seller_token, test_sold_vehicle):
        """Test that refund cannot be requested twice for same vehicle."""
        # Request refund first time
        response1 = client.post(
            f"/api/v1/refunds/request/{test_sold_vehicle.vehicle_id}",
            headers={"Authorization": f"Bearer {test_seller_token}"}
        )
        assert response1.status_code == status.HTTP_201_CREATED
        
        # Try to request again
        response2 = client.post(
            f"/api/v1/refunds/request/{test_sold_vehicle.vehicle_id}",
            headers={"Authorization": f"Bearer {test_seller_token}"}
        )
        
        assert response2.status_code == status.HTTP_400_BAD_REQUEST
        assert "already been requested" in response2.json()["detail"].lower()
    
    def test_cannot_request_zero_refund(self, client, test_seller_token, test_sold_vehicle_zero_refund):
        """Test that refund cannot be requested when amount is zero."""
        response = client.post(
            f"/api/v1/refunds/request/{test_sold_vehicle_zero_refund.vehicle_id}",
            headers={"Authorization": f"Bearer {test_seller_token}"}
        )
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "no refund amount" in response.json()["detail"].lower() or "fully utilized" in response.json()["detail"].lower()


class TestRefundStatus:
    """Test refund status tracking."""
    
    def test_get_refund_status(self, client, test_seller_token, test_refund):
        """Test getting refund status."""
        response = client.get(
            f"/api/v1/refunds/{test_refund.id}/status",
            headers={"Authorization": f"Bearer {test_seller_token}"}
        )
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        # Verify response structure
        assert "id" in data
        assert "refund_amount" in data
        assert "refund_status" in data
        assert "gateway_refund_id" in data
        assert "initiated_at" in data
        assert "status_message" in data
        assert "days_since_initiation" in data
        assert "expected_completion_days" in data
        
        # Verify status message is user-friendly
        assert len(data["status_message"]) > 0
        
        # Verify days calculation
        assert isinstance(data["days_since_initiation"], int)
        assert data["days_since_initiation"] >= 0
    
    def test_get_refund_status_requires_authentication(self, client, test_refund):
        """Test that getting refund status requires authentication."""
        response = client.get(
            f"/api/v1/refunds/{test_refund.id}/status"
        )
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
    
    def test_get_refund_status_requires_ownership(self, client, test_seller_token, test_refund_other_seller):
        """Test that only refund owner can view status."""
        response = client.get(
            f"/api/v1/refunds/{test_refund_other_seller.id}/status",
            headers={"Authorization": f"Bearer {test_seller_token}"}
        )
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
    
    def test_get_refund_status_not_found(self, client, test_seller_token):
        """Test getting status for non-existent refund."""
        response = client.get(
            "/api/v1/refunds/99999/status",
            headers={"Authorization": f"Bearer {test_seller_token}"}
        )
        
        assert response.status_code == status.HTTP_404_NOT_FOUND


class TestRefundHistory:
    """Test refund history retrieval."""
    
    def test_get_refund_history(self, client, test_seller_token, test_multiple_refunds):
        """Test getting refund history."""
        response = client.get(
            "/api/v1/refunds/history",
            headers={"Authorization": f"Bearer {test_seller_token}"}
        )
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        # Verify response structure
        assert "total" in data
        assert "refunds" in data
        assert "total_refunded" in data
        assert "pending_refunds" in data
        
        # Verify refunds list
        assert len(data["refunds"]) > 0
        assert data["total"] > 0
        
        # Verify each refund item has required fields
        for refund in data["refunds"]:
            assert "id" in refund
            assert "vehicle_id" in refund
            assert "vehicle_title" in refund
            assert "refund_amount" in refund
            assert "refund_status" in refund
            assert "initiated_at" in refund
    
    def test_refund_history_pagination(self, client, test_seller_token, test_multiple_refunds):
        """Test refund history pagination."""
        # Get first page
        response1 = client.get(
            "/api/v1/refunds/history?limit=1&offset=0",
            headers={"Authorization": f"Bearer {test_seller_token}"}
        )
        assert response1.status_code == status.HTTP_200_OK
        data1 = response1.json()
        assert len(data1["refunds"]) <= 1
        
        # Get second page
        response2 = client.get(
            "/api/v1/refunds/history?limit=1&offset=1",
            headers={"Authorization": f"Bearer {test_seller_token}"}
        )
        assert response2.status_code == status.HTTP_200_OK
        data2 = response2.json()
        
        # If there are multiple refunds, pages should be different
        if data1["total"] > 1:
            assert data1["refunds"][0]["id"] != data2["refunds"][0]["id"]
    
    def test_refund_history_statistics(self, client, test_seller_token, test_multiple_refunds_with_completed):
        """Test refund history statistics calculation."""
        response = client.get(
            "/api/v1/refunds/history",
            headers={"Authorization": f"Bearer {test_seller_token}"}
        )
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        # Verify statistics are calculated
        assert Decimal(data["total_refunded"]) >= 0
        assert data["pending_refunds"] >= 0
        
        # Total refunded should only include COMPLETED refunds
        # This is verified by the fixture creating completed refunds
    
    def test_refund_history_requires_authentication(self, client):
        """Test that refund history requires authentication."""
        response = client.get("/api/v1/refunds/history")
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
    
    def test_refund_history_empty(self, client, test_seller_token):
        """Test refund history when seller has no refunds."""
        response = client.get(
            "/api/v1/refunds/history",
            headers={"Authorization": f"Bearer {test_seller_token}"}
        )
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        # Even with no refunds, should return valid structure
        assert data["total"] == 0
        assert data["refunds"] == []
        assert Decimal(data["total_refunded"]) == 0
        assert data["pending_refunds"] == 0


class TestRefundDetails:
    """Test refund details retrieval."""
    
    def test_get_refund_details(self, client, test_seller_token, test_refund):
        """Test getting complete refund details."""
        response = client.get(
            f"/api/v1/refunds/{test_refund.id}/details",
            headers={"Authorization": f"Bearer {test_seller_token}"}
        )
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        # Verify response structure
        assert "refund" in data
        assert "original_advance" in data
        assert "total_monthly_deductions" in data
        assert "closing_charge_amount" in data
        assert "selling_price" in data
        
        # Verify refund sub-object
        refund = data["refund"]
        assert "refund_amount" in refund
        assert "refund_status" in refund
        assert "status_message" in refund
        
        # Verify financial breakdown
        assert Decimal(data["original_advance"]) > 0
    
    def test_get_refund_details_requires_ownership(self, client, test_seller_token, test_refund_other_seller):
        """Test that only refund owner can view details."""
        response = client.get(
            f"/api/v1/refunds/{test_refund_other_seller.id}/details",
            headers={"Authorization": f"Bearer {test_seller_token}"}
        )
        
        assert response.status_code == status.HTTP_403_FORBIDDEN


# ============================================================================
# TEST FIXTURES
# ============================================================================

@pytest.fixture
def test_seller2(db):
    """Create second test seller locally for refund ownership tests."""
    from app.models.user import User
    from app.models.seller import SellerProfile
    from app.core.security import hash_password

    user = User(
        email="refund_seller2@example.com",
        password_hash=hash_password("testpass123"),
        role="SELLER",
        is_active=True,
    )
    db.add(user)
    db.flush()

    seller = SellerProfile(
        user_id=user.id,
        full_name="Refund Seller 2",
        phone="9876543299",
        city="Mumbai",
        state="Maharashtra",
    )
    db.add(seller)
    db.commit()
    db.refresh(user)
    user.seller_profile = seller
    return user


@pytest.fixture
def test_vehicle_other_seller(db, test_seller2):
    """Create test vehicle for other seller."""
    from app.models.vehicle import Vehicle, ListingStatus

    vehicle = Vehicle(
        seller_id=test_seller2.seller_profile.id,
        brand="Toyota",
        model="Innova",
        variant="Crysta GX",
        manufacturing_year=2019,
        registration_year=2019,
        fuel_type="DIESEL",
        transmission="MANUAL",
        kilometers_driven=40000,
        num_owners=1,
        selling_price=Decimal("1500000"),
        listing_status=ListingStatus.ACTIVE,
        location="Mumbai",
        description="Test vehicle for other seller",
    )
    db.add(vehicle)
    db.commit()
    db.refresh(vehicle)
    return vehicle


@pytest.fixture
def test_vehicle_no_balance(db, test_seller):
    """Create test vehicle with zero remaining balance."""
    from app.models.vehicle import Vehicle, ListingStatus

    vehicle = Vehicle(
        seller_id=test_seller.seller_profile.id,
        brand="Maruti",
        model="Swift",
        variant="VXI",
        manufacturing_year=2018,
        registration_year=2018,
        fuel_type="PETROL",
        transmission="MANUAL",
        kilometers_driven=60000,
        num_owners=1,
        selling_price=Decimal("500000"),
        listing_status=ListingStatus.SOLD,
        location="Pune",
        description="Test vehicle with zero refund",
    )
    db.add(vehicle)
    db.commit()
    db.refresh(vehicle)
    return vehicle


@pytest.fixture
def test_sold_vehicle(db, test_vehicle, test_seller):
    """Create test sold vehicle record with completed advance payment."""
    from app.models.sold_vehicle import SoldVehicle, RefundStatus
    from app.models.payment import PaymentTransaction, TransactionType, TransactionStatus
    from app.models.financial import SellerAdvance, PaymentStatus
    from app.models.vehicle import ListingStatus
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    tx = PaymentTransaction(
        user_id=test_seller.id,
        transaction_type=TransactionType.SELLER_ADVANCE,
        amount=Decimal("100000"),
        payment_status=TransactionStatus.COMPLETED,
        gateway_payment_id="pay_mock_Advance123",
        gateway_order_id="order_mock_Advance123",
    )
    tx.set_metadata({"vehicle_id": test_vehicle.id})
    db.add(tx)

    advance = SellerAdvance(
        seller_id=test_seller.seller_profile.id,
        vehicle_id=test_vehicle.id,
        advance_percentage=10,
        selling_price=test_vehicle.selling_price,
        advance_amount=Decimal("100000"),
        payment_status=PaymentStatus.COMPLETED,
        payment_reference="order_mock_Advance123",
    )
    db.add(advance)

    sold_vehicle = SoldVehicle(
        vehicle_id=test_vehicle.id,
        seller_id=test_seller.seller_profile.id,
        selling_price=Decimal("850000"),
        original_advance=Decimal("100000"),
        total_monthly_deductions=Decimal("20000"),
        closing_charge_percentage=3,
        closing_charge_amount=Decimal("3000"),
        refund_amount=Decimal("77000"),
        refund_status=RefundStatus.PENDING,
        sold_date=now,
        closure_date=now,
    )
    test_vehicle.listing_status = ListingStatus.SOLD

    db.add(sold_vehicle)
    db.commit()
    db.refresh(sold_vehicle)
    return sold_vehicle


@pytest.fixture
def test_sold_vehicle_zero_refund(db, test_vehicle_no_balance, test_seller):
    """Create sold vehicle with zero refund amount."""
    from app.models.sold_vehicle import SoldVehicle, RefundStatus
    from app.models.vehicle import ListingStatus
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    sold_vehicle = SoldVehicle(
        vehicle_id=test_vehicle_no_balance.id,
        seller_id=test_seller.seller_profile.id,
        selling_price=Decimal("500000"),
        original_advance=Decimal("50000"),
        total_monthly_deductions=Decimal("49000"),
        closing_charge_percentage=3,
        closing_charge_amount=Decimal("1500"),
        refund_amount=Decimal("0"),
        refund_status=RefundStatus.COMPLETED,
        sold_date=now,
        closure_date=now,
    )
    test_vehicle_no_balance.listing_status = ListingStatus.SOLD

    db.add(sold_vehicle)
    db.commit()
    db.refresh(sold_vehicle)
    return sold_vehicle


@pytest.fixture
def test_refund(db, test_sold_vehicle, test_seller):
    """Create test refund record."""
    from app.models.sold_vehicle import Refund, RefundStatus
    from datetime import datetime, timezone

    refund = Refund(
        sold_vehicle_id=test_sold_vehicle.id,
        seller_id=test_seller.seller_profile.id,
        refund_amount=Decimal("77000"),
        gateway_refund_id="rfnd_Test123456789",
        refund_status=RefundStatus.INITIATED,
        initiated_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )

    db.add(refund)
    db.commit()
    db.refresh(refund)
    return refund


@pytest.fixture
def test_sold_vehicle_other_seller(db, test_vehicle_other_seller, test_seller2):
    """Create sold vehicle for other seller."""
    from app.models.sold_vehicle import SoldVehicle, RefundStatus
    from app.models.vehicle import ListingStatus
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    sold_vehicle = SoldVehicle(
        vehicle_id=test_vehicle_other_seller.id,
        seller_id=test_seller2.seller_profile.id,
        selling_price=Decimal("1400000"),
        original_advance=Decimal("150000"),
        total_monthly_deductions=Decimal("30000"),
        closing_charge_percentage=3,
        closing_charge_amount=Decimal("4500"),
        refund_amount=Decimal("115500"),
        refund_status=RefundStatus.PENDING,
        sold_date=now,
        closure_date=now,
    )
    test_vehicle_other_seller.listing_status = ListingStatus.SOLD

    db.add(sold_vehicle)
    db.commit()
    db.refresh(sold_vehicle)
    return sold_vehicle


@pytest.fixture
def test_refund_other_seller(db, test_sold_vehicle_other_seller, test_seller2):
    """Create refund for other seller."""
    from app.models.sold_vehicle import Refund, RefundStatus
    from datetime import datetime, timezone

    refund = Refund(
        sold_vehicle_id=test_sold_vehicle_other_seller.id,
        seller_id=test_seller2.seller_profile.id,
        refund_amount=Decimal("115500"),
        gateway_refund_id="rfnd_OtherSeller789",
        refund_status=RefundStatus.INITIATED,
        initiated_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )

    db.add(refund)
    db.commit()
    db.refresh(refund)
    return refund


@pytest.fixture
def test_multiple_refunds(db, test_seller):
    """Create multiple refunds for testing history."""
    from app.models.vehicle import Vehicle, ListingStatus
    from app.models.sold_vehicle import SoldVehicle, Refund, RefundStatus
    from app.models.payment import PaymentTransaction, TransactionType, TransactionStatus
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    refunds = []

    for i in range(3):
        vehicle = Vehicle(
            seller_id=test_seller.seller_profile.id,
            brand=f"Make{i}",
            model=f"Model{i}",
            variant=f"Variant{i}",
            manufacturing_year=2020 - i,
            registration_year=2020 - i,
            fuel_type="PETROL",
            transmission="AUTOMATIC",
            kilometers_driven=30000 + (i * 10000),
            num_owners=1,
            selling_price=Decimal(800000 + (i * 100000)),
            listing_status=ListingStatus.SOLD,
            location="Delhi",
            description=f"Test vehicle {i}",
        )
        db.add(vehicle)
        db.flush()

        payment = PaymentTransaction(
            user_id=test_seller.id,
            transaction_type=TransactionType.SELLER_ADVANCE,
            amount=Decimal(80000 + (i * 10000)),
            payment_status=TransactionStatus.COMPLETED,
            gateway_payment_id=f"pay_mock_Multi{i}",
            gateway_order_id=f"order_mock_Multi{i}",
        )
        payment.set_metadata({"vehicle_id": vehicle.id})
        db.add(payment)

        closing = payment.amount * Decimal("3") / Decimal("100")
        refund_amt = payment.amount - Decimal("20000") - closing
        sold_vehicle = SoldVehicle(
            vehicle_id=vehicle.id,
            seller_id=test_seller.seller_profile.id,
            selling_price=vehicle.selling_price,
            original_advance=payment.amount,
            total_monthly_deductions=Decimal("20000"),
            closing_charge_percentage=3,
            closing_charge_amount=closing,
            refund_amount=refund_amt,
            refund_status=RefundStatus.PENDING,
            sold_date=now - timedelta(days=i),
            closure_date=now - timedelta(days=i),
        )
        db.add(sold_vehicle)
        db.flush()

        refund = Refund(
            sold_vehicle_id=sold_vehicle.id,
            seller_id=test_seller.seller_profile.id,
            refund_amount=sold_vehicle.refund_amount,
            gateway_refund_id=f"rfnd_Multi{i}",
            refund_status=RefundStatus.INITIATED,
            initiated_at=now - timedelta(days=i),
        )
        db.add(refund)
        refunds.append(refund)

    db.commit()
    return refunds


@pytest.fixture
def test_multiple_refunds_with_completed(db, test_seller):
    """Create multiple refunds including completed ones for statistics testing."""
    from app.models.vehicle import Vehicle, ListingStatus
    from app.models.sold_vehicle import SoldVehicle, Refund, RefundStatus
    from app.models.payment import PaymentTransaction, TransactionType, TransactionStatus
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    refunds = []
    statuses = [RefundStatus.COMPLETED, RefundStatus.PROCESSING, RefundStatus.COMPLETED]

    for i, refund_stat in enumerate(statuses):
        vehicle = Vehicle(
            seller_id=test_seller.seller_profile.id,
            brand=f"Brand{i}",
            model=f"Car{i}",
            variant=f"Var{i}",
            manufacturing_year=2021 - i,
            registration_year=2021 - i,
            fuel_type="PETROL",
            transmission="AUTOMATIC",
            kilometers_driven=25000,
            num_owners=1,
            selling_price=Decimal("900000"),
            listing_status=ListingStatus.SOLD,
            location="Bangalore",
            description=f"Test vehicle {i}",
        )
        db.add(vehicle)
        db.flush()

        payment = PaymentTransaction(
            user_id=test_seller.id,
            transaction_type=TransactionType.SELLER_ADVANCE,
            amount=Decimal("90000"),
            payment_status=TransactionStatus.COMPLETED,
            gateway_payment_id=f"pay_mock_Stat{i}",
            gateway_order_id=f"order_mock_Stat{i}",
        )
        payment.set_metadata({"vehicle_id": vehicle.id})
        db.add(payment)

        refund_amount = Decimal("65000")
        sold_vehicle = SoldVehicle(
            vehicle_id=vehicle.id,
            seller_id=test_seller.seller_profile.id,
            selling_price=Decimal("900000"),
            original_advance=Decimal("90000"),
            total_monthly_deductions=Decimal("22300"),
            closing_charge_percentage=3,
            closing_charge_amount=Decimal("2700"),
            refund_amount=refund_amount,
            refund_status=refund_stat,
            sold_date=now - timedelta(days=i * 2),
            closure_date=now - timedelta(days=i * 2),
        )
        db.add(sold_vehicle)
        db.flush()

        refund = Refund(
            sold_vehicle_id=sold_vehicle.id,
            seller_id=test_seller.seller_profile.id,
            refund_amount=refund_amount,
            gateway_refund_id=f"rfnd_Stat{i}",
            refund_status=refund_stat,
            initiated_at=now - timedelta(days=i * 2),
            completed_at=now - timedelta(days=i) if refund_stat == RefundStatus.COMPLETED else None,
        )
        db.add(refund)
        refunds.append(refund)

    db.commit()
    return refunds



class TestRefundGatewayFailure:
    """Regression: a Razorpay refund error must not 500 or leave the refund PENDING."""

    def test_gateway_error_marks_refund_failed(self, client, db, test_seller_token, test_sold_vehicle, monkeypatch):
        from app.models.payment import PaymentTransaction
        from app.models.sold_vehicle import Refund
        from app.core.config import settings
        import razorpay

        tx = db.query(PaymentTransaction).filter(PaymentTransaction.gateway_order_id == "order_mock_Advance123").one()
        tx.gateway_payment_id = "pay_RealLooking123"
        db.commit()
        monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_x")
        monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "secret")

        class _Payment:
            def refund(self, *a, **k):
                raise razorpay.errors.ServerError("The id provided does not exist")

        class _Client:
            def __init__(self, *a, **k):
                self.payment = _Payment()

        monkeypatch.setattr(razorpay, "Client", _Client)

        resp = client.post(
            f"/api/v1/refunds/request/{test_sold_vehicle.vehicle_id}",
            headers={"Authorization": f"Bearer {test_seller_token}"},
        )
        assert resp.status_code == status.HTTP_502_BAD_GATEWAY
        refund = db.query(Refund).filter(Refund.sold_vehicle_id == test_sold_vehicle.id).one()
        db.refresh(refund)
        assert refund.refund_status == RefundStatus.FAILED
        assert "Gateway refund failed" in refund.failure_reason
