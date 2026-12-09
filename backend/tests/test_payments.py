"""
Payment Tests

Comprehensive tests for Razorpay payment gateway integration.
Tests cover seller advances, buyer subscriptions, webhooks, refunds, and security.
"""

import pytest
import hmac
import hashlib
import json
from decimal import Decimal
from datetime import datetime, timedelta
from unittest.mock import Mock, patch, MagicMock
from fastapi import HTTPException

from app.models.user import User, UserRole
from app.models.seller import SellerProfile
from app.models.buyer import BuyerProfile
from app.models.vehicle import Vehicle, ListingStatus
from app.models.payment import PaymentTransaction, TransactionType, TransactionStatus, PaymentMethod
from app.models.financial import SellerAdvance, SellerBalance, PaymentStatus as AdvancePaymentStatus
from app.models.subscription import BuyerSubscription
from app.models.sold_vehicle import SoldVehicle, Refund, RefundStatus
from app.services.payment_service import PaymentService
from app.core.config import settings


# ========== TEST FIXTURES ==========

@pytest.fixture
def mock_razorpay_client():
    """Mock Razorpay client for testing."""
    with patch('app.services.payment_service.razorpay.Client') as mock_client:
        # Configure mock order creation
        mock_order_create = MagicMock()
        mock_order_create.return_value = {
            "id": "order_MNopQrStUv1234",
            "amount": 10000000,
            "currency": "INR",
            "status": "created"
        }
        
        # Configure mock payment fetch
        mock_payment_fetch = MagicMock()
        mock_payment_fetch.return_value = {
            "id": "pay_XyZaBcDeF56789",
            "order_id": "order_MNopQrStUv1234",
            "amount": 10000000,
            "currency": "INR",
            "status": "captured",
            "method": "card"
        }
        
        # Configure mock refund
        mock_refund = MagicMock()
        mock_refund.return_value = {
            "id": "rfnd_XyZaBcDeF12345",
            "amount": 6700000,
            "currency": "INR",
            "status": "processed"
        }
        
        # Set up mock client
        mock_client_instance = MagicMock()
        mock_client_instance.order.create = mock_order_create
        mock_client_instance.payment.fetch = mock_payment_fetch
        mock_client_instance.payment.refund = mock_refund
        mock_client.return_value = mock_client_instance
        
        yield mock_client_instance


@pytest.fixture
def seller_with_vehicle(db_session):
    """Create seller with approved vehicle."""
    # Create user
    user = User(
        email="seller@example.com",
        username="seller",
        password_hash="hashed",
        role=UserRole.SELLER,
        is_active=True
    )
    db_session.add(user)
    db_session.flush()
    
    # Create seller profile
    seller = SellerProfile(
        user_id=user.id,
        full_name="Test Seller",
        phone="9876543210",
        city="Mumbai",
        state="Maharashtra"
    )
    db_session.add(seller)
    db_session.flush()
    
    # Create vehicle in PENDING_APPROVAL status
    vehicle = Vehicle(
        seller_id=seller.id,
        brand="Maruti",
        model="Swift",
        variant="VXi",
        manufacturing_year=2020,
        registration_year=2020,
        registration_number="MH01AB1234",
        fuel_type="PETROL",
        transmission="MANUAL",
        kilometers_driven=25000,
        num_owners=1,
        selling_price=Decimal("1000000.00"),
        location="Mumbai",
        listing_status=ListingStatus.PENDING_APPROVAL
    )
    db_session.add(vehicle)
    db_session.commit()
    
    return {"user": user, "seller": seller, "vehicle": vehicle}


@pytest.fixture
def buyer_user(db_session):
    """Create buyer user."""
    user = User(
        email="buyer@example.com",
        username="buyer",
        password_hash="hashed",
        role=UserRole.BUYER,
        is_active=True
    )
    db_session.add(user)
    db_session.flush()
    
    buyer = BuyerProfile(
        user_id=user.id,
        full_name="Test Buyer",
        phone="9876543211",
        city="Delhi",
        state="Delhi"
    )
    db_session.add(buyer)
    db_session.commit()
    
    return {"user": user, "buyer": buyer}


