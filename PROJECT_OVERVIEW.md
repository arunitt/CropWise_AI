# CropWise AI — Project Overview

> **Living document.** This is the single starting point for understanding, running, testing, and maintaining CropWise AI. Update it whenever screens, APIs, setup steps, data sources, models, or limitations change. See [Documentation map and maintenance](#12-documentation-map-and-maintenance).

**Last updated:** 2026-12-30  
**Current state:** Local full-stack prototype with stored mandi prices, live weather, a bilingual English/Hindi UI, and two experimental ML models trained on synthetic data.  
**Last verification:** frontend tests 25/25 passed; TypeScript check and production build passed; backend tests 68/68 passed.
---

## Contents

1. [Project at a glance](#1-project-at-a-glance)
2. [Quick start](#2-quick-start)
3. [Architecture and data flow](#3-architecture-and-data-flow)
4. [Feature overview](#4-feature-overview)
5. [API reference](#5-api-reference)
6. [Data, models, and evidence status](#6-data-models-and-evidence-status)
7. [Project structure](#7-project-structure)
8. [Testing and verification](#8-testing-and-verification)
9. [ML reproduction commands](#9-ml-reproduction-commands)
10. [Troubleshooting](#10-troubleshooting)
11. [Git, secrets, and ignored local files](#11-git-secrets-and-ignored-local-files)
12. [Documentation map and maintenance](#12-documentation-map-and-maintenance)

---

## 1. Project at a glance

CropWise AI is an agricultural decision-support learning project for Indian farmers. It brings together:

- **Find Suitable Crops** — ranks crops supported by the ML catalogue for a state, district, and season using the **Crop Success model**.
- **Evaluate My Crop** — shows an independent productive-harvest likelihood from the **Crop Success model** and an experimental yield estimate from the **Yield Prediction model** for a selected crop.
- **Weather Insights** — Open-Meteo current conditions, 3/7/14-day forecasts, historical reanalysis, archived forecasts, and model-grid agricultural indicators for a confirmed place.
- **Mandi Insights** — searches stored AGMARKNET mandi quotes by state, district, commodity, and market, with harvest-value arithmetic.
- **Market Intelligence** — compares a crop's stored prices across mandis and states.
- **Cost & Return** — calculates gross return, net profit/loss, break-even price, and break-even quantity from user costs and either stored mandi prices or a manual price.
- **About CropWise AI** — bilingual explanation of purpose, workflow, technology, and limitations.

Core characteristics:

| Aspect | Current implementation |
|---|---|
| Frontend | React 19 + TypeScript + Vite 8; custom CSS; no router or UI framework |
| Backend | Python 3.14 + FastAPI + Pydantic; synchronous `httpx` external calls; SQLite |
| Languages | English (`en`) and Hindi (`hi`), switchable in the top bar |
| Persistence | Only the local mandi SQLite database persists. UI entries are session-only and clear on reload/reopen |
| ML runtime | scikit-learn joblib artifacts loaded by the backend; synthetic-data models only |
| External services | Open-Meteo (weather + geocoding), OpenStreetMap Nominatim (reverse geocoding), optional data.gov.in AGMARKNET |
| Secrets | No API keys in browser code; server-side credentials stay in `.env` |

**Naming note:** earlier documentation grouped work into numbered phases. This overview uses the descriptive names instead:

- **Data Foundation Audit** — the historical data/research audit (documents such as `phase_1_summary.md`).
- **Crop Success model** — the classifier that estimates productive-harvest likelihood (Find Suitable Crops and Evaluate My Crop).
- **Yield Prediction model** — the yield regressor used by Evaluate My Crop.

Directory paths, model metadata keys, internal constants, and API field names keep their original `phase2_` / `phase3_` identifiers for compatibility.

**What this project is not, in its current state:**

- Not a validated real-world crop-yield or crop-success advisory. Models learn rule-based synthetic data and are explicitly experimental.
- Not a farm-record system: there are no user accounts and no saved farm/soil/expense history.
- Not a multi-year mandi price history database: the current SQLite snapshot contains one arrival date.
- Not an LLM application and does not require a paid API or paid ML service.

---

## 2. Quick start

All commands below use Windows PowerShell from the project root unless noted.

### Prerequisites

- Python 3.14 recommended (project `.python-version` is `3.14.2`).
- Node.js `24.24.0` recommended; Vite requires Node `^20.19.0` or `>=22.12.0`. The local workspace may use `.tools\node-v24.24.0-win-x64`, but `.tools` is ignored and is not included in fresh clones.
- Do not commit `.env`, `.venv`, `.tools`, local temp files, or build output. The runtime database and AGMARKNET snapshot are tracked for fresh clones.

### Install backend dependencies

On a fresh clone, create the virtual environment first:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

### Stored mandi database and AGMARKNET source

The UI's mandi features read `data/cropwise.sqlite3` in read-only mode. A ready-to-use database with the imported 17,315-row AGMARKNET snapshot is tracked, so mandi features work immediately after cloning.

The source snapshot is also tracked as `data/input/agmarknet_mandi_prices_2026-12-21.csv`. For importer checks, a small tracked sample file `data/sample/mandi_sample.csv` (3 AGMARKNET-format rows) is included. Import the sample into a separate local database if you do not want to modify the tracked database:

```powershell
$env:PYTHONPATH = (Resolve-Path .\backend).Path
.\.venv\Scripts\python.exe -B -m app.mandi_import --file .\data\sample\mandi_sample.csv --database .\data\cropwise_sample_check.sqlite3
```

To rebuild the tracked snapshot into a separate local database, pass the tracked AGMARKNET CSV with `--file`:

```powershell
$env:PYTHONPATH = (Resolve-Path .\backend).Path
.\.venv\Scripts\python.exe -B -m app.mandi_import --file .\data\input\agmarknet_mandi_prices_2026-12-21.csv --database .\data\cropwise_rebuilt.sqlite3
```

Other CSV/XLSX files under `data/input/` remain local and ignored by Git.

Required CSV columns are `State`, `District`, `Market`, `Commodity`, `Variety`, `Grade`, `Arrival_Date`, `Min_x0020_Price`, `Max_x0020_Price`, and `Modal_x0020_Price`. Dates may be `DD/MM/YYYY` or ISO (`YYYY-MM-DD`); prices must be numeric with minimum ≤ modal ≤ maximum. XLSX files must contain exactly one worksheet.

Optional arguments:

- `--file <path>` — import one specific CSV/XLSX file.
- `--input-dir <dir>` — scan a directory (default `data/input`); use `--file` if more than one candidate exists.
- `--database <path>` — override the default `data/cropwise.sqlite3`.

The importer preserves the original file, records import rows/errors, prevents exact duplicate observations, retains conflicting-price observations, and flags them for review. Tracked snapshot: **17,315 observations**, **1 arrival date (`2026-12-21`)**, **27 state labels**, **519 district labels**, **276 commodity labels**, zero review flags.

### Start the backend

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload
```

- API base: `http://127.0.0.1:8000`
- Swagger docs: `http://127.0.0.1:8000/docs`
- Health check: `GET http://127.0.0.1:8000/health`

### Start the frontend

In a second terminal, from `frontend/`, using system `npm` on a fresh clone:

```powershell
cd frontend
npm install
npm run dev
```

In the local workspace where `.tools` exists, `& ..\.tools\node-v24.24.0-win-x64\npm.cmd` can be used instead of `npm`.

- App URL: `http://127.0.0.1:5173/`
- Vite proxies `/api` requests to `http://127.0.0.1:8000` (`frontend/vite.config.ts`).
- Start the backend before using the app; otherwise API calls fail in the browser.

### Build the frontend for production

```powershell
cd frontend
npm run build
```

Output goes to `frontend/dist/` (ignored). `npm run preview` serves the built output locally.

---

## 3. Architecture and data flow

```text
Browser (React 19 + Vite, EN/HI)
  │  fetch("/api/...")
  ▼
Vite dev proxy /api → http://127.0.0.1:8000
  ▼
FastAPI backend (backend/app/main.py)
  ├─ SQLite read-only (data/cropwise.sqlite3)
  │    ├─ stored mandi observations
  │    ├─ paginated price search
  │    └─ suggestion ranking (state/district/commodity)
  ├─ ML service (backend/app/ml_service.py)
  │    ├─ catalogue: data/synthetic_india_v1/{crop,region}_profiles.json
  │    ├─ Crop Success model artifact: ml/phase2_crop_success/artifacts/best_model_calibrated.joblib
  │    └─ Yield Prediction model artifact: ml/phase3_yield_prediction/models/best_yield_model.joblib
  ├─ Open-Meteo
  │    ├─ forecast / reanalysis / archived-forecast APIs
  │    └─ geocoding API
  ├─ OpenStreetMap Nominatim (reverse geocoding for GPS use)
  └─ data.gov.in AGMARKNET (optional; only /api/v1/market-prices)
```

Key architectural points:

- **No API keys reach the browser.** All third-party calls are proxied through the backend. The only browser-direct action is the browser Geolocation API for coordinates.
- **No database writes from the API.** SQLite is opened with `mode=ro`; only the separate `mandi_import` CLI writes. A missing database returns `503` rather than silently creating one.
- **No frontend routing library.** `App.tsx` holds a `view` state and conditionally renders one of eight views.
- **No UI persistence.** Dashboard location, filters, ML drafts, weather inputs, and cost inputs reset on reload. On mount the frontend removes the legacy key `cropwise.dashboardLocation.v1` from `localStorage`.
- **ML models are loaded lazily and cached** in backend process memory. A missing model artifact returns `503`; an unsupported crop/state/district/season combination returns `422`.
- **Weather calls are cached in memory per backend process** (bounded LRU, 64 entries; TTL 10 minutes for forecast, 6 hours for non-forecast) with a conservative request budget and rate-limit handling.

---

## 4. Feature overview

### 4.1 Global shell and session behavior

- Top bar: CropWise AI brand/home button and English/Hindi toggle (`EN` / `हिंदी`). Language choice affects UI labels and copy; it is not persisted across reloads.
- Left navigation (or responsive nav) exposes: Dashboard, Find Suitable Crops, Evaluate My Crop, Weather Insights, Mandi Insights, Market Intelligence, Cost & Return, About CropWise AI.
- Every form uses `autoComplete="off"` and raw inputs use `autoComplete="off"` to avoid browser restoration of previous entries.
- Opening or refreshing the app shows a clean state: **no default Rajasthan/Jaipur values, no remembered farm location, no previous form entries**.
- Applying a farm location from the Dashboard updates the current session's shared location (used by the Dashboard weather card and as defaults in crop, evaluation, and cost forms). It is intentionally not saved to browser storage.
- The specific inline “these estimates are for guidance only…” notices were removed from the Find Suitable Crops and Evaluate My Crop screens. The API still returns synthetic-data disclaimer metadata, and the About page explains experimental limitations.

### 4.2 Dashboard

**Components:** welcome hero, two journey cards, Farm location card, Dashboard weather card.

- **Find Suitable Crops / Evaluate My Crop cards** jump directly to those views.
- **Farm location card**:
  - State and District inputs backed by stored-mandi autocomplete (`/api/v1/mandi-suggestions`).
  - Optional village/town text input.
  - **Use my current location** requests browser geolocation, then reverse-geocodes coordinates through the backend (OpenStreetMap/Nominatim). Rough network/IP results with accuracy worse than 25 km are not auto-applied.
  - **Use this location** applies State + District (required) to the session and increments a revision counter so dependent views refresh their default location.
  - Copy explains that entries clear on reload/reopen and that GPS coordinates are sent for reverse lookup.
- **Dashboard weather card**:
  - With no session location, shows a setup prompt.
  - With a location, finds matching places via Open-Meteo geocoding; if multiple match, asks the user to choose one.
  - Displays today's forecast temperature, rain, and high for the confirmed place using Open-Meteo. Supports retry on failure.

### 4.3 Find Suitable Crops (`CropRecommendationView.tsx`)

- **Model used:** Crop Success model (crop-success classifier) only. No yield predictions are shown here.
- **Required inputs:** state, district, season (`Kharif`, `Rabi`, `Zaid`, `Perennial`) constrained by the ML catalogue.
- **Optional inputs** (collapsible sections): land area (for later evaluation, not used for Crop Success model ranking), soil type, regional soil group, soil pH, N/P/K, organic carbon, irrigation availability/type, fertilizer type/quantity/unit, organic manure usage/quantity/unit, farming method, land-preparation method, previous crop/season, sowing date.
  - The request schema and frontend payload deliberately exclude electrical conductivity (EC) and `land_area_unit`; land area is always hectares.
- **Results:**
  - Supported crops for the selected state and season ranked by model-estimated productive-harvest likelihood.
  - Handles ties explicitly (tied crops share a rank and show a “Tie” label; no invented tie-breaker).
  - Top 5 shown initially with “Show all” toggle.
  - Each result shows likelihood, supporting/limiting model factors, optional inputs that may refine the result, and an **Evaluate this crop** button that prefills Evaluate My Crop with the draft and jumps there.
  - Provenance summary distinguishes farmer-provided, external, derived, and missing optional inputs.
  - Backend returns a clear message when no supported crops match the selected state/season.
- **Unsupported combinations:** backend returns `422` with a readable detail; frontend shows the error.
- **Important:** probabilities are synthetic-model outputs, not real-world validated success probabilities.

### 4.4 Evaluate My Crop (`CropEvaluationView.tsx`)

- **Models used:** the Crop Success model classifier and the Yield Prediction model regressor run **independently** and are returned together. One can be available while the other is unavailable.
- **Required inputs:** state, district, season, supported crop, prediction stage.
- **Stages:**
  - `before_sowing`: no sowing date is required; uses available historical/climate context without realized future weather.
  - `during_growth`: sowing date is required for the yield estimate. Elapsed growing days and observation progress fraction are computed from today's date and the crop's average catalogue duration. A future sowing date is rejected.
- **Optional inputs:** same soil, irrigation, practice, previous-crop, and sowing date fields as recommendations, plus optional **land area (hectares)**.
  - Land area is used only for the post-prediction arithmetic `Estimated Total Production = Predicted Yield × Land Area`; it is not an ML feature.
  - Yield is reported in tonnes per hectare (t/ha).
- **Result blocks:**
  - **Productive Harvest Assessment** (Crop Success model): likelihood percentage, meter, supporting/limiting factors, optional missing-input hints.
  - **Estimated Yield** (Yield Prediction model): predicted t/ha, elapsed days/progress when applicable, weather source label, and total production if land area was provided. If `during_growth` has no sowing date, yield is marked unavailable while the Crop Success model result still displays.
  - **Data provenance summary**: farmer-provided, external, derived, and missing optional fields.
- **Validation/errors:** unsupported crop for the selected state/season is rejected; the UI also warns if searched crop text is unsupported.

### 4.5 Weather Insights (`WeatherPanel.tsx`, `weather.ts`, `backend/app/weather.py`)

- **Location selection is separate from the Dashboard/session location** and can be changed independently. A button allows loading the current session's farm location if one is set.
- **Location workflow:**
  - Select/type state and district from the verified geography catalogue, optional place name, then **Find**. Matching uses Open-Meteo geocoding filtered to India and the selected state/district.
  - If no geocoding match is found, the backend can offer a **District Center Estimate** from verified district-center coordinates. The user must explicitly click **Confirm & use district center**. Copy warns that model-grid weather at a district center may differ from an individual farm.
  - Manual latitude/longitude entry is available in a collapsible section.
- **Data modes:**
  - **Forecast:** current conditions + 3, 7, or 14-day forecast (default 7).
  - **Historical:** Open-Meteo historical reanalysis, date range from 1940-01-01 to before today, up to 31 days inclusive (route rejects ranges of 31+ day difference).
  - **Archived forecast:** archived forecast model data from 2022-01-01 to before today, same range limits; explicitly labelled as saved model forecasts, not observations.
- **Displayed content:**
  - Current-condition metric cards (temperature, feels-like, humidity, rain, wind, cloud, pressure, UV, condition).
  - Daily minimum/maximum temperature chart and precipitation chart.
  - **Agricultural Weather Insights** derived strictly from returned model data: total rainfall, rainy days (≥1 mm), high-temperature days (≥35 °C), low-temperature days (≤5 °C), ET₀, sunshine hours, VPD, and modelled soil temperature/moisture by separate model depth layers.
  - Collapsible raw daily and hourly tables, including a variable selector.
  - Explicit provenance/limitation text: model-grid estimates, not direct farm or soil-lab measurements.
- **Backend details:**
  - Open-Meteo endpoints: `/v1/forecast`, archive API (`archive-api`), historical forecast API, and geocoding API.
  - Errors are translated to `422` (validation), `429` (rate/budget), or `503` (provider unavailable).
  - No Open-Meteo API key is configured.
  - Reverse geocoding uses OpenStreetMap Nominatim with a 1 req/sec spacing, two attempts, and a bounded 256-entry LRU cache.

### 4.6 Mandi Insights (`App.tsx` mandi view, `marketPrices.ts`, `SuggestionInput.tsx`)

- **Current data mode:** stored SQLite `/api/v1/mandi-prices`. `USE_LIVE_AGMARKNET = false`; the history/current tabs are hidden.
- **Search filters:**
  - State, District, Commodity with hierarchical autocomplete from stored data; suggestions are scoped to parent selections (district to state, commodity to state/district).
  - Suggestion failures are non-blocking: arbitrary typed text is still allowed in price search.
  - Market free-text filter.
- **Results:**
  - First page of 50 stored records (deterministic ordering: newest arrival date then newest ID), with total count. No next/previous page control in this view.
  - Summary shows latest arrival date, data source, trend availability message, and review warning if any record has `needs_review`.
  - Table columns: date, market/district, crop, min, modal, max price in ₹/quintal.
- **Harvest value calculator:**
  - Enter quantity and unit: quintal, kg, or tonne.
  - Converts to quintals and multiplies by the minimum, average modal (falling back to combined min/max if no modal values), and maximum prices from the loaded records.
  - Clearly labelled as an estimate.
- **Live AGMARKNET mode (retained but disabled):**
  - Set `USE_LIVE_AGMARKNET = true` in `frontend/src/App.tsx` to expose history/current tabs and call `/api/v1/market-prices`.
  - That route requires `DATA_GOV_IN_API_KEY` and defaults `state="Rajasthan"` when state is omitted. Review that default and API terms before enabling in a user-facing environment.

### 4.7 Market Intelligence (`MarketIntelligencePanel.tsx`)

- **Purpose:** compare one crop's stored mandi prices across mandis and states.
- **Inputs / controls:**
  - Crop (autocomplete from stored commodities).
  - Comparison level: **Whole country (all India)** or **State-wise**.
  - Optional state selector when state-wise.
  - Optional mandi/district filter text.
- **Loading:** fetches all stored pages for the selected crop via repeated `/api/v1/mandi-prices` calls (`limit=100`), capped at 3,000 records; shows a truncated notice if the cap is reached.
- **Outputs:**
  - Summary metrics: minimum price, average modal price, maximum price, number of mandis, number of states, price quote count, scope label.
  - Mandi-wise comparison table with sortable min/modal/max columns and “show 25 more / show all” paging.
  - Country mode also shows a state-wise summary table (min/modal/max, mandis, quotes).
  - Historical price trend: per-date min/modal/max and quote count rendered only when records span multiple arrival dates. Current one-day snapshot shows the “trend unavailable” message.
  - Note that prices are reported wholesale ₹/quintal, not guaranteed farm-gate prices, and may mix varieties/grades.

### 4.8 Cost & Return (`ProfitReturnPanel.tsx`)

- **Purpose:** simple deterministic economics calculator, not ML.
- **Inputs:**
  - Optional location and market: state, district, commodity, mandi. Defaults to the current session farm location if one was applied, otherwise empty.
  - Quantity + unit (quintal, kg, tonne).
  - Investment (₹) categories: seeds, fertilizer, labor, irrigation, other; blanks count as 0.
  - Price basis:
    - **Use mandi price (recommended):** automatically fetches stored `/api/v1/mandi-prices` records (50-record first page) when crop/location changes, with 250 ms debounce. Handles empty results and errors.
    - **Enter my price:** manual ₹/quintal input; no mandi fetch required.
- **Calculations:**
  - Quantity converted to quintals (`kg / 100`, `tonnes × 10`).
  - Mandi price basis summary: minimum, average modal (fallback to min/max prices if no modal), maximum across loaded records.
  - Rows: for mandi mode, min/average/max scenarios; for manual mode, one “price used” row.
  - Gross return = quintals × price/quintal.
  - Net return = gross return − total investment.
  - Break-even price = total investment / quintals.
  - Break-even quantity = total investment / scenario price per quintal.
  - Highlighted outcome uses the average/modal row in mandi mode and shows profit/loss badge.
  - Displays records used, latest arrival date, source, and an “estimate only” note.

### 4.9 About CropWise AI (`AboutCropWise.tsx`)

- Static bilingual page covering purpose, three-step workflow, technology components, transparency/limits, and project information.
- Illustrative SVG field graphic; no data fetching.
- Explicitly notes that ML outputs are exploratory, weather is model data, and the project does not replace local agricultural advice or field measurements.

---

## 5. API reference

All routes are served by `backend/app/main.py` and its included routers. Interactive documentation is at `/docs`.

| Method | Path | Purpose | Key inputs / notes |
|---|---|---|---|
| `GET` | `/health` | Local process liveness | No auth; returns `{"status":"ok"}` |
| `GET` | `/api/v1/mandi-suggestions` | Autocomplete from stored mandi values | `field` = `state` / `district` / `commodity` (required); `q` (≤100 chars); optional `state`, `district`; `limit` 0–5000 (0 = no cap). Returns exact flag, status, suggestions |
| `GET` | `/api/v1/mandi-prices` | Paginated stored mandi observations (read-only SQLite) | Optional `state`, `district`, `commodity`, `market` (case-insensitive, trimmed); `limit` 1–100 (default 20); `offset` 0–100000; returns `{records,total,limit,offset}`; `503` if DB unavailable |
| `GET` | `/api/v1/market-prices` | Live AGMARKNET proxy via data.gov.in | `resource` = `history` (default) / `current`; `state` default `Rajasthan`; optional `district`, `commodity`; `limit` 1–100; `offset` ≥0; requires `DATA_GOV_IN_API_KEY`; `503` if unconfigured, `504` timeout, `502` upstream errors, `503` upstream 429 |
| `GET` | `/api/v1/ml/catalogue` | Supported ML crops, states, districts, seasons, combinations | Returns counts, valid combinations, synthetic-data disclaimer; `503` if catalogue/model unavailable |
| `POST` | `/api/v1/crop-recommendations` | Crop Success model ranking for state/district/season | JSON body: required `state`, `district`, `season`; optional soil/water/practices/sowing/weather fields. Returns ranked recommendations, factors, missing hints, provenance; `422` unsupported combo |
| `POST` | `/api/v1/crop-evaluations` | Crop Success + Yield Prediction model evaluation for one crop | Same fields plus required `crop_id` and `prediction_stage` (`before_sowing` default, `during_growth`); returns independent `phase2_success` and `phase3_yield` objects (stable API field names) |
| `GET` | `/api/v1/weather` | Open-Meteo weather + agricultural summary | Required `latitude` (-90..90), `longitude` (-180..180); `mode` = `forecast` / `historical` / `archived_forecast`; `forecast_days` = 3/7/14; for non-forecast, required `start_date`, `end_date`; forecast rejects dates; range rules as above |
| `GET` | `/api/v1/weather/catalogue` | Verified Indian weather geography catalogue | Returns states, district proxy metadata, allowed/default forecast days, counts |
| `GET` | `/api/v1/weather/district-fallback` | Verified district-center coordinates for explicit confirmation | Required `state`, `district`; returns `available` and either proxy coords + limitation or a reason |
| `GET` | `/api/v1/weather/locations` | Geocode places in India filtered by state/district | Required `state`, `district`; optional `name` (defaults to district); returns candidate places with coords |
| `GET` | `/api/v1/weather/reverse-location` | Reverse-geocode GPS coordinates | Required `latitude`, `longitude`; returns `state`, `district`, `place`; `503` if lookup unavailable |

Error conventions:

- `422` — validation or unsupported ML combination (invalid season/state/district/crop, future sowing date, bad date range).
- `429` — weather upstream or local request-budget limit reached.
- `502` / `504` — AGMARKNET upstream failures/timeouts.
- `503` — missing DB, missing ML artifact, unconfigured AGMARKNET key, or weather provider unavailable.

---

## 6. Data, models, and evidence status

### 6.1 Runtime data assets

| Asset | Location | Type / status | Used by |
|---|---|---|---|
| Stored mandi observations | `data/cropwise.sqlite3` (tracked) | Reported AGMARKNET market quotes; one-day snapshot (`2026-12-21`); app assumes ₹/quintal; flagged conflicts retained | Mandi Insights, Market Intelligence, Cost & Return, autocomplete |
| AGMARKNET source snapshot | `data/input/agmarknet_mandi_prices_2026-12-21.csv` (tracked) | 17,315-row AGMARKNET source CSV for the stored mandi database; other files under `data/input/` are ignored | `mandi_import` CLI, reproducibility |
| Tracked mandi sample | `data/sample/mandi_sample.csv` (tracked) | 3-row AGMARKNET-format CSV for fresh clones and importer checks | `mandi_import` CLI, onboarding |
| ML catalogue crop profiles | `data/synthetic_india_v1/crop_profiles.json` (tracked) | 50 crop entries with categories, durations, valid state/season mappings; used as ML catalogue and simulator input | ML catalogue, ML feature mapping |
| ML catalogue region profiles | `data/synthetic_india_v1/region_profiles.json` (tracked) | 36 states/UTs, 124 real districts, region groups, agro-climatic zones, soil context; 746 valid crop×state×season combos total | ML catalogue, weather geography catalogue |
| Synthetic India dataset | `data/synthetic_india_v1/synthetic_india_dataset.csv` (local, ignored) | 5,000 rule-based synthetic rows; training input for the Crop Success model | Offline Crop Success model training only |
| Crop Success model artifacts | `ml/phase2_crop_success/artifacts/` (tracked) | `best_model_calibrated.joblib`, `model_metadata.json`; ignored raw duplicate artifact | Crop recommendations and Crop Success evaluation |
| Yield Prediction dataset | `ml/phase3_yield_prediction/data/phase3_yield_dataset.csv` (generated locally; not present until generation runs) | 10,000 synthetic paired records (5,000 scenarios × before_sowing/during_growth) | Offline Yield Prediction model training only; not required at runtime |
| Yield Prediction model artifacts | `ml/phase3_yield_prediction/models/` (tracked) | `best_yield_model.joblib`, `model_metadata.json` | Yield Prediction evaluation |
| Weather data | External Open-Meteo | Model forecasts, historical reanalysis, archived forecasts; not field observations | Weather Insights, Dashboard weather |
| Historical research data/docs | `research/` (local, ignored), root `*.md` (local, ignored) | Wheat/DES/ERA5 research panels, audits, experiments, reports; not used by the running app | Documentation and offline analysis |
| Rajasthan district coordinate fallback | `research/rajasthan_wheat_district_coordinates.csv` (tracked) | Verified city/headquarters proxy coordinates used when a Rajasthan district is resolved through the district fallback endpoint | Weather district fallback |

Notes:

- If the local SQLite DB is missing, stored-price endpoints return `503`; import the tracked sample or another CSV/XLSX first (Section 2).
- The two profile JSONs and model artifacts are required at runtime. Model metadata is committed locally in this checkout; `.gitignore` rules determine what Git can track.
- Internal compatibility names: `ml/phase2_crop_success/`, `model_metadata.json` values such as `"phase": "phase2_crop_success"`, `PHASE2_*` constants, and API fields `phase2_success` / `phase3_yield` refer to the Crop Success and Yield Prediction models respectively. These identifiers are intentionally unchanged to avoid breaking code or API consumers.
- `backend/app/data/crop_knowledge.json` and historical assessment endpoints mentioned in `research/agricultural_intelligence_phase.md` are **not present in this checkout** and are not part of the current runtime. Treat that research document as historical.

### 6.2 Crop Success model — classifier

| Item | Detail |
|---|---|
| Artifact | `ml/phase2_crop_success/artifacts/best_model_calibrated.joblib` |
| Algorithm | Gradient boosting classifier; selected calibration = uncalibrated (lowest validation Brier) |
| Target | `crop_success_label` = 1 when synthetic yield ratio to regional attainable yield ≥ 0.70 |
| Training data | `data/synthetic_india_v1/synthetic_india_dataset.csv`: 5,000 synthetic rows, 50 crops, 36 states/UTs |
| Split | Stratified 60% train (3,000) / 20% validation (1,000) / 20% untouched test (1,000); zero exact overlap |
| Features | 44 allowlisted: 16 categorical, 20 numeric, 8 missingness indicators; leakage/simulator diagnostics excluded |
| Test metrics | Accuracy 0.9590, precision 0.9394, recall 0.9563, F1 0.9478, ROC-AUC 0.9893, Brier 0.0347, log loss 0.1256, ECE 0.0178 |
| Reported caveats | Trained solely on simulator outputs; strong shared scenario correlations; every crop only appears in valid state/season pairs; tiny per-crop test slices; no real-world validation |

Runtime mapping highlights:

- Optional missing numeric inputs remain missing and are handled by the trained pipeline; categorical gaps map to explicit missing token.
- Backend supplies catalogue-derived context (crop category, cycle, region group, agro-climatic zone, coordinates) and converts fertilizer/manure units to model units.
- Model likelihood labels are “model-estimated productive-harvest likelihood” and include only synthetic-data provenance.

### 6.3 Yield Prediction model — regressor

| Item | Detail |
|---|---|
| Artifact | `ml/phase3_yield_prediction/models/best_yield_model.joblib` |
| Algorithm | Combined gradient boosting regressor on `log1p` target, supporting both prediction stages |
| Target | `yield_tonnes_per_hectare = production_tonnes / harvested_area_hectares` |
| Training data | 10,000 synthetic records from 5,000 scenarios (crop × district × season × year); paired before_sowing (5,000) and during_growth (5,000) |
| Split | `GroupShuffleSplit` by `scenario_id`: 60% train (3,000 scenarios / 6,000 rows), 20% val (1,000 / 2,000), 20% untouched test (1,000 / 2,000); zero paired-record overlap |
| Features | 56 allowlisted: 25 categorical + 31 numeric, including prediction stage, source metadata, timing-safe weather views, soil/practice inputs; target/production/area/IDs excluded |
| Test metrics (overall) | MAE 2.0551 t/ha, RMSE 4.2418 t/ha, R² 0.8088 (baseline crop-median: MAE 2.6875, RMSE 5.0330, R² 0.7308) |
| Test by stage | before_sowing MAE 2.0658 / RMSE 4.2844 / R² 0.8049; during_growth MAE 2.0444 / RMSE 4.1988 / R² 0.8127 |
| Reported caveats | Synthetic ranges/assumptions, not real observations; overall R² partly reflects cross-crop scale differences; small test slices for some crops; year is a numeric feature so unseen-year extrapolation is unvalidated |

Runtime mapping highlights:

- **before_sowing:** no realized future weather; observed-weather fields remain blank/missing.
- **during_growth:** requires a sowing date for yield in the UI; backend computes elapsed days and observation progress against average crop duration; only explicitly supplied observed/forecast weather is used, never fabricated.
- **total production:** `predicted_yield_t_ha × land_area_ha`, deterministic calculation, not ML output.

### 6.4 Data honesty boundary

| Data | Evidence level | Must not be presented as |
|---|---|---|
| Stored mandi quotes | Source-reported market prices, single-day snapshot, no independent ground-truth verification | Guaranteed sale price, farm-gate price, multi-year trend |
| Open-Meteo weather | Model-grid forecast/reanalysis/archived forecast | Direct farm sensor/station measurement |
| Crop Success likelihood | Synthetic-data model fit | Real-world guaranteed success probability |
| Yield Prediction yield | Synthetic-data model fit | Validated real farm yield forecast |
| Data Foundation Audit research (DES/ERA5/India dataset) | Audited local research assets, not app runtime | Production-trained real-world model evidence |

The detailed Data Foundation Audit remains in `phase_1_summary.md`, `data_inventory.md`, `data_quality_report.md`, `data_compatibility.md`, and `ml_data_readiness.md`. Those documents use the original phase numbering, and `phase_1_summary.md` states that model development had not yet started; they describe the earlier data-foundation audit and do not reflect the later experimental Crop Success and Yield Prediction models and implemented screens now present in the codebase.

---

## 7. Project structure

```text
CropWise AI/
├─ backend/
│  ├─ app/
│  │  ├─ main.py                 # FastAPI app, mandi/market routes, health
│  │  ├─ database.py             # SQLite schema, read-only connection
│  │  ├─ market_repository.py    # parameterized observation queries, fingerprints
│  │  ├─ mandi_import.py         # CLI CSV/XLSX importer
│  │  ├─ mandi_suggestions.py    # prefix/partial/fuzzy suggestion ranking
│  │  ├─ market_data.py          # live AGMARKNET client + normalization
│  │  ├─ ml_routes.py            # ML request schemas and HTTP endpoints
│  │  ├─ ml_service.py           # feature mapping, model loading, prediction, explanations
│  │  ├─ weather.py              # Open-Meteo, geocoding, Nominatim, summaries, cache/budget
│  │  ├─ weather_routes.py       # weather/geography HTTP routes
│  │  └─ settings.py             # .env loading
│  ├─ tests/                     # unittest suites
│  └─ requirements.txt
├─ frontend/
│  ├─ src/
│  │  ├─ App.tsx                 # shell, nav, Dashboard, Mandi Insights, shared session location
│  │  ├─ CropRecommendationView.tsx
│  │  ├─ CropEvaluationView.tsx
│  │  ├─ WeatherPanel.tsx / weather.ts / weather.css
│  │  ├─ MarketIntelligencePanel.tsx
│  │  ├─ ProfitReturnPanel.tsx
│  │  ├─ DashboardWeatherCard.tsx
│  │  ├─ SuggestionInput.tsx / mandiSuggestions.ts
│  │  ├─ marketPrices.ts
│  │  ├─ mlApi.ts
│  │  ├─ AboutCropWise.tsx / about.css
│  │  ├─ main.tsx
│  │  └─ styles.css / marketSections.css / mlViews.css / weather.css
│  ├─ tests/                     # Node test suites
│  ├─ package.json / package-lock.json
│  ├─ vite.config.ts / tsconfig.json / index.html
│  └─ README.md
├─ data/
│  ├─ cropwise.sqlite3           # tracked runtime mandi database
│  ├─ input/
│  │  └─ agmarknet_mandi_prices_2026-12-21.csv  # tracked source snapshot
│  ├─ sample/
│  │  └─ mandi_sample.csv        # tracked 3-row sample for fresh clones
│  └─ synthetic_india_v1/        # tracked crop/region profiles; other synthetic files local
├─ ml/
│  ├─ phase2_crop_success/       # Crop Success model: feature config, training/ranking scripts, artifacts, summary
│  └─ phase3_yield_prediction/   # Yield Prediction model: data generation, training, evaluation, models, summary
├─ research/                     # local research, except tracked rajasthan_wheat_district_coordinates.csv
├─ *.md                          # local project docs (ignored by current .gitignore)
├─ .env.example                  # tracked placeholder template
├─ .env                          # local secrets, ignored
├─ .gitignore
├─ .python-version
└─ PROJECT_OVERVIEW.md           # this living document (tracked via .gitignore exception)
```

---

## 8. Testing and verification

### Frontend

From `frontend/`:

```powershell
$env:PATH = (Resolve-Path ..\.tools\node-v24.24.0-win-x64).Path + ';' + $env:PATH
node --test tests/*.test.mjs
npx tsc --noEmit
npm run build
```

Coverage highlights (25 tests):

- Numeric input validation: non-negative values are enforced, negative key/paste changes are rejected, and land area requires a strictly positive value.
- Mandi suggestions: parent scoping, cancellation, arbitrary text usable.
- Market prices: filter building, SQLite endpoint mapping, empty/error handling, harvest estimate math.
- ML API helpers: payload excludes EC/`land_area_unit`, crop filtering, elapsed days, total production.
- Weather: location/reverse-location requests, forecast durations, historical range rules, catalogue/fallback endpoints, EN/HI helpers, agricultural summary soil-depth separation.

### Backend

From project root:

```powershell
$env:PYTHONPATH = (Resolve-Path .\backend).Path
.\.venv\Scripts\python.exe -B -m unittest discover -s backend/tests
```

- Current result: **68 tests ran, 68 passed, 0 failed**.
- Suggestion `limit` contract: `limit=0` means uncapped (used by the frontend to browse the full suggestion list), valid values are `0–5000`, and invalid values such as `-1` or `5001` return `422`.
- Test coverage includes mandi API/import/suggestions, ML feature/endpoint integration, and weather provider/cache/location/validation behavior.

### Browser/manual checks performed for recent UI work

- Pre-seeded `localStorage["cropwise.dashboardLocation.v1"]` with Rajasthan/Jaipur; after reload, the legacy key was removed and no Rajasthan/Jaipur text or default values appeared.
- Entered Rajasthan/Jaipur manually, applied “Use this location”, refreshed: all location fields cleared and no storage was written.
- No inline synthetic-model disclaimer paragraphs remain in Find Suitable Crops / Evaluate My Crop.

---

## 9. ML reproduction commands

These regenerate synthetic data or models and overwrite outputs. Run intentionally from the project root; they are not part of normal app startup.

**Crop Success model (crop-success classifier):**

```powershell
.\.venv\Scripts\python.exe -B ml\phase2_crop_success\train_and_evaluate.py
.\.venv\Scripts\python.exe -B ml\phase2_crop_success\rank_crops.py
```

**Yield Prediction model (yield regressor):**

```powershell
.\.venv\Scripts\python.exe -B ml\phase3_yield_prediction\data_generation\generate_dataset.py
.\.venv\Scripts\python.exe -B ml\phase3_yield_prediction\data_generation\validate_dataset.py
.\.venv\Scripts\python.exe -B -u ml\phase3_yield_prediction\training\train_and_compare.py
.\.venv\Scripts\python.exe -B ml\phase3_yield_prediction\evaluation\predict_sample.py
```

For methodology, metrics, and limitations, see `ml/phase2_crop_success/PHASE2_SUMMARY.md` and `ml/phase3_yield_prediction/reports/PHASE3_SUMMARY.md`.

---

## 10. Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| Mandi screens show database error / `503` | `data/cropwise.sqlite3` missing or unreadable. Restore it from Git or import the tracked AGMARKNET snapshot/sample into a new local database with `PYTHONPATH` set to `backend` (Section 2). |
| `AGMARKNET is not configured` on `/api/v1/market-prices` | `DATA_GOV_IN_API_KEY` missing in `.env`; restart backend. Not needed for stored-data UI mode. |
| ML screens show catalogue/model unavailable | Ensure both profile JSONs and joblib artifacts exist and backend dependencies (`scikit-learn`, joblib as installed via requirements) are present. Check backend logs. |
| `422` on crop recommendation/evaluation | State/district/season/crop combination is not in the synthetic catalogue, or sowing date is in the future. Use the constrained selectors. |
| Weather says unavailable or rate-limited | Open-Meteo network/upstream issue or per-process budget exceeded (400/min, 3,000/hour, 6,000/day reserved calls). Wait and retry. |
| Frontend loads but API calls fail | Backend not running on `127.0.0.1:8000`, or frontend not served through Vite proxy. Start backend first. |
| Live data toggle causes unexpected Rajasthan results | `/api/v1/market-prices` defaults `state` to `Rajasthan` when omitted, and requires a valid data.gov.in key. |
| Location/fields reappear after reload | Expected behavior is a clean state. Check for stale app code or browser extension autofill; the app clears legacy key and disables autocomplete. |
| `npm run dev` unavailable | Install Node.js ≥22.12 on `PATH` (fresh clones do not include `.tools`); install dependencies with `npm install`. |

---

## 11. Git, secrets, and ignored local files

- **Secrets:** `.env` is ignored; `.env.example` is tracked and must stay blank. Do not print or commit `DATA_GOV_IN_API_KEY` or any future key.
- **Ignored by `.gitignore`:** `.venv/`, `.tools/`, `.tmp/`, `__pycache__/`, `node_modules/`, `dist/`, `*.tsbuildinfo`, `.env*` (except `.env.example`), `*.sqlite3` (except `data/cropwise.sqlite3`), `*.db`, weather cache, `data/models/`, `data/*` (except the two runtime profile JSONs under `data/synthetic_india_v1/`, `data/sample/mandi_sample.csv`, `data/cropwise.sqlite3`, and `data/input/agmarknet_mandi_prices_2026-12-21.csv`), `best_model_raw.joblib`, `research/*` (except `research/rajasthan_wheat_district_coordinates.csv`), and all `*.md` files except `PROJECT_OVERVIEW.md`.
- **This document is tracked:** `.gitignore` ignores `*.md` but allowlists `!PROJECT_OVERVIEW.md`, so this living document is versioned while other root Markdown notes stay local/ignored.
- **Tracked runtime essentials:** `data/cropwise.sqlite3`, `data/input/agmarknet_mandi_prices_2026-12-21.csv`, `research/rajasthan_wheat_district_coordinates.csv`, `data/synthetic_india_v1/crop_profiles.json`, `data/synthetic_india_v1/region_profiles.json`, `data/sample/mandi_sample.csv`, Crop Success and Yield Prediction model artifacts and metadata, frontend/backend code and tests, `.env.example`, config files.
- **Local-only essentials:** other `data/input/` source snapshots, other `research/` files, synthetic training CSVs, generated reports, `.venv`, `.tools`, `node_modules`.

---

## 12. Documentation map and maintenance

### Where to look for what

| Document | Scope | Status / caution |
|---|---|---|
| `PROJECT_OVERVIEW.md` (this file) | Whole project: setup, architecture, features, APIs, data/models, tests | **Canonical living overview** — keep current |
| `phase_1_summary.md` | Data Foundation Audit (real vs synthetic, gaps, readiness) | Historical audit snapshot; uses original phase numbering and predates model implementation |
| `data_inventory.md`, `data_quality_report.md`, `data_compatibility.md`, `ml_data_readiness.md` | Detailed Data Foundation Audit data evidence | Historical data audit; useful for data provenance/limitations |
| `ml/phase2_crop_success/PHASE2_SUMMARY.md` | Crop Success model dataset, features, model comparison, metrics, limitations, reproduce commands | Authoritative model detail |
| `ml/phase3_yield_prediction/reports/PHASE3_SUMMARY.md` | Yield Prediction model dataset, features, model comparison, metrics, limitations, reproduce commands | Authoritative model detail |
| `research/agricultural_intelligence_phase.md` and other `research/*.md` | Prior agricultural-knowledge/crop-assessment and wheat/weather research | Historical/branch-local; some referenced endpoints/assets are not in this checkout |
| `backend/README.md` | Original backend market-price service notes | Partial/outdated (does not describe ML, weather, stored mandi APIs) |
| `frontend/README.md` | Original Vite client run notes | Partial/outdated (describes the initial Rajasthan market-price slice only) |

### How to keep this document up to date

Update `PROJECT_OVERVIEW.md` in the same change when any of these occur:

1. **Screens/navigation:** add, remove, or rename a view, section, primary control, or language behavior.
2. **State/session behavior:** change persistence, defaults, refresh behavior, or what the shared farm location affects.
3. **Inputs/outputs:** change required/optional fields, validation, calculations (value, return, break-even, total production), or result labels.
4. **APIs:** add/remove an endpoint, path, query/body field, default, status code, or validation rule.
5. **Environment/setup:** add a dependency, env var, port, install step, or run command.
6. **Data/models:** change data sources, files, model artifacts, feature counts, metrics, or synthetic/real status; update the “Last verification” date and test status after running checks.
7. **Known issues/limitations:** fix or change a known failing test, stale disclaimer/behavior, or evidence caveat.

Maintenance checklist before declaring docs updated:

- Run frontend tests, `npx tsc --noEmit`, and `npm run build`.
- Run backend unittest discovery and record exact pass/fail counts and known failures.
- Confirm no secrets were added to tracked files.
- Confirm screenshots/feature claims match current UI copy (including that no default Rajasthan/location is pre-filled and entries clear on refresh, and that user-facing model names are Crop Success model and Yield Prediction model rather than phase numbers).
