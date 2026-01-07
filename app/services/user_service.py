from fastapi import Depends
from app.repositories.user_repository import UserRepository
from app.schemas.user.user import UserPermission, UserInfo, UserRole, UserInDB
from app.schemas.user.user import UserCreateInDB
from typing import Annotated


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
            return None
        return UserInfo.model_validate(user, from_attributes=True)

    async def create_user(self, user: UserCreateInDB) -> UserInfo | None:
        new_user = await self.user_repository.create_user(user)
        if not new_user:
            return None
        return UserInfo.model_validate(new_user, from_attributes=True)

    async def update_user_roles(
        self, user_id: int, roles: list[UserRole]
    ) -> UserInfo | None:
        user = await self.user_repository.update_user_roles(user_id, roles)
        if not user:
            return None
        return UserInfo.model_validate(user, from_attributes=True)

    async def update_user_permissions(
        self, user_id: int, permissions: list[UserPermission]
    ) -> UserInfo | None:
        user = await self.user_repository.update_user_permissions(user_id, permissions)
        if not user:
            return None
        return UserInfo.model_validate(user, from_attributes=True)

    async def delete_user(self, user_id: int) -> bool:
        return await self.user_repository.delete_user(user_id)

    async def get_user_stats(self) -> dict[str, int]:
        return await self.user_repository.get_user_stats()

    async def get_all_users(self) -> list[UserInfo]:
        users = await self.user_repository.get_all_users()
        return [UserInfo.model_validate(user, from_attributes=True) for user in users]
