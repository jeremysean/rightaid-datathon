<div align="center">

<img src="frontend/favicon.svg" width="72" alt="RightAid logo">

# RightAid

**A dashboard that compares two ways of choosing which Indonesian households receive social aid.**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![XGBoost](https://img.shields.io/badge/XGBoost-3.2-EC6B23)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)
![SHAP](https://img.shields.io/badge/SHAP-explanations-6E56CF)
![Azure OpenAI](https://img.shields.io/badge/Azure_OpenAI-optional-0078D4)

2nd place, Datathon, AI Impact Challenge 2026 by Dicoding and Microsoft Elevate

**[Open the live demo](https://rightaid.pages.dev)**

</div>

![RightAid dashboard with national poverty figures, exclusion error for three scenarios, and scores of both methods](docs/images/dashboard.png)

## What it does

Indonesia ranks households for social aid (*bansos*) with proxy means testing (PMT). PMT estimates welfare from housing and assets. It misses some poor households and selects some that are better off.

RightAid scores the same households with PMT and with an XGBoost model, then shows where the two disagree. You pick a province and a scenario: normal conditions, mass layoffs, or a disaster. The interface is in Indonesian.

All household records are synthetic. Household-level aid data is not public, so we generated records from published distributions.

| Why a household was scored this way | Draft policy brief |
|---|---|
| ![Decile chart, households to check, and SHAP values for one of them](docs/images/analysis.png) | ![Policy brief for West Java in the mass layoff scenario](docs/images/policy-brief.png) |

## Features

- **Scenarios:** generate 5,000 synthetic households for any of 38 provinces, with or without a simulated shock.
- **Comparison:** exclusion error, inclusion error and F1 for both methods on the same households.
- **Households to check:** up to 50 records that PMT missed or that a shock affected, with the SHAP value of each feature.
- **Your own file:** upload CSV or JSON in the format of a downloadable template.
- **Policy brief:** a draft in Indonesian, written by Azure OpenAI if you configure it, or filled from a template.
- **Recorded demo:** without a backend, the pages replay API responses recorded for West Java. This is what the [live demo](https://rightaid.pages.dev) runs.

## How it works

```mermaid
flowchart LR
    A[Susenas 2025 spending<br>DHS 2017 housing and assets] --> B[Synthetic households<br>38 provinces, 3 scenarios]
    B --> C[PMT score]
    B --> D[XGBoost<br>34 features]
    C --> E[Compare with the true<br>bottom 40 percent]
    D --> E
    D --> F[SHAP]
    E --> G[Dashboard]
    F --> G
    E --> H[Policy brief]
```

A household is eligible when its spending per person is in the bottom 40 percent of its province. The model never sees spending or the PMT score.

### Results

228,000 synthetic households held out from training:

| | PMT | XGBoost |
|---|---:|---:|
| Exclusion error: eligible households missed | 17.41% | 8.71% |
| Inclusion error: non-eligible households selected | 13.05% | 7.25% |
| F1 | 0.817 | 0.903 |
| ROC AUC | n/a | 0.980 |

The gain in exclusion error comes from the shock scenarios. Under normal conditions the two methods miss a similar share:

| Exclusion error by scenario | PMT | XGBoost |
|---|---:|---:|
| Normal | 12.98% | 13.50% |
| Mass layoffs | 19.42% | 7.26% |
| Disaster | 19.79% | 5.40% |

Among eligible households hit by a simulated shock, PMT misses 69.64% and the model misses 1.10%. A second model flags shocked households, with ROC AUC 0.999 and F1 0.927.

The full report is in [evaluation_report_v3.json](model/output/evaluation_report_v3.json).

> **Correction, December 2026.** Earlier versions of this README gave exclusion errors of 6.96% (PMT) and 3.21% (model). Those figures divided by all households instead of eligible households. The old pipeline also chose its threshold on the test set. The table above fixes both.

## Tech stack

| Part | Built with |
|---|---|
| Models | XGBoost, scikit-learn, SHAP, pandas |
| API | FastAPI, Pydantic, JWT sessions |
| Frontend | HTML, CSS, JavaScript and canvas charts, no build step |
| Policy brief | Azure OpenAI, or a built-in template |
| Hosting files | Dockerfile for the API. The frontend is static files. |

## Quick start

You need Python 3.12. The trained models are in the repository.

```bash
git clone https://github.com/jeremysean/rightaid-datathon.git
cd rightaid-datathon
pip install -r backend/requirements.txt
cp backend/.env.example backend/.env
python -m uvicorn main:app --app-dir backend --port 8000
```

In a second terminal:

```bash
python -m http.server 5500 --directory frontend
```

Open http://localhost:5500. The login form already holds the guest account. To see the recorded demo, skip the backend and run only the second command.

| Variable in `backend/.env` | Needed | Purpose |
|---|---|---|
| `SECRET_KEY` | Yes | Signs the login token. Replace the example value. |
| `RIGHTAID_USERS_JSON` | Yes | List of accounts |
| `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_KEY`, `AZURE_OPENAI_DEPLOYMENT` | No | Policy brief by Azure OpenAI. Leave the endpoint and key empty to use the template. |

To rebuild the data, models and recorded demo:

```bash
python model/regenerate_data.py
python model/rerun_pipeline.py
python backend/scripts/record_demo.py
```

## API

Every route except `/health` and the login needs a bearer token. Interactive docs are at `/docs`.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Health check |
| `POST` | `/api/auth/login` | Get a token |
| `GET` | `/api/stats/national` | Published national figures |
| `GET` | `/api/model/comparison` | Stored evaluation of both methods |
| `GET` | `/api/provinces` | Province figures behind the generator |
| `POST` | `/api/generate` | Create a synthetic dataset |
| `GET` | `/api/upload/template` | CSV template |
| `POST` | `/api/upload` | Load your own CSV or JSON |
| `POST` | `/api/predict/{session_id}` | Score a dataset with both methods |
| `GET` | `/api/data/{session_id}` | Read records, with `/export` for CSV |
| `GET` | `/api/shap/{session_id}/{record_id}` | Explain one prediction |
| `POST` | `/api/policy-brief` | Draft the brief for a scored dataset |

## Project structure

```
backend/     API, sessions, SHAP, policy brief, tests, demo recorder
frontend/    Dashboard pages and the recorded demo
model/       Data generator, training pipeline, trained models, notebooks
docs/        Images for this README
```

More detail: [model](model/README.md), [backend](backend/README.md), [frontend](frontend/README.md), and the [dataset documentation](RightAid_Dataset_Documentation.pdf) in Indonesian.

## Testing

```bash
pip install -r backend/requirements-dev.txt
python -m pytest backend/tests
```

Nine tests cover the error definitions, province codes, scoring, SHAP, the policy brief template, uploads and the token check. The Azure OpenAI call and the frontend have no automated tests.

## Status and limitations

- **Synthetic data only.** We reduced the noise in the generator to make the signal clearer. High scores show that the model learned the generator. They do not show how it would do on real households.
- **Shocks are easy to spot.** The layoff scenario sets the household head to unemployed, and the model sees employment status. This explains much of its advantage.
- **Simplified PMT.** The PMT score uses nine weighted items. It is not the official formula.
- **Uploaded files** without PMT deciles get them from fixed score bands, so they are less exact than for generated data.
- **Demo security.** Passwords are stored as plain text and any logged-in user who knows a session ID can open that session. Do not upload real household data.
- **Sessions live in memory** and are lost on restart.
- **The live demo is a recording.** It covers West Java in all three scenarios. Other provinces and uploads need the backend, which has no public deployment.

## Team

| Name | Role |
|---|---|
| Jeremy Sean Sitranata | Data Science & ML Lead |
| Takeshi Henderson | Azure & Backend Engineer |
| Stevan Pohan | Frontend & Visualization Engineer |

## Data sources

- [Susenas](https://www.bps.go.id/en), the national socioeconomic survey by Statistics Indonesia (BPS), 2025: spending per person by province.
- [Indonesia Demographic and Health Survey 2017](https://dhsprogram.com/): housing, assets and household size.
- BPS releases of 15 January 2025 on [poverty](https://www.bps.go.id/id/pressrelease/2025/01/15/2401/) and the [Gini ratio](https://www.bps.go.id/id/pressrelease/2025/01/15/2399/): national figures on the dashboard.

## License

This repository has no open-source license. The copyright belongs to the three authors. Ask us before you use, copy, modify or distribute the code.
