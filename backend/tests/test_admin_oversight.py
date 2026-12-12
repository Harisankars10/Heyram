"""Tests for admin oversight endpoints (spec §21)."""
import json
from datetime import datetime, timedelta
from decimal import Decimal

from app.models.document import DocumentVerification
from app.models.payment import PaymentTransaction, TransactionStatus, TransactionType

ENDPOINTS = ["/api/v1/admin/vehicles", "/api/v1/admin/seller-balances", "/api/v1/admin/sold-vehicles",
             "/api/v1/admin/contact-access", "/api/v1/admin/suspicious-activity"]


def test_oversight_endpoints_require_admin(client, auth_headers_seller, auth_headers_buyer):
    for url in ENDPOINTS:
        assert client.get(url).status_code == 401, url
        assert client.get(url, headers=auth_headers_seller).status_code == 403, url
        assert client.get(url, headers=auth_headers_buyer).status_code == 403, url


def test_oversight_endpoints_return_data(client, auth_headers_admin):
    for url in ENDPOINTS:
        r = client.get(url, headers=auth_headers_admin)
        assert r.status_code == 200, (url, r.text)
        assert r.json()["success"] is True


def test_list_all_vehicles_filters_by_status(client, auth_headers_admin, test_vehicle):
    r = client.get("/api/v1/admin/vehicles", headers=auth_headers_admin)
    assert any(v["id"] == test_vehicle.id for v in r.json()["data"]["vehicles"])
    status_value = getattr(test_vehicle.listing_status, "value", test_vehicle.listing_status)
    other = "SOLD" if status_value != "SOLD" else "ACTIVE"
    r2 = client.get(f"/api/v1/admin/vehicles?listing_status={other}", headers=auth_headers_admin)
    assert all(v["id"] != test_vehicle.id for v in r2.json()["data"]["vehicles"])


def test_suspicious_activity_surfaces_flags(client, db_session, auth_headers_admin, test_vehicle, test_document):
    db_session.add(DocumentVerification(
        vehicle_document_id=test_document.id, vehicle_id=test_vehicle.id, verification_type="AI_OCR_RC",
        verification_status="REJECTED", confidence_score=0.9,
        issues_found=json.dumps([{"issue_type": "suspicious", "description": "Specimen watermark", "severity": "high"}]),
    ))
    db_session.add(PaymentTransaction(
        user_id=test_vehicle.seller.user_id, transaction_type=TransactionType.SELLER_ADVANCE,
        amount=Decimal("1000"), currency="INR", payment_gateway="razorpay", gateway_order_id="order_susp1",
        payment_status=TransactionStatus.FAILED, failure_reason="Webhook amount/currency mismatch",
    ))
    db_session.commit()
    r = client.get("/api/v1/admin/suspicious-activity", headers=auth_headers_admin)
    types = {s["type"] for s in r.json()["data"]["signals"]}
    assert {"DOCUMENT_FLAGGED", "PAYMENT_FAILED"} <= types
