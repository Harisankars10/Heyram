"""
FastAPI Dependencies for Authentication and Authorization

Dependencies are reusable functions that can be injected into route handlers
to perform common tasks like authentication and authorization.
"""

from typing import Optional, List
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.services.auth_service import AuthService
from app.models.user import User, UserRole


# HTTP Bearer token security scheme
# This extracts the token from the Authorization header
security = HTTPBearer()


def get_db():
    """
    Database session dependency.
    
    Creates a new database session for each request and closes it after.
    
    Usage:
        @router.get("/users")
        def get_users(db: Session = Depends(get_db)):
            users = db.query(User).all()
            return users
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
) -> User:
    """
    Get current authenticated user from JWT token.
    
    This dependency:
    1. Extracts token from Authorization header
    2. Verifies and decodes the token
    3. Gets user from database
    4. Returns User object
    5. Raises 401 if token is invalid or user not found
    
    Usage:
        @router.get("/profile")
        def get_profile(current_user: User = Depends(get_current_user)):
            return {"email": current_user.email, "role": current_user.role}
    
    Args:
        credentials: Automatically injected by FastAPI from Authorization header
        db: Database session
        
    Returns:
        User: Authenticated user object
        
    Raises:
        HTTPException: 401 if token is invalid, expired, or user not found
    """
    token = credentials.credentials
    
    # Verify token and get token data
    token_data = AuthService.verify_token(token)
    
    # Get user from database
    user = AuthService.get_user_by_id(db, token_data.user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    return user


async def get_current_active_user(
    current_user: User = Depends(get_current_user)
) -> User:
    """
    Get current authenticated and ACTIVE user.
    
    Checks if user is active before allowing access.
    
    Usage:
        @router.post("/create-listing")
        def create_listing(current_user: User = Depends(get_current_active_user)):
            # Only active users can create listings
            return {"message": "Listing created"}
    
    Args:
        current_user: User from get_current_user dependency
        
    Returns:
        User: Active user object
        
    Raises:
        HTTPException: 403 if user account is inactive
    """
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user account. Contact support."
        )
    
    return current_user


async def get_current_verified_user(
    current_user: User = Depends(get_current_active_user)
) -> User:
    """
    Get current authenticated, active, and VERIFIED user.
    
    Checks if user is verified before allowing access.
    Useful for sensitive operations that require verified users.
    
    Args:
        current_user: User from get_current_active_user dependency
        
    Returns:
        User: Verified user object
        
    Raises:
        HTTPException: 403 if user email is not verified
    """
    if not current_user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email verification required. Please verify your email."
        )
    
    return current_user


class RoleChecker:
    """
    Dependency class for role-based access control.
    
    Verifies that the authenticated user has one of the allowed roles.
    
    Usage:
        # Create role checker
        require_seller = RoleChecker([UserRole.SELLER])
        require_admin = RoleChecker([UserRole.ADMIN])
        require_seller_or_buyer = RoleChecker([UserRole.SELLER, UserRole.BUYER])
        
        # Use in route
        @router.post("/vehicles")
        def create_vehicle(
            current_user: User = Depends(require_seller),
            db: Session = Depends(get_db)
        ):
            # Only sellers can access this endpoint
            return {"message": "Vehicle created"}
    """
    
    def __init__(self, allowed_roles: List[UserRole]):
        """
        Initialize role checker with allowed roles.
        
        Args:
            allowed_roles: List of UserRole enums that can access the endpoint
        """
        self.allowed_roles = allowed_roles
    
    async def __call__(
        self,
        current_user: User = Depends(get_current_active_user)
    ) -> User:
        """
        Check if user's role is in allowed roles.
        
        Args:
            current_user: User from get_current_active_user dependency
            
        Returns:
            User: User object if role is allowed
            
        Raises:
            HTTPException: 403 if user doesn't have required role
        """
        if current_user.role not in self.allowed_roles:
            roles_str = ", ".join([role.value for role in self.allowed_roles])
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required roles: {roles_str}"
            )
        
        return current_user


# Pre-configured role checkers for common use cases
require_seller = RoleChecker([UserRole.SELLER])
require_buyer = RoleChecker([UserRole.BUYER])
require_admin = RoleChecker([UserRole.ADMIN])
require_seller_or_buyer = RoleChecker([UserRole.SELLER, UserRole.BUYER])
require_any_role = RoleChecker([UserRole.SELLER, UserRole.BUYER, UserRole.ADMIN])


# Interview Explanation:
# ---------------------
# 
# FastAPI Dependency Injection:
# 
# 1. What are Dependencies?
#    - Reusable functions that run before route handlers
#    - Can perform authentication, validation, database access, etc.
#    - Results are automatically injected into route parameters
#    - Chain dependencies (one depends on another)
# 
# 2. Dependency Chain:
#    get_current_user → get_current_active_user → get_current_verified_user
#    Each level adds more validation:
#    - get_current_user: Valid token + user exists
#    - get_current_active_user: + account is active
#    - get_current_verified_user: + email is verified
# 
# 3. How it Works:
#    @router.get("/profile")
#    async def get_profile(current_user: User = Depends(get_current_user)):
#        # FastAPI automatically:
#        # 1. Calls security() to extract token
#        # 2. Calls get_db() to create database session
#        # 3. Calls get_current_user() with token and db
#        # 4. Passes result as current_user parameter
#        # 5. If any step fails, route never executes
# 
# 4. Benefits:
#    - Code reuse (write authentication once, use everywhere)
#    - Automatic validation (401/403 errors handled automatically)
#    - Clean code (route handlers focus on business logic)
#    - Type safety (FastAPI validates parameter types)
#    - Composable (combine dependencies)
# 
# 5. Authorization Flow:
#    Request with token
#    → HTTPBearer extracts token from Authorization header
#    → AuthService.verify_token() decodes and validates token
#    → Database query gets user by ID
#    → Check if user is active
#    → Check if user has required role
#    → If all checks pass, run route handler
#    → If any check fails, return 401 or 403
# 
# 6. Role-Based Access Control (RBAC):
#    - Each user has ONE role (SELLER, BUYER, or ADMIN)
#    - RoleChecker validates role before allowing access
#    - Different endpoints require different roles
#    - Example: Only sellers can create vehicle listings
#    
#    Seller-only route:
#    @router.post("/vehicles")
#    def create_vehicle(user: User = Depends(require_seller)):
#        # Only sellers reach here
#    
#    Seller or Buyer route:
#    @router.get("/search")
#    def search(user: User = Depends(require_seller_or_buyer)):
#        # Both sellers and buyers can search
# 
# 7. Security Considerations:
#    - Token verification happens on EVERY protected request
#    - Invalid tokens immediately return 401
#    - Wrong role returns 403 (authenticated but not authorized)
#    - No business logic runs if authentication fails
#    - Database session automatically closed (try/finally)
# 
# 8. Performance:
#    - Database query on every request (gets user)
#    - Consider caching user data (Redis)
#    - Short token expiry (1 hour) balances security/performance
#    - Connection pooling reduces DB overhead
# 
# 9. Why async functions?
#    - FastAPI supports both sync and async
#    - async allows non-blocking I/O
#    - Better performance under high load
#    - Can mix sync database queries with async handlers
# 
# 10. Dependency Injection vs Middleware:
#     - Dependencies: Run for specific routes
#     - Middleware: Run for ALL requests
#     - Use dependencies for authentication (not all routes need it)
#     - Use middleware for logging (all routes need it)
