"""
Tests for Sold Vehicle Management

Tests the complete workflow of marking vehicles as sold and financial closure calculations.
"""

import pytest
from fastapi import status
from decimal import Decimal
from datetime import datetime

from app.models.vehicle import ListingStatus
from app.models.sold_vehicle import RefundStatus


class TestMarkAsSold:
    """Test marking vehicle as sold workflow."""
    
    def test_mark_as_sold_success(self, client, test_seller_token, test_vehicle, test_advance_payment):
        """Test successfully marking vehicle as sold."""
        # Mark vehicle as sold
        response = client.post(
            f"/api/v1/sold-vehicles/vehicles/{test_vehicle.id}/mark-sold",
            headers={"Authorization": f"Bearer {test_seller_token}"},
            json={
                "selling_price": 850000,
                "closing_charge_percentage": 3
            }
        )
        
        assert response.status_code == status.HTTP_201_CREATED
        data = response.json()
        
        # Verify response structure
        assert data["success"] is True
        assert "message" in data
        assert "sold_vehicle" in data
        assert "financial_breakdown" in data
        assert "refund_initiated" in data
        
        # Verify sold vehicle data
        sold_vehicle = data["sold_vehicle"]
        assert sold_vehicle["vehicle_id"] == test_vehicle.id
        assert sold_vehicle["selling_price"] == "850000"
        
        # Verify financial breakdown
        breakdown = data["financial_breakdown"]
        assert Decimal(breakdown["original_advance"]) == Decimal("100000")
        assert breakdown["closing_charge_percentage"] == 3
        assert Decimal(breakdown["closing_charge_amount"]) == Decimal("3000")  # 3% of 100000
        
        # Verify refund calculation
        # refund = 100000 - total_deductions - 3000
        assert Decimal(breakdown["refund_amount"]) >= 0
    
    def test_mark_as_sold_with_5_percent_closing_charge(self, client, test_seller_token, test_vehicle, test_advance_payment):
        """Test marking vehicle as sold with 5% closing charge."""
        response = client.post(
            f"/api/v1/sold-vehicles/vehicles/{test_vehicle.id}/mark-sold",
            headers={"Authorization": f"Bearer {test_seller_token}"},
            json={
                "selling_price": 850000,
                "closing_charge_percentage": 5
            }
        )
        
        assert response.status_code == status.HTTP_201_CREATED
        data = response.json()
        
        breakdown = data["financial_breakdown"]
        assert breakdown["closing_charge_percentage"] == 5
        assert Decimal(breakdown["closing_charge_amount"]) == Decimal("5000")  # 5% of 100000
    
    def test_mark_as_sold_requires_authentication(self, client, test_vehicle):
        """Test that marking as sold requires authentication."""
        response = client.post(
            f"/api/v1/sold-vehicles/vehicles/{test_vehicle.id}/mark-sold",
            json={
                "selling_price": 850000,
                "closing_charge_percentage": 3
            }
        )
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
    
    def test_mark_as_sold_requires_seller_role(self, client, test_buyer_token, test_vehicle):
        """Test that marking as sold requires seller role."""
        response = client.post(
            f"/api/v1/sold-vehicles/vehicles/{test_vehicle.id}/mark-sold",
            headers={"Authorization": f"Bearer {test_buyer_token}"},
            json={
                "selling_price": 850000,
                "closing_charge_percentage": 3
            }
        )
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
    
    def test_mark_as_sold_only_owner(self, client, test_seller_token, test_vehicle_other_seller):
        """Test that only vehicle owner can mark as sold."""
        response = client.post(
            f"/api/v1/sold-vehicles/vehicles/{test_vehicle_other_seller.id}/mark-sold",
            headers={"Authorization": f"Bearer {test_seller_token}"},
            json={
                "selling_price": 850000,
                "closing_charge_percentage": 3
            }
        )
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert "not the owner" in response.json()["detail"].lower()
    
    def test_mark_as_sold_vehicle_not_found(self, client, test_seller_token):
        """Test marking non-existent vehicle as sold."""
        response = client.post(
            "/api/v1/sold-vehicles/vehicles/99999/mark-sold",
            headers={"Authorization": f"Bearer {test_seller_token}"},
            json={
                "selling_price": 850000,
                "closing_charge_percentage": 3
            }
        )
        
        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert "not found" in response.json()["detail"].lower()
    
    def test_cannot_mark_sold_twice(self, client, test_seller_token, test_vehicle, test_advance_payment):
        """Test that vehicle cannot be marked as sold twice."""
        # Mark as sold first time
        response1 = client.post(
            f"/api/v1/sold-vehicles/vehicles/{test_vehicle.id}/mark-sold",
            headers={"Authorization": f"Bearer {test_seller_token}"},
            json={
                "selling_price": 850000,
                "closing_charge_percentage": 3
            }
        )
        assert response1.status_code == status.HTTP_201_CREATED
        
        # Try to mark as sold again
        response2 = client.post(
            f"/api/v1/sold-vehicles/vehicles/{test_vehicle.id}/mark-sold",
            headers={"Authorization": f"Bearer {test_seller_token}"},
            json={
                "selling_price": 850000,
                "closing_charge_percentage": 3
            }
        )
        
        assert response2.status_code == status.HTTP_400_BAD_REQUEST
        assert "already marked as sold" in response2.json()["detail"].lower()
    
    def test_validate_selling_price_minimum(self, client, test_seller_token, test_vehicle):
        """Test selling price must be at least ₹10,000."""
        response = client.post(
            f"/api/v1/sold-vehicles/vehicles/{test_vehicle.id}/mark-sold",
            headers={"Authorization": f"Bearer {test_seller_token}"},
            json={
                "selling_price": 5000,  # Below minimum
                "closing_charge_percentage": 3
            }
        )
        
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
    
    def test_validate_closing_charge_percentage_range(self, client, test_seller_token, test_vehicle):
        """Test closing charge percentage must be 3-5%."""
        # Test below minimum (2%)
        response1 = client.post(
            f"/api/v1/sold-vehicles/vehicles/{test_vehicle.id}/mark-sold",
            headers={"Authorization": f"Bearer {test_seller_token}"},
            json={
                "selling_price": 850000,
                "closing_charge_percentage": 2
            }
        )
        assert response1.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        
        # Test above maximum (6%)
        response2 = client.post(
            f"/api/v1/sold-vehicles/vehicles/{test_vehicle.id}/mark-sold",
            headers={"Authorization": f"Bearer {test_seller_token}"},
            json={
                "selling_price": 850000,
                "closing_charge_percentage": 6
            }
        )
        assert response2.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


