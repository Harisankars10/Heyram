"""
Database Models

All SQLAlchemy models for the car marketplace application.
Import all models here to ensure they're registered with SQLAlchemy Base.
"""

# Import Base first
from app.core.database import Base

# Import all models in order of dependencies
from app.models.user import User, UserRole, RevokedToken
from app.models.otp import OTPVerification
from app.models.seller import SellerProfile, VerificationStatus
from app.models.buyer import BuyerProfile
from app.models.vehicle import (
    Vehicle,
    ListingStatus,
    FuelType,
    TransmissionType,
    ConditionRating
)
from app.models.document import (
    VehicleImage,
    VehicleDocument,
    DocumentVerification,
    DocumentType,
    DocumentVerificationStatus
)
from app.models.financial import (
    SellerAdvance,
    MonthlyCharge,
    SellerBalance,
    PaymentStatus
)
from app.models.payment import (
    PaymentTransaction,
    TransactionType,
    PaymentMethod,
    TransactionStatus
)
from app.models.subscription import (
    BuyerSubscription,
    UnlockedContact,
    SavedVehicle,
    VehicleComparison
)
from app.models.sold_vehicle import (
    SoldVehicle,
    Refund,
    RefundStatus
)
from app.models.ai_integration import (
    VehicleConditionReport,
    PriceRecommendation
)
from app.models.notification import (
    Notification,
    NotificationType,
    AuditLog
)

# Export all models and enums
__all__ = [
    "Base",
    # User models
    "User",
    "UserRole",
    "RevokedToken",
    "OTPVerification",
    "SellerProfile",
    "VerificationStatus",
    "BuyerProfile",
    # Vehicle models
    "Vehicle",
    "ListingStatus",
    "FuelType",
    "TransmissionType",
    "ConditionRating",
    # Document models
    "VehicleImage",
    "VehicleDocument",
    "DocumentVerification",
    "DocumentType",
    "DocumentVerificationStatus",
    # Financial models
    "SellerAdvance",
    "MonthlyCharge",
    "SellerBalance",
    "PaymentStatus",
    # Payment models
    "PaymentTransaction",
    "TransactionType",
    "PaymentMethod",
    "TransactionStatus",
    # Subscription models
    "BuyerSubscription",
    "UnlockedContact",
    "SavedVehicle",
    "VehicleComparison",
    # Sold vehicle models
    "SoldVehicle",
    "Refund",
    "RefundStatus",
    # AI integration models
    "VehicleConditionReport",
    "PriceRecommendation",
    # System models
    "Notification",
    "NotificationType",
    "AuditLog",
]
