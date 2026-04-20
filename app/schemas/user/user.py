from typing import Annotated, Any

from pydantic import BaseModel, EmailStr, Field, StringConstraints, field_validator

from app.domain.enums.user import UserPermission, UserRole


PASSWORD_MIN_LENGTH = 4
FULL_NAME_MIN_LENGTH = 2


class UserCreate(BaseModel):
    email: EmailStr
    password: Annotated[
        str, StringConstraints(min_length=PASSWORD_MIN_LENGTH, strip_whitespace=True)
    ]
    full_name: Annotated[
        str, StringConstraints(min_length=FULL_NAME_MIN_LENGTH, strip_whitespace=True)
    ]


class UserData(BaseModel):
    id: int
    email: str
    full_name: str
    roles: list[UserRole] = Field(default_factory=lambda: [UserRole.USER])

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
    roles: list[UserRole] = Field(default_factory=lambda: [UserRole.USER])


class UserInfoUpdate(BaseModel):
    full_name: str | None = None


class BatchPermissionGrant(BaseModel):
    batch_id: int
    permissions: list[UserPermission]


class BatchPermissionDetail(BatchPermissionGrant):
    name: str
    description: str | None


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
