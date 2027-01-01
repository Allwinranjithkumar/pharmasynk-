"""PharmaSynk API. Every route except /api/status and /api/login needs a signed-in user."""
import csv
import io
import json
import os
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import List, Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, model_validator
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

import auth
import safety
from auth import User, current_user
from db import engine, init_db


@asynccontextmanager
async def lifespan(_app):
    init_db()
    if os.environ.get("DEMO_DATA", "").lower() == "true":
        import sample_data
        sample_data.load()
    yield


app = FastAPI(
    title="Pharmaceutical Care Support System API",
    description="Medication review support for teaching and demonstration. Not for clinical use.",
    lifespan=lifespan,
)
public = APIRouter(prefix="/api")
api = APIRouter(prefix="/api", dependencies=[Depends(current_user)])

# Only needed when the page is served from a different address than the API
origins = [o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "").split(",") if o.strip()]
if origins:
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(OperationalError)
async def database_down(_request, _exc):
    return JSONResponse({"detail": "The database is not available."}, status_code=503)


@app.exception_handler(safety.DrugDataMissing)
async def drug_data_missing(_request, _exc):
    return JSONResponse(
        {"detail": "No drug data is loaded, so nothing can be checked. Import the drug database first."},
        status_code=503,
    )


def record_change(conn, user: User, patient_id, record_type, record_id, action, before=None, after=None):
    conn.execute(text("""
        INSERT INTO change_history (user_id, user_name, patient_id, record_type, record_id, action, before_data, after_data)
        VALUES (:uid, :uname, :pid, :type, :rid, :action, :before, :after)
    """), {
        "uid": user.user_id, "uname": user.full_name, "pid": patient_id, "type": record_type, "rid": record_id,
        "action": action,
        "before": None if before is None else json.dumps(before, default=str),
        "after": None if after is None else json.dumps(after, default=str),
    })


def require_patient(conn, patient_id: int):
    row = conn.execute(
        text("SELECT * FROM patients WHERE patient_id = :id AND deleted_at IS NULL FOR UPDATE"), {"id": patient_id}
    ).mappings().fetchone()
    if not row:
        raise HTTPException(404, "Patient not found")
    return dict(row)


# table: (id column, name in the change history). Values never come from a request.
RECORDS = {
    "prescriptions": ("prescription_id", "prescription"),
    "pharmacotherapy_plans": ("plan_id", "care plan"),
    "patient_lab_results": ("lab_panel_id", "lab panel"),
    "discharge_summaries": ("summary_id", "discharge summary"),
}


def lock_record(conn, table: str, record_id: int) -> dict:
    column, label = RECORDS[table]
    row = conn.execute(
        text(f"SELECT * FROM {table} WHERE {column} = :id FOR UPDATE"), {"id": record_id}
    ).mappings().fetchone()
    if not row:
        raise HTTPException(404, f"{label.capitalize()} not found")
    return dict(row)


def delete_record(table: str, record_id: int, user: User) -> dict:
    """Delete a record. Its contents stay in the change history."""
    column, label = RECORDS[table]
    with engine.begin() as conn:
        before = lock_record(conn, table, record_id)
        conn.execute(text(f"DELETE FROM {table} WHERE {column} = :id"), {"id": record_id})
        record_change(conn, user, before["patient_id"], label, record_id, "deleted", before=before)
    return {"status": "deleted", "id": record_id}


def require_allergy_check(conn, patient_id: int, items: list[dict], override: str | None) -> str | None:
    """Stop a drug the patient is allergic to, unless the user gives a reason."""
    patient = require_patient(conn, patient_id)
    drugs, missing = safety.find_drugs(conn, items)
    # A drug that is not in the database can still be checked by its name
    drugs += [{"drugbank_id": None, "name": name} for name in missing]
    alerts = safety.check_allergies(conn, patient["allergy_status"], patient["allergies"], drugs)["alerts"]
    if not alerts:
        return None
    reason = (override or "").strip()
    if not reason:
        raise HTTPException(409, {"code": "allergy", "alerts": alerts})
    return reason


