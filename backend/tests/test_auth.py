"""
Authentication Tests

Comprehensive tests for authentication and authorization functionality.
"""

import pytest
from fastapi import status
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.user import User, UserRole
from app.models.seller import SellerProfile
from app.models.buyer import BuyerProfile
from app.services.auth_service import AuthService
from app.core.security import create_access_token


class TestUserRegistration:
    """Test user registration functionality."""
    
    def test_register_seller_success(self, client: TestClient, db_session: Session):
        """Test successful seller registration."""
        response = client.post("/api/v1/auth/register", json={
            "email": "seller@test.com",
            "password": "TestPass123",
            "role": "SELLER",
            "full_name": "Test Seller",
            "phone": "9876543210",
            "city": "Mumbai",
            "state": "Maharashtra"
        })
        
        assert response.status_code == status.HTTP_201_CREATED
        data = response.json()
        assert data["success"] is True
        assert data["data"]["user"]["email"] == "seller@test.com"
        assert data["data"]["user"]["role"] == "SELLER"
        assert data["data"]["profile"]["full_name"] == "Test Seller"
        assert data["data"]["profile"]["city"] == "Mumbai"
    
    def test_register_buyer_success(self, client: TestClient, db_session: Session):
        """Test successful buyer registration."""
        response = client.post("/api/v1/auth/register", json={
            "email": "buyer@test.com",
            "password": "TestPass123",
            "role": "BUYER",
            "full_name": "Test Buyer",
            "phone": "9876543211",
            "budget_min": 300000,
            "budget_max": 600000
        })
        
        assert response.status_code == status.HTTP_201_CREATED
        data = response.json()
        assert data["success"] is True
        assert data["data"]["user"]["email"] == "buyer@test.com"
        assert data["data"]["user"]["role"] == "BUYER"
        assert data["data"]["profile"]["full_name"] == "Test Buyer"
    
    def test_register_duplicate_email(self, client: TestClient, db_session: Session):
        """Test registration with duplicate email fails."""
        # First registration
        client.post("/api/v1/auth/register", json={
            "email": "duplicate@test.com",
            "password": "TestPass123",
            "role": "SELLER",
            "full_name": "Test User",
            "phone": "9876543212",
            "city": "Delhi",
            "state": "Delhi"
        })
        
        # Second registration with same email
        response = client.post("/api/v1/auth/register", json={
            "email": "duplicate@test.com",
            "password": "TestPass456",
            "role": "BUYER",
            "full_name": "Another User",
            "phone": "9876543213"
        })
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "already registered" in response.json()["detail"].lower()
    
    def test_register_weak_password(self, client: TestClient, db_session: Session):
        """Test registration with weak password fails."""
        response = client.post("/api/v1/auth/register", json={
            "email": "weak@test.com",
            "password": "weak",  # Too short, no uppercase, no digit
            "role": "BUYER",
            "full_name": "Test User",
            "phone": "9876543214"
        })
        
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
    
    def test_register_invalid_email(self, client: TestClient, db_session: Session):
        """Test registration with invalid email fails."""
        response = client.post("/api/v1/auth/register", json={
            "email": "invalid-email",  # Missing @
            "password": "TestPass123",
            "role": "BUYER",
            "full_name": "Test User",
            "phone": "9876543215"
        })
        
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
    
    def test_register_seller_without_city(self, client: TestClient, db_session: Session):
        """Test seller registration without city fails."""
        response = client.post("/api/v1/auth/register", json={
            "email": "nocity@test.com",
            "password": "TestPass123",
            "role": "SELLER",
            "full_name": "Test Seller",
            "phone": "9876543216"
            # Missing city and state
        })
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST


