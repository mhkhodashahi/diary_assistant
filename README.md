# Diary Assistant

Farm AI Assistant MVP for dairy farms.

The project currently contains:

- Excel-to-CSV data exploration tooling.
- A Phase 0 FastAPI backend foundation.
- A Phase 0 Vue/Supabase frontend foundation.
- A Phase 0.5 Supabase persistence schema for future imports, rules, and
  tasks.
- A Phase 1 backend CSV import flow for normalized cow observations.
- A Phase 2 settings and economic model flow for farm economics and thresholds.
- A Phase 3 deterministic analysis flow for trajectory metrics, findings, and
  farm bottlenecks.
- A Phase 4 persisted task workflow for farmer task review and status changes.
- A Phase 5 dashboard UI for imports, watchlist review, bottleneck review, and
  cow detail evidence.
- A Phase 6 explanation layer for daily briefings and on-demand task
  explanations.
- Dynamic farm/cow memory for meaningful farmer decisions and repeated cow
  issues used by Qwen morning plans.

## Current Status

Implemented:

- FastAPI app with health and protected farm endpoints.
- Supabase JWT verification boundary in the backend.
- Supabase REST farm repository for backend persistence.
- In-memory farm repository retained for local Phase 0 tests.
- Local backend `.env` includes server-only `SUPABASE_SECRET_KEY`.
- Vue/Vite app with Supabase sign up, sign in, sign out, farm creation, member
  form, and English/German language switcher.
- Modern dashboard shell based on `farm-ops-dashboard.html`.
- Initial Supabase migration at
  `supabase/migrations/0001_phase0_farm_accounts.sql`.
- Live Supabase migration recorded as `0001_phase0_farm_accounts`.
- Phase 0.5 Supabase migration at
  `supabase/migrations/0002_phase0_5_persistence_architecture.sql`.
- Live Supabase migration recorded as
  `0002_phase0_5_persistence_architecture`.
- Domain tables for user preferences, farm settings, rule settings, import
  batches/files, cow observations, derived metrics, import warnings, analysis
  findings, assistant tasks, and task events.
- Farm-scoped RLS policies and owner-managed write policies for domain tables.
- Observation deduplication constraint for
  `farm_id + cow_id + observation_date + lactation_number + days_in_milk`.
- Backend CSV import endpoint for one or many cow CSV files.
- Raw German-header CSV parser with lactation marker handling, skipped-row
  warnings, and overwrite-on-reimport behavior.
- Successful CSV import runs a synchronous deterministic workflow refresh, so
  expected milk, metrics, findings, and generated tasks are refreshed before the
  next dashboard, task inbox, or Qwen briefing read.
- Backend tests for parser behavior, import API behavior, and Supabase import
  persistence behavior.
- Phase 2 migration at
  `supabase/migrations/0003_phase2_settings_and_margin.sql`.
- Phase 2 default economics migration at
  `supabase/migrations/0004_phase2_default_economic_settings.sql`.
- Live Phase 2 settings APIs for farm economics, rule thresholds, and
  estimated daily margin preview.
- Frontend settings view for milk price, default costs, ration-group costs,
  rule thresholds, and margin preview.
- Backend analysis APIs for latest farm analysis and cow-specific analysis.
- Deterministic metric calculation persisted into `cow_observation_metrics`.
- Deterministic findings persisted into `analysis_findings` for SCC risk, low
  milk, low protein, low margin, and data quality.
- Persisted assistant task workflow in `assistant_tasks` and `task_events`.
- Task generation uses `generated_task_key` plus a database unique index/upsert
  path so repeated generation is idempotent without reopening closed tasks.
- Task APIs for generate, list, complete, and dismiss flows.
- Frontend dashboard/task views wired to persisted tasks and deterministic
  analysis output.
- Separate imports, tasks, settings, members, and dashboard views.
- Cow detail workflow with trends, latest findings, previous farmer decisions,
  task history, and source evidence.
- Backend assistant briefing and task explanation APIs with Qwen-preferred
  generation, legacy OpenAI-compatible fallback, and deterministic fallback.
- Frontend Qwen morning plan panel and on-demand task explanations.
- Dynamic memory table `farm_memory_items` for reusable farm/cow context.
- Task decision notes or one-tap reasons create farmer-decision memory, and
  repeated cow issues update repeated-issue memory.
- Deterministic memory pattern matching adds `pattern_matches` for Qwen morning
  plans.
- Qwen morning plans receive active dynamic memory as `farm_memory` plus
  deterministic pattern context.

Verified locally:

```bash
poetry run pytest
poetry run ruff check backend scripts
cd frontend && npm run build
```