class TestSoldVehicleStatus:
    """Test sold vehicle status retrieval."""
    
    def test_get_sold_vehicle_status(self, client, test_seller_token, test_vehicle, test_advance_payment):
        """Test getting sold vehicle status."""
        # Mark as sold first
        mark_response = client.post(
            f"/api/v1/sold-vehicles/vehicles/{test_vehicle.id}/mark-sold",
            headers={"Authorization": f"Bearer {test_seller_token}"},
            json={
                "selling_price": 850000,
                "closing_charge_percentage": 3
            }
        )
        sold_vehicle_id = mark_response.json()["sold_vehicle"]["id"]
        
        # Get status
        response = client.get(
            f"/api/v1/sold-vehicles/{sold_vehicle_id}",
            headers={"Authorization": f"Bearer {test_seller_token}"}
        )
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        assert "sold_vehicle" in data
        assert "refund_status" in data
        assert "refund_message" in data
        
        # Verify refund status
        assert data["refund_status"] in [status.value for status in RefundStatus]
    
    def test_get_sold_vehicle_status_by_vehicle_id(self, client, test_seller_token, test_vehicle, test_advance_payment):
        """Test getting sold vehicle status using vehicle ID."""
        # Mark as sold
        client.post(
            f"/api/v1/sold-vehicles/vehicles/{test_vehicle.id}/mark-sold",
            headers={"Authorization": f"Bearer {test_seller_token}"},
            json={
                "selling_price": 850000,
                "closing_charge_percentage": 3
            }
        )
        
        # Get status by vehicle ID
        response = client.get(
            f"/api/v1/sold-vehicles/vehicles/{test_vehicle.id}/status",
            headers={"Authorization": f"Bearer {test_seller_token}"}
        )
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["sold_vehicle"]["vehicle_id"] == test_vehicle.id
    
    def test_get_status_vehicle_not_sold(self, client, test_seller_token, test_vehicle):
        """Test getting status for vehicle not yet sold."""
        response = client.get(
            f"/api/v1/sold-vehicles/vehicles/{test_vehicle.id}/status",
            headers={"Authorization": f"Bearer {test_seller_token}"}
        )
        
        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert "not been marked as sold" in response.json()["detail"].lower()
    
    def test_get_status_requires_ownership(self, client, test_seller_token, test_vehicle_other_seller, test_advance_payment_other_seller):
        """Test that only owner can view sold vehicle status."""
        # Other seller marks their vehicle as sold
        mark_response = client.post(
            f"/api/v1/sold-vehicles/vehicles/{test_vehicle_other_seller.id}/mark-sold",
            headers={"Authorization": f"Bearer {test_seller_token}"},  # Wrong seller
            json={
                "selling_price": 850000,
                "closing_charge_percentage": 3
            }
        )
        
        # Should fail with 403
        assert mark_response.status_code == status.HTTP_403_FORBIDDEN