class TestUserLogin:
    """Test user login functionality."""
    
    def test_login_success(self, client: TestClient, db_session: Session):
        """Test successful login."""
        # Register user first
        client.post("/api/v1/auth/register", json={
            "email": "login@test.com",
            "password": "TestPass123",
            "role": "SELLER",
            "full_name": "Login Test",
            "phone": "9876543217",
            "city": "Mumbai",
            "state": "Maharashtra"
        })
        
        # Login
        response = client.post("/api/v1/auth/login", json={
            "email": "login@test.com",
            "password": "TestPass123"
        })
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["success"] is True
        assert "access_token" in data["data"]["token"]
        assert data["data"]["token"]["token_type"] == "bearer"
        assert data["data"]["user"]["email"] == "login@test.com"
        assert data["data"]["user"]["last_login_at"] is not None
    
    def test_login_wrong_password(self, client: TestClient, db_session: Session):
        """Test login with wrong password fails."""
        # Register user
        client.post("/api/v1/auth/register", json={
            "email": "wrongpass@test.com",
            "password": "TestPass123",
            "role": "BUYER",
            "full_name": "Test User",
            "phone": "9876543218"
        })
        
        # Login with wrong password
        response = client.post("/api/v1/auth/login", json={
            "email": "wrongpass@test.com",
            "password": "WrongPass123"
        })
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert "incorrect" in response.json()["detail"].lower()
    
    def test_login_nonexistent_user(self, client: TestClient, db_session: Session):
        """Test login with non-existent email fails."""
        response = client.post("/api/v1/auth/login", json={
            "email": "nonexistent@test.com",
            "password": "TestPass123"
        })
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
    
    def test_login_inactive_user(self, client: TestClient, db_session: Session):
        """Test login with inactive user fails."""
        # Create inactive user directly in database
        user = User(
            email="inactive@test.com",
            password_hash="$2b$12$PGlmv.L/Nl4iVq0KpMSA/.LuiW8uoMr9guX1T6rnHzQmuxL7NLR.K",  # Valid bcrypt hash for 'TestPass123'
            role=UserRole.BUYER,
            is_active=False
        )
        db_session.add(user)
        db_session.commit()
        
        response = client.post("/api/v1/auth/login", json={
            "email": "inactive@test.com",
            "password": "TestPass123"
        })
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert "inactive" in response.json()["detail"].lower()


class TestGetCurrentUser:
    """Test getting current authenticated user."""
    
    def test_get_me_success(self, client: TestClient, db_session: Session, auth_headers):
        """Test GET /me returns current user."""
        response = client.get("/api/v1/auth/me", headers=auth_headers)
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["success"] is True
        assert "email" in data["data"]
        assert "profile" in data["data"]
    
    def test_get_me_without_token(self, client: TestClient, db_session: Session):
        """Test GET /me without token fails."""
        response = client.get("/api/v1/auth/me")
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
    
    def test_get_me_invalid_token(self, client: TestClient, db_session: Session):
        """Test GET /me with invalid token fails."""
        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer invalid_token"}
        )
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


class TestPasswordChange:
    """Test password change functionality."""
    
    def test_change_password_success(self, client: TestClient, db_session: Session, auth_headers):
        """Test successful password change."""
        response = client.post(
            "/api/v1/auth/change-password",
            headers=auth_headers,
            json={
                "current_password": "TestPass123",
                "new_password": "NewPass456"
            }
        )
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["success"] is True
    
    def test_change_password_wrong_current(self, client: TestClient, db_session: Session, auth_headers):
        """Test password change with wrong current password fails."""
        response = client.post(
            "/api/v1/auth/change-password",
            headers=auth_headers,
            json={
                "current_password": "WrongPass123",
                "new_password": "NewPass456"
            }
        )
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
    
    def test_change_password_weak_new(self, client: TestClient, db_session: Session, auth_headers):
        """Test password change with weak new password fails."""
        response = client.post(
            "/api/v1/auth/change-password",
            headers=auth_headers,
            json={
                "current_password": "TestPass123",
                "new_password": "weak"
            }
        )
        
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
    
    def test_change_password_same_as_current(self, client: TestClient, db_session: Session, auth_headers):
        """Test password change with same password fails."""
        response = client.post(
            "/api/v1/auth/change-password",
            headers=auth_headers,
            json={
                "current_password": "TestPass123",
                "new_password": "TestPass123"
            }
        )
        
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


