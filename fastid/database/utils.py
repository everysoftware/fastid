from __future__ import annotations

import datetime
from uuid import UUID

from uuid_utils import uuid7

type EntityID = UUID | str


def new_id() -> UUID:
    """Generate a new time-ordered UUIDv7 as a standard library ``uuid.UUID``."""
    return UUID(uuid7().hex)


def parse_id(value: EntityID) -> UUID:
    """Normalize a ``UUID`` or UUID string into a standard library ``uuid.UUID``."""
    if isinstance(value, UUID):
        return value
    return UUID(value)


def parse_id_or_none(value: EntityID | None) -> UUID | None:
    """Normalize a ``UUID`` or UUID string, returning ``None`` for missing or malformed values."""
    if value is None:
        return None
    try:
        return parse_id(value)
    except (TypeError, ValueError):
        return None


def uuid() -> UUID:
    """Generate a new UUIDv7 (alias for :func:`new_id`)."""
    return new_id()


def uuid_hex() -> str:
    return new_id().hex


def naive_utc() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
