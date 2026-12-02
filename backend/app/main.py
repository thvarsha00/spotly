from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.holds import router as holds_router
from app.api.hold_release import router as hold_release_router
from app.api.auth import router as auth_router
from app.api.events import router as events_router
from app.api.admin import router as admin_router
from app.api.organizer_applications import router as organizer_applications_router
from app.api.bookings import router as bookings_router
from app.api.booking_account import router as booking_account_router
from app.api.payment_orders import router as payment_orders_router
from app.api.payment_verify import router as payment_verify_router

from app.config import settings
from app.expiry_worker import expiry_lifespan


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Event ticket reservation system API",
    version="0.1.0",
    lifespan=expiry_lifespan,
)


if settings.CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


app.include_router(auth_router)
app.include_router(events_router)
app.include_router(admin_router)
app.include_router(organizer_applications_router)
app.include_router(bookings_router)
app.include_router(booking_account_router)
app.include_router(payment_orders_router)
app.include_router(payment_verify_router)
app.include_router(holds_router)
app.include_router(hold_release_router)


@app.get("/health", tags=["system"])
def health_check():
    return {
        "status": "healthy",
        "service": "spotly-api",
        "version": "0.1.0",
    }
