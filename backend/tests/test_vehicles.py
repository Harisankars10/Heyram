"""
Vehicle Tests

Comprehensive tests for vehicle listing management.
"""

import pytest
from datetime import datetime
from decimal import Decimal

from app.models.user import User, UserRole
from app.models.seller import SellerProfile, VerificationStatus
from app.models.vehicle import Vehicle, ListingStatus, FuelType, TransmissionType
from app.core.security import hash_password, create_access_token


@pytest.fixture
def seller_user(db_session):
    """Create a seller user with profile."""
    user = User(
        email="vehicle_seller@test.com",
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
def seller_token(seller_user):
    """Generate JWT token for seller."""
    return create_access_token(
        data={
            "user_id": seller_user.id,
            "email": seller_user.email,
            "role": seller_user.role
        }
    )


@pytest.fixture
def seller_headers(seller_token):
    """HTTP headers with seller authentication."""
    return {"Authorization": f"Bearer {seller_token}"}


# ==================== VEHICLE CREATE TESTS ====================

class TestVehicleCreate:
    """Test vehicle creation."""
    
    def test_create_vehicle_success(self, client, seller_headers):
        """Test creating a vehicle successfully."""
        vehicle_data = {
            "brand": "Toyota",
            "model": "Innova",
            "variant": "GX 8 STR",
            "manufacturing_year": 2020,
            "registration_year": 2020,
            "registration_number": "MH12AB1234",
            "fuel_type": "DIESEL",
            "transmission": "MANUAL",
            "kilometers_driven": 45000,
            "num_owners": 1,
            "color": "Silver",
            "selling_price": 1850000,
            "location": "Mumbai, Andheri West",
            "engine_condition": "EXCELLENT",
            "description": "Well-maintained vehicle"
        }
        
        response = client.post(
            "/api/v1/vehicles/",
            json=vehicle_data,
            headers=seller_headers
        )
        
        assert response.status_code == 201
        data = response.json()
        assert data["success"] is True
        assert data["data"]["brand"] == "Toyota"
        assert data["data"]["listing_status"] == "DRAFT"
        assert data["data"]["seller_name"] == "Test Seller"
    
    def test_create_vehicle_requires_auth(self, client):
        """Test that authentication is required."""
        vehicle_data = {
            "brand": "Toyota",
            "model": "Innova",
            "manufacturing_year": 2020,
            "registration_year": 2020,
            "fuel_type": "DIESEL",
            "transmission": "MANUAL",
            "kilometers_driven": 45000,
            "num_owners": 1,
            "selling_price": 1850000,
            "location": "Mumbai"
        }
        
        response = client.post("/api/v1/vehicles/", json=vehicle_data)
        assert response.status_code in [401, 403]
    
    def test_create_vehicle_duplicate_registration(self, client, seller_user, seller_headers, db_session):
        """Test duplicate registration number rejection."""
        # Create first vehicle
        profile = db_session.query(SellerProfile).filter(
            SellerProfile.user_id == seller_user.id
        ).first()
        
        vehicle1 = Vehicle(
            seller_id=profile.id,
            brand="Honda",
            model="City",
            manufacturing_year=2021,
            registration_year=2021,
            registration_number="MH12CD5678",
            fuel_type=FuelType.PETROL,
            transmission=TransmissionType.MANUAL,
            kilometers_driven=30000,
            num_owners=1,
            selling_price=Decimal("1200000"),
            location="Mumbai",
            listing_status=ListingStatus.ACTIVE
        )
        db_session.add(vehicle1)
        db_session.commit()
        
        # Try to create second vehicle with same registration
        vehicle_data = {
            "brand": "Maruti",
            "model": "Swift",
            "manufacturing_year": 2022,
            "registration_year": 2022,
            "registration_number": "MH12CD5678",  # Duplicate
            "fuel_type": "PETROL",
            "transmission": "MANUAL",
            "kilometers_driven": 10000,
            "num_owners": 1,
            "selling_price": 650000,
            "location": "Mumbai"
        }
        
        response = client.post(
            "/api/v1/vehicles/",
            json=vehicle_data,
            headers=seller_headers
        )
        
        assert response.status_code == 409  # Conflict
    
    def test_create_vehicle_validation(self, client, seller_headers):
        """Test input validation."""
        # Invalid: registration_year < manufacturing_year
        vehicle_data = {
            "brand": "Toyota",
            "model": "Innova",
            "manufacturing_year": 2020,
            "registration_year": 2019,  # Invalid
            "fuel_type": "DIESEL",
            "transmission": "MANUAL",
            "kilometers_driven": 45000,
            "num_owners": 1,
            "selling_price": 1850000,
            "location": "Mumbai"
        }
        
        response = client.post(
            "/api/v1/vehicles/",
            json=vehicle_data,
            headers=seller_headers
        )
        
        assert response.status_code == 422  # Validation error


# ==================== VEHICLE READ TESTS ====================

class TestVehicleRead:
    """Test vehicle retrieval."""
    
    def test_get_vehicle_public_active(self, client, seller_user, db_session):
        """Test public can view ACTIVE listings."""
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
        
        # Public access (no auth)
        response = client.get(f"/api/v1/vehicles/{vehicle.id}")
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["brand"] == "Toyota"
    
    def test_get_vehicle_public_cannot_view_draft(self, client, seller_user, db_session):
        """Test public cannot view DRAFT listings."""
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
            listing_status=ListingStatus.DRAFT
        )
        db_session.add(vehicle)
        db_session.commit()
        
        # Public access (no auth)
        response = client.get(f"/api/v1/vehicles/{vehicle.id}")
        
        assert response.status_code == 404  # Not found
    
    def test_get_vehicle_owner_can_view_draft(self, client, seller_user, seller_headers, db_session):
        """Test owner can view their DRAFT listings."""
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
            listing_status=ListingStatus.DRAFT
        )
        db_session.add(vehicle)
        db_session.commit()
        
        # Owner access
        response = client.get(
            f"/api/v1/vehicles/{vehicle.id}",
            headers=seller_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["data"]["listing_status"] == "DRAFT"
    
    def test_get_seller_vehicles(self, client, seller_user, seller_headers, db_session):
        """Test getting all seller's vehicles."""
        profile = db_session.query(SellerProfile).filter(
            SellerProfile.user_id == seller_user.id
        ).first()
        
        # Create multiple vehicles
        for i in range(3):
            vehicle = Vehicle(
                seller_id=profile.id,
                brand=f"Brand{i}",
                model=f"Model{i}",
                manufacturing_year=2020,
                registration_year=2020,
                fuel_type=FuelType.PETROL,
                transmission=TransmissionType.MANUAL,
                kilometers_driven=10000,
                num_owners=1,
                selling_price=Decimal("1000000"),
                location="Mumbai",
                listing_status=ListingStatus.DRAFT if i == 0 else ListingStatus.ACTIVE
            )
            db_session.add(vehicle)
        db_session.commit()
        
        response = client.get(
            "/api/v1/vehicles/seller/my-vehicles",
            headers=seller_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["data"]["total_count"] == 3


# ==================== VEHICLE UPDATE TESTS ====================

class TestVehicleUpdate:
    """Test vehicle updates."""
    
    def test_update_vehicle_success(self, client, seller_user, seller_headers, db_session):
        """Test updating a vehicle."""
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
            listing_status=ListingStatus.DRAFT
        )
        db_session.add(vehicle)
        db_session.commit()
        
        # Update price
        update_data = {"selling_price": 1800000}
        
        response = client.put(
            f"/api/v1/vehicles/{vehicle.id}",
            json=update_data,
            headers=seller_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert float(data["data"]["selling_price"]) == 1800000
        assert data["data"]["brand"] == "Toyota"  # Unchanged
    
    def test_update_vehicle_not_owner(self, client, seller_user, db_session):
        """Test cannot update another seller's vehicle."""
        # Create another seller
        other_user = User(
            email="other@test.com",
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
        db_session.flush()
        
        vehicle = Vehicle(
            seller_id=other_profile.id,
            brand="Honda",
            model="City",
            manufacturing_year=2021,
            registration_year=2021,
            fuel_type=FuelType.PETROL,
            transmission=TransmissionType.MANUAL,
            kilometers_driven=30000,
            num_owners=1,
            selling_price=Decimal("1200000"),
            location="Delhi",
            listing_status=ListingStatus.DRAFT
        )
        db_session.add(vehicle)
        db_session.commit()
        
        # Try to update with first seller's token
        seller1_token = create_access_token(
            data={"user_id": seller_user.id, "email": seller_user.email, "role": "SELLER"}
        )
        headers = {"Authorization": f"Bearer {seller1_token}"}
        
        update_data = {"selling_price": 1100000}
        response = client.put(
            f"/api/v1/vehicles/{vehicle.id}",
            json=update_data,
            headers=headers
        )
        
        assert response.status_code == 403  # Forbidden
    
    def test_update_vehicle_sold_blocked(self, client, seller_user, seller_headers, db_session):
        """Test cannot update SOLD vehicle."""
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
            listing_status=ListingStatus.SOLD
        )
        db_session.add(vehicle)
        db_session.commit()
        
        update_data = {"selling_price": 1800000}
        response = client.put(
            f"/api/v1/vehicles/{vehicle.id}",
            json=update_data,
            headers=seller_headers
        )
        
        assert response.status_code == 400  # Bad request


# ==================== VEHICLE STATUS TESTS ====================

class TestVehicleStatus:
    """Test vehicle status changes."""
    
    def test_change_status_draft_to_pending(self, client, seller_user, seller_headers, db_session):
        """Test changing status from DRAFT to PENDING_VERIFICATION."""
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
            listing_status=ListingStatus.DRAFT
        )
        db_session.add(vehicle)
        db_session.commit()
        
        status_data = {
            "new_status": "PENDING_VERIFICATION",
            "reason": "Submitting for verification"
        }
        
        response = client.patch(
            f"/api/v1/vehicles/{vehicle.id}/status",
            json=status_data,
            headers=seller_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["data"]["listing_status"] == "PENDING_VERIFICATION"
        assert data["data"]["submitted_at"] is not None
    
    def test_change_status_invalid_transition(self, client, seller_user, seller_headers, db_session):
        """Test invalid status transition is rejected."""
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
            listing_status=ListingStatus.DRAFT
        )
        db_session.add(vehicle)
        db_session.commit()
        
        # Try invalid transition: DRAFT → ACTIVE (not allowed for seller)
        status_data = {
            "new_status": "ACTIVE",
            "reason": "Invalid transition"
        }
        
        response = client.patch(
            f"/api/v1/vehicles/{vehicle.id}/status",
            json=status_data,
            headers=seller_headers
        )
        
        assert response.status_code == 400  # Bad request


# ==================== VEHICLE DELETE TESTS ====================

class TestVehicleDelete:
    """Test vehicle deletion."""
    
    def test_delete_vehicle_draft(self, client, seller_user, seller_headers, db_session):
        """Test deleting DRAFT vehicle."""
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
            listing_status=ListingStatus.DRAFT
        )
        db_session.add(vehicle)
        db_session.commit()
        vehicle_id = vehicle.id
        
        response = client.delete(
            f"/api/v1/vehicles/{vehicle_id}",
            headers=seller_headers
        )
        
        assert response.status_code == 200
        
        # Verify deletion
        deleted = db_session.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
        assert deleted is None
    
    def test_delete_vehicle_active_blocked(self, client, seller_user, seller_headers, db_session):
        """Test cannot delete ACTIVE vehicle."""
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
        
        response = client.delete(
            f"/api/v1/vehicles/{vehicle.id}",
            headers=seller_headers
        )
        
        assert response.status_code == 400  # Bad request

