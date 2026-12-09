"""
Main FastAPI Application

This is the entry point for the Car Marketplace backend application.
It configures the FastAPI app, middleware, CORS, and includes all routers.
"""

import logging
from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.database import check_db_connection
from app.middleware.logging_middleware import LoggingMiddleware

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)

# Create FastAPI application instance
app = FastAPI(
    title=settings.APP_NAME,
    description="A comprehensive backend system for a car marketplace platform",
    version="1.0.0",
    docs_url=f"{settings.api_prefix}/docs",  # Swagger UI
    redoc_url=f"{settings.api_prefix}/redoc",  # ReDoc
    openapi_url=f"{settings.api_prefix}/openapi.json"
)

# Add CORS middleware
# CORS (Cross-Origin Resource Sharing) allows frontend on different domain to access API
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,  # Frontend URLs
    allow_credentials=settings.CORS_ALLOW_CREDENTIALS,
    allow_methods=["*"],  # Allow all HTTP methods (GET, POST, PUT, DELETE, etc.)
    allow_headers=["*"],  # Allow all headers
)

# Add custom logging middleware
app.add_middleware(LoggingMiddleware)


@app.on_event("startup")
async def startup_event():
    """
    Runs when the application starts.
    
    Performs:
    - Database connection check
    - Initial configuration logging
    """
    logger.info(f"Starting {settings.APP_NAME}")
    logger.info(f"Environment: {settings.APP_ENV}")
    logger.info(f"Debug mode: {settings.DEBUG}")
    
    # Check database connection
    if check_db_connection():
        logger.info("✓ Database connection successful")
    else:
        logger.error("✗ Database connection failed")
        # In production, you might want to prevent startup if DB is unavailable


@app.on_event("shutdown")
async def shutdown_event():
    """
    Runs when the application shuts down.
    
    Performs cleanup operations.
    """
    logger.info(f"Shutting down {settings.APP_NAME}")


@app.get("/", tags=["Root"])
async def root():
    """
    Root endpoint - basic API information.
    
    Returns:
        dict: API name, version, and status
    """
    return {
        "name": settings.APP_NAME,
        "version": "1.0.0",
        "status": "running",
        "environment": settings.APP_ENV,
        "docs_url": f"{settings.api_prefix}/docs"
    }


@app.get(f"{settings.api_prefix}/health", tags=["Health"])
async def health_check():
    """
    Health check endpoint.
    
    Used by monitoring systems and load balancers to verify the
    application is running and can connect to the database.
    
    Returns:
        JSONResponse: Health status of application and database
    """
    # Check database connection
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
    admin_router
)

app.include_router(
    auth_router,
    prefix=f"{settings.api_prefix}/auth",
    tags=["Authentication"]
)

app.include_router(
    sellers_router,
    prefix=f"{settings.api_prefix}/sellers",
    tags=["Sellers"]
)

app.include_router(
    buyers_router,
    prefix=f"{settings.api_prefix}/buyers",
    tags=["Buyers"]
)

app.include_router(
    vehicles_router,
    prefix=f"{settings.api_prefix}/vehicles",
    tags=["Vehicles"]
)

app.include_router(
    search_router,
    prefix=f"{settings.api_prefix}",
    tags=["Search"]
)

app.include_router(
    payments_router,
    prefix=f"{settings.api_prefix}",
    tags=["Payments"]
)

app.include_router(
    subscriptions_router,
    prefix=f"{settings.api_prefix}",
    tags=["Subscriptions"]
)

app.include_router(
    favourites_router,
    prefix=f"{settings.api_prefix}",
    tags=["Favourites"]
)

app.include_router(
    ai_router,
    prefix=f"{settings.api_prefix}",
    tags=["AI Integration"]
)

app.include_router(
    sold_vehicles_router,
    prefix=f"{settings.api_prefix}",
    tags=["Sold Vehicles"]
)

app.include_router(
    refunds_router,
    prefix=f"{settings.api_prefix}",
    tags=["Refunds"]
)

app.include_router(
    notifications_router,
    prefix=f"{settings.api_prefix}",
    tags=["Notifications"]
)

app.include_router(
    admin_router,
    prefix=f"{settings.api_prefix}",
    tags=["Admin"]
)

# Future routers will be added here


# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    """
    Catch-all exception handler for unhandled errors.
    
    In production, this prevents sensitive error details from being exposed.
    Logs the error for debugging while returning a generic message to client.
    """
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    
    if settings.DEBUG:
        # In development, return detailed error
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
        # In production, return generic error
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "success": False,
                "message": "An unexpected error occurred. Please try again later.",
                "errors": []
            }
        )


# Interview Explanation:
# ---------------------
# 
# FastAPI Application Structure:
# 
# 1. App Initialization:
#    - Creates FastAPI instance with metadata
#    - Configures API documentation (Swagger UI, ReDoc)
#    - Sets up URL prefixes (/api/v1)
# 
# 2. Middleware Stack (runs in order):
#    a) CORSMiddleware: Handles cross-origin requests
#    b) LoggingMiddleware: Logs all requests
#    
#    Request → CORS → Logging → Route Handler → Logging → CORS → Response
# 
# 3. CORS (Cross-Origin Resource Sharing):
#    - Allows frontend on different domain to call API
#    - Example: Frontend at localhost:3000 calls API at localhost:8000
#    - Without CORS, browsers block these requests
#    - In production, only allow specific frontend domains
# 
# 4. Lifecycle Events:
#    - startup: Runs once when server starts
#    - shutdown: Runs once when server stops
#    - Used for initialization and cleanup
# 
# 5. Health Check Endpoint:
#    - Used by monitoring systems (e.g., Kubernetes, AWS ELB)
#    - Returns 200 if healthy, 503 if unhealthy
#    - Checks database connection
#    - Load balancers use this to route traffic
# 
# 6. Exception Handling:
#    - Catches all unhandled exceptions
#    - Prevents server crashes
#    - Logs errors for debugging
#    - Returns safe error messages in production
# 
# 7. API Documentation:
#    - Swagger UI: /api/v1/docs (interactive testing)
#    - ReDoc: /api/v1/redoc (better for reading)
#    - OpenAPI JSON: /api/v1/openapi.json (for tools)
# 
# 8. Why This Structure?
#    - Separation of concerns
#    - Easy to add new routers
#    - Centralized configuration
#    - Production-ready error handling
#    - Built-in documentation