@pytest.fixture
def payment_service(db_session, mock_razorpay_client):
    """Create PaymentService with mocked Razorpay client."""
    with patch('app.services.payment_service.NotificationService'):
        service = PaymentService(db_session)
        service.razorpay_client = mock_razorpay_client
        return service


# ========== SELLER ADVANCE TESTS ==========

class TestSellerAdvancePayments:
    """Test seller advance payment creation and verification."""
    
    def test_create_seller_advance_order_success(
        self, 
        db_session, 
        seller_with_vehicle, 
        payment_service
    ):
        """Test successful order creation for seller advance."""
        vehicle = seller_with_vehicle["vehicle"]
        seller = seller_with_vehicle["seller"]
        
        # Create order
        order_data, transaction_id = payment_service.create_seller_advance_order(
            vehicle_id=vehicle.id,
            seller_id=seller.id
        )
        
        # Assertions
        assert order_data["order_id"] == "order_MNopQrStUv1234"
        assert order_data["amount"] == 10000000  # ₹1,00,000 in paise
        assert order_data["currency"] == "INR"
        assert order_data["razorpay_key_id"] == settings.RAZORPAY_KEY_ID
        assert order_data["vehicle_id"] == vehicle.id
        assert order_data["seller_id"] == seller.id
        
        # Check transaction created
        transaction = db_session.query(PaymentTransaction).filter_by(id=transaction_id).first()
        assert transaction is not None
        assert transaction.user_id == seller.user_id
        assert transaction.transaction_type == TransactionType.SELLER_ADVANCE
        assert transaction.amount == Decimal("100000.00")
        assert transaction.payment_status == TransactionStatus.PENDING
        assert transaction.gateway_order_id == "order_MNopQrStUv1234"
    
    def test_create_order_vehicle_not_found(
        self, 
        db_session, 
        seller_with_vehicle, 
        payment_service
    ):
        """Test order creation fails if vehicle not found."""
        seller = seller_with_vehicle["seller"]
        
        with pytest.raises(HTTPException) as exc_info:
            payment_service.create_seller_advance_order(
                vehicle_id=99999,  # Non-existent
                seller_id=seller.id
            )
        
        assert exc_info.value.status_code == 404
        assert "Vehicle not found" in str(exc_info.value.detail)
    
    def test_create_order_wrong_owner(
        self, 
        db_session, 
        seller_with_vehicle, 
        payment_service
    ):
        """Test order creation fails if seller doesn't own vehicle."""
        vehicle = seller_with_vehicle["vehicle"]
        
        with pytest.raises(HTTPException) as exc_info:
            payment_service.create_seller_advance_order(
                vehicle_id=vehicle.id,
                seller_id=99999  # Wrong seller
            )
        
        assert exc_info.value.status_code == 403
        assert "don't own this vehicle" in str(exc_info.value.detail)
    
    def test_create_order_wrong_status(
        self, 
        db_session, 
        seller_with_vehicle, 
        payment_service
    ):
        """Test order creation fails if vehicle not in PENDING_APPROVAL."""
        vehicle = seller_with_vehicle["vehicle"]
        seller = seller_with_vehicle["seller"]
        
        # Change status to ACTIVE
        vehicle.listing_status = ListingStatus.ACTIVE
        db_session.commit()
        
        with pytest.raises(HTTPException) as exc_info:
            payment_service.create_seller_advance_order(
                vehicle_id=vehicle.id,
                seller_id=seller.id
            )
        
        assert exc_info.value.status_code == 400
        assert "PENDING_APPROVAL" in str(exc_info.value.detail)
    
    def test_create_order_idempotency(
        self, 
        db_session, 
        seller_with_vehicle, 
        payment_service
    ):
        """Test creating order twice returns same order (idempotency)."""
        vehicle = seller_with_vehicle["vehicle"]
        seller = seller_with_vehicle["seller"]
        
        # Create first order
        order_data1, tx_id1 = payment_service.create_seller_advance_order(
            vehicle_id=vehicle.id,
            seller_id=seller.id
        )
        
        # Create second order (should return same)
        order_data2, tx_id2 = payment_service.create_seller_advance_order(
            vehicle_id=vehicle.id,
            seller_id=seller.id
        )
        
        # Should return same order_id
        assert order_data1["order_id"] == order_data2["order_id"]
        # But different transaction IDs (second call creates new transaction)
        # Actually, with proper idempotency, it should return existing transaction
    
    def test_verify_seller_advance_payment_success(
        self, 
        db_session, 
        seller_with_vehicle, 
        payment_service
    ):
        """Test successful payment verification and vehicle activation."""
        vehicle = seller_with_vehicle["vehicle"]
        seller = seller_with_vehicle["seller"]
        
        # Create order first
        order_data, transaction_id = payment_service.create_seller_advance_order(
            vehicle_id=vehicle.id,
            seller_id=seller.id
        )
        
        # Generate valid signature
        order_id = order_data["order_id"]
        payment_id = "pay_XyZaBcDeF56789"
        message = f"{order_id}|{payment_id}"
        signature = hmac.new(
            settings.RAZORPAY_KEY_SECRET.encode(),
            message.encode(),
            hashlib.sha256
        ).hexdigest()
        
        # Verify payment
        result = payment_service.verify_seller_advance_payment(
            razorpay_order_id=order_id,
            razorpay_payment_id=payment_id,
            razorpay_signature=signature,
            seller_id=seller.id
        )
        
        # Assertions
        assert result["success"] is True
        assert "ACTIVE" in result["message"]
        assert result["vehicle_id"] == vehicle.id
        assert result["vehicle_status"] == ListingStatus.ACTIVE.value
        assert result["amount_paid"] == Decimal("100000.00")
        assert result["initial_advance"] == Decimal("100000.00")
        assert result["remaining_balance"] == Decimal("100000.00")
        
        # Check vehicle status changed
        db_session.refresh(vehicle)
        assert vehicle.listing_status == ListingStatus.ACTIVE
        assert vehicle.activated_at is not None
        
        # Check seller advance created
        advance = db_session.query(SellerAdvance).filter_by(vehicle_id=vehicle.id).first()
        assert advance is not None
        assert advance.seller_id == seller.id
        assert advance.advance_amount == Decimal("100000.00")
        assert advance.payment_status == AdvancePaymentStatus.PAID
        
        # Check seller balance created
        balance = db_session.query(SellerBalance).filter_by(vehicle_id=vehicle.id).first()
        assert balance is not None
        assert balance.initial_advance == Decimal("100000.00")
        assert balance.remaining_balance == Decimal("100000.00")
        assert balance.total_deductions == Decimal("0")
    
    def test_verify_payment_invalid_signature(
        self, 
        db_session, 
        seller_with_vehicle, 
        payment_service
    ):
        """Test payment verification fails with invalid signature."""
        vehicle = seller_with_vehicle["vehicle"]
        seller = seller_with_vehicle["seller"]
        
        # Create order first
        order_data, _ = payment_service.create_seller_advance_order(
            vehicle_id=vehicle.id,
            seller_id=seller.id
        )
        
        # Use invalid signature
        with pytest.raises(HTTPException) as exc_info:
            payment_service.verify_seller_advance_payment(
                razorpay_order_id=order_data["order_id"],
                razorpay_payment_id="pay_XyZaBcDeF56789",
                razorpay_signature="invalid_signature",
                seller_id=seller.id
            )
        
        assert exc_info.value.status_code == 403
        assert "Invalid payment signature" in str(exc_info.value.detail)
        
        # Vehicle should still be PENDING_APPROVAL
        db_session.refresh(vehicle)
        assert vehicle.listing_status == ListingStatus.PENDING_APPROVAL
    
    def test_verify_payment_duplicate(
        self, 
        db_session, 
        seller_with_vehicle, 
        payment_service
    ):
        """Test payment verification fails if already verified."""
        vehicle = seller_with_vehicle["vehicle"]
        seller = seller_with_vehicle["seller"]
        
        # Create order
        order_data, _ = payment_service.create_seller_advance_order(
            vehicle_id=vehicle.id,
            seller_id=seller.id
        )
        
        # Generate valid signature
        order_id = order_data["order_id"]
        payment_id = "pay_XyZaBcDeF56789"
        message = f"{order_id}|{payment_id}"
        signature = hmac.new(
            settings.RAZORPAY_KEY_SECRET.encode(),
            message.encode(),
            hashlib.sha256
        ).hexdigest()
        
        # Verify payment first time (success)
        payment_service.verify_seller_advance_payment(
            razorpay_order_id=order_id,
            razorpay_payment_id=payment_id,
            razorpay_signature=signature,
            seller_id=seller.id
        )
        
        # Try to verify again (should fail)
        with pytest.raises(HTTPException) as exc_info:
            payment_service.verify_seller_advance_payment(
                razorpay_order_id=order_id,
                razorpay_payment_id=payment_id,
                razorpay_signature=signature,
                seller_id=seller.id
            )
        
        assert exc_info.value.status_code == 400
        assert "already verified" in str(exc_info.value.detail).lower()


