from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Booking, BookingStatus
from app.routers.bookings import rate_limiter


def booking_payload(**overrides):
    payload = {
        "name": "Aleksey",
        "datetime": "2026-07-01T10:30:00+00:00",
        "service_type": "consultation",
    }
    payload.update(overrides)
    return payload


def test_create_booking_returns_pending_and_enqueues_task(client: TestClient):
    response = client.post("/bookings", json=booking_payload())

    assert response.status_code == 201
    body = response.json()
    assert body["id"] == 1
    assert body["name"] == "Aleksey"
    assert body["status"] == "pending"
    assert body["service_type"] == "consultation"
    assert body["datetime"] == "2026-07-01T10:30:00"
    assert client.app.state.queue_spy.booking_ids == [1]


def test_create_booking_validates_required_fields(client: TestClient):
    response = client.post("/bookings", json={"name": "", "service_type": "consultation"})

    assert response.status_code == 422


def test_get_booking_status(client: TestClient):
    created = client.post("/bookings", json=booking_payload()).json()

    response = client.get(f"/bookings/{created['id']}")

    assert response.status_code == 200
    assert response.json() == {"id": created["id"], "status": "pending"}


def test_get_booking_status_returns_404(client: TestClient):
    response = client.get("/bookings/999")

    assert response.status_code == 404
    assert response.json()["detail"] == "Booking not found"


def test_list_bookings_supports_status_filter_and_pagination(client: TestClient, db_session: Session):
    db_session.add_all(
        [
            Booking(
                name="Pending user",
                booking_datetime=datetime(2026, 7, 1, tzinfo=UTC),
                service_type="call",
                status=BookingStatus.pending,
            ),
            Booking(
                name="Confirmed user",
                booking_datetime=datetime(2026, 7, 2, tzinfo=UTC),
                service_type="call",
                status=BookingStatus.confirmed,
            ),
            Booking(
                name="Another confirmed user",
                booking_datetime=datetime(2026, 7, 3, tzinfo=UTC),
                service_type="audit",
                status=BookingStatus.confirmed,
            ),
        ]
    )
    db_session.commit()

    response = client.get("/bookings", params={"status": "confirmed", "limit": 1, "offset": 0})

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert body["limit"] == 1
    assert body["offset"] == 0
    assert len(body["items"]) == 1
    assert body["items"][0]["status"] == "confirmed"


def test_list_bookings_rejects_invalid_status(client: TestClient):
    response = client.get("/bookings", params={"status": "cancelled"})

    assert response.status_code == 422


def test_delete_pending_booking(client: TestClient):
    created = client.post("/bookings", json=booking_payload()).json()

    delete_response = client.delete(f"/bookings/{created['id']}")

    assert delete_response.status_code == 204
    assert client.get(f"/bookings/{created['id']}").status_code == 404


def test_delete_confirmed_booking_returns_conflict(client: TestClient, db_session: Session):
    booking = Booking(
        name="Confirmed user",
        booking_datetime=datetime(2026, 7, 1, tzinfo=UTC),
        service_type="consultation",
        status=BookingStatus.confirmed,
    )
    db_session.add(booking)
    db_session.commit()
    db_session.refresh(booking)

    response = client.delete(f"/bookings/{booking.id}")

    assert response.status_code == 409
    assert response.json()["detail"] == "Only pending bookings can be cancelled"


def test_post_bookings_rate_limited_returns_429(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    # Опускаем лимит до 2 запросов в окне, чтобы проверить срабатывание 429.
    monkeypatch.setattr(rate_limiter, "limit", 2)
    rate_limiter.reset()

    assert client.post("/bookings", json=booking_payload()).status_code == 201
    assert client.post("/bookings", json=booking_payload()).status_code == 201

    throttled = client.post("/bookings", json=booking_payload())
    assert throttled.status_code == 429
