"""
Payment Service

Business logic for Razorpay payment gateway integration.
Handles seller advance payments, buyer subscriptions, refunds, and webhooks.
"""

import hmac
import hashlib
import razorpay
from decimal import Decimal
from datetime import datetime, timedelta
from typing import Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import and_
from fastapi import HTTPException, status

from app.core.config import settings
from app.models.payment import PaymentTransaction, TransactionType, TransactionStatus, PaymentMethod
from app.models.financial import SellerAdvance, SellerBalance, PaymentStatus as AdvancePaymentStatus
from app.models.subscription import BuyerSubscription
from app.models.vehicle import Vehicle, ListingStatus
from app.models.sold_vehicle import SoldVehicle, Refund, RefundStatus
from app.services.notification_service import NotificationService


class PaymentService:
    """
    Service for Razorpay payment gateway integration.
    
    Handles:
    - Order creation (seller advances, buyer subscriptions)
    - Payment verification with signature validation
    - Webhook processing
    - Refund initiation
    - Transaction history
    """
    
    def __init__(self, db: Session):
        self.db = db
        self.notification_service = NotificationService(db)
        
        # Initialize Razorpay client
        self.razorpay_client = razorpay.Client(
            auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET)
        )
    
    # ===== SELLER ADVANCE PAYMENTS =====
    
    def create_seller_advance_order(
        self,
        vehicle_id: int,
        seller_id: int
    ) -> Tuple[dict, int]:
        """
        Create Razorpay order for seller advance payment.
        
        Args:
            vehicle_id: Vehicle to activate
            seller_id: Seller making payment
        
        Returns:
            Tuple of (order_data, transaction_id)
        
        Raises:
            HTTPException: If vehicle not found, not owned, or not in correct status
        
        Process:
            1. Validate vehicle (exists, owned, PENDING_APPROVAL status)
            2. Calculate advance amount (10% of selling_price)
            3. Check for existing pending transaction (idempotency)
            4. Create PaymentTransaction record
            5. Create Razorpay order
            6. Update transaction with order_id
            7. Return order details for frontend
        
        Interview Notes:
        - Amount must be in PAISE (multiply by 100)
        - Use idempotency to prevent duplicate orders
        - Transaction created BEFORE Razorpay order (for audit trail)
        - If Razorpay fails, transaction remains PENDING (can retry)
        """
        
        # 1. Validate vehicle
        vehicle = self.db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
        
        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Vehicle not found"
            )
        
        if vehicle.seller_id != seller_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't own this vehicle"
            )
        
        if vehicle.listing_status != ListingStatus.PENDING_APPROVAL:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Vehicle must be in PENDING_APPROVAL status. Current: {vehicle.listing_status}"
            )
        
        # 2. Calculate advance amount
        advance_percentage = settings.SELLER_ADVANCE_PERCENTAGE
        advance_amount = vehicle.selling_price * Decimal(advance_percentage) / Decimal(100)
        amount_in_paise = int(advance_amount * 100)  # Convert to paise
        
        # 3. Check for existing pending transaction (idempotency)
        existing_transaction = self.db.query(PaymentTransaction).filter(
            and_(
                PaymentTransaction.user_id == seller_id,
                PaymentTransaction.transaction_type == TransactionType.SELLER_ADVANCE,
                PaymentTransaction.payment_status == TransactionStatus.PENDING,
                PaymentTransaction.metadata.contains({"vehicle_id": vehicle_id})
            )
        ).first()
        
        if existing_transaction and existing_transaction.gateway_order_id:
            # Return existing order (idempotency)
            return {
                "order_id": existing_transaction.gateway_order_id,
                "amount": amount_in_paise,
                "currency": "INR",
                "razorpay_key_id": settings.RAZORPAY_KEY_ID
            }, existing_transaction.id
        
        # 4. Create PaymentTransaction record
        transaction = PaymentTransaction(
            user_id=seller_id,
            transaction_type=TransactionType.SELLER_ADVANCE,
            amount=advance_amount,
            currency="INR",
            payment_gateway="razorpay",
            payment_status=TransactionStatus.PENDING,
            metadata={
                "vehicle_id": vehicle_id,
                "advance_percentage": advance_percentage
            }
        )
        
        self.db.add(transaction)
        self.db.flush()  # Get transaction.id
        
        # 5. Create Razorpay order
        try:
            razorpay_order = self.razorpay_client.order.create({
                "amount": amount_in_paise,
                "currency": "INR",
                "receipt": f"advance_vehicle_{vehicle_id}_tx_{transaction.id}",
                "notes": {
                    "vehicle_id": str(vehicle_id),
                    "seller_id": str(seller_id),
                    "transaction_id": str(transaction.id),
                    "type": "seller_advance"
                }
            })
        except Exception as e:
            self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to create Razorpay order: {str(e)}"
            )
        
        # 6. Update transaction with order_id
        transaction.gateway_order_id = razorpay_order["id"]
        self.db.commit()
        
        # 7. Return order details
        return {
            "order_id": razorpay_order["id"],
            "amount": amount_in_paise,
            "currency": "INR",
            "razorpay_key_id": settings.RAZORPAY_KEY_ID,
            "vehicle_id": vehicle_id,
            "seller_id": seller_id
        }, transaction.id
    
    def verify_seller_advance_payment(
        self,
        razorpay_order_id: str,
        razorpay_payment_id: str,
        razorpay_signature: str,
        seller_id: int
    ) -> dict:
        """
        Verify seller advance payment and activate vehicle.
        
        Args:
            razorpay_order_id: Razorpay order ID
            razorpay_payment_id: Razorpay payment ID
            razorpay_signature: Razorpay signature for verification
            seller_id: Seller ID for ownership check
        
        Returns:
            dict with verification result, vehicle status, and balance info
        
        Raises:
            HTTPException: If signature invalid, transaction not found, or already processed
        
        Process:
            1. Verify Razorpay signature (CRITICAL SECURITY)
            2. Find transaction by order_id
            3. Verify ownership and prevent duplicate processing
            4. Fetch payment details from Razorpay
            5. Update transaction status
            6. Create SellerAdvance record
            7. Create SellerBalance record
            8. Update vehicle status to ACTIVE
            9. Send notification to seller
            10. Return success response
        
        Interview Notes:
        - Signature verification prevents fraud
        - Use database transaction for atomicity
        - If any step fails, rollback everything
        - Idempotency: check payment_status before processing
        """
        
        # 1. Verify Razorpay signature (CRITICAL SECURITY)
        is_valid = self._verify_payment_signature(
            razorpay_order_id,
            razorpay_payment_id,
            razorpay_signature
        )
        
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid payment signature. Payment verification failed."
            )
        
        # 2. Find transaction by order_id
        transaction = self.db.query(PaymentTransaction).filter(
            PaymentTransaction.gateway_order_id == razorpay_order_id
        ).first()
        
        if not transaction:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Transaction not found"
            )
        
        # 3. Verify ownership and prevent duplicate processing
        if transaction.user_id != seller_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't own this transaction"
            )
        
        if transaction.payment_status == TransactionStatus.COMPLETED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Payment already verified"
            )
        
        vehicle_id = transaction.metadata.get("vehicle_id")
        if not vehicle_id:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Transaction missing vehicle_id metadata"
            )
        
        # Get vehicle
        vehicle = self.db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Vehicle not found"
            )
        
        # 4. Fetch payment details from Razorpay
        try:
            payment = self.razorpay_client.payment.fetch(razorpay_payment_id)
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to fetch payment from Razorpay: {str(e)}"
            )
        
        # Verify payment status
        if payment["status"] != "captured":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Payment not captured. Status: {payment['status']}"
            )
        
        # 5. Update transaction status
        transaction.gateway_payment_id = razorpay_payment_id
        transaction.payment_status = TransactionStatus.COMPLETED
        transaction.payment_method = PaymentMethod(payment.get("method", "unknown"))
        transaction.paid_at = datetime.utcnow()
        
        # 6. Create SellerAdvance record
        advance_percentage = transaction.metadata.get("advance_percentage", settings.SELLER_ADVANCE_PERCENTAGE)
        advance_amount = transaction.amount
        
        seller_advance = SellerAdvance(
            seller_id=seller_id,
            vehicle_id=vehicle_id,
            advance_percentage=advance_percentage,
            selling_price=vehicle.selling_price,
            advance_amount=advance_amount,
            payment_status=AdvancePaymentStatus.PAID,
            payment_reference=razorpay_payment_id,
            paid_at=datetime.utcnow()
        )
        
        self.db.add(seller_advance)
        
        # 7. Create SellerBalance record
        seller_balance = SellerBalance(
            vehicle_id=vehicle_id,
            seller_id=seller_id,
            initial_advance=advance_amount,
            total_deductions=Decimal(0),
            remaining_balance=advance_amount,
            last_updated_at=datetime.utcnow()
        )
        
        self.db.add(seller_balance)
        
        # 8. Update vehicle status to ACTIVE
        vehicle.listing_status = ListingStatus.ACTIVE
        vehicle.activated_at = datetime.utcnow()
        
        # Commit all changes
        try:
            self.db.commit()
        except Exception as e:
            self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to process payment: {str(e)}"
            )
        
        # 9. Send notification to seller
        try:
            self.notification_service.notify_seller_advance_payment_success(
                seller_id=seller_id,
                vehicle_id=vehicle_id,
                amount_paid=advance_amount
            )
        except Exception as e:
            # Don't fail the payment if notification fails
            print(f"Failed to send notification: {e}")
        
        # 10. Calculate response data
        monthly_charge = vehicle.selling_price * Decimal(settings.MONTHLY_CHARGE_PERCENTAGE) / Decimal(100)
        estimated_months = int(advance_amount / monthly_charge) if monthly_charge > 0 else 0
        
        # Return success response
        return {
            "success": True,
            "message": "Payment verified successfully. Your vehicle listing is now ACTIVE!",
            "transaction_id": transaction.id,
            "payment_id": razorpay_payment_id,
            "amount_paid": advance_amount,
            "vehicle_id": vehicle_id,
            "vehicle_status": vehicle.listing_status.value,
            "activated_at": vehicle.activated_at,
            "initial_advance": advance_amount,
            "remaining_balance": advance_amount,
            "monthly_charge_amount": monthly_charge,
            "estimated_months": estimated_months
        }
    
    # ===== BUYER SUBSCRIPTION PAYMENTS =====
    
    def create_subscription_order(self, buyer_id: int) -> Tuple[dict, int]:
        """
        Create Razorpay order for buyer subscription.
        
        Args:
            buyer_id: Buyer purchasing subscription
        
        Returns:
            Tuple of (order_data, transaction_id)
        
        Process:
            1. Check for existing active subscription (prevent duplicate)
            2. Create PaymentTransaction record
            3. Create Razorpay order (₹1,000 = 100,000 paise)
            4. Update transaction with order_id
            5. Return order details
        
        Interview Notes:
        - Subscription: ₹1,000 / 7 days / 5 unique contacts
        - Allow new subscription if previous expired
        - Don't allow if active subscription exists
        """
        
        # 1. Check for existing active subscription
        active_subscription = self.db.query(BuyerSubscription).filter(
            and_(
                BuyerSubscription.buyer_id == buyer_id,
                BuyerSubscription.is_active == True,
                BuyerSubscription.end_date >= datetime.utcnow()
            )
        ).first()
        
        if active_subscription:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You already have an active subscription"
            )
        
        # 2. Calculate subscription amount
        subscription_amount = Decimal(settings.SUBSCRIPTION_AMOUNT)
        amount_in_paise = int(subscription_amount * 100)
        
        # 3. Create PaymentTransaction record
        transaction = PaymentTransaction(
            user_id=buyer_id,
            transaction_type=TransactionType.BUYER_SUBSCRIPTION,
            amount=subscription_amount,
            currency="INR",
            payment_gateway="razorpay",
            payment_status=TransactionStatus.PENDING,
            metadata={
                "subscription_duration_days": settings.SUBSCRIPTION_DURATION_DAYS,
                "max_contacts": settings.MAX_UNIQUE_CONTACTS
            }
        )
        
        self.db.add(transaction)
        self.db.flush()
        
        # 4. Create Razorpay order
        try:
            razorpay_order = self.razorpay_client.order.create({
                "amount": amount_in_paise,
                "currency": "INR",
                "receipt": f"subscription_buyer_{buyer_id}_tx_{transaction.id}",
                "notes": {
                    "buyer_id": str(buyer_id),
                    "transaction_id": str(transaction.id),
                    "type": "buyer_subscription"
                }
            })
        except Exception as e:
            self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to create Razorpay order: {str(e)}"
            )
        
        # 5. Update transaction with order_id
        transaction.gateway_order_id = razorpay_order["id"]
        self.db.commit()
        
        # 6. Return order details
        return {
            "order_id": razorpay_order["id"],
            "amount": amount_in_paise,
            "currency": "INR",
            "razorpay_key_id": settings.RAZORPAY_KEY_ID,
            "buyer_id": buyer_id,
            "subscription_amount": subscription_amount,
            "duration_days": settings.SUBSCRIPTION_DURATION_DAYS,
            "max_contacts": settings.MAX_UNIQUE_CONTACTS
        }, transaction.id
    
    def verify_subscription_payment(
        self,
        razorpay_order_id: str,
        razorpay_payment_id: str,
        razorpay_signature: str,
        buyer_id: int
    ) -> dict:
        """
        Verify subscription payment and activate subscription.
        
        Args:
            razorpay_order_id: Razorpay order ID
            razorpay_payment_id: Razorpay payment ID
            razorpay_signature: Razorpay signature
            buyer_id: Buyer ID for ownership check
        
        Returns:
            dict with subscription details
        
        Process:
            1. Verify signature
            2. Find transaction
            3. Verify ownership and status
            4. Fetch payment from Razorpay
            5. Update transaction
            6. Create BuyerSubscription (start_date = now, end_date = now + 7 days)
            7. Send notification
            8. Return subscription details
        """
        
        # 1. Verify signature
        is_valid = self._verify_payment_signature(
            razorpay_order_id,
            razorpay_payment_id,
            razorpay_signature
        )
        
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid payment signature"
            )
        
        # 2. Find transaction
        transaction = self.db.query(PaymentTransaction).filter(
            PaymentTransaction.gateway_order_id == razorpay_order_id
        ).first()
        
        if not transaction:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Transaction not found"
            )
        
        # 3. Verify ownership and status
        if transaction.user_id != buyer_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't own this transaction"
            )
        
        if transaction.payment_status == TransactionStatus.COMPLETED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Payment already verified"
            )
        
        # 4. Fetch payment from Razorpay
        try:
            payment = self.razorpay_client.payment.fetch(razorpay_payment_id)
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to fetch payment: {str(e)}"
            )
        
        if payment["status"] != "captured":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Payment not captured. Status: {payment['status']}"
            )
        
        # 5. Update transaction
        transaction.gateway_payment_id = razorpay_payment_id
        transaction.payment_status = TransactionStatus.COMPLETED
        transaction.payment_method = PaymentMethod(payment.get("method", "unknown"))
        transaction.paid_at = datetime.utcnow()
        
        # 6. Create BuyerSubscription
        start_date = datetime.utcnow()
        end_date = start_date + timedelta(days=settings.SUBSCRIPTION_DURATION_DAYS)
        
        subscription = BuyerSubscription(
            buyer_id=buyer_id,
            payment_transaction_id=transaction.id,
            subscription_amount=transaction.amount,
            start_date=start_date,
            end_date=end_date,
            is_active=True,
            max_contacts=settings.MAX_UNIQUE_CONTACTS,
            used_contacts=0
        )
        
        self.db.add(subscription)
        
        # Update transaction metadata with subscription_id
        transaction.metadata["subscription_id"] = subscription.id
        
        try:
            self.db.commit()
            self.db.refresh(subscription)
        except Exception as e:
            self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to create subscription: {str(e)}"
            )
        
        # 7. Send notification
        try:
            self.notification_service.notify_buyer_subscription_activated(
                buyer_id=buyer_id,
                subscription_id=subscription.id,
                end_date=end_date
            )
        except Exception as e:
            print(f"Failed to send notification: {e}")
        
        # 8. Calculate response data
        days_remaining = (end_date - start_date).days
        
        return {
            "success": True,
            "message": "Subscription activated successfully!",
            "transaction_id": transaction.id,
            "payment_id": razorpay_payment_id,
            "amount_paid": transaction.amount,
            "subscription_id": subscription.id,
            "start_date": start_date,
            "end_date": end_date,
            "is_active": True,
            "max_contacts": settings.MAX_UNIQUE_CONTACTS,
            "used_contacts": 0,
            "remaining_contacts": settings.MAX_UNIQUE_CONTACTS,
            "days_remaining": days_remaining
        }
    
    # ===== WEBHOOK HANDLING =====
    
    def process_webhook(self, webhook_body: str, webhook_signature: str) -> dict:
        """
        Process Razorpay webhook event.
        
        Args:
            webhook_body: Raw request body from Razorpay
            webhook_signature: X-Razorpay-Signature header
        
        Returns:
            dict with processing result
        
        Raises:
            HTTPException: If signature invalid
        
        Process:
            1. Verify webhook signature
            2. Parse event
            3. Handle payment.captured event
            4. Update transaction status
            5. Activate vehicle or subscription (if not already done)
            6. Return success
        
        Interview Notes:
        - Webhooks handle cases where user closes browser
        - Idempotency: check if already processed
        - Return 200 OK to acknowledge receipt
        - Razorpay retries if we return error
        """
        
        # 1. Verify webhook signature
        is_valid = self._verify_webhook_signature(webhook_body, webhook_signature)
        
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid webhook signature"
            )
        
        # 2. Parse event
        import json
        try:
            event_data = json.loads(webhook_body)
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid JSON: {str(e)}"
            )
        
        event_type = event_data.get("event")
        
        # 3. Handle payment.captured event
        if event_type == "payment.captured":
            payload = event_data.get("payload", {})
            payment_entity = payload.get("payment", {}).get("entity", {})
            
            payment_id = payment_entity.get("id")
            order_id = payment_entity.get("order_id")
            
            if not payment_id or not order_id:
                return {"success": False, "message": "Missing payment or order ID"}
            
            # Find transaction
            transaction = self.db.query(PaymentTransaction).filter(
                PaymentTransaction.gateway_order_id == order_id
            ).first()
            
            if not transaction:
                return {"success": False, "message": "Transaction not found"}
            
            # Check if already processed (idempotency)
            if transaction.payment_status == TransactionStatus.COMPLETED:
                return {"success": True, "message": "Already processed"}
            
            # Update transaction
            transaction.gateway_payment_id = payment_id
            transaction.payment_status = TransactionStatus.COMPLETED
            transaction.payment_method = PaymentMethod(payment_entity.get("method", "unknown"))
            transaction.paid_at = datetime.utcnow()
            
            # Activate based on transaction type
            if transaction.transaction_type == TransactionType.SELLER_ADVANCE:
                self._activate_vehicle_from_webhook(transaction)
            elif transaction.transaction_type == TransactionType.BUYER_SUBSCRIPTION:
                self._activate_subscription_from_webhook(transaction)
            
            self.db.commit()
            
            return {"success": True, "message": "Webhook processed successfully"}
        
        # Other events (payment.failed, refund.created, etc.)
        return {"success": True, "message": f"Event {event_type} acknowledged"}
    
    def _activate_vehicle_from_webhook(self, transaction: PaymentTransaction):
        """Activate vehicle from webhook (idempotent)."""
        vehicle_id = transaction.metadata.get("vehicle_id")
        if not vehicle_id:
            return
        
        vehicle = self.db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
        if not vehicle or vehicle.listing_status == ListingStatus.ACTIVE:
            return  # Already activated
        
        # Create SellerAdvance if not exists
        existing_advance = self.db.query(SellerAdvance).filter(
            SellerAdvance.vehicle_id == vehicle_id
        ).first()
        
        if not existing_advance:
            seller_advance = SellerAdvance(
                seller_id=transaction.user_id,
                vehicle_id=vehicle_id,
                advance_percentage=transaction.metadata.get("advance_percentage", settings.SELLER_ADVANCE_PERCENTAGE),
                selling_price=vehicle.selling_price,
                advance_amount=transaction.amount,
                payment_status=AdvancePaymentStatus.PAID,
                payment_reference=transaction.gateway_payment_id,
                paid_at=transaction.paid_at
            )
            self.db.add(seller_advance)
        
        # Create SellerBalance if not exists
        existing_balance = self.db.query(SellerBalance).filter(
            SellerBalance.vehicle_id == vehicle_id
        ).first()
        
        if not existing_balance:
            seller_balance = SellerBalance(
                vehicle_id=vehicle_id,
                seller_id=transaction.user_id,
                initial_advance=transaction.amount,
                total_deductions=Decimal(0),
                remaining_balance=transaction.amount,
                last_updated_at=datetime.utcnow()
            )
            self.db.add(seller_balance)
        
        # Activate vehicle
        vehicle.listing_status = ListingStatus.ACTIVE
        vehicle.activated_at = datetime.utcnow()
    
    def _activate_subscription_from_webhook(self, transaction: PaymentTransaction):
        """Activate subscription from webhook (idempotent)."""
        # Check if subscription already created
        subscription_id = transaction.metadata.get("subscription_id")
        if subscription_id:
            return  # Already activated
        
        # Create subscription
        start_date = transaction.paid_at or datetime.utcnow()
        end_date = start_date + timedelta(days=settings.SUBSCRIPTION_DURATION_DAYS)
        
        subscription = BuyerSubscription(
            buyer_id=transaction.user_id,
            payment_transaction_id=transaction.id,
            subscription_amount=transaction.amount,
            start_date=start_date,
            end_date=end_date,
            is_active=True,
            max_contacts=settings.MAX_UNIQUE_CONTACTS,
            used_contacts=0
        )
        
        self.db.add(subscription)
        self.db.flush()
        
        # Update transaction metadata
        transaction.metadata["subscription_id"] = subscription.id
    
    # ===== REFUNDS =====
    
    def initiate_refund(self, vehicle_id: int, seller_id: int) -> dict:
        """
        Initiate refund for sold vehicle.
        
        Args:
            vehicle_id: Vehicle that was sold
            seller_id: Seller requesting refund
        
        Returns:
            dict with refund details
        
        Process:
            1. Find sold_vehicles record
            2. Verify seller ownership
            3. Check refund not already initiated
            4. Calculate refund amount (from sold_vehicles)
            5. Find original payment transaction
            6. Initiate Razorpay refund
            7. Create Refund record
            8. Send notification
            9. Return refund details
        
        Interview Notes:
        - Refund = original_advance - monthly_deductions - closing_charge
        - Calculation done in sold_vehicles record (Phase 11)
        - Razorpay refunds take 5-7 business days
        - Only refund if refund_amount > 0
        """
        
        # 1. Find sold_vehicles record
        sold_vehicle = self.db.query(SoldVehicle).filter(
            SoldVehicle.vehicle_id == vehicle_id
        ).first()
        
        if not sold_vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Vehicle not marked as sold"
            )
        
        # 2. Verify ownership
        if sold_vehicle.seller_id != seller_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't own this vehicle"
            )
        
        # 3. Check refund not already initiated
        existing_refund = self.db.query(Refund).filter(
            Refund.sold_vehicle_id == sold_vehicle.id
        ).first()
        
        if existing_refund:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Refund already {existing_refund.refund_status.value}"
            )
        
        # 4. Check refund amount
        refund_amount = sold_vehicle.refund_amount
        
        if refund_amount <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No refund due. All advance consumed by charges."
            )
        
        # 5. Find original payment transaction
        original_transaction = self.db.query(PaymentTransaction).filter(
            and_(
                PaymentTransaction.user_id == seller_id,
                PaymentTransaction.transaction_type == TransactionType.SELLER_ADVANCE,
                PaymentTransaction.payment_status == TransactionStatus.COMPLETED,
                PaymentTransaction.metadata.contains({"vehicle_id": vehicle_id})
            )
        ).first()
        
        if not original_transaction or not original_transaction.gateway_payment_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Original payment transaction not found"
            )
        
        # 6. Initiate Razorpay refund
        refund_amount_paise = int(refund_amount * 100)
        
        try:
            razorpay_refund = self.razorpay_client.payment.refund(
                original_transaction.gateway_payment_id,
                {
                    "amount": refund_amount_paise,
                    "notes": {
                        "vehicle_id": str(vehicle_id),
                        "seller_id": str(seller_id),
                        "reason": "Vehicle sold - advance refund"
                    }
                }
            )
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to initiate refund: {str(e)}"
            )
        
        # 7. Create Refund record
        refund = Refund(
            sold_vehicle_id=sold_vehicle.id,
            seller_id=seller_id,
            refund_amount=refund_amount,
            payment_transaction_id=original_transaction.id,
            gateway_refund_id=razorpay_refund["id"],
            refund_status=RefundStatus.INITIATED,
            initiated_at=datetime.utcnow()
        )
        
        self.db.add(refund)
        
        # Update sold_vehicle refund status
        sold_vehicle.refund_status = "INITIATED"
        
        try:
            self.db.commit()
            self.db.refresh(refund)
        except Exception as e:
            self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to create refund record: {str(e)}"
            )
        
        # 8. Send notification
        try:
            self.notification_service.notify_seller_refund_initiated(
                seller_id=seller_id,
                vehicle_id=vehicle_id,
                refund_amount=refund_amount
            )
        except Exception as e:
            print(f"Failed to send notification: {e}")
        
        # 9. Return refund details
        return {
            "success": True,
            "message": "Refund initiated successfully",
            "refund_id": refund.id,
            "gateway_refund_id": razorpay_refund["id"],
            "refund_amount": refund_amount,
            "refund_status": RefundStatus.INITIATED.value,
            "original_advance": sold_vehicle.original_advance,
            "total_monthly_deductions": sold_vehicle.total_monthly_deductions,
            "closing_charge": sold_vehicle.closing_charge_amount,
            "initiated_at": refund.initiated_at,
            "expected_completion_days": 5
        }
    
    def get_refund_status(self, refund_id: int, seller_id: int) -> dict:
        """Get current refund status."""
        refund = self.db.query(Refund).filter(Refund.id == refund_id).first()
        
        if not refund:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Refund not found"
            )
        
        if refund.seller_id != seller_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't own this refund"
            )
        
        return {
            "success": True,
            "message": "Refund status retrieved successfully",
            "refund_id": refund.id,
            "gateway_refund_id": refund.gateway_refund_id,
            "refund_amount": refund.refund_amount,
            "refund_status": refund.refund_status.value,
            "initiated_at": refund.initiated_at,
            "completed_at": refund.completed_at,
            "failure_reason": refund.failure_reason
        }
    
    # ===== TRANSACTION HISTORY =====
    
    def get_transaction_history(
        self,
        user_id: int,
        page: int = 1,
        page_size: int = 20
    ) -> dict:
        """
        Get user's transaction history.
        
        Args:
            user_id: User ID
            page: Page number (1-indexed)
            page_size: Items per page
        
        Returns:
            dict with transactions and pagination info
        """
        
        # Calculate offset
        offset = (page - 1) * page_size
        
        # Query transactions
        query = self.db.query(PaymentTransaction).filter(
            PaymentTransaction.user_id == user_id
        ).order_by(PaymentTransaction.created_at.desc())
        
        total_count = query.count()
        transactions = query.offset(offset).limit(page_size).all()
        
        # Format response
        transaction_list = []
        for tx in transactions:
            transaction_list.append({
                "id": tx.id,
                "transaction_type": tx.transaction_type.value,
                "amount": tx.amount,
                "currency": tx.currency,
                "payment_status": tx.payment_status.value,
                "gateway_order_id": tx.gateway_order_id,
                "gateway_payment_id": tx.gateway_payment_id,
                "payment_method": tx.payment_method.value if tx.payment_method else None,
                "created_at": tx.created_at,
                "paid_at": tx.paid_at,
                "vehicle_id": tx.metadata.get("vehicle_id"),
                "subscription_id": tx.metadata.get("subscription_id")
            })
        
        return {
            "success": True,
            "message": "Transaction history retrieved successfully",
            "transactions": transaction_list,
            "total_count": total_count,
            "page": page,
            "page_size": page_size
        }
    
    # ===== SIGNATURE VERIFICATION =====
    
    def _verify_payment_signature(
        self,
        razorpay_order_id: str,
        razorpay_payment_id: str,
        razorpay_signature: str
    ) -> bool:
        """
        Verify Razorpay payment signature.
        
        Security Critical: Prevents fraud by verifying payment came from Razorpay.
        
        Args:
            razorpay_order_id: Order ID
            razorpay_payment_id: Payment ID
            razorpay_signature: Signature to verify
        
        Returns:
            True if signature valid, False otherwise
        
        Algorithm:
            message = f"{order_id}|{payment_id}"
            expected_signature = hmac_sha256(message, KEY_SECRET)
            return expected_signature == razorpay_signature
        """
        
        # Create message
        message = f"{razorpay_order_id}|{razorpay_payment_id}"
        
        # Generate expected signature
        expected_signature = hmac.new(
            settings.RAZORPAY_KEY_SECRET.encode(),
            message.encode(),
            hashlib.sha256
        ).hexdigest()
        
        # Compare signatures (constant-time comparison)
        return hmac.compare_digest(expected_signature, razorpay_signature)
    
    def _verify_webhook_signature(
        self,
        webhook_body: str,
        webhook_signature: str
    ) -> bool:
        """
        Verify Razorpay webhook signature.
        
        Args:
            webhook_body: Raw request body
            webhook_signature: X-Razorpay-Signature header
        
        Returns:
            True if signature valid, False otherwise
        
        Algorithm:
            expected_signature = hmac_sha256(webhook_body, WEBHOOK_SECRET)
            return expected_signature == webhook_signature
        """
        
        # Generate expected signature
        expected_signature = hmac.new(
            settings.RAZORPAY_WEBHOOK_SECRET.encode(),
            webhook_body.encode(),
            hashlib.sha256
        ).hexdigest()
        
        # Compare signatures
        return hmac.compare_digest(expected_signature, webhook_signature)


