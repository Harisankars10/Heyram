"""
Tests for Favourites (Saved Vehicles) Feature

Tests saved vehicles functionality:
- Save/unsave vehicles
- Get saved vehicles list
- Duplicate prevention
- Status awareness
- Authorization
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.user import User, UserRole
from app.models.seller import SellerProfile
from app.models.buyer import BuyerProfile
from app.models.vehicle import Vehicle, ListingStatus
from app.models.subscription import SavedVehicle


class TestSaveVehicle:
    """Test saving vehicles to favourites"""
    
    def test_save_active_vehicle_success(
        self,
        client: TestClient,
        buyer_token: str,
        test_vehicle: Vehicle
    ):
        """Buyer can save an ACTIVE vehicle"""
        vehicle_id = test_vehicle.id
        
        response = client.post(
            f"/api/v1/favourites/{vehicle_id}",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        assert response.status_code == 201
        data = response.json()
        assert data["success"] is True
        assert data["message"] == "Vehicle saved to favourites"
        assert data["vehicle_id"] == vehicle_id
    
    def test_save_nonexistent_vehicle(
        self,
        client: TestClient,
        buyer_token: str
    ):
        """Cannot save a vehicle that doesn't exist"""
        response = client.post(
            "/api/v1/favourites/99999",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()
    
    def test_save_duplicate_vehicle(
        self,
        client: TestClient,
        buyer_token: str,
        test_vehicle: Vehicle
    ):
        """Cannot save the same vehicle twice"""
        vehicle_id = test_vehicle.id
        
        # First save - success
        response = client.post(
            f"/api/v1/favourites/{vehicle_id}",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        assert response.status_code == 201
        
        # Second save - conflict
        response = client.post(
            f"/api/v1/favourites/{vehicle_id}",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        assert response.status_code == 409
        assert "already saved" in response.json()["detail"].lower()
    
    def test_save_draft_vehicle_rejected(
        self,
        db_session: Session,
        client: TestClient,
        buyer_token: str,
        test_vehicle: Vehicle
    ):
        """Cannot save a vehicle in DRAFT status"""
        # Change vehicle to DRAFT
        test_vehicle.listing_status = ListingStatus.DRAFT
        db_session.commit()
        
        response = client.post(
            f"/api/v1/favourites/{test_vehicle.id}",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        assert response.status_code == 400
        assert "ACTIVE" in response.json()["detail"]
    
    def test_save_requires_buyer_role(
        self,
        client: TestClient,
        seller_token: str,
        test_vehicle: Vehicle
    ):
        """Only buyers can save vehicles"""
        vehicle_id = test_vehicle.id
        
        response = client.post(
            f"/api/v1/favourites/{vehicle_id}",
            headers={"Authorization": f"Bearer {seller_token}"}
        )
        
        assert response.status_code == 403
        assert "buyer" in response.json()["detail"].lower()


class TestGetSavedVehicles:
    """Test retrieving saved vehicles list"""
    
    def test_get_empty_saved_list(
        self,
        client: TestClient,
        buyer_token: str
    ):
        """Returns empty list when no vehicles saved"""
        response = client.get(
            "/api/v1/favourites/",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["saved_vehicles"] == []
        assert data["total_count"] == 0
    
    def test_get_saved_vehicles_with_data(
        self,
        db_session: Session,
        client: TestClient,
        buyer_token: str,
        test_vehicle: Vehicle
    ):
        """Returns saved vehicles with correct data"""
        vehicle_id = test_vehicle.id
        
        # Save vehicle first
        response = client.post(
            f"/api/v1/favourites/{vehicle_id}",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        assert response.status_code == 201
        
        # Get saved vehicles
        response = client.get(
            "/api/v1/favourites/",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["total_count"] == 1
        assert len(data["saved_vehicles"]) == 1
        
        saved = data["saved_vehicles"][0]
        assert saved["vehicle_id"] == vehicle_id
        assert saved["brand"] == "Maruti Suzuki"
        assert saved["model"] == "Swift"
        assert saved["listing_status"] == "ACTIVE"
        assert "saved_at" in saved
        
        # Contact info should NOT be present
        assert "phone" not in saved
        assert "email" not in saved
    
    def test_saved_vehicles_show_status_changes(
        self,
        db_session: Session,
        client: TestClient,
        buyer_token: str,
        test_vehicle: Vehicle
    ):
        """Saved vehicles show current status even if changed"""
        # Save vehicle when ACTIVE
        response = client.post(
            f"/api/v1/favourites/{test_vehicle.id}",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        assert response.status_code == 201
        
        # Change vehicle status to SOLD
        test_vehicle.listing_status = ListingStatus.SOLD
        db_session.commit()
        
        # Get saved vehicles - should show SOLD status
        response = client.get(
            "/api/v1/favourites/",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["total_count"] == 1
        saved = data["saved_vehicles"][0]
        assert saved["listing_status"] == "SOLD"  # Shows updated status
    
    def test_get_saved_requires_buyer_role(
        self,
        client: TestClient,
        seller_token: str
    ):
        """Only buyers can get saved vehicles"""
        response = client.get(
            "/api/v1/favourites/",
            headers={"Authorization": f"Bearer {seller_token}"}
        )
        
        assert response.status_code == 403
        assert "buyer" in response.json()["detail"].lower()


class TestRemoveSavedVehicle:
    """Test removing vehicles from favourites"""
    
    def test_remove_saved_vehicle_success(
        self,
        client: TestClient,
        buyer_token: str,
        test_vehicle: Vehicle
    ):
        """Can remove a saved vehicle"""
        vehicle_id = test_vehicle.id
        
        # Save vehicle first
        response = client.post(
            f"/api/v1/favourites/{vehicle_id}",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        assert response.status_code == 201
        
        # Remove vehicle
        response = client.delete(
            f"/api/v1/favourites/{vehicle_id}",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["message"] == "Vehicle removed from favourites"
        
        # Verify removed from list
        response = client.get(
            "/api/v1/favourites/",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        assert response.json()["total_count"] == 0
    
    def test_remove_not_saved_vehicle(
        self,
        client: TestClient,
        buyer_token: str,
        test_vehicle: Vehicle
    ):
        """Cannot remove a vehicle not in saved list"""
        vehicle_id = test_vehicle.id
        
        response = client.delete(
            f"/api/v1/favourites/{vehicle_id}",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()
    
    def test_remove_requires_buyer_role(
        self,
        client: TestClient,
        seller_token: str,
        test_vehicle: Vehicle
    ):
        """Only buyers can remove saved vehicles"""
        vehicle_id = test_vehicle.id
        
        response = client.delete(
            f"/api/v1/favourites/{vehicle_id}",
            headers={"Authorization": f"Bearer {seller_token}"}
        )
        
        assert response.status_code == 403
        assert "buyer" in response.json()["detail"].lower()


class TestFavouritesIntegration:
    """Integration tests for favourites workflow"""
    
    def test_complete_save_unsave_workflow(
        self,
        client: TestClient,
        buyer_token: str,
        test_vehicle: Vehicle
    ):
        """Complete workflow: save → view → remove"""
        vehicle_id = test_vehicle.id
        
        # 1. Initially empty
        response = client.get(
            "/api/v1/favourites/",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        assert response.json()["total_count"] == 0
        
        # 2. Save vehicle
        response = client.post(
            f"/api/v1/favourites/{vehicle_id}",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        assert response.status_code == 201
        
        # 3. View in saved list
        response = client.get(
            "/api/v1/favourites/",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        assert response.json()["total_count"] == 1
        
        # 4. Remove from saved
        response = client.delete(
            f"/api/v1/favourites/{vehicle_id}",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        assert response.status_code == 200
        
        # 5. Empty again
        response = client.get(
            "/api/v1/favourites/",
            headers={"Authorization": f"Bearer {buyer_token}"}
        )
        assert response.json()["total_count"] == 0


"""
Interview Explanation - Favourites Tests:

1. **Test Structure**:
   - Fixtures: buyer_user, seller_with_active_vehicle
   - Test classes: TestSaveVehicle, TestGetSavedVehicles, TestRemoveSavedVehicle, TestFavouritesIntegration
   - Each class tests one aspect of functionality

2. **Test Fixtures**:
   - buyer_user: Creates buyer, returns user + token
   - seller_with_active_vehicle: Creates seller + ACTIVE vehicle
   - Reusable across test classes

3. **Status Awareness Testing**:
   - test_saved_vehicles_show_status_changes: Saves ACTIVE, changes to SOLD, verifies SOLD shown
   - Business rule: Saved vehicles preserve history but show current status

4. **Duplicate Prevention**:
   - test_save_duplicate_vehicle: Tests unique constraint (buyer_id, vehicle_id)
   - Database constraint → IntegrityError → 409 Conflict

5. **Authorization Testing**:
   - test_save_requires_buyer_role: Seller cannot save (403)
   - test_get_saved_requires_buyer_role: Seller cannot view saved list (403)
   - require_buyer dependency enforced

6. **Contact Protection**:
   - test_get_saved_vehicles_with_data: Verifies NO phone/email in response
   - Only city/state shown (public location info)
   - Contact info requires subscription unlock (Phase 9)

7. **Edge Cases**:
   - Empty list handled (test_get_empty_saved_list)
   - Nonexistent vehicle rejected (test_save_nonexistent_vehicle)
   - Not saved vehicle cannot be removed (test_remove_not_saved_vehicle)
   - Only ACTIVE vehicles can be saved (test_save_draft_vehicle_rejected)

8. **Integration Test**:
   - test_complete_save_unsave_workflow: End-to-end flow
   - Verifies all endpoints work together
   - Real user journey: empty → save → view → remove → empty

9. **Why These Tests Matter**:
   - Proves duplicate prevention works
   - Validates authorization (role-based)
   - Confirms contact protection (security)
   - Tests business rules (ACTIVE only, status awareness)
   - Verifies integration (complete workflow)

10. **Test Coverage**:
    - Happy path: save, view, remove
    - Error cases: duplicate, not found, wrong status
    - Authorization: role checks
    - Security: contact info protection
"""