class TestPasswordReset:
    """Test password reset functionality."""
    
    def test_forgot_password_success(self, client: TestClient, db_session: Session):
        """Test forgot password request."""
        # Register user first
        client.post("/api/v1/auth/register", json={
            "email": "reset@test.com",
            "password": "TestPass123",
            "role": "BUYER",
            "full_name": "Reset Test",
            "phone": "9876543219"
        })
        
        response = client.post("/api/v1/auth/forgot-password", json={
            "email": "reset@test.com"
        })
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["success"] is True
        # In production, reset_token should not be returned
        assert "reset_token" in data["data"]
    
    def test_forgot_password_nonexistent_email(self, client: TestClient, db_session: Session):
        """Test forgot password with non-existent email."""
        response = client.post("/api/v1/auth/forgot-password", json={
            "email": "nonexistent@test.com"
        })
        
        # Should still return success (don't reveal if email exists)
        assert response.status_code == status.HTTP_200_OK
    
    def test_reset_password_success(self, client: TestClient, db_session: Session):
        """Test password reset with valid token."""
        # Register user
        client.post("/api/v1/auth/register", json={
            "email": "resetvalid@test.com",
            "password": "TestPass123",
            "role": "BUYER",
            "full_name": "Reset Test",
            "phone": "9876543220"
        })
        
        # Get reset token
        forgot_response = client.post("/api/v1/auth/forgot-password", json={
            "email": "resetvalid@test.com"
        })
        reset_token = forgot_response.json()["data"]["reset_token"]
        
        # Reset password
        response = client.post("/api/v1/auth/reset-password", json={
            "token": reset_token,
            "new_password": "NewPass456"
        })
        
        assert response.status_code == status.HTTP_200_OK
        
        # Try logging in with new password
        login_response = client.post("/api/v1/auth/login", json={
            "email": "resetvalid@test.com",
            "password": "NewPass456"
        })
        assert login_response.status_code == status.HTTP_200_OK
    
    def test_reset_password_invalid_token(self, client: TestClient, db_session: Session):
        """Test password reset with invalid token fails."""
        response = client.post("/api/v1/auth/reset-password", json={
            "token": "invalid_token",
            "new_password": "NewPass456"
        })
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST


class TestTokenRefresh:
    """Test token refresh functionality."""
    
    def test_refresh_token_success(self, client: TestClient, db_session: Session, auth_headers):
        """Test token refresh with valid token."""
        response = client.post("/api/v1/auth/refresh", headers=auth_headers)
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["success"] is True
        assert "access_token" in data["data"]
        assert data["data"]["token_type"] == "bearer"
    
    def test_refresh_token_invalid(self, client: TestClient, db_session: Session):
        """Test token refresh with invalid token fails."""
        response = client.post(
            "/api/v1/auth/refresh",
            headers={"Authorization": "Bearer invalid_token"}
        )
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


class TestLogout:
    """Test logout functionality."""
    
    def test_logout_success(self, client: TestClient, db_session: Session, auth_headers):
        """Test logout endpoint."""
        response = client.post("/api/v1/auth/logout", headers=auth_headers)
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["success"] is True


