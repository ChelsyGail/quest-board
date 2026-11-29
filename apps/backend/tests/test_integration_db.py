"""End-to-end checks of the real app against a MySQL database with every schema file applied.

Opt-in: set QUESTBOARD_INTEGRATION=1 plus the usual MYSQL_* and JWT_* variables. Each run
adds its own users and items under a unique category and never deletes anything, so it is
safe on a shared development database.
"""

import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

pytestmark = pytest.mark.skipif(
    os.environ.get("QUESTBOARD_INTEGRATION") != "1",
    reason="set QUESTBOARD_INTEGRATION=1 to run against a real database",
)

PASSWORD = "integration-password-1"


@pytest.fixture(scope="module")
def world():
    from api.app_factory import setup_app
    from utilities.services import setup_services

    services = setup_services()
    client = TestClient(setup_app(services))
    run = uuid.uuid4().hex[:8]

    def account(label: str, organizer: bool = False) -> dict:
        email = f"it-{run}-{label}@example.com"
        created = client.post(
            "/users",
            json={
                "name": f"IT {label}",
                "first_name": "Integration",
                "last_name": label.title(),
                "email": email,
                "password": PASSWORD,
            },
        )
        assert created.status_code == 201, created.text
        if organizer:
            with services.user_service.engine.begin() as connection:
                connection.execute(
                    text(
                        "UPDATE users SET roles = 'student,organizer' WHERE email = :email"
                    ),
                    {"email": email},
                )
        login = client.post("/auth/login", json={"email": email, "password": PASSWORD})
        token = login.json()["data"]["attributes"]["access_token"]
        return {"Authorization": f"Bearer {token}"}

    return {
        "client": client,
        "services": services,
        "category": f"it-{run}",
        "organizer": account("organizer", organizer=True),
        "other_organizer": account("other", organizer=True),
        "student": account("student"),
        "student_b": account("student-b"),
        "run": run,
    }


def quest_body(category: str, title: str, starts_at: str, ends_at: str) -> dict:
    return {
        "title": title,
        "description": "Integration check",
        "location": "Combes field",
        "starts_at": starts_at,
        "ends_at": ends_at,
        "time_zone": "Europe/Paris",
        "category": category,
        "proof_instructions": "A photo",
        "point_value": 10,
    }


def create_published(world, title: str, starts_at: str, ends_at: str) -> str:
    client = world["client"]
    created = client.post(
        "/quests",
        json=quest_body(world["category"], title, starts_at, ends_at),
        headers=world["organizer"],
    )
    assert created.status_code == 201, created.text
    item_id = created.json()["data"]["id"]
    published = client.post(f"/items/{item_id}/publish", headers=world["organizer"])
    assert published.status_code == 200, published.text
    return item_id


def test_draft_publish_join_flow(world):
    client = world["client"]
    created = client.post(
        "/quests",
        json=quest_body(
            world["category"],
            "Flow quest",
            "2028-05-02T10:00:00+02:00",
            "2028-05-02T12:00:00+02:00",
        ),
        headers=world["organizer"],
    )
    assert created.status_code == 201
    item = created.json()["data"]
    assert item["attributes"]["status"] == "draft"
    item_id = item["id"]

    mine = client.get("/items/me", headers=world["organizer"]).json()["data"]
    assert item_id in [entry["id"] for entry in mine]

    # Drafts are invisible to students and cannot be joined.
    assert client.get(f"/items/{item_id}", headers=world["student"]).status_code == 404
    assert (
        client.post(f"/items/{item_id}/join", headers=world["student"]).status_code
        == 404
    )

    # Another organizer can neither publish nor edit it.
    other_publish = client.post(
        f"/items/{item_id}/publish", headers=world["other_organizer"]
    )
    other_edit = client.patch(
        f"/items/{item_id}",
        json={"title": "Hijacked"},
        headers=world["other_organizer"],
    )
    assert other_publish.status_code == other_edit.status_code == 403
    assert other_publish.json()["errors"][0]["code"] == "item_not_owned"

    published = client.post(f"/items/{item_id}/publish", headers=world["organizer"])
    assert published.status_code == 200
    assert published.json()["data"]["attributes"]["status"] == "published"
    again = client.post(f"/items/{item_id}/publish", headers=world["organizer"])
    assert again.status_code == 409
    assert again.json()["errors"][0]["code"] == "item_already_published"

    detail = client.get(f"/items/{item_id}", headers=world["student"])
    assert detail.status_code == 200
    assert detail.json()["data"]["attributes"]["title"] == "Flow quest"

    joined = client.post(f"/items/{item_id}/join", headers=world["student"])
    assert joined.status_code == 201
    assert joined.json()["data"]["attributes"]["item_id"] == item_id
    duplicate = client.post(f"/items/{item_id}/join", headers=world["student"])
    assert duplicate.status_code == 409
    assert duplicate.json()["errors"][0]["code"] == "already_joined"

    participations = client.get("/me/participations", headers=world["student"]).json()
    entry = next(e for e in participations["data"] if e["id"] == item_id)
    assert entry["attributes"]["participation"]["status"] == "joined"

    participants = client.get(
        f"/items/{item_id}/participants", headers=world["organizer"]
    )
    assert participants.json()["meta"]["count"] == 1
    assert (
        client.get(
            f"/items/{item_id}/participants", headers=world["other_organizer"]
        ).status_code
        == 403
    )


