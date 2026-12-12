"""
Document Schemas

Pydantic schemas for vehicle images and documents.
"""

from pydantic import BaseModel, Field, field_validator
from typing import Optional, List
from datetime import datetime
from enum import Enum


class DocumentType(str, Enum):
    """Document types for vehicle documents."""
    RC = "RC"
    INSURANCE = "INSURANCE"
    PUC = "PUC"
    SERVICE_RECORD = "SERVICE_RECORD"
    SERVICE_HISTORY = "SERVICE_HISTORY"
    INVOICE = "INVOICE"
    OTHER = "OTHER"


# ==================== IMAGE SCHEMAS ====================

class ImageUploadResponse(BaseModel):
    """Response after uploading vehicle image."""

    id: int = Field(..., description="Image ID")
    vehicle_id: int = Field(..., description="Vehicle ID")
    image_url: str = Field(..., description="URL to access image")
    image_order: int = Field(..., description="Display order (1-based)")
    is_primary: bool = Field(False, description="Is this the primary/thumbnail image")
    file_name: Optional[str] = Field(None, description="Storage file key/name")
    file_size: Optional[int] = Field(None, description="File size in bytes")
    uploaded_at: datetime = Field(..., description="Upload timestamp")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "id": 1,
                "vehicle_id": 123,
                "image_url": "/api/v1/vehicles/123/images/1/file",
                "image_order": 1,
                "is_primary": True,
                "file_name": "vehicles/123/images/abc123.jpg",
                "file_size": 245678,
                "uploaded_at": "2024-01-15T10:30:00"
            }
        }
    }


class ImageInfo(BaseModel):
    """Vehicle image information."""

    id: int
    image_url: str
    image_order: int
    is_primary: bool
    file_name: Optional[str] = None
    uploaded_at: datetime

    model_config = {
        "from_attributes": True
    }


class ImageListResponse(BaseModel):
    """Response for vehicle images list."""
    
    success: bool = True
    message: str = "Images retrieved successfully"
    data: List[ImageInfo] = Field(default_factory=list)
    total_count: int = Field(..., description="Total number of images")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "message": "Images retrieved successfully",
                "data": [
                    {
                        "id": 1,
                        "file_url": "/static/vehicles/123/images/abc123.jpg",
                        "display_order": 1,
                        "is_primary": True,
                        "uploaded_at": "2024-01-15T10:30:00"
                    }
                ],
                "total_count": 1
            }
        }
    }


class ImageUpdateRequest(BaseModel):
    """Request to update image metadata."""

    image_order: Optional[int] = Field(None, ge=1, description="New display order (1-based)")
    is_primary: Optional[bool] = Field(None, description="Set as primary image")

    model_config = {
        "json_schema_extra": {
            "example": {
                "image_order": 2,
                "is_primary": False
            }
        }
    }


# ==================== DOCUMENT SCHEMAS ====================

class DocumentUploadRequest(BaseModel):
    """Request to upload vehicle document."""
    
    document_type: DocumentType = Field(..., description="Type of document")
    description: Optional[str] = Field(None, max_length=200, description="Document description")
    
    @field_validator("description")
    @classmethod
    def validate_description(cls, v):
        """Validate description."""
        if v is not None:
            v = v.strip()
            if not v:
                return None
        return v
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "document_type": "RC",
                "description": "Vehicle Registration Certificate - Valid till 2028"
            }
        }
    }


class DocumentUploadResponse(BaseModel):
    """Response after uploading vehicle document."""

    id: int = Field(..., description="Document ID")
    vehicle_id: int = Field(..., description="Vehicle ID")
    document_type: str = Field(..., description="Document type")
    document_url: str = Field(..., description="Authenticated endpoint URL to access document")
    file_name: str = Field(..., description="Storage file key/name")
    file_size: Optional[int] = Field(None, description="File size in bytes")
    verification_status: str = Field("PENDING", description="Document verification status")
    uploaded_at: datetime = Field(..., description="Upload timestamp")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "id": 1,
                "vehicle_id": 123,
                "document_type": "RC",
                "document_url": "/api/v1/vehicles/documents/1/download",
                "file_name": "vehicles/123/documents/xyz789.pdf",
                "file_size": 345678,
                "verification_status": "PENDING",
                "uploaded_at": "2024-01-15T10:30:00"
            }
        }
    }


class DocumentInfo(BaseModel):
    """Vehicle document information."""

    id: int
    document_type: str
    document_url: str
    file_name: str
    file_size: Optional[int] = None
    verification_status: str = "PENDING"
    uploaded_at: datetime

    model_config = {
        "from_attributes": True
    }


class DocumentListResponse(BaseModel):
    """Response for vehicle documents list."""
    
    success: bool = True
    message: str = "Documents retrieved successfully"
    data: List[DocumentInfo] = Field(default_factory=list)
    total_count: int = Field(..., description="Total number of documents")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "message": "Documents retrieved successfully",
                "data": [
                    {
                        "id": 1,
                        "document_type": "RC",
                        "description": "Vehicle Registration Certificate",
                        "file_url": "/static/vehicles/123/documents/xyz789.pdf",
                        "file_size": 345678,
                        "uploaded_at": "2024-01-15T10:30:00"
                    }
                ],
                "total_count": 1
            }
        }
    }


class DocumentUpdateRequest(BaseModel):
    """Request to update document metadata."""
    
    description: Optional[str] = Field(None, max_length=200, description="Updated description")
    
    @field_validator("description")
    @classmethod
    def validate_description(cls, v):
        """Validate description."""
        if v is not None:
            v = v.strip()
            if not v:
                return None
        return v
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "description": "Updated Registration Certificate description"
            }
        }
    }


# ==================== DELETE RESPONSE ====================

class DeleteResponse(BaseModel):
    """Response for delete operations."""

    success: bool = True
    message: str = Field(..., description="Success message")

    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "message": "Image deleted successfully"
            }
        }
    }

