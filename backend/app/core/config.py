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
    
    # Razorpay Configuration
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = ""
    
    # Email Configuration
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    EMAIL_FROM: str = "noreply@carmarketplace.com"
    EMAIL_FROM_NAME: str = "Car Marketplace"
    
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
