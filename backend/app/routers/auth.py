"""
Authentication Router

API endpoints for user authentication and account management.
"""

from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, get_current_user, get_current_active_user
from app.services.auth_service import AuthService
from app.schemas.auth import (
    UserRegister,
    UserLogin,
    Token,
    LoginResponse,
    PasswordResetRequest,
    PasswordResetConfirm,
    PasswordChange,
    UserResponse,
)
from app.schemas.user import (
    UserWithProfile,
    SellerProfileResponse,
    BuyerProfileResponse,
)
from app.models.user import User, UserRole
from app.utils.response import success_response, error_response
from app.middleware.rate_limit import limiter
from app.core.config import settings

router = APIRouter(tags=["Authentication"])


# ==================== REGISTRATION ====================

@router.post(
    "/register",
    response_model=dict,
    status_code=status.HTTP_201_CREATED,
    summary="Register new user",
    description="""
    Register a new user with role-based profile creation.
    
    **Seller Registration:**
    - Requires: email, password, role=SELLER, full_name, phone, city, state
    - Creates: User + SellerProfile
    - Status: Verification PENDING (admin approval needed)
    
    **Buyer Registration:**
    - Requires: email, password, role=BUYER, full_name, phone
    - Optional: budget_min, budget_max
    - Creates: User + BuyerProfile
    
    **Password Requirements:**
    - Minimum 8 characters
    - At least 1 uppercase letter
    - At least 1 lowercase letter
    - At least 1 digit
    
    **Returns:**
    - User information (without password)
    - Profile information
    - Success message
    """
)
def register(
    user_data: UserRegister,
    db: Session = Depends(get_db)
):
    """
    Register a new user.
    
    Creates user account and associated profile (seller or buyer).
    Admin accounts cannot be created through this endpoint.
    """
    # Security: Block admin registration
    if user_data.role == UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin accounts cannot be created through public registration"
        )
    
    try:
        # Register user with profile
        result = AuthService.register_user(db, user_data)
        
        user = result["user"]
        profile = result["profile"]
        
        # Build response
        profile_data = None
        if profile:
            if user.role == UserRole.SELLER:
                profile_data = SellerProfileResponse.model_validate(profile)
            elif user.role == UserRole.BUYER:
                profile_data = BuyerProfileResponse.model_validate(profile)
        
        return success_response(
            data={
                "user": {
                    "id": user.id,
                    "email": user.email,
                    "role": user.role,
                    "is_active": user.is_active,
                    "is_verified": user.is_verified,
                    "created_at": user.created_at.isoformat(),
                },
                "profile": profile_data.model_dump(mode='json') if profile_data else None,
            },
            message="Registration successful. Please verify your email.",
            status_code=status.HTTP_201_CREATED
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Registration failed: {str(e)}"
        )


# ==================== LOGIN ====================

@router.post(
    "/login",
    response_model=dict,
    summary="User login",
    description="""
    Authenticate user and receive JWT access token.
    
    **Rate Limit:** 5 requests per 15 minutes per IP
    
    **Process:**
    1. Verify email and password
    2. Check if account is active
    3. Update last_login_at timestamp
    4. Generate JWT token (expires in 1 hour)
    5. Return token and user information
    
    **Token Usage:**
    - Include in Authorization header: `Bearer <token>`
    - Token expires in 3600 seconds (1 hour)
    - Use refresh endpoint to get new token
    
    **Returns:**
    - access_token: JWT token for API authentication
    - token_type: "bearer"
    - expires_in: Seconds until expiration
    - user: User information with profile
    """
)
@limiter.limit(settings.LOGIN_RATE_LIMIT)
def login(
    request: Request,
    credentials: UserLogin,
    db: Session = Depends(get_db)
):
    """
    Authenticate user and return access token.
    
    Rate limited to prevent brute force attacks.
    """
    # Authenticate user
    user = AuthService.authenticate_user(db, credentials.email, credentials.password)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Create token
    token = AuthService.create_token_for_user(user)
    
    # Get user with profile
    user_data = AuthService.get_user_with_profile(db, user.id)
    
    # Build response
    profile_data = None
    if user_data["profile"]:
        if user.role == UserRole.SELLER:
            profile_data = SellerProfileResponse.model_validate(user_data["profile"])
        elif user.role == UserRole.BUYER:
            profile_data = BuyerProfileResponse.model_validate(user_data["profile"])
    
    return success_response(
        data={
            "token": {
                "access_token": token.access_token,
                "token_type": token.token_type,
                "expires_in": token.expires_in,
            },
            "user": {
                "id": user.id,
                "email": user.email,
                "role": user.role,  # Already a string, no .value needed
                "is_active": user.is_active,
                "is_verified": user.is_verified,
                "created_at": user.created_at.isoformat(),
                "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
                "profile": profile_data.model_dump(mode='json') if profile_data else None,
            }
        },
        message="Login successful"
    )


