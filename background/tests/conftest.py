from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


TEST_DB = Path(__file__).resolve().parents[2] / "data" / "test_fund_manager.db"
TEST_DB.parent.mkdir(parents=True, exist_ok=True)
if TEST_DB.exists():
    TEST_DB.unlink()

os.environ["FUND_DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["FUND_JWT_SECRET"] = "test-secret-key-with-at-least-32-bytes"
os.environ["FUND_REDIS_URL"] = ""
os.environ["FUND_EMBEDDING_PROVIDER"] = "hashing"
os.environ["FUND_EMBEDDING_MODEL"] = "fundscope-hashing-v1"
os.environ["FUND_LLM_PROVIDER"] = "template"

from background.app.database import engine  # noqa: E402
from background.app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client
    engine.dispose()
    if TEST_DB.exists():
        TEST_DB.unlink()


@pytest.fixture()
def demo_headers(client: TestClient) -> dict[str, str]:
    response = client.post(
        "/api/auth/login",
        json={"username": "demo", "password": "demo123456"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}