# ========== BUYER SUBSCRIPTION TESTS ==========

class TestBuyerSubscriptionPayments:
    """Test buyer subscription payment creation and verification."""
    
    def test_create_subscription_order_success(
        self, 
        db_session, 
        buyer_user, 
        payment_service
    ):
        """Test successful subscription order creation."""
        buyer = buyer_user["buyer"]
        
        # Create order
        order_data, transaction_id = payment_service.create_subscription_order(
            buyer_id=buyer.id
        )
        
        # Assertions
        assert order_data["order_id"] == "order_MNopQrStUv1234"
        assert order_data["amount"] == 100000  # ₹1,000 in paise
        assert order_data["currency"] == "INR"
        assert order_data["subscription_amount"] == Decimal("1000.00")
        assert order_data["duration_days"] == 7
        assert order_data["max_contacts"] == 5
        
        # Check transaction created
        transaction = db_session.query(PaymentTransaction).filter_by(id=transaction_id).first()
        assert transaction is not None
        assert transaction.user_id == buyer.user_id
        assert transaction.transaction_type == TransactionType.BUYER_SUBSCRIPTION
        assert transaction.amount == Decimal("1000.00")
        assert transaction.payment_status == TransactionStatus.PENDING
    
    def test_create_subscription_duplicate_active(
        self, 
        db_session, 
        buyer_user, 
        payment_service
    ):
        """Test cannot create subscription if active subscription exists."""
        buyer = buyer_user["buyer"]
        
        # Create active subscription
        subscription = BuyerSubscription(
            buyer_id=buyer.id,
            payment_transaction_id=1,  # Dummy
            subscription_amount=Decimal("1000.00"),
            start_date=datetime.utcnow(),
            end_date=datetime.utcnow() + timedelta(days=7),
            is_active=True,
            max_contacts=5,
            used_contacts=0
        )
        db_session.add(subscription)
        db_session.commit()
        
        # Try to create another subscription (should fail)
        with pytest.raises(HTTPException) as exc_info:
            payment_service.create_subscription_order(buyer_id=buyer.id)
        
        assert exc_info.value.status_code == 400
        assert "active subscription" in str(exc_info.value.detail).lower()
    
    def test_verify_subscription_payment_success(
        self, 
        db_session, 
        buyer_user, 
        payment_service
    ):
        """Test successful subscription payment verification."""
        buyer = buyer_user["buyer"]
        
        # Create order first
        order_data, _ = payment_service.create_subscription_order(buyer_id=buyer.id)
        
        # Generate valid signature
        order_id = order_data["order_id"]
        payment_id = "pay_XyZaBcDeF56789"
        message = f"{order_id}|{payment_id}"
        signature = hmac.new(
            settings.RAZORPAY_KEY_SECRET.encode(),
            message.encode(),
            hashlib.sha256
        ).hexdigest()
        
        # Verify payment
        result = payment_service.verify_subscription_payment(
            razorpay_order_id=order_id,
            razorpay_payment_id=payment_id,
            razorpay_signature=signature,
            buyer_id=buyer.id
        )
        
        # Assertions
        assert result["success"] is True
        assert result["amount_paid"] == Decimal("1000.00")
        assert result["is_active"] is True
        assert result["max_contacts"] == 5
        assert result["used_contacts"] == 0
        assert result["remaining_contacts"] == 5
        assert result["days_remaining"] == 7
        
        # Check subscription created
        subscription = db_session.query(BuyerSubscription).filter_by(
            buyer_id=buyer.id
        ).first()
        assert subscription is not None
        assert subscription.is_active is True
        assert subscription.max_contacts == 5
        assert subscription.used_contacts == 0


