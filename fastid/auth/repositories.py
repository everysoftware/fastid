from collections.abc import Sequence

from sqlalchemy import ColumnElement, and_, func, or_

from fastid.auth.models import (
    Permission,
    Role,
    RolePermission,
    User,
    UserPasskey,
    UserPermission,
    UserRecoveryCode,
    UserRole,
    UserTOTP,
)
from fastid.database.repository import SQLAlchemyRepository
from fastid.database.specification import ClauseSpecification
from fastid.database.utils import EntityID, parse_id


class UserRepository(SQLAlchemyRepository[User]):
    model_type = User


class UserTOTPRepository(SQLAlchemyRepository[UserTOTP]):
    model_type = UserTOTP


class UserRecoveryCodeRepository(SQLAlchemyRepository[UserRecoveryCode]):
    model_type = UserRecoveryCode


class UserPasskeyRepository(SQLAlchemyRepository[UserPasskey]):
    model_type = UserPasskey


class EmailUserSpecification(ClauseSpecification):
    def __init__(self, email: str) -> None:
        self.email = email

    def to_clause(self) -> ColumnElement[bool]:
        return and_(func.lower(User.email) == self.email.strip().lower(), User.is_active.is_(True))


class TOTPByUserSpecification(ClauseSpecification):
    def __init__(self, user_id: EntityID) -> None:
        self.user_id = parse_id(user_id)

    def to_clause(self) -> ColumnElement[bool]:
        return UserTOTP.user_id == self.user_id


class RecoveryCodeByUserSpecification(ClauseSpecification):
    def __init__(self, user_id: EntityID) -> None:
        self.user_id = parse_id(user_id)

    def to_clause(self) -> ColumnElement[bool]:
        return UserRecoveryCode.user_id == self.user_id


class RecoveryCodeByHashSpecification(ClauseSpecification):
    def __init__(self, code_hash: str) -> None:
        self.code_hash = code_hash

    def to_clause(self) -> ColumnElement[bool]:
        return UserRecoveryCode.code_hash == self.code_hash


class UnusedRecoveryCodeSpecification(ClauseSpecification):
    def to_clause(self) -> ColumnElement[bool]:
        return UserRecoveryCode.used_at.is_(None)


class PasskeyByUserSpecification(ClauseSpecification):
    def __init__(self, user_id: EntityID) -> None:
        self.user_id = parse_id(user_id)

    def to_clause(self) -> ColumnElement[bool]:
        return UserPasskey.user_id == self.user_id


class PasskeyByIDSpecification(ClauseSpecification):
    def __init__(self, passkey_id: EntityID) -> None:
        self.passkey_id = parse_id(passkey_id)

    def to_clause(self) -> ColumnElement[bool]:
        return UserPasskey.id == self.passkey_id


class PasskeyByCredentialIDSpecification(ClauseSpecification):
    def __init__(self, credential_id: str) -> None:
        self.credential_id = credential_id

    def to_clause(self) -> ColumnElement[bool]:
        return UserPasskey.credential_id == self.credential_id


class PermissionRepository(SQLAlchemyRepository[Permission]):
    model_type = Permission


class RoleRepository(SQLAlchemyRepository[Role]):
    model_type = Role


class RolePermissionRepository(SQLAlchemyRepository[RolePermission]):
    model_type = RolePermission


class UserRoleRepository(SQLAlchemyRepository[UserRole]):
    model_type = UserRole


class UserPermissionRepository(SQLAlchemyRepository[UserPermission]):
    model_type = UserPermission


class PermissionCodeSpecification(ClauseSpecification):
    def __init__(self, code: str, app_id: EntityID | None = None) -> None:
        self.code = code.strip()
        self.app_id = parse_id(app_id) if app_id is not None else None

    def to_clause(self) -> ColumnElement[bool]:
        app_clause = Permission.app_id.is_(None) if self.app_id is None else Permission.app_id == self.app_id
        return and_(Permission.code == self.code, app_clause)