def test_pages_cover_every_matching_item_once(world):
    client = world["client"]
    expected = [
        create_published(
            world,
            f"Paged quest {number:02d}",
            f"2028-06-{number:02d}T09:00:00Z",
            f"2028-06-{number:02d}T10:00:00Z",
        )
        for number in range(1, 26)
    ]

    seen = []
    for page in (1, 2, 3):
        body = client.get(
            "/items",
            params={
                "category": world["category"],
                "q": "Paged",
                "page": page,
                "page_size": 10,
            },
            headers=world["student"],
        ).json()
        assert body["meta"]["page"]["total_items"] == 25
        assert body["meta"]["page"]["total_pages"] == 3
        seen += [entry["id"] for entry in body["data"]]

    assert seen == expected

    keyword = client.get(
        "/items",
        params={"category": world["category"], "q": "quest 2"},
        headers=world["student"],
    ).json()
    assert keyword["meta"]["page"]["total_items"] == 6  # 20 to 25


def test_local_day_window_across_daylight_saving_change(world):
    client = world["client"]
    # Paris clocks go forward on 26 March 2028, so that day starts at +01:00 and ends at +02:00.
    early = create_published(
        world, "DST early", "2028-03-26T00:30:00+01:00", "2028-03-26T01:30:00+01:00"
    )
    late = create_published(
        world, "DST late", "2028-03-26T23:30:00+02:00", "2028-03-27T00:30:00+02:00"
    )
    next_day = create_published(
        world, "DST next day", "2028-03-27T00:30:00+02:00", "2028-03-27T01:30:00+02:00"
    )
    day_before = create_published(
        world,
        "DST day before",
        "2028-03-25T22:00:00+01:00",
        "2028-03-25T23:00:00+01:00",
    )

    body = client.get(
        "/items",
        params={
            "category": world["category"],
            "q": "DST",
            "window_start": "2028-03-26T00:00:00+01:00",
            "window_end": "2028-03-26T23:59:59.999+02:00",
        },
        headers=world["student"],
    ).json()
    ids = [entry["id"] for entry in body["data"]]

    assert ids == [early, late]
    assert next_day not in ids and day_before not in ids


def create_published_event(world, title: str, starts_at: str, ends_at: str) -> str:
    client = world["client"]
    body = {
        "title": title,
        "description": "Integration event",
        "location": "Grand salon",
        "starts_at": starts_at,
        "ends_at": ends_at,
        "time_zone": "Europe/Paris",
        "category": world["category"],
    }
    created = client.post("/events", json=body, headers=world["organizer"])
    assert created.status_code == 201, created.text
    item_id = created.json()["data"]["id"]
    published = client.post(f"/items/{item_id}/publish", headers=world["organizer"])
    assert published.status_code == 200, published.text
    return item_id


def _user_id_from_auth(services, headers: dict) -> int:
    token = headers["Authorization"].removeprefix("Bearer ")
    return services.auth_service.decode_access_token(token).user_id


