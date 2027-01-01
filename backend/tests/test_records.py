"""Login, change history, patient records, older databases and the DrugBank import."""
import csv
import io
import zipfile

import pytest
from sqlalchemy import text

import main

RX = {"items": [{"date": "2027-01-01", "brand_name": "", "generic_name": "Testolol", "dose": "1", "frequency": "1",
                 "route": "PO", "time": "", "instructions": ""}], "doctor_notes": "first"}


def test_every_route_needs_a_login(anonymous):
    assert anonymous.get("/api/status").json() == {"status": "ok", "demo": True, "default_demo_login": True}
    for route in main.api.routes:
        path = route.path.replace("{", "").replace("}", "")
        for method in route.methods:
            assert anonymous.request(method, path).status_code == 401, (method, path)


def test_login_and_logout(client, anonymous):
    assert client.get("/api/me").json()["full_name"] == "Demo Pharmacist"
    client.post("/api/logout")
    assert client.get("/api/me").status_code == 401


def test_wrong_passwords_are_limited(anonymous):
    attempt = lambda password: anonymous.post("/api/login", json={"username": "demo", "password": password}).status_code
    assert [attempt("nope") for _ in range(10)] == [401] * 10
    assert attempt("demo-pharmacist") == 429


def test_passwords_and_tokens_are_not_stored(client, database):
    token = client.headers["Authorization"].split()[1]
    with database.connect() as conn:
        stored = str(conn.execute(text("SELECT * FROM users, sessions")).fetchall())
    assert token not in stored and "demo-pharmacist" not in stored


def test_mistyped_patient_number_creates_nobody(client):
    before = len(client.get("/api/patients").json())
    assert client.get("/api/patient", params={"emr_id": "DEMO-9999"}).status_code == 404
    assert len(client.get("/api/patients").json()) == before


def test_history_keeps_who_changed_and_deleted_a_prescription(client):
    rx = client.post("/api/patient/2/prescription", json=RX).json()["prescription_id"]
    client.put(f"/api/prescription/{rx}", json={**RX, "doctor_notes": "second"})
    client.delete(f"/api/prescription/{rx}")
    assert client.get("/api/patient/2/prescription_history").json() == []

    changes = client.get("/api/patient/2/changes").json()
    assert [c["action"] for c in changes] == ["deleted", "updated", "created"]
    assert {c["user_name"] for c in changes} == {"Demo Pharmacist"}
    assert changes[1]["before_data"]["doctor_notes"] == "first"
    assert changes[0]["before_data"]["data"][0]["generic_name"] == "Testolol"


def test_care_plan_is_signed_by_the_person_logged_in(client):
    plan = {"plan_note": "n", "pharmacist_name": "Someone Else",
            "snapshot_data": {"active_medications": [], "interactions": [], "adrs": [], "lab_warnings": []}}
    res = client.post("/api/careplan/2", json=plan).json()
    assert res["pharmacist_name"] == "Demo Pharmacist"
    assert res["plan_data"]["snapshot_data"]["checks_completed"] is False


def test_removed_patient_can_be_restored(client):
    client.post("/api/patient/2/prescription", json=RX)
    assert client.delete("/api/patient/2").status_code == 200
    assert client.get("/api/patient", params={"emr_id": "DEMO-002"}).status_code == 404
    assert client.post("/api/patient/2/prescription", json=RX).status_code == 404
    assert client.post("/api/patient/2/restore").status_code == 200
    assert len(client.get("/api/patient/2/prescription_history").json()) == 1


def test_labs_and_discharge_round_trip(client):
    lab = client.post("/api/patient/2/labs", json={"lab_data": {"potassium": "5"}}).json()
    client.put(f"/api/labs/{lab['lab_panel_id']}", json={"lab_data": {"potassium": "4"}})
    assert client.get("/api/patient/2/labs").json()[0]["lab_data"] == {"potassium": "4"}
    body = {"diagnosis": "d", "medication_list": [], "general_instructions": "g"}
    summary = client.post("/api/patient/2/discharge", json=body).json()
    assert client.put(f"/api/discharge/{summary['summary_id']}", json={**body, "diagnosis": "e"}).json()["diagnosis"] == "e"
    assert client.get("/api/patient/2/discharge_history").json()[0]["diagnosis"] == "e"


