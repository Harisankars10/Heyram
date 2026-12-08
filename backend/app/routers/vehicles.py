"""
Vehicle Router

Endpoints for vehicle listing management.
"""

from fastapi import APIRouter, Depends, status, Query, UploadFile, File, Form
from sqlalchemy.orm import Session
from typing import Optional, List

from app.core.dependencies import get_db, get_current_user, require_seller
from app.models.user import User
from app.services.vehicle_service import VehicleService
from app.services.document_service import DocumentService
from app.schemas.vehicle import (
    VehicleCreateRequest,
    VehicleUpdateRequest,
    VehicleDetailResponse,
    VehicleListResponse,
    VehicleStatusUpdate,
)
from app.schemas.document import (
    ImageUploadResponse,
    ImageListResponse,
    DocumentUploadRequest,
    DocumentUploadResponse,
    DocumentListResponse,
    DeleteResponse,
    DocumentType,
)
from app.utils.response import success_response


router = APIRouter(tags=["Vehicles"])


@router.post(
    "/",
    response_model=dict,
    status_code=status.HTTP_201_CREATED,
    summary="Create vehicle listing",
    description="""
    Create a new vehicle listing.
    
    **Initial Status:**
    - Vehicle created in DRAFT status
    - Seller can edit before submitting for verification
    
    **Required Fields:**
    - Basic info: brand, model, year, fuel_type, transmission
    - Usage: kilometers_driven, num_owners
    - Pricing: selling_price
    - Location: city/area
    
    **Optional Fields:**
    - variant, color, registration_number
    - Condition ratings (engine, exterior, interior)
    - History (accident, service, modifications)
    - Description
    
    **Business Rules:**
    - Registration number must be unique (if provided)
    - registration_year >= manufacturing_year
    
    **Authorization:**
    - Requires SELLER role
    
    **Next Steps:**
    1. Upload images (recommended: 5-10 images)
    2. Upload documents (RC, insurance, etc.)
    3. Submit for verification
    """
)
async def create_vehicle(
    vehicle_data: VehicleCreateRequest,
    current_user: User = Depends(require_seller),
    db: Session = Depends(get_db)
):
    """
    Create a new vehicle listing in DRAFT status.
    
    Returns complete vehicle details with seller information.
    """
    vehicle = VehicleService.create_vehicle(
        current_user.id,
        vehicle_data,
        db
    )
    
    return success_response(
        data=vehicle.model_dump(),
        message="Vehicle created successfully"
    )


