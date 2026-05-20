from enum import Enum


class UserRole(str, Enum):
    ADMIN = "admin"
    USER = "user"


class UserPermission(str, Enum):
    READ = "read"
    WRITE = "write"
    DELETE = "delete"
    EXPORT = "export"
    EDIT = "edit"


class UserView(str, Enum):
    BASIC = "basic"
    DETAIL = "detail"
