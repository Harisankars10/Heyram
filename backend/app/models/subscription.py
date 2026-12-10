"""
Buyer Subscription and Contact Unlocking Models

Subscription system: ₹1,000 for 7 days, unlock up to 5 UNIQUE sellers.
Same seller multiple times = only 1 count.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, DateTime, ForeignKey, Boolean, Numeric, Text, UniqueConstraint
from sqlalchemy.orm import relationship

from app.core.database import Base


class BuyerSubscription(Base):
    """
    Buyer contact-access subscription.
    
    Business Rules:
    - Amount: ₹1,000 (fixed)
    - Duration: 7 days from payment
    - Max contacts: 5 UNIQUE sellers
    - Count UNIQUE seller_id, not vehicle_id
    
    Relationships:
    - ONE buyer
    - ONE payment_transaction
    - MANY unlocked_contacts
    """
    
    __tablename__ = "buyer_subscriptions"
    
    id = Column(Integer, primary_key=True, index=True)
    buyer_id = Column(Integer, ForeignKey("buyer_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    payment_transaction_id = Column(Integer, ForeignKey("payment_transactions.id"), nullable=True, index=True)
    
    # Subscription Details
    subscription_amount = Column(Numeric(precision=10, scale=2), nullable=False)
    start_date = Column(DateTime, nullable=False)
    end_date = Column(DateTime, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    
    # Contact Limits
    max_contacts = Column(Integer, default=5, nullable=False)
    used_contacts = Column(Integer, default=0, nullable=False)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    buyer = relationship("BuyerProfile", back_populates="subscriptions")
    
    unlocked_contacts = relationship(
        "UnlockedContact",
        back_populates="subscription",
        cascade="all, delete-orphan",
        order_by="UnlockedContact.unlocked_at"
    )
    
    def __repr__(self):
        return f"<BuyerSubscription(id={self.id}, buyer_id={self.buyer_id}, active={self.is_active})>"


class UnlockedContact(Base):
    """
    Record of unlocked seller contacts.
    
    Each record represents one buyer unlocking one seller.
    Count UNIQUE seller_id per subscription (business rule).
    
    Unique constraint prevents duplicate (subscription_id, vehicle_id).
    """
    
    __tablename__ = "unlocked_contacts"
    __table_args__ = (
        UniqueConstraint('buyer_subscription_id', 'vehicle_id', name='unique_subscription_vehicle_unlock'),
    )
    
    id = Column(Integer, primary_key=True, index=True)
    buyer_subscription_id = Column(Integer, ForeignKey("buyer_subscriptions.id", ondelete="CASCADE"), nullable=False, index=True)
    buyer_id = Column(Integer, ForeignKey("buyer_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    seller_id = Column(Integer, ForeignKey("seller_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    
    unlocked_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    subscription = relationship("BuyerSubscription", back_populates="unlocked_contacts")
    buyer = relationship("BuyerProfile", back_populates="unlocked_contacts")
    seller = relationship("SellerProfile", back_populates="unlocked_by")
    
    def __repr__(self):
        return f"<UnlockedContact(id={self.id}, buyer_id={self.buyer_id}, seller_id={self.seller_id})>"


class SavedVehicle(Base):
    """
    Buyer's saved/favourite vehicles.
    
    Unique constraint prevents duplicate favourites.
    """
    
    __tablename__ = "saved_vehicles"
    __table_args__ = (
        UniqueConstraint('buyer_id', 'vehicle_id', name='unique_saved_vehicle'),
    )
    
    id = Column(Integer, primary_key=True, index=True)
    buyer_id = Column(Integer, ForeignKey("buyer_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    
    saved_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    buyer = relationship("BuyerProfile", back_populates="saved_vehicles")
    vehicle = relationship("Vehicle", back_populates="saved_by")
    
    def __repr__(self):
        return f"<SavedVehicle(id={self.id}, buyer_id={self.buyer_id}, vehicle_id={self.vehicle_id})>"


class VehicleComparison(Base):
    """
    Vehicle comparison history for analytics.
    comparison_data stores JSON string of vehicle IDs and attributes.
    """
    
    __tablename__ = "vehicle_comparisons"
    
    id = Column(Integer, primary_key=True, index=True)
    buyer_id = Column(Integer, ForeignKey("buyer_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Comparison Data (JSON as text)
    comparison_data = Column(Text, nullable=True)
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    buyer = relationship("BuyerProfile", back_populates="comparisons")
    
    def __repr__(self):
        return f"<VehicleComparison(id={self.id}, buyer_id={self.buyer_id})>"
