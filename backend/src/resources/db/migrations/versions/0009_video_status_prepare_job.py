"""add video preparation status and session-scoped jobs

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-12 09:00:00.000000

Existing videos become 'ready' through the server default. jobs.session_id lets a job
belong to a session without a run (prepare_video) and cascades with the session.
"""
from alembic import op
import sqlalchemy as sa

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'videos',
        sa.Column('status', sa.String(length=16), server_default='ready', nullable=False),
    )
    op.add_column('videos', sa.Column('preparation_error', sa.String(length=200), nullable=True))
    op.add_column('jobs', sa.Column('session_id', sa.String(length=30), nullable=True))
    op.create_foreign_key(
        op.f('fk_jobs_session_id_sessions'), 'jobs', 'sessions',
        ['session_id'], ['session_id'], ondelete='CASCADE',
    )
    op.create_index(op.f('ix_jobs_session_id'), 'jobs', ['session_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_jobs_session_id'), table_name='jobs')
    op.drop_constraint(op.f('fk_jobs_session_id_sessions'), 'jobs', type_='foreignkey')
    op.drop_column('jobs', 'session_id')
    op.drop_column('videos', 'preparation_error')
    op.drop_column('videos', 'status')
