"""
User Model - Core Authentication

This model handles user authentication for all user types (Seller, Buyer, Admin).
Each user has ONE role and ONE associated profile (seller_profile OR buyer_profile).
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Enum as SQLEnum
from sqlalchemy.orm import relationship
import enum

from app.core.database import Base


class UserRole(str, enum.Enum):
    """
    User role enumeration.
    
    Each user must have exactly one role:
    - SELLER: Can list vehicles, receive payments
    - BUYER: Can search vehicles, purchase subscriptions
    - ADMIN: Can manage users, approve listings
    """
    SELLER = "SELLER"
    BUYER = "BUYER"
    ADMIN = "ADMIN"


class User(Base):
    """
    User authentication model.
    
    This is the central authentication table. Every user (seller, buyer, admin)
    has an entry here. The role determines which profile table to check.
    
    Relationships:
    - ONE seller_profile (if role is SELLER)
    - ONE buyer_profile (if role is BUYER)
    - MANY notifications
    - MANY audit_logs
    - MANY payment_transactions
    """
    
    __tablename__ = "users"
    
    # Primary Key
    id = Column(Integer, primary_key=True, index=True)
    
    # Authentication Fields
    email = Column(String(255), unique=True, index=True, nullable=False)
    username = Column(String(100), unique=True, index=True, nullable=True)
    password_hash = Column(String(255), nullable=False)
    
    # Role and Status
    role = Column(SQLEnum(UserRole), nullable=False, index=True)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    is_verified = Column(Boolean, default=False, nullable=False)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    last_login_at = Column(DateTime, nullable=True)
    
    # Relationships
    # One-to-One with seller_profile (if role is SELLER)
    seller_profile = relationship(
        "SellerProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan"
    )
    
    # One-to-One with buyer_profile (if role is BUYER)
    buyer_profile = relationship(
        "BuyerProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan"
    )
    
    # One-to-Many with notifications
    notifications = relationship(
        "Notification",
        back_populates="user",
        cascade="all, delete-orphan"
    )
    
    # One-to-Many with audit_logs
    audit_logs = relationship(
        "AuditLog",
        back_populates="user",
        cascade="all, delete-orphan"
    )
    
    # One-to-Many with payment_transactions
    payment_transactions = relationship(
        "PaymentTransaction",
        back_populates="user",
        cascade="all, delete-orphan"
    )
    
    def __repr__(self):
        return f"<User(id={self.id}, email='{self.email}', role='{self.role}')>"


# Interview Explanation:
# ---------------------
# 
# Database Design Decisions:
# 
# 1. Why separate User and Profile tables?
#    - User table handles AUTHENTICATION (login, password)
#    - Profile tables handle BUSINESS DATA (name, phone, address)
#    - Separation of concerns: auth logic separate from business logic
#    - Security: Password hash isolated from frequently accessed profile data
# 
# 2. Why use Enum for roles?
#    - Type safety: Can't accidentally set invalid role
#    - Database constraint: Only allows valid values
#    - Self-documenting: Clear what roles exist
#    - Easy to query: role == UserRole.SELLER
# 
# 3. Why index certain columns?
#    - email: Frequently used for login (WHERE email = ?)
#    - role: Used for filtering (WHERE role = 'SELLER')
#    - is_active: Used for filtering active users
#    - Indexes speed up SELECT queries but slow down INSERT/UPDATE
# 
# 4. What is cascade="all, delete-orphan"?
#    - When user is deleted, automatically delete their profile
#    - "orphan": If profile loses its user reference, delete it
#    - Maintains referential integrity
#    - Prevents orphaned records in database
# 
# 5. Timestamps:
#    - created_at: Never changes (audit trail)
#    - updated_at: Automatically updates on modification
#    - last_login_at: Track user activity
# 
# 6. Why nullable=False on required fields?
#    - Database enforces data integrity
#    - Can't create incomplete records
#    - Prevents bugs from missing data
#    - Better than application-level validation alone
