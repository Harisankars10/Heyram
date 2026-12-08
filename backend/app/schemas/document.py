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
    RC = "RC"  # Registration Certificate
    INSURANCE = "INSURANCE"
    PUC = "PUC"  # Pollution Under Control
    SERVICE_HISTORY = "SERVICE_HISTORY"
    INVOICE = "INVOICE"
    OTHER = "OTHER"


# ==================== IMAGE SCHEMAS ====================

class ImageUploadResponse(BaseModel):
    """Response after uploading vehicle image."""
    
    id: int = Field(..., description="Image ID")
    vehicle_id: int = Field(..., description="Vehicle ID")
    file_path: str = Field(..., description="Storage file path")
    file_url: str = Field(..., description="Public URL to access image")
    display_order: int = Field(..., description="Display order (1-based)")
    is_primary: bool = Field(False, description="Is this the primary/thumbnail image")
    file_size: int = Field(..., description="File size in bytes")
    uploaded_at: datetime = Field(..., description="Upload timestamp")
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "id": 1,
                "vehicle_id": 123,
                "file_path": "uploads/vehicles/123/images/abc123.jpg",
                "file_url": "/static/vehicles/123/images/abc123.jpg",
                "display_order": 1,
                "is_primary": True,
                "file_size": 245678,
                "uploaded_at": "2024-01-15T10:30:00"
            }
        }
    }


class ImageInfo(BaseModel):
    """Vehicle image information."""
    
    id: int
    file_url: str
    display_order: int
    is_primary: bool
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
    
    display_order: Optional[int] = Field(None, ge=1, description="New display order (1-based)")
    is_primary: Optional[bool] = Field(None, description="Set as primary image")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "display_order": 2,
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
    document_type: DocumentType = Field(..., description="Document type")
    file_path: str = Field(..., description="Storage file path")
    file_url: str = Field(..., description="URL to access document")
    description: Optional[str] = Field(None, description="Document description")
    file_size: int = Field(..., description="File size in bytes")
    uploaded_at: datetime = Field(..., description="Upload timestamp")
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "id": 1,
                "vehicle_id": 123,
                "document_type": "RC",
                "file_path": "uploads/vehicles/123/documents/xyz789.pdf",
                "file_url": "/static/vehicles/123/documents/xyz789.pdf",
                "description": "Vehicle Registration Certificate",
                "file_size": 345678,
                "uploaded_at": "2024-01-15T10:30:00"
            }
        }
    }


class DocumentInfo(BaseModel):
    """Vehicle document information."""
    
    id: int
    document_type: DocumentType
    description: Optional[str]
    file_url: str
    file_size: int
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


# Interview Explanation:
# ---------------------
# 
# Schema Design Decisions:
# 
# 1. Separate Image and Document Schemas:
#    - Different requirements (images: display_order, is_primary)
#    - Documents have document_type, description
#    - Cleaner than one unified schema
# 
# 2. file_path vs file_url:
#    - file_path: Internal storage location
#    - file_url: Public-facing URL for clients
#    - Separation of concerns (storage vs access)
# 
# 3. DocumentType Enum:
#    - RC, INSURANCE, PUC, SERVICE_HISTORY, INVOICE, OTHER
#    - Type safety at API level
#    - Clear categorization for business logic
# 
# 4. is_primary flag:
#    - Identifies thumbnail/main image
#    - Only one image should be primary
#    - Service layer enforces this rule
# 
# 5. display_order:
#    - 1-based ordering for images
#    - Frontend displays in this order
#    - Mutable (can be reordered)
# 
# 6. Response wrappers:
#    - ImageListResponse, DocumentListResponse
#    - Consistent with other modules
#    - Includes total_count for pagination
# 
# 7. file_size tracking:
#    - Storage management
#    - Quota enforcement
#    - User information
# 
# 8. Description validation:
#    - Strip whitespace
#    - Convert empty to None
#    - Max 200 chars
# 
# 9. from_attributes = True:
#    - Pydantic V2 ORM mode
#    - Direct model → schema conversion
#    - Simplifies service layer
# 
# 10. Why separate upload/list schemas?
#     - Upload: Returns full details (file_path, file_size)
#     - List: Returns essential info only
#     - Performance optimization

