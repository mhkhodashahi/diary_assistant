# AGENTS.md

## Project Context

This is a Farm AI Assistant MVP for dairy farms.

Before implementation work, read:

- `documents/session_handoff.md`
- `documents/project_memory.md`
- `documents/product_idea_discussion.md`
- `documents/data_model_description.md`
- `documents/phases.md`
- `documents/stakeholder_feedback_assessment.md`
- `documents/engineering_review.md`

## Current Handoff

Phase 0 foundation, Phase 0.5 persistence architecture, Phase 1 CSV import,
Phase 2 farm settings/economic model, Phase 3 deterministic analysis, Phase 4
task generation workflow, Phase 5 dashboard UI, Phase 6 explanation layer, and
the first Phase 6 persistence follow-ups are complete.

Current live shape:

- Phase 0: auth, farms, memberships, i18n foundation
- Phase 0.5: Supabase domain schema and repository boundaries
- Phase 1: CSV import and normalized observation persistence
- Phase 2: economics defaults, editable farm settings, editable rule settings
- Phase 3: deterministic metrics, findings, watchlist, and bottleneck analysis
- Phase 4: persisted assistant tasks, task lifecycle, and task inbox
- Phase 5: dashboard UI, cow detail evidence, and import/task workflow pages
- Phase 6: Qwen-preferred explanations with deterministic fallback and stored
  briefing history plus cached cow/task explanations
- Dynamic farm/cow memory: persisted meaningful farmer decisions and repeated
  cow issues for future morning plans

Implemented:

- FastAPI backend under `backend/`
- Vue/Vite frontend under `frontend/`
- Supabase Auth proxy endpoints in the backend under `/api/auth`
- frontend authentication calls go only to the FastAPI backend, not directly to
  Supabase
- Supabase JWT verification boundary in the backend
- farm and farm-member models
- protected farm API routes under `/api/farms`
- in-memory farm repository for local Phase 0 tests
- Supabase REST farm repository for backend persistence
- local backend `.env` includes server-only `SUPABASE_SECRET_KEY`
- initial Supabase migration:
  `supabase/migrations/0001_phase0_farm_accounts.sql`
- live Supabase migration recorded as `0001_phase0_farm_accounts`
- Phase 0.5 persistence migration:
  `supabase/migrations/0002_phase0_5_persistence_architecture.sql`
- live Supabase migration recorded as
  `0002_phase0_5_persistence_architecture`
- domain persistence tables for settings, imports, observations, metrics,
  warnings, findings, tasks, and task events
- farm-scoped RLS policies and owner-management policies for domain tables
- observation deduplication constraint for
  `farm_id + cow_id + observation_date + lactation_number + days_in_milk`
- English/German i18n foundation
- authenticated UI/backend/live Supabase smoke test passed by creating a farm
- modern dashboard-style frontend shell based on `farm-ops-dashboard.html`
- raw CSV import API at `/api/farms/{farm_id}/imports/csv`
- raw German-header CSV parser for converted cow files
- import batch, import file, warning, and observation persistence
- overwrite-on-reimport behavior using the observation deduplication key
- successful CSV imports run a synchronous deterministic workflow refresh:
  analysis updates expected milk, metrics, and findings, then task generation
  runs idempotently from those findings before the next briefing
- import tests using `data/csv/95717.csv`
- Supabase import repository test coverage for batch/file/warning/observation
  persistence
- Phase 2 migration:
  `supabase/migrations/0003_phase2_settings_and_margin.sql`
- live Supabase migration recorded as `0003_phase2_settings_and_margin`
- Phase 2 default economics migration:
  `supabase/migrations/0004_phase2_default_economic_settings.sql`
- live Supabase migration recorded as
  `0004_phase2_default_economic_settings`
- farm settings API at `/api/farms/{farm_id}/settings`
- farm rule settings API at `/api/farms/{farm_id}/settings/rules`
- estimated daily margin preview API at
  `/api/farms/{farm_id}/settings/margin-preview`
- settings frontend view for economics, thresholds, and margin preview
- ration-group feed cost persistence in `farm_settings.ration_group_costs_json`
- settings tests and Supabase settings repository test coverage
- Phase 3 analysis write endpoint at `/api/farms/{farm_id}/analysis/run`
- read-only latest analysis endpoint at `/api/farms/{farm_id}/analysis/latest`
- cow detail analysis endpoint at `/api/farms/{farm_id}/analysis/cows/{cow_id}`
- weekly ROI summary endpoint at `/api/farms/{farm_id}/analysis/weekly-roi`
- deterministic metric calculation for previous value, rolling 3-record and
  rolling 5-record averages, empirical-Bayes expected milk, milk gap, milk loss
  percentage, recoverable loss estimate, and confidence labels
- expected milk is deterministic: the backend uses an empirical-Bayes
  parity-by-monthly-record prior, shrunk toward the herd record average, plus
  the cow's observed prefix residual when previous records exist in the same
  cow/lactation curve
