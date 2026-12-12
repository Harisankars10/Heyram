"""
Vehicle Model - Core entity of the marketplace.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text, Numeric
from sqlalchemy.orm import relationship
import enum

from app.core.database import Base


class ListingStatus(str, enum.Enum):
    """Vehicle listing status workflow."""
    DRAFT = "DRAFT"
    PENDING_VERIFICATION = "PENDING_VERIFICATION"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    ACTIVE = "ACTIVE"
    REJECTED = "REJECTED"
    SUSPENDED = "SUSPENDED"
    EXPIRED = "EXPIRED"
    SOLD = "SOLD"
    REMOVED = "REMOVED"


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
    Vehicle listing model with complete specifications and status workflow.
    
    Status transitions: DRAFT → PENDING_VERIFICATION → PENDING_APPROVAL → ACTIVE → SOLD/EXPIRED/REMOVED
    """
    
    __tablename__ = "vehicles"
    
    id = Column(Integer, primary_key=True, index=True)
    seller_id = Column(Integer, ForeignKey("seller_profiles.id", ondelete="RESTRICT"), nullable=False, index=True)
    
    # Basic Information
    brand = Column(String(100), nullable=False, index=True)
    model = Column(String(100), nullable=False, index=True)
    variant = Column(String(100), nullable=True)
    
    # Year Information
    manufacturing_year = Column(Integer, nullable=False, index=True)
    registration_year = Column(Integer, nullable=False)
    registration_number = Column(String(50), nullable=True, unique=True)
    
    # Technical Specifications
    fuel_type = Column(String(20), nullable=False, index=True)
    transmission = Column(String(20), nullable=False, index=True)
    kilometers_driven = Column(Integer, nullable=False, index=True)
    num_owners = Column(Integer, nullable=False, default=1, index=True)
    
    # Physical Attributes
    color = Column(String(50), nullable=True)
    
    # Pricing
    selling_price = Column(Numeric(precision=12, scale=2), nullable=False, index=True)
    
    # Location
    location = Column(String(255), nullable=False, index=True)
    
    # Condition Information
    engine_condition = Column(String(20), nullable=True)
    exterior_condition = Column(String(20), nullable=True)
    interior_condition = Column(String(20), nullable=True)
    
    # History
    accident_history = Column(Text, nullable=True)
    service_history = Column(Text, nullable=True)
    modifications = Column(Text, nullable=True)
    
    # Description
    description = Column(Text, nullable=True)
    
    # Listing Status
    listing_status = Column(String(30), default="DRAFT", nullable=False, index=True)
    
    # Important Dates
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    submitted_at = Column(DateTime, nullable=True)
    approved_at = Column(DateTime, nullable=True)
    activated_at = Column(DateTime, nullable=True)
    sold_at = Column(DateTime, nullable=True)
    expired_at = Column(DateTime, nullable=True)
    # Why the listing is in its current non-active state (expiry, rejection, suspension)
    status_reason = Column(Text, nullable=True)
    
    # Relationships
    seller = relationship("SellerProfile", back_populates="vehicles")
    
    images = relationship(
        "VehicleImage",
        back_populates="vehicle",
        cascade="all, delete-orphan",
        order_by="VehicleImage.image_order"
    )
    
    documents = relationship(
        "VehicleDocument",
        back_populates="vehicle",
        cascade="all, delete-orphan"
    )
    
    seller_advance = relationship(
        "SellerAdvance",
        back_populates="vehicle",
        uselist=False
    )
    
    monthly_charges = relationship(
        "MonthlyCharge",
        back_populates="vehicle",
        order_by="desc(MonthlyCharge.created_at)"
    )
    
    seller_balance = relationship(
        "SellerBalance",
        back_populates="vehicle",
        uselist=False
    )
    
    sold_vehicle = relationship(
        "SoldVehicle",
        back_populates="vehicle",
        uselist=False
    )
    
    saved_by = relationship(
        "SavedVehicle",
        back_populates="vehicle",
        cascade="all, delete-orphan"
    )
    
    document_verifications = relationship(
        "DocumentVerification",
        back_populates="vehicle",
        cascade="all, delete-orphan"
    )
    
    condition_reports = relationship(
        "VehicleConditionReport",
        back_populates="vehicle",
        cascade="all, delete-orphan"
    )
    
    price_recommendations = relationship(
        "PriceRecommendation",
        back_populates="vehicle",
        cascade="all, delete-orphan"
    )
    
    def __repr__(self):
        return f"<Vehicle(id={self.id}, {self.brand} {self.model}, price={self.selling_price})>"
