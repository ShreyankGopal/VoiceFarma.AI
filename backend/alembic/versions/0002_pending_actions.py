"""Add pending_actions table for write-action confirmation lifecycle.

Revision ID: 0002_pending_actions
Revises: 0001_initial
"""
from alembic import op

revision = "0002_pending_actions"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

CURRENT = "NULLIF(current_setting('app.patient_id', true), '')::uuid"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE pending_actions (
        id uuid PRIMARY KEY,
        patient_id uuid NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
        conversation_id varchar(128),
        action_type varchar(64) NOT NULL
            CHECK (action_type IN ('record_dose','update_stock','set_reminder_time')),
        args jsonb NOT NULL,
        status varchar(20) NOT NULL DEFAULT 'pending'
            CHECK (status IN ('pending','executed','cancelled','expired','failed')),
        read_back_text text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        expires_at timestamptz NOT NULL DEFAULT now() + INTERVAL '10 minutes',
        executed_at timestamptz,
        error_text text
    );
    CREATE INDEX ix_pending_actions_patient_status ON pending_actions(patient_id, status);
    CREATE INDEX ix_pending_actions_expires ON pending_actions(expires_at)
        WHERE status = 'pending';
    ALTER TABLE pending_actions ENABLE ROW LEVEL SECURITY;
    CREATE POLICY pending_actions_owner ON pending_actions
        USING (patient_id = {cur})
        WITH CHECK (patient_id = {cur});
    """.format(cur=CURRENT))

    op.execute("""
    DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'vf_app') THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON pending_actions TO vf_app;
      END IF;
    END $$;
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS pending_actions CASCADE")
