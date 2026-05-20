from typing import Annotated
import re
from pydantic import BaseModel, EmailStr, Field, StringConstraints, field_validator

from app.domain.enums.user import UserPermission, UserRole


FULL_NAME_MIN_LENGTH = 2


class UserBatchPermissionsItem(BaseModel):
    batch_id: int
    batch_name: str
    description: str | None = None
    permissions: list[UserPermission]


class UserCreate(BaseModel):
    email: EmailStr
    full_name: Annotated[
        str, StringConstraints(min_length=FULL_NAME_MIN_LENGTH, strip_whitespace=True)
    ]
    @field_validator("email")
    def validate_email(cls, v: str) -> str:
        pattern = r"^[^@]+@[^@]+\.[^@]+$"
        if not re.match(pattern, v or ""):
            raise ValueError("Invalid email address")
        return v.lower()


class UserInfo(BaseModel):
    id: int
    email: str
    full_name: str
    role: UserRole = Field(default=UserRole.USER)


# only used during the registration, where we return the generated password to the user
class UserInfoWithPasswd(UserInfo):
    password: str


class BatchPermissionUpdate(BaseModel):
    batch_id: int
    permissions: list[UserPermission]


class BatchPermissionRequest(BaseModel):
    user_id: int
    permissions: list[UserPermission]





class UserDetail(BaseModel):
    id: int
    email: str
    full_name: str
    role: UserRole = Field(default=UserRole.USER)
    batch_permissions: list[UserBatchPermissionsItem]


class UserPermissionsQueryRow(BaseModel):
    user_id: int
    full_name: str
    email: str
    role: UserRole
    batch_id: int | None
    batch_name: str | None
    description: str | None
    permission: UserPermission | None


class UserInDB(UserInfo):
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
    batch_permissions: list[BatchPermissionUpdate] | None = None


class UserReplace(BaseModel):
    full_name: str | None = None
    role: UserRole | None = None
    batch_permissions: list[BatchPermissionUpdate] = Field(default_factory=list)


class UserDelete(BaseModel):
    email: str


class UserBatchPermissions(UserInfo):
    permissions: list[UserPermission]


class UserBatchPermissionsResponse(BaseModel):
    user_id: int
    items: list[UserBatchPermissionsItem]
