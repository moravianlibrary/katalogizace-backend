from fastapi import Depends
from app.core.dependencies import get_db
from app.models.user import User
from sqlalchemy import select, delete, and_
from app.models.batch import Batch
from app.models.user import Role, Permission, User, BatchUserPermission
from app.schemas.user.user import (
    UserCreateInDB,
    UserRole,
    UserPermission,
    UserInfoUpdate,
    UserUpdate,
    UserBatchPermissionsItem,
)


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
        user_data = user.model_dump(exclude={"roles"})

        db_user = User(**user_data)

        role_names = [role.value for role in user.roles]
        result = await self.db.execute(select(Role).where(Role.name.in_(role_names)))
        db_roles = list(result.scalars().all())

        db_user.roles = db_roles

        self.db.add(db_user)
        await self.db.commit()
        await self.db.refresh(db_user)
        return db_user

    async def update_user_info(
        self, user_id: int, user_info_update: UserInfoUpdate
    ) -> User | None:
        user = await self.db.get(User, user_id)
        if not user:
            return None

        user.full_name = user_info_update.full_name

        await self.db.commit()
        await self.db.refresh(user)
        return user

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

    async def get_all_user_ids(self) -> list[int]:
        result = await self.db.execute(select(User.id))
        return list(result.scalars().all())

    async def get_all_batch_ids(self) -> list[int]:
        result = await self.db.execute(select(Batch.id))
        return list(result.scalars().all())

    async def set_user_batch_permissions(
        self, user_id: int, batch_id: int, permissions: list[UserPermission]
    ) -> bool:
        user = await self.db.get(User, user_id)
        batch = await self.db.get(Batch, batch_id)

        if not user or not batch:
            return False

        await self.db.execute(
            delete(BatchUserPermission).where(
                and_(
                    BatchUserPermission.user_id == user_id,
                    BatchUserPermission.batch_id == batch_id,
                )
            )
        )

        if permissions:
            permission_names = [perm.value for perm in permissions]
            result = await self.db.execute(
                select(Permission).where(Permission.name.in_(permission_names))
            )
            db_permissions = list(result.scalars().all())

            links = [
                BatchUserPermission(
                    user_id=user_id, batch_id=batch_id, permission_id=perm.id
                )
                for perm in db_permissions
            ]
            for link in links:
                self.db.add(link)

        await self.db.commit()
        return True

    async def get_user_batch_permissions_grouped(
        self, user_id: int
    ) -> list[UserBatchPermissionsItem]:
        result = await self.db.execute(
            select(BatchUserPermission, Batch, Permission)
            .join(Batch, Batch.id == BatchUserPermission.batch_id)
            .join(Permission, Permission.id == BatchUserPermission.permission_id)
            .where(BatchUserPermission.user_id == user_id)
            .order_by(Batch.id)
        )
        rows = result.all()

        grouped: dict[int, dict] = {}
        for _, batch, permission in rows:
            if batch.id not in grouped:
                grouped[batch.id] = {
                    "batch_id": batch.id,
                    "batch_name": batch.name,
                    "permissions": [],
                }
            grouped[batch.id]["permissions"].append(permission.name)

        return [
            UserBatchPermissionsItem(
                batch_id=item["batch_id"],
                batch_name=item["batch_name"],
                permissions=item["permissions"],
            )
            for item in grouped.values()
        ]

    async def has_user_batch_permission(
        self, user_id: int, batch_id: int, required: UserPermission
    ) -> bool:
        result = await self.db.execute(
            select(BatchUserPermission)
            .join(Permission, Permission.id == BatchUserPermission.permission_id)
            .where(
                and_(
                    BatchUserPermission.user_id == user_id,
                    BatchUserPermission.batch_id == batch_id,
                    Permission.name == required.value,
                )
            )
            .limit(1)
        )
        return result.scalars().first() is not None
