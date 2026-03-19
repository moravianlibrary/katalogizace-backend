from pydantic import BaseModel, field_validator
from enum import Enum
from typing import Any


class UserRole(Enum):
    ADMIN = "admin"
    USER = "user"


class UserPermission(Enum):
    READ = "read"
    WRITE = "write"
    DELETE = "delete"
    SAVE = "save"


class UserCreate(BaseModel):
    email: str
    password: str
    full_name: str


class UserData(BaseModel):
    id: int
    email: str
    full_name: str
    roles: list[UserRole] = [UserRole.USER]

    @field_validator("roles", mode="before")
    @classmethod
    def convert_roles(cls, v: Any) -> list[str | UserRole]:
        if isinstance(v, list):
            result = []
            for role in v:
                if isinstance(role, UserRole):
                    result.append(role)
                elif hasattr(role, "name") and isinstance(role.name, str):
                    result.append(role.name)
                else:
                    result.append(role)
            return result
        return v


class UserInfo(UserData):
    id: int
    email: str
    full_name: str


class UserInDB(UserData):
    hashed_password: str


class UserCreateInDB(BaseModel):
    email: str
    full_name: str
    hashed_password: str
    roles: list[UserRole] = [UserRole.USER]


class UserInfoUpdate(BaseModel):
    full_name: str | None = None


class BatchPermissionGrant(BaseModel):
    batch_id: int
    permissions: list[UserPermission]


class BatchPermissionRequest(BaseModel):
    user_id: int
    permissions: list[UserPermission]


class UserUpdate(BaseModel):
    full_name: str | None = None
    roles: list[UserRole] | None = None
    batch_permissions: list[BatchPermissionGrant] | None = None


class UserDelete(BaseModel):
    email: str


class UserBatchPermissionsItem(BaseModel):
    batch_id: int
    batch_name: str
    permissions: list[UserPermission]

    @field_validator("permissions", mode="before")
    @classmethod
    def convert_permissions(cls, v: Any) -> list[str | UserPermission]:
        if isinstance(v, list):
            result = []
            for perm in v:
                if isinstance(perm, UserPermission):
                    result.append(perm)
                elif hasattr(perm, "name") and isinstance(perm.name, str):
                    result.append(perm.name)
                else:
                    result.append(perm)
            return result
        return v


class UserBatchPermissions(BaseModel):
    user_id: int
    permissions: list[UserPermission]


class UserBatchPermissionsResponse(BaseModel):
    user_id: int
    items: list[UserBatchPermissionsItem]
