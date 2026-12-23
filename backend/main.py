import io
import math
import json
from typing import Annotated

import pandas as pd
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from auth import authenticate_user, create_access_token, get_current_user
from config import settings
from models import (
    GenerateRequest, GenerateResponse,
    LoginRequest, LoginResponse,
    PolicyBriefRequest, PolicyBriefResponse,
)
import session_store
from services import data_generator, data_loader, predictor, shap_service, policy_brief

app = FastAPI(title="RightAid API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

CurrentUser = Annotated[dict, Depends(get_current_user)]


# ── Health ────────────────────────────────────────────────────────────────────
@app.get("/health")
def health():
    return {"status": "ok", "models_loaded": True}


# ── Auth ──────────────────────────────────────────────────────────────────────
@app.post("/api/auth/login", response_model=LoginResponse)
def login(body: LoginRequest):
    user = authenticate_user(body.email, body.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return {"token": create_access_token(user), "user": {k: v for k, v in user.items() if k != "password"}}


@app.post("/api/auth/logout")
def logout(_: CurrentUser):
    return {"ok": True}


# ── Static stats ──────────────────────────────────────────────────────────────
@app.get("/api/stats/national")
def national_stats(_: CurrentUser):
    """Published figures: BPS press releases of 15 January 2025 and the 2024 state budget."""
    return {
        "poorPopulation": "24,06 Juta",
        "povertyRate": "8,57%",
        "giniCoef": "0,381",
        "socialBudget": "Rp496,8 T",
    }


def _load_report() -> dict:
    with open(settings.EVALUATION_REPORT_PATH, encoding="utf-8") as f:
        return json.load(f)


EVALUATION = _load_report()


def _errors(row: dict) -> dict:
    return {
        method: {
            "exclusionErr": row[method]["exclusion_error_pct"],
            "inclusionErr": row[method]["inclusion_error_pct"],
        }
        for method in ("pmt", "ml")
    }


@app.get("/api/model/comparison")
def model_comparison(_: CurrentUser):
    """PMT and the model on the held-out synthetic test set, read from the evaluation report."""
    cmp_ = EVALUATION["pmt_vs_ml"]
    task = EVALUATION["task1_eligibility"]
    return {
        "nTest": EVALUATION["n_test"],
        "pmt": {
            "f1": cmp_["pmt_f1"], "auc": None, "accuracy": cmp_["pmt_accuracy"],
            "precision": cmp_["pmt_precision"], "recall": cmp_["pmt_recall"],
            "exclusionErr": cmp_["pmt_exclusion_error_pct"],
            "inclusionErr": cmp_["pmt_inclusion_error_pct"],
        },
        "ml": {
            "f1": task["f1_binary"], "auc": task["roc_auc"], "accuracy": task["accuracy"],
            "precision": task["precision"], "recall": task["recall"],
            "exclusionErr": cmp_["ml_exclusion_error_pct"],
            "inclusionErr": cmp_["ml_inclusion_error_pct"],
        },
        "shock": {
            "pmtExclusionErr": cmp_["pmt_anomaly_exclusion_pct"],
            "mlExclusionErr": cmp_["ml_anomaly_exclusion_pct"],
        },
        "byScenario": {k: _errors(v) for k, v in EVALUATION["by_scenario"].items()},
        "byProvince": {k: _errors(v) for k, v in EVALUATION["by_province"].items()},
    }


@app.get("/api/provinces")
def list_provinces(_: CurrentUser):
    """Province figures that calibrate the generator: Susenas 2025 spending and DHS 2017 shares."""
    with open(settings.PROVINCE_CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)

    result = [
        {
            "id":              name,
            "name":            name,
            "meanExpenditure": int(c["pengeluaran_per_kapita"]["mean_rp"]),
            "urbanPct":        round(c["urban_pct_dhs"] * 100, 1),
            "avgHHSize":       c["hh_size_mean"],
            "pctMotorcycle":   round(c["pct_motorcycle"] * 100, 1),
            "pctCar":          round(c["pct_car"] * 100, 1),
            "pctElectricity":  round(c["pct_electricity"] * 100, 1),
        }
        for name, c in cfg.items()
    ]
    # Lowest mean spending first.
    return sorted(result, key=lambda x: x["meanExpenditure"])


def _province_or_400(province_id: str) -> str:
    try:
        return data_generator.resolve_province(province_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


# ── Generate ──────────────────────────────────────────────────────────────────
@app.post("/api/generate", response_model=GenerateResponse)
def generate_data(body: GenerateRequest, _: CurrentUser):
    if body.anomaly_pct < 0 or body.anomaly_pct > 0.5:
        raise HTTPException(400, "anomaly_pct must be between 0 and 0.5")
    if body.n < 100 or body.n > 50_000:
        raise HTTPException(400, "n must be between 100 and 50000")

    province = _province_or_400(body.province_id)
    df = data_generator.generate(province, body.scenario, body.anomaly_pct, body.n)
    sid = session_store.create(province, body.scenario, body.anomaly_pct, df, source="generated")

    preview = data_generator.to_records(df.head(5))
    return {
        "session_id": sid,
        "province_id": province,
        "scenario": body.scenario,
        "total_records": len(df),
        "preview": preview,
    }


# ── Upload ────────────────────────────────────────────────────────────────────
@app.post("/api/upload", response_model=GenerateResponse)
async def upload_data(
    _: CurrentUser,
    file: UploadFile = File(...),
    province_id: str = Form(...),
    scenario: str = Form("normal"),
):
    """Upload a CSV or JSON file of household records for ML inference."""
    province_id = _province_or_400(province_id)
    content = await file.read()
    filename = (file.filename or "").lower()

    try:
        if filename.endswith(".json"):
            raw_df = data_loader.load_json(content)
        else:  # default: CSV
            raw_df = data_loader.load_csv(content)
    except Exception as exc:
        raise HTTPException(400, f"Could not parse file: {exc}")

    missing = data_loader.validate_columns(raw_df)
    if missing:
        raise HTTPException(
            422,
            f"Missing required columns: {missing}. "
            "Download the template at GET /api/upload/template",
        )

    df = data_loader.normalize_df(raw_df, province_id, scenario)
    sid = session_store.create(province_id, scenario, 0.0, df, source="uploaded")

    preview = data_generator.to_records(df.head(5))
    return {
        "session_id": sid,
        "province_id": province_id,
        "scenario": scenario,
        "total_records": len(df),
        "preview": preview,
    }


@app.get("/api/upload/template")
def download_template(_: CurrentUser):
    """Download a CSV template showing the expected column format."""
    csv_content = data_loader.get_template_csv()
    return StreamingResponse(
        iter([csv_content]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=rightaid_template.csv"},
    )


# ── Data ──────────────────────────────────────────────────────────────────────
@app.get("/api/data/{session_id}")
def get_data(session_id: str, _: CurrentUser, page: int = 1, limit: int = 100):
    sess = session_store.get(session_id)
    if not sess:
        raise HTTPException(404, "Session not found or expired")

    df   = sess["df"]
    pred = sess.get("predictions")
    total = len(df)
    pages = math.ceil(total / limit)
    start = (page - 1) * limit
    chunk = df.iloc[start: start + limit]

    records = data_generator.to_records(chunk)

    # Merge prediction columns if available
    if pred is not None:
        eng: pd.DataFrame = pred["_eng"]
        for rec in records:
            row_idx = df[df["id"] == rec["id"]].index
            if len(row_idx):
                loc = eng.index.get_loc(row_idx[0])
                rec["mlScore"]   = round(float(pred["_prob_elig"][loc]), 4)
                rec["mlEligible"]= int(pred["_pred_elig"][loc])
                rec["confidence"]= round(float(pred["_prob_elig"][loc]), 4)

    return {"records": records, "total": total, "page": page, "pages": pages}


@app.get("/api/data/{session_id}/export")
def export_csv(session_id: str, _: CurrentUser):
    sess = session_store.get(session_id)
    if not sess:
        raise HTTPException(404, "Session not found or expired")

    df   = sess["df"]
    pred = sess.get("predictions")

    export_cols = [
        "id", "kecamatan", "province", "urban_rural",
        "jml_anggota_keluarga", "usia_kepala_keluarga", "gender_kepala_keluarga",
        "pendidikan_kepala_keluarga", "sektor_pekerjaan_kk",
        "pengeluaran_per_kapita", "jenis_lantai", "sumber_air_minum",
        "kepemilikan_motor", "kepemilikan_mobil",
        "skor_pmt_konvensional", "desil_pmt_konvensional",
        "desil_kesejahteraan_aktual", "is_anomaly", "scenario",
    ]
    out = df[export_cols].copy()

    if pred is not None:
        eng: pd.DataFrame = pred["_eng"]
        out["ml_prob_eligible"] = pred["_prob_elig"]
        out["ml_eligible"]      = pred["_pred_elig"]

    buf = io.StringIO()
    out.to_csv(buf, index=False)
    buf.seek(0)
    fname = f"rightaid_{sess['province_id'].replace(' ', '_')}_{sess['scenario']}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={fname}"},
    )


# ── Predict ───────────────────────────────────────────────────────────────────
@app.post("/api/predict/{session_id}")
def predict(session_id: str, _: CurrentUser):
    sess = session_store.get(session_id)
    if not sess:
        raise HTTPException(404, "Session not found or expired")

    result = predictor.run(sess["df"])
    session_store.set_predictions(session_id, result)

    return {
        "confusion_matrix":     result["confusion_matrix"],
        "confusion_matrix_pmt": result["confusion_matrix_pmt"],
        "metrics":     result["metrics"],
        "metrics_pmt": result["metrics_pmt"],
        "decile_dist": result["decile_dist"],
        "mistargeting_candidates": result["mistargeting_candidates"],
    }


# ── SHAP ──────────────────────────────────────────────────────────────────────
@app.get("/api/shap/{session_id}/{record_id}")
def shap_explain(session_id: str, record_id: str, _: CurrentUser):
    sess = session_store.get(session_id)
    if not sess:
        raise HTTPException(404, "Session not found or expired")
    if sess.get("predictions") is None:
        raise HTTPException(400, "Run /api/predict first")

    try:
        return shap_service.explain(record_id, sess["predictions"])
    except ValueError as e:
        raise HTTPException(404, str(e))


# ── Policy Brief ──────────────────────────────────────────────────────────────
@app.post("/api/policy-brief", response_model=PolicyBriefResponse)
def generate_policy_brief(body: PolicyBriefRequest, _: CurrentUser):
    sess = session_store.get(body.session_id)
    if not sess:
        raise HTTPException(404, "Session not found or expired")
    if sess.get("predictions") is None:
        raise HTTPException(400, "Run /api/predict first")

    pred = sess["predictions"]
    stats = {
        "total_records":     len(sess["df"]),
        "pmt_exclusion_err": pred["metrics_pmt"]["exclusionErr"],
        "ml_exclusion_err":  pred["metrics"]["exclusionErr"],
        "pmt_inclusion_err": pred["metrics_pmt"]["inclusionErr"],
        "ml_inclusion_err":  pred["metrics"]["inclusionErr"],
        "ml_f1":             pred["metrics"]["f1"],
        "ml_auc":            pred["metrics"]["auc"],
        "pmt_f1":            pred["metrics_pmt"]["f1"],
        **policy_brief.profile_missed(pred["_eng"]),
    }

    # The numbers belong to the session, so its own province and scenario name the brief.
    return policy_brief.generate(sess["province_id"], sess["scenario"], stats, sess["source"])
