"""Add scheduled_doses table for individual dose occurrences.

Revision ID: 0003_scheduled_doses
Revises: 0002_pending_actions
"""
from alembic import op

revision = "0003_scheduled_doses"
down_revision = "0002_pending_actions"
branch_labels = None
depends_on = None

CURRENT = "NULLIF(current_setting('app.patient_id', true), '')::uuid"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE scheduled_doses (
        id uuid PRIMARY KEY,
        patient_id uuid NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
        medicine_id uuid NOT NULL REFERENCES medicines(id) ON DELETE CASCADE,
        schedule_id uuid NOT NULL REFERENCES medication_schedules(id) ON DELETE CASCADE,
        scheduled_date date NOT NULL,
        scheduled_time time NOT NULL,
        status varchar(20) NOT NULL DEFAULT 'pending'
            CHECK (status IN ('pending', 'taken', 'skipped')),
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT uq_scheduled_dose_occurrence UNIQUE (schedule_id, scheduled_date)
    );
    CREATE INDEX ix_scheduled_doses_patient_date ON scheduled_doses(patient_id, scheduled_date);
    CREATE INDEX ix_scheduled_doses_medicine ON scheduled_doses(medicine_id);
    CREATE INDEX ix_scheduled_doses_schedule ON scheduled_doses(schedule_id);

    ALTER TABLE scheduled_doses ENABLE ROW LEVEL SECURITY;
    CREATE POLICY scheduled_doses_owner ON scheduled_doses
        USING (patient_id = {cur})
        WITH CHECK (patient_id = {cur});
    """.format(cur=CURRENT))

    op.execute("""
    DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'vf_app') THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON scheduled_doses TO vf_app;
      END IF;
    END $$;
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS scheduled_doses CASCADE")