class PermissionAppScopeSpecification(ClauseSpecification):
    def __init__(self, app_id: EntityID | None, *, include_global: bool = True) -> None:
        self.app_id = parse_id(app_id) if app_id is not None else None
        self.include_global = include_global

    def to_clause(self) -> ColumnElement[bool]:
        if self.app_id is None:
            return Permission.app_id.is_(None)
        if self.include_global:
            return or_(Permission.app_id.is_(None), Permission.app_id == self.app_id)
        return Permission.app_id == self.app_id


class PermissionIDsSpecification(ClauseSpecification):
    def __init__(self, ids: Sequence[EntityID]) -> None:
        self.ids = [parse_id(item) for item in ids]

    def to_clause(self) -> ColumnElement[bool]:
        return Permission.id.in_(self.ids)


class RoleSlugSpecification(ClauseSpecification):
    def __init__(self, slug: str, app_id: EntityID | None = None) -> None:
        self.slug = slug.strip()
        self.app_id = parse_id(app_id) if app_id is not None else None

    def to_clause(self) -> ColumnElement[bool]:
        app_clause = Role.app_id.is_(None) if self.app_id is None else Role.app_id == self.app_id
        return and_(Role.slug == self.slug, app_clause)


class RoleAppScopeSpecification(ClauseSpecification):
    def __init__(self, app_id: EntityID | None, *, include_global: bool = True) -> None:
        self.app_id = parse_id(app_id) if app_id is not None else None
        self.include_global = include_global

    def to_clause(self) -> ColumnElement[bool]:
        if self.app_id is None:
            return Role.app_id.is_(None)
        if self.include_global:
            return or_(Role.app_id.is_(None), Role.app_id == self.app_id)
        return Role.app_id == self.app_id


class RoleIDsSpecification(ClauseSpecification):
    def __init__(self, ids: Sequence[EntityID]) -> None:
        self.ids = [parse_id(item) for item in ids]

    def to_clause(self) -> ColumnElement[bool]:
        return Role.id.in_(self.ids)


class RolePermissionByRoleIDsSpecification(ClauseSpecification):
    def __init__(self, role_ids: Sequence[EntityID]) -> None:
        self.role_ids = [parse_id(item) for item in role_ids]

    def to_clause(self) -> ColumnElement[bool]:
        return RolePermission.role_id.in_(self.role_ids)


class RolePermissionPairSpecification(ClauseSpecification):
    def __init__(self, role_id: EntityID, permission_id: EntityID) -> None:
        self.role_id = parse_id(role_id)
        self.permission_id = parse_id(permission_id)

    def to_clause(self) -> ColumnElement[bool]:
        return and_(RolePermission.role_id == self.role_id, RolePermission.permission_id == self.permission_id)


class UserRoleByUserSpecification(ClauseSpecification):
    def __init__(self, user_id: EntityID) -> None:
        self.user_id = parse_id(user_id)

    def to_clause(self) -> ColumnElement[bool]:
        return UserRole.user_id == self.user_id


class UserRolePairSpecification(ClauseSpecification):
    def __init__(self, user_id: EntityID, role_id: EntityID) -> None:
        self.user_id = parse_id(user_id)
        self.role_id = parse_id(role_id)

    def to_clause(self) -> ColumnElement[bool]:
        return and_(UserRole.user_id == self.user_id, UserRole.role_id == self.role_id)


class UserPermissionByUserSpecification(ClauseSpecification):
    def __init__(self, user_id: EntityID) -> None:
        self.user_id = parse_id(user_id)

    def to_clause(self) -> ColumnElement[bool]:
        return UserPermission.user_id == self.user_id


class UserPermissionPairSpecification(ClauseSpecification):
    def __init__(self, user_id: EntityID, permission_id: EntityID) -> None:
        self.user_id = parse_id(user_id)
        self.permission_id = parse_id(permission_id)

    def to_clause(self) -> ColumnElement[bool]:
        return and_(UserPermission.user_id == self.user_id, UserPermission.permission_id == self.permission_id)
