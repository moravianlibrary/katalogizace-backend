# ruff: noqa: E402

from pathlib import Path
import asyncio
import sys
import os

from sqlalchemy import select

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from app.domain.enums import UserPermission, UserRole
from app.models.user import User
from app.models.user import Permission
from app.core.auth import get_password_hash
from app.core.database.db import AsyncSessionLocal


async def seed_admin():
    admin_email = os.getenv("ADMIN_EMAIL")
    admin_full_name = os.getenv("ADMIN_NAME")
    admin_password = os.getenv("ADMIN_PASSWORD")
    if admin_email is None or admin_full_name is None or admin_password is None:
        print("Missing ADMIN_EMAIL, ADMIN_NAME, or ADMIN_PASSWORD; exiting.")
        return

    hashed_password = get_password_hash(admin_password)
    permissions_to_seed = [permission.value for permission in UserPermission]

    async with AsyncSessionLocal() as session:
        existing_permissions_result = await session.execute(
            select(Permission).where(Permission.name.in_(permissions_to_seed))
        )
        existing_permission_names = {
            perm.name for perm in existing_permissions_result.scalars()
        }
        for permission_name in permissions_to_seed:
            if permission_name not in existing_permission_names:
                session.add(Permission(name=permission_name))

        existing_admin_result = await session.execute(
            select(User).where(User.email == admin_email)
        )
        existing_admin = existing_admin_result.scalar_one_or_none()

        if existing_admin is None:
            admin = User(
                email=admin_email,
                full_name=admin_full_name,
                hashed_password=hashed_password,
                role=UserRole.ADMIN,
            )
            session.add(admin)
        else:
            existing_admin.full_name = admin_full_name
            existing_admin.hashed_password = hashed_password
            existing_admin.role = UserRole.ADMIN

        await session.commit()


if __name__ == "__main__":
    asyncio.run(seed_admin())
