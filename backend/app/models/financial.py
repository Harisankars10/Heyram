"""
Financial Models - Seller advance, monthly charges, and balances.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Numeric, Boolean, UniqueConstraint
from sqlalchemy.orm import relationship
import enum

from app.core.database import Base


class PaymentStatus(str, enum.Enum):
    """Payment status for financial records."""
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    REFUNDED = "REFUNDED"


class SellerAdvance(Base):
    """
    Seller advance payment record.
    
    Sellers pay 10-12% advance to activate listings.
    Advance is used to cover monthly charges.
    """
    
    __tablename__ = "seller_advances"
    
    id = Column(Integer, primary_key=True, index=True)
    seller_id = Column(Integer, ForeignKey("seller_profiles.id", ondelete="RESTRICT"), nullable=False, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="RESTRICT"), nullable=False, unique=True, index=True)
    
    # Advance Calculation
    advance_percentage = Column(Integer, nullable=False)
    selling_price = Column(Numeric(precision=12, scale=2), nullable=False)
    advance_amount = Column(Numeric(precision=12, scale=2), nullable=False)
    
    # Payment Information
    payment_status = Column(String(20), default="PENDING", nullable=False, index=True)
    payment_reference = Column(String(255), nullable=True)
    
    # Timestamps
    paid_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    seller = relationship("SellerProfile", back_populates="seller_advances")
    vehicle = relationship("Vehicle", back_populates="seller_advance")
    
    def __repr__(self):
        return f"<SellerAdvance(id={self.id}, vehicle_id={self.vehicle_id}, amount={self.advance_amount})>"


class MonthlyCharge(Base):
    """
    Monthly listing charge record.
    
    Platform deducts 1% of selling price monthly from advance balance.
    Unique constraint prevents duplicate charges for same month.
    """
    
    __tablename__ = "monthly_charges"
    __table_args__ = (
        UniqueConstraint('vehicle_id', 'charge_month', 'charge_year', name='unique_monthly_charge'),
    )
    
    id = Column(Integer, primary_key=True, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="RESTRICT"), nullable=False, index=True)
    seller_id = Column(Integer, ForeignKey("seller_profiles.id", ondelete="RESTRICT"), nullable=False, index=True)
    
    # Charge Period
    charge_month = Column(Integer, nullable=False)
    charge_year = Column(Integer, nullable=False)
    
    # Charge Calculation
    charge_amount = Column(Numeric(precision=12, scale=2), nullable=False)
    charge_basis = Column(String(50), nullable=False)
    
    # Deduction Method
    deducted_from_advance = Column(Boolean, default=True, nullable=False)
    payment_status = Column(String(20), default="COMPLETED", nullable=False)
    
    # Timestamps
    deducted_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    vehicle = relationship("Vehicle", back_populates="monthly_charges")
    seller = relationship("SellerProfile", back_populates="monthly_charges")
    
    def __repr__(self):
        return f"<MonthlyCharge(id={self.id}, vehicle_id={self.vehicle_id}, {self.charge_month}/{self.charge_year})>"


class SellerBalance(Base):
    """
    Current advance balance per vehicle.
    
    Tracks remaining balance from seller's advance payment.
    When balance reaches zero, listing expires.
    """
    
    __tablename__ = "seller_balances"
    
    id = Column(Integer, primary_key=True, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="RESTRICT"), nullable=False, unique=True, index=True)
    seller_id = Column(Integer, ForeignKey("seller_profiles.id", ondelete="RESTRICT"), nullable=False, index=True)
    
    # Balance Tracking
    initial_advance = Column(Numeric(precision=12, scale=2), nullable=False)
    total_deductions = Column(Numeric(precision=12, scale=2), default=0, nullable=False)
    remaining_balance = Column(Numeric(precision=12, scale=2), nullable=False)
    
    # Timestamps
    last_updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    vehicle = relationship("Vehicle", back_populates="seller_balance")
    seller = relationship("SellerProfile", back_populates="seller_balances")
    
    def __repr__(self):
        return f"<SellerBalance(id={self.id}, vehicle_id={self.vehicle_id}, remaining={self.remaining_balance})>"
