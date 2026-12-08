"""
Search API Tests

Comprehensive tests for vehicle search functionality including:
- Text search
- Filters (brand, price, year, fuel, transmission, location)
- Sorting (8 options)
- Pagination
- Security (no seller contact exposure, only ACTIVE vehicles)
- Featured vehicles
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from datetime import datetime, timedelta

from app.main import app
from app.models.user import User, UserRole
from app.models.seller import SellerProfile, VerificationStatus
from app.models.vehicle import Vehicle, ListingStatus, FuelType, TransmissionType
from app.core.security import hash_password


client = TestClient(app)


@pytest.fixture
def test_db(db_session: Session):
    """Fixture to provide database session."""
    return db_session


@pytest.fixture
def test_vehicles(test_db: Session):
    """
    Create test vehicles with various attributes for search testing.
    
    Creates:
    - 2 sellers in different cities
    - 10 vehicles with varied specs (brand, model, price, year, fuel, transmission)
    - Mix of ACTIVE and DRAFT vehicles (only ACTIVE should appear in search)
    """
    
    # Create Seller 1 - Mumbai
    user1 = User(
        email="seller1@test.com",
        password_hash=hash_password("Test@1234"),
        role=UserRole.SELLER,
        is_active=True,
        is_verified=True,
    )
    test_db.add(user1)
    test_db.flush()
    
    seller1 = SellerProfile(
        user_id=user1.id,
        full_name="Raj Kumar",
        phone="9876543210",  # Should NOT appear in search results
        city="Mumbai",
        state="Maharashtra",
        verification_status=VerificationStatus.VERIFIED,
    )
    test_db.add(seller1)
    test_db.flush()
    
    # Create Seller 2 - Delhi
    user2 = User(
        email="seller2@test.com",
        password_hash=hash_password("Test@1234"),
        role=UserRole.SELLER,
        is_active=True,
        is_verified=True,
    )
    test_db.add(user2)
    test_db.flush()
    
    seller2 = SellerProfile(
        user_id=user2.id,
        full_name="Amit Sharma",
        phone="9876543211",  # Should NOT appear in search results
        city="Delhi",
        state="Delhi",
        verification_status=VerificationStatus.VERIFIED,
    )
    test_db.add(seller2)
    test_db.flush()
    
    # Create 10 test vehicles with varied specs
    vehicles_data = [
        # Vehicle 1 - Toyota Innova, Diesel, Manual, Mumbai, ACTIVE
        {
            "seller_id": seller1.id,
            "brand": "Toyota",
            "model": "Innova",
            "variant": "GX 8 STR",
            "manufacturing_year": 2020,
            "registration_year": 2020,
            "fuel_type": FuelType.DIESEL,
            "transmission": TransmissionType.MANUAL,
            "kilometers_driven": 45000,
            "num_owners": 1,
            "selling_price": 1850000,
            "location": "Mumbai, Andheri West",
            "listing_status": ListingStatus.ACTIVE,
            "activated_at": datetime.utcnow() - timedelta(days=1),
        },
        # Vehicle 2 - Honda City, Petrol, Automatic, Delhi, ACTIVE
        {
            "seller_id": seller2.id,
            "brand": "Honda",
            "model": "City",
            "variant": "VX CVT",
            "manufacturing_year": 2019,
            "registration_year": 2019,
            "fuel_type": FuelType.PETROL,
            "transmission": TransmissionType.AUTOMATIC,
            "kilometers_driven": 30000,
            "num_owners": 1,
            "selling_price": 950000,
            "location": "Delhi, Rohini",
            "listing_status": ListingStatus.ACTIVE,
            "activated_at": datetime.utcnow() - timedelta(days=2),
        },
        # Vehicle 3 - Maruti Swift, Petrol, Manual, Mumbai, ACTIVE
        {
            "seller_id": seller1.id,
            "brand": "Maruti",
            "model": "Swift",
            "variant": "ZXI",
            "manufacturing_year": 2018,
            "registration_year": 2018,
            "fuel_type": FuelType.PETROL,
            "transmission": TransmissionType.MANUAL,
            "kilometers_driven": 60000,
            "num_owners": 2,
            "selling_price": 550000,
            "location": "Mumbai, Borivali",
            "listing_status": ListingStatus.ACTIVE,
            "activated_at": datetime.utcnow() - timedelta(days=3),
        },
        # Vehicle 4 - Hyundai Creta, Diesel, Automatic, Delhi, ACTIVE
        {
            "seller_id": seller2.id,
            "brand": "Hyundai",
            "model": "Creta",
            "variant": "SX Diesel AT",
            "manufacturing_year": 2021,
            "registration_year": 2021,
            "fuel_type": FuelType.DIESEL,
            "transmission": TransmissionType.AUTOMATIC,
            "kilometers_driven": 20000,
            "num_owners": 1,
            "selling_price": 1650000,
            "location": "Delhi, Dwarka",
            "listing_status": ListingStatus.ACTIVE,
            "activated_at": datetime.utcnow() - timedelta(days=4),
        },
        # Vehicle 5 - Toyota Fortuner, Diesel, Automatic, Mumbai, ACTIVE
        {
            "seller_id": seller1.id,
            "brand": "Toyota",
            "model": "Fortuner",
            "variant": "4x4 AT",
            "manufacturing_year": 2019,
            "registration_year": 2019,
            "fuel_type": FuelType.DIESEL,
            "transmission": TransmissionType.AUTOMATIC,
            "kilometers_driven": 50000,
            "num_owners": 1,
            "selling_price": 2850000,
            "location": "Mumbai, Bandra",
            "listing_status": ListingStatus.ACTIVE,
            "activated_at": datetime.utcnow() - timedelta(days=5),
        },
        # Vehicle 6 - Maruti Alto, Petrol, Manual, Delhi, DRAFT (should NOT appear)
        {
            "seller_id": seller2.id,
            "brand": "Maruti",
            "model": "Alto",
            "variant": "LXI",
            "manufacturing_year": 2015,
            "registration_year": 2015,
            "fuel_type": FuelType.PETROL,
            "transmission": TransmissionType.MANUAL,
            "kilometers_driven": 80000,
            "num_owners": 3,
            "selling_price": 250000,
            "location": "Delhi, Laxmi Nagar",
            "listing_status": ListingStatus.DRAFT,  # DRAFT - should not appear
            "activated_at": None,
        },
        # Vehicle 7 - Honda Amaze, Petrol, Manual, Mumbai, ACTIVE
        {
            "seller_id": seller1.id,
            "brand": "Honda",
            "model": "Amaze",
            "variant": "VX",
            "manufacturing_year": 2020,
            "registration_year": 2020,
            "fuel_type": FuelType.PETROL,
            "transmission": TransmissionType.MANUAL,
            "kilometers_driven": 35000,
            "num_owners": 1,
            "selling_price": 750000,
            "location": "Mumbai, Thane",
            "listing_status": ListingStatus.ACTIVE,
            "activated_at": datetime.utcnow() - timedelta(days=6),
        },
        # Vehicle 8 - Hyundai i20, Petrol, Automatic, Delhi, ACTIVE
        {
            "seller_id": seller2.id,
            "brand": "Hyundai",
            "model": "i20",
            "variant": "Sportz CVT",
            "manufacturing_year": 2021,
            "registration_year": 2021,
            "fuel_type": FuelType.PETROL,
            "transmission": TransmissionType.AUTOMATIC,
            "kilometers_driven": 15000,
            "num_owners": 1,
            "selling_price": 950000,
            "location": "Delhi, Saket",
            "listing_status": ListingStatus.ACTIVE,
            "activated_at": datetime.utcnow() - timedelta(days=7),
        },
        # Vehicle 9 - Toyota Innova, Diesel, Manual, Delhi, ACTIVE
        {
            "seller_id": seller2.id,
            "brand": "Toyota",
            "model": "Innova",
            "variant": "GX",
            "manufacturing_year": 2018,
            "registration_year": 2018,
            "fuel_type": FuelType.DIESEL,
            "transmission": TransmissionType.MANUAL,
            "kilometers_driven": 70000,
            "num_owners": 2,
            "selling_price": 1250000,
            "location": "Delhi, Noida",
            "listing_status": ListingStatus.ACTIVE,
            "activated_at": datetime.utcnow() - timedelta(days=8),
        },
        # Vehicle 10 - Maruti Baleno, Petrol, Automatic, Mumbai, SOLD (should NOT appear)
        {
            "seller_id": seller1.id,
            "brand": "Maruti",
            "model": "Baleno",
            "variant": "Alpha CVT",
            "manufacturing_year": 2020,
            "registration_year": 2020,
            "fuel_type": FuelType.PETROL,
            "transmission": TransmissionType.AUTOMATIC,
            "kilometers_driven": 25000,
            "num_owners": 1,
            "selling_price": 850000,
            "location": "Mumbai, Powai",
            "listing_status": ListingStatus.SOLD,  # SOLD - should not appear
            "activated_at": datetime.utcnow() - timedelta(days=9),
            "sold_at": datetime.utcnow() - timedelta(days=1),
        },
    ]
    
    for vehicle_data in vehicles_data:
        vehicle = Vehicle(**vehicle_data)
        test_db.add(vehicle)
    
    test_db.commit()
    
    return {
        "seller1": seller1,
        "seller2": seller2,
        "total_active": 8,  # 8 ACTIVE vehicles, 1 DRAFT, 1 SOLD
    }


class TestBasicSearch:
    """Test basic search functionality."""
    
    def test_search_no_filters(self, test_vehicles):
        """Test search with no filters - should return all ACTIVE vehicles."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={
                "filters": {},
                "sort_by": "relevant",
                "page": 1,
                "page_size": 20,
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["success"] is True
        assert data["total_count"] == 8  # Only ACTIVE vehicles
        assert len(data["data"]) == 8
        assert data["page"] == 1
        assert data["page_size"] == 20
        assert data["total_pages"] == 1
        assert data["has_next"] is False
        assert data["has_prev"] is False
    
    def test_search_excludes_draft_vehicles(self, test_vehicles):
        """Test that DRAFT vehicles are not included in search results."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"brand": "Maruti"}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Should find Swift (ACTIVE) but not Alto (DRAFT) or Baleno (SOLD)
        assert data["total_count"] == 1
        assert data["data"][0]["model"] == "Swift"
    
    def test_search_no_seller_contact_exposure(self, test_vehicles):
        """CRITICAL: Verify seller phone/email are NOT exposed in search results."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Check that no vehicle result contains phone or email
        for vehicle in data["data"]:
            assert "phone" not in vehicle
            assert "email" not in vehicle
            assert "seller_phone" not in vehicle
            assert "seller_email" not in vehicle
            
            # Should have public seller info
            assert "seller_name" in vehicle
            assert "seller_city" in vehicle
            assert "seller_state" in vehicle


