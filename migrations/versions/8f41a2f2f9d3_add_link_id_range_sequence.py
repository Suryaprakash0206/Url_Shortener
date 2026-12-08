"""add link ID range sequence

Revision ID: 8f41a2f2f9d3
Revises: 7d37803c54d0
Create Date: 2026-12-01 18:10:56.586477

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '8f41a2f2f9d3'
down_revision: Union[str, Sequence[str], None] = '7d37803c54d0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "CREATE SEQUENCE link_id_range_seq "
        "AS bigint START WITH 1 INCREMENT BY 1000 NO CYCLE"
    )

def downgrade() -> None:
    op.execute("DROP SEQUENCE link_id_range_seq")