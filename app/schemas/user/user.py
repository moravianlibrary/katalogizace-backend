from typing import Annotated, Any
import re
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
    @field_validator("email")
    def validate_email(cls, v: str) -> str:
        pattern = r"^[^@]+@[^@]+\.[^@]+$"
        if not re.match(pattern, v or ""):
            raise ValueError("Invalid email address")
        return v.lower()


class UserData(BaseModel):
    id: int
    email: str
    full_name: str
    role: UserRole = Field(default=UserRole.USER)


class BatchPermissionGrant(BaseModel):
    batch_id: int
    permissions: list[UserPermission]


class BatchPermissionDetail(BatchPermissionGrant):
    name: str
    description: str | None


class BatchPermissionRequest(BaseModel):
    user_id: int
    permissions: list[UserPermission]


class UserInfo(UserData):
    pass


class UserDetail(BaseModel):
    id: int
    email: str
    full_name: str
    is_admin: bool
    batch_permissions: list[BatchPermissionDetail]


class UserInDB(UserData):
    hashed_password: str


class UserCreateInDB(BaseModel):
    email: str
    full_name: str
    hashed_password: str
    role: UserRole = Field(default=UserRole.USER)


class UserInfoUpdate(BaseModel):
    full_name: str | None = None


class UserUpdate(BaseModel):
    full_name: str | None = None
    role: UserRole | None = None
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
