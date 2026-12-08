"""
Subscription Service

Handles buyer subscription purchase, payment verification, and contact unlocking.
Integrates with Razorpay payment gateway.
"""

from sqlalchemy.orm import Session
from sqlalchemy import and_, func
from fastapi import HTTPException, status
from typing import Optional
from decimal import Decimal
from datetime import datetime, timedelta
import hmac
import hashlib
import logging

from app.models.user import User
from app.models.buyer import BuyerProfile
from app.models.seller import SellerProfile
from app.models.vehicle import Vehicle, ListingStatus
from app.models.subscription import BuyerSubscription, UnlockedContact
from app.models.payment import PaymentTransaction, TransactionType, TransactionStatus
from app.schemas.subscription import (
    SubscriptionPurchaseResponse,
    SubscriptionVerificationResponse,
    SubscriptionStatusResponse,
    ContactUnlockResponse,
    SellerContactDetails,
    UnlockedContactInfo,
    UnlockedContactsHistoryResponse,
)
from app.core.config import settings

logger = logging.getLogger(__name__)


class SubscriptionService:
    """
    Service for buyer subscription operations.
    
    Handles:
    - Subscription purchase with Razorpay integration
    - Payment verification
    - Seller contact unlocking with unique seller limit
    - Subscription status tracking
    - Contact unlock history
    """
    
    # Subscription constants
    SUBSCRIPTION_AMOUNT = Decimal("1000.00")  # ₹1,000
    SUBSCRIPTION_DURATION_DAYS = 7  # 7 days
    MAX_UNIQUE_CONTACTS = 5  # 5 unique sellers
    
    def __init__(self, db: Session):
        self.db = db
    
    # ========== SUBSCRIPTION PURCHASE METHODS ==========
    
    def create_subscription_order(self, buyer_id: int) -> SubscriptionPurchaseResponse:
        """
        Create Razorpay payment order for subscription purchase.
        
        In production: Creates actual Razorpay order
        In development (without keys): Returns mock order
        
        Args:
            buyer_id: Buyer ID
        
        Returns:
            SubscriptionPurchaseResponse with Razorpay order details
        
        Raises:
            HTTPException: If buyer not found or order creation fails
        """
        
        # Get buyer
        buyer = self.db.query(BuyerProfile).filter(BuyerProfile.id == buyer_id).first()
        if not buyer:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Buyer profile not found"
            )
        
        # Create payment transaction record
        transaction = PaymentTransaction(
            user_id=buyer.user_id,
            transaction_type=TransactionType.BUYER_SUBSCRIPTION,
            amount=self.SUBSCRIPTION_AMOUNT,
            currency="INR",
            payment_gateway="RAZORPAY",
            payment_status=TransactionStatus.PENDING,
            description=f"Buyer subscription purchase for buyer #{buyer_id}",
        )
        self.db.add(transaction)
        self.db.flush()
        
        # Create subscription record (pending payment)
        subscription = BuyerSubscription(
            buyer_id=buyer_id,
            payment_transaction_id=transaction.id,
            subscription_amount=self.SUBSCRIPTION_AMOUNT,
            start_date=datetime.utcnow(),  # Will be updated on payment verification
            end_date=datetime.utcnow() + timedelta(days=self.SUBSCRIPTION_DURATION_DAYS),
            is_active=False,  # Activated after payment verification
            max_contacts=self.MAX_UNIQUE_CONTACTS,
            used_contacts=0,
        )
        self.db.add(subscription)
        self.db.flush()
        
        # Create Razorpay order
        try:
            if settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET:
                # Production: Use actual Razorpay
                import razorpay
                client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
                
                order_data = {
                    "amount": int(self.SUBSCRIPTION_AMOUNT * 100),  # Amount in paise
                    "currency": "INR",
                    "receipt": f"subscription_{buyer_id}_{transaction.id}",
                    "notes": {
                        "buyer_id": buyer_id,
                        "subscription_id": subscription.id,
                        "transaction_id": transaction.id,
                    }
                }
                
                razorpay_order = client.order.create(data=order_data)
                order_id = razorpay_order["id"]
                
                logger.info(f"Created Razorpay order {order_id} for buyer {buyer_id} subscription")
            else:
                # Development: Mock order ID
                order_id = f"order_sub_mock_{buyer_id}_{transaction.id}"
                logger.info(f"Created mock order {order_id} for buyer {buyer_id} subscription (no Razorpay keys configured)")
        
        except Exception as e:
            logger.error(f"Failed to create Razorpay order: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to create payment order: {str(e)}"
            )
        
        # Update transaction with order ID
        transaction.gateway_order_id = order_id
        
        self.db.commit()
        
        return SubscriptionPurchaseResponse(
            order_id=order_id,
            amount=self.SUBSCRIPTION_AMOUNT,
            currency="INR",
            razorpay_key_id=settings.RAZORPAY_KEY_ID or "rzp_test_mock_key",
            subscription_id=subscription.id,
        )
    
    def verify_subscription_payment(
        self,
        razorpay_order_id: str,
        razorpay_payment_id: str,
        razorpay_signature: str,
        buyer_id: int
    ) -> SubscriptionVerificationResponse:
        """
        Verify Razorpay payment and activate subscription.
        
        Steps:
        1. Verify Razorpay signature
        2. Update payment transaction
        3. Activate subscription
        
        Args:
            razorpay_order_id: Razorpay order ID
            razorpay_payment_id: Razorpay payment ID
            razorpay_signature: Razorpay signature (for verification)
            buyer_id: Buyer ID (for ownership verification)
        
        Returns:
            SubscriptionVerificationResponse with activation details
        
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
        
        # Find subscription
        subscription = self.db.query(BuyerSubscription).filter(
            BuyerSubscription.payment_transaction_id == transaction.id
        ).first()
        
        if not subscription:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Subscription record not found"
            )
        
        # Verify ownership
        if subscription.buyer_id != buyer_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to verify this payment"
            )
        
        # Verify signature (CRITICAL SECURITY CHECK)
        if settings.RAZORPAY_KEY_SECRET:
            expected_signature = self._generate_razorpay_signature(
                razorpay_order_id,
                razorpay_payment_id,
                settings.RAZORPAY_KEY_SECRET
            )
            
            if razorpay_signature != expected_signature:
                # Signature mismatch - potential fraud
                logger.warning(f"Subscription payment signature mismatch for order {razorpay_order_id}")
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
        
        # Activate subscription
        now = datetime.utcnow()
        subscription.is_active = True
        subscription.start_date = now
        subscription.end_date = now + timedelta(days=self.SUBSCRIPTION_DURATION_DAYS)
        
        self.db.commit()
        
        logger.info(f"Subscription {subscription.id} activated for buyer {buyer_id}")
        
        return SubscriptionVerificationResponse(
            success=True,
            message="Subscription activated successfully. You can now unlock up to 5 unique seller contacts.",
            subscription_id=subscription.id,
            start_date=subscription.start_date,
            end_date=subscription.end_date,
            max_contacts=subscription.max_contacts,
        )
    
    # ========== SUBSCRIPTION STATUS METHODS ==========
    
    def get_subscription_status(self, buyer_id: int) -> SubscriptionStatusResponse:
        """
        Get current subscription status for buyer.
        
        Args:
            buyer_id: Buyer ID
        
        Returns:
            SubscriptionStatusResponse with current subscription details
        """
        
        # Find active subscription
        now = datetime.utcnow()
        subscription = self.db.query(BuyerSubscription).filter(
            and_(
                BuyerSubscription.buyer_id == buyer_id,
                BuyerSubscription.is_active == True,
                BuyerSubscription.end_date >= now
            )
        ).order_by(BuyerSubscription.created_at.desc()).first()
        
        if not subscription:
            # No active subscription
            return SubscriptionStatusResponse(
                has_active_subscription=False,
                subscription_id=None,
                start_date=None,
                end_date=None,
                days_remaining=None,
                max_contacts=None,
                used_contacts=None,
                remaining_contacts=None,
            )
        
        # Calculate days remaining
        days_remaining = (subscription.end_date - now).days
        if days_remaining < 0:
            days_remaining = 0
        
        # Calculate remaining contacts
        remaining_contacts = subscription.max_contacts - subscription.used_contacts
        if remaining_contacts < 0:
            remaining_contacts = 0
        
        return SubscriptionStatusResponse(
            has_active_subscription=True,
            subscription_id=subscription.id,
            start_date=subscription.start_date,
            end_date=subscription.end_date,
            days_remaining=days_remaining,
            max_contacts=subscription.max_contacts,
            used_contacts=subscription.used_contacts,
            remaining_contacts=remaining_contacts,
        )
    
    # ========== CONTACT UNLOCKING METHODS ==========
    
    def unlock_seller_contact(
        self,
        vehicle_id: int,
        buyer_id: int
    ) -> ContactUnlockResponse:
        """
        Unlock seller contact for a vehicle.
        
        Business Logic:
        1. Check active subscription exists
        2. Check vehicle exists and is ACTIVE
        3. Check if seller already unlocked (no new count)
        4. If new seller, check contact limit
        5. Create UnlockedContact record
        6. Update used_contacts if new seller
        7. Return seller contact details
        
        Args:
            vehicle_id: Vehicle ID to unlock seller contact for
            buyer_id: Buyer ID
        
        Returns:
            ContactUnlockResponse with seller contact details
        
        Raises:
            HTTPException: If no subscription, limit reached, or vehicle not found
        """
        
        # Get active subscription
        now = datetime.utcnow()
        subscription = self.db.query(BuyerSubscription).filter(
            and_(
                BuyerSubscription.buyer_id == buyer_id,
                BuyerSubscription.is_active == True,
                BuyerSubscription.end_date >= now
            )
        ).order_by(BuyerSubscription.created_at.desc()).first()
        
        if not subscription:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail="No active subscription. Please purchase a subscription to unlock seller contacts."
            )
        
        # Get vehicle with seller
        vehicle = self.db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
        
        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Vehicle not found"
            )
        
        # Check vehicle is ACTIVE
        if vehicle.listing_status != ListingStatus.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Vehicle is not available. Status: {vehicle.listing_status.value}"
            )
        
        seller = vehicle.seller
        if not seller:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Seller not found for this vehicle"
            )
        
        # Check if this seller already unlocked in current subscription
        existing_unlock = self.db.query(UnlockedContact).filter(
            and_(
                UnlockedContact.buyer_subscription_id == subscription.id,
                UnlockedContact.seller_id == seller.id
            )
        ).first()
        
        if existing_unlock:
            # Seller already unlocked - return contact without incrementing count
            # But still create record for this vehicle (if not exists)
            vehicle_unlock = self.db.query(UnlockedContact).filter(
                and_(
                    UnlockedContact.buyer_subscription_id == subscription.id,
                    UnlockedContact.vehicle_id == vehicle_id
                )
            ).first()
            
            if not vehicle_unlock:
                # Create unlock record for this vehicle (but don't increment used_contacts)
                new_unlock = UnlockedContact(
                    buyer_subscription_id=subscription.id,
                    buyer_id=buyer_id,
                    seller_id=seller.id,
                    vehicle_id=vehicle_id,
                )
                self.db.add(new_unlock)
                self.db.commit()
            
            # Return success with already_unlocked=True
            seller_contact = SellerContactDetails(
                seller_id=seller.id,
                full_name=seller.full_name,
                phone=seller.phone,
                city=seller.city,
                state=seller.state,
            )
            
            remaining_contacts = subscription.max_contacts - subscription.used_contacts
            
            return ContactUnlockResponse(
                success=True,
                message="Seller contact already unlocked in your subscription.",
                already_unlocked=True,
                seller_contact=seller_contact,
                used_contacts=subscription.used_contacts,
                remaining_contacts=remaining_contacts,
            )
        
        # New seller - check contact limit
        if subscription.used_contacts >= subscription.max_contacts:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Contact limit reached ({subscription.used_contacts}/{subscription.max_contacts}). Please purchase a new subscription to unlock more contacts."
            )
        
        # Create unlock record
        new_unlock = UnlockedContact(
            buyer_subscription_id=subscription.id,
            buyer_id=buyer_id,
            seller_id=seller.id,
            vehicle_id=vehicle_id,
        )
        self.db.add(new_unlock)
        
        # Increment used_contacts (new unique seller)
        subscription.used_contacts += 1
        
        self.db.commit()
        
        logger.info(f"Buyer {buyer_id} unlocked seller {seller.id} contact (vehicle {vehicle_id}). Used: {subscription.used_contacts}/{subscription.max_contacts}")
        
        # Return seller contact details
        seller_contact = SellerContactDetails(
            seller_id=seller.id,
            full_name=seller.full_name,
            phone=seller.phone,
            city=seller.city,
            state=seller.state,
        )
        
        remaining_contacts = subscription.max_contacts - subscription.used_contacts
        
        return ContactUnlockResponse(
            success=True,
            message=f"Contact unlocked successfully! You have {remaining_contacts} unique seller contacts remaining.",
            already_unlocked=False,
            seller_contact=seller_contact,
            used_contacts=subscription.used_contacts,
            remaining_contacts=remaining_contacts,
        )
    
    def get_unlocked_contacts_history(self, buyer_id: int) -> UnlockedContactsHistoryResponse:
        """
        Get all unlocked contacts for buyer's current subscription.
        
        Args:
            buyer_id: Buyer ID
        
        Returns:
            UnlockedContactsHistoryResponse with contact history
        """
        
        # Get active subscription
        now = datetime.utcnow()
        subscription = self.db.query(BuyerSubscription).filter(
            and_(
                BuyerSubscription.buyer_id == buyer_id,
                BuyerSubscription.is_active == True,
                BuyerSubscription.end_date >= now
            )
        ).order_by(BuyerSubscription.created_at.desc()).first()
        
        if not subscription:
            # No active subscription - return empty
            return UnlockedContactsHistoryResponse(
                subscription_id=0,
                total_unlocked=0,
                unique_sellers_unlocked=0,
                contacts=[],
            )
        
        # Get all unlocked contacts for this subscription
        unlocked_contacts = self.db.query(UnlockedContact).filter(
            UnlockedContact.buyer_subscription_id == subscription.id
        ).order_by(UnlockedContact.unlocked_at.desc()).all()
        
        # Count unique sellers
        unique_sellers = set(uc.seller_id for uc in unlocked_contacts)
        
        # Build contact info list
        contacts = []
        for uc in unlocked_contacts:
            vehicle = uc.seller.vehicles[0] if uc.seller.vehicles else None
            vehicle_title = f"{vehicle.brand} {vehicle.model} {vehicle.variant}" if vehicle else "Vehicle"
            
            # Find the specific vehicle that was unlocked
            unlocked_vehicle = self.db.query(Vehicle).filter(Vehicle.id == uc.vehicle_id).first()
            if unlocked_vehicle:
                vehicle_title = f"{unlocked_vehicle.brand} {unlocked_vehicle.model} {unlocked_vehicle.variant or ''}".strip()
            
            contact_info = UnlockedContactInfo(
                vehicle_id=uc.vehicle_id,
                vehicle_title=vehicle_title,
                seller_id=uc.seller_id,
                seller_name=uc.seller.full_name,
                seller_phone=uc.seller.phone,
                seller_city=uc.seller.city,
                unlocked_at=uc.unlocked_at,
            )
            contacts.append(contact_info)
        
        return UnlockedContactsHistoryResponse(
            subscription_id=subscription.id,
            total_unlocked=len(unlocked_contacts),
            unique_sellers_unlocked=len(unique_sellers),
            contacts=contacts,
        )
    
    # ========== HELPER METHODS ==========
    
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
# Subscription Service Architecture:
# 
# 1. Why Fixed Constants?
#    SUBSCRIPTION_AMOUNT = ₹1,000
#    SUBSCRIPTION_DURATION_DAYS = 7
#    MAX_UNIQUE_CONTACTS = 5
#    
#    Current: Simple fixed pricing
#    Future: Could move to database table for multiple tiers
#    Example:
#    class SubscriptionTier(Base):
#        name = "BASIC" | "PREMIUM" | "ENTERPRISE"
#        amount = 1000 | 2000 | 5000
#        duration_days = 7 | 15 | 30
#        max_contacts = 5 | 10 | 25
# 
# 2. Contact Unlocking Logic (CRITICAL):
#    Step-by-step breakdown:
#    
#    a) Check active subscription:
#       - is_active = True
#       - end_date >= now
#       - If not: Raise 402 Payment Required
#    
#    b) Get vehicle and seller:
#       - Vehicle must exist
#       - Vehicle must be ACTIVE
#       - Seller must exist
#    
#    c) Check if seller already unlocked:
#       SELECT * FROM unlocked_contacts
#       WHERE buyer_subscription_id = ? AND seller_id = ?
#       
#       If exists:
#       - Return contact (already_unlocked=True)
#       - Don't increment used_contacts
#       - Create vehicle record if doesn't exist
#    
#    d) Check contact limit:
#       IF used_contacts >= max_contacts:
#       - Raise 403 Forbidden "Contact limit reached"
#    
#    e) Create unlock record:
#       - Insert into unlocked_contacts
#       - Increment used_contacts
#       - Commit transaction
#    
#    f) Return seller contact:
#       - full_name, phone, city, state
#       - ONLY after all checks pass
# 
# 3. Why check ListingStatus.ACTIVE?
#    Vehicle could be:
#    - DRAFT: Not published yet
#    - PENDING_APPROVAL: Not approved by admin
#    - EXPIRED: Advance balance exhausted
#    - SOLD: Already sold
#    - REMOVED: Deleted by seller
#    
#    Only ACTIVE vehicles should allow contact unlock
#    
#    Example error:
#    "Vehicle is not available. Status: EXPIRED"
# 
# 4. already_unlocked Flag Benefits:
#    Frontend UX:
#    
#    if (response.already_unlocked) {
#      showMessage("Contact available (seller already unlocked)");
#      // Don't show "-1 contact remaining" animation
#    } else {
#      showMessage("Contact unlocked! You have X contacts remaining");
#      // Show success animation with count decrement
#    }
#    
#    Without flag: User confused why count didn't change
# 
# 5. Transaction Atomicity:
#    unlock_seller_contact() performs:
#    - Create UnlockedContact record
#    - Increment used_contacts
#    
#    Both in one transaction:
#    - Either both succeed or both rollback
#    - No partial state (contact unlocked but count not incremented)
#    - Database consistency maintained
# 
# 6. Vehicle Unlock Record Purpose:
#    Even if seller already unlocked, we create UnlockedContact for vehicle
#    
#    Why?
#    - Audit trail: Know which vehicles buyer accessed
#    - Analytics: Which vehicles get unlocked most
#    - Buyer history: "You unlocked this vehicle on..."
#    
#    unique_subscription_vehicle_unlock constraint prevents:
#    - Unlocking same vehicle twice in same subscription
# 
# 7. Subscription Status with No Subscription:
#    Returns all null fields instead of 404
#    
#    Frontend handling:
#    if (!response.has_active_subscription) {
#      showSubscriptionPrompt();
#    } else {
#      showContactsRemaining(response.remaining_contacts);
#    }
#    
#    Better UX than error page
# 
# 8. get_unlocked_contacts_history():
#    Shows buyer their unlock history
#    
#    Use cases:
#    - "Who did I contact already?"
#    - "What was the phone number for that Honda City seller?"
#    - View unlock timeline
#    
#    Returns:
#    - Total unlocked: 8 vehicles
#    - Unique sellers: 4 sellers
#    - Detailed list with vehicle context
# 
# 9. Payment Flow Same as Phase 8:
#    1. create_subscription_order() → Razorpay order_id
#    2. Frontend: Razorpay checkout
#    3. verify_subscription_payment() → Activate subscription
#    
#    Reuses same signature verification logic
#    Same security measures (HMAC-SHA256)
# 
# 10. Error Status Codes:
#     - 404: Vehicle/subscription not found
#     - 402: Payment Required (no subscription)
#     - 403: Forbidden (limit reached)
#     - 400: Bad Request (vehicle not ACTIVE)
#     
#     RESTful semantics:
#     - 402 Payment Required: Specific to subscription needed
#     - 403 Forbidden: Has subscription but limit reached
#     - Helps frontend handle different scenarios

