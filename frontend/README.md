# Frontend

Static pages without a build step. Setup is in the [main README](../README.md).

| File | Purpose |
|---|---|
| `index.html` | Login |
| `dashboard.html` | National figures and the stored evaluation |
| `analysis.html` | Scenarios, uploads, households to check, SHAP |
| `data-viewer.html` | Household table and CSV export |
| `policy.html` | Policy brief |
| `js/app.js` | API calls, session, charts, demo mode |
| `js/data.js` | Province list |
| `demo/demo.json` | Responses recorded from the API |

## Backend address

On localhost the pages call `http://localhost:8000`. Elsewhere they call `window.RIGHTAID_API_URL`. If it is not set, only the recorded demo runs.

## Demo mode

If the API does not answer, the guest account opens recorded responses and the top bar shows "Demo rekaman". The recording covers Jawa Barat in all three scenarios. Other provinces and uploads need the backend.