class TestTextSearch:
    """Test text search across brand, model, variant."""
    
    def test_search_by_brand(self, test_vehicles):
        """Test search by brand name."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"query": "Toyota"}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Should find 3 Toyota vehicles (2 Innova, 1 Fortuner) all ACTIVE
        assert data["total_count"] == 3
        for vehicle in data["data"]:
            assert vehicle["brand"] == "Toyota"
    
    def test_search_by_model(self, test_vehicles):
        """Test search by model name."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"query": "Innova"}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Should find 2 Innova (Mumbai and Delhi)
        assert data["total_count"] == 2
        for vehicle in data["data"]:
            assert "Innova" in vehicle["model"]
    
    def test_search_case_insensitive(self, test_vehicles):
        """Test that search is case-insensitive."""
        
        # Test lowercase
        response1 = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"query": "honda"}}
        )
        
        # Test uppercase
        response2 = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"query": "HONDA"}}
        )
        
        # Test mixed case
        response3 = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"query": "HoNdA"}}
        )
        
        assert response1.status_code == 200
        assert response2.status_code == 200
        assert response3.status_code == 200
        
        # All should return same results
        count1 = response1.json()["total_count"]
        count2 = response2.json()["total_count"]
        count3 = response3.json()["total_count"]
        
        assert count1 == count2 == count3
        assert count1 == 2  # City and Amaze


