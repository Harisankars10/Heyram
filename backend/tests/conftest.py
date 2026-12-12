"""
Pytest Configuration and Fixtures

This file contains shared test fixtures used across all test files.
Fixtures are reusable components that set up test environments.
"""

import os

# IMPORTANT: Set environment variables BEFORE importing app
# This ensures the app picks up the test configuration
os.environ["RATE_LIMIT_ENABLED"] = "False"
os.environ["APP_ENV"] = "testing"
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ["USE_MOCK_AI"] = "True"
os.environ["GROQ_API_KEY"] = ""
os.environ["AI_SERVICE_API_KEY"] = ""
os.environ["RAZORPAY_KEY_ID"] = ""
os.environ["RAZORPAY_KEY_SECRET"] = ""
os.environ["RAZORPAY_WEBHOOK_SECRET"] = ""
os.environ["SMTP_USER"] = ""
os.environ["SMTP_PASSWORD"] = ""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.core.database import Base, get_db


# Create in-memory SQLite database for testing
# This is faster than PostgreSQL and isolated per test
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)



@pytest.fixture(scope="function")
def db_session():
    """
    Create a fresh database session for each test.
    
    This fixture:
    1. Creates all tables in test database
    2. Provides a database session
    3. Rolls back changes after test
    4. Ensures test isolation
    
    Usage:
        def test_create_user(db_session):
            user = User(email="test@example.com")
            db_session.add(user)
            db_session.commit()
    """
    # Create tables
    Base.metadata.create_all(bind=engine)
    
    # Create session
    session = TestingSessionLocal()
    
    try:
        yield session
    finally:
        session.close()
        # Drop all tables to ensure clean state for next test
        Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def client(db_session):
    """
    Create a test client for making API requests.
    
    This fixture:
    1. Overrides the database dependency to use test database
    2. Provides a TestClient for making HTTP requests
    3. Automatically handles request/response cycle
    
    Usage:
        def test_health_endpoint(client):
            response = client.get("/api/v1/health")
            assert response.status_code == 200
    """
    # Override the get_db dependency
    def override_get_db():
        try:
            yield db_session
        finally:
            pass
    
    app.dependency_overrides[get_db] = override_get_db
    
    # Create test client
    with TestClient(app) as test_client:
        yield test_client
    
    # Clear overrides
    app.dependency_overrides.clear()


@pytest.fixture
def sample_user_data():
    """
    Sample user data for testing.
    
    Returns:
        dict: User registration data
    """
    return {
        "email": "test@example.com",
        "password": "TestPassword123!",
        "role": "BUYER",
        "full_name": "Test User"
    }


@pytest.fixture
def sample_vehicle_data():
    """
    Sample vehicle data for testing.
    
    Returns:
        dict: Vehicle listing data
    """
    return {
        "brand": "Honda",
        "model": "City",
        "variant": "VX",
        "manufacturing_year": 2020,
        "registration_year": 2020,
        "fuel_type": "PETROL",
        "transmission": "MANUAL",
        "kilometers_driven": 25000,
        "num_owners": 1,
        "color": "White",
        "selling_price": 800000,
        "location": "Mumbai"
    }


# Interview Explanation:
# ---------------------
# 
# Testing Best Practices:
# 
# 1. Test Database:
#    - Use in-memory SQLite for speed
#    - Completely isolated from production
#    - Fresh database for each test
#    - No test data pollution
# 
# 2. Fixtures:
#    - Reusable test components
#    - Automatic setup and teardown
#    - Dependency injection for tests
#    - Reduces code duplication
# 
# 3. Test Client:
#    - Makes real HTTP requests to app
#    - Tests complete request/response cycle
#    - No need for actual server
#    - Automatic JSON parsing
# 
# 4. Test Isolation:
#    - Each test gets fresh database
#    - Tests can run in any order
#    - Tests don't affect each other
#    - Parallel test execution possible
# 
# 5. Fixture Scopes:
#    - function: New instance for each test (default)
#    - class: Shared across test class
#    - module: Shared across test file
#    - session: Shared across all tests
# 
# 6. Why This Structure?
#    - Fast test execution (in-memory DB)
#    - Reliable (isolated tests)
#    - Easy to write tests
#    - Matches production behavior