# Interview Explanation:
# ---------------------
# 
# PaymentService Design:
# 
# 1. Why initialize Razorpay client in __init__?
#    
#    Self-contained service with all dependencies
#    razorpay.Client handles:
#    - API authentication
#    - Request signing
#    - Error handling
#    - Retry logic
#    
#    Usage:
#    self.razorpay_client.order.create(...)
#    self.razorpay_client.payment.fetch(...)
#    self.razorpay_client.payment.refund(...)
# 
# 2. Database Transaction Pattern:
#    
#    Every payment operation uses transactions:
#    
#    try:
#        # Create records
#        self.db.add(...)
#        self.db.flush()  # Get IDs
#        # Create Razorpay order
#        # Update records
#        self.db.commit()
#    except Exception as e:
#        self.db.rollback()
#        raise HTTPException(...)
#    
#    Why?
#    - Atomicity: All or nothing
#    - If Razorpay fails, database rolls back
#    - Prevents orphaned records
# 
# 3. Idempotency Checks:
#    
#    Before creating order:
#    existing = find_pending_transaction()
#    if existing:
#        return existing.order_id
#    
#    Before activating:
#    if transaction.payment_status == SUCCESS:
#        raise "Already processed"
#    
#    Why?
#    - User clicks "Pay" twice
#    - Webhook arrives twice
#    - Browser refresh after payment
#    
#    Result: Safe to retry
# 
# 4. Signature Verification Security:
#    
#    Payment signature:
#    message = "order_id|payment_id"
#    secret = KEY_SECRET
#    
#    Webhook signature:
#    message = entire_request_body
#    secret = WEBHOOK_SECRET
#    
#    Why different?
#    - Payment: Frontend knows order_id + payment_id
#    - Webhook: Backend-to-backend, entire payload
#    - Layered security
# 
# 5. Error Handling Hierarchy:
#    
#    Level 1: Validation errors (400)
#    - Vehicle not PENDING_APPROVAL
#    - Already processed
#    - Invalid amounts
#    
#    Level 2: Authorization errors (403)
#    - Invalid signature
#    - Wrong ownership
#    
#    Level 3: Not found errors (404)
#    - Transaction not found
#    - Vehicle not found
#    
#    Level 4: External service errors (500)
#    - Razorpay API failure
#    - Database errors
#    
#    Always rollback on Level 4
# 
# 6. Webhook vs Direct Verification:
#    
#    Normal flow:
#    1. User pays
#    2. Frontend calls verify_payment
#    3. Backend activates
#    
#    Webhook flow:
#    1. User pays
#    2. User closes browser
#    3. Razorpay sends webhook
#    4. Backend activates
#    
#    Both flows handle same transaction
#    Idempotency ensures no duplicate activation
# 
# 7. Notification Integration:
#    
#    After every successful payment:
#    try:
#        self.notification_service.notify_...()
#    except Exception as e:
#        print(f"Failed: {e}")
#        # Don't fail payment!
#    
#    Why try-except?
#    - Payment success > notification delivery
#    - Notification failure shouldn't rollback payment
#    - Can retry notifications later
# 
# 8. Paise Conversion Pattern:
#    
#    To paise:
#    amount_in_paise = int(rupees * 100)
#    
#    From paise:
#    rupees = Decimal(paise) / Decimal(100)
#    
#    Why int()?
#    - Razorpay requires integer
#    - No decimals in paise
#    
#    Why Decimal for rupees?
#    - Exact money calculations
#    - No floating point errors
#    - Database stores Numeric(12,2)
# 
# 9. Refund Calculation:
#    
#    Done in sold_vehicles record (Phase 11):
#    refund = advance - monthly_charges - closing_charge
#    
#    PaymentService just:
#    1. Read refund_amount from sold_vehicles
#    2. Initiate Razorpay refund
#    3. Create Refund record
#    
#    Why?
#    - Financial logic in one place
#    - PaymentService handles gateway only
#    - Separation of concerns
# 
# 10. Transaction History Pagination:
#     
#     page = 1, page_size = 20:
#     offset = (1 - 1) * 20 = 0
#     LIMIT 20 OFFSET 0
#     
#     page = 2, page_size = 20:
#     offset = (2 - 1) * 20 = 20
#     LIMIT 20 OFFSET 20
#     
#     Returns:
#     - transactions: Current page
#     - total_count: Total transactions
#     - page: Current page
#     - page_size: Items per page
#     
#     Frontend calculates:
#     total_pages = ceil(total_count / page_size)
