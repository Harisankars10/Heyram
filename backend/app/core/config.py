"""
Application Configuration Module

This module manages all configuration settings for the car marketplace backend.
It uses Pydantic Settings to load environment variables and provide type-safe access.
"""

from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, field_validator


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.
    
    All settings have default values for development but should be
    overridden in production via environment variables or .env file.
    """
    
    # Application Configuration
    APP_NAME: str = "Car Marketplace API"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_VERSION: str = "v1"
    
    # Server Configuration
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    
    # Security Configuration
    SECRET_KEY: str = Field(
        default="dev-secret-key-change-in-production-min-32-characters",
        min_length=32
    )
    JWT_SECRET_KEY: str = Field(
        default="dev-jwt-secret-key-change-in-production",
        min_length=32
    )
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    
    @field_validator("SECRET_KEY", "JWT_SECRET_KEY")
    @classmethod
    def validate_secret_keys(cls, v: str, info) -> str:
        """Reject default secret keys in production."""
        # Get APP_ENV from values if available
        if info.data.get("APP_ENV") == "production" or info.data.get("DEBUG") is False:
            if "dev-" in v.lower() or "change-in-production" in v.lower():
                raise ValueError(
                    f"{info.field_name} must be changed from default value in production. "
                    "Set a secure random key in environment variables."
                )
        return v
    
    # Database Configuration
    DATABASE_URL: str = "postgresql://postgres:password@localhost:5432/car_marketplace"
    DATABASE_ECHO: bool = False
    DATABASE_POOL_SIZE: int = 5
    DATABASE_MAX_OVERFLOW: int = 10
    
    # CORS Configuration
    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:5173"
    CORS_ALLOW_CREDENTIALS: bool = True
    
    @field_validator("CORS_ORIGINS")
    @classmethod
    def parse_cors_origins(cls, v: str) -> List[str]:
        """Convert comma-separated string to list of origins."""
        return [origin.strip() for origin in v.split(",")]
    
    # File Upload Configuration
    UPLOAD_DIR: str = "./uploads"
    MAX_IMAGE_SIZE: int = 5242880  # 5MB in bytes
    MAX_DOCUMENT_SIZE: int = 10485760  # 10MB in bytes
    MAX_IMAGES_PER_VEHICLE: int = 20
    ALLOWED_IMAGE_TYPES: str = "image/jpeg,image/png,image/webp"
    ALLOWED_DOCUMENT_TYPES: str = "application/pdf,image/jpeg,image/png"
    
    @field_validator("ALLOWED_IMAGE_TYPES", "ALLOWED_DOCUMENT_TYPES")
    @classmethod
    def parse_allowed_types(cls, v: str) -> List[str]:
        """Convert comma-separated string to list of allowed types."""
        return [file_type.strip() for file_type in v.split(",")]
    
    # Business Rules Configuration
    SELLER_ADVANCE_PERCENTAGE: int = Field(default=10, ge=10, le=12)
    MONTHLY_CHARGE_PERCENTAGE: int = Field(default=1, ge=1, le=5)
    MONTHLY_CHARGE_BASIS: str = Field(default="SELLING_PRICE", pattern="^(SELLING_PRICE|REMAINING_BALANCE)$")
    CLOSING_CHARGE_PERCENTAGE: int = Field(default=3, ge=3, le=5)
    SUBSCRIPTION_AMOUNT: int = 1000
    SUBSCRIPTION_DURATION_DAYS: int = 7
    MAX_UNIQUE_CONTACTS: int = 5
    
    # Razorpay Configuration (Payment Gateway)
    RAZORPAY_KEY_ID: str = Field(
        default="",
        description="Razorpay Key ID (starts with 'rzp_test_' or 'rzp_live_')"
    )
    RAZORPAY_KEY_SECRET: str = Field(
        default="",
        description="Razorpay Key Secret (never expose to frontend)"
    )
    RAZORPAY_WEBHOOK_SECRET: str = Field(
        default="",
        description="Razorpay Webhook Secret (configured in Razorpay dashboard)"
    )
    
    @property
    def is_razorpay_configured(self) -> bool:
        """Check if Razorpay credentials are configured."""
        return bool(self.RAZORPAY_KEY_ID and self.RAZORPAY_KEY_SECRET)
    
    @property
    def is_razorpay_test_mode(self) -> bool:
        """Check if Razorpay is in test mode."""
        return self.RAZORPAY_KEY_ID.startswith("rzp_test_") if self.RAZORPAY_KEY_ID else False
    
    @property
    def is_razorpay_live_mode(self) -> bool:
        """Check if Razorpay is in live mode."""
        return self.RAZORPAY_KEY_ID.startswith("rzp_live_") if self.RAZORPAY_KEY_ID else False
    
    # AWS S3 Configuration (File Storage)
    AWS_ACCESS_KEY_ID: str = Field(
        default="",
        description="AWS Access Key ID for S3 access"
    )
    AWS_SECRET_ACCESS_KEY: str = Field(
        default="",
        description="AWS Secret Access Key for S3 access"
    )
    AWS_REGION: str = Field(
        default="ap-south-1",
        description="AWS region for S3 bucket (default: Mumbai)"
    )
    S3_BUCKET_NAME: str = Field(
        default="car-marketplace-files",
        description="S3 bucket name for file storage"
    )
    USE_S3_STORAGE: bool = Field(
        default=False,
        description="Use S3 for file storage (False = local filesystem)"
    )
    S3_PRESIGNED_URL_EXPIRY: int = Field(
        default=3600,
        description="Presigned URL expiry time in seconds (default: 1 hour)"
    )
    
    @property
    def is_s3_configured(self) -> bool:
        """Check if S3 credentials are configured."""
        return bool(
            self.AWS_ACCESS_KEY_ID and 
            self.AWS_SECRET_ACCESS_KEY and 
            self.S3_BUCKET_NAME
        )
    
    @property
    def storage_backend(self) -> str:
        """Get current storage backend (s3 or local)."""
        return "s3" if (self.USE_S3_STORAGE and self.is_s3_configured) else "local"
    
    # Email Configuration (SMTP)
    SMTP_HOST: str = Field(
        default="smtp.gmail.com",
        description="SMTP server hostname (e.g., smtp.gmail.com, smtp.office365.com)"
    )
    SMTP_PORT: int = Field(
        default=587,
        description="SMTP port (587 for TLS, 465 for SSL)"
    )
    SMTP_USER: str = Field(
        default="",
        description="SMTP username (usually your email address)"
    )
    SMTP_PASSWORD: str = Field(
        default="",
        description="SMTP password or app-specific password"
    )
    SMTP_FROM_EMAIL: str = Field(
        default="noreply@carmarketplace.com",
        description="Sender email address"
    )
    SMTP_FROM_NAME: str = Field(
        default="Car Marketplace",
        description="Sender display name"
    )
    FRONTEND_URL: str = Field(
        default="http://localhost:3000",
        description="Frontend URL for email links"
    )
    
    @property
    def is_smtp_configured(self) -> bool:
        """Check if SMTP credentials are configured."""
        return bool(
            self.SMTP_HOST and 
            self.SMTP_PORT and 
            self.SMTP_USER and 
            self.SMTP_PASSWORD
        )
    
    # AI Services Configuration
    AI_SERVICE_URL: str = "http://localhost:8001"
    AI_SERVICE_API_KEY: str = ""
    USE_MOCK_AI: bool = True
    
    # Rate Limiting
    RATE_LIMIT_ENABLED: bool = True
    LOGIN_RATE_LIMIT: str = "5/15minutes"
    API_RATE_LIMIT: str = "100/minute"
    
    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_FILE: str = "./logs/app.log"
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True
    )
    
    @property
    def api_prefix(self) -> str:
        """Get the API prefix for all routes."""
        return f"/api/{self.API_VERSION}"
    
    @property
    def is_development(self) -> bool:
        """Check if running in development mode."""
        return self.APP_ENV == "development"
    
    @property
    def is_production(self) -> bool:
        """Check if running in production mode."""
        return self.APP_ENV == "production"


# Global settings instance
# This is imported throughout the application
settings = Settings()


# Interview Explanation:
# ---------------------
# 
# Configuration Design:
# 
# This configuration module uses Pydantic Settings which provides:
# 1. Type safety - wrong types will raise errors
# 2. Validation - ensures values meet constraints (e.g., percentage between 10-12)
# 3. Environment variable loading - automatically reads from .env file
# 4. Default values - works out of the box for development
# 
# The settings object is a singleton that can be imported anywhere:
# from app.core.config import settings
# 
# This makes configuration centralized and easy to manage.
# 
# Razorpay Configuration:
# 
# 1. Environment Variables (.env file):
#    ```env
#    # Test Mode (for development)
#    RAZORPAY_KEY_ID=rzp_test_xxxxxxxxxxx
#    RAZORPAY_KEY_SECRET=test_secret_xxxxxxxxxxx
#    RAZORPAY_WEBHOOK_SECRET=webhook_secret_xxxxxxxxxxx
#    
#    # Live Mode (for production)
#    RAZORPAY_KEY_ID=rzp_live_xxxxxxxxxxx
#    RAZORPAY_KEY_SECRET=live_secret_xxxxxxxxxxx
#    RAZORPAY_WEBHOOK_SECRET=webhook_secret_live_xxxxxxxxxxx
#    ```
# 
# 2. Test Mode vs Live Mode:
#    
#    Test Mode (Development):
#    - Key ID starts with "rzp_test_"
#    - Use test cards (4111 1111 1111 1111)
#    - No real money charged
#    - Full Razorpay dashboard access
#    - No business verification needed
#    
#    Live Mode (Production):
#    - Key ID starts with "rzp_live_"
#    - Real payment cards
#    - Real money charged
#    - Business verification required
#    - KYC documents needed
# 
# 3. Security Best Practices:
#    
#    Key ID (RAZORPAY_KEY_ID):
#    - PUBLIC - safe to expose to frontend
#    - Used to initialize Razorpay checkout
#    - Example: rzp_test_1234567890abcd
#    
#    Key Secret (RAZORPAY_KEY_SECRET):
#    - SECRET - NEVER expose to frontend
#    - Used for signature verification
#    - Only backend knows this
#    - Example: test_secret_abcd1234efgh5678
#    
#    Webhook Secret (RAZORPAY_WEBHOOK_SECRET):
#    - SECRET - configured in Razorpay dashboard
#    - Used to verify webhook authenticity
#    - Different from Key Secret
#    - Backend-to-backend only
# 
# 4. Property Methods:
#    
#    settings.is_razorpay_configured:
#    - Returns True if both key_id and key_secret set
#    - Use to check if payment processing available
#    
#    settings.is_razorpay_test_mode:
#    - Returns True if key_id starts with "rzp_test_"
#    - Use to show test mode banner in UI
#    
#    settings.is_razorpay_live_mode:
#    - Returns True if key_id starts with "rzp_live_"
#    - Use to show production warnings
# 
# 5. Getting Razorpay Credentials:
#    
#    Step 1: Sign up at https://razorpay.com
#    Step 2: Complete KYC (for live mode)
#    Step 3: Dashboard → Settings → API Keys
#    Step 4: Generate Test/Live keys
#    Step 5: Copy Key ID and Key Secret
#    Step 6: Add to .env file
#    
#    Webhook Secret:
#    Step 1: Dashboard → Settings → Webhooks
#    Step 2: Create webhook URL: https://yourdomain.com/api/v1/payments/webhook
#    Step 3: Generate webhook secret
#    Step 4: Select events: payment.captured, payment.failed
#    Step 5: Copy webhook secret to .env
# 
# 6. Business Rules Configuration:
#    
#    SELLER_ADVANCE_PERCENTAGE: 10 (10-12%)
#    - How much seller pays upfront
#    - 10% of ₹10,00,000 = ₹1,00,000
#    
#    MONTHLY_CHARGE_PERCENTAGE: 1 (1%)
#    - Monthly listing charge
#    - 1% of ₹10,00,000 = ₹10,000/month
#    
#    CLOSING_CHARGE_PERCENTAGE: 3 (3-5%)
#    - Charge when vehicle sold
#    - 3% of ₹1,00,000 advance = ₹3,000
#    
#    SUBSCRIPTION_AMOUNT: 1000 (₹1,000)
#    - Buyer subscription cost
#    - Fixed amount
#    
#    SUBSCRIPTION_DURATION_DAYS: 7
#    - Subscription validity
#    - 7 days from purchase
#    
#    MAX_UNIQUE_CONTACTS: 5
#    - Unique sellers buyer can unlock
#    - Same seller multiple times = 1 count
# 
# 7. Configuration Validation:
#    
#    Field(..., ge=10, le=12):
#    - Validates value between 10-12
#    - Raises error if outside range
#    
#    pattern="^(SELLING_PRICE|REMAINING_BALANCE)$":
#    - Only allows specific string values
#    - Prevents typos
#    
#    min_length=32:
#    - Ensures strong secret keys
#    - Security requirement
# 
# 8. Usage in Services:
#    
#    ```python
#    from app.core.config import settings
#    
#    # PaymentService
#    razorpay_client = razorpay.Client(
#        auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET)
#    )
#    
#    # Router response
#    return {
#        "razorpay_key_id": settings.RAZORPAY_KEY_ID  # Safe to expose
#    }
#    
#    # Signature verification
#    expected = hmac.new(
#        settings.RAZORPAY_KEY_SECRET.encode(),  # Never expose
#        message.encode(),
#        hashlib.sha256
#    ).hexdigest()
#    ```
# 
# 9. Environment-based Configuration:
#    
#    Development (.env):
#    DEBUG=True
#    APP_ENV=development
#    RAZORPAY_KEY_ID=rzp_test_xxx
#    
#    Production (.env):
#    DEBUG=False
#    APP_ENV=production
#    RAZORPAY_KEY_ID=rzp_live_xxx
#    DATABASE_URL=postgresql://prod_user:pass@prod-host/db
#    
#    settings.is_development → True/False
#    settings.is_production → True/False
# 
# 10. Configuration Testing:
#     
#     ```python
#     def test_razorpay_configuration():
#         assert settings.RAZORPAY_KEY_ID, "Razorpay key not configured"
#         assert settings.RAZORPAY_KEY_SECRET, "Razorpay secret not configured"
#         assert settings.is_razorpay_test_mode, "Should use test mode in development"
#         
#         # In production
#         if settings.is_production:
#             assert settings.is_razorpay_live_mode, "Production must use live mode"
#     ```
