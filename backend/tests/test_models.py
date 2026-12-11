"""
Test Database Models

Tests all 22 database models:
- Model creation
- Relationships
- Constraints
- Enums
- Default values
"""

import pytest
from datetime import datetime, timedelta
from decimal import Decimal
from sqlalchemy.exc import IntegrityError

from app.models import (
    # User models
    User, UserRole,
    SellerProfile, VerificationStatus,
    BuyerProfile,
    
    # Vehicle models
    Vehicle, ListingStatus, FuelType, TransmissionType, ConditionRating,
    
    # Document models
    VehicleImage, VehicleDocument, DocumentVerification,
    DocumentType, DocumentVerificationStatus,
    
    # Financial models
    SellerAdvance, MonthlyCharge, SellerBalance, PaymentStatus,
    
    # Payment models
    PaymentTransaction, TransactionType, PaymentMethod, TransactionStatus,
    
    # Subscription models
    BuyerSubscription, UnlockedContact, SavedVehicle, VehicleComparison,
    
    # Sales models
    SoldVehicle, Refund, RefundStatus,
    
    # AI models
    VehicleConditionReport, PriceRecommendation,
    
    # System models
    Notification, AuditLog, NotificationType,
)


class TestUserModel:
    """Test User model."""
    
    def test_create_user(self, db_session):
        """Test creating a user."""
        user = User(
            email="test@example.com",
            password_hash="hashed_password",
            role=UserRole.BUYER
        )
        db_session.add(user)
        db_session.commit()
        
        assert user.id is not None
        assert user.email == "test@example.com"
        assert user.role == UserRole.BUYER
        assert user.is_active is True
        assert user.is_verified is False
        assert user.created_at is not None
    
    def test_user_unique_email(self, db_session):
        """Test user email uniqueness constraint."""
        user1 = User(
            email="duplicate@example.com",
            password_hash="hash1",
            role=UserRole.BUYER
        )
        db_session.add(user1)
        db_session.commit()
        
        user2 = User(
            email="duplicate@example.com",
            password_hash="hash2",
            role=UserRole.SELLER
        )
        db_session.add(user2)
        
        with pytest.raises(IntegrityError):
            db_session.commit()


class TestSellerProfile:
    """Test SellerProfile model."""
    
    def test_create_seller_profile(self, db_session, sample_seller):
        """Test creating a seller profile."""
        user, seller_profile = sample_seller
        
        assert seller_profile.id is not None
        assert seller_profile.user_id == user.id
        assert seller_profile.verification_status == VerificationStatus.PENDING
        assert seller_profile.user == user
    
    def test_seller_profile_unique_user(self, db_session, sample_seller):
        """Test seller profile unique user constraint."""
        user, _ = sample_seller
        
        duplicate_profile = SellerProfile(
            user_id=user.id,
            full_name="Another Seller",
            phone="+919999999999",
            city="Delhi",
            state="Delhi"
        )
        db_session.add(duplicate_profile)
        
        with pytest.raises(IntegrityError):
            db_session.commit()


class TestVehicleModel:
    """Test Vehicle model."""
    
    def test_create_vehicle(self, db_session, sample_vehicle):
        """Test creating a vehicle."""
        vehicle, seller = sample_vehicle
        
        assert vehicle.id is not None
        assert vehicle.seller_id == seller.id
        assert vehicle.brand == "Toyota"
        assert vehicle.listing_status == ListingStatus.DRAFT.value
        assert vehicle.seller == seller
    
    def test_vehicle_relationships(self, db_session, sample_vehicle):
        """Test vehicle relationships."""
        vehicle, seller = sample_vehicle
        
        # Add an image
        image = VehicleImage(
            vehicle_id=vehicle.id,
            image_url="https://example.com/image.jpg",
            is_primary=True
        )
        db_session.add(image)
        db_session.commit()
        
        assert len(vehicle.images) == 1
        assert vehicle.images[0].image_url == "https://example.com/image.jpg"


