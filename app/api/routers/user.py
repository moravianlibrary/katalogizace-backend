from app.domain.enums.user import UserView
from app.domain.enums import UserRole
from app.api.authz import require_role
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.security import OAuth2PasswordRequestForm
from app.schemas.user.user import (
    UserCreate,
    UserInfo, UserInfoWithPasswd,
)
from app.services.user_service import UserService
from app.schemas.api.authz import Token
from app.api.auth_operations import get_current_user
from app.api.limiter import limiter
from app.schemas.user.user import UserUpdate, UserDetail

from fastapi import status, Query
from fastapi import HTTPException

from app.exceptions import UserNotFoundError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/users", tags=["users"])


@router.post("/login")
@limiter.limit("30/minute")
async def login_for_access_token(
    request: Request,
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    user_service: Annotated[UserService, Depends(UserService)],
) -> Token:
    return await user_service.login_user(form_data.username, form_data.password)


@router.get(
    "/current-user",
    response_model=UserDetail,
)
@limiter.limit("100/minute")
async def me(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    user_service: Annotated[UserService, Depends(UserService)],
):
    return await user_service.get_user_detail(current_user)


@router.post("/register", response_model=UserInfoWithPasswd)
@limiter.limit("15/minute")
async def register_user(
    request: Request,
    user_in: UserCreate,
    user_service: Annotated[UserService, Depends(UserService)],
):
    """
    Register a new user.
    """
    return await user_service.register_user(user_in)



@router.get(
    "/",
    response_model=list[UserDetail] | list[UserInfo],
    dependencies=[Depends(require_role(UserRole.USER))],
)
@limiter.limit("1000/minute")
async def list_users(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    user_service: Annotated[UserService, Depends(UserService)],
    batch_id: Annotated[
        int | None,
        Query(description="Filter by batch ID. Only valid when view='detail'."),
    ] = None,
    view: Annotated[
    UserView,
    Query(
        description="Choose the level of information to return. The detailed view includes user permissions."
    ),
] = UserView.BASIC
):
    """
    List all users. Only accessible by admin users.
    """

    if view == view.BASIC:
        return await user_service.get_all_users()

    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Insufficient role privileges")

    if batch_id is not None and view != UserView.DETAIL:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="batch_id can only be used when view='detail'.",
        )

    return await user_service.get_users_with_permissions(batch_id)


@router.patch(
    "/{user_id}",
    dependencies=[Depends(require_role(UserRole.ADMIN))],
)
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


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_role(UserRole.ADMIN))]
)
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

@router.patch(
    "/{user_id}/reset-password",
    response_model=UserInfoWithPasswd,
    dependencies=[Depends(require_role(UserRole.ADMIN))],
)
@limiter.limit("15/minute")
async def reset_user_password(
    request: Request,
    user_id: int,
    user_service: Annotated[UserService, Depends(UserService)],
):
    """
    Reset a user's password and return the generated plaintext password.
    """
    return await user_service.reset_user_password(user_id)