class TestAuthService:
    """Test AuthService methods directly."""
    
    def test_register_user_service(self, db_session: Session):
        """Test user registration via service."""
        from app.schemas.auth import UserRegister
        
        user_data = UserRegister(
            email="service@test.com",
            password="TestPass123",
            role=UserRole.SELLER,
            full_name="Service Test",
            phone="9876543221",
            city="Pune",
            state="Maharashtra"
        )
        
        result = AuthService.register_user(db_session, user_data)
        
        assert result["user"].email == "service@test.com"
        assert result["profile"].full_name == "Service Test"
    
    def test_authenticate_user_service(self, db_session: Session):
        """Test user authentication via service."""
        from app.schemas.auth import UserRegister
        
        # Register user
        user_data = UserRegister(
            email="auth@test.com",
            password="TestPass123",
            role=UserRole.BUYER,
            full_name="Auth Test",
            phone="9876543222"
        )
        AuthService.register_user(db_session, user_data)
        
        # Authenticate
        user = AuthService.authenticate_user(db_session, "auth@test.com", "TestPass123")
        
        assert user is not None
        assert user.email == "auth@test.com"
    
    def test_create_token_for_user(self, db_session: Session, sample_user):
        """Test token creation."""
        token = AuthService.create_token_for_user(sample_user)
        
        assert token.access_token is not None
        assert token.token_type == "bearer"
        assert token.expires_in == 3600
    
    def test_verify_token(self, db_session: Session, sample_user):
        """Test token verification."""
        # Create token
        token = AuthService.create_token_for_user(sample_user)
        
        # Verify token
        token_data = AuthService.verify_token(token.access_token)
        
        assert token_data.user_id == sample_user.id
        assert token_data.email == sample_user.email
        assert token_data.role == sample_user.role


# ======================
# PYTEST FIXTURES
# ======================

@pytest.fixture
def sample_user(db_session: Session):
    """Create a sample user for testing."""
    from app.core.security import hash_password
    
    user = User(
        email="testuser@test.com",
        password_hash=hash_password("TestPass123"),
        role=UserRole.SELLER,
        is_active=True,
        is_verified=False
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    
    # Create seller profile
    profile = SellerProfile(
        user_id=user.id,
        full_name="Test User",
        phone="9876543223",
        city="Mumbai",
        state="Maharashtra"
    )
    db_session.add(profile)
    db_session.commit()
    
    return user


@pytest.fixture
def auth_headers(db_session: Session, sample_user: User):
    """Create authentication headers with valid token."""
    token = AuthService.create_token_for_user(sample_user)
    return {"Authorization": f"Bearer {token.access_token}"}


# Interview Explanation:
# ---------------------
# 
# Testing Strategy:
# 
# 1. Test Pyramid:
#    - Unit tests: Service layer methods
#    - Integration tests: API endpoints with database
#    - End-to-end tests: Complete user flows
# 
# 2. Test Organization:
#    - Classes group related tests
#    - Clear test names (test_<action>_<condition>)
#    - Each test is independent
#    - Fixtures provide test data
# 
# 3. What to Test:
#    - Happy path: Expected successful behavior
#    - Error cases: Invalid input, auth failures
#    - Edge cases: Duplicate emails, weak passwords
#    - Security: Token validation, role checks
# 
# 4. Fixtures Benefits:
#    - sample_user: Reusable test user
#    - auth_headers: Reusable authentication
#    - db_session: Automatic cleanup
#    - Reduces code duplication
# 
# 5. Test Database:
#    - SQLite in-memory (fast)
#    - Isolated (no side effects)
#    - Fresh for each test
#    - Automatic rollback
# 
# 6. API Testing:
#    - TestClient simulates HTTP requests
#    - No server needed
#    - Fast execution
#    - Full request/response cycle
# 
# 7. Assertions:
#    - Check status codes
#    - Validate response structure
#    - Verify data correctness
#    - Confirm side effects (DB changes)
# 
# 8. Security Testing:
#    - Invalid tokens rejected
#    - Weak passwords rejected
#    - Inactive users blocked
#    - Duplicate emails prevented
# 
# 9. Coverage Goals:
#    - All endpoints tested
#    - All error paths tested
#    - All service methods tested
#    - Critical business logic covered
# 
# 10. Test Data:
#     - Use realistic data
#     - Avoid hardcoded IDs
#     - Clean up after tests
#     - Isolate test data
