"""
Tests for Financial Service

Tests advance payments, monthly charges, balance management, and listing expiry.
"""

import hmac
import hashlib
import pytest
from decimal import Decimal
from datetime import datetime
from unittest.mock import Mock, patch, AsyncMock
from sqlalchemy.orm import Session
from fastapi import HTTPException

from app.services.financial_service import FinancialService
from app.models.vehicle import Vehicle, ListingStatus
from app.models.seller import SellerProfile
from app.models.financial import SellerAdvance, MonthlyCharge, SellerBalance, PaymentStatus
from app.models.payment import PaymentTransaction, TransactionStatus, TransactionType
from app.models.user import User, UserRole


def _make_seller(db: Session, user_id: int = 1, email: str = "seller@test.com") -> tuple[User, SellerProfile]:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        user = User(id=user_id, email=email, password_hash="hashed", role=UserRole.SELLER)
        db.add(user)
    seller = SellerProfile(
        id=user_id,
        user_id=user_id,
        full_name="Test Seller",
        phone=f"987654321{user_id % 10}",
        city="Mumbai",
        state="Maharashtra",
        user=user,
    )
    return user, seller


class TestAdvanceCalculation:
    """Test advance payment calculation."""
    
    def test_calculate_advance_10_percent(self, db: Session):
        """Test advance calculation with 10% (default)."""
        # Create test data
        _, seller = _make_seller(db)
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="Toyota",
            model="Camry",
            manufacturing_year=2020,
            registration_year=2020,
            fuel_type="PETROL",
            transmission="AUTOMATIC",
            kilometers_driven=20000,
            location="Mumbai",
            selling_price=Decimal("1000000.00"),
            listing_status=ListingStatus.PENDING_APPROVAL,
            seller=seller
        )
        db.add_all([seller, vehicle])
        db.flush()
        
        # Calculate advance
        service = FinancialService(db)
        result = service.calculate_advance(vehicle_id=1, seller_id=1)
        
        # Assertions
        assert result.vehicle_id == 1
        assert result.selling_price == Decimal("1000000.00")
        assert result.advance_percentage == 10
        assert result.advance_amount == Decimal("100000.00")
        assert result.monthly_charge_percentage == 1
        assert result.monthly_charge_amount == Decimal("10000.00")
        assert result.estimated_months == 10
    
    def test_calculate_advance_12_percent(self, db: Session):
        """Test advance calculation with 12% (custom)."""
        # Create test data
        _, seller = _make_seller(db)
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="BMW",
            model="X5",
            manufacturing_year=2021,
            registration_year=2021,
            fuel_type="DIESEL",
            transmission="AUTOMATIC",
            kilometers_driven=15000,
            location="Delhi",
            selling_price=Decimal("5000000.00"),
            listing_status=ListingStatus.PENDING_APPROVAL,
            seller=seller
        )
        db.add_all([seller, vehicle])
        db.flush()
        
        # Calculate advance with 12%
        service = FinancialService(db)
        result = service.calculate_advance(vehicle_id=1, seller_id=1, advance_percentage=12)
        
        # Assertions
        assert result.advance_percentage == 12
        assert result.advance_amount == Decimal("600000.00")  # 12% of 5M
        assert result.monthly_charge_amount == Decimal("50000.00")  # 1% of 5M
        assert result.estimated_months == 12  # 600k / 50k
    
    def test_calculate_advance_already_paid(self, db: Session):
        """Test that calculating advance for already paid vehicle raises error."""
        # Create test data
        _, seller = _make_seller(db)
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="Honda",
            model="Civic",
            manufacturing_year=2019,
            registration_year=2019,
            fuel_type="PETROL",
            transmission="MANUAL",
            kilometers_driven=30000,
            location="Pune",
            selling_price=Decimal("800000.00"),
            listing_status=ListingStatus.ACTIVE,
            seller=seller
        )
        seller_advance = SellerAdvance(
            vehicle_id=1,
            seller_id=1,
            advance_percentage=10,
            selling_price=Decimal("800000.00"),
            advance_amount=Decimal("80000.00"),
            payment_status=PaymentStatus.COMPLETED
        )
        vehicle.seller_advance = seller_advance
        db.add_all([seller, vehicle, seller_advance])
        db.flush()
        
        # Try to calculate advance again
        service = FinancialService(db)
        
        with pytest.raises(HTTPException) as exc_info:
            service.calculate_advance(vehicle_id=1, seller_id=1)
        
        assert exc_info.value.status_code == 400
        assert "already paid" in exc_info.value.detail.lower()
    
    def test_calculate_advance_wrong_owner(self, db: Session):
        """Test that calculating advance for wrong owner raises error."""
        # Create test data
        _, seller = _make_seller(db)
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="Nissan",
            model="Altima",
            manufacturing_year=2020,
            registration_year=2020,
            fuel_type="PETROL",
            transmission="AUTOMATIC",
            kilometers_driven=22000,
            location="Chennai",
            selling_price=Decimal("900000.00"),
            listing_status=ListingStatus.PENDING_APPROVAL,
            seller=seller
        )
        db.add_all([seller, vehicle])
        db.flush()
        
        # Try with wrong seller_id
        service = FinancialService(db)
        
        with pytest.raises(HTTPException) as exc_info:
            service.calculate_advance(vehicle_id=1, seller_id=999)
        
        assert exc_info.value.status_code == 403


