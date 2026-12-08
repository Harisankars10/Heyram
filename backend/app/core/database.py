"""
Database Connection and Session Management

This module sets up the SQLAlchemy database connection, session management,
and provides the Base class for all database models.
"""

from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from typing import Generator

from app.core.config import settings


# Create SQLAlchemy engine
# The engine is the starting point for any SQLAlchemy application
engine = create_engine(
    settings.DATABASE_URL,
    echo=settings.DATABASE_ECHO,  # Log SQL queries if True
    pool_size=settings.DATABASE_POOL_SIZE,
    max_overflow=settings.DATABASE_MAX_OVERFLOW,
    pool_pre_ping=True,  # Verify connections before using them
)

# Create SessionLocal class
# Each instance of SessionLocal will be a database session
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

# Create Base class for declarative models
# All database models will inherit from this Base class
Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    """
    Database session dependency for FastAPI.
    
    This function is used as a dependency in FastAPI route handlers
    to provide a database session. It ensures the session is properly
    closed after the request is complete, even if an error occurs.
    
    Usage in route:
        @router.get("/users")
        def get_users(db: Session = Depends(get_db)):
            users = db.query(User).all()
            return users
    
    Yields:
        Session: SQLAlchemy database session
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """
    Initialize the database by creating all tables.
    
    This function should only be used for initial setup or testing.
    In production, use Alembic migrations instead.
    
    Note: This creates tables based on models imported in app.models
    """
    # Import all models here to ensure they're registered with Base
    # This will be done when we create the models in Phase 2
    from app.models import user, seller, buyer, vehicle  # noqa
    
    Base.metadata.create_all(bind=engine)


def check_db_connection() -> bool:
    """
    Check if database connection is working.
    
    Returns:
        bool: True if connection successful, False otherwise
    """
    try:
        # Try to execute a simple query
        db = SessionLocal()
        db.execute("SELECT 1")
        db.close()
        return True
    except Exception as e:
        print(f"Database connection failed: {e}")
        return False


# Interview Explanation:
# ---------------------
# SQLAlchemy Architecture:
# 
# 1. Engine: Manages connections to the database
#    - Connection pooling for efficiency
#    - pool_pre_ping checks if connection is alive before using
# 
# 2. Session: Handles transactions and ORM operations
#    - autocommit=False: We manually control transactions
#    - autoflush=False: Changes aren't automatically sent to DB
# 
# 3. Base: Parent class for all models
#    - Provides metadata about tables
#    - Used to create/drop tables
# 
# 4. get_db(): FastAPI dependency injection pattern
#    - Provides a session to route handlers
#    - Automatically closes session after request
#    - try/finally ensures cleanup even on errors
# 
# This design pattern separates concerns:
# - Database connection logic is centralized
# - Each request gets its own session
# - Sessions are properly managed (no leaks)
