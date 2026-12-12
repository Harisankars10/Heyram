"""
Payment Transaction Model - Central record for all payment types.
"""

import json
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Numeric, Text
from sqlalchemy.orm import relationship
import enum

from app.core.database import Base


class TransactionType(str, enum.Enum):
    """Types of payment transactions."""
    SELLER_ADVANCE = "SELLER_ADVANCE"
    MONTHLY_CHARGE = "MONTHLY_CHARGE"
    BUYER_SUBSCRIPTION = "BUYER_SUBSCRIPTION"
    REFUND = "REFUND"


class PaymentMethod(str, enum.Enum):
    """Razorpay payment methods (lowercase from API)."""
    CARD = "card"
    UPI = "upi"
    NETBANKING = "netbanking"
    WALLET = "wallet"
    EMI = "emi"


class TransactionStatus(str, enum.Enum):
    """Transaction status."""
    PENDING = "PENDING"
    AUTHORIZED = "AUTHORIZED"
    CAPTURED = "CAPTURED"
    PAID = "PAID"  # Razorpay uses 'paid' status
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    REFUNDED = "REFUNDED"
    CANCELLED = "CANCELLED"


class PaymentTransaction(Base):
    """
    Central payment transaction record for all payment types.
    Integrates with Razorpay payment gateway.
    """
    
    __tablename__ = "payment_transactions"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    
    # Transaction Information
    transaction_type = Column(String(50), nullable=False, index=True)
    amount = Column(Numeric(precision=12, scale=2), nullable=False)
    currency = Column(String(3), default="INR", nullable=False)
    
    # Razorpay Gateway Information
    payment_gateway = Column(String(50), default="RAZORPAY", nullable=False)
    gateway_order_id = Column(String(255), nullable=True, unique=True, index=True)
    gateway_payment_id = Column(String(255), nullable=True, unique=True, index=True)
    gateway_signature = Column(String(500), nullable=True)
    
    # Payment Status
    payment_status = Column(String(50), default="PENDING", nullable=False, index=True)
    payment_method = Column(String(50), nullable=True)
    
    # Additional Data
    description = Column(Text, nullable=True)
    payment_metadata = Column(Text, nullable=True)  # JSON string
    failure_reason = Column(Text, nullable=True)
    
    # Timestamps
    paid_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    user = relationship("User", back_populates="payment_transactions")

    def get_metadata(self) -> dict:
        """Safely parse JSON string in payment_metadata column."""
        if not self.payment_metadata:
            return {}
        if isinstance(self.payment_metadata, dict):
            return self.payment_metadata
        try:
            data = json.loads(self.payment_metadata)
            return data if isinstance(data, dict) else {}
        except (ValueError, TypeError):
            return {}

    def set_metadata(self, data: dict) -> None:
        """Serialize metadata dict into payment_metadata Text column."""
        self.payment_metadata = json.dumps(data) if data is not None else None
    
    def __repr__(self):
        return f"<PaymentTransaction(id={self.id}, type='{self.transaction_type}', amount={self.amount})>"
