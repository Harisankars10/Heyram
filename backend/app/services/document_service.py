"""
Document Service

Business logic for vehicle images and documents with S3/local storage support.
"""

from sqlalchemy.orm import Session
from sqlalchemy import func
from fastapi import HTTPException, UploadFile
from typing import List, Optional
from pathlib import Path

from app.models.document import VehicleImage, VehicleDocument
from app.models.vehicle import Vehicle
from app.schemas.document import (
    ImageUploadResponse,
    ImageInfo,
    DocumentUploadResponse,
    DocumentInfo,
    DocumentType,
)
from app.services.storage_service import StorageService
from app.core.config import settings


class DocumentService:
    """Service for managing vehicle images and documents with cloud storage."""
    
    def __init__(self, db: Session):
        """
        Initialize document service.
        
        Args:
            db: Database session
        """
        self.db = db
        self.storage = StorageService()
    
    # ==================== IMAGE OPERATIONS ====================
    
    async def upload_image(
        self,
        vehicle_id: int,
        file: UploadFile,
        seller_id: int
    ) -> ImageUploadResponse:
        """
        Upload vehicle image.
        
        Args:
            vehicle_id: Vehicle ID
            file: Uploaded image file
            seller_id: Seller ID (for ownership verification)
            
        Returns:
            ImageUploadResponse with upload details
            
        Raises:
            HTTPException: If vehicle not found, not owner, or validation fails
        """
        # Verify vehicle exists and belongs to seller
        vehicle = self._verify_vehicle_ownership(vehicle_id, seller_id)
        
        # Upload to storage (S3 or local)
        storage_key, file_url = await self.storage.upload_file(
            file=file,
            folder=f"vehicles/{vehicle_id}/images",
            allowed_types=settings.ALLOWED_IMAGE_TYPES,
            max_size=settings.MAX_IMAGE_SIZE
        )
        
        # Get next display order
        max_order = self.db.query(func.max(VehicleImage.display_order)).filter(
            VehicleImage.vehicle_id == vehicle_id
        ).scalar() or 0
        
        display_order = max_order + 1
        
        # Check if this is the first image (make it primary)
        is_primary = display_order == 1
        
        # Create database record
        image = VehicleImage(
            vehicle_id=vehicle_id,
            file_path=storage_key,  # Store storage key (S3 key or local path)
            file_url=file_url,
            display_order=display_order,
            is_primary=is_primary,
            file_size=len(await file.read())  # Get file size
        )
        await file.seek(0)  # Reset file pointer
        
        self.db.add(image)
        self.db.commit()
        self.db.refresh(image)
        
        return ImageUploadResponse.model_validate(image)
    
    def get_vehicle_images(
        self,
        vehicle_id: int,
        user_id: Optional[int] = None
    ) -> List[ImageInfo]:
        """
        Get all images for a vehicle.
        
        Args:
            vehicle_id: Vehicle ID
            user_id: Optional user ID (for access control)
            
        Returns:
            List of ImageInfo
            
        Raises:
            HTTPException: If vehicle not found or access denied
        """
        # Verify vehicle exists (public can view ACTIVE vehicles)
        vehicle = self.db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
        if not vehicle:
            raise HTTPException(status_code=404, detail="Vehicle not found")
        
        # Access control: only ACTIVE vehicles visible to public
        from app.models.vehicle import ListingStatus
        if vehicle.listing_status != ListingStatus.ACTIVE:
            # Only owner can view images of non-active vehicles
            if not user_id:
                raise HTTPException(status_code=404, detail="Vehicle not found")
            
            from app.models.seller import SellerProfile
            seller_profile = self.db.query(SellerProfile).filter(
                SellerProfile.user_id == user_id,
                SellerProfile.id == vehicle.seller_id
            ).first()
            
            if not seller_profile:
                raise HTTPException(status_code=404, detail="Vehicle not found")
        
        # Get images ordered by display_order
        images = self.db.query(VehicleImage).filter(
            VehicleImage.vehicle_id == vehicle_id
        ).order_by(VehicleImage.display_order).all()
        
        return [ImageInfo.model_validate(img) for img in images]
    
    def delete_image(
        self,
        image_id: int,
        seller_id: int
    ) -> None:
        """
        Delete vehicle image.
        
        Args:
            image_id: Image ID
            seller_id: Seller ID (for ownership verification)
            
        Raises:
            HTTPException: If image not found or not owner
        """
        # Get image
        image = self.db.query(VehicleImage).filter(
            VehicleImage.id == image_id
        ).first()
        
        if not image:
            raise HTTPException(status_code=404, detail="Image not found")
        
        # Verify ownership
        vehicle = self._verify_vehicle_ownership(image.vehicle_id, seller_id)
        
        # Delete file from storage (S3 or local)
        import asyncio
        asyncio.create_task(self.storage.delete_file(image.file_path))
        
        # Delete database record
        self.db.delete(image)
        self.db.commit()
        
        # If this was the primary image, make the first remaining image primary
        if image.is_primary:
            first_image = self.db.query(VehicleImage).filter(
                VehicleImage.vehicle_id == image.vehicle_id
            ).order_by(VehicleImage.display_order).first()
            
            if first_image:
                first_image.is_primary = True
                self.db.commit()
    
    def update_image_primary(
        self,
        image_id: int,
        seller_id: int
    ) -> ImageInfo:
        """
        Set image as primary (thumbnail).
        
        Args:
            image_id: Image ID
            seller_id: Seller ID (for ownership verification)
            
        Returns:
            Updated ImageInfo
            
        Raises:
            HTTPException: If image not found or not owner
        """
        # Get image
        image = self.db.query(VehicleImage).filter(
            VehicleImage.id == image_id
        ).first()
        
        if not image:
            raise HTTPException(status_code=404, detail="Image not found")
        
        # Verify ownership
        vehicle = self._verify_vehicle_ownership(image.vehicle_id, seller_id)
        
        # Unset primary flag on all images for this vehicle
        self.db.query(VehicleImage).filter(
            VehicleImage.vehicle_id == image.vehicle_id
        ).update({"is_primary": False})
        
        # Set this image as primary
        image.is_primary = True
        self.db.commit()
        self.db.refresh(image)
        
        return ImageInfo.model_validate(image)
    
    # ==================== DOCUMENT OPERATIONS ====================
    
    async def upload_document(
        self,
        vehicle_id: int,
        file: UploadFile,
        document_type: DocumentType,
        seller_id: int,
        description: Optional[str] = None
    ) -> DocumentUploadResponse:
        """
        Upload vehicle document.
        
        Args:
            vehicle_id: Vehicle ID
            file: Uploaded document file
            document_type: Type of document
            seller_id: Seller ID (for ownership verification)
            description: Optional description
            
        Returns:
            DocumentUploadResponse with upload details
            
        Raises:
            HTTPException: If vehicle not found, not owner, or validation fails
        """
        # Verify vehicle exists and belongs to seller
        vehicle = self._verify_vehicle_ownership(vehicle_id, seller_id)
        
        # Upload to storage (S3 or local)
        storage_key, file_url = await self.storage.upload_file(
            file=file,
            folder=f"vehicles/{vehicle_id}/documents",
            allowed_types=settings.ALLOWED_DOCUMENT_TYPES,
            max_size=settings.MAX_DOCUMENT_SIZE
        )
        
        # Create database record
        from app.models.document import DocumentType as DBDocumentType
        
        document = VehicleDocument(
            vehicle_id=vehicle_id,
            document_type=DBDocumentType[document_type.value],
            file_path=storage_key,  # Store storage key
            file_url=file_url,
            description=description,
            file_size=len(await file.read())
        )
        await file.seek(0)  # Reset file pointer
        
        self.db.add(document)
        self.db.commit()
        self.db.refresh(document)
        
        return DocumentUploadResponse.model_validate(document)
    
    def get_vehicle_documents(
        self,
        vehicle_id: int,
        seller_id: int
    ) -> List[DocumentInfo]:
        """
        Get all documents for a vehicle.
        
        Note: Documents are private and only accessible to the vehicle owner.
        
        Args:
            vehicle_id: Vehicle ID
            seller_id: Seller ID (for ownership verification)
            
        Returns:
            List of DocumentInfo
            
        Raises:
            HTTPException: If vehicle not found or not owner
        """
        # Verify ownership (documents are private)
        vehicle = self._verify_vehicle_ownership(vehicle_id, seller_id)
        
        # Get documents ordered by upload time
        documents = self.db.query(VehicleDocument).filter(
            VehicleDocument.vehicle_id == vehicle_id
        ).order_by(VehicleDocument.uploaded_at).all()
        
        return [DocumentInfo.model_validate(doc) for doc in documents]
    
    def delete_document(
        self,
        document_id: int,
        seller_id: int
    ) -> None:
        """
        Delete vehicle document.
        
        Args:
            document_id: Document ID
            seller_id: Seller ID (for ownership verification)
            
        Raises:
            HTTPException: If document not found or not owner
        """
        # Get document
        document = self.db.query(VehicleDocument).filter(
            VehicleDocument.id == document_id
        ).first()
        
        if not document:
            raise HTTPException(status_code=404, detail="Document not found")
        
        # Verify ownership
        vehicle = self._verify_vehicle_ownership(document.vehicle_id, seller_id)
        
        # Delete file from storage (S3 or local)
        import asyncio
        asyncio.create_task(self.storage.delete_file(document.file_path))
        
        # Delete database record
        self.db.delete(document)
        self.db.commit()
    
    # ==================== HELPER METHODS ====================
    
    def _verify_vehicle_ownership(self, vehicle_id: int, seller_id: int) -> Vehicle:
        """
        Verify vehicle exists and belongs to seller.
        
        Args:
            vehicle_id: Vehicle ID
            seller_id: Seller ID
            
        Returns:
            Vehicle object
            
        Raises:
            HTTPException: If vehicle not found or seller doesn't own it
        """
        vehicle = self.db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
        
        if not vehicle:
            raise HTTPException(status_code=404, detail="Vehicle not found")
        
        # Verify ownership
        from app.models.seller import SellerProfile
        seller_profile = self.db.query(SellerProfile).filter(
            SellerProfile.user_id == seller_id,
            SellerProfile.id == vehicle.seller_id
        ).first()
        
        if not seller_profile:
            raise HTTPException(
                status_code=403,
                detail="You don't have permission to modify this vehicle"
            )
        
        return vehicle
    
    def get_image_count(self, vehicle_id: int) -> int:
        """
        Get count of images for a vehicle.
        
        Args:
            vehicle_id: Vehicle ID
            
        Returns:
            Number of images
        """
        return self.db.query(VehicleImage).filter(
            VehicleImage.vehicle_id == vehicle_id
        ).count()
    
    def get_document_count(self, vehicle_id: int) -> int:
        """
        Get count of documents for a vehicle.
        
        Args:
            vehicle_id: Vehicle ID
            
        Returns:
            Number of documents
        """
        return self.db.query(VehicleDocument).filter(
            VehicleDocument.vehicle_id == vehicle_id
        ).count()
    
    def get_primary_image_url(self, vehicle_id: int) -> Optional[str]:
        """
        Get URL of primary image (thumbnail) for a vehicle.
        
        Args:
            vehicle_id: Vehicle ID
            
        Returns:
            Primary image URL or None if no images
        """
        primary_image = self.db.query(VehicleImage).filter(
            VehicleImage.vehicle_id == vehicle_id,
            VehicleImage.is_primary == True
        ).first()
        
        if primary_image:
            return primary_image.file_url
        
        # If no primary, return first image
        first_image = self.db.query(VehicleImage).filter(
            VehicleImage.vehicle_id == vehicle_id
        ).order_by(VehicleImage.display_order).first()
        
        return first_image.file_url if first_image else None


