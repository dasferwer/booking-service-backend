from fastapi import FastAPI

from app.config import get_settings
from app.logging import configure_logging
from app.routers.bookings import router as bookings_router

configure_logging()

settings = get_settings()
app = FastAPI(title=settings.app_name)


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(bookings_router)
