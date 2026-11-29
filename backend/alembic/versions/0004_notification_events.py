"""0004 – notification_events table

Revision ID: 0004_notification_events
Revises: 0003_scheduled_doses
Create Date: 2026-11-30
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "0004_notification_events"
down_revision = "0003_scheduled_doses"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "notification_events",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "patient_id",
            UUID(as_uuid=True),
            sa.ForeignKey("patients.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "reminder_id",
            UUID(as_uuid=True),
            sa.ForeignKey("reminders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "scheduled_dose_id",
            UUID(as_uuid=True),
            sa.ForeignKey("scheduled_doses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("message", sa.Text, nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("scheduled_dose_id", name="uq_notification_scheduled_dose"),
    )
    # Grant access to the runtime (RLS-restricted) role
    op.execute(
        """
        DO $$ BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'vf_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON notification_events TO vf_app;
          END IF;
        END $$;
        """
    )
    # RLS: same pattern as other patient tables
    op.execute(
        "ALTER TABLE notification_events ENABLE ROW LEVEL SECURITY"
    )
    op.execute(
        """
        CREATE POLICY notification_events_patient_isolation ON notification_events
            USING (patient_id = NULLIF(current_setting('app.patient_id', true), '')::uuid)
            WITH CHECK (patient_id = NULLIF(current_setting('app.patient_id', true), '')::uuid)
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS notification_events_patient_isolation ON notification_events")
    op.drop_table("notification_events")
