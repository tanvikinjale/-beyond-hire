"""replace emailed reset links with requests to the hr admin

Revision ID: c3f5a9d1e672
Revises: 8a4c1e7d2b90
Create Date: 2026-12-26 15:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3f5a9d1e672'
down_revision: Union[str, Sequence[str], None] = '8a4c1e7d2b90'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('users', sa.Column('reset_requested_at', sa.Text(), nullable=True))
    # It only held links that worked for 60 minutes, and the page that used them is gone
    op.drop_table('password_resets')


def downgrade() -> None:
    """Downgrade schema."""
    op.create_table('password_resets',
    sa.Column('token_hash', sa.Text(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('expires_at', sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('token_hash')
    )
    op.drop_column('users', 'reset_requested_at')