# --- Pydantic Models (Data Shapes) ---

class LoginRequest(BaseModel):
    username: str
    password: str

class CheckItem(BaseModel):
    name: str | None = None
    drugbank_id: str | None = None

class CheckRequest(BaseModel):
    patient_id: int
    drugs: List[CheckItem]

class Drug(BaseModel):
    drug_id: int | None = None 
    drugbank_id: str | None = None
    name: str
    dose: str | None = None
    frequency: str | None = None
    route: str | None = None
    bf_af: str | None = None
    time: str | None = None
    instructions: str | None = None

class InteractionResult(BaseModel):
    severity: str  # "not rated" unless the source of a rating is known
    severity_source: str | None = None
    drug_1_name: str
    drug_2_name: str
    description: str

class LabRelation(BaseModel):
    drug_name: str
    lab_test_name: str
    effect: str
    description: str

class AdrResponse(BaseModel):
    drug_name: str
    adr_term: str

class AllergyAlert(BaseModel):
    drug_name: str
    allergen: str
    match: Literal["same_drug", "same_group", "related_group"]
    detail: str

class AllergyResult(BaseModel):
    status: Literal["not_asked", "none_known", "recorded"]
    alerts: List[AllergyAlert]
    unmatched: List[str]  # allergies that could not be linked to a drug: check by hand

class CheckResult(BaseModel):
    interactions: List[InteractionResult]
    adrs: List[AdrResponse]
    lab_warnings: List[LabRelation]
    allergy: AllergyResult
    not_checked: List[str]

# --- History Models ---
class SocialHistory(BaseModel):
    alcohol: str | None = None
    smoker: str | None = None
    diet: str | None = None
    occupation: str | None = None

class PatientHistory(BaseModel):
    medical_history: str | None = None
    medication_history: str | None = None
    family_history: str | None = None
    social_history: SocialHistory

# --- Patient Profile Model ---
class PatientProfile(BaseModel):
    first_name: str | None = None
    last_name: str | None = None
    age: int | None = None
    sex: str | None = None
    weight_kg: float | None = None
    allergy_status: Literal["not_asked", "none_known", "recorded"]
    allergies: str | None = None
    diagnosis: str | None = None

    @model_validator(mode="after")
    def allergy_fields_agree(self):
        self.allergies = (self.allergies or "").strip() or None
        if self.allergy_status == "recorded" and not self.allergies:
            raise ValueError("List the allergies, or choose another allergy status.")
        if self.allergy_status != "recorded" and self.allergies:
            raise ValueError("Allergies are listed, so the allergy status must say so.")
        return self

# --- Care Plan & Snapshot Models ---
class CarePlanSnapshot(BaseModel):
    active_medications: List[dict] 
    interactions: List[InteractionResult]
    adrs: List[AdrResponse]
    lab_warnings: List[LabRelation]
    doctor_notes: str | None = None
    allergy: AllergyResult | None = None
    not_checked: List[str] = []
    checks_completed: bool = False  # False: an empty list means "not checked", not "nothing found"

class CarePlanData(BaseModel):
    plan_note: str
    snapshot_data: CarePlanSnapshot

class CarePlanResponse(BaseModel):
    plan_id: int
    created_at: datetime
    pharmacist_name: str
    plan_data: dict | None = None 

# --- Lab Panel Model ---
class LabPanelData(BaseModel):
    lab_data: dict

# --- Discharge Summary Models ---
class DischargeMedication(BaseModel):
    drug_name: str
    dose: str
    frequency: str
    time: str
    instruction: str

class DischargeSummaryData(BaseModel):
    diagnosis: str
    medication_list: List[DischargeMedication]
    general_instructions: str
    allergy_override: str | None = None

