from datetime import UTC, datetime

from fastid.auth.models import User, UserRecoveryCode
from fastid.auth.repositories import (
    RecoveryCodeByHashSpecification,
    RecoveryCodeByUserSpecification,
    UnusedRecoveryCodeSpecification,
)
from fastid.database.uow import SQLAlchemyUOW


async def test_specification_composition_and_repository_methods(uow: SQLAlchemyUOW) -> None:
    user = User(first_name="Spec", last_name="Tester", email="spec-tester@example.com")
    await uow.users.add(user)
    await uow.flush()

    codes = [
        UserRecoveryCode(user_id=user.id, code_hash="hash-1", used_at=None),
        UserRecoveryCode(user_id=user.id, code_hash="hash-2", used_at=datetime.now(UTC)),
        UserRecoveryCode(user_id=user.id, code_hash="hash-3", used_at=None),
    ]
    await uow.user_recovery_codes.add_all(codes)
    await uow.commit()

    # get_or_none
    assert await uow.users.get_or_none(user.id) is not None

    # count + AND composition
    by_user = RecoveryCodeByUserSpecification(user.id)
    unused = UnusedRecoveryCodeSpecification()
    assert await uow.user_recovery_codes.count(by_user) == 3  # noqa: PLR2004
    assert await uow.user_recovery_codes.count(by_user & unused) == 2  # noqa: PLR2004

    # NOT composition (~unused -> used codes)
    assert await uow.user_recovery_codes.count(by_user & ~unused) == 1

    # OR composition
    by_h1_or_h2 = RecoveryCodeByHashSpecification("hash-1") | RecoveryCodeByHashSpecification("hash-2")
    assert await uow.user_recovery_codes.count(by_user & by_h1_or_h2) == 2  # noqa: PLR2004

    # exists + find_or_none
    assert await uow.user_recovery_codes.exists(by_user & RecoveryCodeByHashSpecification("hash-3")) is True
    assert await uow.user_recovery_codes.exists(by_user & RecoveryCodeByHashSpecification("missing")) is False
    found = await uow.user_recovery_codes.find_or_none(by_user & RecoveryCodeByHashSpecification("hash-1") & unused)
    assert found is not None
    assert found.code_hash == "hash-1"
    assert (
        await uow.user_recovery_codes.find_or_none(by_user & RecoveryCodeByHashSpecification("hash-2") & unused) is None
    )

    # update_many + list_all
    updated = await uow.user_recovery_codes.update_many(
        by_user & RecoveryCodeByHashSpecification("hash-1"),
        used_at=datetime.now(UTC),
    )
    assert updated == 1
    remaining = await uow.user_recovery_codes.list_all(by_user & unused)
    assert [item.code_hash for item in remaining] == ["hash-3"]

    # savepoint rollback preserves outer transaction state
    async with uow.savepoint() as sp:
        await uow.user_recovery_codes.delete_many(by_user)
        assert await uow.user_recovery_codes.count(by_user) == 0
        await sp.rollback()
    assert await uow.user_recovery_codes.count(by_user) == 3  # noqa: PLR2004

    # delete_many
    deleted = await uow.user_recovery_codes.delete_many(by_user)
    assert deleted == 3  # noqa: PLR2004
    await uow.commit()
