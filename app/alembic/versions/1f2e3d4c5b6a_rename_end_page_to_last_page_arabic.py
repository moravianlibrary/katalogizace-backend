"""rename_end_page_to_last_page_arabic

Revision ID: 1f2e3d4c5b6a
Revises: e2a0a7e19d4d
Create Date: 2026-04-29 13:10:00.000000

"""

from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "1f2e3d4c5b6a"
down_revision: Union[str, Sequence[str], None] = "e2a0a7e19d4d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute(
        """
        UPDATE book_images
        SET page_categories = (
            COALESCE(
                (
                    SELECT jsonb_agg(
                        CASE elem
                            WHEN 'END_PAGE' THEN 'LastPageArabic'
                            WHEN 'EndPage' THEN 'LastPageArabic'
                            ELSE elem
                        END
                        ORDER BY ord
                    )
                    FROM jsonb_array_elements_text(
                        COALESCE(book_images.page_categories::jsonb, '[]'::jsonb)
                    ) WITH ORDINALITY AS items(elem, ord)
                ),
                '[]'::jsonb
            )
        )::json
        """
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute(
        """
        UPDATE book_images
        SET page_categories = (
            COALESCE(
                (
                    SELECT jsonb_agg(
                        CASE elem
                            WHEN 'LastPageArabic' THEN 'END_PAGE'
                            ELSE elem
                        END
                        ORDER BY ord
                    )
                    FROM jsonb_array_elements_text(
                        COALESCE(book_images.page_categories::jsonb, '[]'::jsonb)
                    ) WITH ORDINALITY AS items(elem, ord)
                ),
                '[]'::jsonb
            )
        )::json
        """
    )
