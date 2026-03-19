"""book has creator_email field

Revision ID: 10434d275411
Revises: 6d7fd9f6620d
Create Date: 2026-03-09 16:34:52.291639

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '10434d275411'
down_revision: Union[str, Sequence[str], None] = '6d7fd9f6620d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("books", sa.Column("creator_email", sa.String(length=255), nullable=True))

    # Backfill existing books from their batch owner.
    op.execute(
        sa.text(
            """
            UPDATE books AS b
            SET creator_email = ba.created_by
            FROM batches AS ba
            WHERE b.batch_id = ba.id
              AND b.creator_email IS NULL
              AND ba.created_by IS NOT NULL
            """
        )
    )

    bind = op.get_bind()
    missing_count = bind.execute(
        sa.text("SELECT COUNT(*) FROM books WHERE creator_email IS NULL")
    ).scalar_one()
    if missing_count:
        raise RuntimeError(
            f"Backfill failed for {missing_count} books. "
            "Ensure each book's batch has a non-null created_by before re-running migration."
        )

    op.alter_column("books", "creator_email", existing_type=sa.String(length=255), nullable=False)
    op.create_foreign_key(
        "fk_books_creator_email_users",
        "books",
        "users",
        ["creator_email"],
        ["email"],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("fk_books_creator_email_users", "books", type_="foreignkey")
    op.drop_column("books", "creator_email")