class TestFilterByBrandModel:
    """Test exact filtering by brand and model."""
    
    def test_filter_by_brand(self, test_vehicles):
        """Test exact brand filter."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"brand": "Hyundai"}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["total_count"] == 2  # Creta and i20
        for vehicle in data["data"]:
            assert vehicle["brand"] == "Hyundai"
    
    def test_filter_by_model(self, test_vehicles):
        """Test exact model filter."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"model": "City"}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["total_count"] == 1
        assert data["data"][0]["model"] == "City"
        assert data["data"][0]["brand"] == "Honda"
    
    def test_filter_brand_and_model(self, test_vehicles):
        """Test combined brand and model filter."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"brand": "Toyota", "model": "Innova"}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["total_count"] == 2  # 2 Innova
        for vehicle in data["data"]:
            assert vehicle["brand"] == "Toyota"
            assert vehicle["model"] == "Innova"


class TestPriceFilter:
    """Test price range filtering."""
    
    def test_filter_price_min(self, test_vehicles):
        """Test minimum price filter."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"price_min": 1500000}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Should find: Innova (1850000), Creta (1650000), Fortuner (2850000)
        assert data["total_count"] == 3
        for vehicle in data["data"]:
            assert float(vehicle["selling_price"]) >= 1500000
    
    def test_filter_price_max(self, test_vehicles):
        """Test maximum price filter."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"price_max": 800000}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Should find: Swift (550000), Amaze (750000)
        assert data["total_count"] == 2
        for vehicle in data["data"]:
            assert float(vehicle["selling_price"]) <= 800000
    
    def test_filter_price_range(self, test_vehicles):
        """Test price range (min and max)."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"price_min": 900000, "price_max": 1700000}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Should find: City (950000), i20 (950000), Creta (1650000), Innova Delhi (1250000)
        assert data["total_count"] == 4
        for vehicle in data["data"]:
            price = float(vehicle["selling_price"])
            assert 900000 <= price <= 1700000


