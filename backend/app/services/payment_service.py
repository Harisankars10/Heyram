"""
Payment Service

Business logic for Razorpay payment gateway integration.
Handles seller advance payments, buyer subscriptions, refunds, and webhooks.
"""

import hmac
import hashlib
import json
import logging
import razorpay
from decimal import Decimal
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import and_
from fastapi import HTTPException, status

from app.core.config import settings
from app.models.seller import SellerProfile
from app.models.buyer import BuyerProfile
from app.models.payment import PaymentTransaction, TransactionType, TransactionStatus, PaymentMethod
from app.models.financial import SellerAdvance, SellerBalance, PaymentStatus as AdvancePaymentStatus
from app.models.subscription import BuyerSubscription
from app.models.vehicle import Vehicle, ListingStatus
from app.models.sold_vehicle import SoldVehicle, Refund, RefundStatus
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)


def _now_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _safe_payment_method(method_raw: Optional[str]) -> Optional[str]:
    if not method_raw:
        return None
    try:
        return PaymentMethod(method_raw.lower()).value
    except ValueError:
        return method_raw.lower()[:50]


class PaymentService:
    """
    Service for Razorpay payment gateway integration.
    """
    
    def __init__(self, db: Session):
        self.db = db
        self.notification_service = NotificationService(db)
        if settings.RAZORPAY_KEY_ID or settings.RAZORPAY_KEY_SECRET:
            self.razorpay_client = razorpay.Client(
                auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET)
            )
        else:
            self.razorpay_client = None

    def _require_razorpay_client(self):
        if self.razorpay_client is not None:
            return self.razorpay_client
        # Always fail closed unless mocked in tests
        if not settings.RAZORPAY_KEY_SECRET:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="RAZORPAY_KEY_SECRET must be configured for payment operations"
            )
        self.razorpay_client = razorpay.Client(
            auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET)
        )
        return self.razorpay_client

    def _resolve_seller_user_id(self, seller_id: int) -> int:
        seller = self.db.query(SellerProfile).filter(SellerProfile.id == seller_id).first()
        return seller.user_id if seller else seller_id

    def _resolve_buyer_user_id(self, buyer_id: int) -> int:
        buyer = self.db.query(BuyerProfile).filter(BuyerProfile.id == buyer_id).first()
        return buyer.user_id if buyer else buyer_id
    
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
        
        if vehicle.listing_status not in [ListingStatus.PENDING_APPROVAL, ListingStatus.EXPIRED]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Vehicle must be in PENDING_APPROVAL or EXPIRED status. Current: {vehicle.listing_status}"
            )
        
        owner_user_id = self._resolve_seller_user_id(seller_id)

        # 2. Calculate advance amount
        advance_percentage = settings.SELLER_ADVANCE_PERCENTAGE
        advance_amount = vehicle.selling_price * Decimal(advance_percentage) / Decimal(100)
        amount_in_paise = int(advance_amount * 100)
        
        # 3. Check for existing pending transaction (idempotency, SQLite & Postgres portable)
        pending_txs = self.db.query(PaymentTransaction).filter(
            and_(
                PaymentTransaction.user_id == owner_user_id,
                PaymentTransaction.transaction_type == TransactionType.SELLER_ADVANCE,
                PaymentTransaction.payment_status == TransactionStatus.PENDING,
            )
        ).all()
        existing_transaction = next(
            (tx for tx in pending_txs if tx.get_metadata().get("vehicle_id") == vehicle_id),
            None,
        )
        
        if existing_transaction and existing_transaction.gateway_order_id:
            return {
                "order_id": existing_transaction.gateway_order_id,
                "amount": amount_in_paise,
                "currency": "INR",
                "razorpay_key_id": settings.RAZORPAY_KEY_ID,
                "vehicle_id": vehicle_id,
                "seller_id": seller_id,
            }, existing_transaction.id
        
        # 4. Create PaymentTransaction record with owner's users.id
        transaction = PaymentTransaction(
            user_id=owner_user_id,
            transaction_type=TransactionType.SELLER_ADVANCE,
            amount=advance_amount,
            currency="INR",
            payment_gateway="razorpay",
            payment_status=TransactionStatus.PENDING,
        )
        transaction.set_metadata({
            "vehicle_id": vehicle_id,
            "seller_id": seller_id,
            "advance_percentage": advance_percentage
        })
        
        self.db.add(transaction)
        self.db.flush()
        
        # 5. Create Razorpay order
        try:
            client = self._require_razorpay_client()
            razorpay_order = client.order.create({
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
        except HTTPException:
            self.db.rollback()
            raise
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
        owner_user_id = self._resolve_seller_user_id(seller_id)
        if transaction.user_id not in (owner_user_id, seller_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't own this transaction"
            )
        
        if transaction.payment_status == TransactionStatus.COMPLETED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Payment already verified"
            )
        
        meta = transaction.get_metadata()
        vehicle_id = meta.get("vehicle_id")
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
            client = self._require_razorpay_client()
            payment = client.payment.fetch(razorpay_payment_id)
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Failed to fetch payment from Razorpay: {str(e)}"
            )
        
        if payment.get("status") != "captured":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Payment not captured. Status: {payment.get('status')}"
            )
        if payment.get("order_id") and payment["order_id"] != razorpay_order_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Payment order_id mismatch"
            )
        expected_paise = int(transaction.amount * 100)
        if payment.get("amount") is not None and int(payment["amount"]) != expected_paise:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Payment amount mismatch"
            )
        
        now = _now_utc()
        # 5. Update transaction status
        transaction.gateway_payment_id = razorpay_payment_id
        transaction.gateway_signature = razorpay_signature
        transaction.payment_status = TransactionStatus.COMPLETED
        transaction.payment_method = _safe_payment_method(payment.get("method"))
        transaction.paid_at = now
        
        # 6. Create or update SellerAdvance record (supports EXPIRED reactivation too)
        advance_percentage = meta.get("advance_percentage", settings.SELLER_ADVANCE_PERCENTAGE)
        advance_amount = transaction.amount
        
        seller_advance = self.db.query(SellerAdvance).filter(SellerAdvance.vehicle_id == vehicle_id).first()
        if seller_advance:
            seller_advance.advance_percentage = advance_percentage
            seller_advance.selling_price = vehicle.selling_price
            seller_advance.advance_amount = advance_amount
            seller_advance.payment_status = AdvancePaymentStatus.COMPLETED
            seller_advance.payment_reference = razorpay_payment_id
            seller_advance.paid_at = now
        else:
            seller_advance = SellerAdvance(
                seller_id=vehicle.seller_id,
                vehicle_id=vehicle_id,
                advance_percentage=advance_percentage,
                selling_price=vehicle.selling_price,
                advance_amount=advance_amount,
                payment_status=AdvancePaymentStatus.COMPLETED,
                payment_reference=razorpay_payment_id,
                paid_at=now
            )
            self.db.add(seller_advance)
        
        # 7. Create or top-up SellerBalance record
        seller_balance = self.db.query(SellerBalance).filter(SellerBalance.vehicle_id == vehicle_id).first()
        if seller_balance:
            seller_balance.initial_advance += advance_amount
            seller_balance.remaining_balance += advance_amount
            seller_balance.last_updated_at = now
        else:
            seller_balance = SellerBalance(
                vehicle_id=vehicle_id,
                seller_id=vehicle.seller_id,
                initial_advance=advance_amount,
                total_deductions=Decimal(0),
                remaining_balance=advance_amount,
                last_updated_at=now
            )
            self.db.add(seller_balance)
        
        # 8. Update vehicle status to ACTIVE
        vehicle.listing_status = ListingStatus.ACTIVE
        vehicle.status_reason = None
        vehicle.activated_at = now
        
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
            self.notification_service.notify_payment_success_sync(
                user_id=transaction.user_id,
                payment_id=transaction.id,
                amount=float(advance_amount),
                payment_type="Advance Payment",
            )
        except Exception:
            pass
        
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
            "vehicle_status": vehicle.listing_status,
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
        
        now = _now_utc()
        # 1. Check for existing active subscription
        active_subscription = self.db.query(BuyerSubscription).filter(
            and_(
                BuyerSubscription.buyer_id == buyer_id,
                BuyerSubscription.is_active == True,
                BuyerSubscription.end_date >= now
            )
        ).first()
        
        if active_subscription:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You already have an active subscription"
            )
        
        owner_user_id = self._resolve_buyer_user_id(buyer_id)

        # 2. Calculate subscription amount
        subscription_amount = Decimal(settings.SUBSCRIPTION_AMOUNT)
        amount_in_paise = int(subscription_amount * 100)
        
        # 3. Create PaymentTransaction record
        transaction = PaymentTransaction(
            user_id=owner_user_id,
            transaction_type=TransactionType.BUYER_SUBSCRIPTION,
            amount=subscription_amount,
            currency="INR",
            payment_gateway="razorpay",
            payment_status=TransactionStatus.PENDING,
        )
        transaction.set_metadata({
            "buyer_id": buyer_id,
            "subscription_duration_days": settings.SUBSCRIPTION_DURATION_DAYS,
            "max_contacts": settings.MAX_UNIQUE_CONTACTS
        })
        
        self.db.add(transaction)
        self.db.flush()
        
        # 4. Create Razorpay order
        try:
            client = self._require_razorpay_client()
            razorpay_order = client.order.create({
                "amount": amount_in_paise,
                "currency": "INR",
                "receipt": f"subscription_buyer_{buyer_id}_tx_{transaction.id}",
                "notes": {
                    "buyer_id": str(buyer_id),
                    "transaction_id": str(transaction.id),
                    "type": "buyer_subscription"
                }
            })
        except HTTPException:
            self.db.rollback()
            raise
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
        owner_user_id = self._resolve_buyer_user_id(buyer_id)
        if transaction.user_id not in (owner_user_id, buyer_id):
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
            client = self._require_razorpay_client()
            payment = client.payment.fetch(razorpay_payment_id)
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Failed to fetch payment: {str(e)}"
            )
        
        if payment.get("status") != "captured":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Payment not captured. Status: {payment.get('status')}"
            )
        if payment.get("order_id") and payment["order_id"] != razorpay_order_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Payment order_id mismatch"
            )
        
        now = _now_utc()
        # 5. Update transaction
        transaction.gateway_payment_id = razorpay_payment_id
        transaction.gateway_signature = razorpay_signature
        transaction.payment_status = TransactionStatus.COMPLETED
        transaction.payment_method = _safe_payment_method(payment.get("method"))
        transaction.paid_at = now
        
        # 6. Create BuyerSubscription
        start_date = now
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
        self.db.flush()  # Populate subscription.id before writing transaction metadata

        meta = transaction.get_metadata()
        meta["subscription_id"] = subscription.id
        transaction.set_metadata(meta)
        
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
            self.notification_service.notify_subscription_activated_sync(
                user_id=transaction.user_id,
                subscription_id=subscription.id,
                expiry_date=end_date.strftime("%Y-%m-%d"),
                contacts_remaining=settings.MAX_UNIQUE_CONTACTS,
            )
        except Exception:
            pass
        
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
        
        if event_type == "payment.captured":
            payload = event_data.get("payload", {})
            payment_entity = payload.get("payment", {}).get("entity", {})
            
            payment_id = payment_entity.get("id")
            order_id = payment_entity.get("order_id")
            
            if not payment_id or not order_id:
                return {"success": False, "message": "Missing payment or order ID"}
            
            transaction = self.db.query(PaymentTransaction).filter(
                PaymentTransaction.gateway_order_id == order_id
            ).first()
            
            if not transaction:
                return {"success": False, "message": "Transaction not found"}
            
            if transaction.payment_status == TransactionStatus.COMPLETED:
                return {"success": True, "message": "Already processed"}

            # Never activate on a captured event whose amount/currency differ from the
            # order we created (defends against mis-routed or tampered events).
            expected_paise = int(transaction.amount * 100)
            paid_amount = payment_entity.get("amount")
            paid_currency = payment_entity.get("currency") or "INR"
            if paid_amount is None or int(paid_amount) != expected_paise or paid_currency != "INR":
                logger.warning(
                    "Webhook amount mismatch for order %s: expected %s INR paise, got %s %s",
                    order_id, expected_paise, paid_amount, paid_currency,
                )
                transaction.payment_status = TransactionStatus.FAILED
                transaction.failure_reason = "Webhook amount/currency mismatch"
                self.db.commit()
                return {"success": False, "message": "Amount mismatch; transaction flagged"}
            
            now = _now_utc()
            transaction.gateway_payment_id = payment_id
            transaction.payment_status = TransactionStatus.COMPLETED
            transaction.payment_method = _safe_payment_method(payment_entity.get("method"))
            transaction.paid_at = now
            
            if transaction.transaction_type == TransactionType.SELLER_ADVANCE:
                self._activate_vehicle_from_webhook(transaction)
            elif transaction.transaction_type == TransactionType.BUYER_SUBSCRIPTION:
                self._activate_subscription_from_webhook(transaction)
            
            self.db.commit()
            return {"success": True, "message": "Webhook processed successfully"}

        if event_type == "payment.failed":
            payment_entity = event_data.get("payload", {}).get("payment", {}).get("entity", {})
            order_id = payment_entity.get("order_id")
            transaction = self.db.query(PaymentTransaction).filter(
                PaymentTransaction.gateway_order_id == order_id
            ).first() if order_id else None
            if transaction and transaction.payment_status != TransactionStatus.COMPLETED:
                transaction.payment_status = TransactionStatus.FAILED
                transaction.failure_reason = payment_entity.get("error_description") or payment_entity.get("error_reason") or "Payment failed"
                self.db.commit()
            return {"success": True, "message": "payment.failed processed"}

        if event_type in ("refund.processed", "refund.failed"):
            refund_entity = event_data.get("payload", {}).get("refund", {}).get("entity", {})
            gateway_refund_id = refund_entity.get("id")
            refund = self.db.query(Refund).filter(Refund.gateway_refund_id == gateway_refund_id).first() if gateway_refund_id else None
            if refund:
                if event_type == "refund.processed":
                    refund.refund_status = RefundStatus.COMPLETED
                    refund.completed_at = _now_utc()
                    if refund.sold_vehicle:
                        refund.sold_vehicle.refund_status = RefundStatus.COMPLETED
                else:
                    refund.refund_status = RefundStatus.FAILED
                    refund.failure_reason = refund_entity.get("error_description") or "Refund failed"
                    if refund.sold_vehicle:
                        refund.sold_vehicle.refund_status = RefundStatus.FAILED
                self.db.commit()
            return {"success": True, "message": f"{event_type} processed"}
        
        return {"success": True, "message": f"Event {event_type} acknowledged"}
    
    def _activate_vehicle_from_webhook(self, transaction: PaymentTransaction):
        """Activate vehicle from webhook (idempotent)."""
        meta = transaction.get_metadata()
        vehicle_id = meta.get("vehicle_id")
        if not vehicle_id:
            return
        
        vehicle = self.db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
        if not vehicle or vehicle.listing_status == ListingStatus.ACTIVE:
            return

        now = _now_utc()
        seller_id = meta.get("seller_id") or vehicle.seller_id
        
        existing_advance = self.db.query(SellerAdvance).filter(
            SellerAdvance.vehicle_id == vehicle_id
        ).first()
        if not existing_advance:
            seller_advance = SellerAdvance(
                seller_id=seller_id,
                vehicle_id=vehicle_id,
                advance_percentage=meta.get("advance_percentage", settings.SELLER_ADVANCE_PERCENTAGE),
                selling_price=vehicle.selling_price,
                advance_amount=transaction.amount,
                payment_status=AdvancePaymentStatus.COMPLETED,
                payment_reference=transaction.gateway_payment_id,
                paid_at=transaction.paid_at
            )
            self.db.add(seller_advance)
        
        existing_balance = self.db.query(SellerBalance).filter(
            SellerBalance.vehicle_id == vehicle_id
        ).first()
        if not existing_balance:
            seller_balance = SellerBalance(
                vehicle_id=vehicle_id,
                seller_id=seller_id,
                initial_advance=transaction.amount,
                total_deductions=Decimal(0),
                remaining_balance=transaction.amount,
                last_updated_at=now
            )
            self.db.add(seller_balance)
        else:
            existing_balance.initial_advance += transaction.amount
            existing_balance.remaining_balance += transaction.amount
            existing_balance.last_updated_at = now
        
        vehicle.listing_status = ListingStatus.ACTIVE
        
        vehicle.status_reason = None
        vehicle.activated_at = now
    
    def _activate_subscription_from_webhook(self, transaction: PaymentTransaction):
        """Activate subscription from webhook (idempotent)."""
        meta = transaction.get_metadata()
        if meta.get("subscription_id"):
            return

        buyer_id = meta.get("buyer_id")
        if not buyer_id:
            buyer = self.db.query(BuyerProfile).filter(BuyerProfile.user_id == transaction.user_id).first()
            buyer_id = buyer.id if buyer else transaction.user_id
        
        start_date = transaction.paid_at or _now_utc()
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
        self.db.flush()
        
        meta["subscription_id"] = subscription.id
        transaction.set_metadata(meta)
    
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
                detail=f"Refund already {existing_refund.refund_status}"
            )
        
        # 4. Check refund amount
        refund_amount = sold_vehicle.refund_amount
        
        if refund_amount <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No refund due. All advance consumed by charges."
            )
        
        owner_user_id = self._resolve_seller_user_id(seller_id)
        # 5. Find original payment transaction (check user_id or legacy seller_id, match metadata cleanly)
        candidate_txs = self.db.query(PaymentTransaction).filter(
            and_(
                PaymentTransaction.transaction_type == TransactionType.SELLER_ADVANCE,
                PaymentTransaction.payment_status == TransactionStatus.COMPLETED,
                PaymentTransaction.user_id.in_([owner_user_id, seller_id]),
            )
        ).all()
        original_transaction = next(
            (tx for tx in candidate_txs if tx.get_metadata().get("vehicle_id") == vehicle_id),
            None,
        )
        
        if not original_transaction or not original_transaction.gateway_payment_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Original payment transaction not found"
            )
        
        # 6. Initiate Razorpay refund
        refund_amount_paise = int(refund_amount * 100)
        
        try:
            client = self._require_razorpay_client()
            razorpay_refund = client.payment.refund(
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
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to initiate refund: {str(e)}"
            )
        
        now = _now_utc()
        # 7. Create Refund record
        refund = Refund(
            sold_vehicle_id=sold_vehicle.id,
            seller_id=seller_id,
            refund_amount=refund_amount,
            payment_transaction_id=original_transaction.id,
            gateway_refund_id=razorpay_refund["id"],
            refund_status=RefundStatus.INITIATED,
            initiated_at=now
        )
        
        self.db.add(refund)
        sold_vehicle.refund_status = RefundStatus.INITIATED
        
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
            self.notification_service.notify_refund_initiated_sync(
                user_id=original_transaction.user_id,
                refund_id=refund.id,
                refund_amount=float(refund_amount),
            )
        except Exception:
            pass
        
        # 9. Return refund details
        return {
            "success": True,
            "message": "Refund initiated successfully",
            "refund_id": refund.id,
            "gateway_refund_id": razorpay_refund["id"],
            "refund_amount": refund_amount,
            "refund_status": "INITIATED",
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
            "refund_status": refund.refund_status,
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
        
        transaction_list = []
        for tx in transactions:
            meta = tx.get_metadata()
            transaction_list.append({
                "id": tx.id,
                "transaction_type": tx.transaction_type,
                "amount": tx.amount,
                "currency": tx.currency,
                "payment_status": tx.payment_status,
                "gateway_order_id": tx.gateway_order_id,
                "gateway_payment_id": tx.gateway_payment_id,
                "payment_method": tx.payment_method if tx.payment_method else None,
                "created_at": tx.created_at,
                "paid_at": tx.paid_at,
                "vehicle_id": meta.get("vehicle_id"),
                "subscription_id": meta.get("subscription_id")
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
        """Verify Razorpay payment signature (fail closed when secret missing)."""
        if not settings.RAZORPAY_KEY_SECRET:
            return False
        message = f"{razorpay_order_id}|{razorpay_payment_id}"
        expected_signature = hmac.new(
            settings.RAZORPAY_KEY_SECRET.encode(),
            message.encode(),
            hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected_signature, razorpay_signature)
    
    def _verify_webhook_signature(
        self,
        webhook_body: str,
        webhook_signature: str
    ) -> bool:
        """Verify Razorpay webhook signature (fail closed when webhook secret missing)."""
        secret = settings.RAZORPAY_WEBHOOK_SECRET or ""
        if not secret or secret.lower().startswith(("your_", "placeholder", "changeme")):
            logger.error("RAZORPAY_WEBHOOK_SECRET is not configured; rejecting webhook")
            return False
        expected_signature = hmac.new(
            settings.RAZORPAY_WEBHOOK_SECRET.encode(),
            webhook_body.encode(),
            hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected_signature, webhook_signature)
