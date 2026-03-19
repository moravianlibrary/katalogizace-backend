"""book rename creator_email to created_by to be consistent with batch

Revision ID: 00a023420dbc
Revises: 10434d275411
Create Date: 2026-03-09 16:44:33.238745

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '00a023420dbc'
down_revision: Union[str, Sequence[str], None] = '10434d275411'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_constraint("fk_books_creator_email_users", "books", type_="foreignkey")
    op.alter_column(
        "books",
        "creator_email",
        new_column_name="created_by",
        existing_type=sa.String(length=255),
        existing_nullable=False,
    )
    op.create_foreign_key(
        "fk_books_created_by_users",
        "books",
        "users",
        ["created_by"],
        ["email"],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("fk_books_created_by_users", "books", type_="foreignkey")
    op.alter_column(
        "books",
        "created_by",
        new_column_name="creator_email",
        existing_type=sa.String(length=255),
        existing_nullable=False,
    )
    op.create_foreign_key(
        "fk_books_creator_email_users",
        "books",
        "users",
        ["creator_email"],
        ["email"],
    )
