"""
Buyer Subscription and Contact Unlocking Models

Handles the buyer contact-access subscription system:
- Buyer pays ₹1,000 for 7 days of access
- Can unlock up to 5 UNIQUE seller contacts
- Same seller multiple times = only 1 count
"""

from datetime import datetime
from sqlalchemy import Column, Integer, DateTime, ForeignKey, Boolean, Numeric, UniqueConstraint
from sqlalchemy.orm import relationship

from app.core.database import Base


class BuyerSubscription(Base):
    """
    Buyer contact-access subscription.
    
    Business Rules:
    - Amount: ₹1,000 (fixed)
    - Duration: 7 days from payment
    - Max contacts: 5 UNIQUE sellers
    - After expiry: Must purchase new subscription
    
    Critical: Count UNIQUE seller_id, not vehicle_id
    - Same seller with 3 vehicles = 1 contact used
    - Different sellers = separate counts
    
    Relationships:
    - ONE buyer
    - ONE payment_transaction
    - MANY unlocked_contacts
    """
    
    __tablename__ = "buyer_subscriptions"
    
    # Primary Key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign Keys
    buyer_id = Column(Integer, ForeignKey("buyer_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    payment_transaction_id = Column(Integer, ForeignKey("payment_transactions.id"), nullable=True, index=True)
    
    # Subscription Details
    subscription_amount = Column(Numeric(precision=10, scale=2), nullable=False)  # ₹1,000
    start_date = Column(DateTime, nullable=False)
    end_date = Column(DateTime, nullable=False)  # start_date + 7 days
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    
    # Contact Limits
    max_contacts = Column(Integer, default=5, nullable=False)  # 5 unique sellers
    used_contacts = Column(Integer, default=0, nullable=False)  # Count of unique sellers unlocked
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    buyer = relationship("BuyerProfile", back_populates="subscriptions")
    
    # One-to-Many with UnlockedContact
    unlocked_contacts = relationship(
        "UnlockedContact",
        back_populates="subscription",
        cascade="all, delete-orphan",
        order_by="UnlockedContact.unlocked_at"
    )
    
    def __repr__(self):
        return f"<BuyerSubscription(id={self.id}, buyer_id={self.buyer_id}, active={self.is_active}, used={self.used_contacts}/{self.max_contacts})>"


class UnlockedContact(Base):
    """
    Record of unlocked seller contacts.
    
    Each record represents one buyer unlocking one seller's contact.
    
    Critical Business Logic:
    - Count UNIQUE seller_id per subscription
    - Same seller + different vehicle = NO new count
    - Different seller = new count (if < 5)
    
    Example:
    Buyer unlocks:
    1. Vehicle A (Seller X) → used_contacts = 1
    2. Vehicle B (Seller X) → used_contacts = 1 (same seller!)
    3. Vehicle C (Seller Y) → used_contacts = 2
    4. Vehicle D (Seller Z) → used_contacts = 3
    
    Unique constraint prevents duplicate (subscription_id, seller_id, vehicle_id)
    
    Relationships:
    - ONE buyer_subscription
    - ONE buyer
    - ONE seller (whose contact was unlocked)
    - ONE vehicle (which listing was accessed)
    """
    
    __tablename__ = "unlocked_contacts"
    __table_args__ = (
        # Prevent unlocking same vehicle twice in same subscription
        UniqueConstraint('buyer_subscription_id', 'vehicle_id', name='unique_subscription_vehicle_unlock'),
    )
    
    # Primary Key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign Keys
    buyer_subscription_id = Column(Integer, ForeignKey("buyer_subscriptions.id", ondelete="CASCADE"), nullable=False, index=True)
    buyer_id = Column(Integer, ForeignKey("buyer_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    seller_id = Column(Integer, ForeignKey("seller_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Timestamp
    unlocked_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    subscription = relationship("BuyerSubscription", back_populates="unlocked_contacts")
    buyer = relationship("BuyerProfile", back_populates="unlocked_contacts")
    seller = relationship("SellerProfile", back_populates="unlocked_by")
    
    def __repr__(self):
        return f"<UnlockedContact(id={self.id}, buyer_id={self.buyer_id}, seller_id={self.seller_id}, vehicle_id={self.vehicle_id})>"


class SavedVehicle(Base):
    """
    Buyer's saved/favourite vehicles.
    
    Allows buyers to "bookmark" vehicles they're interested in.
    Unique constraint prevents duplicate favourites.
    
    Relationships:
    - ONE buyer
    - ONE vehicle
    """
    
    __tablename__ = "saved_vehicles"
    __table_args__ = (
        UniqueConstraint('buyer_id', 'vehicle_id', name='unique_saved_vehicle'),
    )
    
    # Primary Key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign Keys
    buyer_id = Column(Integer, ForeignKey("buyer_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Timestamp
    saved_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    buyer = relationship("BuyerProfile", back_populates="saved_vehicles")
    vehicle = relationship("Vehicle", back_populates="saved_by")
    
    def __repr__(self):
        return f"<SavedVehicle(id={self.id}, buyer_id={self.buyer_id}, vehicle_id={self.vehicle_id})>"


class VehicleComparison(Base):
    """
    Vehicle comparison history.
    
    Stores when buyers compare vehicles. Used for analytics.
    comparison_data can store JSON with compared vehicle IDs and attributes.
    
    Relationships:
    - ONE buyer
    """
    
    __tablename__ = "vehicle_comparisons"
    
    # Primary Key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign Key to Buyer
    buyer_id = Column(Integer, ForeignKey("buyer_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Comparison Data (JSON string)
    comparison_data = Column(Integer, nullable=True)  # JSON string of vehicle IDs and attributes
    
    # Timestamp
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    buyer = relationship("BuyerProfile", back_populates="comparisons")
    
    def __repr__(self):
        return f"<VehicleComparison(id={self.id}, buyer_id={self.buyer_id})>"


# Interview Explanation:
# ---------------------
# 
# Contact Unlocking Business Logic (CRITICAL):
# 
# 1. The Challenge:
#    - Buyer pays ₹1,000
#    - Gets to unlock 5 UNIQUE sellers
#    - Same seller with multiple vehicles = 1 count
#    
#    Problem: How to count unique sellers?
# 
# 2. Solution:
#    When buyer clicks "Show Contact" on a vehicle:
#    
#    a) Check if subscription is active and not expired
#    b) Count unique sellers already unlocked:
#       SELECT COUNT(DISTINCT seller_id)
#       FROM unlocked_contacts
#       WHERE buyer_subscription_id = ?
#    
#    c) Check if THIS seller already unlocked:
#       SELECT * FROM unlocked_contacts
#       WHERE buyer_subscription_id = ? AND seller_id = ?
#    
#    d) Decision logic:
#       - If seller already unlocked: Show contact (no new count)
#       - If unique_sellers < 5: Unlock, increment used_contacts
#       - If unique_sellers >= 5: Reject "Contact limit reached"
# 
# 3. Example Scenario:
#    Buyer has subscription (5 contacts max, 0 used)
#    
#    Action 1: Unlock Vehicle #101 (Seller #1)
#    - Unique sellers: 0 → Check passes
#    - Seller #1 not unlocked → New unlock
#    - Create UnlockedContact record
#    - Increment used_contacts: 0 → 1
#    - Show contact
#    
#    Action 2: Unlock Vehicle #102 (Seller #1 again)
#    - Unique sellers: 1 (Seller #1)
#    - Seller #1 already unlocked → Existing unlock
#    - Don't increment used_contacts
#    - Show contact
#    
#    Action 3: Unlock Vehicle #103 (Seller #2)
#    - Unique sellers: 1 (only Seller #1)
#    - Seller #2 not unlocked → New unlock
#    - Create UnlockedContact record
#    - Increment used_contacts: 1 → 2
#    - Show contact
#    
#    ... continue until 5 unique sellers ...
#    
#    Action 6: Try to unlock Vehicle #110 (Seller #6)
#    - Unique sellers: 5 (Sellers 1-5)
#    - Seller #6 not unlocked → Would be 6th
#    - used_contacts >= max_contacts
#    - REJECT: "Contact limit reached"
# 
# 4. Why track both subscription and individual unlocks?
#    - Subscription: Overall access period and limits
#    - UnlockedContact: Detailed audit trail
#    
#    Benefits:
#    - Know exactly when buyer unlocked which seller
#    - Can show buyer their unlock history
#    - Analytics: Which sellers get unlocked most
#    - Dispute resolution: Proof of access
# 
# 5. Unique Constraint on SavedVehicle:
#    Prevents buyer from saving same vehicle twice
#    
#    Without constraint:
#    - Buyer clicks "Save" twice
#    - Two duplicate records
#    - Bad UX showing duplicates
#    
#    With constraint:
#    - Database rejects duplicate
#    - Application can show "Already saved"
# 
# 6. 7-Day Expiry Check:
#    Current time > end_date:
#    - Subscription expired
#    - Can't unlock new contacts
#    - Previously unlocked contacts still visible (optional design choice)
#    
#    SQL:
#    SELECT * FROM buyer_subscriptions
#    WHERE buyer_id = ?
#      AND is_active = true
#      AND end_date >= NOW()
#    ORDER BY created_at DESC
#    LIMIT 1
# 
# 7. Payment Integration:
#    payment_transaction_id links to PaymentTransaction
#    - Know which payment created subscription
#    - Issue refunds if needed
#    - Reconcile accounts
#    - Audit trail
# 
# 8. Why separate used_contacts and COUNT(DISTINCT)?
#    Performance optimization:
#    - used_contacts: Quick read (one column)
#    - COUNT(DISTINCT): Requires subquery/join
#    
#    Trade-off:
#    - Faster reads
#    - Must keep used_contacts in sync
#    - Potential for inconsistency if not careful
#    
#    Best practice: Update used_contacts in transaction
