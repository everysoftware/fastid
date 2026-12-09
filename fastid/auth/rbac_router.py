from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status

from fastid.auth.dependencies import RBACDep
from fastid.auth.permissions import Requires
from fastid.auth.schemas import PermissionCreate, PermissionDTO, RoleCreate, RoleDTO, UserAccessDTO

router = APIRouter(
    prefix="/rbac",
    tags=["RBAC"],
    dependencies=[Depends(Requires(superuser=True))],
)


@router.post("/permissions", response_model=PermissionDTO, status_code=status.HTTP_201_CREATED)
async def create_permission(dto: PermissionCreate, rbac: RBACDep) -> PermissionDTO:
    return PermissionDTO.model_validate(await rbac.create_permission(dto))


@router.get("/permissions", response_model=list[PermissionDTO], status_code=status.HTTP_200_OK)
async def list_permissions(
    rbac: RBACDep,
    app_id: UUID | None = None,
    include_global: bool = True,  # noqa: FBT001, FBT002
) -> list[PermissionDTO]:
    items = await rbac.list_permissions(app_id=app_id, include_global=include_global)
    return [PermissionDTO.model_validate(item) for item in items]


@router.delete("/permissions/{permission_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_permission(permission_id: UUID, rbac: RBACDep) -> Response:
    await rbac.delete_permission(permission_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/roles", response_model=RoleDTO, status_code=status.HTTP_201_CREATED)
async def create_role(dto: RoleCreate, rbac: RBACDep) -> RoleDTO:
    return RoleDTO.model_validate(await rbac.create_role(dto))


@router.get("/roles", response_model=list[RoleDTO], status_code=status.HTTP_200_OK)
async def list_roles(
    rbac: RBACDep,
    app_id: UUID | None = None,
    include_global: bool = True,  # noqa: FBT001, FBT002
) -> list[RoleDTO]:
    items = await rbac.list_roles(app_id=app_id, include_global=include_global)
    return [RoleDTO.model_validate(item) for item in items]


@router.delete("/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_role(role_id: UUID, rbac: RBACDep) -> Response:
    await rbac.delete_role(role_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/roles/{role_id}/permissions/{permission_id}", status_code=status.HTTP_204_NO_CONTENT)
async def assign_permission_to_role(role_id: UUID, permission_id: UUID, rbac: RBACDep) -> Response:
    await rbac.assign_permission_to_role(role_id, permission_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/roles/{role_id}/permissions/{permission_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_permission_from_role(role_id: UUID, permission_id: UUID, rbac: RBACDep) -> Response:
    await rbac.revoke_permission_from_role(role_id, permission_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/users/{user_id}/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
async def assign_role_to_user(user_id: UUID, role_id: UUID, rbac: RBACDep) -> Response:
    await rbac.assign_role_to_user(user_id, role_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/users/{user_id}/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_role_from_user(user_id: UUID, role_id: UUID, rbac: RBACDep) -> Response:
    await rbac.revoke_role_from_user(user_id, role_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/users/{user_id}/permissions/{permission_id}", status_code=status.HTTP_204_NO_CONTENT)
async def assign_permission_to_user(user_id: UUID, permission_id: UUID, rbac: RBACDep) -> Response:
    await rbac.assign_permission_to_user(user_id, permission_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/users/{user_id}/permissions/{permission_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_permission_from_user(user_id: UUID, permission_id: UUID, rbac: RBACDep) -> Response:
    await rbac.revoke_permission_from_user(user_id, permission_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/users/{user_id}/access", response_model=UserAccessDTO, status_code=status.HTTP_200_OK)
async def get_user_access(
    user_id: UUID,
    rbac: RBACDep,
    app_id: Annotated[UUID | None, None] = None,
) -> UserAccessDTO:
    return await rbac.get_user_access(user_id, app_id=app_id)
