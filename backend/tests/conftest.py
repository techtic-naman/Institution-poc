import os

# Tests use SQLite unless TEST_DATABASE_URL is set. Set before the app imports settings.
os.environ["APP_ENV"] = "local"
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "sqlite:///./test_poc.db")
os.environ["DEMO_PASSWORD"] = "test-password"
os.environ["SESSION_SECRET"] = "x" * 40
os.environ["OPENAI_API_KEY"] = "not-a-real-key"  # no test may reach the real service

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import llm  # noqa: E402
from app.db import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.migrate import recreate  # noqa: E402

_real_extract = llm.extract


@pytest.fixture
def real_extract():
    return _real_extract


@pytest.fixture(autouse=True)
def no_live_ai(monkeypatch):
    def refuse(*_args, **_kwargs):
        raise llm.LLMError("unavailable")

    monkeypatch.setattr(llm, "extract", refuse)


@pytest.fixture
def anonymous():
    """A client on a fresh database that holds the demo data."""
    recreate(engine)
    with TestClient(app) as client:
        yield client


def login(client: TestClient, who: str) -> TestClient:
    r = client.post("/api/auth/login", json={"email": f"{who}@example.com", "password": "test-password"})
    client.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return client


@pytest.fixture
def client(anonymous):
    return login(anonymous, "operations")


@pytest.fixture
def admin(anonymous):
    return login(anonymous, "admin")