class TestPaymentOrder:
    """Test payment order creation."""
    
    @patch('razorpay.Client')
    def test_create_payment_order_with_razorpay(self, mock_razorpay, db: Session):
        """Test creating payment order with Razorpay configured."""
        # Mock Razorpay
        mock_client = Mock()
        mock_client.order.create.return_value = {"id": "order_test123"}
        mock_razorpay.return_value = mock_client
        
        # Create test data
        _, seller = _make_seller(db)
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="Maruti",
            model="Swift",
            manufacturing_year=2021,
            registration_year=2021,
            fuel_type="PETROL",
            transmission="MANUAL",
            kilometers_driven=18000,
            location="Mumbai",
            selling_price=Decimal("600000.00"),
            listing_status=ListingStatus.PENDING_APPROVAL,
            seller=seller
        )
        db.add_all([seller, vehicle])
        db.flush()
        
        # Create payment order
        service = FinancialService(db)
        
        with patch('app.core.config.settings.RAZORPAY_KEY_ID', 'rzp_test_key'):
            with patch('app.core.config.settings.RAZORPAY_KEY_SECRET', 'test_secret'):
                result = service.create_payment_order(vehicle_id=1, seller_id=1)
        
        # Assertions
        assert result.order_id == "order_test123"
        assert result.amount == Decimal("60000.00")  # 10% of 600k
        assert result.currency == "INR"
        assert result.vehicle_id == 1
        
        # Check database records created
        transaction = db.query(PaymentTransaction).first()
        assert transaction is not None
        assert transaction.amount == Decimal("60000.00")
        assert transaction.gateway_order_id == "order_test123"
    
    def test_create_payment_order_wrong_status(self, db: Session):
        """Test that creating order for non-PENDING_APPROVAL vehicle fails."""
        # Create test data
        _, seller = _make_seller(db)
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="Hyundai",
            model="Creta",
            manufacturing_year=2022,
            registration_year=2022,
            fuel_type="DIESEL",
            transmission="MANUAL",
            kilometers_driven=12000,
            location="Bengaluru",
            selling_price=Decimal("1200000.00"),
            listing_status=ListingStatus.DRAFT,  # Wrong status
            seller=seller
        )
        db.add_all([seller, vehicle])
        db.flush()
        
        # Try to create order
        service = FinancialService(db)
        
        with pytest.raises(HTTPException) as exc_info:
            service.create_payment_order(vehicle_id=1, seller_id=1)
        
        assert exc_info.value.status_code == 400
        assert "PENDING_APPROVAL" in exc_info.value.detail


