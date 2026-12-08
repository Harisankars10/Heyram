"""
FastAPI Dependencies for Authentication and Authorization

Dependencies are reusable functions that can be injected into route handlers
to perform common tasks like authentication and authorization.
"""

from typing import Optional
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_token


# HTTP Bearer token security scheme
# This extracts the token from the Authorization header
security = HTTPBearer()


async def get_current_user_id(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> str:
    """
    Get the current authenticated user's ID from JWT token.
    
    This dependency:
    1. Extracts token from Authorization header
    2. Decodes and verifies the token
    3. Returns the user ID
    4. Raises 401 if token is invalid
    
    Usage in route:
        @router.get("/profile")
        async def get_profile(user_id: str = Depends(get_current_user_id)):
            # user_id is automatically extracted from token
            return {"user_id": user_id}
    
    Args:
        credentials: Automatically injected by FastAPI from Authorization header
        
    Returns:
        str: User ID from token
        
    Raises:
        HTTPException: 401 if token is invalid or expired
    """
    token = credentials.credentials
    payload = decode_token(token)
    
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    user_id = payload.get("sub")
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    return user_id


async def get_current_user_role(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> str:
    """
    Get the current authenticated user's role from JWT token.
    
    Returns:
        str: User role (SELLER, BUYER, or ADMIN)
        
    Raises:
        HTTPException: 401 if token is invalid
    """
    token = credentials.credentials
    payload = decode_token(token)
    
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    role = payload.get("role")
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    return role


async def get_current_user_data(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> dict:
    """
    Get complete user data from JWT token.
    
    Returns:
        dict: Dictionary containing user_id, email, and role
    """
    token = credentials.credentials
    payload = decode_token(token)
    
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    return {
        "user_id": payload.get("sub"),
        "email": payload.get("email"),
        "role": payload.get("role")
    }


class RoleChecker:
    """
    Dependency class to check if user has required role.
    
    This class allows role-based access control in routes.
    
    Usage:
        require_seller = RoleChecker(["SELLER"])
        require_admin = RoleChecker(["ADMIN"])
        require_seller_or_buyer = RoleChecker(["SELLER", "BUYER"])
        
        @router.get("/seller-only")
        async def seller_route(user_data: dict = Depends(require_seller)):
            return {"message": "Only sellers can access this"}
    """
    
    def __init__(self, allowed_roles: list[str]):
        """
        Initialize role checker with allowed roles.
        
        Args:
            allowed_roles: List of roles that can access the endpoint
        """
        self.allowed_roles = allowed_roles
    
    async def __call__(
        self,
        user_data: dict = Depends(get_current_user_data)
    ) -> dict:
        """
        Check if user's role is in allowed roles.
        
        Args:
            user_data: User data from token (injected automatically)
            
        Returns:
            dict: User data if role is allowed
            
        Raises:
            HTTPException: 403 if user doesn't have required role
        """
        user_role = user_data.get("role")
        
        if user_role not in self.allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required roles: {', '.join(self.allowed_roles)}"
            )
        
        return user_data


# Pre-configured role checkers for common use cases
require_seller = RoleChecker(["SELLER"])
require_buyer = RoleChecker(["BUYER"])
require_admin = RoleChecker(["ADMIN"])
require_seller_or_buyer = RoleChecker(["SELLER", "BUYER"])
require_any_authenticated = RoleChecker(["SELLER", "BUYER", "ADMIN"])


# Interview Explanation:
# ---------------------
# 
# FastAPI Dependency Injection:
# 
# 1. What are Dependencies?
#    - Reusable functions that run before route handlers
#    - Can perform authentication, validation, database access, etc.
#    - Results are automatically injected into route parameters
# 
# 2. How it Works:
#    @router.get("/profile")
#    async def get_profile(user_id: str = Depends(get_current_user_id)):
#        # FastAPI automatically:
#        # 1. Calls get_current_user_id()
#        # 2. Passes result as user_id parameter
#        # 3. If dependency raises exception, route never executes
# 
# 3. Benefits:
#    - Code reuse (write authentication once, use everywhere)
#    - Automatic validation (401 errors handled automatically)
#    - Clean code (route handlers focus on business logic)
#    - Type safety (FastAPI validates parameter types)
# 
# 4. Authorization Flow:
#    Request → HTTPBearer extracts token → decode_token verifies it
#    → check role → if valid, run route → if invalid, return 401/403
# 
# 5. Role-Based Access Control (RBAC):
#    - Each user has ONE role (SELLER, BUYER, or ADMIN)
#    - RoleChecker validates role before allowing access
#    - Different endpoints require different roles
#    - Example: Only sellers can create vehicle listings
# 
# 6. Security Considerations:
#    - Token verification happens on EVERY protected request
#    - Invalid tokens immediately return 401
#    - Wrong role returns 403 (authenticated but not authorized)
#    - No business logic runs if authentication fails
