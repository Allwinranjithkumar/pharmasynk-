"""Made-up drugs and patients for demonstrations. None of this is medical information.

The drug names, effects and people are invented. Only the group names (such as
"Penicillins") are real, so that the allergy check has something to work with.
"""
import json
import os

from sqlalchemy import text

from auth import save_user
from db import engine

SOURCE = "Made-up demo rating"
NOTE = "Made-up demo drug. Not a real medicine."

# (id, name, category, side effects, lab effects)
DRUGS = [
    ("01", "Demoxicillin", "Penicillins", ["Rash", "Nausea"], []),
    ("02", "Samplicillin", "Penicillins", ["Diarrhoea"], []),
    ("03", "Cefademo", "Cephalosporins", ["Nausea"], []),
    ("04", "Testapenem", "Carbapenems", ["Headache"], [("ALT/SGPT", "increase")]),
    ("05", "Sulfademo", "Sulfonamides", ["Rash"], [("Potassium", "increase")]),
    ("06", "Painofen", "Anti-Inflammatory Agents, Non-Steroidal", ["Stomach pain"], [("Creatinine", "increase")]),
    ("07", "Mockprofen", "Anti-Inflammatory Agents, Non-Steroidal", ["Heartburn"], []),
    ("08", "Opidemo", "Opioids", ["Sleepiness", "Constipation"], []),
    ("09", "Examplomycin", "Macrolides", ["Nausea"], []),
    ("10", "Mockfloxacin", "Quinolones", ["Dizziness"], [("FBS", "decrease")]),
    ("11", "Democycline", "Tetracyclines", ["Sun sensitivity"], []),
    ("12", "Trialmicin", "Aminoglycosides", ["Ringing in the ears"], [("Creatinine", "increase")]),
    ("13", "Pretendopril", "Angiotensin-Converting Enzyme Inhibitors", ["Dry cough"], [("Potassium", "increase")]),
    ("14", "Samplastatin", "Hydroxymethylglutaryl-CoA Reductase Inhibitors", ["Muscle ache"], [("CK Total", "increase")]),
    ("15", "Mockfarin", "Anticoagulants", ["Bruising"], []),
    ("16", "Demoformin", "Blood Glucose Lowering Agents", ["Nausea"], [("FBS", "decrease")]),
    ("17", "Testolol", "Adrenergic beta-Antagonists", ["Tiredness"], []),
    ("18", "Fakedipine", "Calcium Channel Blockers", ["Ankle swelling"], []),
    ("19", "Placebosemide", "Diuretics", ["Thirst"], [("Potassium", "decrease"), ("Sodium", "decrease")]),
    ("20", "Mockprazole", "Proton Pump Inhibitors", ["Headache"], []),
    ("21", "Sertrademo", "Antidepressive Agents", ["Dry mouth"], [("Sodium", "decrease")]),
    ("22", "Examplazepam", "Benzodiazepines", ["Sleepiness"], []),
    ("23", "Trialsone", "Glucocorticoids", ["Increased appetite"], [("FBS", "increase")]),
    ("24", "Demothyroxine", "Thyroid Hormones", ["Fast heartbeat"], []),
]
# (drug, drug, rating or None when unrated, text)
INTERACTIONS = [
    ("06", "15", "major", "may add to each other's made-up bleeding effect"),
    ("07", "15", "major", "may add to each other's made-up bleeding effect"),
    ("09", "14", "contraindicated", "must not be combined in this demo"),
    ("05", "15", "major", "may raise the made-up level of Mockfarin"),
    ("05", "13", "moderate", "may both raise potassium in this demo"),
    ("06", "13", "moderate", "may reduce the made-up effect of Pretendopril"),
    ("13", "19", "moderate", "may lower blood pressure together in this demo"),
    ("08", "22", "major", "may add to each other's made-up sleepiness"),
    ("16", "23", "moderate", "may work against each other in this demo"),
    ("15", "20", "minor", "have a small made-up effect on each other"),
    ("15", "21", None, "have an interaction that nobody has rated"),
    ("10", "23", None, "have an interaction that nobody has rated"),
    ("17", "18", None, "have an interaction that nobody has rated"),
]
# (first, last, age, sex, weight, allergy status, allergies, diagnosis)
PATIENTS = [
    ("Asha", "Sample", 54, "Female", 62, "recorded", "Penicillin (rash)", "High blood pressure"),
    ("Bala", "Example", 67, "Male", 71, "none_known", None, "Type 2 diabetes"),
    ("Chitra", "Testcase", 45, "Female", 58, "not_asked", None, "Chest infection"),
    ("Dev", "Mockson", 72, "Male", 80, "recorded", "Sulfa drugs", "Irregular heartbeat"),
    ("Esha", "Demo", 33, "Female", 55, "recorded", "Painofen", "Migraine"),
    ("Farid", "Placeholder", 60, "Male", 77, "recorded", "Peanuts, latex", "High cholesterol"),
    ("Gita", "Specimen", 29, "Female", 49, "none_known", None, "Asthma"),
    ("Hari", "Trial", 81, "Male", 64, "not_asked", None, "Heart failure"),
    ("Indu", "Pretend", 50, "Female", 69, "recorded", "Cephalosporins", "Urinary infection"),
    ("Jai", "Fictional", 41, "Male", 85, "none_known", None, "Back pain"),
    ("Kala", "Madeup", 63, "Female", 60, "recorded", "Statins (muscle pain)", "High cholesterol"),
    ("Latif", "Imagined", 57, "Male", 74, "not_asked", None, "Stomach ulcer"),
    ("Mala", "Invented", 38, "Female", 53, "none_known", None, "Thyroid disorder"),
    ("Naveen", "Dummy", 48, "Male", 90, "recorded", "Opioids", "Knee replacement"),
    ("Oviya", "Sampleton", 26, "Female", 51, "none_known", None, "Skin infection"),
    ("Prem", "Testman", 70, "Male", 66, "recorded", "Samplicillin", "Pneumonia"),
    ("Qadir", "Mockery", 59, "Male", 78, "not_asked", None, "Kidney disease"),
    ("Rani", "Exemplar", 65, "Female", 57, "none_known", None, "Arthritis"),
    ("Siva", "Standin", 44, "Male", 72, "recorded", "Dust", "Depression"),
    ("Tara", "Notreal", 36, "Female", 61, "none_known", None, "Anxiety"),
]


