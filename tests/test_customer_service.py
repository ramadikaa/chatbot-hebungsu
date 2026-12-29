
import pytest

from app.services.customer_service import CustomerService


@pytest.fixture
def service():
    return CustomerService()


def test_normalize_phone_number(service):
    assert service.normalize_phone_number("081234567890") == "6281234567890"
    assert service.normalize_phone_number("+6281234567890") == "6281234567890"
    assert service.normalize_phone_number("6281234567890") == "6281234567890"


def test_normalize_phone_number_with_spaces(service):
    assert service.normalize_phone_number("+62 812-3456-7890") == "6281234567890"


def test_normalize_phone_number_invalid(service):
    with pytest.raises(ValueError):
        service.normalize_phone_number("")


def test_normalize_phone_number_non_string(service):
    with pytest.raises(ValueError):
        service.normalize_phone_number(81234567890)


def test_get_or_create_customer_new(service, monkeypatch):
    monkeypatch.setattr(
        "app.services.customer_service.repository.get_customer_by_phone",
        lambda phone: None,
    )

    monkeypatch.setattr(
        "app.services.customer_service.repository.create_customer",
        lambda phone_number, display_name=None: {
            "id": 1,
            "phone_number": phone_number,
            "display_name": display_name,
        },
    )

    customer = service.get_or_create_customer(
        "081234567890",
        "Rama",
    )

    assert customer["id"] == 1
    assert customer["phone_number"] == "6281234567890"
    assert customer["display_name"] == "Rama"


def test_get_or_create_customer_existing(service, monkeypatch):
    existing = {
        "id": 1,
        "phone_number": "6281234567890",
        "display_name": "Rama",
    }

    monkeypatch.setattr(
        "app.services.customer_service.repository.get_customer_by_phone",
        lambda phone: existing,
    )

    customer = service.get_or_create_customer(
        "081234567890"
    )

    assert customer == existing


def test_get_or_create_customer_update_name(service, monkeypatch):
    existing = {
        "id": 1,
        "phone_number": "6281234567890",
        "display_name": "Nama Lama",
    }

    updated = {
        "id": 1,
        "phone_number": "6281234567890",
        "display_name": "Nama Baru",
    }

    monkeypatch.setattr(
        "app.services.customer_service.repository.get_customer_by_phone",
        lambda phone: existing,
    )

    monkeypatch.setattr(
        "app.services.customer_service.repository.update_customer",
        lambda customer_id, display_name: updated,
    )

    customer = service.get_or_create_customer(
        "081234567890",
        "Nama Baru",
    )

    assert customer["display_name"] == "Nama Baru"


def test_get_customer(service, monkeypatch):
    expected = {
        "id": 1,
        "phone_number": "6281234567890",
        "display_name": "Rama",
    }

    monkeypatch.setattr(
        "app.services.customer_service.repository.get_customer_by_phone",
        lambda phone: expected,
    )

    customer = service.get_customer("081234567890")

    assert customer == expected


def test_update_customer_name(service, monkeypatch):
    expected = {
        "id": 1,
        "phone_number": "6281234567890",
        "display_name": "Rama Baru",
    }

    monkeypatch.setattr(
        "app.services.customer_service.repository.update_customer",
        lambda customer_id, display_name: expected,
    )

    customer = service.update_customer_name(1, "Rama Baru")

    assert customer == expected


def test_update_customer_name_empty(service):
    with pytest.raises(ValueError):
        service.update_customer_name(1, " ")
