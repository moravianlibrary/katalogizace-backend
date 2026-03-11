from app.repositories.batch_membership_repository import BatchMembershipRepository
from fastapi import Depends
from app.repositories.user_repository import UserRepository
from app.schemas.api.authz import Token
from app.schemas.user.user import (
    UserCreate,
    UserCreateInDB,
    UserInfo,
    UserInDB,
    UserRole,
    UserUpdate,
    UserPermission,
    UserInfoUpdate,
    UserBatchPermissionsResponse,
)

from typing import Annotated
from app.exceptions import (
    UserLoginError,
    UserNotFoundError,
    UserAlreadyExistsError,
    UserCreationError,
)
from datetime import timedelta
from app.core.auth import create_access_token, verify_password, get_password_hash
from app.core.settings import get_api_auth_settings

auth_settings = get_api_auth_settings()
DEFAULT_BATCH_PERMISSIONS = [
    UserPermission.READ,
    UserPermission.WRITE,
    UserPermission.DELETE,
    UserPermission.SAVE,
]


class UserService:
    def __init__(
        self,
        user_repository: Annotated[UserRepository, Depends(UserRepository)],
        batch_membership_repository: Annotated[
            BatchMembershipRepository, Depends(BatchMembershipRepository)
        ],
    ):
        self.user_repository = user_repository
        self.batch_membership_repository = batch_membership_repository

    async def get_user_by_email(self, email: str) -> UserInDB | None:
        user = await self.user_repository.get_user_by_email(email)
        if not user:
            return None
        return UserInDB.model_validate(user, from_attributes=True)

    async def get_user_by_id(self, user_id: int) -> UserInfo | None:
        user = await self.user_repository.get_user_by_id(user_id)
        if not user:
            raise UserNotFoundError(user_id)
        return UserInfo.model_validate(user, from_attributes=True)

    async def create_user(self, user: UserCreateInDB) -> UserInfo | None:
        new_user = await self.user_repository.create_user(user)
        if not new_user:
            raise UserCreationError(user.email)
        return UserInfo.model_validate(new_user, from_attributes=True)

    async def update_user_info(
        self, user_id: int, user_info_update: UserInfoUpdate
    ) -> UserInfo:
        user = await self.user_repository.update_user_info(user_id, user_info_update)
        if not user:
            raise UserNotFoundError(user_id)
        return UserInfo.model_validate(user, from_attributes=True)

    async def update_user(self, user_id: int, user_update: UserUpdate) -> UserInfo:
        user = await self.user_repository.update_user(user_id, user_update)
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
        )

        # Create user in repository
        created_user = await self.create_user(user_db)
        if not created_user:
            raise UserCreationError(user_in.email)

        # # Grant default permissions on all existing batches to newly registered user.
        # batch_ids = await self.user_repository.get_all_batch_ids()
        # for batch_id in batch_ids:
        #     await self.batch_membership_repository.set_user_batch_permissions(
        #         created_user.id,
        #         batch_id,
        #         DEFAULT_BATCH_PERMISSIONS,
        #     )
        #
        return created_user

    async def set_user_batch_permissions(
        self, user_id: int, batch_id: int, permissions: list[UserPermission]
    ) -> bool:
        user = await self.user_repository.get_user_by_id(user_id)
        if not user:
            raise UserNotFoundError(user_id)

        ok = await self.batch_membership_repository.set_user_batch_permissions(
            user_id=user_id,
            batch_id=batch_id,
            permissions=permissions,
        )
        return ok

    async def get_user_batch_permissions(
        self, user_id: int
    ) -> UserBatchPermissionsResponse:
        user = await self.user_repository.get_user_by_id(user_id)
        if not user:
            raise UserNotFoundError(user_id)

        items = (
            await self.batch_membership_repository.get_user_batch_permissions_grouped(
                user_id
            )
        )
        return UserBatchPermissionsResponse(user_id=user_id, items=items)

    async def has_batch_permission(
        self, user_id: int, batch_id: int, permission: UserPermission
    ) -> bool:
        return await self.batch_membership_repository.has_user_batch_permission(
            user_id=user_id,
            batch_id=batch_id,
            required=permission,
        )
