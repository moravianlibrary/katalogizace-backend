from fastapi import Depends
from app.core.dependencies import get_db
from app.models.user import User
from app.schemas.user.user import UserCreateInDB, UserRole, UserPermission, UserUpdate
from sqlalchemy import select
from app.models.user import Role, Permission


class UserRepository:
    def __init__(self, db=Depends(get_db)):
        self.db = db

    async def get_user_by_email(self, email: str) -> User | None:
        user = await self.db.execute(select(User).where(User.email == email))
        return user.scalars().first()

    async def get_user_by_id(self, user_id: int) -> User | None:
        user = await self.db.get(User, user_id)
        return user

    async def create_user(self, user: UserCreateInDB) -> User:
        user_data = user.model_dump(exclude={"roles", "permissions"})

        db_user = User(**user_data)

        role_names = [role.value for role in user.roles]
        result = await self.db.execute(select(Role).where(Role.name.in_(role_names)))
        db_roles = list(result.scalars().all())

        permission_names = [perm.value for perm in user.permissions]
        result = await self.db.execute(
            select(Permission).where(Permission.name.in_(permission_names))
        )
        db_permissions = list(result.scalars().all())

        db_user.roles = db_roles
        db_user.permissions = db_permissions

        self.db.add(db_user)
        await self.db.commit()
        await self.db.refresh(db_user)
        return db_user

    async def update_user(self, user_id: int, user_update: UserUpdate) -> User | None:
        user = await self.db.get(User, user_id)
        if not user:
            return None

        if user_update.full_name:
            user.full_name = user_update.full_name

        if user_update.roles:
            role_names = [role.value for role in user_update.roles]
            result = await self.db.execute(
                select(Role).where(Role.name.in_(role_names))
            )
            new_roles = result.scalars().all()

            user.roles = list(new_roles)

        if user_update.permissions:
            permission_names = [perm.value for perm in user_update.permissions]

            result = await self.db.execute(
                select(Permission).where(Permission.name.in_(permission_names))
            )
            new_permissions = result.scalars().all()
            user.permissions = list(new_permissions)

        await self.db.commit()
        await self.db.refresh(user)
        return user

    async def update_user_roles(
        self, user_id: int, roles: list[UserRole]
    ) -> User | None:
        user = await self.db.get(User, user_id)
        if not user:
            return None

        role_names = [role.value for role in roles]
        result = await self.db.execute(select(Role).where(Role.name.in_(role_names)))
        new_roles = result.scalars().all()

        user.roles = list(new_roles)

        await self.db.commit()
        await self.db.refresh(user)
        return user

    async def delete_user(self, user_id: int) -> bool:
        user = await self.db.get(User, user_id)
        if not user:
            return False

        await self.db.delete(user)
        await self.db.commit()
        return True

    async def get_user_stats(self) -> dict[str, int]:
        total_users = await self.db.execute(select(User))
        total_users = len(total_users.scalars().all())
        return {"total_users": total_users}

    async def get_all_users(self) -> list[User]:
        result = await self.db.execute(select(User))
        users = result.scalars().all()
        return users

    async def update_user_permissions(
        self, user_id: int, permissions: list[UserPermission]
    ) -> User | None:
        user = await self.db.get(User, user_id)
        permission_names = [perm.value for perm in permissions]
        if not user:
            return None

        result = await self.db.execute(
            select(Permission).where(Permission.name.in_(permission_names))
        )
        new_permissions = result.scalars().all()

        user.permissions = list(new_permissions)

        await self.db.commit()
        await self.db.refresh(user)
        return user
