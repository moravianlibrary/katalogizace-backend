from sqlalchemy import Table, Column, ForeignKey, String, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database.base import Base
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from .batch import Batch

user_roles_association = Table(
    "user_roles_link",
    Base.metadata,
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("role_id", ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (Index("ix_users_email", "email"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    full_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    hashed_password: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    roles: Mapped[list["Role"]] = relationship(
        secondary=user_roles_association, back_populates="users", lazy="selectin"
    )

    batch_permission_links: Mapped[list["BatchUserPermission"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class Role(Base):
    __tablename__ = "roles"
    __table_args__ = (Index("ix_roles_name", "name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)

    users: Mapped[list["User"]] = relationship(
        secondary=user_roles_association, back_populates="roles", lazy="selectin"
    )


class Permission(Base):
    __tablename__ = "permissions"
    __table_args__ = (Index("ix_permissions_name", "name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)

    batch_user_links: Mapped[list["BatchUserPermission"]] = relationship(
        back_populates="permission",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class BatchUserPermission(Base):
    __tablename__ = "batch_user_permissions"
    __table_args__ = (
        Index("ix_bup_user_id", "user_id"),
        Index("ix_bup_batch_id", "batch_id"),
        Index("ix_bup_user_batch", "user_id", "batch_id"),
    )

    batch_id: Mapped[int] = mapped_column(
        ForeignKey("batches.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    permission_id: Mapped[int] = mapped_column(
        ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True
    )

    batch: Mapped["Batch"] = relationship(back_populates="user_permission_links")
    user: Mapped["User"] = relationship(back_populates="batch_permission_links")
    permission: Mapped["Permission"] = relationship(back_populates="batch_user_links")
