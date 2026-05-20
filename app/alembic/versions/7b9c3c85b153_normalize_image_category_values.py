"""normalize_image_category_values

Revision ID: 7b9c3c85b153
Revises: c4a7f0d4c9d1
Create Date: 2026-04-29 12:20:00.000000

"""

from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "7b9c3c85b153"
down_revision: Union[str, Sequence[str], None] = "c4a7f0d4c9d1"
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
                            WHEN 'TITLE_PAGE' THEN 'TitlePage'
                            WHEN 'TABLE_OF_CONTENTS' THEN 'TableOfContents'
                            WHEN 'FRONT_COVER' THEN 'FrontCover'
                            WHEN 'BACK_COVER' THEN 'BackCover'
                            WHEN 'IMPRESSUM' THEN 'Impressum'
                            WHEN 'END_PAGE' THEN 'EndPage'
                            WHEN 'FIDUCIAL' THEN 'Fiducial'
                            WHEN 'MAP' THEN 'Map'
                            WHEN 'ARTICLE' THEN 'Article'
                            WHEN 'INDEX' THEN 'Index'
                            WHEN 'UNKNOWN' THEN 'Unknown'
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
                            WHEN 'TitlePage' THEN 'TITLE_PAGE'
                            WHEN 'TableOfContents' THEN 'TABLE_OF_CONTENTS'
                            WHEN 'FrontCover' THEN 'FRONT_COVER'
                            WHEN 'BackCover' THEN 'BACK_COVER'
                            WHEN 'Impressum' THEN 'IMPRESSUM'
                            WHEN 'EndPage' THEN 'END_PAGE'
                            WHEN 'Fiducial' THEN 'FIDUCIAL'
                            WHEN 'Map' THEN 'MAP'
                            WHEN 'Article' THEN 'ARTICLE'
                            WHEN 'Index' THEN 'INDEX'
                            WHEN 'Unknown' THEN 'UNKNOWN'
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