def demo_id(number: str) -> str:
    return f"DEMO-{number}"


def load() -> bool:
    """Fill an EMPTY database. Returns False and changes nothing if any drug or patient exists."""
    with engine.begin() as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(727275)"))
        if conn.execute(text("SELECT EXISTS (SELECT 1 FROM drugs) OR EXISTS (SELECT 1 FROM patients)")).scalar_one():
            return False

        names = {number: name for number, name, *_ in DRUGS}
        for number, name, category, adrs, labs in DRUGS:
            conn.execute(text("""
                INSERT INTO drugs (drugbank_id, name, description, groups, categories, dosage_forms, indication)
                VALUES (:id, :name, :note, 'demo', :category, 'Tablet (made-up strength)', :note)
            """), {"id": demo_id(number), "name": name, "note": NOTE, "category": category})
            for term in adrs:
                conn.execute(text("INSERT INTO adverse_reactions (drugbank_id, adr_term) VALUES (:id, :term)"),
                             {"id": demo_id(number), "term": term})
            for test, effect in labs:
                conn.execute(text("""
                    INSERT INTO drug_lab_relations (drugbank_id, lab_test_name, effect, description)
                    VALUES (:id, :test, :effect, 'Made-up demo effect.')
                """), {"id": demo_id(number), "test": test, "effect": effect})
        for a, b, severity, description in INTERACTIONS:
            conn.execute(text("""
                INSERT INTO interactions (drugbank_id_1, drugbank_id_2, severity, severity_source, description)
                VALUES (:a, :b, :severity, :source, :description)
            """), {"a": demo_id(a), "b": demo_id(b), "severity": severity, "source": SOURCE if severity else None,
                   "description": f"{names[a]} and {names[b]} {description}."})
        for index, (first, last, age, sex, weight, status, allergies, diagnosis) in enumerate(PATIENTS, 1):
            conn.execute(text("""
                INSERT INTO patients (emr_patient_id, first_name, last_name, age, sex, weight_kg, allergy_status,
                                      allergies, diagnosis, history_data, social_data)
                VALUES (:emr, :first, :last, :age, :sex, :weight, :status, :allergies, :diagnosis, :history, :social)
            """), {"emr": f"DEMO-{index:03}", "first": first, "last": last, "age": age, "sex": sex, "weight": weight,
                   "status": status, "allergies": allergies, "diagnosis": diagnosis,
                   "history": json.dumps({"medical_history": "Made-up patient for demonstrations."}),
                   "social": json.dumps({"alcohol": "N", "smoker": "N", "diet": "veg", "occupation": ""})})
        # Only ever created together with made-up data, so it never opens real records
        save_user(conn, "demo", "Demo Pharmacist", os.environ.get("DEMO_PASSWORD") or "demo-pharmacist")
    return True
