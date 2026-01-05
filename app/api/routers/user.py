from datetime import timedelta
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.security import OAuth2PasswordRequestForm
from app.api.deps import get_db
from app.api.authz import PermissionChecker
from app.models.schemas.user import Permission, Role, User, UserInDB, UserCreate
from app.models.api.authz import Token
from app.api.deps import settings
from app.api.auth_operations import (
    authenticate_user,
    create_access_token,
    get_current_user,
    get_password_hash,
)
from app.db.db_operations import DBUserService
from app.api.limiter import limiter

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/users", tags=["users"])


@router.post("/login")
@limiter.limit("15/minute")
async def login_for_access_token(
    request: Request,
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db=Depends(get_db),
) -> Token:
    user = await authenticate_user(db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token_expires = timedelta(
        minutes=settings.PASSWD_ACCESS_TOKEN_EXPIRE_MINUTES
    )
    access_token = create_access_token(
        data={
            "sub": user.email,
            "roles": [role.value for role in user.roles],
        },
        expires_delta=access_token_expires,
    )
    return Token(access_token=access_token, token_type="bearer")


@router.get(
    "/current-user",
    response_model=User,
    dependencies=[Depends(PermissionChecker(required_permissions=[Permission.READ]))],
)
@limiter.limit("100/minute")
async def me(
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
):
    return current_user


@router.post("/register", response_model=User)
@limiter.limit("15/minute")
async def register_user(request: Request, user_in: UserCreate, db=Depends(get_db)):
    """
    Register a new user.
    """
    db_service = DBUserService(db)
    existing_user = await db_service.get_user_by_email(user_in.email)
    if existing_user:
        raise HTTPException(
            status_code=400,
            detail="User with this email already exists",
        )   

    hashed_password = get_password_hash(user_in.password)
    user_db = UserInDB(
        **user_in.model_dump(),
        hashed_password=hashed_password,
        roles=[Role.USER],
        permissions=[Permission.READ],
    )
    await db_service.create_user(user_db)
    return user_db