class DischargeSummaryResponse(DischargeSummaryData):
    summary_id: int
    created_at: datetime

# ------PATIENT ROSTER FORM-----

class PatientRosterItem(BaseModel):
    patient_id: int
    emr_patient_id: str
    first_name: str | None = None
    last_name: str | None = None
    age: int | None = None
    sex: str | None = None
    is_pinned: bool = False

# ------ADD PATIENT-------
class PatientCreate(BaseModel):
    first_name: str
    last_name: str
    age: int | None = None
    sex: str | None = None
    emr_id: str

# --- MODELS FOR PRESCRIPTION ---
class PrescriptionItem(BaseModel):
    date: str
    brand_name: str
    generic_name: str
    drugbank_id: str | None = None # Crucial for DDI checks later
    dose: str
    frequency: str
    route: str
    bf_af: str | None = None
    time: str
    instructions: str

class PrescriptionData(BaseModel):
    items: List[PrescriptionItem]
    doctor_notes: str | None = None
    allergy_override: str | None = None

class PrescriptionResponse(PrescriptionData):
    prescription_id: int
    created_at: datetime

#------DRUG MONOGRAPH MODELS------
class MonographData(BaseModel):
    # 1. General
    name: str
    description: str | None = None
    groups: str | None = None
    synonyms: str | None = None
    brand_names: str | None = None
    # 2. Clinical Pharmacology
    indication: str | None = None
    pharmacodynamics: str | None = None
    mechanism_of_action: str | None = None
    # 3. Pharmacokinetics
    absorption: str | None = None
    metabolism: str | None = None
    protein_binding: str | None = None
    half_life: str | None = None
    elimination_route: str | None = None
    # 4. Safety
    toxicity: str | None = None
    food_interactions: str | None = None
    # 5. Dosage/Products
    dosage_forms: str | None = None # Comma separated list for display
    # 6. Classification
    categories: str | None = None


# --- API Endpoints ---

@public.get("/status")
def read_status():
    """Public: lets the page say when it is showing made-up data."""
    with engine.connect() as conn:
        demo = conn.execute(text("SELECT EXISTS (SELECT 1 FROM drugs WHERE drugbank_id LIKE 'DEMO-%')")).scalar_one()
    return {"status": "ok", "demo": demo, "default_demo_login": demo and not os.environ.get("DEMO_PASSWORD")}

@public.post("/login")
def sign_in(data: LoginRequest, request: Request):
    token, user = auth.login(data.username, data.password, request.client.host if request.client else "")
    return {"token": token, "user": user}

@api.post("/logout")
def sign_out(request: Request):
    auth.logout(request.state.token)
    return {"status": "signed out"}

@api.get("/me", response_model=User)
def who_am_i(user: User = Depends(current_user)):
    return user

@api.get("/search-drugs", response_model=List[Drug])
def search_for_drugs(query: str):
    if not query or len(query) < 3:
        raise HTTPException(status_code=400, detail="Query too short")

    sql_query = text("SELECT drug_id, drugbank_id, name FROM drugs WHERE name ILIKE :query ORDER BY position(lower(:raw) in lower(name)), name LIMIT 20")
    with engine.connect() as conn:
        result = conn.execute(sql_query, {"query": f"%{query}%", "raw": query})
        drugs = result.fetchall()
    
    return [{"drug_id": d[0], "drugbank_id": d[1], "name": d[2]} for d in drugs]

@api.post("/check-prescription", response_model=CheckResult)
def check_prescription(request: CheckRequest):
    """Interactions, side effects, lab effects and allergies, in one answer that is complete or fails."""
    with engine.connect() as conn:
        try:
            return safety.check_prescription(conn, request.patient_id, [d.model_dump() for d in request.drugs])
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc


# --- Patient & History Endpoints ---

