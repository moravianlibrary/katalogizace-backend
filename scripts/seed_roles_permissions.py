# ruff: noqa: E402

from pathlib import Path
import asyncio
import sys

from sqlalchemy import select

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from app.domain.enums import UserPermission

from app.models.user import Permission
from app.core.database.db import AsyncSessionLocal


async def seed_roles_permissions():
    permissions_to_seed = [permission.value for permission in UserPermission]

    async with AsyncSessionLocal() as session:
        existing_permissions = await session.execute(
            select(Permission).where(Permission.name.in_(permissions_to_seed))
        )
        existing_permission_names = {perm.name for perm in existing_permissions.scalars()}

        if existing_permission_names == set(permissions_to_seed):
            print("Permissions are already seeded, exiting!")
            return

        for permission in permissions_to_seed:
            if permission not in existing_permission_names:
                session.add(Permission(name=permission))

        await session.commit()


if __name__ == "__main__":
    asyncio.run(seed_roles_permissions())
