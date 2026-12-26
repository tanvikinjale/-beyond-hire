"""add resume fingerprint

Revision ID: e7b2d4f6a913
Revises: c3f5a9d1e672
Create Date: 2026-12-27 12:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e7b2d4f6a913'
down_revision: Union[str, Sequence[str], None] = 'c3f5a9d1e672'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('candidates', sa.Column('resume_fingerprint', sa.Text(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('candidates', 'resume_fingerprint')