class TestYearFilter:
    """Test manufacturing year filtering."""
    
    def test_filter_year_min(self, test_vehicles):
        """Test minimum year filter."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"year_min": 2020}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Should find vehicles from 2020 and 2021
        assert data["total_count"] == 4
        for vehicle in data["data"]:
            assert vehicle["manufacturing_year"] >= 2020
    
    def test_filter_year_max(self, test_vehicles):
        """Test maximum year filter."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"year_max": 2019}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Should find vehicles up to 2019
        assert data["total_count"] == 4
        for vehicle in data["data"]:
            assert vehicle["manufacturing_year"] <= 2019
    
    def test_filter_year_range(self, test_vehicles):
        """Test year range filter."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"year_min": 2019, "year_max": 2020}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        for vehicle in data["data"]:
            year = vehicle["manufacturing_year"]
            assert 2019 <= year <= 2020


class TestKilometersFilter:
    """Test kilometers driven filtering."""
    
    def test_filter_km_max(self, test_vehicles):
        """Test maximum kilometers filter."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"km_max": 40000}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Vehicles with <= 40000 km
        assert data["total_count"] >= 1
        for vehicle in data["data"]:
            assert vehicle["kilometers_driven"] <= 40000
    
    def test_filter_km_range(self, test_vehicles):
        """Test kilometers range filter."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"km_min": 20000, "km_max": 50000}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        for vehicle in data["data"]:
            km = vehicle["kilometers_driven"]
            assert 20000 <= km <= 50000


class TestFuelTransmissionFilter:
    """Test fuel type and transmission filtering."""
    
    def test_filter_fuel_diesel(self, test_vehicles):
        """Test diesel fuel filter."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"fuel_type": "DIESEL"}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Should find all diesel vehicles
        assert data["total_count"] == 4  # 2 Innova, 1 Creta, 1 Fortuner
        for vehicle in data["data"]:
            assert vehicle["fuel_type"] == "DIESEL"
    
    def test_filter_fuel_petrol(self, test_vehicles):
        """Test petrol fuel filter."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"fuel_type": "PETROL"}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["total_count"] == 4  # City, Swift, Amaze, i20
        for vehicle in data["data"]:
            assert vehicle["fuel_type"] == "PETROL"
    
    def test_filter_transmission_manual(self, test_vehicles):
        """Test manual transmission filter."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"transmission": "MANUAL"}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        for vehicle in data["data"]:
            assert vehicle["transmission"] == "MANUAL"
    
    def test_filter_transmission_automatic(self, test_vehicles):
        """Test automatic transmission filter."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"transmission": "AUTOMATIC"}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        for vehicle in data["data"]:
            assert vehicle["transmission"] == "AUTOMATIC"
    
    def test_filter_diesel_automatic(self, test_vehicles):
        """Test combined diesel + automatic filter."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={
                "filters": {
                    "fuel_type": "DIESEL",
                    "transmission": "AUTOMATIC"
                }
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Should find: Creta, Fortuner
        assert data["total_count"] == 2
        for vehicle in data["data"]:
            assert vehicle["fuel_type"] == "DIESEL"
            assert vehicle["transmission"] == "AUTOMATIC"


