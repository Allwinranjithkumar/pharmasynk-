"""Tests create and drop their own database, so they never touch real records.

TEST_DATABASE_URL must name a user that may create databases.
"""
import os
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, make_url, text

server = make_url(os.environ.get("TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/postgres"))
NAME = f"pharmasynk_test_{os.getpid()}"
os.environ["DATABASE_URL"] = server.set(database=NAME).render_as_string(hide_password=False)
os.environ.pop("DEMO_DATA", None)
sys.path.insert(0, str(Path(__file__).parent.parent))


def on_server(sql):
    engine = create_engine(server, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        conn.execute(text(sql))
    engine.dispose()


@pytest.fixture(scope="session", autouse=True)
def database():
    on_server(f"CREATE DATABASE {NAME}")
    from db import engine, init_db
    init_db()
    yield engine
    engine.dispose()
    on_server(f"DROP DATABASE {NAME}")


@pytest.fixture(autouse=True)
def demo(database):
    """Every test starts from the made-up sample data."""
    import auth
    import sample_data
    with database.begin() as conn:
        conn.execute(text("""TRUNCATE drugs, interactions, adverse_reactions, drug_lab_relations, patients, prescriptions,
            pharmacotherapy_plans, patient_lab_results, discharge_summaries, users, sessions, change_history
            RESTART IDENTITY CASCADE"""))
    auth._failures.clear()
    assert sample_data.load()


@pytest.fixture
def anonymous():
    from fastapi.testclient import TestClient
    import main
    return TestClient(main.app, raise_server_exceptions=False)


@pytest.fixture
def client(anonymous):
    res = anonymous.post("/api/login", json={"username": "demo", "password": "demo-pharmacist"})
    anonymous.headers["Authorization"] = f"Bearer {res.json()['token']}"
    return anonymous
