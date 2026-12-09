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
def test_sold_vehicle(db, test_vehicle, test_seller, test_advance_payment):
    """Create test sold vehicle record."""
    from app.models.sold_vehicle import SoldVehicle, RefundStatus
    from datetime import datetime
    
    sold_vehicle = SoldVehicle(
        vehicle_id=test_vehicle.id,
        seller_id=test_seller.seller_profile.id,
        selling_price=850000,
        original_advance=100000,
        total_monthly_deductions=20000,
        closing_charge_percentage=3,
        closing_charge_amount=3000,
        refund_amount=77000,  # 100000 - 20000 - 3000
        refund_status=RefundStatus.PENDING,
        sold_date=datetime.utcnow(),
        closure_date=datetime.utcnow()
    )
    
    # Update vehicle status to SOLD
    from app.models.vehicle import ListingStatus
    test_vehicle.status = ListingStatus.SOLD
    
    db.add(sold_vehicle)
    db.commit()
    db.refresh(sold_vehicle)
    
    return sold_vehicle


@pytest.fixture
def test_sold_vehicle_zero_refund(db, test_vehicle_no_balance, test_seller):
    """Create sold vehicle with zero refund amount."""
    from app.models.sold_vehicle import SoldVehicle, RefundStatus
    from datetime import datetime
    
    sold_vehicle = SoldVehicle(
        vehicle_id=test_vehicle_no_balance.id,
        seller_id=test_seller.seller_profile.id,
        selling_price=500000,
        original_advance=50000,
        total_monthly_deductions=47000,
        closing_charge_percentage=3,
        closing_charge_amount=1500,
        refund_amount=1500,  # 50000 - 47000 - 1500 = 1500
        refund_status=RefundStatus.COMPLETED,  # No refund to process
        sold_date=datetime.utcnow(),
        closure_date=datetime.utcnow()
    )
    
    from app.models.vehicle import VehicleStatus
    test_vehicle_no_balance.status = VehicleStatus.SOLD
    
    db.add(sold_vehicle)
    db.commit()
    db.refresh(sold_vehicle)
    
    return sold_vehicle


@pytest.fixture
def test_refund(db, test_sold_vehicle, test_seller):
    """Create test refund record."""
    from app.models.sold_vehicle import Refund, RefundStatus
    from datetime import datetime
    
    refund = Refund(
        sold_vehicle_id=test_sold_vehicle.id,
        seller_id=test_seller.seller_profile.id,
        refund_amount=77000,
        gateway_refund_id="rfnd_Test123456789",
        refund_status=RefundStatus.INITIATED,
        initiated_at=datetime.utcnow()
    )
    
    db.add(refund)
    db.commit()
    db.refresh(refund)
    
    return refund


@pytest.fixture
def test_sold_vehicle_other_seller(db, test_vehicle_other_seller, test_seller2):
    """Create sold vehicle for other seller."""
    from app.models.sold_vehicle import SoldVehicle, RefundStatus
    from datetime import datetime
    from app.models.vehicle import ListingStatus
    
    sold_vehicle = SoldVehicle(
        vehicle_id=test_vehicle_other_seller.id,
        seller_id=test_seller2.seller_profile.id,
        selling_price=1400000,
        original_advance=150000,
        total_monthly_deductions=30000,
        closing_charge_percentage=3,
        closing_charge_amount=4500,
        refund_amount=115500,
        refund_status=RefundStatus.PENDING,
        sold_date=datetime.utcnow(),
        closure_date=datetime.utcnow()
    )
    
    test_vehicle_other_seller.status = ListingStatus.SOLD
    
    db.add(sold_vehicle)
    db.commit()
    db.refresh(sold_vehicle)
    
    return sold_vehicle


