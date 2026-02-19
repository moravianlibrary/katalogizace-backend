from fastapi import Depends
from app.repositories.user_repository import UserRepository
from app.schemas.api.authz import Token
from app.schemas.user.user import (
    UserPermission,
    UserInfo,
    UserRole,
    UserInDB,
    UserCreateInDB,
    UserCreate,
    UserUpdate,
)
from typing import Annotated
from app.exceptions import (
    UserLoginError,
    UserNotFoundError,
    UserAlreadyExistsError,
    UserCreationError,
    UserWithEmailNotFoundError,
)
from datetime import timedelta
from app.core.auth import create_access_token, verify_password, get_password_hash
from app.core.settings import get_api_auth_settings

auth_settings = get_api_auth_settings()


class UserService:
    def __init__(
        self, user_repository: Annotated[UserRepository, Depends(UserRepository)]
    ):
        self.user_repository = user_repository

    async def get_user_by_email(self, email: str) -> UserInDB | None:
        user = await self.user_repository.get_user_by_email(email)
        if not user:
            return None
        return UserInDB.model_validate(user, from_attributes=True)

    async def get_user_by_id(self, user_id: int) -> UserInfo | None:
        user = await self.user_repository.get_user_by_id(user_id)
        print(user)
        if not user:
            raise UserNotFoundError(user_id)
        return UserInfo.model_validate(user, from_attributes=True)

    async def create_user(self, user: UserCreateInDB) -> UserInfo | None:
        new_user = await self.user_repository.create_user(user)
        if not new_user:
            raise UserCreationError(user.email)
        return UserInfo.model_validate(new_user, from_attributes=True)

    async def update_user(self, user_id: int, user_update: UserUpdate):
        user = await self.user_repository.update_user(user_id, user_update)
        if not user:
            raise UserNotFoundError(user_id)
        return UserInfo.model_validate(user, from_attributes=True)

    async def update_user_roles(
        self, user_id: int, roles: list[UserRole]
    ) -> UserInfo | None:
        user = await self.user_repository.update_user_roles(user_id, roles)
        if not user:
            raise UserNotFoundError(user_id)
        return UserInfo.model_validate(user, from_attributes=True)

    async def update_user_permissions(
        self, user_id: int, permissions: list[UserPermission]
    ) -> UserInfo | None:
        user = await self.user_repository.update_user_permissions(user_id, permissions)
        if not user:
            raise UserNotFoundError(user_id)
        return UserInfo.model_validate(user, from_attributes=True)

    async def delete_user(self, user_id: int) -> bool:
        return await self.user_repository.delete_user(user_id)

    async def get_user_stats(self) -> dict[str, int]:
        return await self.user_repository.get_user_stats()

    async def get_all_users(self) -> list[UserInfo]:
        users = await self.user_repository.get_all_users()
        return [UserInfo.model_validate(user, from_attributes=True) for user in users]

    async def login_user(self, username: str, password: str) -> Token:
        user = await self.get_user_by_email(username)
        if not user:
            raise UserLoginError(username=username)

        if not verify_password(password, user.hashed_password):
            raise UserLoginError(username=username)

        access_token_expires = timedelta(
            minutes=auth_settings.passwd_access_token_expire_minutes
        )
        access_token = create_access_token(
            data={
                "sub": user.email,
                "roles": [role.value for role in user.roles],
            },
            expires_delta=access_token_expires,
        )
        return Token(access_token=access_token, token_type="bearer")

    async def register_user(self, user_in: UserCreate) -> UserInfo:
        """Register a new user with validation and default roles/permissions."""
        existing_user = await self.get_user_by_email(user_in.email)
        if existing_user:
            raise UserAlreadyExistsError(user_in.email)

        hashed_password = get_password_hash(user_in.password)
        user_db = UserCreateInDB(
            email=user_in.email,
            full_name=user_in.full_name,
            hashed_password=hashed_password,
            roles=[UserRole.USER],
            permissions=[UserPermission.READ],
        )

        # Create user in repository
        created_user = await self.create_user(user_db)
        if not created_user:
            raise UserCreationError(user_in.email)

        return created_user
