"""
Subscription Tests

Comprehensive tests for buyer subscription purchase, payment verification, and contact unlocking.
"""

import pytest
from sqlalchemy.orm import Session
from decimal import Decimal
from datetime import datetime, timedelta

from app.models.user import User, UserRole
from app.models.buyer import BuyerProfile
from app.models.seller import SellerProfile
from app.models.vehicle import Vehicle, ListingStatus, FuelType, TransmissionType
from app.models.subscription import BuyerSubscription, UnlockedContact
from app.models.payment import PaymentTransaction, TransactionType, TransactionStatus
from app.services.subscription_service import SubscriptionService
from app.core.config import settings
from app.core.security import create_access_token


@pytest.fixture
def buyer_token(db: Session, test_data):
    """JWT token for test_data['buyer1']."""
    buyer_user = db.query(User).filter(User.id == test_data["buyer1"].user_id).first()
    return create_access_token(
        data={"user_id": buyer_user.id, "email": buyer_user.email, "role": buyer_user.role}
    )


@pytest.fixture
def seller_token(db: Session, test_data):
    """JWT token for test_data['sellers'][0]."""
    seller_user = db.query(User).filter(User.id == test_data["sellers"][0].user_id).first()
    return create_access_token(
        data={"user_id": seller_user.id, "email": seller_user.email, "role": seller_user.role}
    )


@pytest.fixture
def test_data(db: Session):
    """Create test data: 2 buyers, 3 sellers with vehicles."""
    
    # Buyer 1
    user1 = User(
        email="buyer1@test.com",
        username="buyer1",
        password_hash="hashed_password_1",
        role=UserRole.BUYER,
        is_active=True,
        is_verified=True
    )
    db.add(user1)
    db.flush()
    
    buyer1 = BuyerProfile(
        user_id=user1.id,
        full_name="Test Buyer One",
        phone="9876543210",
        city="Mumbai",
        state="Maharashtra"
    )
    db.add(buyer1)
    db.flush()
    
    # Buyer 2
    user2 = User(
        email="buyer2@test.com",
        username="buyer2",
        password_hash="hashed_password_2",
        role=UserRole.BUYER,
        is_active=True,
        is_verified=True
    )
    db.add(user2)
    db.flush()
    
    buyer2 = BuyerProfile(
        user_id=user2.id,
        full_name="Test Buyer Two",
        phone="9876543211",
        city="Delhi",
        state="Delhi"
    )
    db.add(buyer2)
    db.flush()
    
    # Create 3 sellers with vehicles
    sellers = []
    vehicles = []
    
    for i in range(1, 4):
        # Seller
        seller_user = User(
            email=f"seller{i}@test.com",
            username=f"seller{i}",
            password_hash=f"hashed_password_seller{i}",
            role=UserRole.SELLER,
            is_active=True,
            is_verified=True
        )
        db.add(seller_user)
        db.flush()
        
        seller = SellerProfile(
            user_id=seller_user.id,
            full_name=f"Test Seller {i}",
            phone=f"987654321{i}",
            city="Mumbai" if i <= 2 else "Delhi",
            state="Maharashtra" if i <= 2 else "Delhi"
        )
        db.add(seller)
        db.flush()
        sellers.append(seller)
        
        # Create 2 vehicles per seller
        for j in range(2):
            vehicle = Vehicle(
                seller_id=seller.id,
                brand="Honda" if i == 1 else ("Toyota" if i == 2 else "Maruti"),
                model=f"Model{i}{j}",
                variant="VX",
                manufacturing_year=2020 + i,
                registration_year=2020 + i,
                fuel_type=FuelType.PETROL,
                transmission=TransmissionType.MANUAL,
                kilometers_driven=25000,
                num_owners=1,
                selling_price=Decimal(f"{500000 + i * 100000}"),
                listing_status=ListingStatus.ACTIVE,
                location=f"{'Mumbai' if i <= 2 else 'Delhi'}, {'Maharashtra' if i <= 2 else 'Delhi'}"
            )
            db.add(vehicle)
            vehicles.append(vehicle)
    
    db.commit()
    
    return {
        "buyer1": buyer1,
        "buyer2": buyer2,
        "sellers": sellers,
        "vehicles": vehicles,
    }


