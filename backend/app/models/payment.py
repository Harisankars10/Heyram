"""
Payment Transaction Model

Central payment transaction record for all payment types in the system.
Integrates with Razorpay payment gateway.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Enum as SQLEnum, Numeric, Text
from sqlalchemy.orm import relationship
import enum

from app.core.database import Base


class TransactionType(str, enum.Enum):
    """
    Types of payment transactions in the system.
    """
    SELLER_ADVANCE = "SELLER_ADVANCE"           # Seller paying advance for listing
    MONTHLY_CHARGE = "MONTHLY_CHARGE"           # Monthly listing charge (if paid separately)
    BUYER_SUBSCRIPTION = "BUYER_SUBSCRIPTION"   # Buyer purchasing contact subscription
    REFUND = "REFUND"                           # Refund to seller


class PaymentMethod(str, enum.Enum):
    """Payment methods supported by Razorpay."""
    CARD = "CARD"
    UPI = "UPI"
    NET_BANKING = "NET_BANKING"
    WALLET = "WALLET"
    EMI = "EMI"


class TransactionStatus(str, enum.Enum):
    """Transaction status."""
    PENDING = "PENDING"
    AUTHORIZED = "AUTHORIZED"
    CAPTURED = "CAPTURED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    REFUNDED = "REFUNDED"
    CANCELLED = "CANCELLED"


class PaymentTransaction(Base):
    """
    Central payment transaction record.
    
    Records all payments in the system:
    - Seller advance payments
    - Monthly charges (if paid separately)
    - Buyer subscription payments
    - Refunds
    
    Integrates with Razorpay:
    - gateway_order_id: Razorpay order ID
    - gateway_payment_id: Razorpay payment ID
    - gateway_signature: Razorpay signature (for verification)
    
    Relationships:
    - ONE user (who made the payment)
    """
    
    __tablename__ = "payment_transactions"
    
    # Primary Key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign Key to User
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Transaction Information
    transaction_type = Column(SQLEnum(TransactionType), nullable=False, index=True)
    amount = Column(Numeric(precision=12, scale=2), nullable=False)
    currency = Column(String(3), default="INR", nullable=False)
    
    # Payment Gateway Information (Razorpay)
    payment_gateway = Column(String(50), default="RAZORPAY", nullable=False)
    gateway_order_id = Column(String(255), nullable=True, unique=True, index=True)
    gateway_payment_id = Column(String(255), nullable=True, unique=True, index=True)
    gateway_signature = Column(String(500), nullable=True)
    
    # Payment Status
    payment_status = Column(SQLEnum(TransactionStatus), default=TransactionStatus.PENDING, nullable=False, index=True)
    payment_method = Column(SQLEnum(PaymentMethod), nullable=True)
    
    # Metadata
    description = Column(Text, nullable=True)
    payment_metadata = Column(Text, nullable=True)  # JSON string for additional data (renamed from metadata to avoid SQLAlchemy conflict)
    
    # Failure Information
    failure_reason = Column(Text, nullable=True)
    
    # Timestamps
    paid_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    user = relationship("User", back_populates="payment_transactions")
    
    def __repr__(self):
        return f"<PaymentTransaction(id={self.id}, type='{self.transaction_type}', amount={self.amount}, status='{self.payment_status}')>"


# Interview Explanation:
# ---------------------
# 
# Payment Gateway Integration (Razorpay):
# 
# 1. Payment Flow:
#    Step 1: Backend creates order
#    - POST to Razorpay API
#    - Receives order_id
#    - Store in gateway_order_id
#    
#    Step 2: Frontend shows Razorpay checkout
#    - Passes order_id to Razorpay
#    - User enters payment details
#    - Razorpay processes payment
#    
#    Step 3: Razorpay sends response to frontend
#    - razorpay_payment_id
#    - razorpay_order_id
#    - razorpay_signature
#    
#    Step 4: Frontend sends to backend
#    - Backend verifies signature
#    - If valid: Update payment_status
#    - If invalid: Reject (potential fraud)
# 
# 2. Signature Verification (CRITICAL):
#    generated_signature = hmac_sha256(
#        razorpay_order_id + "|" + razorpay_payment_id,
#        razorpay_key_secret
#    )
#    
#    if generated_signature == razorpay_signature:
#        # Payment is genuine, from Razorpay
#        # Safe to activate service
#    else:
#        # Potential fraud attempt
#        # Reject payment
#    
#    Why important?
#    - Frontend can be manipulated
#    - Attacker could send fake payment_id
#    - Signature proves it came from Razorpay
#    - Only Razorpay knows the secret key
# 
# 3. Payment Statuses:
#    PENDING: Order created, awaiting payment
#    AUTHORIZED: Payment authorized but not captured
#    CAPTURED: Payment captured, money held
#    COMPLETED: Payment completed, money transferred
#    FAILED: Payment failed
#    REFUNDED: Payment refunded
#    CANCELLED: Order cancelled
# 
# 4. Why unique constraints on gateway IDs?
#    - Prevents duplicate payment processing
#    - Each Razorpay order/payment ID is unique
#    - If duplicate: Reject immediately
#    - Protects against:
#      * Accidental double-charging
#      * Race conditions
#      * Replay attacks
# 
# 5. Transaction Types:
#    SELLER_ADVANCE:
#    - User: Seller
#    - Amount: 10-12% of vehicle price
#    - Purpose: Activate vehicle listing
#    
#    BUYER_SUBSCRIPTION:
#    - User: Buyer
#    - Amount: ₹1,000
#    - Purpose: Unlock 5 seller contacts for 7 days
#    
#    MONTHLY_CHARGE:
#    - User: Seller
#    - Amount: 1% of vehicle price
#    - Purpose: Monthly listing charge (if paid separately)
#    
#    REFUND:
#    - User: Seller
#    - Amount: Calculated refund amount
#    - Purpose: Refund when vehicle sold
# 
# 6. Metadata Field:
#    Store additional information as JSON:
#    {
#      "vehicle_id": 123,
#      "subscription_duration": 7,
#      "max_contacts": 5,
#      "buyer_ip": "192.168.1.1"
#    }
#    
#    Useful for:
#    - Debugging
#    - Customer support
#    - Analytics
#    - Audit trail
# 
# 7. Failure Tracking:
#    failure_reason: Why payment failed
#    Examples:
#    - "Insufficient funds"
#    - "Card declined"
#    - "Payment timeout"
#    - "Invalid CVV"
#    
#    Use for:
#    - Customer support
#    - Analytics (why payments fail)
#    - Improving conversion rates
# 
# 8. Currency Field:
#    Default: "INR" (Indian Rupees)
#    
#    Why store currency?
#    - Future international expansion
#    - Multi-currency support
#    - Proper accounting
#    - Exchange rate tracking
# 
# 9. Idempotency:
#    Problem: User clicks "Pay" twice
#    Without idempotency: Charged twice
#    
#    Solution:
#    1. Check if gateway_order_id exists
#    2. If exists: Return existing transaction
#    3. If not: Create new transaction
#    
#    Prevents duplicate charges
