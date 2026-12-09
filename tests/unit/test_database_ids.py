from uuid import UUID

import pytest

from fastid.database.utils import new_id, parse_id, parse_id_or_none

UUID_VERSION_7 = 7


def test_new_id_returns_uuid_v7() -> None:
    entity_id = new_id()
    assert isinstance(entity_id, UUID)
    assert entity_id.version == UUID_VERSION_7


def test_parse_id_accepts_uuid_and_str() -> None:
    entity_id = new_id()
    assert parse_id(entity_id) is entity_id
    assert parse_id(str(entity_id)) == entity_id


def test_parse_id_raises_on_invalid_string() -> None:
    with pytest.raises(ValueError, match="badly formed hexadecimal UUID string"):
        parse_id("invalid-uuid")


def test_parse_id_or_none() -> None:
    entity_id = new_id()
    assert parse_id_or_none(entity_id) is entity_id
    assert parse_id_or_none(str(entity_id)) == entity_id
    assert parse_id_or_none(None) is None
    assert parse_id_or_none("not-a-uuid") is None