@api.post("/patients")
def create_new_patient(patient: PatientCreate, user: User = Depends(current_user)):
    with engine.begin() as conn:
        patient_id = conn.execute(text("""
            INSERT INTO patients (first_name, last_name, age, sex, emr_patient_id, is_pinned)
            VALUES (:first_name, :last_name, :age, :sex, :emr_id, false)
            ON CONFLICT (emr_patient_id) DO NOTHING
            RETURNING patient_id
        """), patient.model_dump()).scalar()
        if patient_id is None:
            raise HTTPException(400, "A patient with this IP/OP number already exists, or was removed earlier.")
        record_change(conn, user, patient_id, "patient", patient_id, "created", after=patient.model_dump())
    return {"status": "success", "patient_id": patient_id}

@api.get("/patient")
def get_patient_data(emr_id: str):
    """Found by IP/OP number, which may contain "/", so it is not part of the path."""
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT * FROM patients WHERE emr_patient_id = :id AND deleted_at IS NULL"), {"id": emr_id}
        ).mappings().fetchone()
    if not row:
        raise HTTPException(404, "No patient has this IP/OP number.")
    profile = {k: row[k] for k in PatientProfile.model_fields}
    return {
        "patient_id": row["patient_id"], "profile": profile,
        "history_data": row["history_data"], "social_data": row["social_data"],
    }

@api.put("/patient/{patient_id}/profile")
def update_patient_profile(patient_id: int, profile: PatientProfile, user: User = Depends(current_user)):
    after = profile.model_dump()
    with engine.begin() as conn:
        row = require_patient(conn, patient_id)
        conn.execute(text("""
            UPDATE patients SET first_name=:first_name, last_name=:last_name, age=:age, sex=:sex, weight_kg=:weight_kg,
                allergy_status=:allergy_status, allergies=:allergies, diagnosis=:diagnosis
            WHERE patient_id=:patient_id
        """), {**after, "patient_id": patient_id})
        record_change(conn, user, patient_id, "patient profile", patient_id, "updated",
                      before={k: row[k] for k in after}, after=after)
    return {"status": "success"}

@api.put("/patient/{patient_id}/history")
def update_patient_history(patient_id: int, history: PatientHistory, user: User = Depends(current_user)):
    history_data = history.model_dump(exclude={"social_history"})
    social_data = history.social_history.model_dump()
    with engine.begin() as conn:
        row = require_patient(conn, patient_id)
        conn.execute(
            text("UPDATE patients SET history_data=:h, social_data=:s WHERE patient_id=:id"),
            {"id": patient_id, "h": json.dumps(history_data), "s": json.dumps(social_data)},
        )
        record_change(conn, user, patient_id, "patient history", patient_id, "updated",
                      before={"history": row["history_data"], "social": row["social_data"]},
                      after={"history": history_data, "social": social_data})
    return {"status": "success"}