class TestPaymentVerification:
    """Test payment verification and listing activation."""
    
    @pytest.mark.asyncio
    async def test_verify_payment_success(self, db: Session):
        """Test successful payment verification."""
        # Create test data
        user, seller = _make_seller(db)
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="Mahindra",
            model="Thar",
            manufacturing_year=2022,
            registration_year=2022,
            fuel_type="DIESEL",
            transmission="MANUAL",
            kilometers_driven=10000,
            location="Pune",
            selling_price=Decimal("1500000.00"),
            listing_status=ListingStatus.PENDING_APPROVAL,
            seller=seller
        )
        transaction = PaymentTransaction(
            id=1,
            user_id=1,
            transaction_type=TransactionType.SELLER_ADVANCE,
            amount=Decimal("150000.00"),
            gateway_order_id="order_test123",
            payment_status=TransactionStatus.PENDING
        )
        seller_advance = SellerAdvance(
            vehicle_id=1,
            seller_id=1,
            advance_percentage=10,
            selling_price=Decimal("1500000.00"),
            advance_amount=Decimal("150000.00"),
            payment_reference="order_test123",
            payment_status=PaymentStatus.PENDING
        )
        vehicle.seller_advance = seller_advance
        
        db.add_all([user, seller, vehicle, transaction, seller_advance])
        db.flush()
        
        # Mock notification service
        with patch('app.services.financial_service.NotificationService') as mock_notif:
            mock_notif_instance = AsyncMock()
            mock_notif.return_value = mock_notif_instance
            
            # Verify payment
            service = FinancialService(db)
            signature = hmac.new(
                b"test_secret",
                b"order_test123|pay_test456",
                hashlib.sha256,
            ).hexdigest()

            with patch('app.core.config.settings.RAZORPAY_KEY_SECRET', 'test_secret'):
                result = await service.verify_payment(
                    razorpay_order_id="order_test123",
                    razorpay_payment_id="pay_test456",
                    razorpay_signature=signature,
                    seller_id=1
                )
        
        # Assertions
        assert result.success is True
        assert result.vehicle_id == 1
        assert result.vehicle_status == "ACTIVE"
        assert result.initial_advance == Decimal("150000.00")
        assert result.remaining_balance == Decimal("150000.00")
        
        # Check vehicle activated
        db.refresh(vehicle)
        assert vehicle.listing_status == ListingStatus.ACTIVE
        assert vehicle.activated_at is not None
        
        # Check seller balance created
        seller_balance = db.query(SellerBalance).filter_by(vehicle_id=1).first()
        assert seller_balance is not None
        assert seller_balance.initial_advance == Decimal("150000.00")
        assert seller_balance.remaining_balance == Decimal("150000.00")
        
        # Check transaction updated
        db.refresh(transaction)
        assert transaction.payment_status == TransactionStatus.COMPLETED
        assert transaction.gateway_payment_id == "pay_test456"
    
    @pytest.mark.asyncio
    async def test_verify_payment_wrong_owner(self, db: Session):
        """Test that verifying payment for wrong owner fails."""
        # Create test data
        user, seller = _make_seller(db)
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="Tata",
            model="Nexon",
            manufacturing_year=2021,
            registration_year=2021,
            fuel_type="PETROL",
            transmission="MANUAL",
            kilometers_driven=25000,
            location="Mumbai",
            selling_price=Decimal("1000000.00"),
            listing_status=ListingStatus.PENDING_APPROVAL,
            seller=seller
        )
        transaction = PaymentTransaction(
            id=1,
            user_id=1,
            transaction_type=TransactionType.SELLER_ADVANCE,
            amount=Decimal("100000.00"),
            gateway_order_id="order_test789",
            payment_status=TransactionStatus.PENDING
        )
        seller_advance = SellerAdvance(
            vehicle_id=1,
            seller_id=1,
            advance_percentage=10,
            selling_price=Decimal("1000000.00"),
            advance_amount=Decimal("100000.00"),
            payment_reference="order_test789",
            payment_status=PaymentStatus.PENDING
        )
        
        db.add_all([user, seller, vehicle, transaction, seller_advance])
        db.flush()
        
        # Try to verify with wrong seller_id
        service = FinancialService(db)
        
        with pytest.raises(HTTPException) as exc_info:
            await service.verify_payment(
                razorpay_order_id="order_test789",
                razorpay_payment_id="pay_test999",
                razorpay_signature="signature_test",
                seller_id=999  # Wrong seller
            )
        
        assert exc_info.value.status_code == 403