@router.get(
    "/{vehicle_id}",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Get vehicle details",
    description="""
    Get detailed information for a specific vehicle.
    
    **Access Rules:**
    - Public (unauthenticated): Can view ACTIVE listings only
    - Seller (owner): Can view own vehicles in any status
    - Other users: Can view ACTIVE listings only
    
    **Returns:**
    - Complete vehicle information
    - Seller public information (name, city, state)
    - Image and document counts
    - All timestamps (created, updated, submitted, etc.)
    
    **Status Visibility:**
    - ACTIVE: Visible to everyone
    - DRAFT, PENDING_*, REJECTED: Only visible to owner
    - SOLD, EXPIRED, REMOVED: Only visible to owner
    
    **Use Cases:**
    - Vehicle detail page
    - Owner reviewing their listing
    - Buyer viewing available vehicle
    """
)
async def get_vehicle(
    vehicle_id: int,
    current_user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get vehicle details by ID.
    
    Authentication optional - required for non-ACTIVE listings.
    """
    user_id = current_user.id if current_user else None
    
    vehicle = VehicleService.get_vehicle_by_id(
        vehicle_id,
        db,
        user_id
    )
    
    return success_response(
        data=vehicle.model_dump(),
        message="Vehicle retrieved successfully"
    )


@router.get(
    "/seller/my-vehicles",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Get seller's vehicles",
    description="""
    Get list of all vehicles for authenticated seller.
    
    **Returns:**
    - All vehicles in any status
    - Ordered by most recent first
    - Includes thumbnail (first image)
    - Seller location information
    
    **Vehicle Statuses:**
    - DRAFT: Work in progress
    - PENDING_VERIFICATION: Submitted, awaiting verification
    - PENDING_APPROVAL: Verified, awaiting admin approval
    - ACTIVE: Live on marketplace (after payment)
    - REJECTED: Admin rejected
    - SUSPENDED: Admin suspended
    - EXPIRED: Advance balance exhausted
    - SOLD: Marked as sold
    - REMOVED: Removed by seller
    
    **Authorization:**
    - Requires SELLER role
    - Only own vehicles
    
    **Use Cases:**
    - Seller dashboard
    - Vehicle management interface
    - Tracking listing status
    """
)
async def get_my_vehicles(
    current_user: User = Depends(require_seller),
    db: Session = Depends(get_db)
):
    """
    Get all vehicles for authenticated seller.
    
    Returns lightweight vehicle information for dashboard.
    """
    vehicles = VehicleService.get_vehicles_by_seller(
        current_user.id,
        db
    )
    
    return success_response(
        data=vehicles.model_dump(),
        message=f"Retrieved {vehicles.total_count} vehicles"
    )


@router.put(
    "/{vehicle_id}",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Update vehicle",
    description="""
    Update vehicle information.
    
    **Partial Updates:**
    - Only send fields you want to update
    - Omitted fields remain unchanged
    - Example: Send only {"selling_price": 1800000}
    
    **Update Restrictions:**
    - Cannot update SOLD vehicles
    - Cannot update REMOVED vehicles
    - Registration number must be unique
    
    **Allowed Updates by Status:**
    - DRAFT: All fields
    - PENDING_*, ACTIVE: Most fields (some restrictions may apply)
    - REJECTED: Can update and resubmit
    - EXPIRED: Can update (need to pay to reactivate)
    
    **Authorization:**
    - Requires SELLER role
    - Only vehicle owner
    
    **Common Use Cases:**
    - Update price
    - Fix information errors
    - Add more details
    - Update condition ratings
    """
)
async def update_vehicle(
    vehicle_id: int,
    vehicle_data: VehicleUpdateRequest,
    current_user: User = Depends(require_seller),
    db: Session = Depends(get_db)
):
    """
    Update vehicle information.
    
    Verifies ownership and status before updating.
    """
    vehicle = VehicleService.update_vehicle(
        vehicle_id,
        current_user.id,
        vehicle_data,
        db
    )
    
    return success_response(
        data=vehicle.model_dump(),
        message="Vehicle updated successfully"
    )


@router.patch(
    "/{vehicle_id}/status",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Change vehicle status",
    description="""
    Change vehicle listing status.
    
    **Allowed Transitions for Seller:**
    - DRAFT → PENDING_VERIFICATION (submit for verification)
    - DRAFT → REMOVED (cancel draft)
    - PENDING_VERIFICATION → DRAFT (cancel submission)
    - PENDING_APPROVAL → DRAFT (withdraw after verification)
    - ACTIVE → REMOVED (remove from marketplace)
    - REJECTED → DRAFT (resubmit after fixing issues)
    
    **Status Workflow:**
    1. DRAFT: Seller creating/editing
    2. PENDING_VERIFICATION: Seller submitted
    3. PENDING_APPROVAL: AI/manual verification passed
    4. ACTIVE: Admin approved + payment received
    5. SOLD/EXPIRED/REMOVED: Final states
    
    **Timestamps Updated:**
    - submitted_at: When changed to PENDING_VERIFICATION
    - updated_at: Always updated
    
    **Authorization:**
    - Requires SELLER role
    - Only vehicle owner
    
    **Notes:**
    - Admin transitions (approve, reject, suspend) done via admin API
    - System transitions (expire) done automatically
    - Sold status via mark-sold endpoint
    """
)
async def change_status(
    vehicle_id: int,
    status_update: VehicleStatusUpdate,
    current_user: User = Depends(require_seller),
    db: Session = Depends(get_db)
):
    """
    Change vehicle listing status.
    
    Validates transition rules and updates timestamps.
    """
    vehicle = VehicleService.change_vehicle_status(
        vehicle_id,
        current_user.id,
        status_update,
        db
    )
    
    return success_response(
        data=vehicle.model_dump(),
        message=f"Status changed to {status_update.new_status.value}"
    )


@router.delete(
    "/{vehicle_id}",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Delete vehicle",
    description="""
    Permanently delete a vehicle listing.
    
    **Restrictions:**
    - Only DRAFT status can be deleted
    - Permanent deletion (cannot be undone)
    - Cascades to images and documents
    
    **For Other Statuses:**
    - Use status change to REMOVED instead
    - Preserves data for financial records
    - Maintains audit trail
    
    **Why Only DRAFT?**
    - DRAFT = never submitted, no financial impact
    - Other statuses may have payments, charges
    - Need to preserve for accounting
    
    **Authorization:**
    - Requires SELLER role
    - Only vehicle owner
    
    **Use Cases:**
    - Delete mistakenly created draft
    - Clean up incomplete listings
    - Remove before submission
    """
)
async def delete_vehicle(
    vehicle_id: int,
    current_user: User = Depends(require_seller),
    db: Session = Depends(get_db)
):
    """
    Delete vehicle listing (only DRAFT status).
    
    Permanent deletion with cascade to images/documents.
    """
    result = VehicleService.delete_vehicle(
        vehicle_id,
        current_user.id,
        db
    )
    
    return success_response(
        data=None,
        message=result["message"]
    )


# ==================== IMAGE ENDPOINTS ====================

@router.post(
    "/{vehicle_id}/images",
    response_model=dict,
    status_code=status.HTTP_201_CREATED,
    summary="Upload vehicle images",
    description="""
    Upload images for a vehicle listing.
    
    **Image Requirements:**
    - Formats: JPEG, PNG, WebP
    - Max size: 5MB per image
    - Recommended: 5-10 images per vehicle
    - Max: 20 images per vehicle
    
    **Image Types:**
    - Exterior (front, back, sides)
    - Interior (dashboard, seats, trunk)
    - Engine compartment
    - Odometer reading
    - Any damage or issues
    
    **Image Order:**
    - First image becomes thumbnail (primary)
    - Order determined by upload sequence
    - Can set different primary after upload
    
    **Authorization:**
    - Requires SELLER role
    - Only vehicle owner
    
    **Storage:**
    - Images stored in local uploads directory
    - Unique filenames (UUID) prevent collisions
    - Accessible via /static URLs
    """
)
async def upload_images(
    vehicle_id: int,
    files: List[UploadFile] = File(..., description="Image files to upload"),
    current_user: User = Depends(require_seller),
    db: Session = Depends(get_db)
):
    """
    Upload vehicle images.
    
    Validates format, size, and saves to disk.
    First image automatically set as primary (thumbnail).
    """
    if not files:
        return success_response(
            data=[],
            message="No files provided"
        )
    
    document_service = DocumentService(db)
    uploaded_images = []
    
    for file in files:
        try:
            image = await document_service.upload_image(
                vehicle_id=vehicle_id,
                file=file,
                seller_id=current_user.id
            )
            uploaded_images.append(image.model_dump())
        except Exception as e:
            # Continue with other files if one fails
            uploaded_images.append({
                "filename": file.filename,
                "error": str(e)
            })
    
    return success_response(
        data=uploaded_images,
        message=f"Uploaded {len([i for i in uploaded_images if 'error' not in i])} images successfully"
    )


@router.get(
    "/{vehicle_id}/images",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Get vehicle images",
    description="""
    Get list of all images for a vehicle.
    
    **Returns:**
    - Image URLs for display
    - Display order
    - Primary (thumbnail) indicator
    - Upload timestamps
    
    **Access:**
    - Public for ACTIVE listings
    - Owner for all statuses
    
    **Use Cases:**
    - Display images in vehicle detail page
    - Image gallery/carousel
    - Thumbnail selection
    """
)
async def get_images(
    vehicle_id: int,
    current_user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get all images for a vehicle.
    
    Returns image URLs ordered by display_order.
    """
    user_id = current_user.id if current_user else None
    
    document_service = DocumentService(db)
    images = document_service.get_vehicle_images(vehicle_id, user_id)
    
    return ImageListResponse(
        success=True,
        message="Images retrieved successfully",
        data=images,
        total_count=len(images)
    ).model_dump()


@router.delete(
    "/images/{image_id}",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Delete vehicle image",
    description="""
    Delete a specific vehicle image.
    
    **Deletion:**
    - Removes from disk storage
    - Deletes database record
    - If primary image deleted, first remaining becomes primary
    
    **Authorization:**
    - Requires SELLER role
    - Only vehicle owner
    
    **Note:**
    - File cleanup is automatic
    - Display order auto-adjusts
    """
)
async def delete_image(
    image_id: int,
    current_user: User = Depends(require_seller),
    db: Session = Depends(get_db)
):
    """
    Delete a vehicle image.
    
    Verifies ownership before deletion.
    """
    document_service = DocumentService(db)
    document_service.delete_image(image_id, current_user.id)
    
    return DeleteResponse(
        success=True,
        message="Image deleted successfully"
    ).model_dump()


# ==================== DOCUMENT ENDPOINTS ====================

@router.post(
    "/{vehicle_id}/documents",
    response_model=dict,
    status_code=status.HTTP_201_CREATED,
    summary="Upload vehicle documents",
    description="""
    Upload documents for a vehicle listing.
    
    **Document Types:**
    - RC (Registration Certificate)
    - INSURANCE
    - PUC (Pollution Under Control)
    - SERVICE_HISTORY
    - INVOICE
    - OTHER
    
    **Document Requirements:**
    - Formats: PDF only
    - Max size: 10MB per document
    - Required for verification: RC, INSURANCE
    
    **Verification:**
    - RC and insurance required before ACTIVE status
    - AI/manual verification process
    - Updates vehicle verification status
    
    **Authorization:**
    - Requires SELLER role
    - Only vehicle owner
    
    **Privacy:**
    - Documents not publicly accessible
    - Only visible to seller
    - Admin access for verification
    """
)
async def upload_documents(
    vehicle_id: int,
    file: UploadFile = File(..., description="Document file (PDF)"),
    document_type: DocumentType = Form(..., description="Type of document"),
    description: Optional[str] = Form(None, description="Optional description"),
    current_user: User = Depends(require_seller),
    db: Session = Depends(get_db)
):
    """
    Upload vehicle document.
    
    Validates format, size, and saves to disk.
    Documents are private (owner only).
    """
    document_service = DocumentService(db)
    
    document = await document_service.upload_document(
        vehicle_id=vehicle_id,
        file=file,
        document_type=document_type,
        seller_id=current_user.id,
        description=description
    )
    
    return success_response(
        data=document.model_dump(),
        message="Document uploaded successfully"
    )


@router.get(
    "/{vehicle_id}/documents",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Get vehicle documents",
    description="""
    Get list of all documents for a vehicle.
    
    **Returns:**
    - Document URLs
    - Document types
    - Descriptions
    - Upload timestamps
    
    **Access:**
    - Owner: Can see all documents
    - Admin: Can see all documents (future)
    - Public: Cannot access
    
    **Security:**
    - Private access only
    - Owner verification required
    """
)
async def get_documents(
    vehicle_id: int,
    current_user: User = Depends(require_seller),
    db: Session = Depends(get_db)
):
    """
    Get all documents for a vehicle.
    
    Only owner can access. Returns document URLs.
    """
    document_service = DocumentService(db)
    documents = document_service.get_vehicle_documents(vehicle_id, current_user.id)
    
    return DocumentListResponse(
        success=True,
        message="Documents retrieved successfully",
        data=documents,
        total_count=len(documents)
    ).model_dump()


@router.delete(
    "/documents/{document_id}",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Delete vehicle document",
    description="""
    Delete a specific vehicle document.
    
    **Deletion:**
    - Removes from disk storage
    - Deletes database record
    - May affect verification status
    
    **Authorization:**
    - Requires SELLER role
    - Only vehicle owner
    
    **Note:**
    - File cleanup is automatic
    - Deleting RC/Insurance may require re-verification
    """
)
async def delete_document(
    document_id: int,
    current_user: User = Depends(require_seller),
    db: Session = Depends(get_db)
):
    """
    Delete a vehicle document.
    
    Verifies ownership before deletion.
    """
    document_service = DocumentService(db)
    document_service.delete_document(document_id, current_user.id)
    
    return DeleteResponse(
        success=True,
        message="Document deleted successfully"
    ).model_dump()


# Interview Explanation:
# ---------------------
# 
# 1. Why POST / for create (not POST /create)?
#    - RESTful convention
#    - POST to collection endpoint creates new resource
#    - Clean URLs
# 
# 2. Why 201 CREATED status code?
#    - HTTP standard for resource creation
#    - Indicates successful creation
#    - Different from 200 OK (generic success)
# 
# 3. Optional authentication on GET /{id}:
#    - Public can view ACTIVE listings
#    - Seller needs auth to see own non-ACTIVE
#    - Flexible access control
# 
# 4. get_current_user vs require_seller:
#    - get_current_user: Returns User or None (optional)
#    - require_seller: Returns User, raises 403 if not seller
#    - Different use cases
# 
# 5. Why /seller/my-vehicles not /?
#    - Clearer intent (seller-specific)
#    - Avoids conflict with search endpoint (future)
#    - Self-documenting URL
# 
# 6. PUT for update (not PATCH)?
#    - PUT typically for full replacement
#    - But we do partial updates (exclude_unset=True)
#    - Common practice: PUT with partial updates
#    - PATCH technically more correct but less common
# 
# 7. PATCH for status change:
#    - PATCH = partial modification
#    - Status change is partial update
#    - Semantic correctness
# 
# 8. Why separate status endpoint?
#    - Status changes are significant actions
#    - Different validation rules
#    - May require reason
#    - Clear separation in audit logs
# 
# 9. DELETE restrictions (only DRAFT):
#    - Safety: Prevent accidental deletion
#    - Financial integrity: Preserve paid listings
#    - Audit trail: Keep history
# 
# 10. success_response wrapper:
#     - Consistent API response format
#     - Always: success, message, data
#     - Easy for frontend to parse
# 
# 11. model_dump() not dict():
#     - Pydantic v2 method
#     - Properly serializes Decimal, datetime
#     - Handles nested models
# 
# 12. Comprehensive docstrings:
#     - OpenAPI documentation
#     - Swagger UI shows all details
#     - Self-documenting API
#     - Better developer experience
# 
# 13. Why no search endpoint here?
#     - Search is complex (many filters)
#     - Buyer-specific feature
#     - Will be in Phase 7 (Buyer Vehicle Search)
#     - Keeps this router focused on CRUD
# 
# 14. Tags=["Vehicles"]:
#     - OpenAPI grouping
#     - Swagger UI section
#     - Organized documentation
# 
# 15. Response model=dict:
#     - success_response returns dict
#     - FastAPI validates structure
#     - Could create specific response schema
# 
# 16. Why placeholder endpoints for images/documents?
#     - Document API structure
#     - Show planned functionality
#     - OpenAPI documentation complete
#     - Full implementation in Phase 6 (dedicated to file handling)
# 
# 17. Image/document endpoint patterns:
#     - POST /{vehicle_id}/images: Upload to vehicle
#     - GET /{vehicle_id}/images: List for vehicle
#     - DELETE /images/{image_id}: Delete specific image
#     - RESTful resource nesting
# 
# 18. Why separate image_id and document_id routes?
#     - Images and documents are different resources
#     - Different tables, different IDs
#     - Clean separation