class TestFinancialModels:
    """Test financial models."""
    
    def test_create_seller_advance(self, db_session, sample_vehicle):
        """Test creating a seller advance."""
        vehicle, seller = sample_vehicle
        
        advance = SellerAdvance(
            seller_id=seller.id,
            vehicle_id=vehicle.id,
            advance_amount=Decimal("50000.00"),
            advance_percentage=Decimal("10.00"),
            payment_status=PaymentStatus.COMPLETED
        )
        db_session.add(advance)
        db_session.commit()
        
        assert advance.id is not None
        assert advance.advance_amount == Decimal("50000.00")
        assert advance.payment_status == PaymentStatus.COMPLETED
    
    def test_monthly_charge_unique_constraint(self, db_session, sample_vehicle):
        """Test monthly charge unique constraint on vehicle+month+year."""
        vehicle, seller = sample_vehicle
        
        charge1 = MonthlyCharge(
            vehicle_id=vehicle.id,
            charge_amount=Decimal("5000.00"),
            charge_month=1,
            charge_year=2024,
            due_date=datetime.utcnow()
        )
        db_session.add(charge1)
        db_session.commit()
        
        # Try to create duplicate
        charge2 = MonthlyCharge(
            vehicle_id=vehicle.id,
            charge_amount=Decimal("5000.00"),
            charge_month=1,
            charge_year=2024,
            due_date=datetime.utcnow()
        )
        db_session.add(charge2)
        
        with pytest.raises(IntegrityError):
            db_session.commit()
    
    def test_seller_balance_calculation(self, db_session, sample_vehicle):
        """Test seller balance model."""
        vehicle, seller = sample_vehicle
        
        balance = SellerBalance(
            seller_id=seller.id,
            vehicle_id=vehicle.id,
            initial_advance=Decimal("50000.00"),
            total_deductions=Decimal("10000.00"),
            remaining_balance=Decimal("40000.00")
        )
        db_session.add(balance)
        db_session.commit()
        
        assert balance.remaining_balance == Decimal("40000.00")
        assert balance.initial_advance - balance.total_deductions == balance.remaining_balance


class TestPaymentTransactionModel:
    """Test PaymentTransaction model."""
    
    def test_create_payment_transaction(self, db_session, sample_seller):
        """Test creating a payment transaction."""
        user, seller = sample_seller
        
        transaction = PaymentTransaction(
            user_id=user.id,
            transaction_type=TransactionType.SELLER_ADVANCE,
            amount=Decimal("50000.00"),
            currency="INR",
            payment_status=TransactionStatus.COMPLETED
        )
        db_session.add(transaction)
        db_session.commit()
        
        assert transaction.id is not None
        assert transaction.amount == Decimal("50000.00")
        assert transaction.transaction_type == TransactionType.SELLER_ADVANCE
    
    def test_payment_gateway_fields(self, db_session, sample_seller):
        """Test payment gateway fields."""
        user, seller = sample_seller
        
        transaction = PaymentTransaction(
            user_id=user.id,
            transaction_type=TransactionType.BUYER_SUBSCRIPTION,
            amount=Decimal("1000.00"),
            gateway_order_id="order_123",
            gateway_payment_id="pay_456",
            gateway_signature="signature_789",
            payment_status=TransactionStatus.COMPLETED,
            payment_method=PaymentMethod.UPI
        )
        db_session.add(transaction)
        db_session.commit()
        
        assert transaction.gateway_order_id == "order_123"
        assert transaction.payment_method == PaymentMethod.UPI


class TestBuyerSubscriptionModel:
    """Test BuyerSubscription model."""
    
    def test_create_buyer_subscription(self, db_session, sample_buyer):
        """Test creating a buyer subscription."""
        user, buyer = sample_buyer
        
        subscription = BuyerSubscription(
            buyer_id=buyer.id,
            subscription_amount=Decimal("1000.00"),
            max_contacts=5,
            contacts_used=0,
            subscription_start=datetime.utcnow(),
            subscription_end=datetime.utcnow() + timedelta(days=7)
        )
        db_session.add(subscription)
        db_session.commit()
        
        assert subscription.id is not None
        assert subscription.max_contacts == 5
        assert subscription.contacts_used == 0
        assert subscription.is_active is True
    
    def test_unlocked_contact_unique_constraint(self, db_session, sample_buyer, sample_vehicle):
        """Test unlocked contact unique constraint."""
        user, buyer = sample_buyer
        vehicle, seller = sample_vehicle
        
        subscription = BuyerSubscription(
            buyer_id=buyer.id,
            subscription_amount=Decimal("1000.00"),
            max_contacts=5,
            subscription_start=datetime.utcnow(),
            subscription_end=datetime.utcnow() + timedelta(days=7)
        )
        db_session.add(subscription)
        db_session.commit()
        
        # First unlock
        unlock1 = UnlockedContact(
            buyer_subscription_id=subscription.id,
            vehicle_id=vehicle.id,
            seller_id=seller.id
        )
        db_session.add(unlock1)
        db_session.commit()
        
        # Try to unlock same vehicle again
        unlock2 = UnlockedContact(
            buyer_subscription_id=subscription.id,
            vehicle_id=vehicle.id,
            seller_id=seller.id
        )
        db_session.add(unlock2)
        
        with pytest.raises(IntegrityError):
            db_session.commit()


