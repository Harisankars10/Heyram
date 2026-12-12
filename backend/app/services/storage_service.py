"""
Storage Service

Handles file storage operations with support for both local filesystem and AWS S3.
Provides unified interface for upload, download, delete, and URL generation.
"""

import os
import logging
from typing import Optional, BinaryIO, Tuple
from datetime import datetime, timedelta
from pathlib import Path
import mimetypes
import re
import uuid
from urllib.parse import quote

from fastapi import HTTPException, status, UploadFile

from app.core.config import settings

try:
    import boto3
    from botocore.config import Config as BotoConfig
    from botocore.exceptions import BotoCoreError, ClientError
except ImportError:
    boto3 = None
    BotoConfig = None
    ClientError = Exception
    BotoCoreError = Exception

# Magic-byte signatures used to verify that the bytes match the declared MIME type
# (the client-supplied Content-Type alone is not trustworthy).
_MAGIC_SIGNATURES = {
    "image/jpeg": [(0, b"\xff\xd8\xff")],
    "image/png": [(0, b"\x89PNG\r\n\x1a\n")],
    "image/webp": [(0, b"RIFF"), (8, b"WEBP")],
    "application/pdf": [(0, b"%PDF-")],
}


def _content_matches_type(content: bytes, content_type: Optional[str]) -> bool:
    sigs = _MAGIC_SIGNATURES.get(content_type or "")
    if sigs is None:
        return True  # no signature known for this type; type allow-list still applies
    return all(content[off:off + len(sig)] == sig for off, sig in sigs)


def _safe_filename(filename: Optional[str]) -> Tuple[str, str]:
    """Return (stem, ext) stripped of any directory parts and unsafe characters."""
    name = Path((filename or "file").replace("\\", "/")).name
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).stem).strip("._") or "file"
    ext = re.sub(r"[^A-Za-z0-9.]+", "", Path(name).suffix.lower())[:10]
    return stem[:60], ext

logger = logging.getLogger(__name__)