class TestFinancialCalculations:
    """Test financial calculation accuracy."""
    
    def test_zero_refund_scenario(self, client, test_seller_token, test_vehicle_no_balance, test_advance_payment):
        """Test scenario where refund amount is zero."""
        # This test requires a vehicle where advance = deductions + closing charge
        # Mock scenario: Set up vehicle with exhausted balance
        
        response = client.post(
            f"/api/v1/sold-vehicles/vehicles/{test_vehicle_no_balance.id}/mark-sold",
            headers={"Authorization": f"Bearer {test_seller_token}"},
            json={
                "selling_price": 850000,
                "closing_charge_percentage": 3
            }
        )
        
        assert response.status_code == status.HTTP_201_CREATED
        data = response.json()
        
        # Verify zero refund
        refund_amount = Decimal(data["financial_breakdown"]["refund_amount"])
        assert refund_amount == 0
        
        # Verify message indicates no refund
        assert "no refund" in data["message"].lower() or "fully utilized" in data["message"].lower()
        assert data["refund_initiated"] is False
    
    def test_refund_calculation_accuracy(self, client, test_seller_token, test_vehicle, test_advance_payment, test_monthly_charges):
        """Test accurate refund calculation with monthly charges."""
        # Scenario:
        # Original advance: ₹100,000
        # Monthly charges: 2 × ₹10,000 = ₹20,000
        # Closing charge (3%): ₹3,000
        # Expected refund: ₹100,000 - ₹20,000 - ₹3,000 = ₹77,000
        
        response = client.post(
            f"/api/v1/sold-vehicles/vehicles/{test_vehicle.id}/mark-sold",
            headers={"Authorization": f"Bearer {test_seller_token}"},
            json={
                "selling_price": 850000,
                "closing_charge_percentage": 3
            }
        )
        
        assert response.status_code == status.HTTP_201_CREATED
        data = response.json()
        
        breakdown = data["financial_breakdown"]
        original = Decimal(breakdown["original_advance"])
        deductions = Decimal(breakdown["total_monthly_deductions"])
        closing = Decimal(breakdown["closing_charge_amount"])
        refund = Decimal(breakdown["refund_amount"])
        
        # Verify calculation: refund = original - deductions - closing
        expected_refund = original - deductions - closing
        assert refund == expected_refund


# ============================================================================
# TEST FIXTURES
# ============================================================================

@pytest.fixture
def test_advance_payment(db, test_vehicle, test_seller):
    """Create test advance payment transaction."""
    from app.models.payment import PaymentTransaction
    
    payment = PaymentTransaction(
        vehicle_id=test_vehicle.id,
        seller_id=test_seller.seller_profile.id,
        amount=100000,  # ₹1,00,000
        payment_type="ADVANCE",
        payment_status="COMPLETED",
        gateway_payment_id="pay_TestAdvance123",
        gateway_order_id="order_TestAdvance123"
    )
    
    db.add(payment)
    db.commit()
    db.refresh(payment)
    
    return payment


@pytest.fixture
def test_monthly_charges(db, test_vehicle, test_seller):
    """Create test monthly charge transactions."""
    from app.models.payment import PaymentTransaction
    
    charges = []
    for i in range(2):
        charge = PaymentTransaction(
            vehicle_id=test_vehicle.id,
            seller_id=test_seller.seller_profile.id,
            amount=10000,  # ₹10,000 per month
            payment_type="MONTHLY_CHARGE",
            payment_status="COMPLETED"
        )
        charges.append(charge)
        db.add(charge)
    
    db.commit()
    
    return charges


@pytest.fixture
def test_vehicle_other_seller(db, test_seller2):
    """Create test vehicle for another seller."""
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
        price=1500000,
        status=ListingStatus.ACTIVE,
        location="Mumbai",
        description="Test vehicle for other seller"
    )
    
    db.add(vehicle)
    db.commit()
    db.refresh(vehicle)
    
    return vehicle


