-- Run on every start. Safe to repeat, and upgrades databases made by older versions.

CREATE TABLE IF NOT EXISTS drugs (
    drug_id SERIAL PRIMARY KEY,
    drugbank_id TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    description TEXT
);
ALTER TABLE drugs
    ADD COLUMN IF NOT EXISTS groups TEXT,
    ADD COLUMN IF NOT EXISTS synonyms TEXT,
    ADD COLUMN IF NOT EXISTS brand_names TEXT,
    ADD COLUMN IF NOT EXISTS indication TEXT,
    ADD COLUMN IF NOT EXISTS pharmacodynamics TEXT,
    ADD COLUMN IF NOT EXISTS mechanism_of_action TEXT,
    ADD COLUMN IF NOT EXISTS affected_organisms TEXT,
    ADD COLUMN IF NOT EXISTS absorption TEXT,
    ADD COLUMN IF NOT EXISTS volume_of_distribution TEXT,
    ADD COLUMN IF NOT EXISTS protein_binding TEXT,
    ADD COLUMN IF NOT EXISTS metabolism TEXT,
    ADD COLUMN IF NOT EXISTS route_of_elimination TEXT,
    ADD COLUMN IF NOT EXISTS half_life TEXT,
    ADD COLUMN IF NOT EXISTS clearance TEXT,
    ADD COLUMN IF NOT EXISTS toxicity TEXT,
    ADD COLUMN IF NOT EXISTS food_interactions TEXT,
    ADD COLUMN IF NOT EXISTS fda_label TEXT,
    ADD COLUMN IF NOT EXISTS state TEXT,
    ADD COLUMN IF NOT EXISTS categories TEXT,
    ADD COLUMN IF NOT EXISTS dosage_forms TEXT,
    ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP;
CREATE INDEX IF NOT EXISTS idx_drugs_name ON drugs (lower(name));

CREATE TABLE IF NOT EXISTS interactions (
    id SERIAL PRIMARY KEY,
    drugbank_id_1 TEXT NOT NULL,
    drugbank_id_2 TEXT NOT NULL,
    severity TEXT,
    description TEXT
);
-- Where a severity rating came from. Ratings without a source are shown as "not rated":
-- older versions guessed them from words in the description.
ALTER TABLE interactions ADD COLUMN IF NOT EXISTS severity_source TEXT;
ALTER TABLE interactions ALTER COLUMN severity DROP NOT NULL;
CREATE INDEX IF NOT EXISTS idx_interactions_1 ON interactions (drugbank_id_1);
CREATE INDEX IF NOT EXISTS idx_interactions_2 ON interactions (drugbank_id_2);

CREATE TABLE IF NOT EXISTS adverse_reactions (
    drugbank_id TEXT NOT NULL,
    adr_term TEXT NOT NULL,
    incidence_percent NUMERIC
);
CREATE INDEX IF NOT EXISTS idx_adr_drug ON adverse_reactions (drugbank_id);

CREATE TABLE IF NOT EXISTS drug_lab_relations (
    drugbank_id TEXT NOT NULL,
    lab_test_name TEXT NOT NULL,
    effect TEXT,
    description TEXT
);
CREATE INDEX IF NOT EXISTS idx_lab_drug ON drug_lab_relations (drugbank_id);

CREATE TABLE IF NOT EXISTS patients (
    patient_id SERIAL PRIMARY KEY,
    emr_patient_id TEXT UNIQUE NOT NULL,
    first_name TEXT,
    last_name TEXT,
    age INTEGER,
    sex TEXT,
    weight_kg NUMERIC,
    allergies TEXT,
    diagnosis TEXT,
    history_data JSONB,
    social_data JSONB,
    is_pinned BOOLEAN DEFAULT FALSE
);
-- Removed patients keep their records and can be restored.
ALTER TABLE patients ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMP;

-- "No known allergies" and "nobody has asked yet" are different facts.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = current_schema() AND table_name = 'patients' AND column_name = 'allergy_status'
    ) THEN
        ALTER TABLE patients ADD COLUMN allergy_status TEXT NOT NULL DEFAULT 'not_asked'
            CHECK (allergy_status IN ('not_asked', 'none_known', 'recorded'));
        -- Older versions had two separate allergy fields. Keep the text of both.
        UPDATE patients SET allergies = concat_ws('; ',
            NULLIF(btrim(allergies), ''),
            CASE WHEN lower(btrim(history_data::jsonb ->> 'allergies')) IS DISTINCT FROM lower(btrim(allergies))
                 THEN NULLIF(btrim(history_data::jsonb ->> 'allergies'), '') END);
        UPDATE patients SET allergy_status = CASE
            WHEN COALESCE(btrim(allergies), '') = '' THEN 'not_asked'
            WHEN lower(btrim(allergies, ' .')) IN
                ('nka', 'nkda', 'none', 'nil', 'no', 'none known', 'no known allergies', 'no known drug allergies') THEN 'none_known'
            ELSE 'recorded' END;
        UPDATE patients SET allergies = NULL WHERE allergy_status <> 'recorded';
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS prescriptions (
    prescription_id SERIAL PRIMARY KEY,
    patient_id INTEGER NOT NULL REFERENCES patients (patient_id),
    data JSONB NOT NULL,
    doctor_notes TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT now()
);
-- Why a drug was prescribed in spite of an allergy warning
ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS allergy_override TEXT;
CREATE INDEX IF NOT EXISTS idx_prescriptions_patient ON prescriptions (patient_id);

CREATE TABLE IF NOT EXISTS pharmacotherapy_plans (
    plan_id SERIAL PRIMARY KEY,
    patient_id INTEGER NOT NULL REFERENCES patients (patient_id),
    plan_data JSONB,
    pharmacist_name TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT now(),
    last_updated_at TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_plans_patient ON pharmacotherapy_plans (patient_id);

CREATE TABLE IF NOT EXISTS patient_lab_results (
    lab_panel_id SERIAL PRIMARY KEY,
    patient_id INTEGER NOT NULL REFERENCES patients (patient_id),
    lab_data JSONB,
    created_at TIMESTAMP NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_labs_patient ON patient_lab_results (patient_id);

CREATE TABLE IF NOT EXISTS discharge_summaries (
    summary_id SERIAL PRIMARY KEY,
    patient_id INTEGER NOT NULL REFERENCES patients (patient_id),
    diagnosis TEXT,
    medication_list JSONB,
    general_instructions TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT now()
);
ALTER TABLE discharge_summaries ADD COLUMN IF NOT EXISTS allergy_override TEXT;
CREATE INDEX IF NOT EXISTS idx_discharge_patient ON discharge_summaries (patient_id);

CREATE TABLE IF NOT EXISTS users (
    user_id SERIAL PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    expires_at TIMESTAMP NOT NULL
);

-- Who created, changed or deleted what, with the contents before and after.
-- The application only ever adds rows here.
CREATE TABLE IF NOT EXISTS change_history (
    change_id BIGSERIAL PRIMARY KEY,
    changed_at TIMESTAMP NOT NULL DEFAULT now(),
    user_id INTEGER REFERENCES users (user_id),
    user_name TEXT NOT NULL,
    patient_id INTEGER,
    record_type TEXT NOT NULL,
    record_id INTEGER NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('created', 'updated', 'deleted', 'restored')),
    before_data JSONB,
    after_data JSONB
);
CREATE INDEX IF NOT EXISTS idx_changes_patient ON change_history (patient_id, changed_at DESC);
