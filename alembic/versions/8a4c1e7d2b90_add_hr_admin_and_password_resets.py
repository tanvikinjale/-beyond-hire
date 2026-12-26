"""add hr admin and password resets

Revision ID: 8a4c1e7d2b90
Revises: fdb6bcff0dc1
Create Date: 2026-12-26 12:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '8a4c1e7d2b90'
down_revision: Union[str, Sequence[str], None] = 'fdb6bcff0dc1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('password_resets',
    sa.Column('token_hash', sa.Text(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('expires_at', sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('token_hash')
    )
    # Only an HR Admin can manage accounts now, so the oldest active HR account becomes one
    op.execute("UPDATE users SET role = 'HR Admin' WHERE id = (SELECT min(id) FROM users WHERE role = 'HR' AND active = 1)")


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("UPDATE users SET role = 'HR' WHERE role = 'HR Admin'")
    op.drop_table('password_resets')