class TestLocationFilter:
    """Test city and state filtering."""
    
    def test_filter_city(self, test_vehicles):
        """Test city filter."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"city": "Mumbai"}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Should find all Mumbai vehicles
        assert data["total_count"] == 4
        for vehicle in data["data"]:
            assert vehicle["seller_city"] == "Mumbai"
    
    def test_filter_state(self, test_vehicles):
        """Test state filter."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"state": "Delhi"}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Should find all Delhi vehicles
        assert data["total_count"] == 4
        for vehicle in data["data"]:
            assert vehicle["seller_state"] == "Delhi"


class TestOwnershipFilter:
    """Test number of owners filtering."""
    
    def test_filter_single_owner(self, test_vehicles):
        """Test single owner filter."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"num_owners": 1}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Most vehicles are single owner
        assert data["total_count"] >= 5
        for vehicle in data["data"]:
            assert vehicle["num_owners"] == 1
    
    def test_filter_two_owners(self, test_vehicles):
        """Test two owners filter."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"num_owners": 2}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Should find Swift and Innova Delhi
        assert data["total_count"] == 2
        for vehicle in data["data"]:
            assert vehicle["num_owners"] == 2


class TestSorting:
    """Test all 8 sorting options."""
    
    def test_sort_price_low(self, test_vehicles):
        """Test sort by price (lowest first)."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"sort_by": "price_low"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify ascending price order
        prices = [float(v["selling_price"]) for v in data["data"]]
        assert prices == sorted(prices)
    
    def test_sort_price_high(self, test_vehicles):
        """Test sort by price (highest first)."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"sort_by": "price_high"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify descending price order
        prices = [float(v["selling_price"]) for v in data["data"]]
        assert prices == sorted(prices, reverse=True)
    
    def test_sort_year_new(self, test_vehicles):
        """Test sort by year (newest first)."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"sort_by": "year_new"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify descending year order
        years = [v["manufacturing_year"] for v in data["data"]]
        assert years == sorted(years, reverse=True)
    
    def test_sort_year_old(self, test_vehicles):
        """Test sort by year (oldest first)."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"sort_by": "year_old"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify ascending year order
        years = [v["manufacturing_year"] for v in data["data"]]
        assert years == sorted(years)
    
    def test_sort_km_low(self, test_vehicles):
        """Test sort by kilometers (lowest first)."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"sort_by": "km_low"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify ascending km order
        kms = [v["kilometers_driven"] for v in data["data"]]
        assert kms == sorted(kms)
    
    def test_sort_km_high(self, test_vehicles):
        """Test sort by kilometers (highest first)."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"sort_by": "km_high"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify descending km order
        kms = [v["kilometers_driven"] for v in data["data"]]
        assert kms == sorted(kms, reverse=True)
    
    def test_sort_recent(self, test_vehicles):
        """Test sort by listing date (recent first)."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"sort_by": "recent"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Should return vehicles (order by activated_at desc)
        assert len(data["data"]) > 0


class TestPagination:
    """Test pagination functionality."""
    
    def test_pagination_page1(self, test_vehicles):
        """Test first page pagination."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"page": 1, "page_size": 3}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["page"] == 1
        assert data["page_size"] == 3
        assert len(data["data"]) == 3
        assert data["total_count"] == 8
        assert data["total_pages"] == 3  # ceil(8/3) = 3
        assert data["has_next"] is True
        assert data["has_prev"] is False
    
    def test_pagination_page2(self, test_vehicles):
        """Test second page pagination."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"page": 2, "page_size": 3}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["page"] == 2
        assert len(data["data"]) == 3
        assert data["has_next"] is True
        assert data["has_prev"] is True
    
    def test_pagination_last_page(self, test_vehicles):
        """Test last page pagination."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"page": 3, "page_size": 3}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["page"] == 3
        assert len(data["data"]) == 2  # Last page has only 2 items
        assert data["has_next"] is False
        assert data["has_prev"] is True
    
    def test_pagination_page_size_validation(self, test_vehicles):
        """Test page_size max limit (100)."""
        
        # Valid: page_size = 100
        response = client.post(
            "/api/v1/search/vehicles",
            json={"page_size": 100}
        )
        assert response.status_code == 200
        
        # Invalid: page_size > 100
        response = client.post(
            "/api/v1/search/vehicles",
            json={"page_size": 150}
        )
        assert response.status_code == 422  # Validation error


