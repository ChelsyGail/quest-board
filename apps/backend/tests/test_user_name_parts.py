"""Separate first/last names — model rules and response mapping (no DB)."""

from __future__ import annotations

from datetime import datetime
from datetime import timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from api.app_factory import setup_app
from api.user_router import _to_resource
from fastapi.testclient import TestClient
from models.users import AttendanceVisibility
from models.users import UserCreate
from models.users import UserRole
from models.users import UserUpdate
from pydantic import ValidationError
from services.user_service import UserRecord
from utilities.display_name import format_display_name

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)


def test_format_display_name_prefers_parts_without_splitting_username():
    assert format_display_name("MayaChen", None, None) == "MayaChen"
    assert format_display_name("MayaChen", "Maya", "Chen") == "Maya Chen"
    assert format_display_name("legacy", "José", None) == "José"
    assert format_display_name("legacy", None, "O'Neil") == "O'Neil"


def test_signup_requires_first_and_last_and_allows_accented_names():
    user = UserCreate(
        email="ada@aup.edu",
        name="ada_lovelace",
        first_name="Marie-Claire",
        last_name="O'Neil-Smith",
        password="a-strong-pass!",
    )
    assert user.first_name == "Marie-Claire"
    assert user.last_name == "O'Neil-Smith"
    with pytest.raises(ValidationError):
        UserCreate(
            email="ada@aup.edu",
            name="ada_lovelace",
            password="a-strong-pass!",
        )


def test_user_update_rejects_username_field_and_short_password():
    with pytest.raises(ValidationError):
        UserUpdate(name="new-username")
    with pytest.raises(ValidationError):
        UserUpdate(password="short")
    update = UserUpdate(first_name="Ada", last_name="Lovelace")
    assert update.first_name == "Ada"


def test_legacy_record_display_name_falls_back_to_username():
    record = UserRecord(
        user_id=7,
        email="legacy@aup.edu",
        name="Legacy User",
        first_name=None,
        last_name=None,
        roles=(UserRole.STUDENT,),
        attendance_visibility=AttendanceVisibility.VISIBLE,
        created_at=NOW,
        updated_at=NOW,
    )
    resource = _to_resource(record)
    assert resource.attributes.name == "Legacy User"
    assert resource.attributes.first_name is None
    assert resource.attributes.last_name is None
    assert resource.attributes.display_name == "Legacy User"


def test_create_and_me_round_trip_name_parts_through_router():
    services = MagicMock()
    record = UserRecord(
        user_id=9,
        email="ada@aup.edu",
        name="ada",
        first_name="Ada",
        last_name="Lovelace",
        roles=(UserRole.STUDENT,),
        attendance_visibility=AttendanceVisibility.VISIBLE,
        created_at=NOW,
        updated_at=NOW,
    )
    services.user_service.create_user.return_value = record
    services.auth_service.decode_access_token.return_value = SimpleNamespace(user_id=9)
    services.auth_service.user_service.get_user.return_value = SimpleNamespace(
        user_id=9, roles=(UserRole.STUDENT,)
    )
    services.user_service.get_user.return_value = record
    client = TestClient(setup_app(services))

    created = client.post(
        "/users",
        json={
            "email": "ada@aup.edu",
            "name": "ada",
            "first_name": "Ada",
            "last_name": "Lovelace",
            "password": "a-strong-pass!",
        },
    )
    assert created.status_code == 201, created.text
    attrs = created.json()["data"]["attributes"]
    assert attrs["name"] == "ada"
    assert attrs["first_name"] == "Ada"
    assert attrs["last_name"] == "Lovelace"
    assert attrs["display_name"] == "Ada Lovelace"

    me = client.get("/users/me", headers={"Authorization": "Bearer tok"})
    assert me.status_code == 200
    assert me.json()["data"]["attributes"]["display_name"] == "Ada Lovelace"

    services.user_service.update_user.return_value = UserRecord(
        user_id=9,
        email="ada@aup.edu",
        name="ada",
        first_name="Augusta",
        last_name="Lovelace",
        roles=(UserRole.STUDENT,),
        attendance_visibility=AttendanceVisibility.VISIBLE,
        created_at=NOW,
        updated_at=NOW,
    )
    patched = client.patch(
        "/users/9",
        headers={"Authorization": "Bearer tok"},
        json={"first_name": "Augusta", "last_name": "Lovelace"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["data"]["attributes"]["display_name"] == "Augusta Lovelace"
    assert patched.json()["data"]["attributes"]["name"] == "ada"
