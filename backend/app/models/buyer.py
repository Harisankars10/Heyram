"""
Buyer Profile Model

Stores buyer-specific information. Buyers can search vehicles,
save favourites, and purchase subscriptions to unlock seller contacts.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship

from app.core.database import Base


class BuyerProfile(Base):
    """
    Buyer profile with preferences and contact information.
    
    Buyers use the platform to:
    - Search for vehicles
    - Save favourite vehicles
    - Purchase subscriptions (₹1,000 for 7 days, 5 unique contacts)
    - Unlock seller contact information
    - Compare vehicles
    
    Relationships:
    - ONE user (parent)
    - MANY buyer_subscriptions
    - MANY saved_vehicles (favourites)
    - MANY unlocked_contacts
    - MANY vehicle_comparisons
    """
    
    __tablename__ = "buyer_profiles"
    
    # Primary Key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign Key to User
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    
    # Personal Information
    full_name = Column(String(255), nullable=False)
    phone = Column(String(20), nullable=True)
    
    # Location (for showing nearby vehicles)
    city = Column(String(100), nullable=True)
    state = Column(String(100), nullable=True)
    
    # Preferences (JSON stored as text, can be expanded)
    preferences = Column(Text, nullable=True)  # e.g., preferred brands, budget range
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    # One-to-One with User (parent)
    user = relationship("User", back_populates="buyer_profile")
    
    # One-to-Many with BuyerSubscription
    subscriptions = relationship(
        "BuyerSubscription",
        back_populates="buyer",
        cascade="all, delete-orphan",
        order_by="desc(BuyerSubscription.created_at)"  # Most recent first
    )
    
    # One-to-Many with SavedVehicle (favourites)
    saved_vehicles = relationship(
        "SavedVehicle",
        back_populates="buyer",
        cascade="all, delete-orphan"
    )
    
    # One-to-Many with UnlockedContact
    unlocked_contacts = relationship(
        "UnlockedContact",
        back_populates="buyer",
        cascade="all, delete-orphan"
    )
    
    # One-to-Many with VehicleComparison
    comparisons = relationship(
        "VehicleComparison",
        back_populates="buyer",
        cascade="all, delete-orphan"
    )
    
    def __repr__(self):
        return f"<BuyerProfile(id={self.id}, name='{self.full_name}')>"


# Interview Explanation:
# ---------------------
# 
# Buyer vs Seller Differences:
# 
# 1. Buyer phone is optional:
#    - Sellers MUST provide phone (for transaction contact)
#    - Buyers CAN provide phone (but not required)
#    - Buyers are contacting sellers, not vice versa
# 
# 2. No verification required:
#    - Sellers need verification (listing privilege)
#    - Buyers don't need verification (just browsing)
#    - Reduces friction for buyers
# 
# 3. Preferences field:
#    - Store buyer's search preferences
#    - Can be used for personalized recommendations
#    - Stored as text (JSON) for flexibility
#    - Example: {"preferred_brands": ["Honda", "Toyota"], "max_budget": 1000000}
# 
# 4. Order of subscriptions:
#    - order_by="desc(...)" returns most recent first
#    - Easy to get current/active subscription
#    - SQL: ORDER BY created_at DESC
# 
# 5. Saved vehicles (favourites):
#    - Buyers can "bookmark" vehicles
#    - Quick access to interesting listings
#    - Similar to "wishlist" in e-commerce
# 
# 6. Unlocked contacts:
#    - Track which sellers this buyer has unlocked
#    - Used to count unique sellers (max 5)
#    - Prevents duplicate counting
# 
# 7. Comparisons:
#    - Buyers can compare multiple vehicles
#    - Stores comparison history
#    - Can be used for analytics
