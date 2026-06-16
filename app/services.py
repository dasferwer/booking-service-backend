import logging
import random
from dataclasses import dataclass

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Booking, BookingStatus
from app.schemas import BookingCreate

logger = logging.getLogger(__name__)


class BookingNotFoundError(Exception):
    pass


class BookingCancellationError(Exception):
    pass


class ExternalNotificationError(Exception):
    pass


@dataclass(frozen=True)
class BookingPage:
    total: int
    items: list[Booking]


def create_booking(db: Session, payload: BookingCreate) -> Booking:
    booking = Booking(
        name=payload.name,
        booking_datetime=payload.booking_datetime,
        service_type=payload.service_type,
        status=BookingStatus.pending,
    )
    db.add(booking)
    db.commit()
    db.refresh(booking)
    return booking


def get_booking(db: Session, booking_id: int) -> Booking:
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise BookingNotFoundError
    return booking


def list_bookings(
    db: Session,
    *,
    status: BookingStatus | None,
    limit: int,
    offset: int,
) -> BookingPage:
    query: Select[tuple[Booking]] = select(Booking).order_by(Booking.created_at.desc(), Booking.id.desc())
    count_query = select(func.count()).select_from(Booking)

    if status is not None:
        query = query.where(Booking.status == status)
        count_query = count_query.where(Booking.status == status)

    total = db.scalar(count_query) or 0
    items = list(db.scalars(query.limit(limit).offset(offset)).all())
    return BookingPage(total=total, items=items)


def cancel_booking(db: Session, booking_id: int) -> None:
    booking = get_booking(db, booking_id)
    if booking.status != BookingStatus.pending:
        raise BookingCancellationError

    db.delete(booking)
    db.commit()


def should_simulate_external_failure() -> bool:
    return random.random() < get_settings().booking_failure_probability


def send_mock_notification(booking: Booking) -> None:
    logger.info(
        "Mock notification sent",
        extra={
            "booking_id": booking.id,
            "status": booking.status.value,
            "service_type": booking.service_type,
        },
    )


def confirm_booking_with_notification(db: Session, booking_id: int) -> BookingStatus | None:
    booking = db.get(Booking, booking_id)
    if booking is None:
        logger.info("Booking disappeared before worker processed it", extra={"booking_id": booking_id})
        return None

    if booking.status != BookingStatus.pending:
        logger.info(
            "Booking already processed",
            extra={"booking_id": booking.id, "status": booking.status.value},
        )
        return booking.status

    if should_simulate_external_failure():
        raise ExternalNotificationError("External notification service failed")

    booking.status = BookingStatus.confirmed
    db.commit()
    db.refresh(booking)
    send_mock_notification(booking)
    return booking.status


def mark_booking_failed(db: Session, booking_id: int) -> BookingStatus | None:
    booking = db.get(Booking, booking_id)
    if booking is None:
        return None

    if booking.status != BookingStatus.pending:
        return booking.status

    booking.status = BookingStatus.failed
    db.commit()
    db.refresh(booking)
    logger.warning("Booking processing failed", extra={"booking_id": booking.id, "status": booking.status.value})
    return booking.status