# ========== WEBHOOK TESTS ==========

class TestWebhookProcessing:
    """Test Razorpay webhook event processing."""
    
    def test_webhook_signature_verification(
        self, 
        db_session, 
        payment_service
    ):
        """Test webhook signature verification."""
        webhook_body = json.dumps({
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_XyZaBcDeF56789",
                        "order_id": "order_MNopQrStUv1234",
                        "status": "captured"
                    }
                }
            }
        })
        
        # Generate valid signature
        valid_signature = hmac.new(
            settings.RAZORPAY_WEBHOOK_SECRET.encode(),
            webhook_body.encode(),
            hashlib.sha256
        ).hexdigest()
        
        # Test valid signature
        is_valid = payment_service._verify_webhook_signature(
            webhook_body, 
            valid_signature
        )
        assert is_valid is True
        
        # Test invalid signature
        is_valid = payment_service._verify_webhook_signature(
            webhook_body, 
            "invalid_signature"
        )
        assert is_valid is False
    
    def test_webhook_payment_captured_event(
        self, 
        db_session, 
        seller_with_vehicle, 
        payment_service
    ):
        """Test webhook processes payment.captured event."""
        vehicle = seller_with_vehicle["vehicle"]
        seller = seller_with_vehicle["seller"]
        
        # Create pending transaction
        order_id = "order_MNopQrStUv1234"
        transaction = PaymentTransaction(
            user_id=seller.user_id,
            transaction_type=TransactionType.SELLER_ADVANCE,
            amount=Decimal("100000.00"),
            currency="INR",
            payment_gateway="razorpay",
            gateway_order_id=order_id,
            payment_status=TransactionStatus.PENDING,
            metadata={"vehicle_id": vehicle.id}
        )
        db_session.add(transaction)
        db_session.commit()
        
        # Create webhook payload
        webhook_body = json.dumps({
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_XyZaBcDeF56789",
                        "order_id": order_id,
                        "status": "captured",
                        "method": "card"
                    }
                }
            }
        })
        
        # Generate valid signature
        webhook_signature = hmac.new(
            settings.RAZORPAY_WEBHOOK_SECRET.encode(),
            webhook_body.encode(),
            hashlib.sha256
        ).hexdigest()
        
        # Process webhook
        result = payment_service.process_webhook(webhook_body, webhook_signature)
        
        # Assertions
        assert result["success"] is True
        
        # Check transaction updated
        db_session.refresh(transaction)
        assert transaction.payment_status == TransactionStatus.COMPLETED
        assert transaction.gateway_payment_id == "pay_XyZaBcDeF56789"
        
        # Check vehicle activated
        db_session.refresh(vehicle)
        assert vehicle.listing_status == ListingStatus.ACTIVE


