from app.schemas.user.user import UserInfo, UserUpdate

from fastapi import APIRouter, Depends, status, Request
from fastapi import HTTPException
from typing import Annotated
import logging

from app.api.authz import require_role
from app.api.auth_operations import get_current_user
from app.services.user_service import UserService
from app.exceptions import UserNotFoundError
from app.api.limiter import limiter
from app.domain.enums.user import UserRole

logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_role(required_role=UserRole.ADMIN))],
)


@router.get("/user-stats")
@limiter.limit("1000/minute")
async def get_user_stats(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    user_service: Annotated[UserService, Depends(UserService)],
):
    """
    Retrieve user statistics. Only accessible by admin users.
    """
    user_stats = await user_service.get_user_stats()
    return user_stats


@router.get("/users")
@limiter.limit("1000/minute")
async def list_users(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    user_service: Annotated[UserService, Depends(UserService)],
):
    """
    List all users. Only accessible by admin users.
    """
    users = await user_service.get_all_users()
    return users


@router.patch("/users/{user_id}")
@limiter.limit("100/minute")
async def update_user(
    request: Request,
    user_id: int,
    user_update: UserUpdate,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    user_service: Annotated[UserService, Depends(UserService)],
):
    """
    Update user role and/or batch permissions. Only accessible by admin users.
    """

    await user_service.update_user(user_id, user_update)
    if user_update.batch_permissions:
        for batch_permission_grant in user_update.batch_permissions:
            await user_service.set_user_batch_permissions(
                user_id,
                batch_permission_grant.batch_id,
                batch_permission_grant.permissions,
            )
    return {"result": f"User with id {user_id} updated successfully"}


@router.delete("/users/{user_id}", status_code=status.HTTP_200_OK)
@limiter.limit("100/minute")
async def delete_user(
    request: Request,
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
