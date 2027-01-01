"""Medication safety checks.

Rules this file keeps:
- Never invent a result. What could not be checked is reported as not checked.
- A severity is shown only when its source is known.
- "No known allergies" and "nobody has asked" are never mixed up.

The allergy groups below are a starting list and need review by a pharmacist.
"""
import re
from difflib import SequenceMatcher

from sqlalchemy import bindparam, text


class DrugDataMissing(Exception):
    """The drug database is empty, so "nothing found" would be a false reassurance."""


# group: (what people write in an allergy field, how DrugBank names the category)
ALLERGY_GROUPS = {
    "Penicillins": (["penicillin", "penicillins", "pcn"], ["penicillin"]),
    "Cephalosporins": (["cephalosporin", "cephalosporins"], ["cephalosporin"]),
    "Carbapenems": (["carbapenem", "carbapenems"], ["carbapenem"]),
    "Beta-lactam antibiotics": (["beta lactam", "beta lactams", "betalactam"],
                                ["beta-lactam", "penicillin", "cephalosporin", "carbapenem"]),
    "Sulfonamides": (["sulfa", "sulpha", "sulfa drugs", "sulfonamide", "sulfonamides", "sulphonamide", "sulphonamides"],
                     ["sulfonamide"]),
    "NSAIDs": (["nsaid", "nsaids", "anti inflammatory", "painkillers"],
               ["non-steroidal", "nonsteroidal", "nsaid", "salicylate"]),
    "Opioids": (["opioid", "opioids", "opiate", "opiates"], ["opioid", "opiate alkaloid"]),
    "Macrolides": (["macrolide", "macrolides"], ["macrolide"]),
    "Quinolones": (["quinolone", "quinolones", "fluoroquinolone", "fluoroquinolones"], ["quinolone"]),
    "Tetracyclines": (["tetracycline", "tetracyclines"], ["tetracycline"]),
    "Aminoglycosides": (["aminoglycoside", "aminoglycosides"], ["aminoglycoside"]),
    "ACE inhibitors": (["ace inhibitor", "ace inhibitors"], ["angiotensin-converting enzyme inhibitor"]),
    "Statins": (["statin", "statins"], ["hydroxymethylglutaryl-coa reductase inhibitor", "hmg coa reductase inhibitor"]),
}
# Different groups that can cross-react
RELATED_GROUPS = [{"Penicillins", "Cephalosporins", "Carbapenems", "Beta-lactam antibiotics"}]

# Categories that mention a group without the drug belonging to it
_NOT_MEMBERSHIP = re.compile(r"antagonist|antidote|lactamase|resistant", re.I)
_FILLER = re.compile(
    r"\b(allerg(y|ies|ic)|hypersensitivity|reactions?|known|drugs?|to|the|severe|mild|moderate|antibiotics?|tablets?|injection)\b"
)
FUZZY_MATCH = 0.85


def _normal(value: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (value or "").lower()).strip()


def split_allergies(value: str | None) -> list[str]:
    """Split free text into allergens. Text in brackets is the reaction, not the allergen."""
    without_reactions = re.sub(r"\([^)]*\)", " ", value or "")
    parts = re.split(r"[,;/\n•+&]|\band\b|\s[-–:]\s", without_reactions, flags=re.I)
    return [p.strip(" .") for p in parts if _normal(p)]


def _similar(a: str, b: str) -> bool:
    if a == b:
        return True
    if min(len(a), len(b)) < 5:
        return False  # short words look alike too easily
    return SequenceMatcher(None, a, b).ratio() >= FUZZY_MATCH


def _names(drug: dict) -> set[str]:
    names = {_normal(drug["name"])}
    for field in ("synonyms", "brand_names"):
        names |= {_normal(n) for n in re.split(r"[,\n•]", drug.get(field) or "")}
    return {n for n in names if len(n) > 2}


def _groups_of(drug: dict) -> set[str]:
    categories = [c.strip().lower() for c in re.split(r"[,;\n•]", drug.get("categories") or "")]
    found = set()
    for group, (_, patterns) in ALLERGY_GROUPS.items():
        if any(p in c for p in patterns for c in categories if c and not _NOT_MEMBERSHIP.search(c)):
            found.add(group)
    return found


def _group_named(term: str) -> str | None:
    for group, (aliases, _) in ALLERGY_GROUPS.items():
        if any(_similar(term, _normal(a)) for a in aliases):
            return group
    return None


def _related(a: set[str], b: set[str]) -> bool:
    return any(a & family and b & family for family in RELATED_GROUPS)


_DRUG_COLUMNS = "drugbank_id, name, synonyms, brand_names, categories"


def _find_allergen_drug(conn, term: str) -> dict | None:
    """The drug a patient's allergen refers to, by exact name, synonym or brand."""
    rows = conn.execute(text(f"""
        SELECT {_DRUG_COLUMNS} FROM drugs
        WHERE lower(name) = :t OR synonyms ILIKE :like OR brand_names ILIKE :like
        ORDER BY (lower(name) = :t) DESC LIMIT 50
    """), {"t": term, "like": f"%{term}%"}).mappings()
    return next((dict(r) for r in rows if term in _names(r)), None)


