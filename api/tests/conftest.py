"""Test fixtures.

Tests run against a real Postgres (TEST_DATABASE_URL, default: the docker-compose
DB's `rudra_test` database) because the queue relies on Postgres row locking.
OpenAI and QStash are never called: the AI graph and queue are faked.
"""

import os

os.environ.setdefault("TEST_DATABASE_URL", "postgresql+psycopg://rudra:rudra@localhost:5433/rudra_test")
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
os.environ["APP_ENV"] = "test"
os.environ["QUEUE_BACKEND"] = "inline"
os.environ["OPENAI_API_KEY"] = "test-key-not-real"
os.environ["MOCK_FAILURE_RATE"] = "0"
os.environ["MOCK_LATENCY_MS"] = "0"
os.environ["JOB_BACKOFF_BASE_SECONDS"] = "0"
os.environ["JWT_SECRET"] = "test-secret-that-is-at-least-32-bytes-long"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from app import models  # noqa: E402,F401
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import Business, Tone, User  # noqa: E402
from app.security import hash_password  # noqa: E402


def _ensure_database() -> None:
    url = make_url(os.environ["TEST_DATABASE_URL"])
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": url.database})
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()


@pytest.fixture(scope="session", autouse=True)
def _schema():
    _ensure_database()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture(autouse=True)
def _clean_tables():
    yield
    with engine.begin() as conn:
        names = ", ".join(t.name for t in reversed(Base.metadata.sorted_tables))
        conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture
def client():
    from app.main import app

    return TestClient(app)


@pytest.fixture
def user(db):
    u = User(email="owner@test.dev", name="Owner", password_hash=hash_password("Secret123!"))
    db.add(u)
    db.commit()
    return u


@pytest.fixture
def auth(client, user):
    res = client.post("/api/auth/login", json={"email": "owner@test.dev", "password": "Secret123!"})
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.fixture
def business(db, user):
    b = Business(
        owner_id=user.id,
        name="Brew & Bean Café",
        industry="Coffee shop",
        description="Neighbourhood café",
        verified_facts=["Open daily 7am to 10pm", "Every 10th coffee free"],
        default_tone=Tone.FRIENDLY,
    )
    db.add(b)
    db.commit()
    return b
