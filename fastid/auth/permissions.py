from collections.abc import Sequence
from typing import Annotated

from fastapi import Depends

from fastid.auth.dependencies import UserDep
from fastid.auth.exceptions import NoPermissionError
from fastid.auth.models import User
from fastid.auth.rbac_service import RBACService
from fastid.database.utils import EntityID


class Requires:
    """FastAPI dependency enforcing user flags, RBAC roles, and custom permissions."""

    def __init__(  # noqa: PLR0913 - keyword-only permission requirement options
        self,
        *,
        superuser: bool | None = None,
        email_verified: bool | None = None,
        active: bool | None = None,
        permissions: Sequence[str] | None = None,
        roles: Sequence[str] | None = None,
        match_all: bool = True,
        app_id: EntityID | None = None,
    ) -> None:
        self.superuser = superuser
        self.email_verified = email_verified
        self.active = active
        self.permissions = tuple(permissions) if permissions else ()
        self.roles = tuple(roles) if roles else ()
        self.match_all = match_all
        self.app_id = app_id

    async def __call__(
        self,
        user: UserDep,
        rbac: Annotated[RBACService, Depends()],
    ) -> User:
        if self.superuser is not None and user.is_superuser != self.superuser:
            raise NoPermissionError
        if self.email_verified is not None and user.is_verified != self.email_verified:  # pragma: nocover
            raise NoPermissionError
        if self.active is not None and user.is_active != self.active:  # pragma: nocover
            raise NoPermissionError

        if (self.permissions or self.roles) and not user.is_superuser:
            access = await rbac.get_user_access(user.id, app_id=self.app_id)
            self._check_collection(set(access.permissions), self.permissions)
            self._check_collection(set(access.roles), self.roles)
        return user

    def _check_collection(self, granted: set[str], required: tuple[str, ...]) -> None:
        if not required:
            return
        if self.match_all:
            if not set(required) <= granted:
                raise NoPermissionError
        elif not any(item in granted for item in required):
            raise NoPermissionError