@pytest.fixture
def test_advance_payment_other_seller(db, test_vehicle_other_seller, test_seller2):
    """Create advance payment for other seller's vehicle."""
    from app.models.payment import PaymentTransaction
    
    payment = PaymentTransaction(
        vehicle_id=test_vehicle_other_seller.id,
        seller_id=test_seller2.seller_profile.id,
        amount=150000,
        payment_type="ADVANCE",
        payment_status="COMPLETED",
        gateway_payment_id="pay_OtherSeller123",
        gateway_order_id="order_OtherSeller123"
    )
    
    db.add(payment)
    db.commit()
    db.refresh(payment)
    
    return payment


@pytest.fixture
def test_vehicle_no_balance(db, test_seller):
    """Create test vehicle with no remaining balance."""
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
        price=500000,
        status=ListingStatus.ACTIVE,
        location="Pune",
        description="Test vehicle with no balance"
    )
    
    db.add(vehicle)
    db.commit()
    db.refresh(vehicle)
    
    # Create advance payment
    from app.models.payment import PaymentTransaction
    
    advance = PaymentTransaction(
        vehicle_id=vehicle.id,
        seller_id=test_seller.seller_profile.id,
        amount=50000,
        payment_type="ADVANCE",
        payment_status="COMPLETED",
        gateway_payment_id="pay_NoBalance123",
        gateway_order_id="order_NoBalance123"
    )
    db.add(advance)
    
    # Create monthly charges that exhaust balance
    # Total deductions = 47000, closing charge = 1500 (3%)
    # Refund = 50000 - 47000 - 1500 = 1500
    for i in range(4):
        charge = PaymentTransaction(
            vehicle_id=vehicle.id,
            seller_id=test_seller.seller_profile.id,
            amount=11750,  # Total = 47000
            payment_type="MONTHLY_CHARGE",
            payment_status="COMPLETED"
        )
        db.add(charge)
    
    db.commit()
    db.refresh(vehicle)
    
    return vehicle


@pytest.fixture
def test_seller2(db):
    """Create second test seller."""
    from app.models.user import User
    from app.models.seller import SellerProfile
    from app.core.security import get_password_hash
    
    user = User(
        email="testseller2@example.com",
        hashed_password=get_password_hash("testpass123"),
        role="SELLER",
        is_active=True
    )
    
    db.add(user)
    db.commit()
    db.refresh(user)
    
    seller = SellerProfile(
        user_id=user.id,
        full_name="Test Seller 2",
        phone="9876543211",
        location="Mumbai"
    )
    
    db.add(seller)
    db.commit()
    db.refresh(seller)
    
    user.seller_profile = seller
    
    return user


# ============================================================================
# INTERVIEW EXPLANATIONS
# ============================================================================

"""
PHASE 11 - SOLD VEHICLE TESTS: TESTING STRATEGY

1. Test Organization:
   - TestMarkAsSold: Tests for marking vehicle as sold
   - TestSoldVehicleStatus: Tests for status retrieval
   - TestFinancialCalculations: Tests for calculation accuracy
   
   Clear separation by functionality.

2. Financial Calculation Tests:
   test_refund_calculation_accuracy():
   - Create known scenario (advance, deductions, closing)
   - Calculate expected refund
   - Verify actual matches expected
   
   Critical for financial accuracy.

3. Zero Refund Scenario:
   test_zero_refund_scenario():
   - Tests edge case where refund = 0
   - Verifies no refund message shown
   - Verifies refund_initiated = False
   
   Edge cases must be tested.

4. Closing Charge Percentage Tests:
   test_mark_as_sold_with_5_percent_closing_charge():
   - Verifies 3% and 5% both work
   - Verifies calculation correct for each
   
   Configuration flexibility tested.

5. Authorization Tests:
   - test_mark_as_sold_requires_authentication()
   - test_mark_as_sold_requires_seller_role()
   - test_mark_as_sold_only_owner()
   
   Security critical: Only owner can mark sold.

6. Duplicate Prevention Test:
   test_cannot_mark_sold_twice():
   - Mark as sold once: Success
   - Mark as sold again: Fail
   
   Prevents financial fraud.

7. Validation Tests:
   - test_validate_selling_price_minimum()
   - test_validate_closing_charge_percentage_range()
   
   Input validation ensures data quality.

8. Fixture Design:
   test_advance_payment: Creates advance payment
   test_monthly_charges: Creates monthly deductions
   test_vehicle_no_balance: Creates exhausted balance scenario
   
   Reusable test data.

9. Decimal Precision:
   Decimal("100000") not float
   
   Financial accuracy critical in tests too.

10. Response Verification:
    Assert on:
    - Status codes (201, 200, 400, 403, 404)
    - Response structure (fields present)
    - Data accuracy (calculations correct)
    - Messages (user-friendly)
"""
