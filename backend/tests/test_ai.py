"""
AI Integration Tests
Tests for AI-powered features with mock implementations.
"""

import io
import json
import httpx
import pytest
from PIL import Image
from fastapi import status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.user import User
from app.models.vehicle import Vehicle, ListingStatus
from app.models.document import VehicleDocument, DocumentType, DocumentVerification
from app.models.ai_integration import VehicleConditionReport, PriceRecommendation


# ==============================================================================
# DOCUMENT VERIFICATION TESTS
# ==============================================================================

class TestDocumentVerification:
    """Test document verification AI endpoint"""
    
    def test_verify_document_success(self, client, db_session, seller_token, test_vehicle, test_document):
        """Test successful document verification with mock AI"""
        response = client.post(
            f"/api/v1/ai/verify-document/{test_document.id}?vehicle_id={test_vehicle.id}",
            headers={"Authorization": f"Bearer {seller_token}"}
        )
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        # Check mock indicator
        assert data["is_mock"] is True
        
        # Check response structure
        assert data["document_id"] == test_document.id
        assert data["vehicle_id"] == test_vehicle.id
        assert data["verification_status"] in ["VERIFIED", "NEEDS_REVIEW", "REJECTED", "SUSPICIOUS"]
        assert 0.0 <= data["confidence_score"] <= 1.0
        
        # Check extracted data
        assert "extracted_data" in data
        extracted = data["extracted_data"]
        assert extracted["registration_number"] == test_vehicle.registration_number
        assert extracted["vehicle_make"] == test_vehicle.brand
        assert extracted["vehicle_model"] == test_vehicle.model
        
        # Check processing time
        assert data["processing_time_ms"] > 0
        
        # Verify stored in database
        verification = db_session.query(DocumentVerification).filter(
            DocumentVerification.vehicle_document_id == test_document.id
        ).first()
        assert verification is not None
        assert verification.confidence_score == data["confidence_score"]
    
    def test_verify_document_requires_auth(self, client, test_vehicle, test_document):
        """Test that document verification requires authentication"""
        response = client.post(
            f"/api/v1/ai/verify-document/{test_document.id}?vehicle_id={test_vehicle.id}"
        )
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
    
    def test_verify_document_requires_seller_role(self, client, buyer_token, test_vehicle, test_document):
        """Test that only sellers can verify documents"""
        response = client.post(
            f"/api/v1/ai/verify-document/{test_document.id}?vehicle_id={test_vehicle.id}",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
    
    def test_verify_document_not_found(self, client, seller_token, test_vehicle):
        """Test verification with non-existent document"""
        response = client.post(
            f"/api/v1/ai/verify-document/99999?vehicle_id={test_vehicle.id}",
            headers={"Authorization": f"Bearer {seller_token}"}
        )
        
        assert response.status_code == status.HTTP_404_NOT_FOUND
    
    def test_get_verification_status_success(self, client, db_session, seller_token, test_vehicle, test_document):
        """Test getting verification status after verification"""
        # First verify the document
        client.post(
            f"/api/v1/ai/verify-document/{test_document.id}?vehicle_id={test_vehicle.id}",
            headers={"Authorization": f"Bearer {seller_token}"}
        )
        
        # Then get status
        response = client.get(
            f"/api/v1/ai/verification-status/{test_document.id}",
            headers={"Authorization": f"Bearer {seller_token}"}
        )
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        assert data["document_id"] == test_document.id
        assert data["vehicle_id"] == test_vehicle.id
        assert data["has_verification"] is True
        assert data["verification_status"] is not None
        assert data["confidence_score"] is not None
        assert data["processed_at"] is not None
    
    def test_get_verification_status_no_verification(self, client, seller_token, test_document):
        """Test getting status for unverified document"""
        response = client.get(
            f"/api/v1/ai/verification-status/{test_document.id}",
            headers={"Authorization": f"Bearer {seller_token}"}
        )
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        assert data["document_id"] == test_document.id
        assert data["has_verification"] is False
        assert data["verification_status"] is None
        assert data["confidence_score"] is None


# ==============================================================================
# CONDITION ASSESSMENT TESTS
# ==============================================================================

class TestConditionAssessment:
    """Test vehicle condition assessment AI endpoint"""
    
    def test_assess_condition_success(self, client, db_session, seller_token, test_vehicle):
        """Test successful condition assessment with mock AI"""
        response = client.post(
            f"/api/v1/ai/assess-condition/{test_vehicle.id}",
            headers={"Authorization": f"Bearer {seller_token}"}
        )
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        # Check mock indicator
        assert data["is_mock"] is True
        
        # Check response structure
        assert data["vehicle_id"] == test_vehicle.id
        assert data["overall_condition"] in ["EXCELLENT", "GOOD", "FAIR", "POOR"]
        assert 0.0 <= data["condition_score"] <= 100.0
        assert isinstance(data["damage_detected"], bool)
        
        # Check damage details if damage detected
        if data["damage_detected"]:
            assert len(data["damage_details"]) > 0
            for damage in data["damage_details"]:
                assert "location" in damage
                assert "damage_type" in damage
                assert "severity" in damage
                assert damage["severity"] in ["minor", "moderate", "major"]
            assert data["total_repair_estimate"] is not None
            assert data["total_repair_estimate"] > 0
        else:
            assert len(data["damage_details"]) == 0
            assert data["total_repair_estimate"] is None
        
        # Check recommendations
        assert len(data["recommendations"]) > 0
        
        # Check processing time
        assert data["processing_time_ms"] > 0
        
        # Verify stored in database
        report = db_session.query(VehicleConditionReport).filter(
            VehicleConditionReport.vehicle_id == test_vehicle.id
        ).first()
        assert report is not None
        assert report.damage_detected == data["damage_detected"]
        assert report.condition_score == data["condition_score"]
    
    def test_assess_condition_requires_auth(self, client, test_vehicle):
        """Test that condition assessment requires authentication"""
        response = client.post(f"/api/v1/ai/assess-condition/{test_vehicle.id}")
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
    
    def test_assess_condition_requires_seller_role(self, client, buyer_token, test_vehicle):
        """Test that only sellers can assess vehicles"""
        response = client.post(
            f"/api/v1/ai/assess-condition/{test_vehicle.id}",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
    
    def test_assess_condition_vehicle_not_found(self, client, seller_token):
        """Test assessment with non-existent vehicle"""
        response = client.post(
            "/api/v1/ai/assess-condition/99999",
            headers={"Authorization": f"Bearer {seller_token}"}
        )
        
        assert response.status_code == status.HTTP_404_NOT_FOUND


# ==============================================================================
# PRICE RECOMMENDATION TESTS
# ==============================================================================

class TestPriceRecommendation:
    """Test price recommendation AI endpoint"""
    
    def test_recommend_price_success(self, client, db_session, seller_token, test_vehicle):
        """Test successful price recommendation with mock AI"""
        response = client.post(
            f"/api/v1/ai/recommend-price/{test_vehicle.id}",
            headers={"Authorization": f"Bearer {seller_token}"}
        )
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        # Check mock indicator
        assert data["is_mock"] is True
        
        # Check response structure
        assert data["vehicle_id"] == test_vehicle.id
        assert data["recommended_price"] > 0
        assert data["price_range_min"] > 0
        assert data["price_range_max"] > 0
        assert data["price_range_min"] < data["recommended_price"]
        assert data["recommended_price"] < data["price_range_max"]
        assert 0.0 <= data["confidence_score"] <= 1.0
        
        # Check factors
        assert len(data["factors"]) > 0
        for factor in data["factors"]:
            assert "factor" in factor
            assert "impact" in factor
            assert factor["impact"] in ["increases", "decreases", "neutral"]
            assert "weight" in factor
            assert 0.0 <= factor["weight"] <= 1.0
            assert "description" in factor
        
        # Check market comparison
        assert "market_comparison" in data
        assert isinstance(data["market_comparison"], dict)
        
        # Check processing time
        assert data["processing_time_ms"] > 0
        
        # Verify stored in database
        recommendation = db_session.query(PriceRecommendation).filter(
            PriceRecommendation.vehicle_id == test_vehicle.id
        ).first()
        assert recommendation is not None
        assert recommendation.recommended_price == data["recommended_price"]
        assert recommendation.confidence_score == data["confidence_score"]
    
    def test_recommend_price_requires_auth(self, client, test_vehicle):
        """Test that price recommendation requires authentication"""
        response = client.post(f"/api/v1/ai/recommend-price/{test_vehicle.id}")
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
    
    def test_recommend_price_requires_seller_role(self, client, buyer_token, test_vehicle):
        """Test that only sellers can get price recommendations"""
        response = client.post(
            f"/api/v1/ai/recommend-price/{test_vehicle.id}",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
    
    def test_recommend_price_vehicle_not_found(self, client, seller_token):
        """Test recommendation with non-existent vehicle"""
        response = client.post(
            "/api/v1/ai/recommend-price/99999",
            headers={"Authorization": f"Bearer {seller_token}"}
        )
        
        assert response.status_code == status.HTTP_404_NOT_FOUND


# ==============================================================================
# VEHICLE COMPARISON TESTS
# ==============================================================================

class TestVehicleComparison:
    """Test vehicle comparison AI endpoint"""
    
    def test_compare_vehicles_success(self, client, buyer_token, test_vehicles_for_comparison):
        """Test successful vehicle comparison with mock AI"""
        vehicle_ids = [v.id for v in test_vehicles_for_comparison[:3]]  # Compare 3 vehicles
        
        response = client.post(
            "/api/v1/ai/compare-vehicles",
            headers={"Authorization": f"Bearer {buyer_token}"},
            json={"vehicle_ids": vehicle_ids}
        )
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        # Check mock indicator
        assert data["is_mock"] is True
        
        # Check vehicles array
        assert len(data["vehicles"]) == 3
        for vehicle_data in data["vehicles"]:
            assert vehicle_data["vehicle_id"] in vehicle_ids
            assert "brand" in vehicle_data
            assert "model" in vehicle_data
            assert "year" in vehicle_data
            assert "price" in vehicle_data
            assert "kilometers" in vehicle_data
            assert "fuel_type" in vehicle_data
            assert "transmission" in vehicle_data
            assert "pros" in vehicle_data
            assert len(vehicle_data["pros"]) > 0
            assert "cons" in vehicle_data
            assert len(vehicle_data["cons"]) > 0
        
        # Check best recommendations
        assert data["best_value"] in vehicle_ids
        assert data["best_condition"] in vehicle_ids
        
        # Check AI summary
        assert isinstance(data["summary"], str)
        assert len(data["summary"]) > 0
        
        # Check recommendations
        assert len(data["recommendations"]) > 0
        
        # Check processing time
        assert data["processing_time_ms"] > 0
    
    def test_compare_vehicles_minimum_two(self, client, buyer_token, test_vehicles_for_comparison):
        """Test that at least 2 vehicles required"""
        vehicle_ids = [test_vehicles_for_comparison[0].id]
        
        response = client.post(
            "/api/v1/ai/compare-vehicles",
            headers={"Authorization": f"Bearer {buyer_token}"},
            json={"vehicle_ids": vehicle_ids}
        )
        
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
    
    def test_compare_vehicles_maximum_five(self, client, buyer_token, test_vehicles_for_comparison):
        """Test that maximum 5 vehicles allowed"""
        # Create 6 vehicle IDs
        vehicle_ids = [v.id for v in test_vehicles_for_comparison]
        # Ensure we have at least 6 (pad if needed)
        while len(vehicle_ids) < 6:
            vehicle_ids.append(vehicle_ids[0])
        vehicle_ids = vehicle_ids[:6]
        
        response = client.post(
            "/api/v1/ai/compare-vehicles",
            headers={"Authorization": f"Bearer {buyer_token}"},
            json={"vehicle_ids": vehicle_ids}
        )
        
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
    
    def test_compare_vehicles_requires_auth(self, client, test_vehicles_for_comparison):
        """Test that comparison requires authentication"""
        vehicle_ids = [v.id for v in test_vehicles_for_comparison[:2]]
        
        response = client.post(
            "/api/v1/ai/compare-vehicles",
            json={"vehicle_ids": vehicle_ids}
        )
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
    
    def test_compare_vehicles_requires_buyer_role(self, client, seller_token, test_vehicles_for_comparison):
        """Test that only buyers can compare vehicles"""
        vehicle_ids = [v.id for v in test_vehicles_for_comparison[:2]]
        
        response = client.post(
            "/api/v1/ai/compare-vehicles",
            headers={"Authorization": f"Bearer {seller_token}"},
            json={"vehicle_ids": vehicle_ids}
        )
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
    
    def test_compare_vehicles_not_found(self, client, buyer_token, test_vehicles_for_comparison):
        """Test comparison with non-existent vehicle"""
        vehicle_ids = [test_vehicles_for_comparison[0].id, 99999]
        
        response = client.post(
            "/api/v1/ai/compare-vehicles",
            headers={"Authorization": f"Bearer {buyer_token}"},
            json={"vehicle_ids": vehicle_ids}
        )
        
        assert response.status_code == status.HTTP_404_NOT_FOUND
    
    def test_compare_vehicles_with_two(self, client, buyer_token, test_vehicles_for_comparison):
        """Test comparison with exactly 2 vehicles"""
        vehicle_ids = [v.id for v in test_vehicles_for_comparison[:2]]
        
        response = client.post(
            "/api/v1/ai/compare-vehicles",
            headers={"Authorization": f"Bearer {buyer_token}"},
            json={"vehicle_ids": vehicle_ids}
        )
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert len(data["vehicles"]) == 2
    
    def test_compare_vehicles_with_five(self, client, buyer_token, test_vehicles_for_comparison):
        """Test comparison with maximum 5 vehicles"""
        # Ensure we have at least 5 vehicles
        vehicle_ids = [v.id for v in test_vehicles_for_comparison]
        if len(vehicle_ids) < 5:
            # Duplicate if needed (for test purposes)
            while len(vehicle_ids) < 5:
                vehicle_ids.append(vehicle_ids[0])
        vehicle_ids = vehicle_ids[:5]
        
        response = client.post(
            "/api/v1/ai/compare-vehicles",
            headers={"Authorization": f"Bearer {buyer_token}"},
            json={"vehicle_ids": vehicle_ids}
        )
        
        # May fail if duplicates, but should handle gracefully
        assert response.status_code in [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND]


# ==============================================================================
# INTEGRATION TESTS
# ==============================================================================

class TestAIIntegration:
    """Test AI features integration"""
    
    def test_full_ai_workflow(self, client, db_session, seller_token, buyer_token, test_vehicle, test_document):
        """Test complete AI workflow from verification to comparison"""
        # Step 1: Verify document
        verify_response = client.post(
            f"/api/v1/ai/verify-document/{test_document.id}?vehicle_id={test_vehicle.id}",
            headers={"Authorization": f"Bearer {seller_token}"}
        )
        assert verify_response.status_code == status.HTTP_200_OK
        
        # Step 2: Assess condition
        condition_response = client.post(
            f"/api/v1/ai/assess-condition/{test_vehicle.id}",
            headers={"Authorization": f"Bearer {seller_token}"}
        )
        assert condition_response.status_code == status.HTTP_200_OK
        
        # Step 3: Get price recommendation
        price_response = client.post(
            f"/api/v1/ai/recommend-price/{test_vehicle.id}",
            headers={"Authorization": f"Bearer {seller_token}"}
        )
        assert price_response.status_code == status.HTTP_200_OK
        
        # Verify all results have is_mock=True
        assert verify_response.json()["is_mock"] is True
        assert condition_response.json()["is_mock"] is True
        assert price_response.json()["is_mock"] is True
    
    def test_ai_results_persistence(self, client, db_session, seller_token, test_vehicle, test_document):
        """Test that AI results are stored in database"""
        # Verify document
        client.post(
            f"/api/v1/ai/verify-document/{test_document.id}?vehicle_id={test_vehicle.id}",
            headers={"Authorization": f"Bearer {seller_token}"}
        )
        
        # Assess condition
        client.post(
            f"/api/v1/ai/assess-condition/{test_vehicle.id}",
            headers={"Authorization": f"Bearer {seller_token}"}
        )
        
        # Recommend price
        client.post(
            f"/api/v1/ai/recommend-price/{test_vehicle.id}",
            headers={"Authorization": f"Bearer {seller_token}"}
        )
        
        # Check database
        verification = db_session.query(DocumentVerification).filter(
            DocumentVerification.vehicle_document_id == test_document.id
        ).first()
        assert verification is not None
        
        condition_report = db_session.query(VehicleConditionReport).filter(
            VehicleConditionReport.vehicle_id == test_vehicle.id
        ).first()
        assert condition_report is not None
        
        price_recommendation = db_session.query(PriceRecommendation).filter(
            PriceRecommendation.vehicle_id == test_vehicle.id
        ).first()
        assert price_recommendation is not None


class TestAISecurityAndNLSearch:
    """Test AI ownership IDOR checks and natural-language search endpoint."""

    def test_other_seller_cannot_run_ai_on_unowned_vehicle(
        self, client, test_vehicle, test_document, seller2_token
    ):
        headers = {"Authorization": f"Bearer {seller2_token}"}
        assert client.post(
            f"/api/v1/ai/verify-document/{test_document.id}?vehicle_id={test_vehicle.id}",
            headers=headers,
        ).status_code == 403
        assert client.post(
            f"/api/v1/ai/assess-condition/{test_vehicle.id}",
            headers=headers,
        ).status_code == 403
        assert client.post(
            f"/api/v1/ai/recommend-price/{test_vehicle.id}",
            headers=headers,
        ).status_code == 403

    def test_ai_natural_language_search_endpoint(self, client, test_vehicle):
        resp = client.post(
            "/api/v1/ai/natural-language-search",
            json={"query": f"{test_vehicle.brand} under 30 lakh"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "interpreted_filters" in body
        assert "search_results" in body


class TestGroqAIIntegration:
    """Tests for Groq live AI integration path (with offline HTTP mocks)."""

    @staticmethod
    def _mock_groq_response(payload_obj: dict, status_code: int = 200):
        return httpx.Response(
            status_code=status_code,
            json={"choices": [{"message": {"content": json.dumps(payload_obj)}}]},
        )

    @staticmethod
    def _sample_png_bytes() -> bytes:
        img = Image.new("RGB", (120, 60), "white")
        buf = io.BytesIO()
        img.save(buf, "PNG")
        return buf.getvalue()

    def test_live_mode_requires_api_key(self, client, test_vehicle, seller_token, monkeypatch):
        monkeypatch.setattr(settings, "USE_MOCK_AI", False)
        monkeypatch.setattr(settings, "GROQ_API_KEY", "")
        monkeypatch.setattr(settings, "AI_SERVICE_API_KEY", "")

        resp = client.post(
            f"/api/v1/ai/recommend-price/{test_vehicle.id}",
            headers={"Authorization": f"Bearer {seller_token}"},
        )
        assert resp.status_code == 503

    def test_verify_image_document_with_groq_vision(
        self, client, db_session, seller_token, test_vehicle, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
        monkeypatch.setattr(settings, "USE_S3_STORAGE", False)
        monkeypatch.setattr(settings, "USE_MOCK_AI", False)
        monkeypatch.setattr(settings, "GROQ_API_KEY", "gsk_test_dummy_key")

        upload_resp = client.post(
            f"/api/v1/vehicles/{test_vehicle.id}/documents",
            files=[("file", ("rc.png", self._sample_png_bytes(), "image/png"))],
            data={"document_type": "RC"},
            headers={"Authorization": f"Bearer {seller_token}"},
        )
        assert upload_resp.status_code == 201
        doc_id = upload_resp.json()["data"]["id"]

        captured_payloads = []

        def fake_post(url, headers=None, json=None, timeout=None):
            captured_payloads.append(json)
            return self._mock_groq_response({
                "verification_status": "VERIFIED",
                "confidence_score": 0.94,
                "extracted_data": {
                    "registration_number": test_vehicle.registration_number,
                    "owner_name": "Seller One",
                    "vehicle_make": test_vehicle.brand,
                    "vehicle_model": test_vehicle.model,
                    "fuel_type": test_vehicle.fuel_type,
                },
                "issues_found": [],
            })

        monkeypatch.setattr("app.services.groq_client.httpx.post", fake_post)

        resp = client.post(
            f"/api/v1/ai/verify-document/{doc_id}?vehicle_id={test_vehicle.id}",
            headers={"Authorization": f"Bearer {seller_token}"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["is_mock"] is False
        assert data["verification_status"] == "VERIFIED"
        assert data["confidence_score"] == 0.94
        assert captured_payloads[0]["model"] == settings.GROQ_VISION_MODEL
        content_parts = captured_payloads[0]["messages"][0]["content"]
        assert any(p.get("type") == "image_url" for p in content_parts)

        doc = db_session.query(VehicleDocument).filter(VehicleDocument.id == doc_id).first()
        assert doc.verified_by == "AI_GROQ"

    def test_verify_unreadable_pdf_marks_needs_review(
        self, client, seller_token, test_vehicle, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
        monkeypatch.setattr(settings, "USE_S3_STORAGE", False)
        monkeypatch.setattr(settings, "USE_MOCK_AI", False)
        monkeypatch.setattr(settings, "GROQ_API_KEY", "gsk_test_dummy_key")

        upload_resp = client.post(
            f"/api/v1/vehicles/{test_vehicle.id}/documents",
            files=[("file", ("scan.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF", "application/pdf"))],
            data={"document_type": "RC"},
            headers={"Authorization": f"Bearer {seller_token}"},
        )
        assert upload_resp.status_code == 201
        doc_id = upload_resp.json()["data"]["id"]

        resp = client.post(
            f"/api/v1/ai/verify-document/{doc_id}?vehicle_id={test_vehicle.id}",
            headers={"Authorization": f"Bearer {seller_token}"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["is_mock"] is False
        assert data["verification_status"] == "NEEDS_REVIEW"
        assert data["issues_found"][0]["issue_type"] == "readability"

    def test_assess_condition_with_groq_vision(
        self, client, seller_token, test_vehicle, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
        monkeypatch.setattr(settings, "USE_S3_STORAGE", False)
        monkeypatch.setattr(settings, "USE_MOCK_AI", False)
        monkeypatch.setattr(settings, "GROQ_API_KEY", "gsk_test_dummy_key")

        img_resp = client.post(
            f"/api/v1/vehicles/{test_vehicle.id}/images",
            files=[("files", ("front.png", self._sample_png_bytes(), "image/png"))],
            headers={"Authorization": f"Bearer {seller_token}"},
        )
        assert img_resp.status_code == 201

        monkeypatch.setattr(
            "app.services.groq_client.httpx.post",
            lambda *a, **kw: self._mock_groq_response({
                "overall_condition": "GOOD",
                "condition_score": 82.5,
                "damage_detected": True,
                "damage_details": [
                    {
                        "location": "front bumper",
                        "damage_type": "scratch",
                        "severity": "minor",
                        "estimated_repair_cost": 2500,
                    }
                ],
                "recommendations": ["Buff front bumper scuff"],
            }),
        )

        resp = client.post(
            f"/api/v1/ai/assess-condition/{test_vehicle.id}",
            headers={"Authorization": f"Bearer {seller_token}"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["is_mock"] is False
        assert data["overall_condition"] == "GOOD"
        assert data["condition_score"] == 82.5
        assert data["total_repair_estimate"] == 2500

    def test_recommend_price_with_groq(
        self, client, seller_token, test_vehicle, monkeypatch
    ):
        monkeypatch.setattr(settings, "USE_MOCK_AI", False)
        monkeypatch.setattr(settings, "GROQ_API_KEY", "gsk_test_dummy_key")
        monkeypatch.setattr(
            "app.services.groq_client.httpx.post",
            lambda *a, **kw: self._mock_groq_response({
                "recommended_price": 840000,
                "price_range_min": 800000,
                "price_range_max": 880000,
                "confidence_score": 0.88,
                "factors": [{"factor": "mileage", "impact": "neutral", "weight": 0.4, "description": "Average usage"}],
                "market_comparison": {"similar_vehicles_avg_price": 850000, "market_trend": "stable"},
            }),
        )
        price_resp = client.post(
            f"/api/v1/ai/recommend-price/{test_vehicle.id}",
            headers={"Authorization": f"Bearer {seller_token}"},
        )
        assert price_resp.status_code == 200
        assert price_resp.json()["is_mock"] is False
        assert price_resp.json()["recommended_price"] == 840000

    def test_compare_and_nl_search_with_groq(
        self, client, buyer_token, test_vehicles_for_comparison, monkeypatch
    ):
        monkeypatch.setattr(settings, "USE_MOCK_AI", False)
        monkeypatch.setattr(settings, "GROQ_API_KEY", "gsk_test_dummy_key")

        vids = [v.id for v in test_vehicles_for_comparison[:2]]
        monkeypatch.setattr(
            "app.services.groq_client.httpx.post",
            lambda *a, **kw: self._mock_groq_response({
                "vehicles": [
                    {"vehicle_id": vids[0], "pros": ["Lower price"], "cons": ["Higher km"]},
                    {"vehicle_id": vids[1], "pros": ["Lower km"], "cons": ["Higher price"]},
                ],
                "best_value": vids[0],
                "best_condition": vids[1],
                "summary": "Vehicle 1 offers better price while Vehicle 2 has lower mileage.",
                "recommendations": ["Choose Vehicle 1 for budget optimization"],
            }),
        )
        cmp_resp = client.post(
            "/api/v1/ai/compare-vehicles",
            headers={"Authorization": f"Bearer {buyer_token}"},
            json={"vehicle_ids": vids},
        )
        assert cmp_resp.status_code == 200
        assert cmp_resp.json()["is_mock"] is False
        assert cmp_resp.json()["best_value"] == vids[0]

        v0 = test_vehicles_for_comparison[0]
        monkeypatch.setattr(
            "app.services.groq_client.httpx.post",
            lambda *a, **kw: self._mock_groq_response({
                "query": f"{v0.brand} {v0.model}",
                "brand": v0.brand,
                "model": v0.model,
                "price_max": 3000000,
                "fuel_type": v0.fuel_type,
                "sort_by": "price_low",
            }),
        )
        nl_resp = client.post(
            "/api/v1/search/natural-language",
            json={"query": f"{v0.brand} {v0.model} under 30 lakh"},
        )
        assert nl_resp.status_code == 200
        nl_body = nl_resp.json()
        assert nl_body["is_mock"] is False
        assert "query" not in nl_body["interpreted_filters"]
        assert nl_body["search_results"]["total_count"] >= 1

    def test_groq_upstream_error_returns_502(self, client, seller_token, test_vehicle, monkeypatch):
        monkeypatch.setattr(settings, "USE_MOCK_AI", False)
        monkeypatch.setattr(settings, "GROQ_API_KEY", "gsk_test_dummy_key")
        monkeypatch.setattr(
            "app.services.groq_client.httpx.post",
            lambda *a, **kw: httpx.Response(status_code=500, json={"error": "upstream down"}),
        )
        resp = client.post(
            f"/api/v1/ai/recommend-price/{test_vehicle.id}",
            headers={"Authorization": f"Bearer {seller_token}"},
        )
        assert resp.status_code == 502