# Alias for db fixture (some tests use 'db' instead of 'db_session')
@pytest.fixture(scope="function")
def db(db_session):
    """Alias for db_session fixture."""
    return db_session


@pytest.fixture
def seller_token(client):
    """
    Create a seller user and return authentication token.
    
    Returns:
        str: JWT access token for seller
    """
    # Register seller
    client.post(
        "/api/v1/auth/register",
        json={
            "email": "seller_test@example.com",
            "username": "seller_test",
            "password": "TestPass123!",
            "full_name": "Test Seller",
            "phone": "9876543210",
            "role": "SELLER",
            "city": "Delhi",
            "state": "Delhi"
        }
    )
    
    # Login
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "seller_test@example.com",
            "password": "TestPass123!"
        }
    )
    
    # Handle new response format: {success: true, data: {token: {access_token: ...}}}
    response_data = response.json()
    if "data" in response_data and "token" in response_data["data"]:
        return response_data["data"]["token"]["access_token"]
    # Fallback to old format for compatibility
    return response_data.get("access_token")


@pytest.fixture
def seller2_token(client):
    """
    Create a second seller user and return authentication token.
    
    Returns:
        str: JWT access token for seller2
    """
    # Register seller2
    client.post(
        "/api/v1/auth/register",
        json={
            "email": "seller2_test@example.com",
            "username": "seller2_test",
            "password": "TestPass123!",
            "full_name": "Test Seller Two",
            "phone": "9876543211",
            "role": "SELLER",
            "city": "Bangalore",
            "state": "Karnataka"
        }
    )
    
    # Login
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "seller2_test@example.com",
            "password": "TestPass123!"
        }
    )
    
    # Handle new response format
    response_data = response.json()
    if "data" in response_data and "token" in response_data["data"]:
        return response_data["data"]["token"]["access_token"]
    return response_data.get("access_token")


@pytest.fixture
def admin_token(client, db_session):
    """
    Create an admin user and return authentication token.
    
    Note: Admin cannot be created through public registration (Phase 3 security).
    This fixture manually creates admin in database for testing purposes.
    
    Returns:
        str: JWT access token for admin
    """
    from app.models.user import User, UserRole
    from app.models.seller import SellerProfile
    from app.core.security import pwd_context
    
    # Use the test database session, not production
    db = db_session
    
    try:
        # Check if admin already exists
        existing_admin = db.query(User).filter(User.email == "admin_test@example.com").first()
        if existing_admin:
            # Delete existing admin and related records
            db.delete(existing_admin)
            db.commit()
        
        # Manually create admin user in database (bypassing registration endpoint)
        hashed_password = pwd_context.hash("AdminPass123!")
        
        admin_user = User(
            email="admin_test@example.com",
            username="admin_test",
            password_hash=hashed_password,
            role=UserRole.ADMIN,
            is_active=True,
            is_verified=True
        )
        
        db.add(admin_user)
        db.flush()
        
        # Create dummy seller profile (admin needs a profile for some tests)
        seller_profile = SellerProfile(
            user_id=admin_user.id,
            full_name="Test Admin",
            phone="9999999999",
            city="Mumbai",
            state="Maharashtra"
        )
        
        db.add(seller_profile)
        db.commit()
        
    except Exception as e:
        db.rollback()
        raise
    
    # Login
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "admin_test@example.com",
            "password": "AdminPass123!"
        }
    )
    
    if response.status_code != 200:
        print(f"Admin login failed: {response.status_code} - {response.json()}")
    
    # Handle new response format
    response_data = response.json()
    if "data" in response_data and "token" in response_data["data"]:
        return response_data["data"]["token"]["access_token"]
    return response_data.get("access_token")


@pytest.fixture
def buyer_token(client):
    """
    Create a buyer user and return authentication token.
    
    Returns:
        str: JWT access token for buyer
    """
    # Register buyer
    reg_response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "buyer_test@example.com",
            "username": "buyer_test",
            "password": "TestPass123!",
            "full_name": "Test Buyer",
            "phone": "9876540000",
            "role": "BUYER",
            "city": "Mumbai",
            "state": "Maharashtra"
        }
    )
    
    if reg_response.status_code not in (200, 201):
        print(f"Registration failed: {reg_response.status_code} - {reg_response.json()}")
    
    # Login
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "buyer_test@example.com",
            "password": "TestPass123!"
        }
    )
    
    if response.status_code != 200:
        print(f"Login failed: {response.status_code} - {response.json()}")
    
    # Handle new response format: {success: true, data: {token: {access_token: ...}}}
    response_data = response.json()
    if "data" in response_data and "token" in response_data["data"]:
        return response_data["data"]["token"]["access_token"]
    # Fallback to old format for compatibility
    return response_data.get("access_token")


