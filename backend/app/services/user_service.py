"""
User Service

Business logic for user and profile operations.
"""

from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func
from fastapi import HTTPException, status
from typing import Optional, List
from datetime import datetime
from decimal import Decimal

from app.models.user import User, UserRole
from app.models.seller import SellerProfile
from app.models.buyer import BuyerProfile
from app.models.vehicle import Vehicle, ListingStatus
from app.models.financial import SellerAdvance, MonthlyCharge, SellerBalance
from app.models.subscription import BuyerSubscription, UnlockedContact, SavedVehicle
from app.schemas.seller import (
    SellerProfileUpdateRequest,
    SellerProfileResponseDetailed,
    VehicleBasicInfo,
    SellerVehiclesResponse,
    SellerFinancialSummary,
    VehicleFinancialBalance,
)
from app.schemas.buyer import (
    BuyerProfileUpdateRequest,
    BuyerProfileResponseDetailed,
    BuyerSubscriptionStatus,
    UnlockedContactInfo,
    VehicleWithUnlockedContact,
    UnlockedContactsResponse,
    SavedVehicleInfo,
    SavedVehiclesResponse,
)


class UserService:
    """Service for user and profile operations."""
    
    # ==================== SELLER PROFILE OPERATIONS ====================
    
    @staticmethod
    def get_seller_profile(user_id: int, db: Session) -> SellerProfileResponseDetailed:
        """
        Get seller profile by user ID.
        
        Args:
            user_id: ID of the user
            db: Database session
            
        Returns:
            SellerProfileResponseDetailed: Seller profile details
            
        Raises:
            HTTPException: If profile not found
        """
        profile = db.query(SellerProfile).filter(
            SellerProfile.user_id == user_id
        ).first()
        
        if not profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Seller profile not found"
            )
        
        return SellerProfileResponseDetailed.model_validate(profile)
    
    @staticmethod
    def update_seller_profile(
        user_id: int,
        profile_data: SellerProfileUpdateRequest,
        db: Session
    ) -> SellerProfileResponseDetailed:
        """
        Update seller profile.
        
        Args:
            user_id: ID of the user
            profile_data: Updated profile data
            db: Database session
            
        Returns:
            SellerProfileResponseDetailed: Updated profile
            
        Raises:
            HTTPException: If profile not found
        """
        profile = db.query(SellerProfile).filter(
            SellerProfile.user_id == user_id
        ).first()
        
        if not profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Seller profile not found"
            )
        
        # Update only provided fields
        update_data = profile_data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(profile, field, value)
        
        profile.updated_at = datetime.utcnow()
        
        try:
            db.commit()
            db.refresh(profile)
            return SellerProfileResponseDetailed.model_validate(profile)
        except Exception as e:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to update profile: {str(e)}"
            )
    
    @staticmethod
    def get_seller_vehicles(user_id: int, db: Session) -> SellerVehiclesResponse:
        """
        Get all vehicles for a seller.
        
        Args:
            user_id: ID of the user
            db: Database session
            
        Returns:
            SellerVehiclesResponse: List of seller's vehicles
        """
        # Get seller profile
        profile = db.query(SellerProfile).filter(
            SellerProfile.user_id == user_id
        ).first()
        
        if not profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Seller profile not found"
            )
        
        # Get all vehicles for this seller
        vehicles = db.query(Vehicle).filter(
            Vehicle.seller_id == profile.id
        ).order_by(Vehicle.created_at.desc()).all()
        
        vehicle_list = [
            VehicleBasicInfo(
                id=v.id,
                brand=v.brand,
                model=v.model,
                variant=v.variant,
                year=v.year,
                selling_price=v.selling_price,
                listing_status=v.listing_status.value,
                created_at=v.created_at,
                updated_at=v.updated_at
            )
            for v in vehicles
        ]
        
        return SellerVehiclesResponse(
            total_count=len(vehicle_list),
            vehicles=vehicle_list
        )
    
    @staticmethod
    def get_seller_financial_summary(user_id: int, db: Session) -> SellerFinancialSummary:
        """
        Get financial summary for a seller.
        
        Aggregates data across all seller's vehicles:
        - Total advance paid
        - Total monthly charges
        - Current balances
        - Vehicle counts by status
        
        Args:
            user_id: ID of the user
            db: Database session
            
        Returns:
            SellerFinancialSummary: Aggregated financial data
        """
        # Get seller profile
        profile = db.query(SellerProfile).filter(
            SellerProfile.user_id == user_id
        ).first()
        
        if not profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Seller profile not found"
            )
        
        # Get all vehicles
        vehicles = db.query(Vehicle).filter(
            Vehicle.seller_id == profile.id
        ).all()
        
        total_vehicles = len(vehicles)
        vehicle_ids = [v.id for v in vehicles]
        
        # Calculate totals
        total_advance_paid = Decimal('0.00')
        total_monthly_charges = Decimal('0.00')
        total_current_balance = Decimal('0.00')
        
        if vehicle_ids:
            # Sum of all advances
            advance_sum = db.query(
                func.sum(SellerAdvance.amount)
            ).filter(
                SellerAdvance.vehicle_id.in_(vehicle_ids)
            ).scalar()
            total_advance_paid = advance_sum or Decimal('0.00')
            
            # Sum of all monthly charges
            charges_sum = db.query(
                func.sum(MonthlyCharge.amount)
            ).filter(
                MonthlyCharge.vehicle_id.in_(vehicle_ids)
            ).scalar()
            total_monthly_charges = charges_sum or Decimal('0.00')
            
            # Sum of current balances
            balance_sum = db.query(
                func.sum(SellerBalance.current_balance)
            ).filter(
                SellerBalance.vehicle_id.in_(vehicle_ids)
            ).scalar()
            total_current_balance = balance_sum or Decimal('0.00')
        
        # Count active and expired vehicles
        active_vehicles = sum(
            1 for v in vehicles 
            if v.listing_status == ListingStatus.ACTIVE
        )
        expired_vehicles = sum(
            1 for v in vehicles 
            if v.listing_status == ListingStatus.EXPIRED
        )
        
        return SellerFinancialSummary(
            total_vehicles=total_vehicles,
            total_advance_paid=total_advance_paid,
            total_monthly_charges=total_monthly_charges,
            total_current_balance=total_current_balance,
            active_vehicles=active_vehicles,
            expired_vehicles=expired_vehicles
        )
    
    @staticmethod
    def get_vehicle_financial_balance(
        user_id: int,
        vehicle_id: int,
        db: Session
    ) -> VehicleFinancialBalance:
        """
        Get financial balance details for a specific vehicle.
        
        Args:
            user_id: ID of the user (seller)
            vehicle_id: ID of the vehicle
            db: Database session
            
        Returns:
            VehicleFinancialBalance: Detailed financial information
            
        Raises:
            HTTPException: If vehicle not found or not owned by user
        """
        # Get seller profile
        profile = db.query(SellerProfile).filter(
            SellerProfile.user_id == user_id
        ).first()
        
        if not profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Seller profile not found"
            )
        
        # Get vehicle and verify ownership
        vehicle = db.query(Vehicle).filter(
            Vehicle.id == vehicle_id,
            Vehicle.seller_id == profile.id
        ).first()
        
        if not vehicle:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Vehicle not found or you don't have permission"
            )
        
        # Get advance record
        advance = db.query(SellerAdvance).filter(
            SellerAdvance.vehicle_id == vehicle_id
        ).first()
        
        if not advance:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Advance payment record not found for this vehicle"
            )
        
        # Get total monthly charges
        total_charges = db.query(
            func.sum(MonthlyCharge.amount)
        ).filter(
            MonthlyCharge.vehicle_id == vehicle_id
        ).scalar() or Decimal('0.00')
        
        # Count months charged
        months_count = db.query(
            func.count(MonthlyCharge.id)
        ).filter(
            MonthlyCharge.vehicle_id == vehicle_id
        ).scalar() or 0
        
        # Get current balance
        balance_record = db.query(SellerBalance).filter(
            SellerBalance.vehicle_id == vehicle_id
        ).first()
        
        current_balance = balance_record.current_balance if balance_record else Decimal('0.00')
        
        return VehicleFinancialBalance(
            vehicle_id=vehicle.id,
            vehicle_brand=vehicle.brand,
            vehicle_model=vehicle.model,
            selling_price=vehicle.selling_price,
            advance_amount=advance.amount,
            advance_percentage=advance.percentage,
            advance_paid_at=advance.created_at,
            total_monthly_charges=total_charges,
            months_charged=months_count,
            current_balance=current_balance,
            is_active=(vehicle.listing_status == ListingStatus.ACTIVE),
            listing_status=vehicle.listing_status.value
        )
    
    # ==================== BUYER PROFILE OPERATIONS ====================
    
    @staticmethod
    def get_buyer_profile(user_id: int, db: Session) -> BuyerProfileResponseDetailed:
        """
        Get buyer profile by user ID.
        
        Args:
            user_id: ID of the user
            db: Database session
            
        Returns:
            BuyerProfileResponseDetailed: Buyer profile details
            
        Raises:
            HTTPException: If profile not found
        """
        profile = db.query(BuyerProfile).filter(
            BuyerProfile.user_id == user_id
        ).first()
        
        if not profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Buyer profile not found"
            )
        
        return BuyerProfileResponseDetailed.model_validate(profile)
    
    @staticmethod
    def update_buyer_profile(
        user_id: int,
        profile_data: BuyerProfileUpdateRequest,
        db: Session
    ) -> BuyerProfileResponseDetailed:
        """
        Update buyer profile.
        
        Args:
            user_id: ID of the user
            profile_data: Updated profile data
            db: Database session
            
        Returns:
            BuyerProfileResponseDetailed: Updated profile
            
        Raises:
            HTTPException: If profile not found
        """
        profile = db.query(BuyerProfile).filter(
            BuyerProfile.user_id == user_id
        ).first()
        
        if not profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Buyer profile not found"
            )
        
        # Update only provided fields
        update_data = profile_data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(profile, field, value)
        
        profile.updated_at = datetime.utcnow()
        
        try:
            db.commit()
            db.refresh(profile)
            return BuyerProfileResponseDetailed.model_validate(profile)
        except Exception as e:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to update profile: {str(e)}"
            )
    
    @staticmethod
    def get_buyer_subscription_status(user_id: int, db: Session) -> BuyerSubscriptionStatus:
        """
        Get current subscription status for buyer.
        
        Shows active subscription details including:
        - Start/end dates
        - Days remaining
        - Contact usage (used vs remaining)
        
        Args:
            user_id: ID of the user
            db: Database session
            
        Returns:
            BuyerSubscriptionStatus: Subscription status
        """
        # Get buyer profile
        profile = db.query(BuyerProfile).filter(
            BuyerProfile.user_id == user_id
        ).first()
        
        if not profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Buyer profile not found"
            )
        
        # Get active subscription
        now = datetime.utcnow()
        subscription = db.query(BuyerSubscription).filter(
            BuyerSubscription.buyer_id == profile.id,
            BuyerSubscription.is_active == True,
            BuyerSubscription.end_date > now
        ).first()
        
        if not subscription:
            # No active subscription
            return BuyerSubscriptionStatus(
                has_active_subscription=False,
                subscription_id=None,
                start_date=None,
                end_date=None,
                days_remaining=None,
                max_contacts=None,
                used_contacts=None,
                remaining_contacts=None
            )
        
        # Calculate days remaining
        days_remaining = (subscription.end_date - now).days
        
        # Calculate remaining contacts
        remaining = subscription.max_contacts - subscription.used_contacts
        
        return BuyerSubscriptionStatus(
            has_active_subscription=True,
            subscription_id=subscription.id,
            start_date=subscription.start_date,
            end_date=subscription.end_date,
            days_remaining=days_remaining,
            max_contacts=subscription.max_contacts,
            used_contacts=subscription.used_contacts,
            remaining_contacts=remaining
        )
    
    @staticmethod
    def get_unlocked_contacts(user_id: int, db: Session) -> UnlockedContactsResponse:
        """
        Get all unlocked contacts for buyer.
        
        Returns list of vehicles with unlocked seller contacts.
        Groups by vehicle, shows unique seller count.
        
        Args:
            user_id: ID of the user
            db: Database session
            
        Returns:
            UnlockedContactsResponse: Unlocked contacts with subscription status
        """
        # Get buyer profile
        profile = db.query(BuyerProfile).filter(
            BuyerProfile.user_id == user_id
        ).first()
        
        if not profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Buyer profile not found"
            )
        
        # Get subscription status
        subscription_status = UserService.get_buyer_subscription_status(user_id, db)
        
        # Get all unlocked contacts with vehicle and seller info
        unlocked = db.query(
            UnlockedContact
        ).join(
            BuyerSubscription,
            UnlockedContact.buyer_subscription_id == BuyerSubscription.id
        ).join(
            Vehicle,
            UnlockedContact.vehicle_id == Vehicle.id
        ).join(
            SellerProfile,
            UnlockedContact.seller_id == SellerProfile.id
        ).filter(
            BuyerSubscription.buyer_id == profile.id
        ).order_by(
            UnlockedContact.unlocked_at.desc()
        ).all()
        
        # Build response list
        unlocked_list = []
        for contact in unlocked:
            # Get vehicle
            vehicle = db.query(Vehicle).filter(Vehicle.id == contact.vehicle_id).first()
            # Get seller
            seller = db.query(SellerProfile).filter(SellerProfile.id == contact.seller_id).first()
            
            if vehicle and seller:
                unlocked_list.append(
                    VehicleWithUnlockedContact(
                        vehicle_id=vehicle.id,
                        vehicle_brand=vehicle.brand,
                        vehicle_model=vehicle.model,
                        vehicle_year=vehicle.year,
                        selling_price=vehicle.selling_price,
                        seller_contact=UnlockedContactInfo(
                            seller_id=seller.id,
                            full_name=seller.full_name,
                            phone=seller.phone,
                            city=seller.city,
                            state=seller.state,
                            unlocked_at=contact.unlocked_at
                        )
                    )
                )
        
        # Count unique sellers
        unique_sellers = len(set(contact.seller_id for contact in unlocked))
        
        return UnlockedContactsResponse(
            subscription_status=subscription_status,
            total_unique_sellers=unique_sellers,
            unlocked_contacts=unlocked_list
        )
    
    @staticmethod
    def get_saved_vehicles(user_id: int, db: Session) -> SavedVehiclesResponse:
        """
        Get buyer's saved/favorite vehicles.
        
        Args:
            user_id: ID of the user
            db: Database session
            
        Returns:
            SavedVehiclesResponse: List of saved vehicles
        """
        # Get buyer profile
        profile = db.query(BuyerProfile).filter(
            BuyerProfile.user_id == user_id
        ).first()
        
        if not profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Buyer profile not found"
            )
        
        # Get saved vehicles with vehicle and seller info
        saved = db.query(
            SavedVehicle
        ).join(
            Vehicle,
            SavedVehicle.vehicle_id == Vehicle.id
        ).join(
            SellerProfile,
            Vehicle.seller_id == SellerProfile.id
        ).filter(
            SavedVehicle.buyer_id == profile.id
        ).order_by(
            SavedVehicle.saved_at.desc()
        ).all()
        
        # Build response list
        saved_list = []
        for item in saved:
            vehicle = db.query(Vehicle).filter(Vehicle.id == item.vehicle_id).first()
            seller = db.query(SellerProfile).filter(SellerProfile.id == vehicle.seller_id).first()
            
            if vehicle and seller:
                saved_list.append(
                    SavedVehicleInfo(
                        vehicle_id=vehicle.id,
                        brand=vehicle.brand,
                        model=vehicle.model,
                        variant=vehicle.variant,
                        year=vehicle.year,
                        selling_price=vehicle.selling_price,
                        kilometers_driven=vehicle.kilometers_driven,
                        fuel_type=vehicle.fuel_type.value if vehicle.fuel_type else None,
                        transmission=vehicle.transmission.value if vehicle.transmission else None,
                        listing_status=vehicle.listing_status.value,
                        saved_at=item.saved_at,
                        seller_city=seller.city,
                        seller_state=seller.state
                    )
                )
        
        return SavedVehiclesResponse(
            total_count=len(saved_list),
            saved_vehicles=saved_list
        )


