"""merge heads 5f4cc1e4795a and 7b9c3c85b153

Revision ID: e2a0a7e19d4d
Revises: 5f4cc1e4795a, 7b9c3c85b153
Create Date: 2026-04-29 12:40:00.000000

"""

from typing import Sequence, Union


# revision identifiers, used by Alembic.
revision: str = "e2a0a7e19d4d"
down_revision: Union[str, Sequence[str], None] = (
    "5f4cc1e4795a",
    "7b9c3c85b153",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
