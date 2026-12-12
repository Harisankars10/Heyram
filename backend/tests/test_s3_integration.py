"""
S3 storage integration tests (moto-emulated AWS S3).

These run the real upload/download/delete API flow with USE_S3_STORAGE=True
against moto's in-process S3, which implements the same REST API and boto3
contract as AWS. They prove that pasting real AWS_* env values switches the
app to S3 with no code changes:

  * objects land in the configured bucket under vehicles/{id}/images|documents/
  * SSE (AES256), Content-Type and ASCII-safe metadata are set on PutObject
  * images/documents stream back through the authorized backend endpoints
  * private documents stay inaccessible to buyers / anonymous users
  * presigned GET URLs are SigV4 and scoped to the bucket/key
  * deletes remove the object from the bucket
"""

import io
from urllib.parse import parse_qs, urlparse

import boto3
import pytest
from moto import mock_aws

from app.core.config import settings
from app.core.security import create_access_token
from app.services.storage_service import StorageService

# Reuse the seller/vehicle fixtures and upload helpers from the document tests
from tests.test_documents import (  # noqa: F401
    create_test_image,
    create_test_pdf,
    seller_headers,
    seller_user,
    test_vehicle,
)

BUCKET = "car-marketplace-test-bucket"
REGION = "ap-south-1"


@pytest.fixture
def s3(monkeypatch):
    """Configure the app for S3 and start a moto-emulated S3 with the bucket."""
    with mock_aws():
        monkeypatch.setattr(settings, "USE_S3_STORAGE", True)
        monkeypatch.setattr(settings, "AWS_ACCESS_KEY_ID", "AKIAIOSFODNN7EXAMPLE")
        monkeypatch.setattr(settings, "AWS_SECRET_ACCESS_KEY", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY")
        monkeypatch.setattr(settings, "AWS_REGION", REGION)
        monkeypatch.setattr(settings, "S3_BUCKET_NAME", BUCKET)
        client = boto3.client("s3", region_name=REGION)
        client.create_bucket(
            Bucket=BUCKET,
            CreateBucketConfiguration={"LocationConstraint": REGION},
        )
        yield client


def _keys(client, prefix=""):
    resp = client.list_objects_v2(Bucket=BUCKET, Prefix=prefix)
    return [o["Key"] for o in resp.get("Contents", [])]


def test_backend_selects_s3_when_env_configured(s3):
    assert settings.storage_backend == "s3"
    assert StorageService().backend == "s3"


def test_image_upload_download_delete_roundtrip(client, s3, test_vehicle, seller_headers):
    jpeg = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + b"\x01" * 2048
    resp = client.post(
        f"/api/v1/vehicles/{test_vehicle.id}/images",
        files=[("files", ("front view.jpg", io.BytesIO(jpeg), "image/jpeg"))],
        headers=seller_headers,
    )
    assert resp.status_code == 201, resp.text
    img = resp.json()["data"][0]

    keys = _keys(s3, f"vehicles/{test_vehicle.id}/images/")
    assert len(keys) == 1
    key = keys[0]
    assert " " not in key and key.endswith(".jpg")

    head = s3.head_object(Bucket=BUCKET, Key=key)
    assert head["ContentType"] == "image/jpeg"
    assert head["ServerSideEncryption"] == "AES256"
    assert head["Metadata"]["original_filename"] == "front%20view.jpg"

    # Public image proxy (listing is ACTIVE) streams the S3 bytes back
    file_resp = client.get(img["image_url"])
    assert file_resp.status_code == 200
    assert file_resp.content == jpeg

    # Delete removes it from the bucket
    del_resp = client.delete(f"/api/v1/vehicles/images/{img['id']}", headers=seller_headers)
    assert del_resp.status_code in (200, 204), del_resp.text
    assert _keys(s3, f"vehicles/{test_vehicle.id}/images/") == []


def test_private_document_in_s3_is_owner_only(client, s3, test_vehicle, seller_headers, db_session):
    pdf = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"
    resp = client.post(
        f"/api/v1/vehicles/{test_vehicle.id}/documents",
        data={"document_type": "RC"},
        files={"file": ("rc.pdf", io.BytesIO(pdf), "application/pdf")},
        headers=seller_headers,
    )
    assert resp.status_code == 201, resp.text
    doc = resp.json()["data"]
    assert len(_keys(s3, f"vehicles/{test_vehicle.id}/documents/")) == 1

    # Owner can download
    ok = client.get(doc["document_url"], headers=seller_headers)
    assert ok.status_code == 200 and ok.content == pdf

    # Anonymous and a different (buyer) user cannot
    assert client.get(doc["document_url"]).status_code == 401

    from app.models.user import User, UserRole
    from app.core.security import hash_password
    buyer = User(email="s3buyer@example.com", password_hash=hash_password("Test@1234"),
                 role=UserRole.BUYER, is_active=True, is_verified=True)
    db_session.add(buyer)
    db_session.commit()
    buyer_headers = {"Authorization": "Bearer " + create_access_token(
        data={"user_id": buyer.id, "email": buyer.email, "role": buyer.role})}
    assert client.get(doc["document_url"], headers=buyer_headers).status_code == 403


def test_presigned_url_is_sigv4_and_scoped(s3):
    s3.put_object(Bucket=BUCKET, Key="vehicles/1/images/a.jpg", Body=b"\xff\xd8\xffx")
    url = StorageService().get_file_url("vehicles/1/images/a.jpg", expiry_seconds=300)
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    assert parsed.netloc.startswith(f"{BUCKET}.s3.")
    assert parsed.path == "/vehicles/1/images/a.jpg"
    assert qs["X-Amz-Algorithm"] == ["AWS4-HMAC-SHA256"]
    assert qs["X-Amz-Expires"] == ["300"]
    assert f"/{REGION}/s3/aws4_request" in qs["X-Amz-Credential"][0]


def test_s3_rejects_spoofed_content_type(client, s3, test_vehicle, seller_headers):
    resp = client.post(
        f"/api/v1/vehicles/{test_vehicle.id}/images",
        files=[("files", ("evil.jpg", io.BytesIO(b"<?php echo 1; ?>"), "image/jpeg"))],
        headers=seller_headers,
    )
    assert resp.status_code == 400
    assert _keys(s3) == []


def test_non_ascii_filename_upload_succeeds(client, s3, test_vehicle, seller_headers):
    jpeg = b"\xff\xd8\xff\xe0" + b"\x00" * 64
    resp = client.post(
        f"/api/v1/vehicles/{test_vehicle.id}/images",
        files=[("files", ("கார்_முன்.jpg", io.BytesIO(jpeg), "image/jpeg"))],
        headers=seller_headers,
    )
    assert resp.status_code == 201, resp.text
    key = _keys(s3, f"vehicles/{test_vehicle.id}/images/")[0]
    assert key.isascii()


def test_missing_bucket_returns_clean_500(client, s3, test_vehicle, seller_headers, monkeypatch):
    monkeypatch.setattr(settings, "S3_BUCKET_NAME", "bucket-that-does-not-exist")
    resp = client.post(
        f"/api/v1/vehicles/{test_vehicle.id}/images",
        files=[create_test_image("x.jpg")],
        headers=seller_headers,
    )
    # Upload failure is reported, never a silent success
    assert resp.status_code in (400, 500)
