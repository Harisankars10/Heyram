"""
Seller Profile Model

Stores seller-specific information. Each seller can list multiple vehicles
and has financial records (advances, charges, balances).
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Enum as SQLEnum
from sqlalchemy.orm import relationship
import enum

from app.core.database import Base


class VerificationStatus(str, enum.Enum):
    """
    Seller verification status.
    
    - PENDING: Awaiting document verification
    - VERIFIED: Documents verified, can list vehicles
    - REJECTED: Verification failed
    """
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"


class SellerProfile(Base):
    """
    Seller profile with business information.
    
    Contains seller's contact and address details. This information
    is PRIVATE and should NEVER be exposed in public vehicle listings.
    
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
    
    # Primary Key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign Key to User
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    
    # Personal Information
    full_name = Column(String(255), nullable=False)
    phone = Column(String(20), nullable=False)  # PRIVATE - never expose in public APIs
    
    # Address
    address = Column(String(500), nullable=True)
    city = Column(String(100), nullable=False)
    state = Column(String(100), nullable=False)
    pincode = Column(String(10), nullable=True)
    
    # Verification
    verification_status = Column(
        SQLEnum(VerificationStatus),
        default=VerificationStatus.PENDING,
        nullable=False,
        index=True
    )
    verified_at = Column(DateTime, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    # One-to-One with User (parent)
    user = relationship("User", back_populates="seller_profile")
    
    # One-to-Many with Vehicles
    vehicles = relationship(
        "Vehicle",
        back_populates="seller",
        cascade="all, delete-orphan"
    )
    
    # One-to-Many with SellerAdvance
    seller_advances = relationship(
        "SellerAdvance",
        back_populates="seller",
        cascade="all, delete-orphan"
    )
    
    # One-to-Many with MonthlyCharge
    monthly_charges = relationship(
        "MonthlyCharge",
        back_populates="seller",
        cascade="all, delete-orphan"
    )
    
    # One-to-Many with SellerBalance
    seller_balances = relationship(
        "SellerBalance",
        back_populates="seller",
        cascade="all, delete-orphan"
    )
    
    # One-to-Many with SoldVehicle
    sold_vehicles = relationship(
        "SoldVehicle",
        back_populates="seller",
        cascade="all, delete-orphan"
    )
    
    # One-to-Many with Refund
    refunds = relationship(
        "Refund",
        back_populates="seller",
        cascade="all, delete-orphan"
    )
    
    # One-to-Many with UnlockedContact (buyers who unlocked this seller)
    unlocked_by = relationship(
        "UnlockedContact",
        back_populates="seller",
        cascade="all, delete-orphan"
    )
    
    def __repr__(self):
        return f"<SellerProfile(id={self.id}, name='{self.full_name}', city='{self.city}')>"


# Interview Explanation:
# ---------------------
# 
# Critical Security Requirement:
# 
# 1. NEVER expose seller phone/email in public APIs
#    - Buyers must pay subscription to unlock contacts
#    - API endpoints must check authorization before returning phone
#    - Vehicle listing responses exclude seller contact info
# 
# 2. Why separate from User table?
#    - User table is small and fast (authentication only)
#    - Profile table has more fields (less frequently accessed)
#    - Different access patterns (login vs profile view)
#    - Better query performance
# 
# 3. Verification Status:
#    - Sellers must be verified before listing vehicles
#    - Admin reviews documents and approves
#    - Prevents fraudulent sellers
# 
# 4. Why index user_id?
#    - Used in JOIN queries (JOIN seller_profiles ON user_id)
#    - Foreign key constraint requires index
#    - Fast lookup from user to profile
# 
# 5. City and State fields:
#    - Used for vehicle location filtering
#    - Buyers search by location
#    - Could be indexed if search performance issues
# 
# 6. Cascade delete:
#    - When seller is deleted, all their data is deleted
#    - Vehicles, advances, charges, balances, etc.
#    - Maintains data integrity
#    - Complies with data deletion requirements (GDPR)
