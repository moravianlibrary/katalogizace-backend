from fastapi import Depends, HTTPException, status
from app.schemas.user.user import UserRole, UserPermission, UserInfo
from app.api.auth_operations import get_current_user


class RoleChecker:
    def __init__(self, allowed_roles: list[UserRole]):
        self.allowed_roles = allowed_roles

    def __call__(self, user: UserInfo = Depends(get_current_user)):
        for role in user.roles:
            if role in self.allowed_roles:
                return user
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Operation not permitted",
        )


class PermissionChecker:
    def __init__(self, required_permissions: list[UserPermission]):
        self.required_permissions = required_permissions

    def __call__(self, user: UserInfo = Depends(get_current_user)):
        for permission in self.required_permissions:
            if permission not in user.permissions:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Operation not permitted",
                )
        return user