def _count(services, sql: str, **params) -> int:
    with services.participation_service.engine.connect() as connection:
        return connection.execute(text(sql), params).scalar_one()


def _set_participation_status(
    services, user_id: int, item_id: int, status_value: str
) -> None:
    with services.participation_service.engine.begin() as connection:
        updated = connection.execute(
            text("""
                UPDATE participations
                SET status = :status
                WHERE user_id = :user_id AND item_id = :item_id
                """),
            {"status": status_value, "user_id": user_id, "item_id": int(item_id)},
        ).rowcount
        assert updated == 1


def test_leave_item_removes_membership_but_keeps_nonempty_group(world):
    client = world["client"]
    services = world["services"]
    item_id = create_published(
        world,
        "Leave nonempty group",
        "2028-07-01T10:00:00+02:00",
        "2028-07-01T12:00:00+02:00",
    )
    assert (
        client.post(f"/items/{item_id}/join", headers=world["student"]).status_code
        == 201
    )
    assert (
        client.post(f"/items/{item_id}/join", headers=world["student_b"]).status_code
        == 201
    )
    assert (
        client.put(f"/items/{item_id}/saved", headers=world["student"]).status_code
        == 204
    )

    created = client.post(
        f"/items/{item_id}/groups",
        json={"name": f"pair-{world['run']}"},
        headers=world["student"],
    )
    assert created.status_code == 201, created.text
    group_id = created.json()["data"]["id"]
    assert (
        client.post(
            f"/groups/{group_id}/members", headers=world["student_b"]
        ).status_code
        == 204
    )

    left = client.delete(f"/items/{item_id}/join", headers=world["student"])
    assert left.status_code == 204, left.text

    assert (
        _count(
            services,
            "SELECT COUNT(*) FROM participations WHERE user_id = :user_id AND item_id = :item_id",
            user_id=_user_id_from_auth(services, world["student"]),
            item_id=int(item_id),
        )
        == 0
    )
    assert (
        _count(
            services,
            "SELECT COUNT(*) FROM group_members WHERE user_id = :user_id AND item_id = :item_id",
            user_id=_user_id_from_auth(services, world["student"]),
            item_id=int(item_id),
        )
        == 0
    )
    assert (
        _count(
            services,
            "SELECT COUNT(*) FROM quest_groups WHERE group_id = :group_id",
            group_id=int(group_id),
        )
        == 1
    )
    assert (
        _count(
            services,
            "SELECT COUNT(*) FROM group_members WHERE group_id = :group_id AND user_id = :user_id",
            group_id=int(group_id),
            user_id=_user_id_from_auth(services, world["student_b"]),
        )
        == 1
    )
    assert (
        _count(
            services,
            "SELECT COUNT(*) FROM saved_events WHERE user_id = :user_id AND item_id = :item_id",
            user_id=_user_id_from_auth(services, world["student"]),
            item_id=int(item_id),
        )
        == 1
    )
    assert (
        _count(
            services,
            "SELECT COUNT(*) FROM participations WHERE user_id = :user_id AND item_id = :item_id",
            user_id=_user_id_from_auth(services, world["student_b"]),
            item_id=int(item_id),
        )
        == 1
    )


def test_leave_item_closes_group_when_last_member(world):
    client = world["client"]
    services = world["services"]
    item_id = create_published(
        world,
        "Leave last member",
        "2028-07-02T10:00:00+02:00",
        "2028-07-02T12:00:00+02:00",
    )
    assert (
        client.post(f"/items/{item_id}/join", headers=world["student"]).status_code
        == 201
    )
    created = client.post(
        f"/items/{item_id}/groups",
        json={"name": f"solo-{world['run']}"},
        headers=world["student"],
    )
    assert created.status_code == 201, created.text
    group_id = int(created.json()["data"]["id"])

    assert (
        client.delete(f"/items/{item_id}/join", headers=world["student"]).status_code
        == 204
    )
    assert (
        _count(
            services,
            "SELECT COUNT(*) FROM quest_groups WHERE group_id = :group_id",
            group_id=group_id,
        )
        == 0
    )
    assert (
        _count(
            services,
            "SELECT COUNT(*) FROM group_members WHERE group_id = :group_id",
            group_id=group_id,
        )
        == 0
    )


