from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from jwt.exceptions import InvalidTokenError
from app.schemas.user.user import UserInfo
from app.services.user_service import UserService
from app.schemas.api.authz import TokenData
from app.api.deps import oauth2_scheme
from app.core.settings import get_api_auth_settings

auth_settings = get_api_auth_settings()


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)], user_service=Depends(UserService)
) -> UserInfo | None:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(
            token,
            auth_settings.passwd_secret_key,
            algorithms=[auth_settings.passwd_algorithm],
        )
        username = payload.get("sub")
        if username is None:
            raise credentials_exception
        token_data = TokenData(username=username)
    except InvalidTokenError:
        raise credentials_exception
    if token_data.username is None:
        raise credentials_exception
    user = await user_service.get_user_by_email(token_data.username)
    if user is None:
        raise credentials_exception
    return user