Current hackathon status:

- Live Supabase migrations through `0012` are done.
- Qwen API generation works with the configured Qwen settings.
- The demo loop has been completed with Qwen, one-tap farmer decisions, and
  repeated cow memory/pattern context in the morning plan.

Current default economics:

- milk price/kg: `0.47`
- default feed cost: `6.2`
- default medicine cost: `0.5`
- default vet cost: `0.4`
- default other cost: `0.3`
- ration-group costs:
  - `high_yield`: `8.5`
  - `mid_lactation`: `7.2`
  - `late_lactation`: `5.4`
  - `dry`: `3.1`
  - `sick`: `9.8`

## Environment

The root `.env` file is used by both backend and frontend:

```bash
SUPABASE_URL=...
SUPABASE_PUBLISHABLE_KEY=...
SUPABASE_SECRET_KEY=...
VITE_API_BASE_URL=http://localhost:8000
QWEN_API_KEY=...
QWEN_MODEL=qwen-plus
QWEN_BASE_URL=https://dashscope-intl.aliyuncs.com/compatible-mode/v1
```

The frontend Vite config intentionally supports these `NEXT_PUBLIC_*` names so
the existing Supabase values do not need to be duplicated as `VITE_*`.

`SUPABASE_SECRET_KEY` is server-only. Do not expose it to the frontend or
commit it to git.

The assistant explanation layer prefers Qwen Cloud when `QWEN_API_KEY` is set.
Qwen generates the morning plan narrative from deterministic findings and
tasks; it does not create findings or tasks. Active dynamic memory from
`farm_memory_items` and deterministic `pattern_matches` are included in the
morning-plan context so Qwen can respect meaningful previous farmer decisions
and repeated cow issues. If Qwen is unavailable, the deterministic fallback text
is still returned.

## Backend

```bash
poetry install
poetry run uvicorn backend.app.main:app --reload
```

Useful endpoints:

- `GET /health`
- `GET /api/farms/me`
- `POST /api/farms`
- `GET /api/farms`
- `GET /api/farms/{farm_id}/members`
- `POST /api/farms/{farm_id}/members`
- `POST /api/farms/{farm_id}/imports/csv`
- `GET /api/farms/{farm_id}/settings`
- `PUT /api/farms/{farm_id}/settings`
- `GET /api/farms/{farm_id}/settings/rules`
- `PUT /api/farms/{farm_id}/settings/rules`
- `POST /api/farms/{farm_id}/settings/margin-preview`
- `GET /api/farms/{farm_id}/analysis/latest`
- `GET /api/farms/{farm_id}/analysis/cows/{cow_id}`
- `GET /api/farms/{farm_id}/tasks`
- `POST /api/farms/{farm_id}/tasks/generate`
- `POST /api/farms/{farm_id}/tasks/{task_id}/complete`
- `POST /api/farms/{farm_id}/tasks/{task_id}/dismiss`
- `GET /api/farms/{farm_id}/assistant/briefing`
- `POST /api/farms/{farm_id}/assistant/briefing`
- `POST /api/farms/{farm_id}/assistant/tasks/{task_id}/explanation`

Current deterministic analysis behavior:

- Calculates previous values and rolling 3/5-record averages
- Calculates expected milk with an empirical-Bayes parity-by-monthly-record
  prior plus the cow's observed prefix residual when earlier records exist
- Derives estimated daily margin from farm settings and observation values
- Generates findings for SCC risk, low milk, low protein, low margin, and data
  quality
- Classifies alert patterns as `new`, `repeated`, `chronic`, `worsening`,
  `improving`, `recovered`, and `fluctuating`
- Returns a ranked watchlist and one farm bottleneck without using the LLM

Phase 0 farm data uses a repository boundary. The default backend dependency
uses Supabase REST persistence with the server-only secret key. Tests can
still inject the in-memory repository for deterministic local coverage.

The publishable Supabase key is enough for frontend auth but is not enough for
backend farm writes or SQL migrations. Backend persistence requires a
`SUPABASE_SECRET_KEY` value from Supabase's Secret keys section. SQL migrations
can be applied with Supabase MCP, Supabase SQL Editor, Supabase CLI, or a
Postgres connection string.

## Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

## Tests

```bash
poetry run pytest
poetry run ruff check backend scripts
```

## Convert Excel files to CSV

```bash
poetry install
poetry run convert-excel-to-csv
```

By default, the converter reads Excel files from `data/` and writes CSV files to
`data/csv/`. It also writes `data/csv/manifest.csv` with source file, sheet, row,
and column counts for schema discovery.