def test_patient_number_may_contain_a_slash(client):
    client.post("/api/patients", json={"first_name": "A", "last_name": "B", "emr_id": "IP/24/7"})
    found = client.get("/api/patient", params={"emr_id": "IP/24/7"}).json()["profile"]
    assert (found["age"], found["sex"], found["allergy_status"]) == (None, None, "not_asked")


def test_csv_export(client):
    client.post("/api/patients", json={"first_name": "=1+1", "last_name": "X", "age": 1, "sex": "Male", "emr_id": "E1"})
    rows = list(csv.DictReader(io.StringIO(client.get("/api/export/patients/csv").text)))
    assert rows[-1]["First Name"] == "'=1+1"
    assert [r["Allergies"] for r in rows[:3]] == ["Penicillin (rash)", "None known", "Not asked"]


def test_older_database_is_upgraded(database):
    from db import init_db
    with database.begin() as conn:
        conn.execute(text("ALTER TABLE patients DROP COLUMN allergy_status"))
        conn.execute(text("DELETE FROM patients WHERE patient_id > 5"))
        conn.execute(text("""UPDATE patients SET allergies = v.a, history_data = v.h::jsonb FROM (VALUES
            (1, 'NKDA', NULL), (2, NULL, '{"allergies": "Sulfa"}'), (3, 'Latex', '{"allergies": "Penicillin"}'),
            (4, '', NULL), (5, 'Dust', '{"allergies": "dust"}')) v(id, a, h) WHERE patient_id = v.id"""))
    init_db()
    init_db()  # safe to repeat
    with database.connect() as conn:
        rows = [tuple(r) for r in conn.execute(text("SELECT allergy_status, allergies FROM patients ORDER BY patient_id"))]
    assert rows == [("none_known", None), ("recorded", "Sulfa"), ("recorded", "Latex; Penicillin"),
                    ("not_asked", None), ("recorded", "Dust")]


def test_sample_data_never_mixes_with_real_data(database):
    import sample_data
    with database.begin() as conn:
        conn.execute(text("TRUNCATE drugs, users CASCADE"))
    assert sample_data.load() is False  # patients exist


XML = """<drugbank xmlns="http://www.drugbank.ca">
<drug type="small molecule" created="2005-01-01"><drugbank-id primary="true">DB1</drugbank-id><name>Alpha</name>
 <toxicity>Overdose may cause hyperkalemia. [L1]</toxicity><synonyms><synonym>Alfa, salt</synonym></synonyms>
 <categories><category><category>Penicillins</category></category></categories>
 <dosages><dosage><form>Tablet</form><route>Oral</route><strength>5 mg</strength></dosage></dosages>
 <pathways><pathway><drugs><drug><drugbank-id>DB2</drugbank-id><name>Beta</name></drug></drugs></pathway></pathways>
 <drug-interactions><drug-interaction><drugbank-id>DB2</drugbank-id><name>Beta</name>
  <description>The risk of severe bleeding can be increased.</description></drug-interaction></drug-interactions></drug>
<drug type="biotech" created="2005-01-01"><drugbank-id primary="true">DB2</drugbank-id><name>Beta</name>
 <drug-interactions><drug-interaction><drugbank-id>DB1</drugbank-id><name>Alpha</name>
  <description>The risk of severe bleeding can be increased.</description></drug-interaction></drug-interactions></drug>
</drugbank>"""


def test_drugbank_import(client, database, tmp_path):
    import import_drugbank
    path = tmp_path / "drugbank.xml.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("full database.xml", XML)
    assert import_drugbank.load(path) == {"drugs": 2, "interactions": 1, "adrs": 0, "labs": 1}
    res = client.post("/api/check-prescription", json={"patient_id": 1, "drugs": [{"drugbank_id": "DB1"}, {"drugbank_id": "DB2"}]}).json()
    assert [i["severity"] for i in res["interactions"]] == ["not rated"]
    assert res["lab_warnings"][0]["lab_test_name"] == "Potassium"
    assert res["allergy"]["alerts"][0]["match"] == "same_group"
    assert client.get("/api/drug/DB1/monograph").json()["toxicity"] == "Overdose may cause hyperkalemia."


def test_failed_import_changes_nothing(client, tmp_path):
    import import_drugbank
    path = tmp_path / "bad.xml"
    path.write_text('<drugbank xmlns="http://www.drugbank.ca"></drugbank>')
    with pytest.raises(ValueError):
        import_drugbank.load(path)
    assert client.get("/api/drug/DEMO-01/monograph").status_code == 200
