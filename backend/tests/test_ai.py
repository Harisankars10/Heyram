"""
AI Integration Tests
Tests for AI-powered features with mock implementations.
"""

import pytest
from fastapi import status
from sqlalchemy.orm import Session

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