- estimated daily margin derivation for imported observations using farm
  settings defaults
- deterministic findings for SCC risk, low milk, low protein, low margin,
  positive-margin decline, and data quality
- `analysis_findings` evidence payloads include values, dates, thresholds,
  expected-vs-actual milk, recoverable loss, confidence, rolling metrics, and
  pattern context
- alert pattern classification for new, repeated, chronic, worsening,
  improving, recovered, and fluctuating states
- task APIs at `/api/farms/{farm_id}/tasks`,
  `/api/farms/{farm_id}/tasks/generate`,
  `/api/farms/{farm_id}/tasks/{task_id}/complete`, and
  `/api/farms/{farm_id}/tasks/{task_id}/dismiss`
- persisted `assistant_tasks` and `task_events` workflow derived from
  deterministic findings
- idempotent duplicate-prevention logic using finding-derived task keys and
  evidence dates
- dismissed and completed tasks stay closed until new evidence creates a new
  follow-up task
- frontend dashboard/task views now read persisted task data
- separate imports, tasks, members, settings, and dashboard views
- cow detail view with actual-vs-expected milk, net margin trend, latest
  findings, task history, previous farmer decisions, and source evidence
- import summary and warning details stay short by default with expandable
  evidence
- assistant briefing API at `/api/farms/{farm_id}/assistant/briefing`
- stored latest briefing API at `/api/farms/{farm_id}/assistant/briefing/latest`
- generated briefing API now supports `POST /api/farms/{farm_id}/assistant/briefing`
- task explanation API at
  `/api/farms/{farm_id}/assistant/tasks/{task_id}/explanation`
- cow situation summary API at
  `/api/farms/{farm_id}/assistant/cows/{cow_id}/summary`
- backend Qwen Cloud configuration through `QWEN_API_KEY`, `QWEN_MODEL`, and
  `QWEN_BASE_URL`, with legacy OpenAI-compatible fallback still supported
- LLM provider orchestration is split into `TextGeneratorSelector`,
  `QwenTextGenerator`, `OpenAITextGenerator`, and deterministic fallback paths
- centralized LLM prompt templates under `backend/app/prompts/`, with one
  prompt class per file, prompt IDs, prompt versions, and `PromptFactory`
- backend OOP refactors split explanation generation, task rules, analysis
  ranking, import parsing, milk-loss calculations, and repository row mapping
  into focused collaborator classes
- deterministic fallback explanations when Qwen/OpenAI-compatible generation is
  unavailable or errors
- persisted assistant briefing history in `assistant_briefings`
- cached task explanations in `assistant_tasks.expanded_explanation`
- cached cow situation summaries in `assistant_cow_summaries`
- dynamic farm/cow memory in `farm_memory_items`, updated only for meaningful
  farmer decisions and repeated cow issues
- task complete/dismiss supports one-tap decision reasons for structured memory
- Qwen morning plan prompts include active `farm_memory` and deterministic
  `pattern_matches` context on every new briefing generation
- frontend daily briefing panel and on-demand task explanation buttons
- dashboard keeps the AI daily briefing at the top after it is generated and
  reloads the latest stored briefing on return
- dashboard is reframed as a morning cow-profit decision assistant showing
  today's herd margin, estimated recoverable loss, top 5 cows to check, most
  expensive bottleneck, and weekly ROI proof
- dashboard setup/settings cards were removed from the main dashboard; farm
  creation and rule/margin settings belong in Settings
- operational chart panels now appear at the bottom of the dashboard for
  bottleneck mix, attention priority, margin bands, and task status
- backend and Supabase repository tests for Phase 3 analysis persistence and
  API behavior
- Phase 6 briefing history migration:
  `supabase/migrations/0005_phase6_assistant_briefing_history.sql`
- migration `0005` is done in live Supabase
- Morning decision metrics migration:
  `supabase/migrations/0006_morning_decision_metrics.sql`
- migration `0006` is done in live Supabase
- Cow summary cache migration:
  `supabase/migrations/0007_assistant_cow_summaries.sql`
- migration `0007` is done in live Supabase
- Test cow ID migration:
  `supabase/migrations/0008_prefix_test_cow_ids.sql`
- migration `0008` is done in live Supabase
- Qwen explanation source migration:
  `supabase/migrations/0009_qwen_explanation_source.sql`
- migration `0009` is done in live Supabase
- Dynamic farm memory migration:
  `supabase/migrations/0010_farm_memory_items.sql`
- migration `0010` is done in live Supabase
- Structured memory pattern migration:
  `supabase/migrations/0011_structured_farm_memory_patterns.sql`
- migration `0011` is done in live Supabase
- Assistant task generated-key migration:
  `supabase/migrations/0012_assistant_task_generated_key.sql`
- migration `0012` is done in live Supabase; it adds
  `assistant_tasks.generated_task_key` and a unique farm/key index for
  database-level task idempotency