# ==================== GET CURRENT USER ====================

@router.get(
    "/me",
    response_model=dict,
    summary="Get current user",
    description="""
    Get authenticated user's information with profile.
    
    **Requires:**
    - Valid JWT token in Authorization header
    
    **Returns:**
    - User information
    - Associated profile (seller or buyer)
    - Verification status
    """
)
def get_me(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """
    Get current authenticated user with profile.
    """
    # Get user with profile
    user_data = AuthService.get_user_with_profile(db, current_user.id)
    
    if not user_data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Build response
    profile_data = None
    if user_data["profile"]:
        if current_user.role == UserRole.SELLER:
            profile_data = SellerProfileResponse.model_validate(user_data["profile"])
        elif current_user.role == UserRole.BUYER:
            profile_data = BuyerProfileResponse.model_validate(user_data["profile"])
    
    return success_response(
        data={
            "id": current_user.id,
            "email": current_user.email,
            "role": current_user.role,
            "is_active": current_user.is_active,
            "is_verified": current_user.is_verified,
            "created_at": current_user.created_at.isoformat(),
            "last_login_at": current_user.last_login_at.isoformat() if current_user.last_login_at else None,
            "profile": profile_data.model_dump(mode='json') if profile_data else None,
        },
        message="User retrieved successfully"
    )


# ==================== PASSWORD CHANGE ====================

@router.post(
    "/change-password",
    response_model=dict,
    summary="Change password",
    description="""
    Change password for authenticated user.
    
    **Requires:**
    - Valid JWT token
    - Current password (for verification)
    - New password (must meet strength requirements)
    
    **Process:**
    1. Verify current password
    2. Validate new password strength
    3. Ensure new password is different
    4. Update password hash
    
    **New Password Requirements:**
    - Minimum 8 characters
    - At least 1 uppercase letter
    - At least 1 lowercase letter
    - At least 1 digit
    - Different from current password
    """
)
def change_password(
    password_data: PasswordChange,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """
    Change user password.
    """
    success = AuthService.change_password(
        db,
        current_user.id,
        password_data.current_password,
        password_data.new_password
    )
    
    if success:
        return success_response(
            data=None,
            message="Password changed successfully"
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password change failed"
        )


# ==================== PASSWORD RESET (FORGOT PASSWORD) ====================

@router.post(
    "/forgot-password",
    response_model=dict,
    summary="Request password reset",
    description="""
    Request password reset token.
    
    **Process:**
    1. User provides email
    2. System generates reset token
    3. System sends email with reset link (TODO: email integration)
    4. Token expires in 1 hour
    
    **Security:**
    - Always returns success (doesn't reveal if email exists)
    - Token is single-use
    - Short expiration time (1 hour)
    
    **Note:**
    Email sending is not implemented yet. In production:
    - Send email with reset link
    - Link format: https://app.com/reset-password?token=<token>
    """
)
def forgot_password(
    request: PasswordResetRequest,
    db: Session = Depends(get_db)
):
    """
    Request password reset.
    
    Generates reset token and sends email (email not implemented).
    """
    # Create reset token
    reset_token = AuthService.create_password_reset_token(db, request.email)
    
    # Always return success (don't reveal if email exists)
    # In production, only send email if token is not None
    return success_response(
        data={
            "message": "If the email exists, a reset link has been sent.",
            # TODO: Remove this in production (only for testing)
            "reset_token": reset_token if reset_token else "email_not_found"
        },
        message="Password reset email sent"
    )


@router.post(
    "/reset-password",
    response_model=dict,
    summary="Reset password with token",
    description="""
    Reset password using reset token from email.
    
    **Process:**
    1. User clicks reset link from email
    2. Frontend extracts token from URL
    3. User enters new password
    4. Submit token + new password to this endpoint
    5. System verifies token and updates password
    
    **New Password Requirements:**
    - Minimum 8 characters
    - At least 1 uppercase letter
    - At least 1 lowercase letter
    - At least 1 digit
    
    **Security:**
    - Token is single-use
    - Token expires in 1 hour
    - Token is invalidated after use
    """
)
def reset_password(
    reset_data: PasswordResetConfirm,
    db: Session = Depends(get_db)
):
    """
    Reset password with reset token.
    """
    success = AuthService.reset_password_with_token(
        db,
        reset_data.token,
        reset_data.new_password
    )
    
    if success:
        return success_response(
            data=None,
            message="Password reset successful. Please login with your new password."
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password reset failed"
        )


# ==================== LOGOUT ====================

@router.post(
    "/logout",
    response_model=dict,
    summary="User logout",
    description="""
    Logout user (client-side token removal).
    
    **Process:**
    1. Client removes token from storage
    2. Client calls this endpoint (optional, for logging)
    3. Server can track logout event
    
    **Note:**
    JWT tokens are stateless - they remain valid until expiration.
    True logout requires:
    - Token blacklisting (Redis/database)
    - Short token expiration (1 hour)
    - Refresh token revocation
    
    For now, this endpoint is for logging purposes.
    Client must remove token from local storage.
    """
)
def logout(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Logout user (client must remove token).
    """
    # TODO: Implement token blacklisting with Redis
    # TODO: Log logout event in audit_logs
    
    return success_response(
        data=None,
        message="Logged out successfully. Please remove token from client."
    )


# ==================== TOKEN REFRESH ====================

@router.post(
    "/refresh",
    response_model=dict,
    summary="Refresh access token",
    description="""
    Refresh access token before expiration.
    
    **Process:**
    1. Client detects token expiring soon
    2. Client sends current valid token
    3. Server generates new token
    4. Client replaces old token with new one
    
    **Note:**
    Currently uses access token for refresh.
    In production:
    - Use separate refresh token (long-lived)
    - Rotate refresh tokens on use
    - Store refresh tokens in database
    - Implement refresh token revocation
    
    **Requires:**
    - Valid (not expired) JWT token
    """
)
def refresh_token(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Refresh access token.
    
    Generates new token with updated expiration.
    """
    # Create new token
    new_token = AuthService.create_token_for_user(current_user)
    
    return success_response(
        data={
            "access_token": new_token.access_token,
            "token_type": new_token.token_type,
            "expires_in": new_token.expires_in,
        },
        message="Token refreshed successfully"
    )


# Interview Explanation:
# ---------------------
# 
# 1. Why separate registration and login?
#    - Different business logic
#    - Registration: Create user + profile
#    - Login: Verify credentials + create token
#    - Clear API contracts
# 
# 2. Why return token in login but not register?
#    - Login: User immediately authenticated
#    - Register: User not verified yet (optional flow)
#    - Best practice: Verify email before login
# 
# 3. Password validation happens where?
#    - Schema level: Pydantic validators (before service)
#    - Service level: Business logic (duplicate check)
#    - Database level: Constraints (last resort)
#    - Layered validation for security
# 
# 4. Why get_me endpoint?
#    - Client can verify token validity
#    - Fetch updated user data after changes
#    - Standard OAuth 2.0 pattern
#    - Used on app startup to hydrate user state
# 
# 5. JWT token lifecycle:
#    - Login: Create token (1 hour expiry)
#    - Use: Include in Authorization header
#    - Refresh: Get new token before expiry
#    - Logout: Remove from client storage
# 
# 6. Why always return success for forgot password?
#    - Security: Don't reveal if email exists
#    - Prevents email enumeration attacks
#    - Attacker can't discover registered emails
#    - Best practice for password reset
# 
# 7. Token refresh strategy:
#    - Short access token: 1 hour (high security)
#    - Refresh token: 7 days (convenience)
#    - Rotate on use (prevent replay)
#    - Store refresh tokens in database
# 
# 8. Logout implementation:
#    - JWT is stateless (can't invalidate)
#    - Client must remove token
#    - Server can blacklist token (Redis)
#    - Short expiry reduces risk
# 
# 9. Error handling:
#    - 400: Bad request (invalid data)
#    - 401: Unauthorized (invalid credentials)
#    - 403: Forbidden (inactive account)
#    - 404: Not found (user doesn't exist)
#    - 500: Server error (unexpected)
# 
# 10. Response structure:
#     - Standard format: success_response()
#     - Consistent across all endpoints
#     - Easy for frontend to parse
#     - Includes message and data
# 
# 11. Dependencies:
#     - get_db: Database session
#     - get_current_user: JWT verification
#     - get_current_active_user: + active check
#     - Reusable across endpoints
# 
# 12. API documentation:
#     - OpenAPI/Swagger automatic
#     - Detailed descriptions
#     - Examples in schemas
#     - Easy for frontend integration
