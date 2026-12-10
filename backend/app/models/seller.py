"""
Seller Profile Model - Stores seller business information.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship
import enum

from app.core.database import Base


class VerificationStatus(str, enum.Enum):
    """Seller verification status."""
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"


class SellerProfile(Base):
    """
    Seller profile with contact and address details.
    
    SECURITY: Phone/email are PRIVATE - never expose in public APIs.
    Only buyers with active subscriptions can unlock seller contacts.
    
    Relationships:
    - ONE user (parent)
    - MANY vehicles
    - MANY seller_advances
    - MANY monthly_charges
    - MANY seller_balances
    - MANY sold_vehicles
    - MANY refunds
    """
    
    __tablename__ = "seller_profiles"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    
    # Personal Information (PRIVATE)
    full_name = Column(String(255), nullable=False)
    phone = Column(String(20), nullable=False)
    
    # Address
    address = Column(String(500), nullable=True)
    city = Column(String(100), nullable=False)
    state = Column(String(100), nullable=False)
    pincode = Column(String(10), nullable=True)
    
    # Verification
    verification_status = Column(String(20), default="PENDING", nullable=False, index=True)
    verified_at = Column(DateTime, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    user = relationship("User", back_populates="seller_profile")
    
    vehicles = relationship(
        "Vehicle",
        back_populates="seller",
        cascade="all, delete-orphan"
    )
    
    seller_advances = relationship(
        "SellerAdvance",
        back_populates="seller",
        cascade="all, delete-orphan"
    )
    
    monthly_charges = relationship(
        "MonthlyCharge",
        back_populates="seller",
        cascade="all, delete-orphan"
    )
    
    seller_balances = relationship(
        "SellerBalance",
        back_populates="seller",
        cascade="all, delete-orphan"
    )
    
    sold_vehicles = relationship(
        "SoldVehicle",
        back_populates="seller",
        cascade="all, delete-orphan"
    )
    
    refunds = relationship(
        "Refund",
        back_populates="seller",
        cascade="all, delete-orphan"
    )
    
    unlocked_by = relationship(
        "UnlockedContact",
        back_populates="seller",
        cascade="all, delete-orphan"
    )
    
    def __repr__(self):
        return f"<SellerProfile(id={self.id}, name='{self.full_name}', city='{self.city}')>"
