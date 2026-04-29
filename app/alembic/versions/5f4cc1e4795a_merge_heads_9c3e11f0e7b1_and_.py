"""merge heads 9c3e11f0e7b1 and c4a7f0d4c9d1

Revision ID: 5f4cc1e4795a
Revises: 9c3e11f0e7b1, c4a7f0d4c9d1
Create Date: 2026-04-29 09:57:02.033874

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5f4cc1e4795a'
down_revision: Union[str, Sequence[str], None] = ('9c3e11f0e7b1', 'c4a7f0d4c9d1')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