@api.get("/patient/{patient_id}/changes")
def get_changes(patient_id: int):
    """Who changed this patient's records, newest first."""
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT change_id, changed_at, user_name, record_type, record_id, action, before_data, after_data
            FROM change_history WHERE patient_id = :id ORDER BY change_id DESC LIMIT 200
        """), {"id": patient_id}).mappings().fetchall()
    return [dict(r) for r in rows]

# --- Care Plan Endpoints (Snapshot + Edit) ---

@api.post("/careplan/{patient_id}", response_model=CarePlanResponse)
def save_care_plan(patient_id: int, plan: CarePlanData, user: User = Depends(current_user)):
    data = plan.model_dump()
    with engine.begin() as conn:
        require_patient(conn, patient_id)
        row = conn.execute(text("""
            INSERT INTO pharmacotherapy_plans (patient_id, plan_data, pharmacist_name)
            VALUES (:pid, :data, :name) RETURNING plan_id, created_at
        """), {"pid": patient_id, "data": json.dumps(data), "name": user.full_name}).fetchone()
        record_change(conn, user, patient_id, "care plan", row[0], "created", after=data)
    return {"plan_id": row[0], "created_at": row[1], "pharmacist_name": user.full_name, "plan_data": data}

@api.put("/careplan/{plan_id}", response_model=CarePlanResponse)
def update_care_plan(plan_id: int, plan: CarePlanData, user: User = Depends(current_user)):
    data = plan.model_dump()
    with engine.begin() as conn:
        before = lock_record(conn, "pharmacotherapy_plans", plan_id)
        conn.execute(text("""
            UPDATE pharmacotherapy_plans SET plan_data=:data, pharmacist_name=:name, last_updated_at=NOW()
            WHERE plan_id=:id
        """), {"id": plan_id, "data": json.dumps(data), "name": user.full_name})
        record_change(conn, user, before["patient_id"], "care plan", plan_id, "updated",
                      before=before["plan_data"], after=data)
    return {"plan_id": plan_id, "created_at": before["created_at"], "pharmacist_name": user.full_name, "plan_data": data}

@api.get("/careplans/{patient_id}", response_model=List[CarePlanResponse])
def get_care_plans(patient_id: int):
    sql_query = text("SELECT plan_id, plan_data, pharmacist_name, created_at FROM pharmacotherapy_plans WHERE patient_id=:pid ORDER BY created_at DESC")
    with engine.connect() as conn:
        results = conn.execute(sql_query, {"pid": patient_id}).fetchall()
    
    plans = []
    for r in results:
        p_data = r[1]
        if isinstance(p_data, str): p_data = json.loads(p_data)
        plans.append({"plan_id": r[0], "plan_data": p_data, "pharmacist_name": r[2], "created_at": r[3]})
    return plans

# --- Lab Panel Endpoints ---

@api.post("/patient/{patient_id}/labs")
def save_lab_panel(patient_id: int, lab_panel: LabPanelData, user: User = Depends(current_user)):
    with engine.begin() as conn:
        require_patient(conn, patient_id)
        row = conn.execute(text("""
            INSERT INTO patient_lab_results (patient_id, lab_data) VALUES (:pid, :data)
            RETURNING lab_panel_id, created_at
        """), {"pid": patient_id, "data": json.dumps(lab_panel.lab_data)}).fetchone()
        record_change(conn, user, patient_id, "lab panel", row[0], "created", after=lab_panel.lab_data)
    return {"lab_panel_id": row[0], "created_at": row[1], "lab_data": lab_panel.lab_data}

@api.get("/patient/{patient_id}/labs", response_model=List[dict])
def get_lab_panels(patient_id: int):
    sql_query = text("SELECT lab_panel_id, lab_data, created_at FROM patient_lab_results WHERE patient_id=:pid ORDER BY created_at DESC")
    with engine.connect() as conn:
        results = conn.execute(sql_query, {"pid": patient_id}).fetchall()
    
    panels = []
    for r in results:
        l_data = r[1]
        if isinstance(l_data, str): l_data = json.loads(l_data)
        panels.append({"lab_panel_id": r[0], "lab_data": l_data, "created_at": r[2]})
    return panels

@api.put("/labs/{lab_panel_id}")
def update_lab_panel(lab_panel_id: int, lab_panel: LabPanelData, user: User = Depends(current_user)):
    with engine.begin() as conn:
        before = lock_record(conn, "patient_lab_results", lab_panel_id)
        conn.execute(text("UPDATE patient_lab_results SET lab_data = :data WHERE lab_panel_id = :id"),
                     {"id": lab_panel_id, "data": json.dumps(lab_panel.lab_data)})
        record_change(conn, user, before["patient_id"], "lab panel", lab_panel_id, "updated",
                      before=before["lab_data"], after=lab_panel.lab_data)
    return {"lab_panel_id": lab_panel_id, "created_at": before["created_at"], "lab_data": lab_panel.lab_data}

# --- Discharge Summary Endpoints ---

def discharge_check_items(summary: DischargeSummaryData) -> list[dict]:
    return [{"name": m.drug_name} for m in summary.medication_list if m.drug_name.strip()]

@api.post("/patient/{patient_id}/discharge", response_model=DischargeSummaryResponse)
def save_discharge_summary(patient_id: int, summary: DischargeSummaryData, user: User = Depends(current_user)):
    data = summary.model_dump()
    with engine.begin() as conn:
        data["allergy_override"] = require_allergy_check(
            conn, patient_id, discharge_check_items(summary), summary.allergy_override)
        row = conn.execute(text("""
            INSERT INTO discharge_summaries (patient_id, diagnosis, medication_list, general_instructions, allergy_override)
            VALUES (:pid, :diagnosis, :meds, :general_instructions, :allergy_override) RETURNING summary_id, created_at
        """), {**data, "pid": patient_id, "meds": json.dumps(data["medication_list"])}).fetchone()
        record_change(conn, user, patient_id, "discharge summary", row[0], "created", after=data)
    return {**data, "summary_id": row[0], "created_at": row[1]}

@api.get("/patient/{patient_id}/discharge_history", response_model=List[DischargeSummaryResponse])
def get_discharge_history(patient_id: int):
    sql_query = text("""
        SELECT summary_id, diagnosis, medication_list, general_instructions, created_at, allergy_override
        FROM discharge_summaries
        WHERE patient_id = :patient_id
        ORDER BY created_at DESC
    """)
    
    with engine.connect() as conn:
        results = conn.execute(sql_query, {"patient_id": patient_id}).fetchall()
    
    history = []
    for r in results:
        meds_data = r[2]
        if isinstance(meds_data, str):
            meds_data = json.loads(meds_data)
            
        history.append({
            "summary_id": r[0],
            "diagnosis": r[1],
            "medication_list": meds_data,
            "general_instructions": r[3],
            "created_at": r[4],
            "allergy_override": r[5],
        })
    return history

@api.put("/discharge/{summary_id}", response_model=DischargeSummaryResponse)
def update_discharge_summary(summary_id: int, summary: DischargeSummaryData, user: User = Depends(current_user)):
    data = summary.model_dump()
    with engine.begin() as conn:
        before = lock_record(conn, "discharge_summaries", summary_id)
        data["allergy_override"] = require_allergy_check(
            conn, before["patient_id"], discharge_check_items(summary), summary.allergy_override)
        conn.execute(text("""
            UPDATE discharge_summaries SET diagnosis = :diagnosis, medication_list = :meds,
                general_instructions = :general_instructions, allergy_override = :allergy_override
            WHERE summary_id = :id
        """), {**data, "id": summary_id, "meds": json.dumps(data["medication_list"])})
        record_change(conn, user, before["patient_id"], "discharge summary", summary_id, "updated",
                      before=before, after=data)
    return {**data, "summary_id": summary_id, "created_at": before["created_at"]}

# --- CSV Export Endpoint ---

ALLERGY_LABELS = {"not_asked": "Not asked", "none_known": "None known"}

def csv_safe(value):
    """Stop spreadsheets from running text that looks like a formula."""
    text_value = "" if value is None else str(value).replace("\r", " ").replace("\n", " ")
    return f"'{text_value}" if text_value[:1] in ("=", "+", "-", "@", "\t") else text_value

@api.get("/export/patients/csv")
def export_patients_csv():
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT p.*, plan.plan_data, dis.diagnosis AS discharge_diagnosis, lab.created_at AS last_lab
            FROM patients p
            LEFT JOIN LATERAL (SELECT plan_data FROM pharmacotherapy_plans x
                WHERE x.patient_id = p.patient_id ORDER BY created_at DESC LIMIT 1) plan ON TRUE
            LEFT JOIN LATERAL (SELECT diagnosis FROM discharge_summaries x
                WHERE x.patient_id = p.patient_id ORDER BY created_at DESC LIMIT 1) dis ON TRUE
            LEFT JOIN LATERAL (SELECT created_at FROM patient_lab_results x
                WHERE x.patient_id = p.patient_id ORDER BY created_at DESC LIMIT 1) lab ON TRUE
            WHERE p.deleted_at IS NULL ORDER BY p.patient_id
        """)).mappings().fetchall()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Patient ID", "First Name", "Last Name", "Age", "Sex", "IP/OP Number", "Allergies",
        "Active Medications (From Care Plan)", "Latest Diagnosis", "Latest Care Plan Note", "Last Lab Date",
    ])
    for r in rows:
        plan = r["plan_data"] or {}
        if isinstance(plan, str):
            plan = json.loads(plan)
        meds = (plan.get("snapshot_data") or {}).get("active_medications") or []
        writer.writerow([csv_safe(v) for v in (
            r["patient_id"], r["first_name"], r["last_name"], r["age"], r["sex"], r["emr_patient_id"],
            ALLERGY_LABELS.get(r["allergy_status"], r["allergies"]),
            "; ".join(m.get("name") or "Unknown" for m in meds) or "None",
            r["discharge_diagnosis"] or r["diagnosis"] or "N/A",
            plan.get("plan_note") or plan.get("p") or "N/A",
            r["last_lab"] or "None",
        )])
    return StreamingResponse(
        iter([output.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=patient_roster_full.csv"},
    )

# --- DELETE ENDPOINTS ---

@api.delete("/careplan/{plan_id}")
def delete_care_plan(plan_id: int, user: User = Depends(current_user)):
    return delete_record("pharmacotherapy_plans", plan_id, user)

@api.delete("/labs/{lab_panel_id}")
def delete_lab_panel(lab_panel_id: int, user: User = Depends(current_user)):
    return delete_record("patient_lab_results", lab_panel_id, user)

@api.delete("/discharge/{summary_id}")
def delete_discharge_summary(summary_id: int, user: User = Depends(current_user)):
    return delete_record("discharge_summaries", summary_id, user)

@api.delete("/prescription/{prescription_id}")
def delete_prescription(prescription_id: int, user: User = Depends(current_user)):
    return delete_record("prescriptions", prescription_id, user)

# ---------PATIENT ROSTER FORM ENDPOINTS--------

@api.get("/patients", response_model=List[PatientRosterItem])
def get_patient_roster():
    sql_query = text("""
        SELECT patient_id, emr_patient_id, first_name, last_name, age, sex, is_pinned
        FROM patients WHERE deleted_at IS NULL
        ORDER BY is_pinned DESC, last_name, first_name
    """)
    with engine.connect() as conn:
        results = conn.execute(sql_query).fetchall()

    return [
        {
            "patient_id": r[0],
            "emr_patient_id": r[1],
            "first_name": r[2],
            "last_name": r[3],
            "age": r[4],
            "sex": r[5],
            "is_pinned": r[6] if r[6] is not None else False 
        } for r in results
    ]

@api.delete("/patient/{patient_id}")
def delete_patient(patient_id: int, user: User = Depends(current_user)):
    """Takes the patient off the roster. The records are kept and can be restored."""
    with engine.begin() as conn:
        require_patient(conn, patient_id)
        conn.execute(text("UPDATE patients SET deleted_at = now() WHERE patient_id = :id"), {"id": patient_id})
        record_change(conn, user, patient_id, "patient", patient_id, "deleted")
    return {"status": "deleted", "patient_id": patient_id}

@api.post("/patient/{patient_id}/restore")
def restore_patient(patient_id: int, user: User = Depends(current_user)):
    with engine.begin() as conn:
        restored = conn.execute(text("""
            UPDATE patients SET deleted_at = NULL WHERE patient_id = :id AND deleted_at IS NOT NULL
        """), {"id": patient_id}).rowcount
        if not restored:
            raise HTTPException(404, "No removed patient has this id.")
        record_change(conn, user, patient_id, "patient", patient_id, "restored")
    return {"status": "restored", "patient_id": patient_id}

# --- COMPLETE PRESCRIPTION ENDPOINTS ---

def prescription_check_items(data: PrescriptionData) -> list[dict]:
    return [{"name": i.generic_name, "drugbank_id": i.drugbank_id} for i in data.items]

@api.post("/patient/{patient_id}/prescription", response_model=PrescriptionResponse)
def save_prescription(patient_id: int, data: PrescriptionData, user: User = Depends(current_user)):
    after = data.model_dump()
    with engine.begin() as conn:
        after["allergy_override"] = require_allergy_check(
            conn, patient_id, prescription_check_items(data), data.allergy_override)
        row = conn.execute(text("""
            INSERT INTO prescriptions (patient_id, data, doctor_notes, allergy_override)
            VALUES (:pid, :data, :notes, :override) RETURNING prescription_id, created_at
        """), {"pid": patient_id, "data": json.dumps(after["items"]), "notes": data.doctor_notes or "",
               "override": after["allergy_override"]}).fetchone()
        record_change(conn, user, patient_id, "prescription", row[0], "created", after=after)
    return {**after, "prescription_id": row[0], "created_at": row[1]}

@api.put("/prescription/{prescription_id}", response_model=PrescriptionResponse)
def update_prescription(prescription_id: int, data: PrescriptionData, user: User = Depends(current_user)):
    after = data.model_dump()
    with engine.begin() as conn:
        before = lock_record(conn, "prescriptions", prescription_id)
        after["allergy_override"] = require_allergy_check(
            conn, before["patient_id"], prescription_check_items(data), data.allergy_override)
        conn.execute(text("""
            UPDATE prescriptions SET data = :data, doctor_notes = :notes, allergy_override = :override
            WHERE prescription_id = :id
        """), {"id": prescription_id, "data": json.dumps(after["items"]), "notes": data.doctor_notes or "",
               "override": after["allergy_override"]})
        record_change(conn, user, before["patient_id"], "prescription", prescription_id, "updated",
                      before={"items": before["data"], "doctor_notes": before["doctor_notes"],
                              "allergy_override": before["allergy_override"]}, after=after)
    return {**after, "prescription_id": prescription_id, "created_at": before["created_at"]}

@api.get("/patient/{patient_id}/prescription_history", response_model=List[PrescriptionResponse])
def get_prescription_history(patient_id: int):
    sql_query = text("SELECT prescription_id, data, doctor_notes, created_at, allergy_override FROM prescriptions WHERE patient_id = :pid ORDER BY created_at DESC")
    with engine.connect() as conn:
        results = conn.execute(sql_query, {"pid": patient_id}).fetchall()
    history = []
    for r in results:
        items = r[1]
        if isinstance(items, str): items = json.loads(items)
        history.append({"prescription_id": r[0], "created_at": r[3], "items": items, "doctor_notes": r[2],
                        "allergy_override": r[4]})
    return history

#-------DRUG MONOGRAPH ENDPOINTS-------
@api.get("/drug/{drugbank_id}/monograph", response_model=MonographData)
def get_drug_monograph(drugbank_id: str):
    with engine.connect() as conn:
        row = conn.execute(text("""
            SELECT *, route_of_elimination AS elimination_route FROM drugs WHERE drugbank_id = :id
        """), {"id": drugbank_id}).mappings().fetchone()
    if not row:
        raise HTTPException(404, "This drug is not in the database.")
    return {field: row[field] for field in MonographData.model_fields}


app.include_router(public)
app.include_router(api)

# In the Docker image the built page sits next to the API
_page = Path(os.environ.get("FRONTEND_DIST", Path(__file__).parent / "static"))
if _page.is_dir():
    app.mount("/", StaticFiles(directory=_page, html=True))