class StorageService:
    """
    Unified storage service supporting local and S3 backends.
    
    Interview Explanation:
    Strategy pattern for storage backends:
    - Development: Local filesystem (easy, no AWS costs)
    - Production: AWS S3 (scalable, CDN-ready, durable)
    
    Same interface for both backends:
    - upload_file()
    - download_file()
    - delete_file()
    - get_file_url()
    
    Configuration-driven (USE_S3_STORAGE flag).
    """
    
    def __init__(self):
        self.backend = settings.storage_backend
        
        if self.backend == "s3":
            # Initialize S3 client
            if boto3 is None:
                logger.error("boto3 not installed. Install with: pip install boto3")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="S3 storage not available. Contact administrator."
                )
            # SigV4 is mandatory in newer regions (e.g. ap-south-1) and is what AWS
            # documents for presigned URLs; virtual-hosted style matches the URLs below.
            self.s3_client = boto3.client(
                's3',
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID or None,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY or None,
                region_name=settings.AWS_REGION,
                config=BotoConfig(
                    signature_version='s3v4',
                    s3={'addressing_style': 'virtual'},
                    retries={'max_attempts': 3, 'mode': 'standard'},
                ),
            )
            self.bucket_name = settings.S3_BUCKET_NAME
            self.ClientError = ClientError
            logger.info(f"Initialized S3 storage backend (bucket: {self.bucket_name})")
        else:
            if settings.USE_S3_STORAGE:
                logger.warning(
                    "USE_S3_STORAGE=True but AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY / "
                    "S3_BUCKET_NAME are not all set; falling back to local storage."
                )
            # Local filesystem
            self.upload_dir = Path(settings.UPLOAD_DIR)
            self.upload_dir.mkdir(parents=True, exist_ok=True)
            
            logger.info(f"Initialized local storage backend (dir: {self.upload_dir})")
    
    # ========================================================================
    # PUBLIC API
    # ========================================================================
    
    async def upload_file(
        self,
        file: UploadFile,
        folder: str = "files",
        allowed_types: Optional[list[str]] = None,
        max_size: Optional[int] = None
    ) -> Tuple[str, str]:
        """
        Upload file to storage backend.
        
        Args:
            file: FastAPI UploadFile object
            folder: Folder/prefix for organization (e.g., "images", "documents")
            allowed_types: List of allowed MIME types (e.g., ["image/jpeg", "image/png"])
            max_size: Maximum file size in bytes
        
        Returns:
            Tuple of (storage_key, file_url)
            - storage_key: Unique identifier for retrieval/deletion
            - file_url: Public or presigned URL for access
        
        Raises:
            HTTPException: If validation fails or upload fails
        
        Interview Explanation:
        Upload flow:
        1. Validate file type and size
        2. Generate unique filename
        3. Upload to backend (S3 or local)
        4. Return storage key and URL
        
        Storage key format:
        - S3: "folder/filename_timestamp.ext"
        - Local: "folder/filename_timestamp.ext"
        
        Consistent interface regardless of backend.
        """
        
        # Validate file type
        if allowed_types:
            if file.content_type not in allowed_types:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"File type {file.content_type} not allowed. Allowed: {', '.join(allowed_types)}"
                )
        
        # Read and validate file size
        file_content = await file.read()
        file_size = len(file_content)
        if max_size and file_size > max_size:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File size {file_size} bytes exceeds maximum {max_size} bytes"
            )
        if file_size == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty"
            )
        if allowed_types and not _content_matches_type(file_content, file.content_type):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File content does not match declared type {file.content_type}"
            )
        await file.seek(0)
        
        # Generate unique, sanitized key (no path traversal, no same-second collisions)
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        stem, file_ext = _safe_filename(file.filename)
        filename = f"{stem}_{timestamp}_{uuid.uuid4().hex[:8]}{file_ext}"
        storage_key = f"{folder.strip('/')}/{filename}"
        
        # Upload to backend
        if self.backend == "s3":
            file_url = await self._upload_to_s3(storage_key, file, file_content)
        else:
            file_url = await self._upload_to_local(storage_key, file_content)
        
        logger.info(f"File uploaded: {storage_key} ({file_size} bytes)")
        
        return storage_key, file_url
    
    def download_file_sync(self, storage_key: str) -> bytes:
        """Synchronous download helper usable by both async routes and sync services."""
        if self.backend == "s3":
            return self._download_from_s3_sync(storage_key)
        return self._download_from_local_sync(storage_key)

    async def download_file(self, storage_key: str) -> bytes:
        """Download file from storage backend."""
        return self.download_file_sync(storage_key)
    
    async def delete_file(self, storage_key: str) -> bool:
        """
        Delete file from storage backend.
        
        Args:
            storage_key: Storage key returned from upload
        
        Returns:
            True if deleted successfully
        
        Raises:
            HTTPException: If deletion fails
        """
        
        if self.backend == "s3":
            return await self._delete_from_s3(storage_key)
        else:
            return await self._delete_from_local(storage_key)
    
    def get_file_url(self, storage_key: str, expiry_seconds: Optional[int] = None) -> str:
        """
        Get URL for file access.
        
        Args:
            storage_key: Storage key returned from upload
            expiry_seconds: URL expiry time (for S3 presigned URLs)
        
        Returns:
            Public URL (local) or presigned URL (S3)
        
        Interview Explanation:
        URL types:
        - Local: http://localhost:8000/uploads/folder/file.jpg
        - S3 public: https://bucket.s3.region.amazonaws.com/folder/file.jpg
        - S3 presigned: https://bucket.s3.region.amazonaws.com/folder/file.jpg?signature=...
        
        Presigned URLs:
        - Temporary access to private S3 objects
        - Expire after set time (default 1 hour)
        - Signed with AWS credentials
        - No public bucket access needed
        """
        
        if self.backend == "s3":
            return self._get_s3_presigned_url(storage_key, expiry_seconds)
        else:
            return self._get_local_url(storage_key)
    
    # ========================================================================
    # S3 BACKEND METHODS
    # ========================================================================
    
    async def _upload_to_s3(
        self,
        storage_key: str,
        file: UploadFile,
        file_content: bytes
    ) -> str:
        """Upload file to S3 bucket."""
        
        try:
            # Upload to S3
            self.s3_client.put_object(
                Bucket=self.bucket_name,
                Key=storage_key,
                Body=file_content,
                ContentType=file.content_type or 'application/octet-stream',
                ServerSideEncryption='AES256',
                # S3 user metadata must be ASCII: percent-encode the original name.
                Metadata={
                    'original_filename': quote(file.filename or '', safe=''),
                    'uploaded_at': datetime.utcnow().isoformat()
                }
            )
            
            # Return public URL (or use presigned URL)
            return f"https://{self.bucket_name}.s3.{settings.AWS_REGION}.amazonaws.com/{storage_key}"
        
        except (self.ClientError, BotoCoreError) as e:
            logger.error(f"S3 upload failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"File upload failed: {str(e)}"
            )
    
    def _download_from_s3_sync(self, storage_key: str) -> bytes:
        """Synchronously download file bytes from S3 bucket."""
        try:
            response = self.s3_client.get_object(
                Bucket=self.bucket_name,
                Key=storage_key
            )
            return response['Body'].read()
        except BotoCoreError as e:
            logger.error(f"S3 download failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="File download failed"
            )
        except self.ClientError as e:
            if e.response.get('Error', {}).get('Code') in ('NoSuchKey', '404'):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="File not found"
                )
            logger.error(f"S3 download failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"File download failed: {str(e)}"
            )

    async def _download_from_s3(self, storage_key: str) -> bytes:
        """Download file from S3 bucket."""
        return self._download_from_s3_sync(storage_key)
    
    async def _delete_from_s3(self, storage_key: str) -> bool:
        """Delete file from S3 bucket."""
        
        try:
            self.s3_client.delete_object(
                Bucket=self.bucket_name,
                Key=storage_key
            )
            
            logger.info(f"File deleted from S3: {storage_key}")
            return True
        
        except (self.ClientError, BotoCoreError) as e:
            logger.error(f"S3 delete failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"File deletion failed: {str(e)}"
            )
    
    def _get_s3_presigned_url(
        self,
        storage_key: str,
        expiry_seconds: Optional[int] = None
    ) -> str:
        """Generate presigned URL for S3 object."""
        
        if expiry_seconds is None:
            expiry_seconds = settings.S3_PRESIGNED_URL_EXPIRY
        
        try:
            url = self.s3_client.generate_presigned_url(
                'get_object',
                Params={
                    'Bucket': self.bucket_name,
                    'Key': storage_key
                },
                ExpiresIn=expiry_seconds
            )
            
            return url
        
        except (self.ClientError, BotoCoreError) as e:
            # Never fall back to an unsigned URL: objects are private.
            logger.error(f"Presigned URL generation failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not generate file URL"
            )
    
    # ========================================================================
    # LOCAL FILESYSTEM BACKEND METHODS
    # ========================================================================
    
    async def _upload_to_local(self, storage_key: str, file_content: bytes) -> str:
        """Upload file to local filesystem."""
        
        file_path = self._resolve_local_path(storage_key)
        try:
            # Create folder if doesn't exist
            file_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Write file
            with open(file_path, 'wb') as f:
                f.write(file_content)
            
            # Return relative URL
            return f"/uploads/{storage_key}"
        
        except Exception as e:
            logger.error(f"Local upload failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"File upload failed: {str(e)}"
            )
    
    def _resolve_local_path(self, storage_key: str) -> Path:
        """Resolve a storage key inside upload_dir, rejecting traversal outside it."""
        base = self.upload_dir.resolve()
        file_path = (base / storage_key).resolve()
        if base != file_path and base not in file_path.parents:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid storage key"
            )
        return file_path

    def _download_from_local_sync(self, storage_key: str) -> bytes:
        """Synchronously download file bytes from local filesystem."""
        file_path = self._resolve_local_path(storage_key)
        if not file_path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="File not found"
            )
        try:
            with open(file_path, 'rb') as f:
                return f.read()
        except Exception as e:
            logger.error(f"Local download failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"File download failed: {str(e)}"
            )

    async def _download_from_local(self, storage_key: str) -> bytes:
        """Download file from local filesystem."""
        return self._download_from_local_sync(storage_key)
    
    async def _delete_from_local(self, storage_key: str) -> bool:
        """Delete file from local filesystem."""
        
        file_path = self._resolve_local_path(storage_key)
        
        if not file_path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="File not found"
            )
        
        try:
            file_path.unlink()
            logger.info(f"File deleted from local: {storage_key}")
            return True
        
        except Exception as e:
            logger.error(f"Local delete failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"File deletion failed: {str(e)}"
            )
    
    def _get_local_url(self, storage_key: str) -> str:
        """Get URL for local file."""
        
        # Return relative URL served by FastAPI static files
        return f"/uploads/{storage_key}"