def check_allergies(conn, status: str, allergies: str | None, drugs: list[dict]) -> dict:
    """Compare a patient's recorded allergies with drugs (rows of the drugs table)."""
    alerts, unmatched = [], []
    for allergen in split_allergies(allergies) if status == "recorded" else []:
        term = " ".join(_FILLER.sub(" ", _normal(allergen)).split()) or _normal(allergen)
        named_group = _group_named(term)
        known_drug = None if named_group else _find_allergen_drug(conn, term)
        allergen_groups = {named_group} if named_group else _groups_of(known_drug) if known_drug else set()
        matched_any = bool(named_group or known_drug)

        for drug in drugs:
            drug_groups = _groups_of(drug)
            shared = sorted(allergen_groups & drug_groups)
            same_name = any(_similar(term, n) or f" {n} " in f" {term} " for n in _names(drug))
            if same_name or (known_drug and known_drug["drugbank_id"] == drug["drugbank_id"]):
                match, detail = "same_drug", f"The patient is recorded as allergic to {allergen}."
            elif shared:
                match, detail = "same_group", f"Allergic to {allergen}. {drug['name']} is in the same group: {', '.join(shared)}."
            elif _related(allergen_groups, drug_groups):
                match, detail = "related_group", f"Allergic to {allergen}. {drug['name']} is in a related group and may cross-react."
            else:
                continue
            matched_any = True
            alerts.append({"drug_name": drug["name"], "allergen": allergen, "match": match, "detail": detail})
        if not matched_any:
            unmatched.append(allergen)
    return {"status": status, "alerts": alerts, "unmatched": unmatched}


def find_drugs(conn, items: list[dict]) -> tuple[list[dict], list[str]]:
    """Look up prescribed items by id, or by exact name. Returns (drugs, names not found)."""
    found, missing = {}, []
    for item in items:
        row = conn.execute(text(f"""
            SELECT {_DRUG_COLUMNS} FROM drugs
            WHERE drugbank_id = :id OR (:id = '' AND lower(name) = lower(:name))
            LIMIT 1
        """), {"id": item.get("drugbank_id") or "", "name": item.get("name") or ""}).mappings().fetchone()
        if row:
            found[row["drugbank_id"]] = dict(row)
        else:
            missing.append(item.get("name") or item.get("drugbank_id") or "Unnamed drug")
    return list(found.values()), missing


def check_prescription(conn, patient_id: int, items: list[dict]) -> dict:
    loaded = conn.execute(text(
        "SELECT EXISTS (SELECT 1 FROM drugs), EXISTS (SELECT 1 FROM interactions)"
    )).fetchone()
    if not all(loaded):
        raise DrugDataMissing()

    patient = conn.execute(
        text("SELECT allergy_status, allergies FROM patients WHERE patient_id = :id AND deleted_at IS NULL"),
        {"id": patient_id},
    ).fetchone()
    if patient is None:
        raise LookupError("Patient not found")

    drugs, not_checked = find_drugs(conn, items)
    result = {
        "interactions": [], "adrs": [], "lab_warnings": [], "not_checked": not_checked,
        "allergy": check_allergies(conn, patient[0], patient[1], drugs),
    }
    if not drugs:
        return result
    ids = {"ids": [d["drugbank_id"] for d in drugs]}

    def rows(sql):
        return [dict(r) for r in conn.execute(text(sql).bindparams(bindparam("ids", expanding=True)), ids).mappings()]

    # A pair may be stored in either direction, or in both
    result["interactions"] = rows("""
        SELECT DISTINCT ON (LEAST(i.drugbank_id_1, i.drugbank_id_2), GREATEST(i.drugbank_id_1, i.drugbank_id_2), i.description)
            CASE WHEN i.severity_source IS NULL THEN 'not rated' ELSE COALESCE(i.severity, 'not rated') END AS severity,
            i.severity_source, i.description, d1.name AS drug_1_name, d2.name AS drug_2_name
        FROM interactions i
        JOIN drugs d1 ON d1.drugbank_id = i.drugbank_id_1
        JOIN drugs d2 ON d2.drugbank_id = i.drugbank_id_2
        WHERE i.drugbank_id_1 IN :ids AND i.drugbank_id_2 IN :ids AND i.drugbank_id_1 <> i.drugbank_id_2
        ORDER BY LEAST(i.drugbank_id_1, i.drugbank_id_2), GREATEST(i.drugbank_id_1, i.drugbank_id_2),
                 i.description, i.severity_source NULLS LAST
    """)
    result["adrs"] = rows("""
        SELECT DISTINCT d.name AS drug_name, a.adr_term FROM adverse_reactions a JOIN drugs d USING (drugbank_id)
        WHERE a.drugbank_id IN :ids ORDER BY 1, 2
    """)
    result["lab_warnings"] = rows("""
        SELECT DISTINCT d.name AS drug_name, l.lab_test_name, l.effect, l.description
        FROM drug_lab_relations l JOIN drugs d USING (drugbank_id)
        WHERE l.drugbank_id IN :ids ORDER BY 1, 2
    """)
    return result
