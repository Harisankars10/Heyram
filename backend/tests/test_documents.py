"""
Document Tests

Comprehensive tests for vehicle image and document upload.
"""

import pytest
import io
from decimal import Decimal

from app.core.config import settings
from app.models.user import User, UserRole
from app.models.seller import SellerProfile, VerificationStatus
from app.models.vehicle import Vehicle, ListingStatus, FuelType, TransmissionType
from app.models.document import VehicleImage, VehicleDocument, DocumentType
from app.core.security import hash_password, create_access_token


@pytest.fixture(autouse=True)
def isolated_upload_dir(tmp_path, monkeypatch):
    """Redirect LocalStorage uploads into pytest's temporary directory."""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "USE_S3_STORAGE", False)
    yield


@pytest.fixture
def seller_user(db_session):
    """Create a seller user with profile."""
    user = User(
        email="doc_seller@test.com",
        password_hash=hash_password("Test123456"),
        role=UserRole.SELLER,
        is_active=True,
        is_verified=True
    )
    db_session.add(user)
    db_session.flush()
    
    profile = SellerProfile(
        user_id=user.id,
        full_name="Test Seller",
        phone="9876543210",
        city="Mumbai",
        state="Maharashtra",
        verification_status=VerificationStatus.VERIFIED
    )
    db_session.add(profile)
    db_session.commit()
    db_session.refresh(user)
    
    return user


