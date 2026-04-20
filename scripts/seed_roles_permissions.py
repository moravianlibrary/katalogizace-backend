# ruff: noqa: E402

from app.domain.enums import UserRole, UserPermission
from pathlib import Path
import asyncio
import sys

from sqlalchemy import select

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from app.models.user import Permission
from app.models.user import Role
from app.core.database.db import AsyncSessionLocal



async def seed_roles_permissions():
    roles_to_seed = [role.value for role in UserRole]
    permissions_to_seed = [permission.value for permission in UserPermission]

    async with AsyncSessionLocal() as session:
        existing_roles = await session.execute(
            select(Role).where(Role.name.in_(roles_to_seed))
        )
        existing_permissions = await session.execute(
            select(Permission).where(Permission.name.in_(permissions_to_seed))
        )
        existing_role_names = {role.name for role in existing_roles.scalars()}
        existing_permission_names = {
            perm.name for perm in existing_permissions.scalars()
        }
        if existing_role_names == set(
            roles_to_seed
        ) and existing_permission_names == set(permissions_to_seed):
            print("Roles and permissions are already seeded, exiting!")
            return
        role_objects = []
        for role in roles_to_seed:
            role_obj = Role(name=role)
            session.add(role_obj)
            role_objects.append(role_obj)

        permission_objects = []
        for permission in permissions_to_seed:
            perm_obj = Permission(name=permission)
            session.add(perm_obj)
            permission_objects.append(perm_obj)

        await session.commit()


if __name__ == "__main__":
    asyncio.run(seed_roles_permissions())
