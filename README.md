# CLV Retention Engine (Project 130)

> **Predictive E-Commerce Customer Lifetime Value (CLV) & Behavioral Retention Engine**  
> Powered by Two-Stage Hurdle XGBoost Models, Quantile Uncertainty Bounds, FastAPI, and a React + Vite + Tailwind CSS Frontend.

---

## Overview

The **CLV Retention Engine** processes raw customer transaction logs, cleans cancellations and invalid records, extracts 15 behavioral RFM and inter-purchase gap features, and produces:

1. **Two-Stage Hurdle CLV Predictions** for **180-Day** and **360-Day** forecast horizons:
   - **Stage 1 (Propensity):** $\hat{p} = P(\text{Active in Horizon} \mid X)$ via `XGBClassifier`
   - **Stage 2 (Conditional Spend):** $\hat{y} = \mathbb{E}[\ln(1 + \text{Spend}) \mid \text{Active}, X]$ via `XGBRegressor`
   - **Point Estimate:** $\widehat{\text{CLV}} = \hat{p} \times (\exp(\hat{y}) - 1)$
2. **Quantile Uncertainty Bands (P10, P50, P90)** via `reg:quantileerror` XGBoost regressors.
3. **Quartile Value Tiers:** Segments customers into **Bronze**, **Silver**, **Gold**, and **Platinum** using fixed 360-day CLV quartile cutoffs.
4. **At-Risk High-Value Detection:** Flags Gold and Platinum customers whose recency exceeds their personal inter-purchase gap threshold.

---

## Setup (First Time / Clean Environment)

If `.venv` or `frontend/node_modules` are missing (or if the project folder was moved), set up the Python and Node environments from the project root:

```powershell
# 1. Create Python virtual environment and install backend/ML dependencies
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. Install frontend dependencies and build the static bundle
npm install --prefix frontend
npm run build --prefix frontend
```

---

## Frontend & Running the Application

The frontend is built with **React 18 + Vite + Tailwind CSS** (`frontend/`) and is served directly by FastAPI at `/dashboard` (or via Vite dev server during frontend development).

> **Note:** Invoke tools via `.\.venv\Scripts\python.exe -m ...` rather than `.venv\Scripts\uvicorn` or `.venv\Scripts\pytest` directly, so commands continue working even if the workspace directory is moved.

### Option A: Single Server (FastAPI serving the built React UI)
```powershell
# Start the API + Web Dashboard
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --reload
```
- **Web Dashboard:** [http://127.0.0.1:8000/dashboard](http://127.0.0.1:8000/dashboard)
- **Interactive API Docs:** [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

### Option B: Frontend Dev Mode (Vite HMR + FastAPI)
Run both servers if you are actively editing React components:
```powershell
# Terminal 1: FastAPI backend
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --reload

# Terminal 2: Vite dev server (proxies API calls to :8000)
npm run dev --prefix frontend
```
- **Dev Dashboard:** [http://localhost:5173/dashboard/](http://localhost:5173/dashboard/) (include `/dashboard/`)

### Rebuilding the Frontend Production Bundle
```powershell
npm run build --prefix frontend
```

---

## Frontend Views

- **Portfolio Overview:** Executive KPIs, Value Tier donut & revenue contribution charts, 180d vs 360d scatter plot, and Top Customers with P10–P90 bands.
- **Score CSV:** Drag-and-drop transaction CSV uploader, 1-click 500-row demo dataset scoring, cleaning warnings, and past job switcher.
- **At-Risk Hub:** Gold & Platinum gap-anomaly accounts, 360d revenue at risk, CRM win-back playbooks, and 1-click campaign CSV export.
- **Explorer:** Searchable, sortable, paginated customer directory with a detail modal displaying P10/P50/P90 quantile intervals.
- **What-If Simulator:** Behavioral sliders and presets running real-time inference via `POST /api/simulate`.
- **Benchmarks:** Model metadata, quartile boundaries, 15-feature contract, and out-of-time backtest evaluation metrics.

---

## Project Structure

```text
├── frontend/                      # React + Vite + Tailwind CSS frontend
│   ├── package.json
│   ├── vite.config.js
│   └── src/
│       ├── App.jsx
│       ├── api.js
│       ├── utils.js
│       └── components/
│           ├── ArchitectureView.jsx
│           ├── Badges.jsx
│           ├── CustomerModal.jsx
│           ├── ExplorerView.jsx
│           ├── PortfolioView.jsx
│           ├── RetentionView.jsx
│           ├── SimulatorView.jsx
│           └── UploadView.jsx
├── src/
│   ├── api/
│   │   ├── main.py                # FastAPI endpoints + static SPA serving
│   │   └── schemas.py             # Pydantic request/response schemas
│   ├── cleaning.py                # Transaction log cleaning
│   ├── evaluation.py              # Out-of-time evaluation metrics
│   ├── features.py                # 15-feature RFM & gap engineering
│   ├── scoring.py                 # Hurdle inference, quantiles, tiers
│   └── main.py                    # API entrypoint wrapper
├── models/                        # Pre-trained XGBoost JSON models & metadata
├── data/                          # Raw, sample, and processed data
├── notebooks/                     # EDA, feature engineering, training & export
└── tests/                         # Automated pytest suite
```

---

## Running Tests

```powershell
.\.venv\Scripts\python.exe -m pytest
```
