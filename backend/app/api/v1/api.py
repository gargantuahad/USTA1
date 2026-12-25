from fastapi import APIRouter

from app.api.v1.endpoints import (
    admin,
    admin_operations,
    auth,
    categories,
    favorites,
    gigs,
    media,
    messages,
    notifications,
    orders,
    payments,
    reports,
    reviews,
    site,
    users,
)

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(categories.router, prefix="/categories", tags=["categories"])
api_router.include_router(gigs.router, prefix="/gigs", tags=["gigs"])
api_router.include_router(orders.router, prefix="/orders", tags=["orders"])
api_router.include_router(reviews.router, prefix="/reviews", tags=["reviews"])
api_router.include_router(messages.router, prefix="/messages", tags=["messages"])
api_router.include_router(notifications.router, prefix="/notifications", tags=["notifications"])
api_router.include_router(favorites.router, prefix="/favorites", tags=["favorites"])
api_router.include_router(admin.router, prefix="/admin", tags=["admin"])
api_router.include_router(admin_operations.router, prefix="/admin", tags=["admin"])
api_router.include_router(reports.router, prefix="/reports", tags=["reports"])
api_router.include_router(site.router, tags=["site"])
api_router.include_router(payments.router, prefix="/payments", tags=["payments"])
api_router.include_router(media.router, prefix="/media", tags=["media"])
