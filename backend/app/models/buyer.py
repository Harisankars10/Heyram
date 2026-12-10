"""
Buyer Profile Model - Stores buyer preferences and information.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship

from app.core.database import Base


class BuyerProfile(Base):
    """
    Buyer profile with preferences and contact information.
    
    Buyers can search vehicles, save favourites, purchase subscriptions
    (₹1,000 for 7 days, 5 unique seller contacts), and unlock seller contacts.
    
    Relationships:
    - ONE user (parent)
    - MANY buyer_subscriptions
    - MANY saved_vehicles (favourites)
    - MANY unlocked_contacts
    - MANY vehicle_comparisons
    """
    
    __tablename__ = "buyer_profiles"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    
    # Personal Information
    full_name = Column(String(255), nullable=False)
    phone = Column(String(20), nullable=True)
    
    # Location
    city = Column(String(100), nullable=True)
    state = Column(String(100), nullable=True)
    
    # Preferences (JSON as text)
    preferences = Column(Text, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    user = relationship("User", back_populates="buyer_profile")
    
    subscriptions = relationship(
        "BuyerSubscription",
        back_populates="buyer",
        cascade="all, delete-orphan",
        order_by="desc(BuyerSubscription.created_at)"
    )
    
    saved_vehicles = relationship(
        "SavedVehicle",
        back_populates="buyer",
        cascade="all, delete-orphan"
    )
    
    unlocked_contacts = relationship(
        "UnlockedContact",
        back_populates="buyer",
        cascade="all, delete-orphan"
    )
    
    comparisons = relationship(
        "VehicleComparison",
        back_populates="buyer",
        cascade="all, delete-orphan"
    )
    
    def __repr__(self):
        return f"<BuyerProfile(id={self.id}, name='{self.full_name}')>"
