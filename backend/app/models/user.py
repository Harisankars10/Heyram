"""
User Model - Core authentication for all user types.
"""

from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import relationship
import enum

from app.core.database import Base


class UserRole(str, enum.Enum):
    """User role enumeration."""
    SELLER = "SELLER"
    BUYER = "BUYER"
    ADMIN = "ADMIN"


class User(Base):
    """
    User authentication model.
    
    Central authentication table for all users. Role determines profile type.
    
    Relationships:
    - ONE seller_profile (if SELLER)
    - ONE buyer_profile (if BUYER)
    - MANY notifications
    - MANY audit_logs
    - MANY payment_transactions
    """
    
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    
    # Authentication
    email = Column(String(255), unique=True, index=True, nullable=False)
    username = Column(String(100), unique=True, index=True, nullable=True)
    password_hash = Column(String(255), nullable=False)
    
    # Role and Status
    role = Column(String(20), nullable=False, index=True)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    is_verified = Column(Boolean, default=False, nullable=False)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    last_login_at = Column(DateTime, nullable=True)
    last_password_change_at = Column(DateTime, nullable=True)
    
    # Relationships
    seller_profile = relationship(
        "SellerProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan"
    )
    
    buyer_profile = relationship(
        "BuyerProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan"
    )
    
    notifications = relationship(
        "Notification",
        back_populates="user",
        cascade="all, delete-orphan"
    )
    
    audit_logs = relationship(
        "AuditLog",
        back_populates="user",
        passive_deletes=True
    )
    
    payment_transactions = relationship(
        "PaymentTransaction",
        back_populates="user"
    )
    
    otp_verifications = relationship(
        "OTPVerification",
        back_populates="user",
        cascade="all, delete-orphan"
    )
    
    revoked_tokens = relationship(
        "RevokedToken",
        back_populates="user",
        passive_deletes=True
    )
    
    def __repr__(self):
        return f"<User(id={self.id}, email='{self.email}', role='{self.role}')>"


class RevokedToken(Base):
    """Revoked JWT token store for logout and single-use password reset enforcement."""

    __tablename__ = "revoked_tokens"

    id = Column(Integer, primary_key=True, index=True)
    jti = Column(String(64), unique=True, nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    token_type = Column(String(30), default="access", nullable=False)
    revoked_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False)
    expires_at = Column(DateTime, nullable=True, index=True)

    user = relationship("User", back_populates="revoked_tokens")

    def __repr__(self):
        return f"<RevokedToken(id={self.id}, jti='{self.jti}', type='{self.token_type}')>"