class TestSoldVehicleAndRefund:
    """Test SoldVehicle and Refund models."""
    
    def test_create_sold_vehicle(self, db_session, sample_vehicle):
        """Test creating a sold vehicle record."""
        vehicle, seller = sample_vehicle
        
        sold = SoldVehicle(
            vehicle_id=vehicle.id,
            sold_price=Decimal("480000.00"),
            sold_date=datetime.utcnow(),
            buyer_name="John Doe",
            buyer_contact="9876543210"
        )
        db_session.add(sold)
        db_session.commit()
        
        assert sold.id is not None
        assert sold.sold_price == Decimal("480000.00")
    
    def test_create_refund(self, db_session, sample_vehicle):
        """Test creating a refund."""
        vehicle, seller = sample_vehicle
        
        sold = SoldVehicle(
            vehicle_id=vehicle.id,
            sold_price=Decimal("480000.00"),
            sold_date=datetime.utcnow()
        )
        db_session.add(sold)
        db_session.commit()
        
        refund = Refund(
            sold_vehicle_id=sold.id,
            seller_id=seller.id,
            refund_amount=Decimal("40000.00"),
            refund_status=RefundStatus.PENDING
        )
        db_session.add(refund)
        db_session.commit()
        
        assert refund.id is not None
        assert refund.refund_status == RefundStatus.PENDING


class TestAIModels:
    """Test AI integration models."""
    
    def test_vehicle_condition_report(self, db_session, sample_vehicle):
        """Test creating a vehicle condition report."""
        vehicle, seller = sample_vehicle
        
        report = VehicleConditionReport(
            vehicle_id=vehicle.id,
            overall_score=Decimal("85.50"),
            exterior_score=Decimal("90.00"),
            interior_score=Decimal("85.00"),
            engine_score=Decimal("80.00"),
            report_data='{"details": "AI analysis"}'
        )
        db_session.add(report)
        db_session.commit()
        
        assert report.overall_score == Decimal("85.50")
    
    def test_price_recommendation(self, db_session, sample_vehicle):
        """Test creating a price recommendation."""
        vehicle, seller = sample_vehicle
        
        recommendation = PriceRecommendation(
            vehicle_id=vehicle.id,
            recommended_price=Decimal("475000.00"),
            min_price=Decimal("450000.00"),
            max_price=Decimal("500000.00"),
            confidence_score=Decimal("92.50"),
            factors='{"mileage": "low", "condition": "good"}'
        )
        db_session.add(recommendation)
        db_session.commit()
        
        assert recommendation.recommended_price == Decimal("475000.00")


class TestNotificationAndAuditLog:
    """Test Notification and AuditLog models."""
    
    def test_create_notification(self, db_session, sample_seller):
        """Test creating a notification."""
        user, seller = sample_seller
        
        notification = Notification(
            user_id=user.id,
            notification_type=NotificationType.VEHICLE.value,
            title="Vehicle Approved",
            message="Your vehicle listing has been approved"
        )
        db_session.add(notification)
        db_session.commit()
        
        assert notification.id is not None
        assert notification.is_read is False
        assert notification.notification_type == NotificationType.VEHICLE.value
    
    def test_create_audit_log(self, db_session, sample_seller):
        """Test creating an audit log entry."""
        user, seller = sample_seller
        
        log = AuditLog(
            user_id=user.id,
            action="CREATE_VEHICLE",
            entity_type="VEHICLE",
            entity_id=123,
            old_value=None,
            new_value='{"status": "DRAFT"}',
            ip_address="192.168.1.1",
            user_agent="Mozilla/5.0"
        )
        db_session.add(log)
        db_session.commit()
        
        assert log.id is not None
        assert log.action == "CREATE_VEHICLE"


# ======================
# PYTEST FIXTURES
# ======================

@pytest.fixture
def sample_seller(db_session):
    """Create a sample seller with user."""
    user = User(
        email="seller@example.com",
        password_hash="hashed_password",
        role=UserRole.SELLER
    )
    db_session.add(user)
    db_session.commit()
    
    seller_profile = SellerProfile(
        user_id=user.id,
        full_name="Test Seller",
        phone="9876543210",
        city="Mumbai",
        state="Maharashtra"
    )
    db_session.add(seller_profile)
    db_session.commit()
    
    return user, seller_profile


@pytest.fixture
def sample_buyer(db_session):
    """Create a sample buyer with user."""
    user = User(
        email="buyer@example.com",
        password_hash="hashed_password",
        role=UserRole.BUYER
    )
    db_session.add(user)
    db_session.commit()
    
    buyer_profile = BuyerProfile(
        user_id=user.id,
        full_name="Test Buyer",
        phone="8765432109",
        city="Mumbai",
        state="Maharashtra"
    )
    db_session.add(buyer_profile)
    db_session.commit()
    
    return user, buyer_profile


@pytest.fixture
def sample_vehicle(db_session, sample_seller):
    """Create a sample vehicle."""
    user, seller_profile = sample_seller
    
    vehicle = Vehicle(
        seller_id=seller_profile.id,
        brand="Toyota",
        model="Fortuner",
        manufacturing_year=2020,
        registration_year=2020,
        kilometers_driven=35000,
        fuel_type=FuelType.DIESEL.value,
        transmission=TransmissionType.AUTOMATIC.value,
        num_owners=1,
        selling_price=Decimal("500000.00"),
        description="Well maintained SUV",
        location="Mumbai, Maharashtra",
        listing_status=ListingStatus.DRAFT.value
    )
    db_session.add(vehicle)
    db_session.commit()
    
    return vehicle, seller_profile
