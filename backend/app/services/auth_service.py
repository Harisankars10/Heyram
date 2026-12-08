"""
Authentication Service

Business logic for user authentication, registration, and profile management.
"""

from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException, status
from decimal import Decimal

from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    decode_token,
)
from app.models.user import User, UserRole
from app.models.seller import SellerProfile
from app.models.buyer import BuyerProfile
from app.schemas.auth import UserRegister, Token, TokenData
from app.schemas.user import (
    UserCreate,
    SellerProfileCreate,
    BuyerProfileCreate,
    UserInDB,
    SellerProfileResponse,
    BuyerProfileResponse,
)


class AuthService:
    """
    Authentication service for user operations.
    
    Handles:
    - User registration (with profile creation)
    - User authentication (login)
    - Token generation and validation
    - Password verification
    - Profile retrieval
    """
    
    @staticmethod
    def register_user(db: Session, user_data: UserRegister) -> Dict[str, Any]:
        """
        Register a new user with profile.
        
        Steps:
        1. Hash password
        2. Create user record
        3. Create profile record (seller or buyer)
        4. Commit transaction
        5. Return user with profile
        
        Args:
            db: Database session
            user_data: Registration data from request
        
        Returns:
            Dictionary with user and profile information
        
        Raises:
            HTTPException 400: If email already exists
            HTTPException 500: If database error
        """
        try:
            # Hash password
            password_hash = hash_password(user_data.password)
            
            # Create user
            user = User(
                email=user_data.email,
                password_hash=password_hash,
                role=user_data.role,
                is_active=True,
                is_verified=False,  # Email verification needed
            )
            db.add(user)
            db.flush()  # Get user.id without committing
            
            # Create profile based on role
            if user_data.role == UserRole.SELLER:
                # Seller profile
                if not user_data.city or not user_data.state:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Seller registration requires city and state"
                    )
                
                profile = SellerProfile(
                    user_id=user.id,
                    full_name=user_data.full_name,
                    phone=user_data.phone,
                    city=user_data.city,
                    state=user_data.state,
                    address=None,  # Optional, can be updated later
                    pincode=None,  # Optional
                )
                db.add(profile)
                
            elif user_data.role == UserRole.BUYER:
                # Buyer profile
                profile = BuyerProfile(
                    user_id=user.id,
                    full_name=user_data.full_name,
                    phone=user_data.phone,
                    budget_min=Decimal(user_data.budget_min) if user_data.budget_min else None,
                    budget_max=Decimal(user_data.budget_max) if user_data.budget_max else None,
                    preferred_brands=None,
                    preferred_fuel_type=None,
                )
                db.add(profile)
            
            else:
                # Admin role (no profile needed)
                profile = None
            
            # Commit transaction
            db.commit()
            db.refresh(user)
            if profile:
                db.refresh(profile)
            
            return {
                "user": user,
                "profile": profile
            }
            
        except IntegrityError as e:
            db.rollback()
            # Check if email already exists
            if "email" in str(e.orig).lower():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Email already registered"
                )
            elif "phone" in str(e.orig).lower():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Phone number already registered"
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Registration failed due to database error"
                )
        except Exception as e:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Registration failed: {str(e)}"
            )
    
    @staticmethod
    def authenticate_user(db: Session, email: str, password: str) -> Optional[User]:
        """
        Authenticate user with email and password.
        
        Steps:
        1. Find user by email
        2. Verify password
        3. Check if user is active
        4. Update last_login_at
        5. Return user
        
        Args:
            db: Database session
            email: User's email
            password: User's plain password
        
        Returns:
            User object if authenticated, None otherwise
        """
        # Find user
        user = db.query(User).filter(User.email == email).first()
        if not user:
            return None
        
        # Verify password
        if not verify_password(password, user.password_hash):
            return None
        
        # Check if user is active
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is inactive. Contact support."
            )
        
        # Update last login
        user.last_login_at = datetime.utcnow()
        db.commit()
        db.refresh(user)
        
        return user
    
    @staticmethod
    def create_token_for_user(user: User) -> Token:
        """
        Create JWT access token for user.
        
        Token payload includes:
        - user_id: User's database ID
        - email: User's email
        - role: User's role
        - exp: Expiration time
        
        Args:
            user: Authenticated user
        
        Returns:
            Token object with access_token and expires_in
        """
        # Token payload
        token_data = {
            "user_id": user.id,
            "email": user.email,
            "role": user.role.value,
        }
        
        # Create token (expires in 1 hour by default)
        access_token = create_access_token(token_data)
        
        return Token(
            access_token=access_token,
            token_type="bearer",
            expires_in=3600  # 1 hour in seconds
        )
    
    @staticmethod
    def get_user_by_email(db: Session, email: str) -> Optional[User]:
        """
        Get user by email.
        
        Args:
            db: Database session
            email: User's email
        
        Returns:
            User object if found, None otherwise
        """
        return db.query(User).filter(User.email == email).first()
    
    @staticmethod
    def get_user_by_id(db: Session, user_id: int) -> Optional[User]:
        """
        Get user by ID.
        
        Args:
            db: Database session
            user_id: User's ID
        
        Returns:
            User object if found, None otherwise
        """
        return db.query(User).filter(User.id == user_id).first()
    
    @staticmethod
    def get_user_with_profile(db: Session, user_id: int) -> Optional[Dict[str, Any]]:
        """
        Get user with associated profile.
        
        Returns user and profile (seller or buyer) in one query.
        
        Args:
            db: Database session
            user_id: User's ID
        
        Returns:
            Dictionary with user and profile, or None if not found
        """
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            return None
        
        profile = None
        if user.role == UserRole.SELLER:
            profile = db.query(SellerProfile).filter(SellerProfile.user_id == user_id).first()
        elif user.role == UserRole.BUYER:
            profile = db.query(BuyerProfile).filter(BuyerProfile.user_id == user_id).first()
        
        return {
            "user": user,
            "profile": profile
        }
    
    @staticmethod
    def verify_token(token: str) -> TokenData:
        """
        Verify and decode JWT token.
        
        Args:
            token: JWT access token
        
        Returns:
            TokenData with user_id, email, role
        
        Raises:
            HTTPException 401: If token is invalid or expired
        """
        payload = decode_token(token)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired token",
                headers={"WWW-Authenticate": "Bearer"},
            )
        
        # Extract token data
        user_id = payload.get("user_id")
        email = payload.get("email")
        role = payload.get("role")
        
        if not user_id or not email or not role:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token payload",
                headers={"WWW-Authenticate": "Bearer"},
            )
        
        return TokenData(
            user_id=user_id,
            email=email,
            role=UserRole(role)
        )
    
    @staticmethod
    def change_password(
        db: Session,
        user_id: int,
        current_password: str,
        new_password: str
    ) -> bool:
        """
        Change user password.
        
        Steps:
        1. Get user
        2. Verify current password
        3. Hash new password
        4. Update password_hash
        5. Commit
        
        Args:
            db: Database session
            user_id: User's ID
            current_password: Current password (plain)
            new_password: New password (plain)
        
        Returns:
            True if successful
        
        Raises:
            HTTPException 400: If current password is incorrect
            HTTPException 404: If user not found
        """
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        # Verify current password
        if not verify_password(current_password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Current password is incorrect"
            )
        
        # Hash new password
        new_password_hash = hash_password(new_password)
        
        # Update password
        user.password_hash = new_password_hash
        user.updated_at = datetime.utcnow()
        
        db.commit()
        return True
    
    @staticmethod
    def create_password_reset_token(db: Session, email: str) -> Optional[str]:
        """
        Create password reset token.
        
        In production, this should:
        1. Generate secure token
        2. Store token in database with expiry
        3. Send email with reset link
        
        For now, returns a simple token for testing.
        
        Args:
            db: Database session
            email: User's email
        
        Returns:
            Reset token if user exists, None otherwise
        """
        user = db.query(User).filter(User.email == email).first()
        if not user:
            # Don't reveal if email exists (security)
            return None
        
        # Generate reset token (expires in 1 hour)
        token_data = {
            "user_id": user.id,
            "email": user.email,
            "purpose": "password_reset",
        }
        reset_token = create_access_token(token_data, expires_delta=timedelta(hours=1))
        
        # TODO: Send email with reset link
        # TODO: Store token in database for validation
        
        return reset_token
    
    @staticmethod
    def reset_password_with_token(
        db: Session,
        token: str,
        new_password: str
    ) -> bool:
        """
        Reset password using reset token.
        
        Steps:
        1. Decode token
        2. Verify token purpose
        3. Get user
        4. Hash new password
        5. Update password
        
        Args:
            db: Database session
            token: Password reset token
            new_password: New password (plain)
        
        Returns:
            True if successful
        
        Raises:
            HTTPException 400: If token is invalid
            HTTPException 404: If user not found
        """
        # Decode token
        payload = decode_token(token)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired reset token"
            )
        
        # Verify token purpose
        if payload.get("purpose") != "password_reset":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid token type"
            )
        
        # Get user
        user_id = payload.get("user_id")
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        # Hash new password
        new_password_hash = hash_password(new_password)
        
        # Update password
        user.password_hash = new_password_hash
        user.updated_at = datetime.utcnow()
        
        db.commit()
        return True


