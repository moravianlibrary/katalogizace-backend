from app.repositories.batch_membership_repository import BatchMembershipRepository
from fastapi import Depends
from app.repositories.user_repository import UserRepository
from app.schemas.api.authz import Token
from app.schemas.user.user import (
    UserCreate,
    UserCreateInDB,
    UserInfo,
    UserInDB,
    UserReplace,
    UserUpdate,
    UserInfoUpdate,
    UserBatchPermissionsResponse, UserDetail, UserBatchPermissionsItem, UserInfoWithPasswd,
)
from app.domain.enums.user import UserPermission, UserRole

from typing import Annotated
from app.exceptions import (
    UserLoginError,
    UserNotFoundError,
    UserAlreadyExistsError,
    UserCreationError,
)
from datetime import timedelta
from app.core.auth import create_access_token, verify_password, get_password_hash, create_random_password
from app.core.settings import get_api_auth_settings

auth_settings = get_api_auth_settings()
DEFAULT_BATCH_PERMISSIONS = [
    UserPermission.READ,
    UserPermission.WRITE,
    UserPermission.DELETE,
    UserPermission.EDIT,
    UserPermission.EXPORT,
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

    async def replace_user(self, user_id: int, user_replace: UserReplace) -> UserInfo:
        ok = await self.batch_membership_repository.replace_user_batch_permissions(
            user_id,
            user_replace.batch_permissions,
        )
        if not ok:
            raise UserNotFoundError(user_id)

        user = await self.user_repository.update_user(user_id, user_replace)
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
                "role": user.role.value,
            },
            expires_delta=access_token_expires,
        )
        return Token(access_token=access_token, token_type="bearer")

    async def register_user(self, user_in: UserCreate) -> UserInfoWithPasswd:
        """Register a new user with validation and a default role/permissions."""
        existing_user = await self.get_user_by_email(user_in.email)
        if existing_user:
            raise UserAlreadyExistsError(user_in.email)

        user_password = create_random_password()
        hashed_password = get_password_hash(user_password)
        user_db = UserCreateInDB(
            email=user_in.email,
            full_name=user_in.full_name,
            hashed_password=hashed_password,
            role=UserRole.USER,
        )

        # Create user in repository
        created_user = await self.create_user(user_db)
        if not created_user:
            raise UserCreationError(user_in.email)

        return UserInfoWithPasswd(**created_user.model_dump(), password=user_password)

    async def reset_user_password(self, user_id: int) -> UserInfoWithPasswd:
        existing_user = await self.get_user_by_id(user_id)
        new_password = create_random_password()
        hashed_password = get_password_hash(new_password)

        updated = await self.user_repository.update_user_password(user_id, hashed_password)
        if not updated:
            raise UserNotFoundError(user_id)
        return UserInfoWithPasswd(**existing_user.model_dump(), password=new_password)



    async def get_users_with_permissions(self, batch_id: int | None) -> list[UserDetail]:
        user_permission_list = await self.batch_membership_repository.get_users_with_permissions(batch_id)
        """
    {'user_id': 1, 'full_name': 'Sandbox Admin', 'email': 'sandbox-admin@atch_name': None, 'description': None, 'permission': None}
    {'user_id': 4, 'full_name': 'Sandbox User C', 'email': 'sandbox-c@example.com', 'role': <UserRole.USER: 'user'>, 'batch_id': None, 'batch_name': None, 'description': None, 'permission': None}
    {'user_id': 2, 'full_name': 'Sandbox User A', 'email': 'sandbox-a@example.com', 'role': <UserRole.USER: 'user'>, 'batch_id': 1, 'batch_name': 'sandbox-batch-a', 'description': 'Sandbox batch A', 'permission': 'read'}
    {'user_id': 2, 'full_name': 'Sandbox User A', 'email': 'sandbox-a@example.com', 'role': <UserRole.USER: 'user'>, 'batch_id': 1, 'batch_name': 'sandbox-batch-a', 'description': 'Sandbox batch A', 'permission': 'write'}
    {'user_id': 2, 'full_name': 'Sandbox User A', 'email': 'sandbox-a@example.com', 'role': <UserRole.USER: 'user'>, 'batch_id': 2, 'batch_name': 'sandbox-batch-b', 'description': 'Sandbox batch B', 'permission': 'read'}
        """
        user_details: list[UserDetail] = []
        batch_id_to_info = dict()
        user_id_to_info = dict()
        user_permissions: dict[int, dict[int, list[UserPermission]]] = dict()
        for row in user_permission_list:
            if user_permissions.get(row.user_id) is None:
                user_permissions[row.user_id] = dict()
            user_id_to_info[row.user_id] = (row.full_name, row.email, row.role)
            if row.batch_id is None or row.permission is None:
                continue
            batch_id_to_info[row.batch_id] = (row.batch_name, row.description)
            if user_permissions[row.user_id].get(row.batch_id) is None:
                user_permissions[row.user_id][row.batch_id] = []
            user_permissions[row.user_id][row.batch_id].append(row.permission)

        for user_id in user_permissions.keys():
            batch_permissions: list[UserBatchPermissionsItem]  = []
            for _batch_id, permissions in user_permissions[user_id].items():
                batch_name, description = batch_id_to_info[_batch_id]
                batch_permissions.append(
                    UserBatchPermissionsItem(
                        batch_id = _batch_id,
                        batch_name=batch_name,
                        description=description,
                        permissions=permissions
                    )
                )
            user_name, email, role = user_id_to_info[user_id]
            user_detail = UserDetail(id=user_id, email=email, full_name=user_name, role=role, batch_permissions=batch_permissions)
            user_details.append(user_detail)

        return user_details

    async def set_user_batch_permissions(
        self, user_id: int, batch_id: int, permissions: list[UserPermission]
    ) -> bool:
        user = await self.user_repository.get_user_by_id(user_id)
        if not user:
            raise UserNotFoundError(user_id)

        ok = await self.batch_membership_repository.set_user_batch_permissions(
            user_id,
            batch_id,
            permissions,
        )
        return ok

    async def get_user_detail(self, user_info: UserInfo):
        batch_permission_items = await self.batch_membership_repository.get_user_batch_permissions_grouped(user_info.id)
        batch_permissions = list(batch_permission_items.values())
        return UserDetail(**user_info.model_dump(), batch_permissions=batch_permissions)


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
        batch_permissions = list(items.values())
        return UserBatchPermissionsResponse(user_id=user_id, items=batch_permissions)

    async def has_batch_permission(
        self, user_id: int, batch_id: int, permission: UserPermission
    ) -> bool:
        return await self.batch_membership_repository.has_user_batch_permission(
            user_id=user_id,
            batch_id=batch_id,
            required=permission,
        )
