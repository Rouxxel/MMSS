"""add frame size to analysis runs

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-10 11:00:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('analysis_runs', sa.Column('frame_width', sa.Integer(), nullable=True))
    op.add_column('analysis_runs', sa.Column('frame_height', sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column('analysis_runs', 'frame_height')
    op.drop_column('analysis_runs', 'frame_width')
