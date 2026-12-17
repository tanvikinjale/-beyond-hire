"""create initial tables

Revision ID: 30c032a1274e
Revises: 
Create Date: 2026-12-17 15:26:28.798701

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '30c032a1274e'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # pgvector, for the resume embedding columns added later
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table('cache',
    sa.Column('key', sa.Text(), nullable=False),
    sa.Column('value', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.PrimaryKeyConstraint('key')
    )
    op.create_table('openings',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('department', sa.Text(), server_default=sa.text("''"), nullable=True),
    sa.Column('location', sa.Text(), server_default=sa.text("''"), nullable=True),
    sa.Column('employment_type', sa.Text(), server_default=sa.text("'Full-time'"), nullable=True),
    sa.Column('experience', sa.Text(), server_default=sa.text("''"), nullable=True),
    sa.Column('positions', sa.Integer(), server_default=sa.text('1'), nullable=True),
    sa.Column('status', sa.Text(), server_default=sa.text("'Open'"), nullable=True),
    sa.Column('hiring_manager', sa.Text(), server_default=sa.text("''"), nullable=True),
    sa.Column('interviewers', sa.Text(), server_default=sa.text("''"), nullable=True),
    sa.Column('skills', sa.Text(), server_default=sa.text("''"), nullable=True),
    sa.Column('description', sa.Text(), server_default=sa.text("''"), nullable=True),
    sa.Column('created_at', sa.Text(), nullable=True),
    sa.Column('updated_at', sa.Text(), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('email', sa.Text(), nullable=False),
    sa.Column('role', sa.Text(), server_default=sa.text("'Interviewer'"), nullable=False),
    sa.Column('password_hash', sa.Text(), nullable=False),
    sa.Column('active', sa.Integer(), server_default=sa.text('1'), nullable=False),
    sa.Column('must_change', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('created_at', sa.Text(), nullable=True),
    sa.Column('last_login', sa.Text(), nullable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('email')
    )
    op.create_table('candidates',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('opening_id', sa.Integer(), nullable=True),
    sa.Column('run_id', sa.Text(), nullable=True),
    sa.Column('rank', sa.Integer(), nullable=True),
    sa.Column('name', sa.Text(), nullable=True),
    sa.Column('email', sa.Text(), nullable=True),
    sa.Column('phone', sa.Text(), nullable=True),
    sa.Column('branch', sa.Text(), nullable=True),
    sa.Column('cgpa', sa.Double(), nullable=True),
    sa.Column('be_percent', sa.Double(), nullable=True),
    sa.Column('final_score', sa.Double(), nullable=True),
    sa.Column('llm_score', sa.Double(), nullable=True),
    sa.Column('skills_score', sa.Double(), nullable=True),
    sa.Column('projects_score', sa.Double(), nullable=True),
    sa.Column('education_score', sa.Double(), nullable=True),
    sa.Column('semantic_score', sa.Double(), nullable=True),
    sa.Column('matched_skills', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('missing_skills', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('strengths', sa.Text(), nullable=True),
    sa.Column('concerns', sa.Text(), nullable=True),
    sa.Column('summary', sa.Text(), nullable=True),
    sa.Column('resume_path', sa.Text(), nullable=True),
    sa.Column('resume_link', sa.Text(), nullable=True),
    sa.Column('source_file', sa.Text(), nullable=True),
    sa.Column('scored_by', sa.Text(), nullable=True),
    sa.Column('status', sa.Text(), nullable=True),
    sa.Column('stage', sa.Text(), server_default=sa.text("'New'"), nullable=True),
    sa.Column('notes', sa.Text(), server_default=sa.text("''"), nullable=True),
    sa.Column('created_at', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['opening_id'], ['openings.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('runs',
    sa.Column('id', sa.Text(), nullable=False),
    sa.Column('opening_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.Text(), nullable=True),
    sa.Column('stats', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.ForeignKeyConstraint(['opening_id'], ['openings.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('sessions',
    sa.Column('token_hash', sa.Text(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.Text(), nullable=True),
    sa.Column('expires_at', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('token_hash')
    )
    op.create_table('candidate_events',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('candidate_id', sa.Integer(), nullable=True),
    sa.Column('kind', sa.Text(), nullable=True),
    sa.Column('from_stage', sa.Text(), nullable=True),
    sa.Column('to_stage', sa.Text(), nullable=True),
    sa.Column('actor', sa.Text(), server_default=sa.text("''"), nullable=True),
    sa.Column('note', sa.Text(), server_default=sa.text("''"), nullable=True),
    sa.Column('created_at', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['candidate_id'], ['candidates.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_events_cand', 'candidate_events', ['candidate_id'], unique=False)
    op.create_table('comments',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('candidate_id', sa.Integer(), nullable=True),
    sa.Column('author', sa.Text(), server_default=sa.text("''"), nullable=True),
    sa.Column('role', sa.Text(), server_default=sa.text("''"), nullable=True),
    sa.Column('stage', sa.Text(), server_default=sa.text("''"), nullable=True),
    sa.Column('body', sa.Text(), nullable=True),
    sa.Column('created_at', sa.Text(), nullable=True),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['candidate_id'], ['candidates.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_comments_cand', 'comments', ['candidate_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema (the vector extension is left installed)."""
    op.drop_index('ix_comments_cand', table_name='comments')
    op.drop_table('comments')
    op.drop_index('ix_events_cand', table_name='candidate_events')
    op.drop_table('candidate_events')
    op.drop_table('sessions')
    op.drop_table('runs')
    op.drop_table('candidates')
    op.drop_table('users')
    op.drop_table('openings')
    op.drop_table('cache')
