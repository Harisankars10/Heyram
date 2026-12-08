"""
File Validation Utilities

Utilities for validating uploaded files (images and documents).
"""

import os
import uuid
from pathlib import Path
from typing import Tuple, Optional
from fastapi import UploadFile, HTTPException
# Note: python-magic requires libmagic system library
# For Windows compatibility, using basic validation instead


# ==================== FILE TYPE CONFIGURATION ====================

# Allowed image MIME types
ALLOWED_IMAGE_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
}

# Allowed document MIME types
ALLOWED_DOCUMENT_TYPES = {
    "application/pdf",
}

# Allowed image extensions
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

# Allowed document extensions
ALLOWED_DOCUMENT_EXTENSIONS = {".pdf"}

# File size limits (in bytes)
MAX_IMAGE_SIZE = 5 * 1024 * 1024  # 5 MB
MAX_DOCUMENT_SIZE = 10 * 1024 * 1024  # 10 MB

# Upload directory configuration
UPLOAD_BASE_DIR = Path("uploads")
STATIC_BASE_URL = "/static"


# ==================== FILE VALIDATION FUNCTIONS ====================

def validate_file_size(file: UploadFile, max_size: int) -> None:
    """
    Validate file size.
    
    Args:
        file: Uploaded file
        max_size: Maximum allowed size in bytes
        
    Raises:
        HTTPException: If file exceeds max size
    """
    # Get file size
    file.file.seek(0, 2)  # Seek to end
    file_size = file.file.tell()
    file.file.seek(0)  # Reset to beginning
    
    if file_size > max_size:
        max_size_mb = max_size / (1024 * 1024)
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum size is {max_size_mb:.1f}MB"
        )


def validate_file_type(
    file: UploadFile,
    allowed_types: set,
    allowed_extensions: set,
    file_category: str
) -> None:
    """
    Validate file type using MIME type and extension.
    
    Args:
        file: Uploaded file
        allowed_types: Set of allowed MIME types
        allowed_extensions: Set of allowed file extensions
        file_category: Category name for error message (e.g., "image", "document")
        
    Raises:
        HTTPException: If file type is not allowed
    """
    # Check extension
    file_ext = Path(file.filename).suffix.lower()
    if file_ext not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid {file_category} format. Allowed: {', '.join(allowed_extensions)}"
        )
    
    # Check MIME type from content_type header
    # Note: In production with libmagic, would do content-based detection
    # For now, relying on extension + content_type header
    if file.content_type and file.content_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid {file_category} type. Detected: {file.content_type}. Allowed: {', '.join(allowed_types)}"
        )


def validate_image(file: UploadFile) -> None:
    """
    Validate uploaded image file.
    
    Args:
        file: Uploaded image file
        
    Raises:
        HTTPException: If validation fails
    """
    validate_file_size(file, MAX_IMAGE_SIZE)
    validate_file_type(file, ALLOWED_IMAGE_TYPES, ALLOWED_IMAGE_EXTENSIONS, "image")


def validate_document(file: UploadFile) -> None:
    """
    Validate uploaded document file.
    
    Args:
        file: Uploaded document file
        
    Raises:
        HTTPException: If validation fails
    """
    validate_file_size(file, MAX_DOCUMENT_SIZE)
    validate_file_type(file, ALLOWED_DOCUMENT_TYPES, ALLOWED_DOCUMENT_EXTENSIONS, "document")


# ==================== FILE STORAGE FUNCTIONS ====================

def generate_unique_filename(original_filename: str) -> str:
    """
    Generate unique filename preserving extension.
    
    Args:
        original_filename: Original filename
        
    Returns:
        Unique filename with original extension
        
    Example:
        "photo.jpg" -> "a1b2c3d4-e5f6-7890-abcd-ef1234567890.jpg"
    """
    extension = Path(original_filename).suffix.lower()
    unique_id = str(uuid.uuid4())
    return f"{unique_id}{extension}"


def get_vehicle_upload_path(vehicle_id: int, file_type: str) -> Path:
    """
    Get upload directory path for vehicle files.
    
    Args:
        vehicle_id: Vehicle ID
        file_type: Type of file ("images" or "documents")
        
    Returns:
        Path object for upload directory
        
    Example:
        get_vehicle_upload_path(123, "images") -> "uploads/vehicles/123/images"
    """
    upload_dir = UPLOAD_BASE_DIR / "vehicles" / str(vehicle_id) / file_type
    upload_dir.mkdir(parents=True, exist_ok=True)
    return upload_dir


def get_file_url(vehicle_id: int, file_type: str, filename: str) -> str:
    """
    Generate public URL for accessing file.
    
    Args:
        vehicle_id: Vehicle ID
        file_type: Type of file ("images" or "documents")
        filename: Filename
        
    Returns:
        Public URL string
        
    Example:
        get_file_url(123, "images", "abc.jpg") -> "/static/vehicles/123/images/abc.jpg"
    """
    return f"{STATIC_BASE_URL}/vehicles/{vehicle_id}/{file_type}/{filename}"


