"""create analysis_runs, jobs and frames

Revision ID: 0003
Revises: 0002
"""

#Third-party imports
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "analysis_runs",
        sa.Column("run_id", sa.String(length=30), nullable=False),
        sa.Column("session_id", sa.String(length=30), nullable=False),
        sa.Column("mode", sa.String(length=8), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("frames_total", sa.Integer(), nullable=True),
        sa.Column("frames_processed", sa.Integer(), nullable=False),
        sa.Column("frames_failed", sa.Integer(), nullable=False),
        sa.Column("current_video_timestamp", sa.Float(), nullable=True),
        sa.Column("detections_count", sa.Integer(), nullable=False),
        sa.Column("events_count", sa.Integer(), nullable=False),
        sa.Column("incidents_count", sa.Integer(), nullable=False),
        sa.Column("frames_redacted", sa.Integer(), nullable=False),
        sa.Column("frames_dropped", sa.Integer(), nullable=False),
        sa.Column("faces_blurred", sa.Integer(), nullable=False),
        sa.Column("plates_blurred", sa.Integer(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["session_id"], ["sessions.session_id"],
            name=op.f("fk_analysis_runs_session_id_sessions"), ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("run_id", name=op.f("pk_analysis_runs")),
    )
    op.create_index(op.f("ix_analysis_runs_session_id"), "analysis_runs", ["session_id"], unique=False)
    op.create_table(
        "jobs",
        sa.Column("job_id", sa.String(length=30), nullable=False),
        sa.Column("type", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("run_id", sa.String(length=30), nullable=True),
        sa.Column("incident_id", sa.String(length=30), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("cancel_requested", sa.Boolean(), nullable=False),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"], ["analysis_runs.run_id"],
            name=op.f("fk_jobs_run_id_analysis_runs"), ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("job_id", name=op.f("pk_jobs")),
    )
    op.create_index(op.f("ix_jobs_run_id"), "jobs", ["run_id"], unique=False)
    op.create_index("ix_jobs_type_status_created", "jobs", ["type", "status", "created_at"], unique=False)
    op.create_table(
        "frames",
        sa.Column("run_id", sa.String(length=30), nullable=False),
        sa.Column("frame_number", sa.Integer(), nullable=False),
        sa.Column("video_timestamp_seconds", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"], ["analysis_runs.run_id"],
            name=op.f("fk_frames_run_id_analysis_runs"), ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("run_id", "frame_number", name=op.f("pk_frames")),
    )


def downgrade() -> None:
    op.drop_table("frames")
    op.drop_index("ix_jobs_type_status_created", table_name="jobs")
    op.drop_index(op.f("ix_jobs_run_id"), table_name="jobs")
    op.drop_table("jobs")
    op.drop_index(op.f("ix_analysis_runs_session_id"), table_name="analysis_runs")
    op.drop_table("analysis_runs")
