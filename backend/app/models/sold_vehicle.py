"""
Sold Vehicle and Refund Models

Vehicle sold workflow and seller refund processing:
1. Seller marks vehicle as sold
2. Calculate closing charge (3-5%)
3. Calculate refund amount
4. Initiate refund through payment gateway
"""

from datetime import datetime
from sqlalchemy import Column, Integer, DateTime, ForeignKey, Numeric, Text, String
from sqlalchemy.orm import relationship
import enum

from app.core.database import Base


class RefundStatus(str, enum.Enum):
    """Refund processing status."""
    PENDING = "PENDING"
    INITIATED = "INITIATED"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class SoldVehicle(Base):
    """
    Record of sold vehicle and financial closure.
    
    Financial calculation example:
    - Original advance: ₹1,00,000
    - Monthly deductions (5 months × ₹10,000): ₹50,000
    - Closing charge (3%): ₹3,000
    - Refund: ₹47,000
    
    Relationships:
    - ONE vehicle
    - ONE seller
    - ONE refund (if refund amount > 0)
    """
    
    __tablename__ = "sold_vehicles"
    
    id = Column(Integer, primary_key=True, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    seller_id = Column(Integer, ForeignKey("seller_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Original Financial Information
    selling_price = Column(Numeric(precision=12, scale=2), nullable=False)
    original_advance = Column(Numeric(precision=12, scale=2), nullable=False)
    total_monthly_deductions = Column(Numeric(precision=12, scale=2), default=0, nullable=False)
    
    # Closing Charge
    closing_charge_percentage = Column(Integer, nullable=False)
    closing_charge_amount = Column(Numeric(precision=12, scale=2), nullable=False)
    
    # Refund Calculation
    refund_amount = Column(Numeric(precision=12, scale=2), nullable=False)
    refund_status = Column(String(20), default="PENDING", nullable=False, index=True)
    
    # Dates
    sold_date = Column(DateTime, nullable=False)
    closure_date = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    vehicle = relationship("Vehicle", back_populates="sold_vehicle")
    seller = relationship("SellerProfile", back_populates="sold_vehicles")
    
    refund = relationship(
        "Refund",
        back_populates="sold_vehicle",
        uselist=False,
        cascade="all, delete-orphan"
    )
    
    def __repr__(self):
        return f"<SoldVehicle(id={self.id}, vehicle_id={self.vehicle_id}, refund_amount={self.refund_amount})>"


class Refund(Base):
    """
    Refund processing record.
    
    Tracks refund through payment gateway (Razorpay).
    Created only when refund_amount > 0.
    
    Refund workflow:
    1. Vehicle marked as sold
    2. SoldVehicle record created
    3. If refund_amount > 0: Create Refund record
    4. Initiate refund via Razorpay API
    5. Update status based on gateway response
    6. Notify seller
    """
    
    __tablename__ = "refunds"
    
    id = Column(Integer, primary_key=True, index=True)
    sold_vehicle_id = Column(Integer, ForeignKey("sold_vehicles.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    seller_id = Column(Integer, ForeignKey("seller_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    payment_transaction_id = Column(Integer, ForeignKey("payment_transactions.id"), nullable=True, index=True)
    
    # Refund Information
    refund_amount = Column(Numeric(precision=12, scale=2), nullable=False)
    
    # Payment Gateway Information
    gateway_refund_id = Column(String(255), nullable=True, unique=True, index=True)
    refund_status = Column(String(20), default="PENDING", nullable=False, index=True)
    
    # Failure Information
    failure_reason = Column(Text, nullable=True)
    
    # Timestamps
    initiated_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    sold_vehicle = relationship("SoldVehicle", back_populates="refund")
    seller = relationship("SellerProfile", back_populates="refunds")
    
    def __repr__(self):
        return f"<Refund(id={self.id}, seller_id={self.seller_id}, amount={self.refund_amount}, status='{self.refund_status}')>"
