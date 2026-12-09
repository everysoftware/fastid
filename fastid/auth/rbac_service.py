from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from uuid import UUID

from fastid.apps.exceptions import AppNotFoundError
from fastid.auth.exceptions import (
    PermissionAlreadyExistsError,
    PermissionNotFoundError,
    RoleAlreadyExistsError,
    RoleNotFoundError,
    UserIDNotFoundError,
)
from fastid.auth.models import Permission, Role, RolePermission, User, UserPermission, UserRole
from fastid.auth.repositories import (
    PermissionAppScopeSpecification,
    PermissionCodeSpecification,
    PermissionIDsSpecification,
    RoleAppScopeSpecification,
    RoleIDsSpecification,
    RolePermissionByRoleIDsSpecification,
    RolePermissionPairSpecification,
    RoleSlugSpecification,
    UserPermissionByUserSpecification,
    UserPermissionPairSpecification,
    UserRoleByUserSpecification,
    UserRolePairSpecification,
)
from fastid.auth.schemas import PermissionCreate, RoleCreate, UserAccessDTO
from fastid.core.base import UseCase
from fastid.database.dependencies import UOWDep
from fastid.database.exceptions import NoResultFoundError
from fastid.database.utils import EntityID, parse_id


class RBACService(UseCase):
    """Manage RBAC roles, custom permissions, and user/role assignments with optional OAuth App scoping."""

    def __init__(self, uow: UOWDep) -> None:
        self.uow = uow

    async def create_permission(self, dto: PermissionCreate) -> Permission:
        if dto.app_id is not None:
            await self._ensure_app_exists(dto.app_id)
        if await self.uow.permissions.exists(PermissionCodeSpecification(dto.code, dto.app_id)):
            raise PermissionAlreadyExistsError
        permission = Permission(
            code=dto.code.strip(),
            name=dto.name.strip(),
            description=dto.description,
            app_id=dto.app_id,
        )
        await self.uow.permissions.add(permission)
        await self.uow.commit()
        return permission

    async def list_permissions(
        self, *, app_id: EntityID | None = None, include_global: bool = True
    ) -> list[Permission]:
        if app_id is None and include_global:
            return await self.uow.permissions.list_all()
        return await self.uow.permissions.list_all(
            PermissionAppScopeSpecification(app_id, include_global=include_global)
        )

    async def delete_permission(self, permission_id: EntityID) -> None:
        permission = await self._get_permission(permission_id)
        await self.uow.permissions.delete(permission)
        await self.uow.commit()

    async def create_role(self, dto: RoleCreate) -> Role:
        if dto.app_id is not None:
            await self._ensure_app_exists(dto.app_id)
        if await self.uow.roles.exists(RoleSlugSpecification(dto.slug, dto.app_id)):
            raise RoleAlreadyExistsError
        role = Role(
            slug=dto.slug.strip(),
            name=dto.name.strip(),
            description=dto.description,
            app_id=dto.app_id,
        )
        await self.uow.roles.add(role)
        await self.uow.commit()
        return role

    async def list_roles(self, *, app_id: EntityID | None = None, include_global: bool = True) -> list[Role]:
        if app_id is None and include_global:
            return await self.uow.roles.list_all()
        return await self.uow.roles.list_all(RoleAppScopeSpecification(app_id, include_global=include_global))

    async def delete_role(self, role_id: EntityID) -> None:
        role = await self._get_role(role_id)
        await self.uow.roles.delete(role)
        await self.uow.commit()

    async def assign_permission_to_role(self, role_id: EntityID, permission_id: EntityID) -> None:
        role = await self._get_role(role_id)
        permission = await self._get_permission(permission_id)
        if not await self.uow.role_permissions.exists(RolePermissionPairSpecification(role.id, permission.id)):
            await self.uow.role_permissions.add(RolePermission(role_id=role.id, permission_id=permission.id))
            await self.uow.commit()

    async def revoke_permission_from_role(self, role_id: EntityID, permission_id: EntityID) -> None:
        await self.uow.role_permissions.delete_many(RolePermissionPairSpecification(role_id, permission_id))
        await self.uow.commit()

    async def assign_role_to_user(self, user_id: EntityID, role_id: EntityID) -> None:
        user = await self._get_user(user_id)
        role = await self._get_role(role_id)
        if not await self.uow.user_roles.exists(UserRolePairSpecification(user.id, role.id)):
            await self.uow.user_roles.add(UserRole(user_id=user.id, role_id=role.id))
            await self.uow.commit()

    async def revoke_role_from_user(self, user_id: EntityID, role_id: EntityID) -> None:
        await self.uow.user_roles.delete_many(UserRolePairSpecification(user_id, role_id))
        await self.uow.commit()

    async def assign_permission_to_user(self, user_id: EntityID, permission_id: EntityID) -> None:
        user = await self._get_user(user_id)
        permission = await self._get_permission(permission_id)
        if not await self.uow.user_permissions.exists(UserPermissionPairSpecification(user.id, permission.id)):
            await self.uow.user_permissions.add(UserPermission(user_id=user.id, permission_id=permission.id))
            await self.uow.commit()

    async def revoke_permission_from_user(self, user_id: EntityID, permission_id: EntityID) -> None:
        await self.uow.user_permissions.delete_many(UserPermissionPairSpecification(user_id, permission_id))
        await self.uow.commit()

    async def get_user_access(
        self,
        user_id: EntityID,
        *,
        app_id: EntityID | None = None,
    ) -> UserAccessDTO:
        uid = parse_id(user_id)
        target_app_id = parse_id(app_id) if app_id is not None else None

        user_role_links = await self.uow.user_roles.list_all(UserRoleByUserSpecification(uid))
        role_ids = [link.role_id for link in user_role_links]

        roles: list[Role] = []
        if role_ids:
            role_spec = RoleIDsSpecification(role_ids) & RoleAppScopeSpecification(target_app_id, include_global=True)
            roles = await self.uow.roles.list_all(role_spec)

        permission_ids: set[UUID] = set()
        if roles:
            rp_links = await self.uow.role_permissions.list_all(
                RolePermissionByRoleIDsSpecification([r.id for r in roles])
            )
            permission_ids.update(link.permission_id for link in rp_links)

        direct_links = await self.uow.user_permissions.list_all(UserPermissionByUserSpecification(uid))
        permission_ids.update(link.permission_id for link in direct_links)

        permissions: list[Permission] = []
        if permission_ids:
            perm_spec = PermissionIDsSpecification(list(permission_ids)) & PermissionAppScopeSpecification(
                target_app_id, include_global=True
            )
            permissions = await self.uow.permissions.list_all(perm_spec)

        return UserAccessDTO(
            user_id=uid,
            roles=sorted({role.slug for role in roles}),
            permissions=sorted({perm.code for perm in permissions}),
        )

    async def _ensure_app_exists(self, app_id: EntityID) -> None:
        if await self.uow.apps.get_or_none(app_id) is None:
            raise AppNotFoundError

    async def _get_permission(self, permission_id: EntityID) -> Permission:
        try:
            return await self.uow.permissions.get(permission_id)
        except NoResultFoundError as e:
            raise PermissionNotFoundError from e

    async def _get_role(self, role_id: EntityID) -> Role:
        try:
            return await self.uow.roles.get(role_id)
        except NoResultFoundError as e:
            raise RoleNotFoundError from e

    async def _get_user(self, user_id: EntityID) -> User:
        try:
            return await self.uow.users.get(user_id)
        except NoResultFoundError as e:
            raise UserIDNotFoundError from e
