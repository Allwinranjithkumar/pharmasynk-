"""The rules that keep the app from giving false reassurance."""
import pytest
from sqlalchemy import text

import safety

# Sample patients
PENICILLIN, NONE_KNOWN, NOT_ASKED, SULFA, PAINOFEN, FOOD = 1, 2, 3, 4, 5, 6


def check(client, patient_id, *names):
    res = client.post("/api/check-prescription", json={"patient_id": patient_id, "drugs": [{"name": n} for n in names]})
    assert res.status_code == 200, res.text
    return res.json()


def item(name):
    return {"date": "2027-01-01", "brand_name": "", "generic_name": name, "dose": "1", "frequency": "1-0-1",
            "route": "PO", "time": "", "instructions": ""}


def test_unknown_drug_has_no_monograph(client):
    res = client.get("/api/drug/DB99999/monograph")
    assert res.status_code == 404
    assert "indication" not in res.text


def test_monograph_leaves_missing_facts_empty(client):
    data = client.get("/api/drug/DEMO-01/monograph").json()
    assert data["name"] == "Demoxicillin"
    assert data["half_life"] is None


@pytest.mark.parametrize("table", ["drugs", "interactions"])
def test_empty_drug_data_is_an_error_not_an_all_clear(client, database, table):
    with database.begin() as conn:
        conn.execute(text(f"TRUNCATE {table}"))
    res = client.post("/api/check-prescription", json={"patient_id": 1, "drugs": [{"name": "Painofen"}]})
    assert res.status_code == 503


def test_drug_missing_from_the_database_is_reported(client):
    assert check(client, NONE_KNOWN, "Painofen", "Unknownium")["not_checked"] == ["Unknownium"]


def test_interaction_is_found_in_either_direction_once(client, database):
    assert len(check(client, NONE_KNOWN, "Mockfarin", "Painofen")["interactions"]) == 1
    with database.begin() as conn:
        conn.execute(text("UPDATE interactions SET drugbank_id_1 = drugbank_id_2, drugbank_id_2 = drugbank_id_1"))
    assert len(check(client, NONE_KNOWN, "Mockfarin", "Painofen")["interactions"]) == 1


def test_severity_without_a_source_is_not_rated(client, database):
    rated = check(client, NONE_KNOWN, "Mockfarin", "Painofen")["interactions"][0]
    assert (rated["severity"], rated["severity_source"]) == ("major", "Made-up demo rating")
    # What an older version guessed from keywords
    with database.begin() as conn:
        conn.execute(text("UPDATE interactions SET severity = 'minor', severity_source = NULL"))
    assert check(client, NONE_KNOWN, "Mockfarin", "Painofen")["interactions"][0]["severity"] == "not rated"


def test_single_drug_still_gets_its_side_effects_and_labs(client):
    result = check(client, NONE_KNOWN, "Sulfademo")
    assert result["adrs"] and result["lab_warnings"]


@pytest.mark.parametrize("patient, drug, match", [
    (PENICILLIN, "Demoxicillin", "same_group"),
    (PENICILLIN, "Cefademo", "related_group"),
    (SULFA, "Sulfademo", "same_group"),
    (PAINOFEN, "Painofen", "same_drug"),
    (PAINOFEN, "Mockprofen", "same_group"),
    (16, "Demoxicillin", "same_group"),  # allergic to Samplicillin, another penicillin
])
def test_allergy_is_matched_by_drug_and_group(client, patient, drug, match):
    assert [a["match"] for a in check(client, patient, drug)["allergy"]["alerts"]] == [match]


def test_unrelated_drug_raises_no_allergy_alert(client):
    allergy = check(client, PENICILLIN, "Testolol")["allergy"]
    assert allergy == {"status": "recorded", "alerts": [], "unmatched": []}


def test_allergy_that_cannot_be_matched_is_reported(client):
    assert check(client, FOOD, "Testolol")["allergy"]["unmatched"] == ["Peanuts", "latex"]


def test_not_asked_is_different_from_none_known(client):
    assert check(client, NOT_ASKED, "Testolol")["allergy"]["status"] == "not_asked"
    assert check(client, NONE_KNOWN, "Testolol")["allergy"]["status"] == "none_known"


@pytest.mark.parametrize("written", ["penicilin", "PENICILLINS", "allergic to penicillin", "Dust and penicillin (swelling)"])
def test_common_ways_of_writing_an_allergy(database, written):
    with database.connect() as conn:
        drugs, _ = safety.find_drugs(conn, [{"name": "Demoxicillin"}])
        assert safety.check_allergies(conn, "recorded", written, drugs)["alerts"]


@pytest.mark.parametrize("categories, groups", [
    ("Opioid Antagonists", set()),
    ("beta-Lactamase Inhibitors", set()),
    ("Anti-Inflammatory Agents, Non-Steroidal; Salicylates", {"NSAIDs"}),
    ("Penicillin G; beta-Lactams", {"Penicillins", "Beta-lactam antibiotics"}),
])
def test_group_membership(categories, groups):
    assert safety._groups_of({"name": "x", "categories": categories}) == groups


def test_allergic_drug_needs_a_reason(client):
    url, body = f"/api/patient/{PENICILLIN}/prescription", {"items": [item("Demoxicillin")]}
    for reason in (None, "   "):
        res = client.post(url, json={**body, "allergy_override": reason})
        assert res.status_code == 409
        assert res.json()["detail"]["alerts"][0]["drug_name"] == "Demoxicillin"
    assert client.get(f"/api/patient/{PENICILLIN}/prescription_history").json() == []

    res = client.post(url, json={**body, "allergy_override": "Tolerated last year"})
    assert res.status_code == 200
    assert client.get(f"/api/patient/{PENICILLIN}/changes").json()[0]["after_data"]["allergy_override"] == "Tolerated last year"

    # Editing and discharge go through the same check
    assert client.put(f"/api/prescription/{res.json()['prescription_id']}", json=body).status_code == 409
    discharge = {"diagnosis": "", "general_instructions": "", "medication_list": [
        {"drug_name": "Demoxicillin", "dose": "", "frequency": "", "time": "", "instruction": ""}]}
    assert client.post(f"/api/patient/{PENICILLIN}/discharge", json=discharge).status_code == 409


def test_allergy_by_name_works_for_a_drug_outside_the_database(client, database):
    with database.begin() as conn:
        conn.execute(text("UPDATE patients SET allergies = 'Unknownium' WHERE patient_id = 1"))
    assert client.post("/api/patient/1/prescription", json={"items": [item("Unknownium")]}).status_code == 409


def test_allergy_status_and_text_must_agree(client):
    for status, allergies in (("recorded", ""), ("none_known", "Penicillin"), ("not_asked", "Penicillin")):
        res = client.put("/api/patient/1/profile", json={"allergy_status": status, "allergies": allergies})
        assert res.status_code == 422