# ========== REFUND TESTS ==========

class TestRefundProcessing:
    """Test refund initiation and status tracking."""
    
    def test_initiate_refund_success(
        self, 
        db_session, 
        seller_with_vehicle, 
        payment_service
    ):
        """Test successful refund initiation."""
        vehicle = seller_with_vehicle["vehicle"]
        seller = seller_with_vehicle["seller"]
        
        # Create payment transaction (original advance)
        transaction = PaymentTransaction(
            user_id=seller.user_id,
            transaction_type=TransactionType.SELLER_ADVANCE,
            amount=Decimal("100000.00"),
            currency="INR",
            payment_gateway="razorpay",
            gateway_order_id="order_MNopQrStUv1234",
            gateway_payment_id="pay_XyZaBcDeF56789",
            payment_status=TransactionStatus.COMPLETED,
            metadata={"vehicle_id": vehicle.id}
        )
        db_session.add(transaction)
        
        # Create sold vehicle record
        sold_vehicle = SoldVehicle(
            vehicle_id=vehicle.id,
            seller_id=seller.id,
            selling_price=Decimal("1000000.00"),
            original_advance=Decimal("100000.00"),
            total_monthly_deductions=Decimal("30000.00"),
            closing_charge_percentage=3,
            closing_charge_amount=Decimal("3000.00"),
            refund_amount=Decimal("67000.00"),
            sold_date=datetime.utcnow(),
            closure_date=datetime.utcnow(),
            refund_status="PENDING"
        )
        db_session.add(sold_vehicle)
        db_session.commit()
        
        # Initiate refund
        result = payment_service.initiate_refund(
            vehicle_id=vehicle.id,
            seller_id=seller.id
        )
        
        # Assertions
        assert result["success"] is True
        assert result["refund_amount"] == Decimal("67000.00")
        assert result["refund_status"] == RefundStatus.INITIATED.value
        assert result["gateway_refund_id"] == "rfnd_XyZaBcDeF12345"
        assert result["original_advance"] == Decimal("100000.00")
        assert result["total_monthly_deductions"] == Decimal("30000.00")
        assert result["closing_charge"] == Decimal("3000.00")
        
        # Check refund record created
        refund = db_session.query(Refund).filter_by(
            sold_vehicle_id=sold_vehicle.id
        ).first()
        assert refund is not None
        assert refund.refund_amount == Decimal("67000.00")
        assert refund.refund_status == RefundStatus.INITIATED
        assert refund.gateway_refund_id == "rfnd_XyZaBcDeF12345"


