"""
Schemas Package

Pydantic models for request/response validation.
"""

from app.schemas.auth import (
    UserRegister,
    UserLogin,
    Token,
    TokenData,
    UserResponse,
    LoginResponse,
    PasswordResetRequest,
    PasswordResetConfirm,
    PasswordChange,
    TokenRefresh,
)

from app.schemas.user import (
    UserBase,
    UserCreate,
    UserUpdate,
    UserInDB,
    SellerProfileBase,
    SellerProfileCreate,
    SellerProfileUpdate,
    SellerProfileResponse,
    SellerPublicInfo,
    SellerContactInfo,
    BuyerProfileBase,
    BuyerProfileCreate,
    BuyerProfileUpdate,
    BuyerProfileResponse,
    UserWithProfile,
)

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

from app.schemas.vehicle import (
    VehicleCreateRequest,
    VehicleUpdateRequest,
    VehicleDetailResponse,
    VehicleListItem,
    VehicleListResponse,
    VehicleStatusUpdate,
    VehicleMarkSoldRequest,
)

from app.schemas.document import (
    DocumentType,
    ImageUploadResponse,
    ImageInfo,
    ImageListResponse,
    ImageUpdateRequest,
    DocumentUploadRequest,
    DocumentUploadResponse,
    DocumentInfo,
    DocumentListResponse,
    DocumentUpdateRequest,
    DeleteResponse,
)

from app.schemas.search import (
    SortBy,
    SearchFilters,
    SearchRequest,
    VehicleSearchResult,
    SearchResponse,
    FeaturedVehiclesResponse,
)

from app.schemas.payment import (
    AdvanceCalculationRequest,
    AdvanceCalculationResponse,
    PaymentOrderRequest,
    PaymentOrderResponse,
    PaymentVerificationRequest,
    PaymentVerificationResponse,
    MonthlyChargeInfo,
    MonthlyChargeResponse,
    VehicleBalanceInfo,
    VehicleBalanceResponse,
    MonthlyChargeBatchRequest,
    MonthlyChargeBatchResult,
    MonthlyChargeBatchResponse,
)

from app.schemas.subscription import (
    SubscriptionPurchaseRequest,
    SubscriptionPurchaseResponse,
    SubscriptionVerificationRequest,
    SubscriptionVerificationResponse,
    SubscriptionStatusResponse,
    ContactUnlockRequest,
    SellerContactDetails,
    ContactUnlockResponse,
    UnlockedContactInfo,
    UnlockedContactsHistoryResponse,
)

from app.schemas.ai import (
    DocumentVerificationStatus,
    VehicleConditionRating,
    ExtractedDocumentData,
    DocumentVerificationIssue,
    DocumentVerificationResponse,
    DamageDetail,
    ConditionAssessmentResponse,
    PriceFactorDetail,
    PriceRecommendationResponse,
    VehicleComparisonRequest,
    VehicleComparisonItem,
    VehicleComparisonResponse,
    VerificationStatusResponse,
)

from app.schemas.sold_vehicle import (
    MarkAsSoldRequest,
    FinancialBreakdown,
    RefundCalculation,
    SoldVehicleResponse,
    MarkAsSoldResponse,
    SoldVehicleStatusResponse,
)

from app.schemas.refund import (
    RefundRequestResponse,
    RefundStatusResponse,
    RefundHistoryItem,
    RefundHistoryResponse,
    RefundDetailResponse,
)

__all__ = [
    # Auth schemas
    "UserRegister",
    "UserLogin",
    "Token",
    "TokenData",
    "UserResponse",
    "LoginResponse",
    "PasswordResetRequest",
    "PasswordResetConfirm",
    "PasswordChange",
    "TokenRefresh",
    # User schemas
    "UserBase",
    "UserCreate",
    "UserUpdate",
    "UserInDB",
    "SellerProfileBase",
    "SellerProfileCreate",
    "SellerProfileUpdate",
    "SellerProfileResponse",
    "SellerPublicInfo",
    "SellerContactInfo",
    "BuyerProfileBase",
    "BuyerProfileCreate",
    "BuyerProfileUpdate",
    "BuyerProfileResponse",
    "UserWithProfile",
    # Seller schemas
    "SellerProfileUpdateRequest",
    "SellerProfileResponseDetailed",
    "VehicleBasicInfo",
    "SellerVehiclesResponse",
    "SellerFinancialSummary",
    "VehicleFinancialBalance",
    # Buyer schemas
    "BuyerProfileUpdateRequest",
    "BuyerProfileResponseDetailed",
    "BuyerSubscriptionStatus",
    "UnlockedContactInfo",
    "VehicleWithUnlockedContact",
    "UnlockedContactsResponse",
    "SavedVehicleInfo",
    "SavedVehiclesResponse",
    # Vehicle schemas
    "VehicleCreateRequest",
    "VehicleUpdateRequest",
    "VehicleDetailResponse",
    "VehicleListItem",
    "VehicleListResponse",
    "VehicleStatusUpdate",
    "VehicleMarkSoldRequest",
    # Document schemas
    "DocumentType",
    "ImageUploadResponse",
    "ImageInfo",
    "ImageListResponse",
    "ImageUpdateRequest",
    "DocumentUploadRequest",
    "DocumentUploadResponse",
    "DocumentInfo",
    "DocumentListResponse",
    "DocumentUpdateRequest",
    "DeleteResponse",
    # Search schemas
    "SortBy",
    "SearchFilters",
    "SearchRequest",
    "VehicleSearchResult",
    "SearchResponse",
    "FeaturedVehiclesResponse",
    # Payment schemas
    "AdvanceCalculationRequest",
    "AdvanceCalculationResponse",
    "PaymentOrderRequest",
    "PaymentOrderResponse",
    "PaymentVerificationRequest",
    "PaymentVerificationResponse",
    "MonthlyChargeInfo",
    "MonthlyChargeResponse",
    "VehicleBalanceInfo",
    "VehicleBalanceResponse",
    "MonthlyChargeBatchRequest",
    "MonthlyChargeBatchResult",
    "MonthlyChargeBatchResponse",
    # Subscription schemas
    "SubscriptionPurchaseRequest",
    "SubscriptionPurchaseResponse",
    "SubscriptionVerificationRequest",
    "SubscriptionVerificationResponse",
    "SubscriptionStatusResponse",
    "ContactUnlockRequest",
    "SellerContactDetails",
    "ContactUnlockResponse",
    "UnlockedContactInfo",
    "UnlockedContactsHistoryResponse",
    # AI schemas
    "DocumentVerificationStatus",
    "VehicleConditionRating",
    "ExtractedDocumentData",
    "DocumentVerificationIssue",
    "DocumentVerificationResponse",
    "DamageDetail",
    "ConditionAssessmentResponse",
    "PriceFactorDetail",
    "PriceRecommendationResponse",
    "VehicleComparisonRequest",
    "VehicleComparisonItem",
    "VehicleComparisonResponse",
    "VerificationStatusResponse",
    # Sold vehicle schemas
    "MarkAsSoldRequest",
    "FinancialBreakdown",
    "RefundCalculation",
    "SoldVehicleResponse",
    "MarkAsSoldResponse",
    "SoldVehicleStatusResponse",
    # Refund schemas
    "RefundRequestResponse",
    "RefundStatusResponse",
    "RefundHistoryItem",
    "RefundHistoryResponse",
    "RefundDetailResponse",
]
