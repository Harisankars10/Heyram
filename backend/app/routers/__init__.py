"""
Routers Package

API route handlers for the application.
"""

from app.routers.auth import router as auth_router
from app.routers.otp import router as otp_router
from app.routers.sellers import router as sellers_router
from app.routers.buyers import router as buyers_router
from app.routers.vehicles import router as vehicles_router
from app.routers.search import router as search_router
from app.routers.payments import router as payments_router
from app.routers.subscriptions import router as subscriptions_router
from app.routers.favourites import router as favourites_router
from app.routers.ai import router as ai_router
from app.routers.sold_vehicles import router as sold_vehicles_router
from app.routers.refunds import router as refunds_router
from app.routers.notifications import router as notifications_router
from app.routers.admin import router as admin_router

__all__ = [
    "auth_router",
    "otp_router",
    "sellers_router",
    "buyers_router",
    "vehicles_router",
    "search_router",
    "payments_router",
    "subscriptions_router",
    "favourites_router",
    "ai_router",
    "sold_vehicles_router",
    "refunds_router",
    "notifications_router",
    "admin_router",
]
