import logging
from typing import Any, Protocol

from celery import Task
from sqlalchemy.orm import Session, sessionmaker

from app.celery_app import celery_app
from app.config import get_settings
from app.database import SessionLocal
from app.logging import configure_logging
from app.models import BookingStatus
from app.services import ExternalNotificationError, confirm_booking_with_notification, mark_booking_failed

configure_logging()
logger = logging.getLogger(__name__)


class RetryableTask(Protocol):
    request: Any

    def retry(self, *, exc: Exception, countdown: int) -> Any:
        ...


def retry_delay_seconds(retry_number: int) -> int:
    settings = get_settings()
    return settings.celery_retry_base_delay_seconds * (2 ** retry_number)


def handle_booking_task(
    task: RetryableTask,
    booking_id: int,
    *,
    session_factory: sessionmaker[Session] = SessionLocal,
) -> dict[str, str | int | None]:
    settings = get_settings()

    with session_factory() as db:
        try:
            status = confirm_booking_with_notification(db, booking_id)
        except ExternalNotificationError as exc:
            current_retry = getattr(task.request, "retries", 0)
            if current_retry < settings.celery_max_retries:
                delay = retry_delay_seconds(current_retry)
                logger.warning(
                    "Retrying booking processing",
                    extra={"booking_id": booking_id, "status": BookingStatus.pending.value},
                )
                raise task.retry(exc=exc, countdown=delay) from exc

            status = mark_booking_failed(db, booking_id)

    return {
        "booking_id": booking_id,
        "status": status.value if isinstance(status, BookingStatus) else None,
    }


@celery_app.task(bind=True, name="bookings.process_booking")
def process_booking_task(self: Task, booking_id: int) -> dict[str, str | int | None]:
    return handle_booking_task(self, booking_id)
