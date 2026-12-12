"""
Application Configuration Module

This module manages all configuration settings for the car marketplace backend.
It uses Pydantic Settings to load environment variables and provide type-safe access.
"""

from pathlib import Path
from typing import List, Optional
from urllib.parse import quote_plus
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, field_validator, model_validator

_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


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
    DATABASE_HOST: Optional[str] = None
    DATABASE_PORT: int = 5432
    DATABASE_NAME: Optional[str] = None
    DATABASE_USER: Optional[str] = None
    DATABASE_PASSWORD: Optional[str] = None
    DATABASE_ECHO: bool = False
    DATABASE_POOL_SIZE: int = 5
    DATABASE_MAX_OVERFLOW: int = 10

    @model_validator(mode="after")
    def assemble_database_url(self) -> "Settings":
        """Build DATABASE_URL from split Postgres env vars when DATABASE_URL is unset or empty."""
        if (
            "DATABASE_URL" not in self.model_fields_set or not (self.DATABASE_URL or "").strip()
        ) and any(
            f in self.model_fields_set
            for f in ("DATABASE_HOST", "DATABASE_USER", "DATABASE_PASSWORD", "DATABASE_NAME")
        ):
            host = self.DATABASE_HOST or "localhost"
            port = self.DATABASE_PORT or 5432
            user = quote_plus(self.DATABASE_USER or "postgres")
            password = quote_plus(self.DATABASE_PASSWORD or "")
            db_name = (self.DATABASE_NAME or "").strip() or "car_marketplace"
            self.DATABASE_URL = f"postgresql://{user}:{password}@{host}:{port}/{db_name}"
        return self
    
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
    BCRYPT_ROUNDS: int = Field(
        default=12,
        ge=4,
        le=16,
        description="Bcrypt cost factor (automatically lowered during tests if not overridden)"
    )
    FRONTEND_URL: str = Field(
        default="http://localhost:3000",
        description="Frontend URL for email links"
    )
    
    EMAIL_NOTIFICATIONS_ENABLED: bool = Field(
        default=True,
        description="Also send in-app notifications by email when SMTP is configured"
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
    AI_PROVIDER: str = "groq"
    AI_SERVICE_URL: str = "https://api.groq.com/openai/v1"
    AI_SERVICE_API_KEY: str = ""
    GROQ_API_KEY: str = ""
    GROQ_BASE_URL: str = "https://api.groq.com/openai/v1"
    GROQ_TEXT_MODEL: str = "openai/gpt-oss-120b"
    GROQ_VISION_MODEL: str = "qwen/qwen3.8-27b"
    GROQ_TIMEOUT_SECONDS: int = 30
    USE_MOCK_AI: bool = True

    @property
    def effective_ai_api_key(self) -> str:
        """Return configured AI/Groq API key (GROQ_API_KEY takes precedence)."""
        return (self.GROQ_API_KEY or self.AI_SERVICE_API_KEY or "").strip()

    @property
    def effective_groq_base_url(self) -> str:
        """Return active Groq OpenAI-compatible base URL."""
        if self.GROQ_BASE_URL:
            return self.GROQ_BASE_URL.rstrip("/")
        if self.AI_SERVICE_URL and not self.AI_SERVICE_URL.startswith("http://localhost:8001"):
            return self.AI_SERVICE_URL.rstrip("/")
        return "https://api.groq.com/openai/v1"

    @property
    def is_ai_configured(self) -> bool:
        """Return True when an AI provider API key is configured."""
        return bool(self.effective_ai_api_key)
    
    # Rate Limiting
    RATE_LIMIT_ENABLED: bool = True
    LOGIN_RATE_LIMIT: str = "5/15minutes"
    API_RATE_LIMIT: str = "100/minute"
    
    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_FILE: str = "./logs/app.log"
    
    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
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


settings = Settings()