class TestMonthlyCharges:
    """Test monthly charge processing."""
    
    @pytest.mark.asyncio
    async def test_process_monthly_charge_success(self, db: Session):
        """Test successful monthly charge deduction."""
        # Create test data
        user, seller = _make_seller(db)
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="Kia",
            model="Seltos",
            manufacturing_year=2021,
            registration_year=2021,
            fuel_type="PETROL",
            transmission="AUTOMATIC",
            kilometers_driven=18000,
            location="Delhi",
            selling_price=Decimal("1200000.00"),
            listing_status=ListingStatus.ACTIVE,
            seller=seller
        )
        seller_balance = SellerBalance(
            vehicle_id=1,
            seller_id=1,
            initial_advance=Decimal("120000.00"),
            total_deductions=Decimal("0.00"),
            remaining_balance=Decimal("120000.00")
        )
        vehicle.seller_balance = seller_balance
        
        db.add_all([user, seller, vehicle, seller_balance])
        db.flush()
        
        # Mock notification service
        with patch('app.services.financial_service.NotificationService') as mock_notif:
            mock_notif_instance = AsyncMock()
            mock_notif.return_value = mock_notif_instance
            
            # Process monthly charge
            service = FinancialService(db)
            result = await service.process_monthly_charge(
                vehicle_id=1,
                charge_month=12,
                charge_year=2026
            )
        
        # Assertions
        assert result.charge.charge_amount == Decimal("12000.00")  # 1% of 1.2M
        assert result.remaining_balance == Decimal("108000.00")  # 120k - 12k
        
        # Check database updated
        db.refresh(seller_balance)
        assert seller_balance.total_deductions == Decimal("12000.00")
        assert seller_balance.remaining_balance == Decimal("108000.00")
        
        # Check monthly charge record created
        charge_record = db.query(MonthlyCharge).filter_by(vehicle_id=1).first()
        assert charge_record is not None
        assert charge_record.charge_amount == Decimal("12000.00")
        assert charge_record.charge_month == 12
        assert charge_record.charge_year == 2026
    
    @pytest.mark.asyncio
    async def test_process_monthly_charge_duplicate(self, db: Session):
        """Test that duplicate monthly charge is prevented."""
        # Create test data
        user, seller = _make_seller(db)
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="MG",
            model="Hector",
            manufacturing_year=2021,
            registration_year=2021,
            fuel_type="PETROL",
            transmission="AUTOMATIC",
            kilometers_driven=20000,
            location="Mumbai",
            selling_price=Decimal("1400000.00"),
            listing_status=ListingStatus.ACTIVE,
            seller=seller
        )
        seller_balance = SellerBalance(
            vehicle_id=1,
            seller_id=1,
            initial_advance=Decimal("140000.00"),
            total_deductions=Decimal("14000.00"),
            remaining_balance=Decimal("126000.00")
        )
        # Existing charge for same month
        existing_charge = MonthlyCharge(
            vehicle_id=1,
            seller_id=1,
            charge_month=11,
            charge_year=2026,
            charge_amount=Decimal("14000.00"),
            charge_basis="SELLING_PRICE"
        )
        
        db.add_all([user, seller, vehicle, seller_balance, existing_charge])
        db.flush()
        
        # Try to charge same month again
        service = FinancialService(db)
        
        with pytest.raises(HTTPException) as exc_info:
            await service.process_monthly_charge(
                vehicle_id=1,
                charge_month=11,
                charge_year=2026
            )
        
        assert exc_info.value.status_code == 400
        assert "already charged" in exc_info.value.detail.lower()
    
    @pytest.mark.asyncio
    async def test_process_monthly_charge_insufficient_balance(self, db: Session):
        """Test that listing expires when balance is insufficient."""
        # Create test data
        user, seller = _make_seller(db)
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="Renault",
            model="Duster",
            manufacturing_year=2020,
            registration_year=2020,
            fuel_type="DIESEL",
            transmission="MANUAL",
            kilometers_driven=40000,
            location="Pune",
            selling_price=Decimal("1000000.00"),
            listing_status=ListingStatus.ACTIVE,
            seller=seller
        )
        seller_balance = SellerBalance(
            vehicle_id=1,
            seller_id=1,
            initial_advance=Decimal("100000.00"),
            total_deductions=Decimal("95000.00"),
            remaining_balance=Decimal("5000.00")  # Less than monthly charge
        )
        vehicle.seller_balance = seller_balance
        
        db.add_all([user, seller, vehicle, seller_balance])
        db.flush()
        
        # Mock notification service
        with patch('app.services.financial_service.NotificationService') as mock_notif:
            mock_notif_instance = AsyncMock()
            mock_notif.return_value = mock_notif_instance
            
            # Try to process charge
            service = FinancialService(db)
            
            with pytest.raises(HTTPException) as exc_info:
                await service.process_monthly_charge(
                    vehicle_id=1,
                    charge_month=10,
                    charge_year=2026
                )
        
        assert exc_info.value.status_code == 400
        assert "insufficient balance" in exc_info.value.detail.lower()
        
        # Check vehicle expired
        db.refresh(vehicle)
        assert vehicle.listing_status == ListingStatus.EXPIRED


