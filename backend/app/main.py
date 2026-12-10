"""
Main FastAPI Application - Entry point for Car Marketplace backend.
"""

import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded

from app.core.config import settings
from app.core.database import check_db_connection
from app.middleware.logging_middleware import LoggingMiddleware
from app.middleware.rate_limit import limiter
from app.services.scheduler_service import scheduler_service

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan context manager for startup/shutdown."""
    # Startup
    logger.info(f"Starting {settings.APP_NAME}")
    logger.info(f"Environment: {settings.APP_ENV}")
    logger.info(f"Debug mode: {settings.DEBUG}")
    
    if check_db_connection():
        logger.info("✓ Database connection successful")
    else:
        logger.error("✗ Database connection failed")
    
    # Start scheduler for automated jobs (monthly billing, cleanup)
    scheduler_service.start()
    logger.info("✓ Scheduler started successfully")
    
    yield
    
    # Shutdown
    logger.info(f"Shutting down {settings.APP_NAME}")
    
    # Stop scheduler gracefully
    scheduler_service.stop()
    logger.info("✓ Scheduler stopped successfully")


app = FastAPI(
    title=settings.APP_NAME,
    description="Car marketplace platform backend",
    version="1.0.0",
    docs_url=f"{settings.api_prefix}/docs",
    redoc_url=f"{settings.api_prefix}/redoc",
    openapi_url=f"{settings.api_prefix}/openapi.json",
    lifespan=lifespan
)

# Add rate limiting
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, lambda request, exc: JSONResponse(
    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
    content={"detail": "Rate limit exceeded. Please try again later."}
))

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=settings.CORS_ALLOW_CREDENTIALS,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(LoggingMiddleware)


@app.get("/", tags=["Root"])
async def root():
    """Root endpoint with API information."""
    return {
        "name": settings.APP_NAME,
        "version": "1.0.0",
        "status": "running",
        "environment": settings.APP_ENV,
        "docs_url": f"{settings.api_prefix}/docs"
    }


@app.get(f"{settings.api_prefix}/health", tags=["Health"])
async def health_check():
    """Health check for monitoring and load balancers."""
    db_healthy = check_db_connection()
    
    health_status = {
        "status": "healthy" if db_healthy else "unhealthy",
        "application": "running",
        "database": "connected" if db_healthy else "disconnected",
        "environment": settings.APP_ENV
    }
    
    status_code = status.HTTP_200_OK if db_healthy else status.HTTP_503_SERVICE_UNAVAILABLE
    
    return JSONResponse(
        status_code=status_code,
        content=health_status
    )


# Include routers
from app.routers import (
    auth_router,
    sellers_router,
    buyers_router,
    vehicles_router,
    search_router,
    payments_router,
    subscriptions_router,
    favourites_router,
    ai_router,
    sold_vehicles_router,
    refunds_router,
    notifications_router,
    admin_router,
    otp_router
)

app.include_router(auth_router, prefix=f"{settings.api_prefix}/auth", tags=["Authentication"])
app.include_router(otp_router, prefix=f"{settings.api_prefix}", tags=["OTP"])
app.include_router(sellers_router, prefix=f"{settings.api_prefix}/sellers", tags=["Sellers"])
app.include_router(buyers_router, prefix=f"{settings.api_prefix}/buyers", tags=["Buyers"])
app.include_router(vehicles_router, prefix=f"{settings.api_prefix}/vehicles", tags=["Vehicles"])
app.include_router(search_router, prefix=f"{settings.api_prefix}", tags=["Search"])
app.include_router(payments_router, prefix=f"{settings.api_prefix}", tags=["Payments"])
app.include_router(subscriptions_router, prefix=f"{settings.api_prefix}", tags=["Subscriptions"])
app.include_router(favourites_router, prefix=f"{settings.api_prefix}", tags=["Favourites"])
app.include_router(ai_router, prefix=f"{settings.api_prefix}", tags=["AI Integration"])
app.include_router(sold_vehicles_router, prefix=f"{settings.api_prefix}", tags=["Sold Vehicles"])
app.include_router(refunds_router, prefix=f"{settings.api_prefix}", tags=["Refunds"])
app.include_router(notifications_router, prefix=f"{settings.api_prefix}", tags=["Notifications"])
app.include_router(admin_router, prefix=f"{settings.api_prefix}", tags=["Admin"])


@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    """Catch-all exception handler for unhandled errors."""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    
    if settings.DEBUG:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "success": False,
                "message": "Internal server error",
                "detail": str(exc),
                "type": type(exc).__name__
            }
        )
    else:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "success": False,
                "message": "An unexpected error occurred",
                "errors": []
            }
        )
