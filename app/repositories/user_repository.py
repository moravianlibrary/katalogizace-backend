from fastapi import Depends
from app.core.dependencies import get_db
from app.models.user import User
from sqlalchemy import select
from app.models.batch import Batch
from app.schemas.user.user import (
    UserCreateInDB,
    UserInfoUpdate,
    UserReplace,
    UserUpdate,
)
from app.domain.enums.user import UserRole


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
        user_data = user.model_dump()
        db_user = User(**user_data)

        self.db.add(db_user)
        await self.db.commit()
        await self.db.refresh(db_user)
        return db_user

    async def update_user_password(self, user_id: int, hashed_password: str) -> bool:
        user = await self.db.get(User, user_id)
        if not user:
            return False
        
        user.hashed_password = hashed_password
        await self.db.commit()
        await self.db.refresh(user)
        return True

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

    async def update_user(
        self, user_id: int, user_update: UserUpdate | UserReplace
    ) -> User | None:
        user = await self.db.get(User, user_id)
        if not user:
            return None

        if user_update.full_name:
            user.full_name = user_update.full_name

        if user_update.role is not None:
            user.role = user_update.role

        await self.db.commit()
        await self.db.refresh(user)
        return user

    async def update_user_role(self, user_id: int, role: UserRole) -> User | None:
        user = await self.db.get(User, user_id)
        if not user:
            return None

        user.role = role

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
