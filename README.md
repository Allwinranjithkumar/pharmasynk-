# PharmaSynk - Pharmaceutical Care Support System

Medication review for pharmacists: drug interactions, allergies, side effects and effects on lab results, next to the patient's prescriptions, labs, care plans and discharge summaries.

> **For teaching and demonstration. Not for clinical use.** The checks have not been clinically validated.

**Stack:** React, FastAPI, PostgreSQL. Drug data comes from the DrugBank full database, which you download yourself.

## Try it

You need [Docker](https://docs.docker.com/get-docker/).

```bash
git clone https://github.com/Allwinranjithkumar/pharmasynk-.git
cd pharmasynk-
docker compose up --build
```

Open http://localhost:8000 and sign in as `demo` with the password `demo-pharmacist`.

The app starts with 24 made-up drugs and 20 made-up patients. To see the checks work, open the chart of **Asha Sample**, who is allergic to penicillin, and prescribe **Demoxicillin**. Or prescribe **Mockfarin** and **Painofen** together.

## How the checks work

- **Nothing is invented.** A drug that is not in the database is listed as *not checked*. If a check fails, the page says so and never shows "nothing found".
- **Severity needs a source.** DrugBank does not rate interactions, so they show as *Severity not rated*. Ratings that older versions guessed from keywords are not shown.
- **Allergies** are compared with the drug itself, its group and related groups, such as penicillins and cephalosporins. Saving a prescription or discharge plan that matches an allergy needs a written reason.
- **"Not asked" is not "no allergies".** Each patient has one of: not asked yet, no known allergies, or a list.
- **Lab effects** are found by looking for terms such as *hyperkalemia* in DrugBank's toxicity text. They are hints to read the monograph, not findings.
- **Change history** keeps who created, changed or deleted each record. Patients taken off the roster can be restored.

The allergy groups are in `ALLERGY_GROUPS` in `backend/safety.py`. They are a starting list and **need review by a pharmacist**.

## Use DrugBank data

DrugBank is licensed, so it is not in this repository. Apply for access at https://go.drugbank.com/releases/latest and download `drugbank_all_full_database.xml.zip`. Do not publish a site with this data unless your licence allows it.

Start with an empty database, without the demo account:

```bash
cp .env.example .env     # set DEMO_DATA=false and choose a POSTGRES_PASSWORD
docker compose down -v   # deletes the demo database
docker compose up --build --detach
docker compose run --rm -v "$PWD/drugbank:/drugbank:ro" app python import_drugbank.py /drugbank/drugbank_all_full_database.xml.zip
docker compose run --rm app python manage_users.py asha "Asha Kumar"   # asks for a password
```

Run the import again to update the drug data. It replaces the drug tables in one step and does not touch patients.

## Work on the code

You need Python 3.12 or later, Node 22 and PostgreSQL with a database named `pcss_data`.

```bash
cd backend
pip install -r requirements.txt -r requirements-dev.txt
export DATABASE_URL=postgresql://user:password@localhost:5432/pcss_data
DEMO_DATA=true uvicorn main:app --reload
```

```bash
cd frontend
npm install
npm run dev
```

The tables are created at startup from `backend/schema.sql`, which also upgrades databases from older versions. Back up first if yours has records you need.

Tests create and remove their own database:

```bash
TEST_DATABASE_URL=postgresql://user:password@localhost:5432/postgres python -m pytest backend/tests
```

## Put the demo online

The `Dockerfile` builds the page and the API into one image. Any host that runs Docker images with a PostgreSQL database works. Set:

| Variable | Value |
| --- | --- |
| `DATABASE_URL` | The connection address of the database |
| `DEMO_DATA` | `true` |
| `DEMO_PASSWORD` | Optional. Without it, the sign-in page shows the public demo password |
| `PORT` | Usually set by the host. The default is 8000 |

Keep only made-up patients on a public site. Visitors share the demo account and can change what others see.
