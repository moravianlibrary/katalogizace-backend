# ruff: noqa: E402

from app.domain.enums import UserRole, UserPermission
from pathlib import Path
import asyncio
import sys
import os

from sqlalchemy import select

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
        print("Missing ADMIN_EMAIL, ADMIN_NAME, or ADMIN_PASSWORD; exiting.")
        return
    hashed_password = get_password_hash(admin_password)
    roles_to_seed = [role.value for role in UserRole]
    permissions_to_seed = [permission.value for permission in UserPermission]

    async with AsyncSessionLocal() as session:
        existing_roles_result = await session.execute(
            select(Role).where(Role.name.in_(roles_to_seed))
        )
        existing_roles = list(existing_roles_result.scalars())
        existing_role_names = {role.name for role in existing_roles}

        missing_role_names = [r for r in roles_to_seed if r not in existing_role_names]
        for role_name in missing_role_names:
            role = Role(name=role_name)
            session.add(role)
            existing_roles.append(role)

        existing_permissions_result = await session.execute(
            select(Permission).where(Permission.name.in_(permissions_to_seed))
        )
        existing_permission_names = {perm.name for perm in existing_permissions_result.scalars()}
        missing_permission_names = [
            p for p in permissions_to_seed if p not in existing_permission_names
        ]
        for permission_name in missing_permission_names:
            session.add(Permission(name=permission_name))

        await session.flush()

        roles_by_name = {role.name: role for role in existing_roles}
        admin_roles = [roles_by_name[name] for name in roles_to_seed]

        existing_admin_result = await session.execute(
            select(User).where(User.email == admin_email)
        )
        existing_admin = existing_admin_result.scalar_one_or_none()

        if existing_admin is None:
            admin = User(
                email=admin_email,
                full_name=admin_full_name,
                hashed_password=hashed_password,
            )
            admin.roles = admin_roles
            session.add(admin)
        else:
            existing_admin.full_name = admin_full_name
            existing_admin.hashed_password = hashed_password
            existing_role_ids = {role.id for role in existing_admin.roles}
            for role in admin_roles:
                if role.id not in existing_role_ids:
                    existing_admin.roles.append(role)

        await session.commit()


if __name__ == "__main__":
    asyncio.run(seed_admin())
