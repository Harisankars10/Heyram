"""
Pytest Configuration and Fixtures

This file contains shared test fixtures used across all test files.
Fixtures are reusable components that set up test environments.
"""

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