def test_leave_item_without_group_and_leave_event(world):
    client = world["client"]
    services = world["services"]
    quest_id = create_published(
        world,
        "Leave without group",
        "2028-07-03T10:00:00+02:00",
        "2028-07-03T12:00:00+02:00",
    )
    event_id = create_published_event(
        world,
        "Leave event RSVP",
        "2028-07-03T18:00:00+02:00",
        "2028-07-03T20:00:00+02:00",
    )
    student_id = _user_id_from_auth(services, world["student"])

    assert (
        client.post(f"/items/{quest_id}/join", headers=world["student"]).status_code
        == 201
    )
    assert (
        client.post(f"/items/{event_id}/join", headers=world["student"]).status_code
        == 201
    )

    assert (
        client.delete(f"/items/{quest_id}/join", headers=world["student"]).status_code
        == 204
    )
    assert (
        client.delete(f"/items/{event_id}/join", headers=world["student"]).status_code
        == 204
    )

    assert (
        _count(
            services,
            "SELECT COUNT(*) FROM participations WHERE user_id = :user_id AND item_id = :item_id",
            user_id=student_id,
            item_id=int(quest_id),
        )
        == 0
    )
    assert (
        _count(
            services,
            "SELECT COUNT(*) FROM participations WHERE user_id = :user_id AND item_id = :item_id",
            user_id=student_id,
            item_id=int(event_id),
        )
        == 0
    )
    assert (
        _count(
            services,
            "SELECT COUNT(*) FROM group_members WHERE user_id = :user_id AND item_id = :item_id",
            user_id=student_id,
            item_id=int(quest_id),
        )
        == 0
    )


def test_refused_leave_preserves_participation_membership_and_saved(world):
    client = world["client"]
    services = world["services"]
    item_id = create_published(
        world,
        "Refused leave",
        "2028-07-04T10:00:00+02:00",
        "2028-07-04T12:00:00+02:00",
    )
    student_id = _user_id_from_auth(services, world["student"])
    assert (
        client.post(f"/items/{item_id}/join", headers=world["student"]).status_code
        == 201
    )
    assert (
        client.put(f"/items/{item_id}/saved", headers=world["student"]).status_code
        == 204
    )
    created = client.post(
        f"/items/{item_id}/groups",
        json={"name": f"locked-{world['run']}"},
        headers=world["student"],
    )
    assert created.status_code == 201, created.text
    group_id = int(created.json()["data"]["id"])
    _set_participation_status(services, student_id, item_id, "pending")

    refused = client.delete(f"/items/{item_id}/join", headers=world["student"])
    assert refused.status_code == 409, refused.text
    assert refused.json()["errors"][0]["code"] == "proof_already_submitted"

    assert (
        _count(
            services,
            "SELECT COUNT(*) FROM participations WHERE user_id = :user_id AND item_id = :item_id AND status = 'pending'",
            user_id=student_id,
            item_id=int(item_id),
        )
        == 1
    )
    assert (
        _count(
            services,
            "SELECT COUNT(*) FROM group_members WHERE group_id = :group_id AND user_id = :user_id",
            group_id=group_id,
            user_id=student_id,
        )
        == 1
    )
    assert (
        _count(
            services,
            "SELECT COUNT(*) FROM quest_groups WHERE group_id = :group_id",
            group_id=group_id,
        )
        == 1
    )
    assert (
        _count(
            services,
            "SELECT COUNT(*) FROM saved_events WHERE user_id = :user_id AND item_id = :item_id",
            user_id=student_id,
            item_id=int(item_id),
        )
        == 1
    )


