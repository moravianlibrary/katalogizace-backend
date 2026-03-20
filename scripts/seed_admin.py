# ruff: noqa: E402

from pathlib import Path
import asyncio
import sys
import os

from sqlalchemy import select, and_

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from app.models.user import User
from app.models.user import Permission
from app.models.user import Role
from app.core.auth import get_password_hash
from app.core.database.db import AsyncSessionLocal



async def seed_admin():
    admin_email = os.getenv("ADMIN_EMAIL")
    admin_full_name = os.getenv("ADMIN_NAME")
    admin_password = os.getenv("ADMIN_PASSWORD")
    if admin_email is None or admin_full_name is None or admin_password is None:
        return
    hashed_password = get_password_hash(admin_password)
    roles_to_seed = ["admin", "user"]
    permissions_to_seed = ["read", "write", "delete", "save"]
    async with AsyncSessionLocal() as session:
        existing_admin = await session.execute(select(User).where(and_(User.email == admin_email, User.full_name == admin_full_name)))
        if existing_admin.scalars().all():
            print("Admin has already been seeded, exiting!")
            return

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
        admin_roles = list(existing_roles.scalars())
        if (not existing_role_names == set(
            roles_to_seed
        )) and (not existing_permission_names == set(permissions_to_seed)):
            role_objects = []
            for role in roles_to_seed:
                role_obj = Role(name=role)
                session.add(role_obj)
                role_objects.append(role_obj)
            admin_roles = role_objects

            permission_objects = []
            for permission in permissions_to_seed:
                perm_obj = Permission(name=permission)
                session.add(perm_obj)
                permission_objects.append(perm_obj)

        admin = User(
            email=admin_email,
            full_name=admin_full_name,
            hashed_password=hashed_password,
        )
        admin.roles = admin_roles
        session.add(admin)
        await session.commit()


if __name__ == "__main__":
    asyncio.run(seed_admin())