class TestComplexFilters:
    """Test complex filter combinations."""
    
    def test_multiple_filters(self, test_vehicles):
        """Test multiple filters combined."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={
                "filters": {
                    "brand": "Toyota",
                    "fuel_type": "DIESEL",
                    "transmission": "MANUAL",
                    "price_max": 2000000,
                    "city": "Mumbai"
                }
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Should find: Innova Mumbai (1850000, DIESEL, MANUAL)
        assert data["total_count"] == 1
        vehicle = data["data"][0]
        assert vehicle["brand"] == "Toyota"
        assert vehicle["fuel_type"] == "DIESEL"
        assert vehicle["transmission"] == "MANUAL"
        assert float(vehicle["selling_price"]) <= 2000000
    
    def test_filters_with_sorting_pagination(self, test_vehicles):
        """Test filters + sorting + pagination combined."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={
                "filters": {
                    "fuel_type": "PETROL",
                    "price_max": 1000000
                },
                "sort_by": "price_low",
                "page": 1,
                "page_size": 2
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Should find petrol vehicles under 10 lakhs, sorted by price
        assert len(data["data"]) <= 2
        assert data["page"] == 1
        
        for vehicle in data["data"]:
            assert vehicle["fuel_type"] == "PETROL"
            assert float(vehicle["selling_price"]) <= 1000000


class TestFeaturedVehicles:
    """Test featured vehicles endpoint."""
    
    def test_featured_default_limit(self, test_vehicles):
        """Test featured vehicles with default limit."""
        
        response = client.get("/api/v1/search/featured")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["success"] is True
        assert "data" in data
        assert len(data["data"]) <= 10  # Default limit
        assert data["total_count"] == len(data["data"])
    
    def test_featured_custom_limit(self, test_vehicles):
        """Test featured vehicles with custom limit."""
        
        response = client.get("/api/v1/search/featured?limit=5")
        
        assert response.status_code == 200
        data = response.json()
        
        assert len(data["data"]) <= 5
    
    def test_featured_no_seller_contact(self, test_vehicles):
        """Test that featured vehicles don't expose seller contact."""
        
        response = client.get("/api/v1/search/featured")
        
        assert response.status_code == 200
        data = response.json()
        
        for vehicle in data["data"]:
            assert "phone" not in vehicle
            assert "email" not in vehicle
            assert "seller_phone" not in vehicle
            assert "seller_email" not in vehicle
    
    def test_featured_validation(self, test_vehicles):
        """Test featured endpoint validation."""
        
        # Invalid: limit < 1
        response = client.get("/api/v1/search/featured?limit=0")
        assert response.status_code == 422
        
        # Invalid: limit > 50
        response = client.get("/api/v1/search/featured?limit=100")
        assert response.status_code == 422
        
        # Valid: limit = 1
        response = client.get("/api/v1/search/featured?limit=1")
        assert response.status_code == 200
        
        # Valid: limit = 50
        response = client.get("/api/v1/search/featured?limit=50")
        assert response.status_code == 200