class TestVehicleBalance:
    """Test vehicle balance retrieval."""
    
    def test_get_vehicle_balance(self, db: Session):
        """Test getting vehicle balance information."""
        # Create test data
        _, seller = _make_seller(db)
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="Volkswagen",
            model="Polo",
            manufacturing_year=2020,
            registration_year=2020,
            fuel_type="PETROL",
            transmission="MANUAL",
            kilometers_driven=30000,
            location="Mumbai",
            selling_price=Decimal("800000.00"),
            listing_status=ListingStatus.ACTIVE,
            seller=seller
        )
        seller_balance = SellerBalance(
            vehicle_id=1,
            seller_id=1,
            initial_advance=Decimal("80000.00"),
            total_deductions=Decimal("24000.00"),
            remaining_balance=Decimal("56000.00")
        )
        # Add some charge history
        charges = [
            MonthlyCharge(vehicle_id=1, seller_id=1, charge_month=9, charge_year=2026, charge_amount=Decimal("8000.00"), charge_basis="SELLING_PRICE"),
            MonthlyCharge(vehicle_id=1, seller_id=1, charge_month=10, charge_year=2026, charge_amount=Decimal("8000.00"), charge_basis="SELLING_PRICE"),
            MonthlyCharge(vehicle_id=1, seller_id=1, charge_month=11, charge_year=2026, charge_amount=Decimal("8000.00"), charge_basis="SELLING_PRICE"),
        ]
        
        db.add_all([seller, vehicle, seller_balance] + charges)
        db.flush()
        
        # Get balance
        service = FinancialService(db)
        result = service.get_vehicle_balance(vehicle_id=1, seller_id=1)
        
        # Assertions
        assert result.vehicle_id == 1
        assert result.initial_advance == Decimal("80000.00")
        assert result.total_deductions == Decimal("24000.00")
        assert result.remaining_balance == Decimal("56000.00")
        assert result.total_months_charged == 3
        assert result.last_charged_month == 11
        assert result.last_charged_year == 2026
        assert result.monthly_charge_amount == Decimal("8000.00")
        assert result.estimated_months_remaining == 7  # 56k / 8k
    
    def test_get_vehicle_balance_wrong_owner(self, db: Session):
        """Test that getting balance for wrong owner fails."""
        # Create test data
        _, seller = _make_seller(db)
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="Skoda",
            model="Rapid",
            manufacturing_year=2020,
            registration_year=2020,
            fuel_type="PETROL",
            transmission="MANUAL",
            kilometers_driven=28000,
            location="Delhi",
            selling_price=Decimal("900000.00"),
            listing_status=ListingStatus.ACTIVE,
            seller=seller
        )
        seller_balance = SellerBalance(
            vehicle_id=1,
            seller_id=1,
            initial_advance=Decimal("90000.00"),
            total_deductions=Decimal("0.00"),
            remaining_balance=Decimal("90000.00")
        )
        
        db.add_all([seller, vehicle, seller_balance])
        db.flush()
        
        # Try with wrong seller_id
        service = FinancialService(db)
        
        with pytest.raises(HTTPException) as exc_info:
            service.get_vehicle_balance(vehicle_id=1, seller_id=999)
        
        assert exc_info.value.status_code == 403


class TestBatchProcessing:
    """Test batch monthly charge processing."""
    
    @pytest.mark.asyncio
    async def test_batch_processing_dry_run(self, db: Session):
        """Test batch processing in dry run mode."""
        # Create test data for multiple vehicles
        user, seller = _make_seller(db)
        
        vehicles_data = [
            (1, "Toyota", "Innova", Decimal("2000000.00"), Decimal("200000.00")),
            (2, "Honda", "City", Decimal("1500000.00"), Decimal("150000.00")),
            (3, "Ford", "Ecosport", Decimal("1200000.00"), Decimal("120000.00")),
        ]
        
        for vid, brand, model, price, balance in vehicles_data:
            vehicle = Vehicle(
                id=vid,
                seller_id=1,
                brand=brand,
                model=model,
                manufacturing_year=2021,
                registration_year=2021,
                fuel_type="PETROL",
                transmission="MANUAL",
                kilometers_driven=20000,
                location="Mumbai",
                selling_price=price,
                listing_status=ListingStatus.ACTIVE,
                seller=seller
            )
            seller_balance = SellerBalance(
                vehicle_id=vid,
                seller_id=1,
                initial_advance=balance,
                total_deductions=Decimal("0.00"),
                remaining_balance=balance
            )
            vehicle.seller_balance = seller_balance
            db.add_all([vehicle, seller_balance])
        
        db.add(user)
        db.add(seller)
        db.flush()
        
        # Process in dry run mode
        service = FinancialService(db)
        results = await service.process_monthly_charges_batch(
            charge_month=12,
            charge_year=2026,
            dry_run=True
        )
        
        # Assertions
        assert len(results) == 3
        assert all(r.success for r in results)
        assert results[0].charge_amount == Decimal("20000.00")  # 1% of 2M
        assert results[1].charge_amount == Decimal("15000.00")  # 1% of 1.5M
        assert results[2].charge_amount == Decimal("12000.00")  # 1% of 1.2M
        
        # Check no actual charges created (dry run)
        charges_count = db.query(MonthlyCharge).count()
        assert charges_count == 0
        
        # Check balances unchanged
        balance1 = db.query(SellerBalance).filter_by(vehicle_id=1).first()
        assert balance1.remaining_balance == Decimal("200000.00")