# ========== SUBSCRIPTION PURCHASE TESTS ==========

class TestSubscriptionPurchase:
    """Test subscription purchase flow."""
    
    def test_purchase_subscription_success(self, client, db: Session, test_data, buyer_token):
        """Test successful subscription purchase order creation."""
        
        response = client.post(
            "/api/v1/subscriptions/purchase",
            json={},
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        assert response.status_code == 201
        data = response.json()
        
        assert "order_id" in data
        assert Decimal(str(data["amount"])) == Decimal("1000.00")
        assert data["currency"] == "INR"
        assert "razorpay_key_id" in data
        assert "subscription_id" in data
        
        # Verify database records
        subscription = db.query(BuyerSubscription).filter(
            BuyerSubscription.id == data["subscription_id"]
        ).first()
        assert subscription is not None
        assert subscription.subscription_amount == Decimal("1000.00")
        assert subscription.is_active is False  # Not yet activated
        assert subscription.max_contacts == 5
        assert subscription.used_contacts == 0
    
    def test_purchase_requires_buyer_auth(self, client, db: Session, test_data):
        """Test purchase requires buyer authentication."""
        
        response = client.post(
            "/api/v1/subscriptions/purchase",
            json={}
        )
        
        assert response.status_code == 401
    
    def test_purchase_requires_buyer_role(self, client, db: Session, test_data, seller_token):
        """Test purchase requires buyer role (not seller)."""
        
        response = client.post(
            "/api/v1/subscriptions/purchase",
            json={},
            headers={"Authorization": f"Bearer {seller_token}"}
        )
        
        assert response.status_code == 403


# ========== SUBSCRIPTION VERIFICATION TESTS ==========

class TestSubscriptionVerification:
    """Test subscription payment verification."""
    
    def test_verify_subscription_success(self, client, db: Session, test_data, buyer_token, monkeypatch):
        """Test successful subscription verification and activation."""
        monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "test_sub_secret")
        
        buyer = test_data["buyer1"]
        
        # First create order
        order_response = client.post(
            "/api/v1/subscriptions/purchase",
            json={},
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        order_id = order_response.json()["order_id"]
        subscription_id = order_response.json()["subscription_id"]
        
        # Mock payment
        payment_id = "pay_sub_mock_12345"
        
        # Generate signature
        service = SubscriptionService(db)
        signature = service._generate_razorpay_signature(
            order_id,
            payment_id,
            settings.RAZORPAY_KEY_SECRET or "test_secret"
        )
        
        # Verify payment
        response = client.post(
            "/api/v1/subscriptions/verify",
            json={
                "razorpay_order_id": order_id,
                "razorpay_payment_id": payment_id,
                "razorpay_signature": signature
            },
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["success"] is True
        assert data["subscription_id"] == subscription_id
        assert data["max_contacts"] == 5
        assert "start_date" in data
        assert "end_date" in data
        
        # Verify subscription activated
        subscription = db.query(BuyerSubscription).filter(
            BuyerSubscription.id == subscription_id
        ).first()
        assert subscription.is_active is True
        
        # Verify 7-day duration
        duration = (subscription.end_date - subscription.start_date).days
        assert duration == 7


# ========== SUBSCRIPTION STATUS TESTS ==========

class TestSubscriptionStatus:
    """Test subscription status checking."""
    
    def test_status_no_subscription(self, client, db: Session, test_data, buyer_token):
        """Test status when buyer has no subscription."""
        
        response = client.get(
            "/api/v1/subscriptions/status",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["has_active_subscription"] is False
        assert data["subscription_id"] is None
        assert data["days_remaining"] is None
        assert data["used_contacts"] is None
    
    def test_status_with_active_subscription(self, client, db: Session, test_data, buyer_token, monkeypatch):
        """Test status with active subscription."""
        monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "test_sub_secret")
        
        buyer = test_data["buyer1"]
        
        # Create and verify subscription
        order_response = client.post(
            "/api/v1/subscriptions/purchase",
            json={},
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        order_id = order_response.json()["order_id"]
        
        service = SubscriptionService(db)
        signature = service._generate_razorpay_signature(
            order_id,
            "pay_mock",
            settings.RAZORPAY_KEY_SECRET or "test_secret"
        )
        
        client.post(
            "/api/v1/subscriptions/verify",
            json={
                "razorpay_order_id": order_id,
                "razorpay_payment_id": "pay_mock",
                "razorpay_signature": signature
            },
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        # Check status
        response = client.get(
            "/api/v1/subscriptions/status",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["has_active_subscription"] is True
        assert data["subscription_id"] is not None
        assert data["max_contacts"] == 5
        assert data["used_contacts"] == 0
        assert data["remaining_contacts"] == 5
        assert data["days_remaining"] in (6, 7)


# ========== CONTACT UNLOCKING TESTS ==========

class TestContactUnlocking:
    """Test seller contact unlocking."""
    
    def test_unlock_contact_no_subscription(self, client, db: Session, test_data, buyer_token):
        """Test unlock fails without subscription."""
        
        vehicle = test_data["vehicles"][0]
        
        response = client.post(
            "/api/v1/subscriptions/unlock-contact",
            json={"vehicle_id": vehicle.id},
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        assert response.status_code == 402  # Payment Required
        assert "no active subscription" in response.json()["detail"].lower()
    
    def test_unlock_contact_success_new_seller(self, client, db: Session, test_data, buyer_token):
        """Test successful contact unlock for new seller."""
        
        buyer = test_data["buyer1"]
        vehicle = test_data["vehicles"][0]
        
        # Create active subscription
        subscription = BuyerSubscription(
            buyer_id=buyer.id,
            subscription_amount=Decimal("1000.00"),
            start_date=datetime.utcnow(),
            end_date=datetime.utcnow() + timedelta(days=7),
            is_active=True,
            max_contacts=5,
            used_contacts=0,
        )
        db.add(subscription)
        db.commit()
        
        # Unlock contact
        response = client.post(
            "/api/v1/subscriptions/unlock-contact",
            json={"vehicle_id": vehicle.id},
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["success"] is True
        assert data["already_unlocked"] is False
        assert data["seller_contact"] is not None
        assert "phone" in data["seller_contact"]
        assert data["used_contacts"] == 1
        assert data["remaining_contacts"] == 4
        
        # Verify database record
        db.refresh(subscription)
        assert subscription.used_contacts == 1
    
    def test_unlock_contact_already_unlocked_seller(self, client, db: Session, test_data, buyer_token):
        """Test unlock when seller already unlocked (no new count)."""
        
        buyer = test_data["buyer1"]
        seller = test_data["sellers"][0]
        vehicle1 = test_data["vehicles"][0]  # Seller 1
        vehicle2 = test_data["vehicles"][1]  # Seller 1 again
        
        # Create active subscription
        subscription = BuyerSubscription(
            buyer_id=buyer.id,
            subscription_amount=Decimal("1000.00"),
            start_date=datetime.utcnow(),
            end_date=datetime.utcnow() + timedelta(days=7),
            is_active=True,
            max_contacts=5,
            used_contacts=0,
        )
        db.add(subscription)
        db.commit()
        
        # Unlock first vehicle
        response1 = client.post(
            "/api/v1/subscriptions/unlock-contact",
            json={"vehicle_id": vehicle1.id},
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        assert response1.json()["used_contacts"] == 1
        
        # Unlock second vehicle from SAME seller
        response2 = client.post(
            "/api/v1/subscriptions/unlock-contact",
            json={"vehicle_id": vehicle2.id},
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        assert response2.status_code == 200
        data = response2.json()
        
        assert data["success"] is True
        assert data["already_unlocked"] is True  # Same seller!
        assert data["used_contacts"] == 1  # NO increment
        assert data["remaining_contacts"] == 4
    
    def test_unlock_contact_limit_reached(self, client, db: Session, test_data, buyer_token):
        """Test unlock fails when 5-contact limit reached."""
        
        buyer = test_data["buyer1"]
        
        # Create subscription with limit reached
        subscription = BuyerSubscription(
            buyer_id=buyer.id,
            subscription_amount=Decimal("1000.00"),
            start_date=datetime.utcnow(),
            end_date=datetime.utcnow() + timedelta(days=7),
            is_active=True,
            max_contacts=5,
            used_contacts=5,  # Already at limit
        )
        db.add(subscription)
        db.commit()
        
        vehicle = test_data["vehicles"][0]
        
        response = client.post(
            "/api/v1/subscriptions/unlock-contact",
            json={"vehicle_id": vehicle.id},
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        assert response.status_code == 403  # Forbidden
        assert "contact limit reached" in response.json()["detail"].lower()
    
    def test_unlock_contact_vehicle_not_active(self, client, db: Session, test_data, buyer_token):
        """Test unlock fails if vehicle not ACTIVE."""
        
        buyer = test_data["buyer1"]
        
        # Create active subscription
        subscription = BuyerSubscription(
            buyer_id=buyer.id,
            subscription_amount=Decimal("1000.00"),
            start_date=datetime.utcnow(),
            end_date=datetime.utcnow() + timedelta(days=7),
            is_active=True,
            max_contacts=5,
            used_contacts=0,
        )
        db.add(subscription)
        
        # Create EXPIRED vehicle
        seller_user = User(
            email="expired_seller@test.com",
            username="expired_seller",
            password_hash="hash",
            role=UserRole.SELLER,
            is_active=True,
            is_verified=True
        )
        db.add(seller_user)
        db.flush()
        
        seller = SellerProfile(
            user_id=seller_user.id,
            full_name="Expired Seller",
            phone="9999999999",
            city="Mumbai",
            state="Maharashtra"
        )
        db.add(seller)
        db.flush()
        
        expired_vehicle = Vehicle(
            seller_id=seller.id,
            brand="Ford",
            model="Figo",
            variant="Titanium",
            manufacturing_year=2019,
            registration_year=2019,
            fuel_type=FuelType.PETROL,
            transmission=TransmissionType.MANUAL,
            kilometers_driven=50000,
            num_owners=2,
            selling_price=Decimal("300000"),
            listing_status=ListingStatus.EXPIRED,  # Not ACTIVE
            location="Mumbai, Maharashtra"
        )
        db.add(expired_vehicle)
        db.commit()
        
        response = client.post(
            "/api/v1/subscriptions/unlock-contact",
            json={"vehicle_id": expired_vehicle.id},
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        assert response.status_code == 400  # Bad Request
        assert "not available" in response.json()["detail"].lower()


# ========== UNLOCKED CONTACTS HISTORY TESTS ==========

class TestUnlockedContactsHistory:
    """Test unlocked contacts history."""
    
    def test_history_no_subscription(self, client, db: Session, test_data, buyer_token):
        """Test history when no subscription."""
        
        response = client.get(
            "/api/v1/subscriptions/unlocked-contacts",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["subscription_id"] == 0
        assert data["total_unlocked"] == 0
        assert data["unique_sellers_unlocked"] == 0
        assert len(data["contacts"]) == 0
    
    def test_history_with_unlocked_contacts(self, client, db: Session, test_data, buyer_token):
        """Test history shows all unlocked contacts."""
        
        buyer = test_data["buyer1"]
        
        # Create active subscription
        subscription = BuyerSubscription(
            buyer_id=buyer.id,
            subscription_amount=Decimal("1000.00"),
            start_date=datetime.utcnow(),
            end_date=datetime.utcnow() + timedelta(days=7),
            is_active=True,
            max_contacts=5,
            used_contacts=0,
        )
        db.add(subscription)
        db.commit()
        
        # Unlock 3 vehicles from 2 sellers
        # Seller 1: vehicles[0], vehicles[1]
        # Seller 2: vehicles[2]
        
        client.post(
            "/api/v1/subscriptions/unlock-contact",
            json={"vehicle_id": test_data["vehicles"][0].id},
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        client.post(
            "/api/v1/subscriptions/unlock-contact",
            json={"vehicle_id": test_data["vehicles"][1].id},
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        client.post(
            "/api/v1/subscriptions/unlock-contact",
            json={"vehicle_id": test_data["vehicles"][2].id},
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        # Get history
        response = client.get(
            "/api/v1/subscriptions/unlocked-contacts",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["total_unlocked"] == 3  # 3 vehicles
        assert data["unique_sellers_unlocked"] == 2  # 2 sellers
        assert len(data["contacts"]) == 3

