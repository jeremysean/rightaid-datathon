"""Record real API responses for the static demo: frontend/demo/demo.json.

The dashboard replays this file when no backend answers. Run from the repo root
after retraining: python backend/scripts/record_demo.py
"""
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).parents[2]
sys.path.insert(0, str(REPO / "backend"))
os.environ["SECRET_KEY"] = "recording-only"
os.environ["RIGHTAID_USERS_JSON"] = '[{"email":"g","password":"g","name":"Guest","role":"guest"}]'
os.environ["AZURE_OPENAI_ENDPOINT"] = os.environ["AZURE_OPENAI_KEY"] = ""

import numpy as np  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from main import app  # noqa: E402

PROVINCE = "Jawa Barat"
SCENARIOS = {"normal": 0.0, "phk": 0.15, "bencana": 0.15}
SEED = 42

# The API draws a new sample on each request. The recording fixes the seed.
_default_rng = np.random.default_rng
np.random.default_rng = lambda seed=None: _default_rng(SEED if seed is None else seed)

client = TestClient(app)
token = client.post("/api/auth/login", json={"email": "g", "password": "g"}).json()["token"]
client.headers["Authorization"] = f"Bearer {token}"


def call(method: str, path: str, **kwargs):
    response = client.request(method, path, **kwargs)
    response.raise_for_status()
    return response.json()


demo = {
    "province": PROVINCE,
    "national": call("GET", "/api/stats/national"),
    "comparison": call("GET", "/api/model/comparison"),
    "provinces": call("GET", "/api/provinces"),
    "sessions": {},
}
for scenario, share in SCENARIOS.items():
    body = {"province_id": PROVINCE, "scenario": scenario, "anomaly_pct": share, "n": 5000}
    generated = call("POST", "/api/generate", json=body)
    sid = generated["session_id"]
    predicted = call("POST", f"/api/predict/{sid}")
    ref = {"session_id": sid, "province_id": PROVINCE, "scenario": scenario}
    demo["sessions"][scenario] = {
        "generate": generated | {"session_id": f"demo-{scenario}"},
        "predict": predicted,
        "data": call("GET", f"/api/data/{sid}?limit=100"),
        "brief": call("POST", "/api/policy-brief", json=ref),
        "shap": {
            c["id"]: call("GET", f"/api/shap/{sid}/{c['id']}")
            for c in predicted["mistargeting_candidates"]
        },
    }

out = REPO / "frontend" / "demo" / "demo.json"
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps(demo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(f"{out.relative_to(REPO)}: {out.stat().st_size / 1024:.0f} KB")
