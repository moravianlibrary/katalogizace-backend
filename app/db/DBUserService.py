"""Database service layer for book operations."""

from typing import Optional, Any
from pymongo.asynchronous.database import AsyncDatabase
from app.schemas.schemas.user import UserInDB, Role, Permission
import logging

logger = logging.getLogger(__name__)


class DBUserService:
    """Service class for user-related database operations."""

    def __init__(self, db: AsyncDatabase):
        self.db = db
        self.collection = db.users

    async def get_user_by_email(self, email: str) -> Optional[UserInDB]:
        """Retrieve a user by email."""
        result = await self.collection.find_one({"email": email})
        if not result:
            return None
        return UserInDB.model_validate(result)

    async def create_user(self, user: UserInDB) -> None:
        """Create a new user."""
        await self.collection.insert_one(user.model_dump(mode="json"))
        logger.info(f"Created new user with email {user.email}")

    async def update_user_roles(self, email: str, roles: list[Role]) -> bool:
        """Update user roles."""
        result = await self.collection.update_one(
            {"email": email},
            {"$set": {"roles": [role.value for role in roles]}},
        )
        if result.modified_count > 0:
            logger.info(f"Updated roles for user {email}")
            return True
        logger.warning(f"No roles updated for user {email}")
        return False

    async def add_user_role(self, email: str, role: Role) -> bool:
        """Add a role to a user."""
        result = await self.collection.update_one(
            {"email": email},
            {"$addToSet": {"roles": role.value}},
        )
        if result.modified_count > 0:
            logger.info(f"Added role {role} to user {email}")
            return True
        logger.warning(f"Role {role} already exists for user {email}")
        return False

    async def remove_user_role(self, email: str, role: Role) -> bool:
        """Remove a role from a user."""
        result = await self.collection.update_one(
            {"email": email},
            {"$pull": {"roles": role.value}},
        )
        if result.modified_count > 0:
            logger.info(f"Removed role {role} from user {email}")
            return True
        logger.warning(f"Role {role} not found for user {email}")
        return False

    async def delete_user(self, email: str) -> bool:
        """Delete a user by email."""
        result = await self.collection.delete_one({"email": email})
        if result.deleted_count > 0:
            logger.info(f"Deleted user with email {email}")
            return True
        logger.warning(f"User with email {email} not found for deletion")
        return False

    async def get_user_stats(self) -> dict[str, Any]:
        """Retrieve user statistics."""
        total_users = await self.collection.count_documents({})
        admin_users = await self.collection.count_documents({"roles": "admin"})
        return {
            "total_users": total_users,
            "admin_users": admin_users,
        }

    async def list_users(self) -> list[UserInDB]:
        """List all users."""
        cursor = self.collection.find()
        users = []
        async for doc in cursor:
            users.append(UserInDB.model_validate(doc))
        return users

    async def grant_permission(self, email: str, permission: Permission) -> bool:
        """Grant a permission to a user."""
        result = await self.collection.update_one(
            {"email": email},
            {"$addToSet": {"permissions": permission.value}},
        )
        if result.modified_count > 0:
            logger.info(f"Granted permission {permission} to user {email}")
            return True
        logger.warning(f"Permission {permission} already granted to user {email}")
        return False

    async def revoke_permission(self, email: str, permission: Permission) -> bool:
        """Revoke a permission from a user."""
        result = await self.collection.update_one(
            {"email": email},
            {"$pull": {"permissions": permission.value}},
        )
        if result.modified_count > 0:
            logger.info(f"Revoked permission {permission} from user {email}")
            return True
        logger.warning(f"Permission {permission} not found for user {email}")
        return False
