from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import BookingStatus
from app.rate_limit import FixedWindowRateLimiter
from app.schemas import BookingCreate, BookingList, BookingRead, BookingStatusRead
from app.services import (
    BookingCancellationError,
    BookingNotFoundError,
    cancel_booking,
    create_booking,
    get_booking,
    list_bookings,
)
from app.tasks import process_booking_task

router = APIRouter(prefix="/bookings", tags=["bookings"])
rate_limiter = FixedWindowRateLimiter(limit=get_settings().rate_limit_per_minute)
DbSession = Annotated[Session, Depends(get_db)]
StatusFilter = Annotated[BookingStatus | None, Query(alias="status")]
LimitQuery = Annotated[int, Query(ge=1, le=100)]
OffsetQuery = Annotated[int, Query(ge=0)]


def check_post_rate_limit(request: Request) -> None:
    client_host = request.client.host if request.client else "unknown"
    if not rate_limiter.allow(client_host):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many booking creation requests. Please try again later.",
        )


@router.post(
    "",
    response_model=BookingRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(check_post_rate_limit)],
)
def create_booking_endpoint(payload: BookingCreate, db: DbSession) -> BookingRead:
    booking = create_booking(db, payload)
    process_booking_task.delay(booking.id)
    return BookingRead.model_validate(booking)


@router.get("/{booking_id}", response_model=BookingStatusRead)
def get_booking_status_endpoint(booking_id: int, db: DbSession) -> BookingStatusRead:
    try:
        booking = get_booking(db, booking_id)
    except BookingNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found") from None

    return BookingStatusRead.model_validate(booking)


@router.get("", response_model=BookingList)
def list_bookings_endpoint(
    db: DbSession,
    status_filter: StatusFilter = None,
    limit: LimitQuery = 20,
    offset: OffsetQuery = 0,
) -> BookingList:
    page = list_bookings(db, status=status_filter, limit=limit, offset=offset)
    return BookingList(
        total=page.total,
        limit=limit,
        offset=offset,
        items=[BookingRead.model_validate(item) for item in page.items],
    )


@router.delete("/{booking_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_booking_endpoint(booking_id: int, db: DbSession) -> Response:
    try:
        cancel_booking(db, booking_id)
    except BookingNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found") from None
    except BookingCancellationError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only pending bookings can be cancelled",
        ) from None

    return Response(status_code=status.HTTP_204_NO_CONTENT)