@pytest.fixture
def seller_headers(seller_user):
    """HTTP headers with seller authentication."""
    token = create_access_token(
        data={
            "user_id": seller_user.id,
            "email": seller_user.email,
            "role": seller_user.role
        }
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def test_vehicle(seller_user, db_session):
    """Create a test vehicle."""
    profile = db_session.query(SellerProfile).filter(
        SellerProfile.user_id == seller_user.id
    ).first()
    
    vehicle = Vehicle(
        seller_id=profile.id,
        brand="Toyota",
        model="Innova",
        manufacturing_year=2020,
        registration_year=2020,
        fuel_type=FuelType.DIESEL,
        transmission=TransmissionType.MANUAL,
        kilometers_driven=45000,
        num_owners=1,
        selling_price=Decimal("1850000"),
        location="Mumbai",
        listing_status=ListingStatus.ACTIVE
    )
    db_session.add(vehicle)
    db_session.commit()
    db_session.refresh(vehicle)
    
    return vehicle


def create_test_image(filename="test.jpg", content=b"\xff\xd8\xff\xe0\x00\x10JFIF\x00fakejpeg"):
    """Create a JPEG image upload tuple for testing."""
    return ("files", (filename, io.BytesIO(content), "image/jpeg"))


def create_test_pdf(filename="test.pdf", content=b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"):
    """Create a PDF upload tuple for testing."""
    return ("file", (filename, io.BytesIO(content), "application/pdf"))


# ==================== IMAGE UPLOAD TESTS ====================

class TestImageUpload:
    """Test image upload functionality."""
    
    def test_upload_image_success(self, client, test_vehicle, seller_headers, db_session):
        """Test successful JPEG upload and retrieval endpoint."""
        response = client.post(
            f"/api/v1/vehicles/{test_vehicle.id}/images",
            files=[create_test_image("front.jpg")],
            headers=seller_headers
        )
        assert response.status_code == 201
        data = response.json()
        assert data["success"] is True
        assert len(data["data"]) == 1
        img = data["data"][0]
        assert img["is_primary"] is True
        assert img["image_order"] == 1
        assert img["image_url"] == f"/api/v1/vehicles/{test_vehicle.id}/images/{img['id']}/file"

        # Served bytes should work for ACTIVE listing publicly
        file_resp = client.get(img["image_url"])
        assert file_resp.status_code == 200
        assert file_resp.content.startswith(b"\xff\xd8\xff")
    
    def test_upload_multiple_images(self, client, test_vehicle, seller_headers):
        """Test uploading multiple images sets ordering cleanly."""
        response = client.post(
            f"/api/v1/vehicles/{test_vehicle.id}/images",
            files=[create_test_image("one.jpg"), create_test_image("two.jpg")],
            headers=seller_headers
        )
        assert response.status_code == 201
        data = response.json()
        assert len(data["data"]) == 2
        assert [img["image_order"] for img in data["data"]] == [1, 2]
        assert data["data"][0]["is_primary"] is True
        assert data["data"][1]["is_primary"] is False
    
    def test_upload_image_requires_auth(self, client, test_vehicle):
        """Test that authentication is required."""
        response = client.post(
            f"/api/v1/vehicles/{test_vehicle.id}/images",
            files=[create_test_image()]
        )
        assert response.status_code in [401, 403, 422]
    
    def test_upload_image_ownership_check(self, client, test_vehicle, db_session):
        """Test ownership verification returns 403 for non-owner."""
        other_user = User(
            email="other_img@test.com",
            password_hash=hash_password("Test123456"),
            role=UserRole.SELLER
        )
        db_session.add(other_user)
        db_session.flush()
        
        other_profile = SellerProfile(
            user_id=other_user.id,
            full_name="Other Seller",
            phone="9999999999",
            city="Delhi",
            state="Delhi"
        )
        db_session.add(other_profile)
        db_session.commit()
        
        other_token = create_access_token(
            data={"user_id": other_user.id, "email": other_user.email, "role": "SELLER"}
        )
        headers = {"Authorization": f"Bearer {other_token}"}
        
        response = client.post(
            f"/api/v1/vehicles/{test_vehicle.id}/images",
            files=[create_test_image()],
            headers=headers
        )
        assert response.status_code == 403


# ==================== IMAGE RETRIEVAL TESTS ====================

class TestImageRetrieval:
    """Test image retrieval functionality."""
    
    def test_get_images_empty(self, client, test_vehicle, seller_headers):
        """Test getting images when none exist."""
        response = client.get(
            f"/api/v1/vehicles/{test_vehicle.id}/images",
            headers=seller_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["total_count"] == 0
        assert data["data"] == []
    
    def test_get_images_public_active_vehicle(self, client, test_vehicle):
        """Test public can view images of ACTIVE vehicle."""
        response = client.get(
            f"/api/v1/vehicles/{test_vehicle.id}/images"
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
    
    def test_get_images_public_cannot_view_draft(self, client, test_vehicle, db_session):
        """Test public cannot view images of DRAFT vehicle."""
        test_vehicle.listing_status = ListingStatus.DRAFT
        db_session.commit()
        
        response = client.get(
            f"/api/v1/vehicles/{test_vehicle.id}/images"
        )
        
        assert response.status_code == 404
    
    def test_get_images_owner_can_view_draft(self, client, test_vehicle, seller_headers, db_session):
        """Test owner can view images of their DRAFT vehicle."""
        test_vehicle.listing_status = ListingStatus.DRAFT
        db_session.commit()
        
        response = client.get(
            f"/api/v1/vehicles/{test_vehicle.id}/images",
            headers=seller_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True


# ==================== IMAGE DELETE TESTS ====================

class TestImageDelete:
    """Test image deletion functionality."""
    
    def test_delete_image_not_found(self, client, seller_headers):
        """Test deleting non-existent image."""
        response = client.delete(
            "/api/v1/vehicles/images/999",
            headers=seller_headers
        )
        
        assert response.status_code == 404
    
    def test_delete_image_requires_auth(self, client):
        """Test authentication required for deletion."""
        response = client.delete("/api/v1/vehicles/images/1")
        assert response.status_code in [401, 403]


# ==================== DOCUMENT UPLOAD TESTS ====================

class TestDocumentUpload:
    """Test document upload functionality."""

    def test_upload_and_download_private_document_acl(
        self, client, test_vehicle, seller_headers, auth_headers_buyer, auth_headers_admin, db_session
    ):
        """Private verification docs succeed for owner/admin and forbid buyers/other sellers."""
        upload_resp = client.post(
            f"/api/v1/vehicles/{test_vehicle.id}/documents",
            files=[create_test_pdf("rc.pdf")],
            data={"document_type": "RC"},
            headers=seller_headers,
        )
        assert upload_resp.status_code == 201
        doc = upload_resp.json()["data"]
        download_url = doc["document_url"]
        assert download_url == f"/api/v1/vehicles/documents/{doc['id']}/download"

        # Owner can download
        assert client.get(download_url, headers=seller_headers).status_code == 200
        # Admin can download
        assert client.get(download_url, headers=auth_headers_admin).status_code == 200
        # Buyer forbidden
        assert client.get(download_url, headers=auth_headers_buyer).status_code == 403
        # Unauthenticated forbidden/unauthorized
        assert client.get(download_url).status_code in [401, 403]
    
    def test_upload_document_requires_auth(self, client, test_vehicle):
        """Test that authentication is required."""
        response = client.post(
            f"/api/v1/vehicles/{test_vehicle.id}/documents",
            files=[create_test_pdf()],
            data={"document_type": "RC"}
        )
        assert response.status_code in [401, 403, 422]
    
    def test_upload_document_ownership_check(self, client, test_vehicle, db_session):
        """Test ownership verification for documents."""
        other_user = User(
            email="other_doc@test.com",
            password_hash=hash_password("Test123456"),
            role=UserRole.SELLER
        )
        db_session.add(other_user)
        db_session.flush()
        
        other_profile = SellerProfile(
            user_id=other_user.id,
            full_name="Other Seller",
            phone="9999999999",
            city="Delhi",
            state="Delhi"
        )
        db_session.add(other_profile)
        db_session.commit()
        
        other_token = create_access_token(
            data={"user_id": other_user.id, "email": other_user.email, "role": "SELLER"}
        )
        headers = {"Authorization": f"Bearer {other_token}"}
        
        response = client.post(
            f"/api/v1/vehicles/{test_vehicle.id}/documents",
            files=[create_test_pdf()],
            data={"document_type": "RC"},
            headers=headers
        )
        assert response.status_code == 403


# ==================== DOCUMENT RETRIEVAL TESTS ====================

class TestDocumentRetrieval:
    """Test document retrieval functionality."""
    
    def test_get_documents_requires_auth(self, client, test_vehicle):
        """Test that authentication is required (documents are private)."""
        response = client.get(
            f"/api/v1/vehicles/{test_vehicle.id}/documents"
        )
        assert response.status_code in [401, 403]
    
    def test_get_documents_empty(self, client, test_vehicle, seller_headers):
        """Test getting documents when none exist."""
        response = client.get(
            f"/api/v1/vehicles/{test_vehicle.id}/documents",
            headers=seller_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["total_count"] == 0
        assert data["data"] == []
    
    def test_get_documents_ownership_required(self, client, test_vehicle, db_session):
        """Test only owner can view documents."""
        other_user = User(
            email="other_doc_get@test.com",
            password_hash=hash_password("Test123456"),
            role=UserRole.SELLER
        )
        db_session.add(other_user)
        db_session.flush()
        
        other_profile = SellerProfile(
            user_id=other_user.id,
            full_name="Other Seller",
            phone="9999999999",
            city="Delhi",
            state="Delhi"
        )
        db_session.add(other_profile)
        db_session.commit()
        
        other_token = create_access_token(
            data={"user_id": other_user.id, "email": other_user.email, "role": "SELLER"}
        )
        headers = {"Authorization": f"Bearer {other_token}"}
        
        response = client.get(
            f"/api/v1/vehicles/{test_vehicle.id}/documents",
            headers=headers
        )
        
        assert response.status_code == 403


# ==================== DOCUMENT DELETE TESTS ====================

class TestDocumentDelete:
    """Test document deletion functionality."""
    
    def test_delete_document_not_found(self, client, seller_headers):
        """Test deleting non-existent document."""
        response = client.delete(
            "/api/v1/vehicles/documents/999",
            headers=seller_headers
        )
        
        assert response.status_code == 404
    
    def test_delete_document_requires_auth(self, client):
        """Test authentication required for deletion."""
        response = client.delete("/api/v1/vehicles/documents/1")
        assert response.status_code in [401, 403]


# ==================== INTEGRATION TESTS ====================

class TestDocumentIntegration:
    """Integration tests for complete workflows."""
    
    def test_vehicle_with_no_uploads(self, client, test_vehicle, seller_headers):
        """Test vehicle detail returns zero counts when no uploads."""
        response = client.get(
            f"/api/v1/vehicles/{test_vehicle.id}",
            headers=seller_headers
        )
        
        assert response.status_code == 200
    
    def test_image_access_control_workflow(self, client, test_vehicle, seller_headers, db_session):
        """Test complete image access control workflow."""
        response = client.get(f"/api/v1/vehicles/{test_vehicle.id}/images")
        assert response.status_code == 200
        
        test_vehicle.listing_status = ListingStatus.DRAFT
        db_session.commit()
        
        response = client.get(f"/api/v1/vehicles/{test_vehicle.id}/images")
        assert response.status_code == 404
        
        response = client.get(
            f"/api/v1/vehicles/{test_vehicle.id}/images",
            headers=seller_headers
        )
        assert response.status_code == 200




class TestUploadHardening:
    """Regression tests for upload validation."""

    def test_all_invalid_images_returns_400(self, client, test_vehicle, seller_headers):
        resp = client.post(
            f"/api/v1/vehicles/{test_vehicle.id}/images",
            files=[("files", ("notes.txt", io.BytesIO(b"hello"), "text/plain"))],
            headers=seller_headers,
        )
        assert resp.status_code == 400

    def test_spoofed_image_content_rejected(self, client, test_vehicle, seller_headers):
        resp = client.post(
            f"/api/v1/vehicles/{test_vehicle.id}/images",
            files=[("files", ("shell.jpg", io.BytesIO(b"<?php system($_GET[1]); ?>"), "image/jpeg"))],
            headers=seller_headers,
        )
        assert resp.status_code == 400

    def test_path_traversal_filename_is_sanitized(self, client, test_vehicle, seller_headers):
        resp = client.post(
            f"/api/v1/vehicles/{test_vehicle.id}/images",
            files=[create_test_image("../../../evil.jpg")],
            headers=seller_headers,
        )
        assert resp.status_code == 201
        key = resp.json()["data"][0]["file_name"]
        assert ".." not in key
        assert key.startswith(f"vehicles/{test_vehicle.id}/images/evil_")

    def test_admin_cannot_approve_draft(self, client, db_session, test_vehicle):
        from app.models.user import User, UserRole
        test_vehicle.listing_status = ListingStatus.DRAFT
        db_session.commit()
        admin = User(email="regadmin@example.com", password_hash=hash_password("Test@1234"),
                     role=UserRole.ADMIN, is_active=True, is_verified=True)
        db_session.add(admin)
        db_session.commit()
        headers = {"Authorization": "Bearer " + create_access_token(
            data={"user_id": admin.id, "email": admin.email, "role": admin.role})}
        resp = client.post(f"/api/v1/admin/vehicles/{test_vehicle.id}/approve", json={}, headers=headers)
        assert resp.status_code == 400
