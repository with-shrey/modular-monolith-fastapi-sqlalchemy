"""Unit tests for User aggregate (pure domain, no I/O)."""

from app.modules.users.domain.model import User


def test_register_creates_user() -> None:
    user = User.register("a@b.com", "pass123", "Alice")
    assert user.email == "a@b.com"
    assert user.display_name == "Alice"
    assert user.is_active is True


def test_register_raises_registered_event() -> None:
    user = User.register("a@b.com", "pass123", "Alice")
    events = user.pop_events()
    assert len(events) == 1
    assert events[0].event_type == "user.registered"


def test_register_hashes_password() -> None:
    user = User.register("a@b.com", "secret", "Alice")
    assert user.hashed_password != "secret"
    assert user.hashed_password.startswith("$2b$")


def test_change_email_raises_event() -> None:
    user = User.register("old@b.com", "pass", "Alice")
    user.pop_events()  # clear registration event
    user.change_email("new@b.com")
    events = user.pop_events()
    assert len(events) == 1
    assert events[0].event_type == "user.email_changed"
    assert events[0].payload["new_email"] == "new@b.com"


def test_change_email_updates_field() -> None:
    user = User.register("old@b.com", "pass", "Alice")
    user.change_email("new@b.com")
    assert user.email == "new@b.com"


def test_user_id_is_uuid_v7() -> None:
    from uuid import UUID

    user = User.register("a@b.com", "pass", "Alice")
    assert isinstance(user.id, UUID)
    assert (user.id.int >> 76) & 0xF == 7


def test_pop_events_clears() -> None:
    user = User.register("a@b.com", "pass", "Alice")
    user.pop_events()
    assert user.pop_events() == []
