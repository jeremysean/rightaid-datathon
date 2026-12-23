import json
from pathlib import Path

import pytest

REPO = Path(__file__).parents[2]
REPORT = json.loads((REPO / "model/output/evaluation_report_v3.json").read_text(encoding="utf-8"))


def test_errors_use_the_group_they_describe():
    """Exclusion error is 1 - recall, so it is measured among eligible households."""
    task, cmp_ = REPORT["task1_eligibility"], REPORT["pmt_vs_ml"]
    assert cmp_["ml_exclusion_error_pct"] == pytest.approx((1 - task["recall"]) * 100, abs=0.02)
    assert cmp_["pmt_exclusion_error_pct"] == pytest.approx((1 - cmp_["pmt_recall"]) * 100, abs=0.02)


def test_comparison_comes_from_the_report(client):
    got = client.get("/api/model/comparison").json()
    assert got["ml"]["exclusionErr"] == REPORT["pmt_vs_ml"]["ml_exclusion_error_pct"]
    assert got["pmt"]["inclusionErr"] == REPORT["pmt_vs_ml"]["pmt_inclusion_error_pct"]
    assert set(got["byScenario"]) == {"normal", "phk", "bencana"}
    assert len(got["byProvince"]) == 38


def test_province_code_resolves_to_its_name(client, phk):
    assert phk[0]["province_id"] == "Kalimantan Tengah"
    bad = client.post("/api/generate", json={"province_id": "XX", "scenario": "normal", "n": 100})
    assert bad.status_code == 400


def test_model_sees_the_training_province_number():
    from services import data_generator, predictor

    names = sorted(data_generator.MASTER_CONFIG)
    df = data_generator.generate("JB", "normal", 0.0, 100)
    assert set(predictor._engineer(df)["province_id"]) == {names.index("Jawa Barat")}


def test_session_metrics_match_the_confusion_matrix(phk):
    _, pred = phk
    for cm, metrics in [
        (pred["confusion_matrix"], pred["metrics"]),
        (pred["confusion_matrix_pmt"], pred["metrics_pmt"]),
    ]:
        assert metrics["exclusionErr"] == pytest.approx(cm["fn"] / (cm["fn"] + cm["tp"]) * 100, abs=0.01)
        assert metrics["inclusionErr"] == pytest.approx(cm["fp"] / (cm["fp"] + cm["tn"]) * 100, abs=0.01)


def test_shap_explains_a_candidate(client, phk):
    session, pred = phk
    record = pred["mistargeting_candidates"][0]["id"]
    got = client.get(f"/api/shap/{session['session_id']}/{record}").json()
    assert got["record_id"] == record and len(got["features"]) == 34


def test_brief_describes_its_own_session(client, phk):
    session, pred = phk
    body = {"session_id": session["session_id"], "province_id": "Bali", "scenario": "normal"}
    brief = client.post("/api/policy-brief", json=body).json()
    assert "Kalimantan Tengah" in brief["title"] and "PHK" in brief["title"]
    assert f"{pred['confusion_matrix_pmt']['fn']:,}".replace(",", ".") + "** rumah tangga layak" in brief["content"]
    assert "sintetis" in brief["content"]


def test_template_can_be_uploaded(client):
    template = client.get("/api/upload/template").content
    got = client.post(
        "/api/upload", files={"file": ("t.csv", template)}, data={"province_id": "JB", "scenario": "normal"}
    )
    assert got.status_code == 200 and got.json()["province_id"] == "Jawa Barat"


def test_routes_need_a_token():
    from fastapi.testclient import TestClient
    from main import app

    assert TestClient(app).get("/api/model/comparison").status_code in (401, 403)
