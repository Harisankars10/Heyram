"""
Tests for Financial Service

Tests advance payments, monthly charges, balance management, and listing expiry.
"""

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
from app.models.payment import PaymentTransaction, TransactionStatus
from app.models.user import User, UserRole


class TestAdvanceCalculation:
    """Test advance payment calculation."""
    
    def test_calculate_advance_10_percent(self, db: Session):
        """Test advance calculation with 10% (default)."""
        # Create test data
        seller = SellerProfile(id=1, user_id=1, business_name="Test Seller")
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="Toyota",
            model="Camry",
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
        seller = SellerProfile(id=1, user_id=1, business_name="Test Seller")
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="BMW",
            model="X5",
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
        seller = SellerProfile(id=1, user_id=1, business_name="Test Seller")
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="Honda",
            model="Civic",
            selling_price=Decimal("800000.00"),
            listing_status=ListingStatus.ACTIVE,
            seller=seller
        )
        seller_advance = SellerAdvance(
            vehicle_id=1,
            seller_id=1,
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
        seller = SellerProfile(id=1, user_id=1, business_name="Test Seller")
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="Nissan",
            model="Altima",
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
        seller = SellerProfile(id=1, user_id=1, business_name="Test Seller")
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="Maruti",
            model="Swift",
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
        seller = SellerProfile(id=1, user_id=1, business_name="Test Seller")
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="Hyundai",
            model="Creta",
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
        user = User(id=1, email="seller@test.com", role=UserRole.SELLER)
        seller = SellerProfile(id=1, user_id=1, business_name="Test Seller", user=user)
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="Mahindra",
            model="Thar",
            selling_price=Decimal("1500000.00"),
            listing_status=ListingStatus.PENDING_APPROVAL,
            seller=seller
        )
        transaction = PaymentTransaction(
            id=1,
            user_id=1,
            amount=Decimal("150000.00"),
            gateway_order_id="order_test123",
            payment_status=TransactionStatus.PENDING
        )
        seller_advance = SellerAdvance(
            vehicle_id=1,
            seller_id=1,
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
            
            with patch('app.core.config.settings.RAZORPAY_KEY_SECRET', None):  # Skip signature check
                result = await service.verify_payment(
                    razorpay_order_id="order_test123",
                    razorpay_payment_id="pay_test456",
                    razorpay_signature="signature_test",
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
        user = User(id=1, email="seller@test.com", role=UserRole.SELLER)
        seller = SellerProfile(id=1, user_id=1, business_name="Test Seller", user=user)
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="Tata",
            model="Nexon",
            selling_price=Decimal("1000000.00"),
            listing_status=ListingStatus.PENDING_APPROVAL,
            seller=seller
        )
        transaction = PaymentTransaction(
            id=1,
            user_id=1,
            amount=Decimal("100000.00"),
            gateway_order_id="order_test789",
            payment_status=TransactionStatus.PENDING
        )
        seller_advance = SellerAdvance(
            vehicle_id=1,
            seller_id=1,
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
        user = User(id=1, email="seller@test.com", role=UserRole.SELLER)
        seller = SellerProfile(id=1, user_id=1, business_name="Test Seller", user=user)
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="Kia",
            model="Seltos",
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
        user = User(id=1, email="seller@test.com", role=UserRole.SELLER)
        seller = SellerProfile(id=1, user_id=1, business_name="Test Seller", user=user)
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="MG",
            model="Hector",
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
            charge_amount=Decimal("14000.00")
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
        user = User(id=1, email="seller@test.com", role=UserRole.SELLER)
        seller = SellerProfile(id=1, user_id=1, business_name="Test Seller", user=user)
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="Renault",
            model="Duster",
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
        seller = SellerProfile(id=1, user_id=1, business_name="Test Seller")
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="Volkswagen",
            model="Polo",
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
            MonthlyCharge(vehicle_id=1, seller_id=1, charge_month=9, charge_year=2026, charge_amount=Decimal("8000.00")),
            MonthlyCharge(vehicle_id=1, seller_id=1, charge_month=10, charge_year=2026, charge_amount=Decimal("8000.00")),
            MonthlyCharge(vehicle_id=1, seller_id=1, charge_month=11, charge_year=2026, charge_amount=Decimal("8000.00")),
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
        seller = SellerProfile(id=1, user_id=1, business_name="Test Seller")
        vehicle = Vehicle(
            id=1,
            seller_id=1,
            brand="Skoda",
            model="Rapid",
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
        user = User(id=1, email="seller@test.com", role=UserRole.SELLER)
        seller = SellerProfile(id=1, user_id=1, business_name="Test Seller", user=user)
        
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


# Interview Explanation:
# ---------------------
# 
# Financial Tests Structure:
# 
# 1. Test Classes by Feature:
#    - TestAdvanceCalculation: Advance payment calculations
#    - TestPaymentOrder: Razorpay order creation
#    - TestPaymentVerification: Payment verification and activation
#    - TestMonthlyCharges: Monthly charge deductions
#    - TestVehicleBalance: Balance information retrieval
#    - TestBatchProcessing: Batch monthly charge processing
# 
# 2. Test Naming Convention:
#    test_<feature>_<scenario>
#    - test_calculate_advance_10_percent
#    - test_verify_payment_success
#    - test_process_monthly_charge_insufficient_balance
#    
#    Clear, descriptive, self-documenting
# 
# 3. Test Data Setup:
#    Each test creates its own data:
#    - User, Seller, Vehicle
#    - SellerAdvance, SellerBalance
#    - PaymentTransaction
#    
#    Isolated, independent, repeatable
# 
# 4. Mocking Strategy:
#    @patch for external services:
#    - Razorpay client
#    - Notification service
#    
#    Why mock?
#    - No real Razorpay calls
#    - No real notifications sent
#    - Fast, deterministic tests
# 
# 5. Async Tests:
#    @pytest.mark.asyncio for async methods:
#    - await service.verify_payment()
#    - await service.process_monthly_charge()
#    
#    Required for async/await syntax
# 
# 6. HTTPException Testing:
#    with pytest.raises(HTTPException) as exc_info:
#        # Code that should raise
#    
#    assert exc_info.value.status_code == 400
#    assert "error message" in exc_info.value.detail
#    
#    Validates error handling
# 
# 7. Database Assertions:
#    After operation, check database state:
#    - db.refresh(vehicle)
#    - assert vehicle.listing_status == ListingStatus.ACTIVE
#    
#    Ensures data persisted correctly
# 
# 8. Edge Cases Tested:
#    - Already paid vehicles
#    - Wrong owner access
#    - Duplicate charges
#    - Insufficient balance
#    - Invalid vehicle status
#    
#    Comprehensive coverage
# 
# 9. Business Logic Validation:
#    - 10% advance = correct amount
#    - 1% monthly charge = correct amount
#    - Balance calculations accurate
#    - Expiry when balance exhausted
#    
#    Validates core requirements
# 
# 10. Decimal Precision:
#     All amounts use Decimal:
#     - Decimal("100000.00")
#     - No float arithmetic errors
#     - Financial accuracy critical
# 
# Running Tests:
# -------------
# 
# All financial tests:
# pytest backend/tests/test_financial.py -v
# 
# Specific test class:
# pytest backend/tests/test_financial.py::TestAdvanceCalculation -v
# 
# Specific test:
# pytest backend/tests/test_financial.py::TestAdvanceCalculation::test_calculate_advance_10_percent -v
# 
# With coverage:
# pytest backend/tests/test_financial.py --cov=app.services.financial_service --cov-report=html
# 
# Expected Results:
# - All tests pass
# - 80%+ code coverage
# - Fast execution (< 5 seconds)
