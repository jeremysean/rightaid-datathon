# Backend

FastAPI service around the trained models. Setup, routes and limitations are in the [main README](../README.md).

| File | Purpose |
|---|---|
| `main.py` | Routes |
| `auth.py` | Login and JWT |
| `config.py` | Settings from `.env` |
| `session_store.py` | Datasets in memory, cleaned up after two hours |
| `services/data_generator.py` | Synthetic households for one province |
| `services/data_loader.py` | Checks and completes uploaded files |
| `services/predictor.py` | Features, scoring, comparison with PMT |
| `services/shap_service.py` | SHAP values for one household |
| `services/policy_brief.py` | Azure OpenAI brief and its template |
| `scripts/record_demo.py` | Records `frontend/demo/demo.json` |

`province_id` accepts a full name (`Jawa Barat`) or a code from `PROVINCE_CODE` in `services/data_generator.py` (`JB`).

## Docker

Build from the repository root, because the image needs files from `model/`:

```bash
docker build -f backend/Dockerfile -t rightaid-api .
docker run -p 8000:8000 --env-file backend/.env rightaid-api
```

The model paths have defaults for local use and for Docker. You do not need to set them.
