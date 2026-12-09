"""
Financial Service

Handles seller advance payments, monthly charges, and balance management.
Integrates with Razorpay payment gateway.
"""

from sqlalchemy.orm import Session
from sqlalchemy import and_, func
from fastapi import HTTPException, status
from typing import Optional, Tuple
from decimal import Decimal
from datetime import datetime, timedelta
import hmac
import hashlib
import logging

from app.models.vehicle import Vehicle, ListingStatus
from app.models.seller import SellerProfile
from app.models.financial import SellerAdvance, MonthlyCharge, SellerBalance, PaymentStatus
from app.models.payment import PaymentTransaction, TransactionType, TransactionStatus
from app.models.user import User
from app.schemas.payment import (
    AdvanceCalculationResponse,
    PaymentOrderResponse,
    PaymentVerificationResponse,
    MonthlyChargeResponse,
    VehicleBalanceInfo,
    MonthlyChargeBatchResult,
)
from app.core.config import settings
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)


class FinancialService:
    """
    Service for financial operations.
    
    Handles:
    - Advance payment calculation
    - Razorpay payment order creation
    - Payment verification
    - Vehicle listing activation
    - Monthly charge calculation and deduction
    - Balance management
    - Listing expiry
    """
    
    def __init__(self, db: Session):
        self.db = db
    
    # ========== ADVANCE PAYMENT METHODS ==========
    
    def calculate_advance(
        self,
        vehicle_id: int,
        seller_id: int,
        advance_percentage: int = None
    ) -> AdvanceCalculationResponse:
        """
        Calculate advance amount for a vehicle.
        
        Args:
            vehicle_id: Vehicle ID
            seller_id: Seller ID (for ownership verification)
            advance_percentage: Percentage (10-12%), defaults to config
        
        Returns:
            AdvanceCalculationResponse with calculation details
        
        Raises:
            HTTPException: If vehicle not found or not owned by seller
        """
        
        # Get vehicle and verify ownership
        vehicle = self._get_vehicle_and_verify_owner(vehicle_id, seller_id)
        
        # Check if already paid
        if vehicle.seller_advance and vehicle.seller_advance.payment_status == PaymentStatus.COMPLETED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Advance already paid for this vehicle"
            )
        
        # Use provided percentage or default from config
        if advance_percentage is None:
            advance_percentage = settings.SELLER_ADVANCE_PERCENTAGE
        
        # Calculate advance amount
        selling_price = vehicle.selling_price
        advance_amount = (selling_price * advance_percentage) / 100
        
        # Calculate monthly charge
        monthly_charge_percentage = settings.MONTHLY_CHARGE_PERCENTAGE
        monthly_charge_amount = (selling_price * monthly_charge_percentage) / 100
        
        # Estimate how many months the advance will last
        estimated_months = int(advance_amount / monthly_charge_amount) if monthly_charge_amount > 0 else 0
        
        return AdvanceCalculationResponse(
            vehicle_id=vehicle_id,
            selling_price=selling_price,
            advance_percentage=advance_percentage,
            advance_amount=advance_amount,
            monthly_charge_percentage=monthly_charge_percentage,
            monthly_charge_amount=monthly_charge_amount,
            estimated_months=estimated_months,
        )
    
    def create_payment_order(
        self,
        vehicle_id: int,
        seller_id: int,
        advance_percentage: int = None
    ) -> PaymentOrderResponse:
        """
        Create Razorpay payment order for advance payment.
        
        In production: Creates actual Razorpay order
        In development (without keys): Returns mock order
        
        Args:
            vehicle_id: Vehicle ID
            seller_id: Seller ID (for ownership verification)
            advance_percentage: Percentage (10-12%), defaults to config
        
        Returns:
            PaymentOrderResponse with Razorpay order details
        
        Raises:
            HTTPException: If vehicle not found, not owned, or already paid
        """
        
        # Calculate advance
        calculation = self.calculate_advance(vehicle_id, seller_id, advance_percentage)
        
        # Get vehicle
        vehicle = self._get_vehicle_and_verify_owner(vehicle_id, seller_id)
        
        # Check vehicle status - must be PENDING_APPROVAL
        if vehicle.listing_status != ListingStatus.PENDING_APPROVAL:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Vehicle must be PENDING_APPROVAL status to pay advance. Current status: {vehicle.listing_status}"
            )
        
        # Create payment transaction record
        transaction = PaymentTransaction(
            user_id=vehicle.seller.user_id,
            transaction_type=TransactionType.SELLER_ADVANCE,
            amount=calculation.advance_amount,
            currency="INR",
            payment_gateway="RAZORPAY",
            payment_status=TransactionStatus.PENDING,
            description=f"Seller advance payment for vehicle #{vehicle_id}",
        )
        self.db.add(transaction)
        self.db.flush()
        
        # Create or update SellerAdvance record
        seller_advance = vehicle.seller_advance
        if seller_advance:
            # Update existing record
            seller_advance.advance_percentage = calculation.advance_percentage
            seller_advance.selling_price = calculation.selling_price
            seller_advance.advance_amount = calculation.advance_amount
            seller_advance.payment_status = PaymentStatus.PENDING
        else:
            # Create new record
            seller_advance = SellerAdvance(
                seller_id=seller_id,
                vehicle_id=vehicle_id,
                advance_percentage=calculation.advance_percentage,
                selling_price=calculation.selling_price,
                advance_amount=calculation.advance_amount,
                payment_status=PaymentStatus.PENDING,
            )
            self.db.add(seller_advance)
        
        self.db.flush()
        
        # Create Razorpay order
        try:
            if settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET:
                # Production: Use actual Razorpay
                import razorpay
                client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
                
                order_data = {
                    "amount": int(calculation.advance_amount * 100),  # Amount in paise
                    "currency": "INR",
                    "receipt": f"advance_{vehicle_id}_{transaction.id}",
                    "notes": {
                        "vehicle_id": vehicle_id,
                        "seller_id": seller_id,
                        "transaction_id": transaction.id,
                    }
                }
                
                razorpay_order = client.order.create(data=order_data)
                order_id = razorpay_order["id"]
                
                logger.info(f"Created Razorpay order {order_id} for vehicle {vehicle_id}")
            else:
                # Development: Mock order ID
                order_id = f"order_mock_{vehicle_id}_{transaction.id}"
                logger.info(f"Created mock order {order_id} for vehicle {vehicle_id} (no Razorpay keys configured)")
        
        except Exception as e:
            logger.error(f"Failed to create Razorpay order: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to create payment order: {str(e)}"
            )
        
        # Update transaction with order ID
        transaction.gateway_order_id = order_id
        
        # Update seller_advance with payment reference
        seller_advance.payment_reference = order_id
        
        self.db.commit()
        
        return PaymentOrderResponse(
            order_id=order_id,
            amount=calculation.advance_amount,
            currency="INR",
            razorpay_key_id=settings.RAZORPAY_KEY_ID or "rzp_test_mock_key",
            vehicle_id=vehicle_id,
            seller_id=seller_id,
        )
    
    async def verify_payment(
        self,
        razorpay_order_id: str,
        razorpay_payment_id: str,
        razorpay_signature: str,
        seller_id: int
    ) -> PaymentVerificationResponse:
        """
        Verify Razorpay payment and activate vehicle listing.
        
        Steps:
        1. Verify Razorpay signature
        2. Update payment transaction
        3. Update seller advance
        4. Create seller balance
        5. Activate vehicle listing
        
        Args:
            razorpay_order_id: Razorpay order ID
            razorpay_payment_id: Razorpay payment ID
            razorpay_signature: Razorpay signature (for verification)
            seller_id: Seller ID (for ownership verification)
        
        Returns:
            PaymentVerificationResponse with activation details
        
        Raises:
            HTTPException: If signature invalid or payment not found
        """
        
        # Find payment transaction by order ID
        transaction = self.db.query(PaymentTransaction).filter(
            PaymentTransaction.gateway_order_id == razorpay_order_id
        ).first()
        
        if not transaction:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Payment order not found"
            )
        
        # Find seller advance
        seller_advance = self.db.query(SellerAdvance).filter(
            SellerAdvance.payment_reference == razorpay_order_id
        ).first()
        
        if not seller_advance:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Seller advance record not found"
            )
        
        # Verify ownership
        if seller_advance.seller_id != seller_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to verify this payment"
            )
        
        # Get vehicle
        vehicle = seller_advance.vehicle
        
        # Verify signature (CRITICAL SECURITY CHECK)
        if settings.RAZORPAY_KEY_SECRET:
            expected_signature = self._generate_razorpay_signature(
                razorpay_order_id,
                razorpay_payment_id,
                settings.RAZORPAY_KEY_SECRET
            )
            
            if razorpay_signature != expected_signature:
                # Signature mismatch - potential fraud
                logger.warning(f"Payment signature mismatch for order {razorpay_order_id}")
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Payment verification failed. Invalid signature."
                )
        else:
            # Development mode: skip signature verification
            logger.info(f"Skipping signature verification (no Razorpay secret configured)")
        
        # Update payment transaction
        transaction.gateway_payment_id = razorpay_payment_id
        transaction.gateway_signature = razorpay_signature
        transaction.payment_status = TransactionStatus.COMPLETED
        transaction.paid_at = datetime.utcnow()
        
        # Update seller advance
        seller_advance.payment_status = PaymentStatus.COMPLETED
        seller_advance.paid_at = datetime.utcnow()
        
        # Create or update seller balance
        seller_balance = vehicle.seller_balance
        if seller_balance:
            # Update existing balance
            seller_balance.initial_advance = seller_advance.advance_amount
            seller_balance.remaining_balance = seller_advance.advance_amount
            seller_balance.total_deductions = Decimal("0.00")
        else:
            # Create new balance
            seller_balance = SellerBalance(
                vehicle_id=vehicle.id,
                seller_id=seller_id,
                initial_advance=seller_advance.advance_amount,
                total_deductions=Decimal("0.00"),
                remaining_balance=seller_advance.advance_amount,
            )
            self.db.add(seller_balance)
        
        # Activate vehicle listing
        vehicle.listing_status = ListingStatus.ACTIVE
        vehicle.activated_at = datetime.utcnow()
        
        self.db.commit()
        
        logger.info(f"Payment verified and vehicle {vehicle.id} activated for seller {seller_id}")
        
        # Send notification to seller
        notification_service = NotificationService(self.db)
        try:
            # Get user_id from seller
            user = self.db.query(User).join(SellerProfile).filter(
                SellerProfile.id == seller_id
            ).first()
            
            if user:
                await notification_service.notify_payment_success(
                    user_id=user.id,
                    payment_id=transaction.id,
                    amount=float(seller_advance.advance_amount),
                    payment_type="Advance Payment"
                )
                
                await notification_service.notify_vehicle_approved(
                    user_id=user.id,
                    vehicle_id=vehicle.id,
                    vehicle_title=f"{vehicle.brand} {vehicle.model}"
                )
        except Exception as e:
            # Don't fail payment verification if notification fails
            logger.warning(f"Failed to send notification: {e}")
        
        return PaymentVerificationResponse(
            success=True,
            message="Payment verified successfully. Vehicle listing is now ACTIVE.",
            transaction_id=transaction.id,
            payment_id=razorpay_payment_id,
            vehicle_id=vehicle.id,
            vehicle_status=vehicle.listing_status.value,
            activated_at=vehicle.activated_at,
            initial_advance=seller_balance.initial_advance,
            remaining_balance=seller_balance.remaining_balance,
        )
    
    # ========== MONTHLY CHARGE METHODS ==========
    
    async def process_monthly_charge(
        self,
        vehicle_id: int,
        charge_month: int,
        charge_year: int
    ) -> MonthlyChargeResponse:
        """
        Process monthly charge for a single vehicle.
        
        Args:
            vehicle_id: Vehicle ID
            charge_month: Month (1-12)
            charge_year: Year (e.g., 2026)
        
        Returns:
            MonthlyChargeResponse with charge details
        
        Raises:
            HTTPException: If vehicle not found, not active, or already charged
        """
        
        # Get vehicle with balance
        vehicle = self.db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
        
        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Vehicle not found"
            )
        
        # Check if vehicle is ACTIVE
        if vehicle.listing_status != ListingStatus.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Vehicle is not ACTIVE. Current status: {vehicle.listing_status}"
            )
        
        # Check if already charged this month
        existing_charge = self.db.query(MonthlyCharge).filter(
            and_(
                MonthlyCharge.vehicle_id == vehicle_id,
                MonthlyCharge.charge_month == charge_month,
                MonthlyCharge.charge_year == charge_year
            )
        ).first()
        
        if existing_charge:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Vehicle already charged for {charge_month}/{charge_year}"
            )
        
        # Get seller balance
        seller_balance = vehicle.seller_balance
        
        if not seller_balance:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No seller balance found for vehicle"
            )
        
        # Calculate monthly charge
        charge_basis = settings.MONTHLY_CHARGE_BASIS
        if charge_basis == "SELLING_PRICE":
            charge_amount = (vehicle.selling_price * settings.MONTHLY_CHARGE_PERCENTAGE) / 100
        else:  # REMAINING_BALANCE
            charge_amount = (seller_balance.remaining_balance * settings.MONTHLY_CHARGE_PERCENTAGE) / 100
        
        # Check if sufficient balance
        if seller_balance.remaining_balance < charge_amount:
            # Insufficient balance - expire listing
            vehicle.listing_status = ListingStatus.EXPIRED
            self.db.commit()
            
            logger.info(f"Vehicle {vehicle_id} expired due to insufficient balance")
            
            # Send notification to seller
            notification_service = NotificationService(self.db)
            try:
                # Get user_id from seller
                user = self.db.query(User).join(SellerProfile).filter(
                    SellerProfile.id == vehicle.seller_id
                ).first()
                
                if user:
                    await notification_service.notify_listing_expired(
                        user_id=user.id,
                        vehicle_id=vehicle_id,
                        vehicle_title=f"{vehicle.brand} {vehicle.model}"
                    )
            except Exception as e:
                logger.warning(f"Failed to send notification: {e}")
            
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Insufficient balance. Vehicle listing expired. Balance: {seller_balance.remaining_balance}, Charge: {charge_amount}"
            )
        
        # Create monthly charge record
        monthly_charge = MonthlyCharge(
            vehicle_id=vehicle_id,
            seller_id=vehicle.seller_id,
            charge_month=charge_month,
            charge_year=charge_year,
            charge_amount=charge_amount,
            charge_basis=charge_basis,
            deducted_from_advance=True,
            payment_status=PaymentStatus.COMPLETED,
        )
        self.db.add(monthly_charge)
        
        # Update seller balance
        seller_balance.total_deductions += charge_amount
        seller_balance.remaining_balance -= charge_amount
        seller_balance.last_updated_at = datetime.utcnow()
        
        self.db.commit()
        
        logger.info(f"Monthly charge processed for vehicle {vehicle_id}: {charge_amount}")
        
        # Send notification to seller
        notification_service = NotificationService(self.db)
        try:
            # Get user_id from seller
            user = self.db.query(User).join(SellerProfile).filter(
                SellerProfile.id == vehicle.seller_id
            ).first()
            
            if user:
                await notification_service.notify_monthly_charge(
                    user_id=user.id,
                    vehicle_id=vehicle_id,
                    amount=float(charge_amount),
                    remaining_balance=float(seller_balance.remaining_balance)
                )
                
                # Check if balance is low (< 2 months remaining)
                monthly_charge_amount = (vehicle.selling_price * settings.MONTHLY_CHARGE_PERCENTAGE) / 100
                estimated_months_remaining = int(seller_balance.remaining_balance / monthly_charge_amount) if monthly_charge_amount > 0 else 0
                
                if estimated_months_remaining <= 2 and estimated_months_remaining > 0:
                    await notification_service.notify_balance_warning(
                        user_id=user.id,
                        vehicle_id=vehicle_id,
                        remaining_balance=float(seller_balance.remaining_balance),
                        days_remaining=estimated_months_remaining * 30
                    )
        except Exception as e:
            # Don't fail charge processing if notification fails
            logger.warning(f"Failed to send notification: {e}")
        
        # Build response
        from app.schemas.payment import MonthlyChargeInfo
        charge_info = MonthlyChargeInfo.model_validate(monthly_charge)
        
        return MonthlyChargeResponse(
            charge=charge_info,
            remaining_balance=seller_balance.remaining_balance,
        )
    
    def get_vehicle_balance(
        self,
        vehicle_id: int,
        seller_id: Optional[int] = None
    ) -> VehicleBalanceInfo:
        """
        Get current balance information for a vehicle.
        
        Args:
            vehicle_id: Vehicle ID
            seller_id: Optional seller ID for ownership verification
        
        Returns:
            VehicleBalanceInfo with balance and projection details
        
        Raises:
            HTTPException: If vehicle not found or not owned by seller
        """
        
        # Get vehicle
        vehicle = self.db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
        
        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Vehicle not found"
            )
        
        # Verify ownership if seller_id provided
        if seller_id and vehicle.seller_id != seller_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to view this vehicle's balance"
            )
        
        # Get seller balance
        seller_balance = vehicle.seller_balance
        
        if not seller_balance:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No balance record found for vehicle"
            )
        
        # Get charge history
        charges = self.db.query(MonthlyCharge).filter(
            MonthlyCharge.vehicle_id == vehicle_id
        ).order_by(MonthlyCharge.deducted_at.desc()).all()
        
        total_months_charged = len(charges)
        last_charge = charges[0] if charges else None
        
        # Calculate monthly charge amount
        charge_basis = settings.MONTHLY_CHARGE_BASIS
        if charge_basis == "SELLING_PRICE":
            monthly_charge_amount = (vehicle.selling_price * settings.MONTHLY_CHARGE_PERCENTAGE) / 100
        else:  # REMAINING_BALANCE
            monthly_charge_amount = (seller_balance.remaining_balance * settings.MONTHLY_CHARGE_PERCENTAGE) / 100
        
        # Estimate months remaining
        estimated_months_remaining = int(seller_balance.remaining_balance / monthly_charge_amount) if monthly_charge_amount > 0 else 0
        
        return VehicleBalanceInfo(
            vehicle_id=vehicle_id,
            initial_advance=seller_balance.initial_advance,
            total_deductions=seller_balance.total_deductions,
            remaining_balance=seller_balance.remaining_balance,
            total_months_charged=total_months_charged,
            last_charged_month=last_charge.charge_month if last_charge else None,
            last_charged_year=last_charge.charge_year if last_charge else None,
            monthly_charge_amount=monthly_charge_amount,
            estimated_months_remaining=estimated_months_remaining,
        )
    
    async def process_monthly_charges_batch(
        self,
        charge_month: int,
        charge_year: int,
        dry_run: bool = False
    ) -> list[MonthlyChargeBatchResult]:
        """
        Process monthly charges for all ACTIVE vehicles.
        
        Called by scheduled job on 1st of each month.
        
        Args:
            charge_month: Month (1-12)
            charge_year: Year (e.g., 2026)
            dry_run: If True, calculate but don't deduct
        
        Returns:
            List of MonthlyChargeBatchResult for each vehicle
        """
        
        # Find all ACTIVE vehicles with seller_balance
        vehicles = self.db.query(Vehicle).filter(
            Vehicle.listing_status == ListingStatus.ACTIVE
        ).all()
        
        results = []
        
        for vehicle in vehicles:
            try:
                if dry_run:
                    # Calculate only, don't deduct
                    seller_balance = vehicle.seller_balance
                    if not seller_balance:
                        results.append(MonthlyChargeBatchResult(
                            vehicle_id=vehicle.id,
                            seller_id=vehicle.seller_id,
                            charge_amount=Decimal("0.00"),
                            success=False,
                            message="No balance record found",
                        ))
                        continue
                    
                    # Calculate charge
                    charge_basis = settings.MONTHLY_CHARGE_BASIS
                    if charge_basis == "SELLING_PRICE":
                        charge_amount = (vehicle.selling_price * settings.MONTHLY_CHARGE_PERCENTAGE) / 100
                    else:
                        charge_amount = (seller_balance.remaining_balance * settings.MONTHLY_CHARGE_PERCENTAGE) / 100
                    
                    # Check balance
                    if seller_balance.remaining_balance >= charge_amount:
                        new_balance = seller_balance.remaining_balance - charge_amount
                        results.append(MonthlyChargeBatchResult(
                            vehicle_id=vehicle.id,
                            seller_id=vehicle.seller_id,
                            charge_amount=charge_amount,
                            success=True,
                            message=f"Would deduct {charge_amount} (dry run)",
                            remaining_balance=new_balance,
                        ))
                    else:
                        results.append(MonthlyChargeBatchResult(
                            vehicle_id=vehicle.id,
                            seller_id=vehicle.seller_id,
                            charge_amount=charge_amount,
                            success=False,
                            message=f"Would expire (insufficient balance: {seller_balance.remaining_balance})",
                            remaining_balance=seller_balance.remaining_balance,
                        ))
                else:
                    # Actually process charge
                    response = await self.process_monthly_charge(vehicle.id, charge_month, charge_year)
                    
                    results.append(MonthlyChargeBatchResult(
                        vehicle_id=vehicle.id,
                        seller_id=vehicle.seller_id,
                        charge_amount=response.charge.charge_amount,
                        success=True,
                        message="Charge deducted successfully",
                        remaining_balance=response.remaining_balance,
                    ))
            
            except HTTPException as e:
                results.append(MonthlyChargeBatchResult(
                    vehicle_id=vehicle.id,
                    seller_id=vehicle.seller_id,
                    charge_amount=Decimal("0.00"),
                    success=False,
                    message=e.detail,
                ))
            
            except Exception as e:
                logger.error(f"Error processing monthly charge for vehicle {vehicle.id}: {e}")
                results.append(MonthlyChargeBatchResult(
                    vehicle_id=vehicle.id,
                    seller_id=vehicle.seller_id,
                    charge_amount=Decimal("0.00"),
                    success=False,
                    message=f"Unexpected error: {str(e)}",
                ))
        
        return results
    
    # ========== HELPER METHODS ==========
    
    def _get_vehicle_and_verify_owner(self, vehicle_id: int, seller_id: int) -> Vehicle:
        """
        Get vehicle and verify seller ownership.
        
        Args:
            vehicle_id: Vehicle ID
            seller_id: Seller ID
        
        Returns:
            Vehicle object
        
        Raises:
            HTTPException: If not found or not owned
        """
        
        vehicle = self.db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
        
        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Vehicle not found"
            )
        
        if vehicle.seller_id != seller_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to perform this action on this vehicle"
            )
        
        return vehicle
    
    def _generate_razorpay_signature(
        self,
        order_id: str,
        payment_id: str,
        secret: str
    ) -> str:
        """
        Generate Razorpay signature for verification.
        
        Formula: HMAC-SHA256(order_id + "|" + payment_id, secret)
        
        Args:
            order_id: Razorpay order ID
            payment_id: Razorpay payment ID
            secret: Razorpay key secret
        
        Returns:
            Generated signature (hex string)
        """
        
        message = f"{order_id}|{payment_id}"
        signature = hmac.new(
            secret.encode('utf-8'),
            message.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()
        
        return signature


# Interview Explanation:
# ---------------------
# 
# Financial Service Architecture:
# 
# 1. Why separate Calculate and Create Order?
#    calculate_advance(): Shows cost BEFORE payment
#    create_payment_order(): Creates actual Razorpay order
#    
#    UX Benefits:
#    - User sees cost first
#    - Can compare 10% vs 12% options
#    - Decides before entering payment flow
# 
# 2. Razorpay Integration Flow:
#    Backend:
#    1. create_payment_order() → Creates Razorpay order
#    2. Returns order_id to frontend
#    
#    Frontend:
#    1. Shows Razorpay checkout with order_id
#    2. User enters payment details
#    3. Razorpay processes payment
#    4. Frontend receives payment_id and signature
#    5. Sends to backend verify_payment()
#    
#    Backend:
#    1. verify_payment() → Verifies signature
#    2. Activates listing
#    3. Creates balance record
# 
# 3. Signature Verification (CRITICAL):
#    Why: Prevents fraud
#    
#    Without verification:
#    - Attacker could send fake payment_id
#    - Get free listing activation
#    
#    With verification:
#    - Signature proves payment came from Razorpay
#    - Only Razorpay knows the secret key
#    - HMAC signature can't be forged
# 
# 4. Monthly Charge Logic:
#    1. Find all ACTIVE vehicles
#    2. For each vehicle:
#       - Calculate charge (1% of selling_price)
#       - Check seller_balance
#       - If sufficient: Deduct and create MonthlyCharge
#       - If insufficient: Expire listing
#    3. Unique constraint prevents duplicate charges
# 
# 5. Balance Exhaustion:
#    Example:
#    Initial advance: ₹1,00,000
#    Monthly charge: ₹10,000
#    After 10 months: Balance = 0
#    
#    Next month:
#    - process_monthly_charge() checks balance
#    - Balance (0) < charge (₹10,000)
#    - Set listing_status = EXPIRED
#    - Raise HTTPException
#    - Vehicle no longer appears in search
# 
# 6. Batch Processing:
#    Scheduled job (cron):
#    0 0 1 * * * # Runs at 00:00 on 1st of each month
#    
#    Calls:
#    process_monthly_charges_batch(
#        charge_month=datetime.now().month,
#        charge_year=datetime.now().year
#    )
#    
#    Returns:
#    - List of results for all vehicles
#    - Success/failure for each
#    - Summary statistics
# 
# 7. Dry Run Mode:
#    Use cases:
#    - Test before actual execution
#    - Preview charges for month
#    - Admin verification
#    
#    dry_run=True:
#    - Calculates charges
#    - Checks balances
#    - Returns what WOULD happen
#    - Doesn't modify database
# 
# 8. Error Handling:
#    Try-except in batch processing:
#    - One vehicle failure doesn't stop others
#    - Each result includes success/failure
#    - Errors logged for investigation
#    - Admin can review failed charges
# 
# 9. Transaction Atomicity:
#    verify_payment():
#    - Updates PaymentTransaction
#    - Updates SellerAdvance
#    - Creates/updates SellerBalance
#    - Activates Vehicle
#    
#    All in one transaction:
#    - Either all succeed or all rollback
#    - No partial state
#    - Database consistency maintained
# 
# 10. Configuration Flexibility:
#     settings.SELLER_ADVANCE_PERCENTAGE: 10-12%
#     settings.MONTHLY_CHARGE_PERCENTAGE: 1%
#     settings.MONTHLY_CHARGE_BASIS: SELLING_PRICE or REMAINING_BALANCE
#     
#     Easy to adjust business rules without code changes

