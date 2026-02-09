"""remove_file_path_from_book_images

Revision ID: b669e6816688
Revises: 257c3a5fa747
Create Date: 2026-02-02 14:42:49.508477

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b669e6816688"
down_revision: Union[str, Sequence[str], None] = "257c3a5fa747"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Drop file_path column from book_images table
    op.drop_column("book_images", "file_path")


def downgrade() -> None:
    """Downgrade schema."""
    # Add back file_path column
    op.add_column(
        "book_images", sa.Column("file_path", sa.String(length=500), nullable=True)
    )
