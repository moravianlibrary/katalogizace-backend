from pydantic import BaseModel
from enum import Enum


class Role(Enum):
    ADMIN = "admin"
    USER = "user"


class Permission(Enum):
    READ = "read"
    WRITE = "write"
    DELETE = "delete"
    SAVE = "save"


class UserCreate(BaseModel):
    email: str
    password: str
    full_name: str | None = None


class User(BaseModel):
    email: str
    full_name: str | None = None
    roles: list[Role] = [Role.USER]
    permissions: list[Permission] = [Permission.READ]


class UserInDB(User):
    hashed_password: str
