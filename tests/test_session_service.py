
from datetime import datetime, timedelta, timezone

import pytest

from app.services.session_service import SessionService


@pytest.fixture
def service():
    return SessionService(timeout_minutes=30)


def test_invalid_timeout():
    with pytest.raises(ValueError):
        SessionService(timeout_minutes=0)


def test_create_new_session(service, monkeypatch):
    monkeypatch.setattr(
        "app.services.session_service.repository.get_active_session",
        lambda customer_id: None,
    )

    expected = {
        "id": 1,
        "customer_id": 10,
        "status": "active",
    }

    monkeypatch.setattr(
        "app.services.session_service.repository.create_session",
        lambda **kwargs: expected,
    )

    session = service.get_or_create_session(10)

    assert session == expected


def test_reuse_active_session(service, monkeypatch):
    expected = {
        "id": 1,
        "customer_id": 10,
        "status": "active",
        "expires_at": (
            datetime.now(timezone.utc) + timedelta(minutes=20)
        ).isoformat(),
    }

    monkeypatch.setattr(
        "app.services.session_service.repository.get_active_session",
        lambda customer_id: expected,
    )

    session = service.get_or_create_session(10)

    assert session == expected


def test_expired_session_creates_new_session(service, monkeypatch):
    expired = {
        "id": 1,
        "customer_id": 10,
        "status": "active",
        "expires_at": (
            datetime.now(timezone.utc) - timedelta(minutes=1)
        ).isoformat(),
    }

    new_session = {
        "id": 2,
        "customer_id": 10,
        "status": "active",
    }

    monkeypatch.setattr(
        "app.services.session_service.repository.get_active_session",
        lambda customer_id: expired,
    )

    expired_calls = []

    monkeypatch.setattr(
        "app.services.session_service.repository.expire_session",
        lambda session_id: expired_calls.append(session_id) or True,
    )

    monkeypatch.setattr(
        "app.services.session_service.repository.create_session",
        lambda **kwargs: new_session,
    )

    session = service.get_or_create_session(10)

    assert expired_calls == [1]
    assert session == new_session


def test_get_session(service, monkeypatch):
    expected = {"id": 1, "status": "active"}

    monkeypatch.setattr(
        "app.services.session_service.repository.get_session_by_id",
        lambda session_id: expected,
    )

    assert service.get_session(1) == expected


def test_get_active_session_expired(service, monkeypatch):
    expired = {
        "id": 1,
        "status": "active",
        "expires_at": (
            datetime.now(timezone.utc) - timedelta(minutes=1)
        ).isoformat(),
    }

    expired_calls = []

    monkeypatch.setattr(
        "app.services.session_service.repository.get_active_session",
        lambda customer_id: expired,
    )

    monkeypatch.setattr(
        "app.services.session_service.repository.expire_session",
        lambda session_id: expired_calls.append(session_id) or True,
    )

    assert service.get_active_session(10) is None
    assert expired_calls == [1]


def test_update_activity(service, monkeypatch):
    session = {
        "id": 1,
        "status": "active",
        "expires_at": (
            datetime.now(timezone.utc) + timedelta(minutes=20)
        ).isoformat(),
    }

    expected = {
        "id": 1,
        "status": "active",
    }

    monkeypatch.setattr(
        "app.services.session_service.repository.get_session_by_id",
        lambda session_id: session,
    )

    monkeypatch.setattr(
        "app.services.session_service.repository.update_session_activity",
        lambda **kwargs: expected,
    )

    assert service.update_activity(1) == expected


def test_update_expired_session(service, monkeypatch):
    session = {
        "id": 1,
        "status": "active",
        "expires_at": (
            datetime.now(timezone.utc) - timedelta(minutes=1)
        ).isoformat(),
    }

    expired_calls = []

    monkeypatch.setattr(
        "app.services.session_service.repository.get_session_by_id",
        lambda session_id: session,
    )

    monkeypatch.setattr(
        "app.services.session_service.repository.expire_session",
        lambda session_id: expired_calls.append(session_id) or True,
    )

    assert service.update_activity(1) is None
    assert expired_calls == [1]


def test_update_inactive_session(service, monkeypatch):
    session = {
        "id": 1,
        "status": "expired",
        "expires_at": (
            datetime.now(timezone.utc) + timedelta(minutes=20)
        ).isoformat(),
    }

    monkeypatch.setattr(
        "app.services.session_service.repository.get_session_by_id",
        lambda session_id: session,
    )

    assert service.update_activity(1) is None


def test_manual_expire_session(service, monkeypatch):
    monkeypatch.setattr(
        "app.services.session_service.repository.expire_session",
        lambda session_id: True,
    )

    assert service.expire_session(1) is True