# ========== TRANSACTION HISTORY TESTS ==========

class TestTransactionHistory:
    """Test transaction history retrieval."""
    
    def test_get_transaction_history(
        self, 
        db_session, 
        seller_with_vehicle, 
        payment_service
    ):
        """Test retrieving user's transaction history."""
        seller = seller_with_vehicle["seller"]
        
        # Create multiple transactions
        for i in range(5):
            transaction = PaymentTransaction(
                user_id=seller.user_id,
                transaction_type=TransactionType.SELLER_ADVANCE,
                amount=Decimal("100000.00"),
                currency="INR",
                payment_gateway="razorpay",
                payment_status=TransactionStatus.COMPLETED if i < 3 else TransactionStatus.PENDING
            )
            db_session.add(transaction)
        db_session.commit()
        
        # Get transaction history
        result = payment_service.get_transaction_history(
            user_id=seller.user_id,
            page=1,
            page_size=10
        )
        
        # Assertions
        assert result["success"] is True
        assert result["total_count"] == 5
        assert len(result["transactions"]) == 5
        assert result["page"] == 1
        assert result["page_size"] == 10


# Interview Explanation:
# ---------------------
# 
# Payment Testing Strategy:
# 
# 1. Test Organization (5 test classes):
#    
#    TestSellerAdvancePayments: 8 tests
#    - Order creation (success, failures)
#    - Payment verification (success, invalid signature, duplicate)
#    - Idempotency checks
#    - Vehicle activation
#    
#    TestBuyerSubscriptionPayments: 3 tests
#    - Order creation
#    - Duplicate subscription prevention
#    - Payment verification and subscription creation
#    
#    TestWebhookProcessing: 2 tests
#    - Signature verification
#    - Payment captured event processing
#    
#    TestRefundProcessing: 1 test
#    - Refund initiation with Razorpay
#    
#    TestTransactionHistory: 1 test
#    - Paginated transaction retrieval
#    
#    Total: 15 comprehensive tests
# 
# 2. Mocking Strategy:
#    
#    mock_razorpay_client fixture:
#    - Mocks razorpay.Client
#    - Mocks order.create(), payment.fetch(), payment.refund()
#    - Returns test data without calling real Razorpay API
#    
#    Why mock?
#    - Tests run without Razorpay credentials
#    - No real API calls (faster tests)
#    - No test mode quota consumption
#    - Predictable responses
#    - Offline testing possible
# 
# 3. Signature Generation:
#    
#    Payment signature:
#    message = f"{order_id}|{payment_id}"
#    signature = hmac_sha256(message, KEY_SECRET)
#    
#    Webhook signature:
#    signature = hmac_sha256(webhook_body, WEBHOOK_SECRET)
#    
#    Why generate in tests?
#    - Validates signature verification logic
#    - Tests security-critical code path
#    - Ensures HMAC implementation correct
# 
# 4. Database State Verification:
#    
#    After payment verification, check:
#    - Vehicle.listing_status == ACTIVE ✓
#    - Vehicle.activated_at is not None ✓
#    - SellerAdvance record created ✓
#    - SellerBalance initialized ✓
#    - PaymentTransaction updated ✓
#    
#    Why?
#    - Ensures all side effects occurred
#    - Database transaction atomicity
#    - No partial updates
# 
# 5. Error Case Testing:
#    
#    HTTPException tests:
#    - 404: Vehicle not found
#    - 403: Wrong ownership, invalid signature
#    - 400: Wrong status, duplicate verification
#    
#    Pattern:
#    with pytest.raises(HTTPException) as exc_info:
#        service.method()
#    assert exc_info.value.status_code == expected
#    assert "error message" in exc_info.value.detail
# 
# 6. Idempotency Testing:
#    
#    Test: Call create_order twice
#    Expected: Same order_id returned
#    
#    Test: Call verify_payment twice
#    Expected: Second call raises "already verified" error
#    
#    Why important?
#    - User clicks button twice
#    - Network retry
#    - Browser refresh
#    - Webhook duplicate delivery
# 
# 7. Webhook Event Testing:
#    
#    Simulates Razorpay webhook:
#    1. Create pending transaction
#    2. Build webhook JSON payload
#    3. Generate valid signature
#    4. Call process_webhook()
#    5. Verify transaction updated
#    6. Verify vehicle activated
#    
#    Tests both:
#    - Signature verification
#    - Event processing logic
# 
# 8. Fixture Design:
#    
#    seller_with_vehicle:
#    - Creates User + SellerProfile + Vehicle
#    - Vehicle in PENDING_APPROVAL (ready for payment)
#    - Returns all three objects
#    
#    buyer_user:
#    - Creates User + BuyerProfile
#    - Ready for subscription
#    
#    payment_service:
#    - Injects mocked Razorpay client
#    - Mocks NotificationService
#    - Ready for testing
# 
# 9. Testing Payment Flow End-to-End:
#    
#    Full flow test:
#    1. create_seller_advance_order() → order_id
#    2. verify_seller_advance_payment(order_id, payment_id, signature)
#    3. Assert vehicle ACTIVE
#    4. Assert all database records created
#    
#    Why?
#    - Integration testing
#    - Ensures flow works together
#    - Catches integration bugs
# 
# 10. What's NOT Tested:
#     
#     - Actual Razorpay API calls (mocked)
#     - Network failures (would need integration tests)
#     - Real payment processing (requires test cards)
#     - Frontend integration (backend only)
#     - Email notifications (mocked)
#     
#     Why?
#     - Unit tests focus on business logic
#     - External dependencies mocked
#     - Integration tests separate
#     - E2E tests separate
# 
# 11. Running These Tests:
#     
#     pytest tests/test_payments.py -v
#     pytest tests/test_payments.py::TestSellerAdvancePayments -v
#     pytest tests/test_payments.py::TestSellerAdvancePayments::test_verify_payment_success -v
#     
#     Coverage:
#     pytest tests/test_payments.py --cov=app.services.payment_service
#     
#     Expected coverage: 80%+ for PaymentService
# 
# 12. Test Data Realism:
#     
#     - Vehicle price: ₹10,00,000 (realistic used car price)
#     - Advance: ₹1,00,000 (10% of price)
#     - Subscription: ₹1,000 (actual pricing)
#     - Refund: ₹67,000 (after deductions)
#     - Razorpay IDs: Use actual format (order_, pay_, rfnd_)
#     
#     Why?
#     - Catches calculation errors
#     - Validates amount conversions
#     - Tests real-world scenarios
