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
        """Upload vehicle image."""
        vehicle = self._verify_vehicle_ownership(vehicle_id, seller_id)

        content = await file.read()
        file_size = len(content)
        await file.seek(0)

        storage_key, _ = await self.storage.upload_file(
            file=file,
            folder=f"vehicles/{vehicle_id}/images",
            allowed_types=settings.ALLOWED_IMAGE_TYPES,
            max_size=settings.MAX_IMAGE_SIZE
        )

        max_order = self.db.query(func.max(VehicleImage.image_order)).filter(
            VehicleImage.vehicle_id == vehicle_id
        ).scalar() or 0
        image_order = max_order + 1
        is_primary = image_order == 1

        image = VehicleImage(
            vehicle_id=vehicle_id,
            image_url="",
            image_order=image_order,
            is_primary=is_primary,
            file_name=storage_key,
            file_size=file_size,
        )
        self.db.add(image)
        self.db.flush()
        image.image_url = f"/api/v1/vehicles/{vehicle_id}/images/{image.id}/file"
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
        
        # Get images ordered by image_order
        images = self.db.query(VehicleImage).filter(
            VehicleImage.vehicle_id == vehicle_id
        ).order_by(VehicleImage.image_order).all()
        
        return [ImageInfo.model_validate(img) for img in images]
    
    async def delete_image(
        self,
        image_id: int,
        seller_id: int
    ) -> None:
        """Delete vehicle image."""
        image = self.db.query(VehicleImage).filter(
            VehicleImage.id == image_id
        ).first()
        
        if not image:
            raise HTTPException(status_code=404, detail="Image not found")
        
        self._verify_vehicle_ownership(image.vehicle_id, seller_id)
        storage_key = image.file_name
        was_primary = image.is_primary
        vehicle_id = image.vehicle_id

        self.db.delete(image)
        self.db.commit()

        if storage_key:
            try:
                await self.storage.delete_file(storage_key)
            except Exception:
                pass
        
        if was_primary:
            first_image = self.db.query(VehicleImage).filter(
                VehicleImage.vehicle_id == vehicle_id
            ).order_by(VehicleImage.image_order).first()
            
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
        """Upload private vehicle document."""
        self._verify_vehicle_ownership(vehicle_id, seller_id)

        content = await file.read()
        file_size = len(content)
        await file.seek(0)

        storage_key, _ = await self.storage.upload_file(
            file=file,
            folder=f"vehicles/{vehicle_id}/documents",
            allowed_types=settings.ALLOWED_DOCUMENT_TYPES,
            max_size=settings.MAX_DOCUMENT_SIZE
        )

        document = VehicleDocument(
            vehicle_id=vehicle_id,
            document_type=document_type.value if hasattr(document_type, 'value') else str(document_type),
            document_url="",
            file_name=storage_key,
            file_size=file_size,
        )
        self.db.add(document)
        self.db.flush()
        document.document_url = f"/api/v1/vehicles/documents/{document.id}/download"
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
    
    async def delete_document(
        self,
        document_id: int,
        seller_id: int
    ) -> None:
        """Delete vehicle document."""
        document = self.db.query(VehicleDocument).filter(
            VehicleDocument.id == document_id
        ).first()
        
        if not document:
            raise HTTPException(status_code=404, detail="Document not found")
        
        self._verify_vehicle_ownership(document.vehicle_id, seller_id)
        storage_key = document.file_name

        self.db.delete(document)
        self.db.commit()

        if storage_key:
            try:
                await self.storage.delete_file(storage_key)
            except Exception:
                pass

    async def download_private_document(self, document_id: int, user_id: int, user_role: str):
        """Fetch raw document bytes for authorized seller owner or admin only."""
        from app.models.user import UserRole
        from app.models.seller import SellerProfile

        document = self.db.query(VehicleDocument).filter(VehicleDocument.id == document_id).first()
        if not document:
            raise HTTPException(status_code=404, detail="Document not found")

        vehicle = self.db.query(Vehicle).filter(Vehicle.id == document.vehicle_id).first()
        if not vehicle:
            raise HTTPException(status_code=404, detail="Vehicle not found")

        is_admin = (user_role == UserRole.ADMIN or user_role == UserRole.ADMIN.value)
        if not is_admin:
            seller = self.db.query(SellerProfile).filter(
                SellerProfile.user_id == user_id,
                SellerProfile.id == vehicle.seller_id,
            ).first()
            if not seller:
                raise HTTPException(status_code=403, detail="Not authorized to access this private document")

        content = await self.storage.download_file(document.file_name)
        return content, Path(document.file_name).name

    async def get_public_image_bytes(self, vehicle_id: int, image_id: int, user_id: Optional[int], user_role: Optional[str]):
        """Fetch image bytes only when vehicle is ACTIVE or requester is owner/admin."""
        from app.models.vehicle import ListingStatus
        from app.models.seller import SellerProfile
        from app.models.user import UserRole

        image = self.db.query(VehicleImage).filter(
            VehicleImage.id == image_id,
            VehicleImage.vehicle_id == vehicle_id,
        ).first()
        if not image:
            raise HTTPException(status_code=404, detail="Image not found")

        vehicle = self.db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
        if not vehicle:
            raise HTTPException(status_code=404, detail="Vehicle not found")

        if vehicle.listing_status != ListingStatus.ACTIVE:
            is_admin = user_role in (UserRole.ADMIN, UserRole.ADMIN.value)
            is_owner = False
            if user_id:
                is_owner = self.db.query(SellerProfile).filter(
                    SellerProfile.user_id == user_id,
                    SellerProfile.id == vehicle.seller_id,
                ).first() is not None
            if not is_admin and not is_owner:
                raise HTTPException(status_code=404, detail="Image not found")

        content = await self.storage.download_file(image.file_name)
        return content, Path(image.file_name).name
    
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
            return primary_image.image_url
        
        # If no primary, return first image
        first_image = self.db.query(VehicleImage).filter(
            VehicleImage.vehicle_id == vehicle_id
        ).order_by(VehicleImage.image_order).first()
        
        return first_image.image_url if first_image else None