def test_leave_item_rolls_back_membership_when_participation_delete_fails(
    world, monkeypatch
):
    client = world["client"]
    services = world["services"]
    item_id = create_published(
        world,
        "Leave rollback",
        "2028-07-05T10:00:00+02:00",
        "2028-07-05T12:00:00+02:00",
    )
    student_id = _user_id_from_auth(services, world["student"])
    assert (
        client.post(f"/items/{item_id}/join", headers=world["student"]).status_code
        == 201
    )
    created = client.post(
        f"/items/{item_id}/groups",
        json={"name": f"rollback-{world['run']}"},
        headers=world["student"],
    )
    assert created.status_code == 201, created.text
    group_id = int(created.json()["data"]["id"])

    service = services.participation_service
    original_begin = service.engine.begin

    class FailingConnection:
        def __init__(self, connection):
            self._connection = connection

        def execute(self, statement, *args, **kwargs):
            sql = str(statement)
            if "DELETE FROM participations" in sql:
                raise RuntimeError("forced participation delete failure")
            return self._connection.execute(statement, *args, **kwargs)

        def __getattr__(self, name):
            return getattr(self._connection, name)

    class FailingBegin:
        def __enter__(self):
            self._cm = original_begin()
            self._connection = FailingConnection(self._cm.__enter__())
            return self._connection

        def __exit__(self, exc_type, exc, tb):
            return self._cm.__exit__(exc_type, exc, tb)

    monkeypatch.setattr(service.engine, "begin", lambda: FailingBegin())

    with pytest.raises(RuntimeError, match="forced participation delete failure"):
        service.leave_item(student_id, int(item_id))

    assert (
        _count(
            services,
            "SELECT COUNT(*) FROM participations WHERE user_id = :user_id AND item_id = :item_id",
            user_id=student_id,
            item_id=int(item_id),
        )
        == 1
    )
    assert (
        _count(
            services,
            "SELECT COUNT(*) FROM group_members WHERE group_id = :group_id AND user_id = :user_id",
            group_id=group_id,
            user_id=student_id,
        )
        == 1
    )
    assert (
        _count(
            services,
            "SELECT COUNT(*) FROM quest_groups WHERE group_id = :group_id",
            group_id=group_id,
        )
        == 1
    )


