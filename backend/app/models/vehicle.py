"""
Vehicle Model

The core entity of the marketplace. Each vehicle listing belongs to a seller
and goes through multiple status transitions (draft → verification → approval → active).
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Enum as SQLEnum, Text, Numeric
from sqlalchemy.orm import relationship
import enum

from app.core.database import Base


class ListingStatus(str, enum.Enum):
    """
    Vehicle listing status workflow.
    
    Workflow: DRAFT → PENDING_VERIFICATION → PENDING_APPROVAL → ACTIVE → SOLD/EXPIRED/REMOVED
    """
    DRAFT = "DRAFT"                           # Seller creating listing
    PENDING_VERIFICATION = "PENDING_VERIFICATION"  # Awaiting AI/manual verification
    PENDING_APPROVAL = "PENDING_APPROVAL"     # Awaiting admin approval
    ACTIVE = "ACTIVE"                         # Live on marketplace (after payment)
    REJECTED = "REJECTED"                     # Admin rejected
    SUSPENDED = "SUSPENDED"                   # Admin suspended
    EXPIRED = "EXPIRED"                       # Advance balance exhausted
    SOLD = "SOLD"                            # Marked as sold by seller
    REMOVED = "REMOVED"                       # Removed by seller


class FuelType(str, enum.Enum):
    """Vehicle fuel type."""
    PETROL = "PETROL"
    DIESEL = "DIESEL"
    CNG = "CNG"
    ELECTRIC = "ELECTRIC"
    HYBRID = "HYBRID"


class TransmissionType(str, enum.Enum):
    """Vehicle transmission type."""
    MANUAL = "MANUAL"
    AUTOMATIC = "AUTOMATIC"
    SEMI_AUTOMATIC = "SEMI_AUTOMATIC"


class ConditionRating(str, enum.Enum):
    """Vehicle condition rating."""
    EXCELLENT = "EXCELLENT"
    GOOD = "GOOD"
    FAIR = "FAIR"
    POOR = "POOR"


class Vehicle(Base):
    """
    Vehicle listing model.
    
    Contains complete vehicle information including specifications,
    condition, pricing, and listing status.
    
    Relationships:
    - ONE seller (owner)
    - MANY images
    - MANY documents
    - ONE seller_advance (payment)
    - MANY monthly_charges
    - ONE seller_balance
    - ONE sold_vehicle record (if sold)
    - MANY saved_by buyers (favourites)
    - MANY document_verifications (AI results)
    - MANY condition_reports (AI results)
    - MANY price_recommendations (AI results)
    """
    
    __tablename__ = "vehicles"
    
    # Primary Key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign Key to Seller
    seller_id = Column(Integer, ForeignKey("seller_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Basic Information
    brand = Column(String(100), nullable=False, index=True)
    model = Column(String(100), nullable=False, index=True)
    variant = Column(String(100), nullable=True)
    
    # Year Information
    manufacturing_year = Column(Integer, nullable=False, index=True)
    registration_year = Column(Integer, nullable=False)
    registration_number = Column(String(50), nullable=True, unique=True)
    
    # Technical Specifications
    fuel_type = Column(SQLEnum(FuelType), nullable=False, index=True)
    transmission = Column(SQLEnum(TransmissionType), nullable=False, index=True)
    kilometers_driven = Column(Integer, nullable=False, index=True)
    num_owners = Column(Integer, nullable=False, default=1, index=True)
    
    # Physical Attributes
    color = Column(String(50), nullable=True)
    
    # Pricing
    selling_price = Column(Numeric(precision=12, scale=2), nullable=False, index=True)
    
    # Location
    location = Column(String(255), nullable=False, index=True)  # City/Area
    
    # Condition Information
    engine_condition = Column(SQLEnum(ConditionRating), nullable=True)
    exterior_condition = Column(SQLEnum(ConditionRating), nullable=True)
    interior_condition = Column(SQLEnum(ConditionRating), nullable=True)
    
    # History
    accident_history = Column(Text, nullable=True)
    service_history = Column(Text, nullable=True)
    modifications = Column(Text, nullable=True)
    
    # Description
    description = Column(Text, nullable=True)
    
    # Listing Status
    listing_status = Column(
        SQLEnum(ListingStatus),
        default=ListingStatus.DRAFT,
        nullable=False,
        index=True
    )
    
    # Important Dates
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    submitted_at = Column(DateTime, nullable=True)  # When submitted for verification
    approved_at = Column(DateTime, nullable=True)   # When admin approved
    activated_at = Column(DateTime, nullable=True)  # When payment completed and listing went live
    sold_at = Column(DateTime, nullable=True)       # When marked as sold
    
    # Relationships
    # Many-to-One with Seller
    seller = relationship("SellerProfile", back_populates="vehicles")
    
    # One-to-Many with VehicleImage
    images = relationship(
        "VehicleImage",
        back_populates="vehicle",
        cascade="all, delete-orphan",
        order_by="VehicleImage.image_order"
    )
    
    # One-to-Many with VehicleDocument
    documents = relationship(
        "VehicleDocument",
        back_populates="vehicle",
        cascade="all, delete-orphan"
    )
    
    # One-to-One with SellerAdvance
    seller_advance = relationship(
        "SellerAdvance",
        back_populates="vehicle",
        uselist=False,
        cascade="all, delete-orphan"
    )
    
    # One-to-Many with MonthlyCharge
    monthly_charges = relationship(
        "MonthlyCharge",
        back_populates="vehicle",
        cascade="all, delete-orphan",
        order_by="desc(MonthlyCharge.created_at)"
    )
    
    # One-to-One with SellerBalance
    seller_balance = relationship(
        "SellerBalance",
        back_populates="vehicle",
        uselist=False,
        cascade="all, delete-orphan"
    )
    
    # One-to-One with SoldVehicle
    sold_vehicle = relationship(
        "SoldVehicle",
        back_populates="vehicle",
        uselist=False,
        cascade="all, delete-orphan"
    )
    
    # One-to-Many with SavedVehicle
    saved_by = relationship(
        "SavedVehicle",
        back_populates="vehicle",
        cascade="all, delete-orphan"
    )
    
    # One-to-Many with DocumentVerification (AI)
    document_verifications = relationship(
        "DocumentVerification",
        back_populates="vehicle",
        cascade="all, delete-orphan"
    )
    
    # One-to-Many with VehicleConditionReport (AI)
    condition_reports = relationship(
        "VehicleConditionReport",
        back_populates="vehicle",
        cascade="all, delete-orphan"
    )
    
    # One-to-Many with PriceRecommendation (AI)
    price_recommendations = relationship(
        "PriceRecommendation",
        back_populates="vehicle",
        cascade="all, delete-orphan"
    )
    
    def __repr__(self):
        return f"<Vehicle(id={self.id}, {self.brand} {self.model}, price={self.selling_price}, status='{self.listing_status}')>"


# Interview Explanation:
# ---------------------
# 
# Vehicle Listing Workflow:
# 
# 1. Status Transitions:
#    DRAFT: Seller fills form but hasn't submitted
#    ↓
#    PENDING_VERIFICATION: Seller submitted, awaiting document check
#    ↓
#    PENDING_APPROVAL: Documents verified, awaiting admin approval
#    ↓
#    ACTIVE: Admin approved + Payment received = Live on marketplace
#    ↓
#    SOLD/EXPIRED/REMOVED: Final states
# 
# 2. Why so many indexes?
#    - brand, model: Search by make/model
#    - manufacturing_year: Filter by year range
#    - fuel_type, transmission: Common filters
#    - selling_price: Sort by price, filter by budget
#    - location: Search nearby vehicles
#    - listing_status: Only show ACTIVE vehicles to buyers
#    - kilometers_driven: Filter by usage
#    - num_owners: Filter by ownership history
# 
# 3. Numeric type for price:
#    - DECIMAL(12, 2) = up to 9,999,999,999.99
#    - Exact decimal representation (no floating point errors)
#    - Critical for financial calculations
#    - Example: 850000.00 for ₹8.5 lakh
# 
# 4. Registration number unique:
#    - Each vehicle has unique registration
#    - Prevents duplicate listings
#    - Can verify ownership
# 
# 5. Text fields for history:
#    - accident_history: Free text description
#    - service_history: Maintenance records
#    - modifications: Any changes made
#    - Flexible format, seller describes in detail
# 
# 6. Important dates tracking:
#    - created_at: When listing created
#    - submitted_at: When submitted for review
#    - approved_at: When admin approved
#    - activated_at: When payment completed
#    - sold_at: When marked as sold
#    - Complete audit trail of listing lifecycle
# 
# 7. Why cascade delete?
#    - Vehicle deleted → delete images, documents, charges
#    - Maintains referential integrity
#    - No orphaned records
#    - Clean database