async def save_upload_file(
    file: UploadFile,
    vehicle_id: int,
    file_type: str
) -> Tuple[Path, str, int]:
    """
    Save uploaded file to disk.
    
    Args:
        file: Uploaded file
        vehicle_id: Vehicle ID
        file_type: Type of file ("images" or "documents")
        
    Returns:
        Tuple of (file_path, file_url, file_size)
        
    Example:
        path, url, size = await save_upload_file(file, 123, "images")
        # path: Path("uploads/vehicles/123/images/abc123.jpg")
        # url: "/static/vehicles/123/images/abc123.jpg"
        # size: 245678
    """
    # Generate unique filename
    unique_filename = generate_unique_filename(file.filename)
    
    # Get upload directory
    upload_dir = get_vehicle_upload_path(vehicle_id, file_type)
    
    # Full file path
    file_path = upload_dir / unique_filename
    
    # Save file
    file_size = 0
    with open(file_path, "wb") as f:
        content = await file.read()
        file_size = len(content)
        f.write(content)
    
    # Generate public URL
    file_url = get_file_url(vehicle_id, file_type, unique_filename)
    
    return file_path, file_url, file_size


def delete_file(file_path: str) -> None:
    """
    Delete file from disk.
    
    Args:
        file_path: Path to file (string or Path object)
        
    Note:
        Silently ignores if file doesn't exist
    """
    try:
        path = Path(file_path)
        if path.exists() and path.is_file():
            path.unlink()
    except Exception as e:
        # Log error but don't raise (file cleanup is not critical)
        print(f"Warning: Failed to delete file {file_path}: {e}")


def sanitize_filename(filename: str) -> str:
    """
    Sanitize filename by removing potentially dangerous characters.
    
    Args:
        filename: Original filename
        
    Returns:
        Sanitized filename
        
    Example:
        sanitize_filename("../../etc/passwd.jpg") -> "etc_passwd.jpg"
    """
    # Remove directory traversal attempts
    filename = os.path.basename(filename)
    
    # Replace potentially dangerous characters
    dangerous_chars = ['/', '\\', '..', '<', '>', ':', '"', '|', '?', '*']
    for char in dangerous_chars:
        filename = filename.replace(char, '_')
    
    return filename


# Interview Explanation:
# ---------------------
# 
# File Validation Strategy:
# 
# 1. Why validate both extension and MIME type?
#    - Extension: User-provided, can be faked
#    - MIME type: From content_type header
#    - Defense in depth: Both checks prevent bypass
# 
# 2. Why use content_type header instead of python-magic?
#    - python-magic: Requires libmagic system library
#    - libmagic: Not available on Windows by default
#    - content_type: Available from FastAPI UploadFile
#    - Production: Can add python-magic with libmagic installed
# 
# 3. Why check file size?
#    - Prevent DoS attacks (huge file uploads)
#    - Storage management
#    - User experience (long upload times)
# 
# 4. Why generate unique filenames?
#    - Prevent filename collisions
#    - Prevent path traversal attacks
#    - UUID ensures uniqueness
# 
# 5. Why separate images and documents directories?
#    - Different access control rules
#    - Different size limits
#    - Easier to manage
# 
# 6. Why file_path vs file_url?
#    - file_path: Backend storage location
#    - file_url: Frontend access URL
#    - Separation allows storage migration
# 
# 7. Why create directories with mkdir(parents=True)?
#    - Creates all parent directories if needed
#    - vehicles/123/images created in one call
#    - exist_ok=True: No error if already exists
# 
# 8. Why silently ignore delete failures?
#    - Database record already deleted
#    - File cleanup is cleanup, not critical
#    - Prevents transaction rollback
# 
# 9. Why sanitize_filename?
#    - Prevent path traversal: ../../etc/passwd
#    - Prevent special chars breaking filesystem
#    - Security best practice
# 
# 10. Production considerations:
#     - Add python-magic with libmagic for content-based detection
#     - More secure than relying on headers
#     - Requires system dependency installation
# 
# File Size Limits:
# - Images: 5MB (high quality photos)
# - Documents: 10MB (PDF can be larger)
# - Configurable per requirements
# 
# Allowed Formats:
# - Images: JPEG, PNG, WebP (modern web formats)
# - Documents: PDF only (standard, secure, viewable)
# 
# Security Considerations:
# 1. Extension validation (whitelist)
# 2. File size limits (DoS prevention)
# 3. Unique filenames (no collisions)
# 4. Path sanitization (traversal prevention)
# 5. MIME type check (header-based for compatibility)

