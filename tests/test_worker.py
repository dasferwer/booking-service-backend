from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.models import Booking, BookingStatus
from app.services import ExternalNotificationError
from app.tasks import handle_booking_task


class DummyTask:
    def __init__(self, retries: int = 0) -> None:
        self.request = SimpleNamespace(retries=retries)

    def retry(self, *, exc: Exception, countdown: int):
        raise exc


def create_pending_booking(db_session: Session) -> Booking:
    booking = Booking(
        name="Worker user",
        booking_datetime=datetime(2026, 7, 1, tzinfo=UTC),
        service_type="consultation",
        status=BookingStatus.pending,
    )
    db_session.add(booking)
    db_session.commit()
    db_session.refresh(booking)
    return booking


def test_worker_confirms_booking_and_is_idempotent(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
):
    booking = create_pending_booking(db_session)
    session_factory = sessionmaker(bind=db_session.get_bind(), autocommit=False, autoflush=False)

    notification_mock = Mock()
    monkeypatch.setattr("app.services.should_simulate_external_failure", lambda: False)
    monkeypatch.setattr("app.services.send_mock_notification", notification_mock)

    first_result = handle_booking_task(DummyTask(), booking.id, session_factory=session_factory)
    second_result = handle_booking_task(DummyTask(), booking.id, session_factory=session_factory)

    db_session.refresh(booking)
    assert first_result == {"booking_id": booking.id, "status": "confirmed"}
    assert second_result == {"booking_id": booking.id, "status": "confirmed"}
    assert booking.status == BookingStatus.confirmed
    notification_mock.assert_called_once()


def test_worker_marks_booking_failed_after_retry_limit(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
):
    booking = create_pending_booking(db_session)
    session_factory = sessionmaker(bind=db_session.get_bind(), autocommit=False, autoflush=False)

    monkeypatch.setattr("app.services.should_simulate_external_failure", lambda: True)

    result = handle_booking_task(DummyTask(retries=3), booking.id, session_factory=session_factory)

    db_session.refresh(booking)
    assert result == {"booking_id": booking.id, "status": "failed"}
    assert booking.status == BookingStatus.failed


def test_worker_retries_before_marking_failed(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
):
    booking = create_pending_booking(db_session)
    session_factory = sessionmaker(bind=db_session.get_bind(), autocommit=False, autoflush=False)

    monkeypatch.setattr("app.services.should_simulate_external_failure", lambda: True)

    with pytest.raises(ExternalNotificationError):
        handle_booking_task(DummyTask(retries=0), booking.id, session_factory=session_factory)

    db_session.refresh(booking)
    assert booking.status == BookingStatus.pending


def test_worker_handles_missing_booking(db_session: Session):
    # Бронь могли удалить до того, как воркер взял задачу — задача не должна падать.
    session_factory = sessionmaker(bind=db_session.get_bind(), autocommit=False, autoflush=False)

    result = handle_booking_task(DummyTask(), 999_999, session_factory=session_factory)

    assert result == {"booking_id": 999_999, "status": None}