# ==============================================================================
# AI TESTING FIXTURES
# ==============================================================================

@pytest.fixture
def test_vehicle(db_session, seller_token, client):
    """
    Create a test vehicle for AI testing.
    
    Returns:
        Vehicle: Vehicle instance with ACTIVE status
    """
    from app.models.vehicle import Vehicle, ListingStatus, FuelType, TransmissionType
    from app.models.user import User
    from app.models.seller import SellerProfile
    
    # Get seller user
    seller_user = db_session.query(User).filter(
        User.email == "seller_test@example.com"
    ).first()
    
    # Get seller profile
    seller_profile = db_session.query(SellerProfile).filter(
        SellerProfile.user_id == seller_user.id
    ).first()
    
    # Create vehicle
    vehicle = Vehicle(
        seller_id=seller_profile.id,
        brand="Maruti Suzuki",
        model="Swift",
        variant="VXI",
        manufacturing_year=2019,
        registration_year=2019,
        registration_number="MH12AB1234",
        fuel_type=FuelType.PETROL,
        transmission=TransmissionType.MANUAL,
        kilometers_driven=35000,
        num_owners=1,
        color="Red",
        selling_price=450000,
        location="Mumbai",
        engine_condition="Good",
        exterior_condition="Excellent",
        interior_condition="Good",
        accident_history="No major accidents",
        service_history="Regular service done",
        modifications="None",
        description="Well-maintained Swift in excellent condition",
        listing_status=ListingStatus.ACTIVE
    )
    
    db_session.add(vehicle)
    db_session.commit()
    db_session.refresh(vehicle)
    
    return vehicle


@pytest.fixture
def test_document(db_session, test_vehicle):
    """
    Create a test document for AI testing.
    
    Returns:
        VehicleDocument: Document instance
    """
    from app.models.document import VehicleDocument, DocumentType
    
    document = VehicleDocument(
        vehicle_id=test_vehicle.id,
        document_type=DocumentType.RC,
        document_url="/uploads/documents/test_rc.pdf",
        file_name="test_rc.pdf",
        file_size=1024000
    )
    
    db_session.add(document)
    db_session.commit()
    db_session.refresh(document)
    
    return document


