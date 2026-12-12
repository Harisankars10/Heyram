"""
Document and Image Models

Vehicle images (public) and documents (private for verification).
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Boolean, BigInteger, Text, Float
from sqlalchemy.orm import relationship
import enum

from app.core.database import Base


class DocumentType(str, enum.Enum):
    """Types of documents sellers can upload."""
    RC = "RC"
    INSURANCE = "INSURANCE"
    PUC = "PUC"
    SERVICE_RECORD = "SERVICE_RECORD"
    OTHER = "OTHER"


class DocumentVerificationStatus(str, enum.Enum):
    """Document verification status (AI or manual review)."""
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"
    SUSPICIOUS = "SUSPICIOUS"


class VehicleImage(Base):
    """
    Vehicle images for display in listings (PUBLIC).
    
    Multiple images per vehicle, ordered by image_order.
    """
    
    __tablename__ = "vehicle_images"
    
    id = Column(Integer, primary_key=True, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Image Information
    image_url = Column(String(500), nullable=False)
    image_order = Column(Integer, default=0, nullable=False)
    is_primary = Column(Boolean, default=False, nullable=False)
    
    # Metadata
    file_name = Column(String(255), nullable=True)
    file_size = Column(BigInteger, nullable=True)
    
    uploaded_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    vehicle = relationship("Vehicle", back_populates="images")
    
    def __repr__(self):
        return f"<VehicleImage(id={self.id}, vehicle_id={self.vehicle_id}, order={self.image_order})>"


class VehicleDocument(Base):
    """
    Vehicle documents for verification (PRIVATE).
    
    RC, insurance, etc. - accessible only to seller, admin, and AI.
    NEVER expose to buyers in public APIs.
    
    Relationships:
    - ONE vehicle
    - MANY document_verifications (AI results)
    """
    
    __tablename__ = "vehicle_documents"
    
    id = Column(Integer, primary_key=True, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Document Information
    document_type = Column(String(50), nullable=False, index=True)
    document_url = Column(String(500), nullable=False)
    
    # Metadata
    file_name = Column(String(255), nullable=False)
    file_size = Column(BigInteger, nullable=True)
    
    # Verification Status
    verification_status = Column(String(20), default="PENDING", nullable=False, index=True)
    verified_at = Column(DateTime, nullable=True)
    verified_by = Column(String(100), nullable=True)
    
    uploaded_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    vehicle = relationship("Vehicle", back_populates="documents")
    
    verifications = relationship(
        "DocumentVerification",
        back_populates="document",
        cascade="all, delete-orphan"
    )
    
    def __repr__(self):
        return f"<VehicleDocument(id={self.id}, type='{self.document_type}', status='{self.verification_status}')>"


class DocumentVerification(Base):
    """
    AI document verification results.
    
    Stores OCR text extraction, classification, data matching,
    and suspicious content detection results.
    """
    
    __tablename__ = "document_verifications"
    
    id = Column(Integer, primary_key=True, index=True)
    vehicle_document_id = Column(Integer, ForeignKey("vehicle_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Verification Type
    verification_type = Column(String(100), nullable=False)
    
    # Results (JSON as text)
    extracted_data = Column(Text, nullable=True)
    verification_status = Column(String(20), default="PENDING", nullable=False)
    confidence_score = Column(Float, nullable=True)
    issues_found = Column(Text, nullable=True)
    
    processed_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    document = relationship("VehicleDocument", back_populates="verifications")
    vehicle = relationship("Vehicle", back_populates="document_verifications")
    
    def __repr__(self):
        return f"<DocumentVerification(id={self.id}, type='{self.verification_type}')>"
