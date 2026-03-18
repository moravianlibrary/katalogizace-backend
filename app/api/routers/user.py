import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.security import OAuth2PasswordRequestForm
from app.schemas.user.user import (
    UserCreate,
    UserInfo,
    UserInfoUpdate,
)
from app.services.user_service import UserService
from app.schemas.api.authz import Token
from app.api.auth_operations import get_current_user
from app.api.limiter import limiter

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
    response_model=UserInfo,
)
@limiter.limit("100/minute")
async def me(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    return current_user


@router.post("/register", response_model=UserInfo)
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


@router.patch("/current-user", response_model=UserInfo)
@limiter.limit("15/minute")
async def update_user(
    request: Request,
    user_in: UserInfoUpdate,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    user_service: Annotated[UserService, Depends(UserService)],
):
    """
    Update a user
    """
    return await user_service.update_user_info(current_user.id, user_in)