# ============================================================================
# INTERVIEW EXPLANATIONS
# ============================================================================

"""
PHASE 16 - STORAGE SERVICE: DESIGN PATTERNS

1. Strategy Pattern:
   Different storage backends (S3, local) with same interface.
   
   Benefits:
   - Easy to switch between backends
   - Add new backends (Google Cloud, Azure)
   - Test with local, deploy with S3
   
   Configuration-driven:
   - USE_S3_STORAGE=False → local
   - USE_S3_STORAGE=True → S3

2. Unified API:
   Same methods regardless of backend:
   - await storage.upload_file(file, "images")
   - await storage.download_file(storage_key)
   - await storage.delete_file(storage_key)
   - storage.get_file_url(storage_key)
   
   Service layer doesn't know backend.

3. Storage Key Format:
   "folder/filename_timestamp.ext"
   
   Examples:
   - "images/car_20261208_143022.jpg"
   - "documents/rc_20261208_143022.pdf"
   
   Benefits:
   - Organized by type
   - Unique (timestamp)
   - Portable (same in S3 and local)

4. File Validation:
   Three-step validation:
   1. MIME type check (image/jpeg allowed?)
   2. File size check (< 5MB?)
   3. Upload attempt
   
   Fail early, clear error messages.

5. S3 Features:
   
   Upload:
   - ContentType metadata
   - Original filename preserved
   - Upload timestamp
   
   Download:
   - Stream from S3
   - Error handling (NoSuchKey → 404)
   
   Delete:
   - Idempotent (delete non-existent = OK)
   - Logging for audit
   
   Presigned URLs:
   - Temporary access
   - Expire after 1 hour (configurable)
   - No public bucket needed

6. Local vs S3 Trade-offs:
   
   Local Filesystem:
   Pros:
   - Free
   - Fast
   - Simple
   - Good for development
   
   Cons:
   - Not scalable
   - Single server
   - Backup complexity
   - No CDN
   
   AWS S3:
   Pros:
   - Scalable (unlimited)
   - Durable (99.999999999%)
   - CDN-ready (CloudFront)
   - Global access
   - Automatic backup
   
   Cons:
   - Costs money
   - AWS dependency
   - Network latency
   - Configuration needed

7. URL Types:
   
   Local:
   http://localhost:8000/uploads/images/car.jpg
   - Served by FastAPI StaticFiles
   - Direct access
   - No expiry
   
   S3 Public:
   https://bucket.s3.region.amazonaws.com/images/car.jpg
   - Requires public bucket
   - Direct access
   - No expiry
   - Security concern
   
   S3 Presigned:
   https://bucket.s3.region.amazonaws.com/images/car.jpg?AWSAccessKeyId=...&Signature=...&Expires=...
   - Private bucket OK
   - Temporary (expires)
   - Secure
   - Recommended

8. Error Handling:
   
   Upload fails:
   - 400: Invalid file type/size
   - 413: File too large
   - 500: Storage error
   
   Download fails:
   - 404: File not found
   - 500: Storage error
   
   Delete fails:
   - 404: File not found
   - 500: Storage error
   
   Clear, standard HTTP codes.

9. Async Operations:
   All methods are async:
   - await storage.upload_file()
   - Non-blocking I/O
   - FastAPI compatible
   
   File I/O is I/O-bound:
   - Network (S3)
   - Disk (local)
   - Async improves throughput

10. Boto3 Integration:
    AWS SDK for Python:
    - s3_client.put_object() → upload
    - s3_client.get_object() → download
    - s3_client.delete_object() → delete
    - s3_client.generate_presigned_url() → URL
    
    Credentials from config:
    - AWS_ACCESS_KEY_ID
    - AWS_SECRET_ACCESS_KEY
    - AWS_REGION
    
    Best practice: Use IAM roles in production.

11. Metadata:
    S3 object metadata:
    - original_filename: "car-photo.jpg"
    - uploaded_at: "2026-12-08T14:30:22"
    
    Use cases:
    - Audit trail
    - Original filename recovery
    - Upload tracking

12. Bucket Organization:
    folder/filename structure:
    
    /images/
        car1_20261208.jpg
        car2_20261208.jpg
    /documents/
        rc_20261208.pdf
        insurance_20261208.pdf
    
    Benefits:
    - Easy to browse
    - Lifecycle policies per folder
    - Cost optimization

13. Development Workflow:
    
    Local development:
    ```env
    USE_S3_STORAGE=False
    UPLOAD_DIR=./uploads
    ```
    
    Production:
    ```env
    USE_S3_STORAGE=True
    AWS_ACCESS_KEY_ID=AKIA...
    AWS_SECRET_ACCESS_KEY=...
    S3_BUCKET_NAME=car-marketplace-prod
    AWS_REGION=ap-south-1
    ```
    
    Same code, different config.

14. IAM Permissions Needed:
    S3 bucket policy:
    ```json
    {
      "Version": "2012-10-17",
      "Statement": [
        {
          "Effect": "Allow",
          "Action": [
            "s3:PutObject",
            "s3:GetObject",
            "s3:DeleteObject",
            "s3:ListBucket"
          ],
          "Resource": [
            "arn:aws:s3:::bucket-name/*",
            "arn:aws:s3:::bucket-name"
          ]
        }
      ]
    }
    ```

15. Future Enhancements:
    - Image resizing (thumbnails)
    - Video upload support
    - Compression before upload
    - Virus scanning
    - Direct browser upload (presigned POST)
    - CDN integration (CloudFront)
    - Multipart upload (large files)
"""
