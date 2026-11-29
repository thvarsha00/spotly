
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.holds import router as holds_router
from app.api.auth import router as auth_router
from app.api.events import router as events_router
from app.api.admin import router as admin_router
from app.config import settings


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Event ticket reservation system API",
    version="0.1.0",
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
app.include_router(holds_router)

@app.get("/health", tags=["system"])
def health_check():
    return {
        "status": "healthy",
        "service": "spotly-api",
        "version": "0.1.0",
    }
