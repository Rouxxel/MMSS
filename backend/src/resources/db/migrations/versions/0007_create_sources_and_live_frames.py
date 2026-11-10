"""create sources and live_frames

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-10 09:00:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'sources',
        sa.Column('source_id', sa.String(length=30), nullable=False),
        sa.Column('name', sa.String(length=80), nullable=False),
        sa.Column('kind', sa.String(length=16), nullable=False),
        sa.Column('url_encrypted', sa.Text(), nullable=False),
        sa.Column('url_masked', sa.Text(), nullable=False),
        sa.Column('has_credentials', sa.Boolean(), nullable=False),
        sa.Column('authorization_confirmed_by', sa.String(length=80), nullable=False),
        sa.Column('authorization_confirmed_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('source_id'),
    )
    op.create_table(
        'live_frames',
        sa.Column('run_id', sa.String(length=30), nullable=False),
        sa.Column('source_status', sa.String(length=16), nullable=False),
        sa.Column('last_frame_age_seconds', sa.Float(), nullable=True),
        sa.Column('fps', sa.Float(), nullable=False),
        sa.Column('dropped_frames', sa.Integer(), nullable=False),
        sa.Column('frame_number', sa.Integer(), nullable=False),
        sa.Column('video_timestamp_seconds', sa.Float(), nullable=False),
        sa.Column('captured_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('jpeg', sa.LargeBinary(), nullable=True),
        sa.Column('jpeg_annotated', sa.LargeBinary(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['run_id'], ['analysis_runs.run_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('run_id'),
    )


def downgrade() -> None:
    op.drop_table('live_frames')
    op.drop_table('sources')