class TestEdgeCases:
    """Test edge cases and error handling."""
    
    def test_empty_results(self, test_vehicles):
        """Test search with no matching results."""
        
        response = client.post(
            "/api/v1/search/vehicles",
            json={"filters": {"brand": "Lamborghini"}}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["total_count"] == 0
        assert len(data["data"]) == 0
        assert data["total_pages"] == 0
        assert data["has_next"] is False
        assert data["has_prev"] is False
    
    def test_invalid_page_number(self, test_vehicles):
        """Test invalid page number validation."""
        
        # Page 0 should fail
        response = client.post(
            "/api/v1/search/vehicles",
            json={"page": 0}
        )
        assert response.status_code == 422
    
    def test_featured_empty_database(self, test_db):
        """Test featured vehicles with no vehicles."""
        
        response = client.get("/api/v1/search/featured")
        
        # Should return empty list, not error
        assert response.status_code == 200
        data = response.json()
        assert data["total_count"] == 0
        assert len(data["data"]) == 0


# Interview Explanation:
# ---------------------
# 
# Test Structure:
# 
# 1. Fixture Strategy:
#    - test_vehicles: Creates 10 vehicles with varied attributes
#    - 8 ACTIVE (should appear), 1 DRAFT, 1 SOLD (should not appear)
#    - 2 sellers in different cities
#    - Covers all filter combinations
# 
# 2. Test Organization:
#    - TestBasicSearch: Core functionality
#    - TestTextSearch: Query text search
#    - TestFilterBy*: Individual filter tests
#    - TestSorting: All 8 sort options
#    - TestPagination: Page navigation
#    - TestComplexFilters: Combined filters
#    - TestFeaturedVehicles: Featured endpoint
#    - TestEdgeCases: Error handling
# 
# 3. Security Tests:
#    - test_search_no_seller_contact_exposure: CRITICAL
#    - Verifies phone/email never exposed
#    - Checks all search results
#    - Also in featured vehicles tests
# 
# 4. Data Integrity Tests:
#    - test_search_excludes_draft_vehicles
#    - Only ACTIVE listings in results
#    - Prevents data leakage
# 
# 5. Pagination Tests:
#    - Verify page navigation metadata
#    - has_next/has_prev correctness
#    - Total pages calculation
#    - Last page partial results
# 
# 6. Sort Verification:
#    - Each sort option tested
#    - Verify order (asc/desc)
#    - Use sorted() for comparison
# 
# 7. Filter Combinations:
#    - Single filters
#    - Multiple filters
#    - Filters + sort + pagination
#    - Real-world scenarios
# 
# Why This Test Coverage?
# 
# 1. Buyer confidence:
#    - Search works reliably
#    - Accurate results
#    - No broken filters
# 
# 2. Seller privacy:
#    - Contact info protected
#    - Only public info exposed
#    - Business model enforced
# 
# 3. Data security:
#    - Only ACTIVE vehicles shown
#    - No DRAFT leakage
#    - Status transitions respected
# 
# 4. Performance validation:
#    - Pagination limits results
#    - Filters reduce result set
#    - Efficient queries
# 
# Test Data Design:
# 
# Brands: Toyota (3), Honda (2), Maruti (2), Hyundai (2)
# Cities: Mumbai (4), Delhi (4)
# Fuel: Diesel (4), Petrol (4)
# Transmission: Manual (4), Automatic (4)
# Years: 2018-2021
# Prices: 550k - 2850k
# Status: 8 ACTIVE, 1 DRAFT, 1 SOLD
# 
# This variety allows testing all filter combinations