class TestMonthlyChargeAdminEndpoint:
    """Regression: the admin batch endpoint returned 500 (response schema mismatch)
    and must never deduct the same month twice."""

    def test_endpoint_charges_once_per_month(self, client, db: Session, auth_headers_admin):
        from app.models.financial import MonthlyCharge, SellerBalance
        user = User(id=901, email="mc-seller@test.com", password_hash="hashed", role=UserRole.SELLER)
        seller = SellerProfile(id=901, user_id=901, full_name="MC Seller", phone="9876500901",
                               city="Chennai", state="TN", user=user)
        vehicle = Vehicle(id=901, seller_id=901, brand="Maruti", model="Swift", manufacturing_year=2021,
                          registration_year=2021, fuel_type="PETROL", transmission="MANUAL",
                          kilometers_driven=10000, location="Chennai", selling_price=Decimal("600000.00"),
                          listing_status=ListingStatus.ACTIVE, seller=seller)
        bal = SellerBalance(vehicle_id=901, seller_id=901, initial_advance=Decimal("60000.00"),
                            total_deductions=Decimal("0.00"), remaining_balance=Decimal("60000.00"))
        vehicle.seller_balance = bal
        db.add_all([user, seller, vehicle, bal])
        db.commit()

        body = {"charge_month": 11, "charge_year": 2026}
        first = client.post("/api/v1/payments/admin/monthly-charges/process", json=body, headers=auth_headers_admin)
        assert first.status_code == 200, first.text
        j = first.json()
        assert j["successful_charges"] >= 1
        assert "message" in j and "total_vehicles_processed" in j

        second = client.post("/api/v1/payments/admin/monthly-charges/process", json=body, headers=auth_headers_admin)
        assert second.status_code == 200, second.text

        db.expire_all()
        assert db.query(MonthlyCharge).filter_by(vehicle_id=901, charge_month=11, charge_year=2026).count() == 1
        assert db.query(SellerBalance).filter_by(vehicle_id=901).one().remaining_balance == Decimal("54000.00")


class TestExpiryReason:
    """Spec §11: expiry reason, expiry time and remaining balance are retrievable."""

    async def test_expiry_records_reason(self, db: Session):
        from app.models.financial import SellerBalance
        user = User(id=951, email="exp-seller@test.com", password_hash="hashed", role=UserRole.SELLER)
        seller = SellerProfile(id=951, user_id=951, full_name="Exp Seller", phone="9876500951",
                               city="Chennai", state="TN", user=user)
        vehicle = Vehicle(id=951, seller_id=951, brand="Hyundai", model="i20", manufacturing_year=2020,
                          registration_year=2020, fuel_type="PETROL", transmission="MANUAL",
                          kilometers_driven=10000, location="Chennai", selling_price=Decimal("700000.00"),
                          listing_status=ListingStatus.ACTIVE, seller=seller)
        bal = SellerBalance(vehicle_id=951, seller_id=951, initial_advance=Decimal("70000.00"),
                            total_deductions=Decimal("66000.00"), remaining_balance=Decimal("4000.00"))
        vehicle.seller_balance = bal
        db.add_all([user, seller, vehicle, bal]); db.commit()

        results = await FinancialService(db).process_monthly_charges_batch(charge_month=10, charge_year=2026)
        assert results and results[0].success is False
        db.refresh(vehicle)
        assert vehicle.listing_status == ListingStatus.EXPIRED
        assert vehicle.expired_at is not None
        assert "Advance balance exhausted" in vehicle.status_reason
