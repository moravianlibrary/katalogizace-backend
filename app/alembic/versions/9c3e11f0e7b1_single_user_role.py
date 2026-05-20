"""single user role

Revision ID: 9c3e11f0e7b1
Revises: dddf894fcbf7
Create Date: 2026-04-21 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "9c3e11f0e7b1"
down_revision: Union[str, Sequence[str], None] = "dddf894fcbf7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("role", sa.String(length=50), server_default="user", nullable=True),
    )
    op.create_index("ix_users_role", "users", ["role"], unique=False)

    op.execute(
        sa.text(
            """
            UPDATE users
            SET role = COALESCE(
                (
                    SELECT r.name
                    FROM user_roles_link url
                    JOIN roles r ON r.id = url.role_id
                    WHERE url.user_id = users.id
                    ORDER BY CASE WHEN r.name = 'admin' THEN 0 ELSE 1 END
                    LIMIT 1
                ),
                'user'
            )
            """
        )
    )

    op.alter_column("users", "role", existing_type=sa.String(length=50), nullable=False)

    op.drop_table("user_roles_link")
    op.drop_table("roles")


def downgrade() -> None:
    op.create_table(
        "roles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_roles_name", "roles", ["name"], unique=False)

    op.create_table(
        "user_roles_link",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "role_id"),
    )

    op.execute(sa.text("INSERT INTO roles (name) VALUES ('user'), ('admin')"))

    op.execute(
        sa.text(
            """
            INSERT INTO user_roles_link (user_id, role_id)
            SELECT u.id, r.id
            FROM users u
            JOIN roles r ON r.name = u.role
            """
        )
    )

    op.drop_index("ix_users_role", table_name="users")
    op.drop_column("users", "role")