- Qwen API calls work with the configured Qwen settings
- the hackathon demo loop has been completed
- `data/csv/milk_per_cow/` test CSVs were renamed from
  `cow__xls__cow.csv` to `test_(cow + 10000).csv`
- `data/csv/milk_per_cow/` test dates were shifted by each file's own year
  offset so the newest file date lands in 2025 or 2026 relative to
  2026-06-20 while preserving historical spacing

Latest verified commands:

```bash
poetry run pytest
poetry run ruff check backend scripts
```

Known next step:

- Read `documents/session_handoff.md` first. It records the latest verified
  Supabase state, run commands, OpenAI behavior, GitHub tooling notes, and
  current risks at session close.
- Start engineering work with security and repo hygiene:
  - untrack `.env` before publishing or pushing
  - confirm `.env.example` has placeholders only
  - remove generated `__pycache__` directories
  - check git history before sharing the repository
- Live Supabase migrations through `0012` are done, Qwen works, and the
  hackathon demo loop has been completed.
- Continue LLM hardening with structured output validation, clinical
  language rejection, and audit metadata.
- Keep the rules-first architecture: deterministic findings decide findings and
  tasks; Qwen/OpenAI-compatible LLMs only explain them.

Compatibility rule:

- The project currently runs on Python 3.10. Do not use Python 3.11-only
  features such as `enum.StrEnum`.

## Core Constraints

- Backend: FastAPI + Poetry.
- Frontend: Vue.js.
- Auth and database: Supabase Auth + Supabase PostgreSQL.
- Supabase must be called from the backend. The frontend should not import
  `@supabase/supabase-js` or call Supabase Auth/REST directly.
- LLM: Qwen Cloud for the hackathon, with legacy OpenAI-compatible fallback.
- Languages: German and English from the first implementation.
- Rules-first: deterministic rules decide findings; LLM only explains.
- Import raw converted cow CSVs directly.
- Normalize German source CSV columns to stable internal English field names.
- Use "cows needing attention," not "bad cows."
- Use "estimated daily margin," not true profit.
- Default UI and AI output must be short, with expandable evidence.

## Product Rules

- The app should answer: which cows need attention, what is the main farm
  bottleneck, and what should be done next?
- Do not build chat first. Start with import, normalization, rules, tasks, and
  dashboard.
- Every recommendation must show evidence: values, dates, thresholds, previous
  values, rolling averages, trend pattern, and priority reason.
- Use cautious disease language such as "mastitis risk" or "udder-health alert."
  Do not claim clinical diagnosis unless diagnosis data exists.
- Missing key data should create monitoring notes or data-quality warnings, not
  confident action tasks.

## Data Rules

- Current source data is raw converted cow CSV data under `data/csv/`.
- Test CSVs under `data/csv/milk_per_cow/` use simple cow-id filenames and
  shifted 2025/2026-era dates for demo imports.
- Source CSVs are milk-recording exports, not complete daily farm data.
- Repeated imports deduplicate by:

```text
farm_id + cow_id + observation_date + lactation_number + days_in_milk
```

- If the same observation is imported again with changed values, overwrite the
  existing observation instead of creating duplicates.
- Track source type: `imported`, `manual`, `synthetic`, or `assumed`.
- Standardize SCC units before applying thresholds.

## Task Rules

- Not every abnormal value becomes a task.
- Classify findings as urgent action, review, monitor, or data warning.
- Default task list shows top 5 urgent tasks.
- MVP task lifecycle: `open`, `completed`, `dismissed`.
- No assignment, snooze, accept, or edit in MVP.
- Tasks are now persisted in `assistant_tasks` with event history in
  `task_events`.

## AI Rules

- Qwen/OpenAI-compatible LLMs must use only provided deterministic findings and
  evidence.
- LLM output follows the user's selected language: German or English.
- AI output is concise by default.
- Expanded explanations appear only when requested.
- If AI is disabled, dashboard and tasks must still work.
- LLM calls currently happen only for explicit briefing or task-explanation
  requests, and visible/on-demand cow situation summaries. They must not run
  during import, deterministic analysis, or task generation. CSV import may run
  deterministic analysis and task generation synchronously, but it must not
  call the LLM.
- LLM prompt templates live under `backend/app/prompts/<promptname>.py`.
  Keep prompt wording there, not inside services. Each prompt should expose
  `prompt_id`, `version`, and `render()`, and should use the base helper for
  language and JSON payload formatting.
- Generated daily briefings are stored in `assistant_briefings` and should be
  shown again from `/assistant/briefing/latest` before generating a new one.
- Generated task explanations are cached in
  `assistant_tasks.expanded_explanation` and reused before calling the LLM
  provider again.
- Generated cow situation summaries are cached in `assistant_cow_summaries` by
  farm, cow, language, and evidence hash.
- Future LLM hardening should add structured response validation, clinical
  language rejection, richer audit metadata, and prompt/response size limits.
