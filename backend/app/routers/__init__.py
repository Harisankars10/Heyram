"""
Routers Package

API route handlers for the application.
"""

from app.routers.auth import router as auth_router

__all__ = [
    "auth_router",
]
