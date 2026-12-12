"""
Profile Tests

Comprehensive tests for seller and buyer profile management.
"""

import json
import pytest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.models.user import User, UserRole
from app.models.seller import SellerProfile, VerificationStatus
from app.models.buyer import BuyerProfile
from app.models.vehicle import Vehicle, ListingStatus, FuelType, TransmissionType
from app.models.financial import SellerAdvance, MonthlyCharge, SellerBalance, PaymentStatus
from app.models.subscription import BuyerSubscription, UnlockedContact, SavedVehicle
from app.core.security import hash_password, create_access_token


@pytest.fixture
def seller_user(db_session):
    """Create a seller user with profile."""
    user = User(
        email="profile_seller@test.com",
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
        address="123 Test St",
        pincode="400001",
        verification_status=VerificationStatus.VERIFIED
    )
    db_session.add(profile)
    db_session.commit()
    db_session.refresh(user)
    
    return user


@pytest.fixture
def buyer_user(db_session):
    """Create a buyer user with profile."""
    user = User(
        email="profile_buyer@test.com",
        password_hash=hash_password("Test123456"),
        role=UserRole.BUYER,
        is_active=True,
        is_verified=True
    )
    db_session.add(user)
    db_session.flush()
    
    profile = BuyerProfile(
        user_id=user.id,
        full_name="Test Buyer",
        phone="9876543211",
        city="Mumbai",
        state="Maharashtra",
        preferences=json.dumps({
            "preferred_brands": "Toyota, Honda",
            "budget_min": 300000,
            "budget_max": 600000,
            "preferred_fuel_type": "PETROL",
        }),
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
def buyer_token(buyer_user):
    """Generate JWT token for buyer."""
    return create_access_token(
        data={
            "user_id": buyer_user.id,
            "email": buyer_user.email,
            "role": buyer_user.role
        }
    )


@pytest.fixture
def seller_headers(seller_token):
    """HTTP headers with seller authentication."""
    return {"Authorization": f"Bearer {seller_token}"}


@pytest.fixture
def buyer_headers(buyer_token):
    """HTTP headers with buyer authentication."""
    return {"Authorization": f"Bearer {buyer_token}"}


# ==================== SELLER PROFILE TESTS ====================

class TestSellerProfile:
    """Test seller profile operations."""
    
    def test_get_seller_profile_success(self, client, seller_headers):
        """Test getting seller's own profile."""
        response = client.get("/api/v1/sellers/profile", headers=seller_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["full_name"] == "Test Seller"
        assert data["data"]["phone"] == "9876543210"
        assert data["data"]["city"] == "Mumbai"
        assert data["data"]["verification_status"] == "VERIFIED"
    
    def test_get_seller_profile_requires_auth(self, client):
        """Test that authentication is required."""
        response = client.get("/api/v1/sellers/profile")
        assert response.status_code == 401
    
    def test_get_seller_profile_requires_seller_role(self, client, buyer_headers):
        """Test that buyer cannot access seller endpoints."""
        response = client.get("/api/v1/sellers/profile", headers=buyer_headers)
        assert response.status_code == 403
    
    def test_update_seller_profile_success(self, client, seller_headers):
        """Test updating seller profile."""
        update_data = {
            "full_name": "Updated Seller",
            "city": "Pune",
            "pincode": "411001"
        }
        
        response = client.put(
            "/api/v1/sellers/profile",
            json=update_data,
            headers=seller_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["full_name"] == "Updated Seller"
        assert data["data"]["city"] == "Pune"
        assert data["data"]["pincode"] == "411001"
        # Unchanged fields remain
        assert data["data"]["phone"] == "9876543210"
    
    def test_update_seller_profile_partial(self, client, seller_headers):
        """Test partial update (only some fields)."""
        update_data = {"city": "Delhi"}
        
        response = client.put(
            "/api/v1/sellers/profile",
            json=update_data,
            headers=seller_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["data"]["city"] == "Delhi"
        assert data["data"]["full_name"] == "Test Seller"  # Unchanged
    
    def test_update_seller_profile_validation(self, client, seller_headers):
        """Test validation on update."""
        # Invalid phone (too short)
        update_data = {"phone": "123"}
        
        response = client.put(
            "/api/v1/sellers/profile",
            json=update_data,
            headers=seller_headers
        )
        
        assert response.status_code == 422  # Validation error


class TestSellerVehicles:
    """Test seller vehicle listing."""
    
    def test_get_seller_vehicles_empty(self, client, seller_headers):
        """Test getting vehicles when seller has none."""
        response = client.get("/api/v1/sellers/vehicles", headers=seller_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["total_count"] == 0
        assert data["data"]["vehicles"] == []
    
    def test_get_seller_vehicles_with_data(self, client, seller_user, seller_headers, db_session):
        """Test getting vehicles when seller has listings."""
        profile = db_session.query(SellerProfile).filter(
            SellerProfile.user_id == seller_user.id
        ).first()
        
        vehicle1 = Vehicle(
            seller_id=profile.id,
            brand="Toyota",
            model="Innova",
            variant="GX 8 STR",
            manufacturing_year=2020,
            registration_year=2020,
            fuel_type=FuelType.DIESEL,
            transmission=TransmissionType.MANUAL,
            kilometers_driven=45000,
            num_owners=1,
            location="Mumbai",
            selling_price=Decimal("1850000"),
            listing_status=ListingStatus.ACTIVE
        )
        vehicle2 = Vehicle(
            seller_id=profile.id,
            brand="Honda",
            model="City",
            manufacturing_year=2021,
            registration_year=2021,
            fuel_type=FuelType.PETROL,
            transmission=TransmissionType.AUTOMATIC,
            kilometers_driven=20000,
            num_owners=1,
            location="Mumbai",
            selling_price=Decimal("1200000"),
            listing_status=ListingStatus.DRAFT
        )
        db_session.add_all([vehicle1, vehicle2])
        db_session.commit()
        
        response = client.get("/api/v1/sellers/vehicles", headers=seller_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["total_count"] == 2
        assert len(data["data"]["vehicles"]) == 2
        
        vehicle_brands = [v["brand"] for v in data["data"]["vehicles"]]
        assert "Toyota" in vehicle_brands
        assert "Honda" in vehicle_brands


class TestSellerFinancials:
    """Test seller financial operations."""
    
    def test_get_financial_summary_no_vehicles(self, client, seller_headers):
        """Test financial summary with no vehicles."""
        response = client.get("/api/v1/sellers/financial-summary", headers=seller_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["total_vehicles"] == 0
        assert float(data["data"]["total_advance_paid"]) == 0.0
        assert float(data["data"]["total_monthly_charges"]) == 0.0
    
    def test_get_financial_summary_with_data(
        self, client, seller_user, seller_headers, db_session
    ):
        """Test financial summary with vehicle and payments."""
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
            kilometers_driven=35000,
            num_owners=1,
            location="Mumbai",
            selling_price=Decimal("1000000"),
            listing_status=ListingStatus.ACTIVE
        )
        db_session.add(vehicle)
        db_session.flush()
        
        advance = SellerAdvance(
            vehicle_id=vehicle.id,
            seller_id=profile.id,
            advance_percentage=10,
            selling_price=Decimal("1000000"),
            advance_amount=Decimal("100000"),
            payment_status=PaymentStatus.COMPLETED,
        )
        db_session.add(advance)
        
        charge = MonthlyCharge(
            vehicle_id=vehicle.id,
            seller_id=profile.id,
            charge_amount=Decimal("10000"),
            charge_basis="SELLING_PRICE",
            charge_month=1,
            charge_year=2024
        )
        db_session.add(charge)
        
        balance = SellerBalance(
            vehicle_id=vehicle.id,
            seller_id=profile.id,
            initial_advance=Decimal("100000"),
            total_deductions=Decimal("10000"),
            remaining_balance=Decimal("90000")
        )
        db_session.add(balance)
        db_session.commit()
        
        response = client.get("/api/v1/sellers/financial-summary", headers=seller_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["total_vehicles"] == 1
        assert float(data["data"]["total_advance_paid"]) == 100000.0
        assert float(data["data"]["total_monthly_charges"]) == 10000.0
        assert float(data["data"]["total_current_balance"]) == 90000.0
        assert data["data"]["active_vehicles"] == 1
    
    def test_get_vehicle_balance_success(
        self, client, seller_user, seller_headers, db_session
    ):
        """Test getting balance for specific vehicle."""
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
            kilometers_driven=35000,
            num_owners=1,
            location="Mumbai",
            selling_price=Decimal("1000000"),
            listing_status=ListingStatus.ACTIVE
        )
        db_session.add(vehicle)
        db_session.flush()
        
        advance = SellerAdvance(
            vehicle_id=vehicle.id,
            seller_id=profile.id,
            advance_percentage=10,
            selling_price=Decimal("1000000"),
            advance_amount=Decimal("100000"),
            payment_status=PaymentStatus.COMPLETED,
        )
        db_session.add(advance)
        
        balance = SellerBalance(
            vehicle_id=vehicle.id,
            seller_id=profile.id,
            initial_advance=Decimal("100000"),
            total_deductions=Decimal("0"),
            remaining_balance=Decimal("100000")
        )
        db_session.add(balance)
        db_session.commit()
        
        response = client.get(
            f"/api/v1/sellers/balance/{vehicle.id}",
            headers=seller_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["vehicle_brand"] == "Toyota"
        assert float(data["data"]["advance_amount"]) == 100000.0
        assert data["data"]["advance_percentage"] == 10
        assert float(data["data"]["current_balance"]) == 100000.0
    
    def test_get_vehicle_balance_not_owned(
        self, client, seller_user, seller_headers, db_session
    ):
        """Test that seller cannot access another seller's vehicle balance."""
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
            kilometers_driven=25000,
            num_owners=1,
            location="Delhi",
            selling_price=Decimal("1000000"),
            listing_status=ListingStatus.ACTIVE
        )
        db_session.add(vehicle)
        db_session.commit()
        
        response = client.get(
            f"/api/v1/sellers/balance/{vehicle.id}",
            headers=seller_headers
        )
        
        assert response.status_code == 404


# ==================== BUYER PROFILE TESTS ====================

class TestBuyerProfile:
    """Test buyer profile operations."""
    
    def test_get_buyer_profile_success(self, client, buyer_headers):
        """Test getting buyer's own profile."""
        response = client.get("/api/v1/buyers/profile", headers=buyer_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["full_name"] == "Test Buyer"
        assert data["data"]["phone"] == "9876543211"
        prefs = json.loads(data["data"]["preferences"])
        assert prefs["preferred_brands"] == "Toyota, Honda"
        assert prefs["budget_min"] == 300000
    
    def test_get_buyer_profile_requires_auth(self, client):
        """Test that authentication is required."""
        response = client.get("/api/v1/buyers/profile")
        assert response.status_code == 401
    
    def test_get_buyer_profile_requires_buyer_role(self, client, seller_headers):
        """Test that seller cannot access buyer endpoints."""
        response = client.get("/api/v1/buyers/profile", headers=seller_headers)
        assert response.status_code == 403
    
    def test_update_buyer_profile_success(self, client, buyer_headers):
        """Test updating buyer profile."""
        update_data = {
            "full_name": "Updated Buyer",
            "preferences": json.dumps({"preferred_brands": "Maruti, Hyundai", "budget_max": 800000}),
        }
        
        response = client.put(
            "/api/v1/buyers/profile",
            json=update_data,
            headers=buyer_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["full_name"] == "Updated Buyer"
        prefs = json.loads(data["data"]["preferences"])
        assert prefs["preferred_brands"] == "Maruti, Hyundai"
        assert prefs["budget_max"] == 800000
    
    def test_update_buyer_profile_validation(self, client, buyer_headers):
        """Test validation on buyer profile update."""
        update_data = {
            "phone": "123",
        }
        
        response = client.put(
            "/api/v1/buyers/profile",
            json=update_data,
            headers=buyer_headers
        )
        
        assert response.status_code == 422


class TestBuyerSubscription:
    """Test buyer subscription status."""
    
    def test_get_subscription_status_no_subscription(self, client, buyer_headers):
        """Test subscription status when buyer has no active subscription."""
        response = client.get(
            "/api/v1/buyers/subscription/status",
            headers=buyer_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["has_active_subscription"] is False
        assert data["data"]["subscription_id"] is None
        assert data["data"]["max_contacts"] is None
    
    def test_get_subscription_status_active(self, client, buyer_user, buyer_headers, db_session):
        """Test subscription status with active subscription."""
        profile = db_session.query(BuyerProfile).filter(
            BuyerProfile.user_id == buyer_user.id
        ).first()
        
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        subscription = BuyerSubscription(
            buyer_id=profile.id,
            subscription_amount=Decimal("1000.00"),
            start_date=now,
            end_date=now + timedelta(days=5),
            is_active=True,
            max_contacts=5,
            used_contacts=2
        )
        db_session.add(subscription)
        db_session.commit()
        
        response = client.get(
            "/api/v1/buyers/subscription/status",
            headers=buyer_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["has_active_subscription"] is True
        assert data["data"]["max_contacts"] == 5
        assert data["data"]["used_contacts"] == 2
        assert data["data"]["remaining_contacts"] == 3
        assert data["data"]["days_remaining"] >= 4


class TestBuyerUnlockedContacts:
    """Test buyer unlocked contacts."""
    
    def test_get_unlocked_contacts_empty(self, client, buyer_headers):
        """Test when buyer has no unlocked contacts."""
        response = client.get(
            "/api/v1/buyers/unlocked-contacts",
            headers=buyer_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["total_unique_sellers"] == 0
        assert len(data["data"]["unlocked_contacts"]) == 0
    
    def test_get_unlocked_contacts_with_data(
        self, client, buyer_user, buyer_headers, db_session
    ):
        """Test getting unlocked contacts with an active subscription and hides them once expired."""
        buyer_profile = db_session.query(BuyerProfile).filter(
            BuyerProfile.user_id == buyer_user.id
        ).first()
        
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        subscription = BuyerSubscription(
            buyer_id=buyer_profile.id,
            subscription_amount=Decimal("1000.00"),
            start_date=now,
            end_date=now + timedelta(days=7),
            is_active=True,
            max_contacts=5,
            used_contacts=1
        )
        db_session.add(subscription)
        db_session.flush()
        
        seller_user = User(
            email="seller2@test.com",
            password_hash=hash_password("Test123456"),
            role=UserRole.SELLER
        )
        db_session.add(seller_user)
        db_session.flush()
        
        seller_profile = SellerProfile(
            user_id=seller_user.id,
            full_name="Contact Seller",
            phone="9999888877",
            city="Bangalore",
            state="Karnataka"
        )
        db_session.add(seller_profile)
        db_session.flush()
        
        vehicle = Vehicle(
            seller_id=seller_profile.id,
            brand="Maruti",
            model="Swift",
            manufacturing_year=2022,
            registration_year=2022,
            fuel_type=FuelType.PETROL,
            transmission=TransmissionType.MANUAL,
            kilometers_driven=15000,
            num_owners=1,
            location="Bangalore",
            selling_price=Decimal("650000"),
            listing_status=ListingStatus.ACTIVE
        )
        db_session.add(vehicle)
        db_session.flush()
        
        unlocked = UnlockedContact(
            buyer_subscription_id=subscription.id,
            buyer_id=buyer_profile.id,
            vehicle_id=vehicle.id,
            seller_id=seller_profile.id,
            unlocked_at=now
        )
        db_session.add(unlocked)
        db_session.commit()
        
        response = client.get(
            "/api/v1/buyers/unlocked-contacts",
            headers=buyer_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["total_unique_sellers"] == 1
        assert len(data["data"]["unlocked_contacts"]) == 1
        
        contact = data["data"]["unlocked_contacts"][0]
        assert contact["vehicle_brand"] == "Maruti"
        assert contact["seller_contact"]["full_name"] == "Contact Seller"
        assert contact["seller_contact"]["phone"] == "9999888877"

        # Once subscription expires, contact phone details must no longer be exposed
        subscription.end_date = now - timedelta(minutes=1)
        db_session.commit()
        expired_resp = client.get("/api/v1/buyers/unlocked-contacts", headers=buyer_headers)
        assert expired_resp.status_code == 200
        assert expired_resp.json()["data"]["total_unique_sellers"] == 0
        assert expired_resp.json()["data"]["unlocked_contacts"] == []


class TestBuyerSavedVehicles:
    """Test buyer saved vehicles."""
    
    def test_get_saved_vehicles_empty(self, client, buyer_headers):
        """Test when buyer has no saved vehicles."""
        response = client.get(
            "/api/v1/buyers/saved-vehicles",
            headers=buyer_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["total_count"] == 0
        assert len(data["data"]["saved_vehicles"]) == 0
    
    def test_get_saved_vehicles_with_data(
        self, client, buyer_user, buyer_headers, db_session
    ):
        """Test getting saved vehicles."""
        buyer_profile = db_session.query(BuyerProfile).filter(
            BuyerProfile.user_id == buyer_user.id
        ).first()
        
        seller_user = User(
            email="seller3@test.com",
            password_hash=hash_password("Test123456"),
            role=UserRole.SELLER
        )
        db_session.add(seller_user)
        db_session.flush()
        
        seller_profile = SellerProfile(
            user_id=seller_user.id,
            full_name="Saved Seller",
            phone="8888777766",
            city="Chennai",
            state="Tamil Nadu"
        )
        db_session.add(seller_profile)
        db_session.flush()
        
        vehicle = Vehicle(
            seller_id=seller_profile.id,
            brand="Hyundai",
            model="Creta",
            manufacturing_year=2023,
            registration_year=2023,
            fuel_type=FuelType.PETROL,
            transmission=TransmissionType.AUTOMATIC,
            kilometers_driven=8000,
            num_owners=1,
            location="Chennai",
            selling_price=Decimal("1500000"),
            listing_status=ListingStatus.ACTIVE
        )
        db_session.add(vehicle)
        db_session.flush()
        
        saved = SavedVehicle(
            buyer_id=buyer_profile.id,
            vehicle_id=vehicle.id,
            saved_at=datetime.now(timezone.utc).replace(tzinfo=None)
        )
        db_session.add(saved)
        db_session.commit()
        
        response = client.get(
            "/api/v1/buyers/saved-vehicles",
            headers=buyer_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["total_count"] == 1
        assert len(data["data"]["saved_vehicles"]) == 1
        
        saved_vehicle = data["data"]["saved_vehicles"][0]
        assert saved_vehicle["brand"] == "Hyundai"
        assert saved_vehicle["model"] == "Creta"
        assert saved_vehicle["seller_city"] == "Chennai"
        assert "phone" not in saved_vehicle


# ==================== AUTHORIZATION TESTS ====================

class TestAuthorization:
    """Test authorization and access control."""
    
    def test_seller_cannot_access_buyer_endpoints(self, client, seller_headers):
        """Test that seller role cannot access buyer endpoints."""
        endpoints = [
            "/api/v1/buyers/profile",
            "/api/v1/buyers/subscription/status",
            "/api/v1/buyers/unlocked-contacts",
            "/api/v1/buyers/saved-vehicles"
        ]
        
        for endpoint in endpoints:
            response = client.get(endpoint, headers=seller_headers)
            assert response.status_code == 403, f"Endpoint {endpoint} should reject seller"
    
    def test_buyer_cannot_access_seller_endpoints(self, client, buyer_headers):
        """Test that buyer role cannot access seller endpoints."""
        endpoints = [
            "/api/v1/sellers/profile",
            "/api/v1/sellers/vehicles",
            "/api/v1/sellers/financial-summary",
            "/api/v1/sellers/balance/1"
        ]
        
        for endpoint in endpoints:
            response = client.get(endpoint, headers=buyer_headers)
            assert response.status_code == 403, f"Endpoint {endpoint} should reject buyer"

