import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
os.environ["SECRET_KEY"] = "test-only"
os.environ["RIGHTAID_USERS_JSON"] = json.dumps(
    [{"email": "guest@rightaid.id", "password": "guest123", "name": "Guest", "role": "guest"}]
)
os.environ["AZURE_OPENAI_ENDPOINT"] = ""
os.environ["AZURE_OPENAI_KEY"] = ""


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient
    from main import app

    api = TestClient(app)
    token = api.post(
        "/api/auth/login", json={"email": "guest@rightaid.id", "password": "guest123"}
    ).json()["token"]
    api.headers["Authorization"] = f"Bearer {token}"
    return api


@pytest.fixture(scope="session")
def phk(client):
    """One analysed session: 2,000 households, mass layoff scenario."""
    body = {"province_id": "KT", "scenario": "phk", "anomaly_pct": 0.1, "n": 2000}
    session = client.post("/api/generate", json=body).json()
    prediction = client.post(f"/api/predict/{session['session_id']}").json()
    return session, prediction
