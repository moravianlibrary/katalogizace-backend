"""support_multiple_image_categories

Revision ID: c4a7f0d4c9d1
Revises: b669e6816688
Create Date: 2026-04-29 10:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c4a7f0d4c9d1"
down_revision: Union[str, Sequence[str], None] = "b669e6816688"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "book_images",
        sa.Column("page_categories", sa.JSON(), nullable=True, server_default="[]"),
    )

    op.execute(
        """
        UPDATE book_images
        SET page_categories = CASE
            WHEN page_type IS NULL THEN '[]'::jsonb
            ELSE jsonb_build_array(page_type::text)
        END
        """
    )

    op.alter_column("book_images", "page_categories", nullable=False, server_default=None)
    op.drop_column("book_images", "page_type")


def downgrade() -> None:
    """Downgrade schema."""
    op.add_column("book_images", sa.Column("page_type", sa.String(length=50), nullable=True))

    op.execute(
        """
        UPDATE book_images
        SET page_type = CASE
            WHEN jsonb_array_length(page_categories::jsonb) = 0 THEN NULL
            ELSE page_categories::jsonb ->> 0
        END
        """
    )

    op.drop_column("book_images", "page_categories")
