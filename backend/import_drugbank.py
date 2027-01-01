"""Load the DrugBank full database into PostgreSQL. Replaces all drug data, or changes nothing.

    python import_drugbank.py path/to/drugbank_all_full_database.xml.zip

Accepts the downloaded .zip or the .xml inside it. Patient records are not touched.

DrugBank does not rate how severe an interaction is, so interactions are stored
without a severity. Do not guess one from the wording of the description.
"""
import argparse
import re
import sys
import zipfile
from contextlib import contextmanager
from pathlib import Path

from lxml import etree
from psycopg2.extras import execute_values

from db import engine, init_db

NS = {"db": "http://www.drugbank.ca"}
DRUG_TAG = "{http://www.drugbank.ca}drug"
BATCH = 5000

TEXT_FIELDS = [  # XML tags; the column has the same name with underscores
    "description", "indication", "pharmacodynamics", "mechanism-of-action", "absorption",
    "volume-of-distribution", "protein-binding", "metabolism", "route-of-elimination",
    "half-life", "clearance", "toxicity", "state",
]
DRUG_COLUMNS = ["drugbank_id", "name"] + [f.replace("-", "_") for f in TEXT_FIELDS] + [
    "groups", "synonyms", "brand_names", "affected_organisms", "food_interactions", "categories", "dosage_forms",
]

# Terms that name a lab change outright. Broader words such as "bleeding" or "urea"
# are left out: they do not say that a particular lab value will move.
LAB_TERMS = {
    "hyperkalemia": ("Potassium", "increase"), "hypokalemia": ("Potassium", "decrease"),
    "hypernatremia": ("Sodium", "increase"), "hyponatremia": ("Sodium", "decrease"),
    "hyperchloremia": ("Chloride", "increase"), "hypochloremia": ("Chloride", "decrease"),
    "nephrotoxicity": ("Creatinine", "increase"), "renal failure": ("Creatinine", "increase"),
    "hepatotoxicity": ("ALT/SGPT", "increase"), "hyperbilirubinemia": ("T.Bilirubin", "increase"),
    "jaundice": ("T.Bilirubin", "increase"), "cholestasis": ("ALP", "increase"),
    "thrombocytopenia": ("Platelets", "decrease"), "neutropenia": ("WBC", "decrease"),
    "leukopenia": ("WBC", "decrease"), "anemia": ("Hb", "decrease"), "pancytopenia": ("WBC", "decrease"),
    "hyperglycemia": ("FBS", "increase"), "hypoglycemia": ("FBS", "decrease"),
    "rhabdomyolysis": ("CK Total", "increase"),
}


def clean(value: str | None) -> str | None:
    """Remove reference marks and HTML, and put **headings** on their own line."""
    if not value:
        return None
    value = re.sub(r"\[[AFLT]?\d+(,\s*[AFLT]?\d+)*\]|<[^>]+>", "", value)
    value = re.sub(r"([a-z0-9)])\.([A-Z])", r"\1. \2", value)
    value = re.sub(r"(?<!^)\s*(\*\*[^*]+\*\*)", r"\n\n\1", " ".join(value.split()))
    return value.strip() or None


def texts(element, path: str) -> list[str]:
    found = (clean(e.text) for e in element.iterfind(path, NS))
    return list(dict.fromkeys(t for t in found if t))


def joined(values: list[str], separator: str = "; ") -> str | None:
    return separator.join(values) or None