@pytest.fixture
def test_vehicles_for_comparison(db_session, seller_token, client):
    """
    Create multiple test vehicles for comparison testing.
    
    Returns:
        List[Vehicle]: List of vehicle instances
    """
    from app.models.vehicle import Vehicle, ListingStatus, FuelType, TransmissionType
    from app.models.user import User
    from app.models.seller import SellerProfile
    
    # Get seller user
    seller_user = db_session.query(User).filter(
        User.email == "seller_test@example.com"
    ).first()
    
    # Get seller profile
    seller_profile = db_session.query(SellerProfile).filter(
        SellerProfile.user_id == seller_user.id
    ).first()
    
    vehicles = []
    
    # Vehicle 1: Maruti Swift
    v1 = Vehicle(
        seller_id=seller_profile.id,
        brand="Maruti Suzuki",
        model="Swift",
        variant="VXI",
        manufacturing_year=2019,
        registration_year=2019,
        registration_number="MH12AB1234",
        fuel_type=FuelType.PETROL,
        transmission=TransmissionType.MANUAL,
        kilometers_driven=35000,
        num_owners=1,
        color="Red",
        selling_price=450000,
        location="Mumbai",
        listing_status=ListingStatus.ACTIVE
    )
    vehicles.append(v1)
    
    # Vehicle 2: Hyundai i20
    v2 = Vehicle(
        seller_id=seller_profile.id,
        brand="Hyundai",
        model="i20",
        variant="Sportz",
        manufacturing_year=2020,
        registration_year=2020,
        registration_number="MH12CD5678",
        fuel_type=FuelType.PETROL,
        transmission=TransmissionType.AUTOMATIC,
        kilometers_driven=25000,
        num_owners=1,
        color="White",
        selling_price=550000,
        location="Mumbai",
        listing_status=ListingStatus.ACTIVE
    )
    vehicles.append(v2)
    
    # Vehicle 3: Honda City
    v3 = Vehicle(
        seller_id=seller_profile.id,
        brand="Honda",
        model="City",
        variant="VX",
        manufacturing_year=2018,
        registration_year=2018,
        registration_number="MH12EF9012",
        fuel_type=FuelType.DIESEL,
        transmission=TransmissionType.MANUAL,
        kilometers_driven=55000,
        num_owners=2,
        color="Silver",
        selling_price=520000,
        location="Mumbai",
        listing_status=ListingStatus.ACTIVE
    )
    vehicles.append(v3)
    
    # Vehicle 4: Maruti Baleno
    v4 = Vehicle(
        seller_id=seller_profile.id,
        brand="Maruti Suzuki",
        model="Baleno",
        variant="Alpha",
        manufacturing_year=2021,
        registration_year=2021,
        registration_number="MH12GH3456",
        fuel_type=FuelType.PETROL,
        transmission=TransmissionType.AUTOMATIC,
        kilometers_driven=15000,
        num_owners=1,
        color="Blue",
        selling_price=650000,
        location="Mumbai",
        listing_status=ListingStatus.ACTIVE
    )
    vehicles.append(v4)
    
    # Vehicle 5: Tata Nexon
    v5 = Vehicle(
        seller_id=seller_profile.id,
        brand="Tata",
        model="Nexon",
        variant="XZ+",
        manufacturing_year=2020,
        registration_year=2020,
        registration_number="MH12IJ7890",
        fuel_type=FuelType.DIESEL,
        transmission=TransmissionType.MANUAL,
        kilometers_driven=40000,
        num_owners=1,
        color="Red",
        selling_price=750000,
        location="Mumbai",
        listing_status=ListingStatus.ACTIVE
    )
    vehicles.append(v5)
    
    db_session.add_all(vehicles)
    db_session.commit()
    
    for v in vehicles:
        db_session.refresh(v)
    
    return vehicles



# ==============================================================================
# PHASE 12: USER OBJECT FIXTURES
# ==============================================================================

@pytest.fixture
def test_seller(db_session, seller_token, client):
    """
    Get the seller user object.
    
    Returns:
        User: Seller user instance
    """
    from app.models.user import User
    
    seller_user = db_session.query(User).filter(
        User.email == "seller_test@example.com"
    ).first()
    
    return seller_user


@pytest.fixture
def test_buyer(db_session, buyer_token, client):
    """
    Get the buyer user object.
    
    Returns:
        User: Buyer user instance
    """
    from app.models.user import User
    
    buyer_user = db_session.query(User).filter(
        User.email == "buyer_test@example.com"
    ).first()
    
    return buyer_user


@pytest.fixture
def test_admin(db_session, admin_token, client):
    """
    Get the admin user object.
    
    Returns:
        User: Admin user instance
    """
    from app.models.user import User
    
    admin_user = db_session.query(User).filter(
        User.email == "admin_test@example.com"
    ).first()
    
    return admin_user


@pytest.fixture
def auth_headers_seller(seller_token):
    """
    Get authorization headers for seller.
    
    Returns:
        dict: Headers with Bearer token
    """
    return {"Authorization": f"Bearer {seller_token}"}


@pytest.fixture
def auth_headers_buyer(buyer_token):
    """
    Get authorization headers for buyer.
    
    Returns:
        dict: Headers with Bearer token
    """
    return {"Authorization": f"Bearer {buyer_token}"}


@pytest.fixture
def auth_headers_admin(admin_token):
    """
    Get authorization headers for admin.
    
    Returns:
        dict: Headers with Bearer token
    """
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture
def test_seller_token(seller_token):
    """Alias for seller_token used by legacy financial/refund test suites."""
    return seller_token


@pytest.fixture
def test_buyer_token(buyer_token):
    """Alias for buyer_token used by legacy financial/refund test suites."""
    return buyer_token