def test_concurrent_leave_item_membership_changes(world):
    """Two members leaving the same group via leave_item must not leave orphans."""
    import threading

    client = world["client"]
    services = world["services"]
    item_id = create_published(
        world,
        "Concurrent leave",
        "2028-07-06T10:00:00+02:00",
        "2028-07-06T12:00:00+02:00",
    )
    assert (
        client.post(f"/items/{item_id}/join", headers=world["student"]).status_code
        == 201
    )
    assert (
        client.post(f"/items/{item_id}/join", headers=world["student_b"]).status_code
        == 201
    )
    created = client.post(
        f"/items/{item_id}/groups",
        json={"name": f"race-{world['run']}"},
        headers=world["student"],
    )
    assert created.status_code == 201, created.text
    group_id = int(created.json()["data"]["id"])
    assert (
        client.post(
            f"/groups/{group_id}/members", headers=world["student_b"]
        ).status_code
        == 204
    )

    barrier = threading.Barrier(2)
    results: list[int] = []
    errors: list[BaseException] = []

    def leave(headers: dict) -> None:
        try:
            barrier.wait(timeout=5)
            response = client.delete(f"/items/{item_id}/join", headers=headers)
            results.append(response.status_code)
        except BaseException as error:  # noqa: BLE001 - collect for the main thread
            errors.append(error)

    threads = [
        threading.Thread(target=leave, args=(world["student"],)),
        threading.Thread(target=leave, args=(world["student_b"],)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert errors == []
    assert results == [204, 204]
    assert (
        _count(
            services,
            "SELECT COUNT(*) FROM group_members WHERE group_id = :group_id",
            group_id=group_id,
        )
        == 0
    )
    assert (
        _count(
            services,
            "SELECT COUNT(*) FROM quest_groups WHERE group_id = :group_id",
            group_id=group_id,
        )
        == 0
    )
    assert (
        _count(
            services,
            "SELECT COUNT(*) FROM participations WHERE item_id = :item_id",
            item_id=int(item_id),
        )
        == 0
    )


PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def test_proof_upload_submit_list_and_conflict(world):
    client = world["client"]
    services = world["services"]
    item_id = create_published(
        world,
        "Proof submit",
        "2028-08-01T10:00:00+02:00",
        "2028-08-01T12:00:00+02:00",
    )
    joined = client.post(f"/items/{item_id}/join", headers=world["student"])
    assert joined.status_code == 201, joined.text
    participation_id = joined.json()["data"]["id"]

    upload = client.post(
        "/uploads",
        content=PNG_BYTES,
        headers={**world["student"], "Content-Type": "image/png"},
    )
    assert upload.status_code == 201, upload.text
    media_id = int(upload.json()["data"]["id"])

    submitted = client.post(
        f"/participations/{participation_id}/submissions",
        json={"text": "Bag filled.", "media_ids": [media_id]},
        headers=world["student"],
    )
    assert submitted.status_code == 201, submitted.text
    body = submitted.json()["data"]
    assert body["attributes"]["status"] == "pending"
    assert body["attributes"]["attempt_number"] == 1
    assert len(body["attributes"]["media"]) == 1

    student_id = _user_id_from_auth(services, world["student"])
    assert (
        _count(
            services,
            "SELECT COUNT(*) FROM participations WHERE participation_id = :pid "
            "AND status = 'pending' AND current_submission_id IS NOT NULL",
            pid=int(participation_id),
        )
        == 1
    )
    assert student_id > 0

    history = client.get(
        f"/participations/{participation_id}/submissions",
        headers=world["student"],
    )
    assert history.status_code == 200, history.text
    assert history.json()["meta"]["count"] == 1

    other = client.get(
        f"/participations/{participation_id}/submissions",
        headers=world["student_b"],
    )
    assert other.status_code == 403
    assert other.json()["errors"][0]["code"] == "participation_not_owned"

    conflict = client.post(
        f"/participations/{participation_id}/submissions",
        json={"text": "Second try"},
        headers=world["student"],
    )
    assert conflict.status_code == 409, conflict.text
    assert conflict.json()["errors"][0]["code"] == "attempt_pending"

    refused_leave = client.delete(f"/items/{item_id}/join", headers=world["student"])
    assert refused_leave.status_code == 409
    assert refused_leave.json()["errors"][0]["code"] == "proof_already_submitted"


def test_proof_rejects_unsupported_type_and_text_only_ok(world):
    client = world["client"]
    item_id = create_published(
        world,
        "Proof text only",
        "2028-08-02T10:00:00+02:00",
        "2028-08-02T12:00:00+02:00",
    )
    joined = client.post(f"/items/{item_id}/join", headers=world["student"])
    participation_id = joined.json()["data"]["id"]

    bad = client.post(
        "/uploads",
        content=b"GIF89a" + b"\x00" * 20,
        headers={**world["student"], "Content-Type": "image/gif"},
    )
    assert bad.status_code == 422
    assert bad.json()["errors"][0]["code"] == "unsupported_media_type"

    text_only = client.post(
        f"/participations/{participation_id}/submissions",
        json={"text": "Completed without a photo."},
        headers=world["student"],
    )
    assert text_only.status_code == 201, text_only.text
    assert text_only.json()["data"]["attributes"]["media"] == []


def test_discussions_grove_and_quest_space_acl(world):
    """MySQL-backed Grove persistence + quest active/submitted spoiler ACL."""
    client = world["client"]
    run = world["run"]
    marker = f"Grove IT {run}"

    unauth = client.get("/discussions/grove/threads")
    assert unauth.status_code == 401

    created = client.post(
        "/discussions/grove/threads",
        headers=world["student"],
        json={
            "title": marker,
            "category": "campus-life",
            "body": f"Hello from student A ({run})",
        },
    )
    assert created.status_code == 201, created.text
    thread_id = created.json()["data"]["id"]
    assert created.json()["data"]["attributes"]["author"]["id"]

    listed_b = client.get(
        "/discussions/grove/threads",
        headers=world["student_b"],
        params={"q": marker, "page[size]": 50},
    )
    assert listed_b.status_code == 200, listed_b.text
    ids = [row["id"] for row in listed_b.json()["data"]]
    assert thread_id in ids

    reply = client.post(
        f"/discussions/threads/{thread_id}/replies",
        headers=world["student_b"],
        json={"body": f"Reply from B ({run})"},
    )
    assert reply.status_code == 201, reply.text

    detail = client.get(f"/discussions/threads/{thread_id}", headers=world["student"])
    assert detail.status_code == 200
    bodies = [row["attributes"]["body"] for row in detail.json()["meta"]["replies"]]
    assert f"Reply from B ({run})" in bodies

    whitespace = client.post(
        "/discussions/grove/threads",
        headers=world["student"],
        json={"title": "Valid title here", "category": "general", "body": "   "},
    )
    assert whitespace.status_code == 422

    item_id = create_published(
        world,
        f"Discussion ACL {run}",
        "2028-09-01T10:00:00+02:00",
        "2028-09-01T12:00:00+02:00",
    )
    other_item = create_published(
        world,
        f"Other quest {run}",
        "2028-09-02T10:00:00+02:00",
        "2028-09-02T12:00:00+02:00",
    )

    # Non-member cannot read/post either space.
    denied = client.get(
        f"/discussions/quests/{item_id}/spaces/active/threads",
        headers=world["student"],
    )
    assert denied.status_code == 403
    assert denied.json()["errors"][0]["code"] == "not_a_member"

    joined = client.post(f"/items/{item_id}/join", headers=world["student"])
    assert joined.status_code == 201, joined.text
    participation_id = joined.json()["data"]["id"]

    # Joined group peer has independent access (student_b not joined yet).
    peer_denied = client.get(
        f"/discussions/quests/{item_id}/spaces/active/threads",
        headers=world["student_b"],
    )
    assert peer_denied.status_code == 403

    active_thread = client.post(
        f"/discussions/quests/{item_id}/spaces/active/threads",
        headers=world["student"],
        json={
            "title": f"Active tip {run}",
            "category": "tips",
            "body": "Pre-proof coordination",
        },
    )
    assert active_thread.status_code == 201, active_thread.text
    active_id = active_thread.json()["data"]["id"]

    submitted_before = client.get(
        f"/discussions/quests/{item_id}/spaces/submitted/threads",
        headers=world["student"],
    )
    assert submitted_before.status_code == 403
    assert submitted_before.json()["errors"][0]["code"] == "scope_access_denied"

    proof = client.post(
        f"/participations/{participation_id}/submissions",
        headers=world["student"],
        json={"text": f"Proof for discussion ACL {run}"},
    )
    assert proof.status_code == 201, proof.text

    # Confirmed proof flips spaces; direct active list/detail/reply denied.
    active_after = client.get(
        f"/discussions/quests/{item_id}/spaces/active/threads",
        headers=world["student"],
    )
    assert active_after.status_code == 403
    assert active_after.json()["errors"][0]["code"] == "scope_access_denied"

    active_detail = client.get(
        f"/discussions/threads/{active_id}", headers=world["student"]
    )
    assert active_detail.status_code == 403

    active_reply = client.post(
        f"/discussions/threads/{active_id}/replies",
        headers=world["student"],
        json={"body": "Should not post"},
    )
    assert active_reply.status_code == 403

    submitted_ok = client.post(
        f"/discussions/quests/{item_id}/spaces/submitted/threads",
        headers=world["student"],
        json={
            "title": f"Submitted note {run}",
            "category": "general",
            "body": "Spoilers ok after proof",
        },
    )
    assert submitted_ok.status_code == 201, submitted_ok.text
    submitted_id = submitted_ok.json()["data"]["id"]

    # Other quest member cannot use this thread id.
    client.post(f"/items/{other_item}/join", headers=world["student_b"])
    cross = client.get(
        f"/discussions/threads/{submitted_id}", headers=world["student_b"]
    )
    assert cross.status_code == 403

    # Reject keeps submitted; does not reopen active.
    services = world["services"]
    with services.user_service.engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE participations SET status = 'rejected' "
                "WHERE participation_id = :pid"
            ),
            {"pid": int(participation_id)},
        )

    still_submitted = client.get(
        f"/discussions/quests/{item_id}/spaces/submitted/threads",
        headers=world["student"],
    )
    assert still_submitted.status_code == 200
    still_active = client.get(
        f"/discussions/quests/{item_id}/spaces/active/threads",
        headers=world["student"],
    )
    assert still_active.status_code == 403
    assert still_active.json()["errors"][0]["code"] == "scope_access_denied"