# Interview Explanation:
# ---------------------
# 
# DocumentService Design:
# 
# 1. Why separate image and document methods?
#    - Different access control (images: public/owner, docs: owner only)
#    - Different validation rules
#    - Different business logic (is_primary for images)
# 
# 2. Why verify ownership on every operation?
#    - Security: Prevent unauthorized access
#    - Each method checks seller owns vehicle
#    - Fail fast: 403 Forbidden if not owner
# 
# 3. Why async upload methods?
#    - save_upload_file() is async (file I/O)
#    - FastAPI supports async for better performance
#    - Non-blocking file operations
# 
# 4. Why auto-set first image as primary?
#    - UX: Every vehicle needs a thumbnail
#    - Business rule: First upload = thumbnail
#    - Can be changed later via update_image_primary()
# 
# 5. Why display_order starts at 1?
#    - User-friendly (1st, 2nd, 3rd)
#    - Query: max(display_order) + 1
#    - Easy to reorder
# 
# 6. Why delete file after DB delete?
#    - Cleanup: Prevent orphaned files
#    - Storage management
#    - delete_file() is silent (no error if missing)
# 
# 7. Why update primary on delete?
#    - If primary deleted, need new thumbnail
#    - Auto-promote first remaining image
#    - Maintains business invariant
# 
# 8. Why documents are private?
#    - Sensitive: RC, insurance, personal info
#    - Only owner should access
#    - get_vehicle_documents() requires ownership
# 
# 9. Why images have public access?
#    - Buyers need to see vehicle photos
#    - But only if vehicle is ACTIVE
#    - Non-ACTIVE: owner only
# 
# 10. Why separate get_image_count/get_document_count?
#     - Used in VehicleDetailResponse
#     - Efficient: COUNT query
#     - Avoid loading all records
# 
# Access Control Matrix:
# 
# | Resource | Public | Owner | Notes |
# |----------|--------|-------|-------|
# | Images (ACTIVE) | ✓ View | ✓ All | Buyers see photos |
# | Images (DRAFT) | ✗ | ✓ All | Only owner |
# | Documents | ✗ | ✓ All | Always private |
# | Upload | ✗ | ✓ | Only owner |
# | Delete | ✗ | ✓ | Only owner |
# 
# Error Handling:
# - 404: Vehicle/Image/Document not found
# - 403: Not owner (ownership check failed)
# - 400: Validation failed (invalid file type)
# - 413: File too large (exceeds size limit)