def read_drug(elem) -> dict | None:
    """One top-level <drug>. Drugs nested inside pathways have no "created" date."""
    drugbank_id = elem.findtext("db:drugbank-id[@primary='true']", namespaces=NS)
    name = elem.findtext("db:name", namespaces=NS)
    if "created" not in elem.attrib or not drugbank_id or not name:
        return None

    row = {"drugbank_id": drugbank_id, "name": name.strip()}
    for field in TEXT_FIELDS:
        row[field.replace("-", "_")] = clean(elem.findtext(f"db:{field}", namespaces=NS))
    brands = texts(elem, "db:international-brands/db:international-brand/db:name") + texts(elem, "db:products/db:product/db:name")
    dosages = [
        f"{d.findtext('db:form', namespaces=NS) or '?'} ({d.findtext('db:strength', namespaces=NS) or 'strength not given'})"
        f" [{d.findtext('db:route', namespaces=NS) or '?'}]"
        for d in elem.iterfind("db:dosages/db:dosage", NS)
    ]
    row |= {
        "groups": joined(texts(elem, "db:groups/db:group"), ", "),
        # One per line: names can contain commas
        "synonyms": joined(texts(elem, "db:synonyms/db:synonym"), "\n"),
        "brand_names": joined(sorted(set(brands)), "\n"),
        "affected_organisms": joined(texts(elem, "db:affected-organisms/db:affected-organism")),
        "food_interactions": joined(texts(elem, "db:food-interactions/db:food-interaction"), "\n"),
        "categories": joined(texts(elem, "db:categories/db:category/db:category")),
        "dosage_forms": joined(list(dict.fromkeys(dosages)), "\n"),
    }

    toxicity = (row["toxicity"] or "").lower()
    return {
        "row": row,
        # Each pair is stored once, in a fixed order
        "interactions": [
            (*sorted((drugbank_id, partner)), clean(i.findtext("db:description", namespaces=NS)))
            for i in elem.iterfind("db:drug-interactions/db:drug-interaction", NS)
            if (partner := i.findtext("db:drugbank-id", namespaces=NS))
        ],
        "adrs": [(drugbank_id, t) for t in texts(elem, "db:snp-adverse-drug-reactions/db:reaction/db:adverse-reaction")],
        "labs": [
            (drugbank_id, test, effect, f"DrugBank's toxicity text mentions {term}. Read the monograph for the context.")
            for term, (test, effect) in LAB_TERMS.items() if re.search(rf"\b{term}\b", toxicity)
        ],
    }


@contextmanager
def open_xml(path: Path):
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            names = [n for n in archive.namelist() if n.lower().endswith(".xml")]
            if len(names) != 1:
                raise ValueError(f"Expected one XML file in {path}, found {len(names)}.")
            with archive.open(names[0]) as stream:
                yield stream
    else:
        with path.open("rb") as stream:
            yield stream


def load(path: Path) -> dict[str, int]:
    init_db()
    counts = {"drugs": 0, "interactions": 0, "adrs": 0, "labs": 0}
    connection = engine.raw_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("TRUNCATE drugs, interactions, adverse_reactions, drug_lab_relations RESTART IDENTITY")
        cursor.execute("CREATE TEMP TABLE raw_interactions (a TEXT, b TEXT, description TEXT) ON COMMIT DROP")
        statements = {
            "drugs": f"INSERT INTO drugs ({', '.join(DRUG_COLUMNS)}) VALUES %s ON CONFLICT (drugbank_id) DO NOTHING",
            "interactions": "INSERT INTO raw_interactions VALUES %s",
            "adrs": "INSERT INTO adverse_reactions (drugbank_id, adr_term) VALUES %s",
            "labs": "INSERT INTO drug_lab_relations (drugbank_id, lab_test_name, effect, description) VALUES %s",
        }
        waiting = {key: [] for key in statements}

        def flush(minimum: int):
            for key, rows in waiting.items():
                if len(rows) > minimum or (rows and minimum == 0):
                    execute_values(cursor, statements[key], rows, page_size=1000)
                    counts[key] += len(rows)
                    rows.clear()

        with open_xml(path) as stream:
            for _, elem in etree.iterparse(stream, tag=DRUG_TAG, resolve_entities=False):
                if "created" not in elem.attrib:
                    continue  # part of a pathway; its parent still needs it
                if drug := read_drug(elem):
                    waiting["drugs"].append([drug["row"][c] for c in DRUG_COLUMNS])
                    for key in ("interactions", "adrs", "labs"):
                        waiting[key].extend(drug[key])
                    flush(BATCH)
                elem.clear()
                while elem.getprevious() is not None:
                    del elem.getparent()[0]
        flush(0)

        cursor.execute("""
            INSERT INTO interactions (drugbank_id_1, drugbank_id_2, description)
            SELECT a, b, min(description) FROM raw_interactions GROUP BY a, b
        """)
        counts["interactions"] = cursor.rowcount
        if not counts["drugs"] or not counts["interactions"]:
            raise ValueError("No drugs or interactions found. Is this the DrugBank full database XML?")
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Load the DrugBank full database. Replaces all drug data.")
    parser.add_argument("file", type=Path, help="the downloaded .xml.zip, or the .xml")
    try:
        result = load(parser.parse_args().file)
    except (OSError, ValueError, etree.XMLSyntaxError) as exc:
        sys.exit(f"Import failed, nothing was changed: {exc}")
    print(f"Imported {result['drugs']} drugs, {result['interactions']} interactions, "
          f"{result['adrs']} side effects and {result['labs']} lab effects.")
    with engine.connect() as conn:
        if conn.exec_driver_sql("SELECT EXISTS (SELECT 1 FROM users WHERE username = 'demo')").scalar():
            print("WARNING: this database still has the demo account, whose password is public. "
                  "Use a new database with DEMO_DATA=false before entering real records.")
