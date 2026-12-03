from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

# Must be set before app imports read settings.
os.environ["DATABASE_URL"] = "sqlite+pysqlite://"
os.environ["SEED_ON_STARTUP"] = "false"
os.environ["JWT_SECRET"] = "test-secret-key-for-pytest-only-do-not-use-in-production"
os.environ["GEMINI_API_KEY"] = ""
# Existing OCR tests characterise the Tesseract engine; PaddleOCR tests select it explicitly
# (tests/test_paddle_ocr.py). No background model loading during tests.
os.environ["OCR_ENGINE"] = "tesseract"
os.environ["PADDLE_OCR_PRELOAD"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.core.rate_limit import reset_rate_limits  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.seed import seed_reference_data  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def db_session() -> Session:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = TestingSession()
    seed_reference_data(session)
    reset_rate_limits()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> TestClient:
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def register_user(
    client: TestClient,
    email: str = "user@example.com",
    password: str = "secret123",
    name: str = "Người Dùng Thử",
    monthly_income: int = 0,
) -> dict:
    response = client.post(
        "/api/auth/register",
        json={
            "name": name,
            "email": email,
            "password": password,
            "monthlyIncome": monthly_income,
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    return {
        "headers": {"Authorization": f"Bearer {body['accessToken']}"},
        "token": body["accessToken"],
        "session": body["session"],
    }


@pytest.fixture()
def auth(client: TestClient) -> dict:
    return register_user(client)


@pytest.fixture()
def demo_auth(client: TestClient) -> dict:
    response = client.post("/api/auth/demo")
    assert response.status_code == 200, response.text
    body = response.json()
    return {"headers": {"Authorization": f"Bearer {body['accessToken']}"}}