# Interview Explanation:
# ---------------------
# 
# 1. Why separate UserService from AuthService?
#    - AuthService: Authentication operations (login, tokens, password)
#    - UserService: Profile and business operations
#    - Separation of concerns, single responsibility
# 
# 2. Static methods vs instance methods:
#    - Static: Don't need service state
#    - Easier to test (no instance creation)
#    - Clear that methods are stateless
# 
# 3. Why pass user_id instead of User object?
#    - Less coupling with authentication layer
#    - Service can be called from different contexts
#    - Clear intent: "operate on this user's data"
# 
# 4. HTTPException in service layer:
#    - Service layer decides business logic errors
#    - Router layer handles HTTP concerns
#    - Separation allows service reuse
# 
# 5. model_dump(exclude_unset=True):
#    - Only update provided fields
#    - Partial updates (PATCH semantics)
#    - Don't overwrite with None
# 
# 6. Why verify ownership in get_vehicle_financial_balance?
#    - Security: Prevent access to other sellers' data
#    - Authorization at data layer
#    - Defense in depth
# 
# 7. Financial aggregation queries:
#    - func.sum() for totals
#    - Query optimization (single query vs multiple)
#    - Database does heavy lifting
# 
# 8. Why check profile.id before vehicle operations?
#    - Ensure profile exists
#    - Get seller/buyer ID for queries
#    - Early failure, clear error messages
# 
# 9. Subscription status null handling:
#    - No subscription = all fields None
#    - Clear distinction vs expired subscription
#    - Frontend can check has_active_subscription
# 
# 10. days_remaining calculation:
#     - (end_date - now).days
#     - Business logic in service layer
#     - Not stored in DB (derived field)
# 
# 11. Unique seller count in unlocked contacts:
#     - set(contact.seller_id for contact in unlocked)
#     - Pythonic way to count unique
#     - Business rule: Same seller = one count
# 
# 12. Order by created_at.desc() / saved_at.desc():
#     - Most recent first
#     - Better UX (users want recent)
#     - Standard pattern
# 
# 13. Try-except in update operations:
#     - Catch database errors
#     - Rollback on failure
#     - Return user-friendly error
# 
# 14. Why joinedload not needed here?
#     - Explicit queries for related data
#     - More control over what's loaded
#     - Avoid N+1 query problem manually
# 
# 15. Decimal for all money calculations:
#     - Financial precision required
#     - No float rounding errors
#     - Matches database Numeric type

