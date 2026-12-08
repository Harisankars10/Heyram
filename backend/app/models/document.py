"""
Document and Image Models

Handles vehicle images (for display) and documents (for verification).
Images are public, documents are private and require authorization.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Enum as SQLEnum, Boolean, BigInteger
from sqlalchemy.orm import relationship
import enum

from app.core.database import Base


class DocumentType(str, enum.Enum):
    """
    Types of documents sellers can upload.
    
    - RC: Registration Certificate (mandatory)
    - INSURANCE: Insurance papers
    - PUC: Pollution Under Control certificate
    - SERVICE_RECORD: Service/maintenance records
    - OTHER: Any other supporting documents
    """
    RC = "RC"
    INSURANCE = "INSURANCE"
    PUC = "PUC"
    SERVICE_RECORD = "SERVICE_RECORD"
    OTHER = "OTHER"


class DocumentVerificationStatus(str, enum.Enum):
    """
    Document verification status (by AI or manual review).
    """
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"
    SUSPICIOUS = "SUSPICIOUS"


class VehicleImage(Base):
    """
    Vehicle images for display in listings.
    
    These are PUBLIC images shown to all buyers.
    Multiple images per vehicle, ordered by image_order.
    
    Relationships:
    - ONE vehicle (parent)
    """
    
    __tablename__ = "vehicle_images"
    
    # Primary Key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign Key to Vehicle
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Image Information
    image_url = Column(String(500), nullable=False)  # Path or URL to image file
    image_order = Column(Integer, default=0, nullable=False)  # Display order (0 = first)
    is_primary = Column(Boolean, default=False, nullable=False)  # Primary image for thumbnail
    
    # Metadata
    file_name = Column(String(255), nullable=True)
    file_size = Column(BigInteger, nullable=True)  # Size in bytes
    
    # Timestamps
    uploaded_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    vehicle = relationship("Vehicle", back_populates="images")
    
    def __repr__(self):
        return f"<VehicleImage(id={self.id}, vehicle_id={self.vehicle_id}, order={self.image_order})>"


class VehicleDocument(Base):
    """
    Vehicle documents for verification.
    
    These are PRIVATE documents (RC, insurance, etc.) used for verification.
    Only accessible to:
    - The seller who uploaded them
    - Admin users
    - AI verification system
    
    NEVER expose these to buyers in public APIs.
    
    Relationships:
    - ONE vehicle (parent)
    - MANY document_verifications (AI results)
    """
    
    __tablename__ = "vehicle_documents"
    
    # Primary Key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign Key to Vehicle
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Document Information
    document_type = Column(SQLEnum(DocumentType), nullable=False, index=True)
    document_url = Column(String(500), nullable=False)  # Path or URL to document file
    
    # Metadata
    file_name = Column(String(255), nullable=False)
    file_size = Column(BigInteger, nullable=True)  # Size in bytes
    
    # Verification Status
    verification_status = Column(
        SQLEnum(DocumentVerificationStatus),
        default=DocumentVerificationStatus.PENDING,
        nullable=False,
        index=True
    )
    verified_at = Column(DateTime, nullable=True)
    verified_by = Column(String(100), nullable=True)  # "AI" or admin user ID
    
    # Timestamps
    uploaded_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    vehicle = relationship("Vehicle", back_populates="documents")
    
    # One-to-Many with DocumentVerification (AI results)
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
    
    Stores results from AI analysis of uploaded documents:
    - OCR text extraction
    - Document classification
    - Data matching (seller input vs document data)
    - Suspicious content detection
    
    Relationships:
    - ONE document (which document was verified)
    - ONE vehicle (which vehicle it belongs to)
    """
    
    __tablename__ = "document_verifications"
    
    # Primary Key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign Keys
    vehicle_document_id = Column(Integer, ForeignKey("vehicle_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Verification Type
    verification_type = Column(String(100), nullable=False)  # e.g., "OCR", "CLASSIFICATION", "MATCHING"
    
    # Results (stored as JSON text for flexibility)
    extracted_data = Column(String(10000), nullable=True)  # JSON string of extracted data
    verification_status = Column(
        SQLEnum(DocumentVerificationStatus),
        default=DocumentVerificationStatus.PENDING,
        nullable=False
    )
    confidence_score = Column(Integer, nullable=True)  # 0-100
    issues_found = Column(String(5000), nullable=True)  # JSON string of issues
    
    # Timestamps
    processed_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    document = relationship("VehicleDocument", back_populates="verifications")
    vehicle = relationship("Vehicle", back_populates="document_verifications")
    
    def __repr__(self):
        return f"<DocumentVerification(id={self.id}, type='{self.verification_type}', status='{self.verification_status}')>"


# Interview Explanation:
# ---------------------
# 
# Images vs Documents:
# 
# 1. Vehicle Images (PUBLIC):
#    - Shown to all buyers in listings
#    - Multiple images per vehicle
#    - Ordered for display (image_order)
#    - Primary image used as thumbnail
#    - Stored in /uploads/vehicles/ directory
# 
# 2. Vehicle Documents (PRIVATE):
#    - RC, Insurance, PUC, etc.
#    - Used for verification only
#    - NOT shown to buyers
#    - Accessible only to seller and admin
#    - Stored in /uploads/documents/ directory
# 
# 3. Why separate tables?
#    - Different access control
#    - Different purposes
#    - Images need ordering
#    - Documents need verification workflow
# 
# 4. Document Verification Workflow:
#    - Seller uploads document
#    - Status: PENDING
#    - AI processes document
#    - Creates DocumentVerification record with results
#    - Admin reviews AI results
#    - Updates status: VERIFIED or REJECTED
# 
# 5. AI Verification Data:
#    - extracted_data: OCR text from document
#    - confidence_score: How confident AI is (0-100)
#    - issues_found: Array of potential problems
#    - Example issues: "Registration number mismatch", "Document expired"
# 
# 6. Why store verification results?
#    - Audit trail: Know when and how document was verified
#    - Debug: If verification wrong, can review results
#    - Re-verification: Can re-run AI if model improves
#    - Admin review: Admin sees AI suggestions before decision
# 
# 7. File storage:
#    - image_url/document_url: Path to actual file
#    - Could be local path: "/uploads/vehicles/image_123.jpg"
#    - Could be cloud URL: "https://s3.amazonaws.com/..."
#    - Flexible design for future cloud migration
# 
# 8. BigInteger for file_size:
#    - Regular Integer: up to 2GB
#    - BigInteger: up to 9 quintillion bytes
#    - Handles large files safely
# 
# 9. is_primary flag:
#    - One image marked as primary
#    - Used as thumbnail in search results
#    - First image shown in details
#    - Better UX than always using first image