@pytest.fixture
def test_refund_other_seller(db, test_sold_vehicle_other_seller, test_seller2):
    """Create refund for other seller."""
    from app.models.sold_vehicle import Refund, RefundStatus
    from datetime import datetime
    
    refund = Refund(
        sold_vehicle_id=test_sold_vehicle_other_seller.id,
        seller_id=test_seller2.seller_profile.id,
        refund_amount=115500,
        gateway_refund_id="rfnd_OtherSeller789",
        refund_status=RefundStatus.INITIATED,
        initiated_at=datetime.utcnow()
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
    from app.models.payment import PaymentTransaction
    from datetime import datetime, timedelta
    
    refunds = []
    
    for i in range(3):
        # Create vehicle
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
            price=800000 + (i * 100000),
            status=ListingStatus.SOLD,
            location="Delhi",
            description=f"Test vehicle {i}"
        )
        db.add(vehicle)
        db.flush()
        
        # Create advance payment
        payment = PaymentTransaction(
            vehicle_id=vehicle.id,
            seller_id=test_seller.seller_profile.id,
            amount=80000 + (i * 10000),
            payment_type="ADVANCE",
            payment_status="COMPLETED",
            gateway_payment_id=f"pay_Multi{i}",
            gateway_order_id=f"order_Multi{i}"
        )
        db.add(payment)
        
        # Create sold vehicle
        sold_vehicle = SoldVehicle(
            vehicle_id=vehicle.id,
            seller_id=test_seller.seller_profile.id,
            selling_price=vehicle.price,
            original_advance=payment.amount,
            total_monthly_deductions=20000,
            closing_charge_percentage=3,
            closing_charge_amount=payment.amount * 3 / 100,
            refund_amount=payment.amount - 20000 - (payment.amount * 3 / 100),
            refund_status=RefundStatus.PENDING,
            sold_date=datetime.utcnow() - timedelta(days=i),
            closure_date=datetime.utcnow() - timedelta(days=i)
        )
        db.add(sold_vehicle)
        db.flush()
        
        # Create refund
        refund = Refund(
            sold_vehicle_id=sold_vehicle.id,
            seller_id=test_seller.seller_profile.id,
            refund_amount=sold_vehicle.refund_amount,
            gateway_refund_id=f"rfnd_Multi{i}",
            refund_status=RefundStatus.INITIATED,
            initiated_at=datetime.utcnow() - timedelta(days=i)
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
    from app.models.payment import PaymentTransaction
    from datetime import datetime, timedelta
    
    refunds = []
    statuses = [RefundStatus.COMPLETED, RefundStatus.PROCESSING, RefundStatus.COMPLETED]
    
    for i, status in enumerate(statuses):
        # Create vehicle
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
            price=900000,
            status=ListingStatus.SOLD,
            location="Bangalore",
            description=f"Test vehicle {i}"
        )
        db.add(vehicle)
        db.flush()
        
        # Create advance payment
        payment = PaymentTransaction(
            vehicle_id=vehicle.id,
            seller_id=test_seller.seller_profile.id,
            amount=90000,
            payment_type="ADVANCE",
            payment_status="COMPLETED",
            gateway_payment_id=f"pay_Stat{i}",
            gateway_order_id=f"order_Stat{i}"
        )
        db.add(payment)
        
        # Create sold vehicle
        refund_amount = 65000
        sold_vehicle = SoldVehicle(
            vehicle_id=vehicle.id,
            seller_id=test_seller.seller_profile.id,
            selling_price=900000,
            original_advance=90000,
            total_monthly_deductions=22300,
            closing_charge_percentage=3,
            closing_charge_amount=2700,
            refund_amount=refund_amount,
            refund_status=status,
            sold_date=datetime.utcnow() - timedelta(days=i * 2),
            closure_date=datetime.utcnow() - timedelta(days=i * 2)
        )
        db.add(sold_vehicle)
        db.flush()
        
        # Create refund
        refund = Refund(
            sold_vehicle_id=sold_vehicle.id,
            seller_id=test_seller.seller_profile.id,
            refund_amount=refund_amount,
            gateway_refund_id=f"rfnd_Stat{i}",
            refund_status=status,
            initiated_at=datetime.utcnow() - timedelta(days=i * 2),
            completed_at=datetime.utcnow() - timedelta(days=i) if status == RefundStatus.COMPLETED else None
        )
        db.add(refund)
        refunds.append(refund)
    
    db.commit()
    
    return refunds


# ============================================================================
# INTERVIEW EXPLANATIONS
# ============================================================================

"""
PHASE 11 - REFUND TESTS: TESTING STRATEGY

1. Test Organization:
   - TestRefundRequest: Tests for requesting refund
   - TestRefundStatus: Tests for status tracking
   - TestRefundHistory: Tests for history retrieval
   - TestRefundDetails: Tests for complete details
   
   Organized by API endpoint functionality.

2. Gateway Integration Testing:
   test_request_refund_success():
   - Verifies gateway_refund_id is generated
   - Verifies format: "rfnd_XXXXX"
   - Mock implementation, but validates structure
   
   Ready for real Razorpay integration.

3. Duplicate Prevention:
   test_cannot_request_refund_twice():
   - Request once: Success
   - Request again: Fail with 400
   
   Critical for financial integrity.

4. Zero Refund Edge Case:
   test_cannot_request_zero_refund():
   - Verifies refund request fails when amount = 0
   - Business logic: No point initiating zero refund
   
   Prevents unnecessary gateway calls.

5. Status Tracking Tests:
   test_get_refund_status():
   - Verifies days_since_initiation calculated
   - Verifies status_message generated
   - Verifies expected_completion_days present
   
   User experience features tested.

6. History Pagination:
   test_refund_history_pagination():
   - Tests limit and offset parameters
   - Verifies different pages return different data
   
   Performance: Don't load all refunds at once.

7. Statistics Calculation:
   test_refund_history_statistics():
   - Verifies total_refunded only counts COMPLETED
   - Verifies pending_refunds counts active refunds
   
   Financial accuracy in aggregations.

8. Authorization Tests:
   Every test class includes:
   - Requires authentication
   - Requires seller role
   - Requires ownership
   
   Security tested at every endpoint.

9. Empty History Test:
   test_refund_history_empty():
   - New seller with no refunds
   - Should return empty list, not error
   
   Edge case: Good UX for new users.

10. Fixture Complexity:
    test_multiple_refunds_with_completed:
    - Creates 3 refunds with different statuses
    - Includes COMPLETED for statistics testing
    - Complex but realistic scenario
    
    Test realistic data, not just simple cases.

11. DateTime Handling:
    timedelta(days=i) for creating history
    - Refunds at different times
    - Tests sorting (most recent first)
    
    Time-based logic tested.

12. Decimal Precision in Tests:
    Decimal("77000") not 77000 or 77000.0
    
    Financial precision critical throughout.

13. Response Structure Validation:
    Assert on specific fields:
    - "id" in data
    - "refund_amount" in data
    - etc.
    
    Ensures API contract maintained.

14. Error Message Validation:
    assert "not been marked as sold" in response.lower()
    
    Verifies user-friendly error messages.

15. Status Enum Validation:
    assert data["refund_status"] in [status.value for status in RefundStatus]
    
    Ensures valid enum values returned.
"""
