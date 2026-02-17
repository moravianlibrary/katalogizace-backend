from app.schemas.user.user import UserInfo, UserPermission, UserRole

from fastapi import APIRouter, Depends, HTTPException, status
from typing import Annotated
import logging

from app.api.authz import RoleChecker
from app.api.auth_operations import get_current_user
from app.services.user_service import UserService
from app.exceptions import UserNotFoundError

logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(RoleChecker(allowed_roles=[UserRole.ADMIN]))],
)


@router.get("/user-stats")
async def get_user_stats(
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    user_service: Annotated[UserService, Depends(UserService)],
):
    """
    Retrieve user statistics. Only accessible by admin users.
    """
    user_stats = await user_service.get_user_stats()
    return user_stats


@router.get("/users")
async def list_users(
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    user_service: Annotated[UserService, Depends(UserService)],
):
    """
    List all users. Only accessible by admin users.
    """
    users = await user_service.get_all_users()
    return users


@router.patch("/users/{user_id}/role")
async def update_user_roles(
    user_id: int,
    roles: list[UserRole],
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    user_service: Annotated[UserService, Depends(UserService)],
):
    """
    Update user roles. Only accessible by admin users.
    """
    user = await user_service.get_user_by_id(user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"UserInfo with id {user_id} not found.",
        )

    await user_service.update_user_roles(user_id, roles)
    logger.info(f"User with id {user_id} role {roles} added by {current_user.email}")
    return {"result": f"User with id {user_id} role {roles} added successfully"}


@router.patch("/users/{user_id}/permissions")
async def update_user_permissions(
    user_id: int,
    permissions: list[UserPermission],
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    user_service: Annotated[UserService, Depends(UserService)],
):
    """
    Grant a permission to a user. Only accessible by admin users.
    """
    user = await user_service.get_user_by_id(user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"UserInfo with id {user_id} not found.",
        )
    await user_service.update_user_permissions(user_id, permissions)
    logger.info(
        f"Updated permissions {permissions} for user {user_id} by {current_user.email}"
    )
    return {"result": f"Updated permissions for user {user_id} successfully"}


@router.delete("/users/{user_id}", status_code=status.HTTP_200_OK)
async def delete_user(
    user_id: int,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    user_service: Annotated[UserService, Depends(UserService)],
):
    """
    Delete a user. Only accessible by admin users.
    """
    user = await user_service.get_user_by_id(user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with id {user_id} not found.",
        )

    was_deleted = await user_service.delete_user(user_id)
    if not was_deleted:
        raise UserNotFoundError(user_id)
    logger.info(f"User {user.id} deleted by {current_user.email}")
    return {"result": f"User with id {user.id} deleted successfully"}
