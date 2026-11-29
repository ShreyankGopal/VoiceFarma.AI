"""Initial schema with Row-Level Security.

Revision ID: 0001_initial
Runs as the table-owner role (vf_owner). The runtime role `vf_app` is a
non-owner, non-superuser role, so RLS policies always apply to it.
"""
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

PATIENT_TABLES = ["prescriptions", "medicines", "medication_schedules", "intake_records", "reminders", "voice_queries"]
CURRENT = "NULLIF(current_setting('app.patient_id', true), '')::uuid"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE patients (
        id uuid PRIMARY KEY,
        phone varchar(20) NOT NULL UNIQUE,
        name varchar(120),
        age integer CHECK (age IS NULL OR (age > 0 AND age < 130)),
        language varchar(5) NOT NULL DEFAULT 'en',
        medical_history text,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE TABLE otp_challenges (
        id serial PRIMARY KEY,
        phone varchar(20) NOT NULL,
        code_hash varchar(64) NOT NULL,
        expires_at timestamptz NOT NULL,
        attempts integer NOT NULL DEFAULT 0,
        consumed boolean NOT NULL DEFAULT false,
        created_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE INDEX ix_otp_phone ON otp_challenges(phone);
    CREATE TABLE prescriptions (
        id uuid PRIMARY KEY,
        patient_id uuid NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
        status varchar(16) NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','verified')),
        source varchar(16) NOT NULL DEFAULT 'sarvam',
        doctor_name varchar(160),
        hospital_name varchar(200),
        prescription_date varchar(40),
        image_path varchar(300),
        extraction jsonb,
        created_at timestamptz NOT NULL DEFAULT now(),
        verified_at timestamptz
    );
    CREATE INDEX ix_prescriptions_patient ON prescriptions(patient_id);
    CREATE TABLE medicines (
        id uuid PRIMARY KEY,
        patient_id uuid NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
        prescription_id uuid NOT NULL REFERENCES prescriptions(id) ON DELETE CASCADE,
        name varchar(160) NOT NULL,
        dosage varchar(120) NOT NULL,
        frequency varchar(120),
        duration_text varchar(80),
        duration_days integer CHECK (duration_days IS NULL OR duration_days > 0),
        food_instruction varchar(120),
        slots varchar(16)[] NOT NULL,
        units_per_dose integer NOT NULL DEFAULT 1 CHECK (units_per_dose > 0),
        stock_quantity integer NOT NULL DEFAULT 0 CHECK (stock_quantity >= 0),
        start_date date NOT NULL DEFAULT current_date,
        active boolean NOT NULL DEFAULT true,
        created_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE INDEX ix_medicines_patient ON medicines(patient_id);
    CREATE TABLE medication_schedules (
        id uuid PRIMARY KEY,
        patient_id uuid NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
        medicine_id uuid NOT NULL REFERENCES medicines(id) ON DELETE CASCADE,
        slot varchar(16) NOT NULL CHECK (slot IN ('morning','afternoon','evening','night')),
        time_of_day time NOT NULL,
        active boolean NOT NULL DEFAULT true
    );
    CREATE INDEX ix_schedules_patient ON medication_schedules(patient_id);
    CREATE TABLE intake_records (
        id uuid PRIMARY KEY,
        patient_id uuid NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
        schedule_id uuid NOT NULL REFERENCES medication_schedules(id) ON DELETE CASCADE,
        medicine_id uuid NOT NULL REFERENCES medicines(id) ON DELETE CASCADE,
        scheduled_date date NOT NULL,
        status varchar(10) NOT NULL CHECK (status IN ('taken','skipped')),
        recorded_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT uq_intake_schedule_date UNIQUE (schedule_id, scheduled_date)
    );
    CREATE INDEX ix_intake_patient_date ON intake_records(patient_id, scheduled_date);
    CREATE TABLE reminders (
        id uuid PRIMARY KEY,
        patient_id uuid NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
        schedule_id uuid NOT NULL REFERENCES medication_schedules(id) ON DELETE CASCADE,
        time_of_day time NOT NULL,
        channel varchar(16) NOT NULL DEFAULT 'local',
        enabled boolean NOT NULL DEFAULT true
    );
    CREATE TABLE voice_queries (
        id uuid PRIMARY KEY,
        patient_id uuid NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
        language varchar(5) NOT NULL,
        question_original text NOT NULL,
        question_english text,
        answer_text text NOT NULL,
        needs_confirmation boolean NOT NULL DEFAULT false,
        mock boolean NOT NULL DEFAULT false,
        created_at timestamptz NOT NULL DEFAULT now()
    );
    """)

    # --- Row-Level Security -------------------------------------------------
    op.execute("ALTER TABLE patients ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY patient_self ON patients USING (id = {CURRENT}) WITH CHECK (id = {CURRENT})")
    for t in PATIENT_TABLES:
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY {t}_owner ON {t} USING (patient_id = {CURRENT}) WITH CHECK (patient_id = {CURRENT})")

    # Login lookup by phone happens before a patient context exists. This
    # SECURITY DEFINER function (owned by vf_owner) returns only the id.
    op.execute("""
    CREATE FUNCTION vf_patient_id_by_phone(p_phone text) RETURNS uuid
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS
    $$ SELECT id FROM patients WHERE phone = p_phone $$;
    REVOKE ALL ON FUNCTION vf_patient_id_by_phone(text) FROM PUBLIC;
    """)

    # --- Grants for the runtime role ---------------------------------------
    op.execute("""
    DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'vf_app') THEN
        GRANT USAGE ON SCHEMA public TO vf_app;
        GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO vf_app;
        GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO vf_app;
        GRANT EXECUTE ON FUNCTION vf_patient_id_by_phone(text) TO vf_app;
      END IF;
    END $$;
    """)


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS vf_patient_id_by_phone(text)")
    for t in ["voice_queries", "reminders", "intake_records", "medication_schedules", "medicines",
              "prescriptions", "otp_challenges", "patients"]:
        op.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