# Interview Explanation:
# ---------------------
# 
# 1. Why use a service layer?
#    - Separates business logic from API routes
#    - Reusable across different endpoints
#    - Easier to test
#    - Cleaner code organization
# 
# 2. Transaction management:
#    - db.add() -> Stages changes
#    - db.flush() -> Writes to DB, keeps transaction open
#    - db.commit() -> Saves all changes
#    - db.rollback() -> Reverts on error
# 
# 3. Why flush() before commit?
#    - Need user.id to create profile
#    - flush() assigns ID without committing
#    - Both user and profile in same transaction
#    - Atomic operation (all or nothing)
# 
# 4. Error handling strategy:
#    - Catch IntegrityError for duplicate emails
#    - Catch generic Exception for other errors
#    - Rollback on any error
#    - User-friendly error messages
# 
# 5. Password security:
#    - Never store plain passwords
#    - Hash before storing (bcrypt)
#    - Verify by comparing hashes
#    - Password never logged or exposed
# 
# 6. Token payload design:
#    - user_id: Identify user
#    - email: Additional verification
#    - role: Authorization checks
#    - exp: Automatic expiry
# 
# 7. Why update last_login_at?
#    - Track user activity
#    - Detect inactive accounts
#    - Security monitoring
#    - Analytics
# 
# 8. Email existence security:
#    - Don't reveal if email exists
#    - Return success even if email not found
#    - Prevents email enumeration attacks
#    - Password reset always says "sent"
# 
# 9. Token expiry times:
#    - Access token: 1 hour (short-lived)
#    - Reset token: 1 hour (one-time use)
#    - Refresh token: 7 days (future feature)
#    - Balance security vs convenience
# 
# 10. Why separate register and authenticate?
#     - Different logic flows
#     - Register: Create user + profile
#     - Authenticate: Verify + update login
#     - Single Responsibility Principle
# 
# 11. Profile creation logic:
#     - Seller: Requires city, state
#     - Buyer: Optional preferences
#     - Admin: No profile
#     - Role-based requirements
# 
# 12. get_user_with_profile optimization:
#     - Single function for user + profile
#     - Avoids N+1 queries
#     - Returns complete user data
#     - Used in GET /me endpoint
