# Chat with Your Database

A SQL exploration workbench for the [Chinook](https://github.com/lerocha/chinook-database) music-store database (11 tables, 3,503 tracks, 59 customers). Ask a question in plain English or edit PostgreSQL directly in the always-open CodeMirror editor, run it read-only, and inspect the result as a sortable table (with light/dark mode) and auto-selected area or bar charts with summary stats.

- **Live app:** <https://chat-db-web.onrender.com> (static React site; the free-tier API wakes in ~1 minute after 15 idle minutes)
- **API health:** <https://chat-db-api.onrender.com/health> (`{"ok": true}` when PostgreSQL responds; `/docs` and `/openapi.json` are disabled in production)
- **Demo video (2 minutes):** _to be recorded — script is in [Demo video](#demo-video-2-minutes)_

## Screenshots

![Monthly sales area chart and table in light mode](docs/live_line.png)

![Top genres bar chart capped at 20 rows in light mode](docs/live_bar.png)

![Dark mode SQL editor and genre revenue chart](docs/live_dark.png)

## Architecture

```mermaid
flowchart LR
    user["Browser"] --> web["React + Vite + TypeScript<br/>web/ (Static Site)<br/>TanStack Table, Recharts, CodeMirror<br/>ChartBoundary, localStorage history"]
    web -->|"GET /schema, POST /ask, POST /run<br/>CORS SITE_URL, 120 s timeout"| api["FastAPI<br/>app/main.py<br/>ENV=production, ASK_ENABLED"]

    subgraph guardrails["Inside the API"]
        direction TB
        rl["slowapi rate limits<br/>ask: 5/min, 200/day shared<br/>run: 20/min, 100/min shared"] --> off["Off-topic & input checks<br/>3-500 chars, has letters,<br/>CANNOT_ANSWER refusal"]
        off --> safety["sqlglot safety check<br/>1 read-only SELECT, table allowlist,<br/>function blocklist, uses_data()"]
        safety --> cursor["Server-side cursor<br/>fetchmany(501), 5 s timeout"]
    end

    api --> rl
    api -.->|"up to 3 attempts, 15 s timeout<br/>optional FALLBACK_MODEL"| gemini["Gemini API"]
    cursor -->|"reader role<br/>read-only, conn limit 10"| db[("PostgreSQL<br/>Chinook")]
```

The React workbench is hosted as a static site on Render (with `X-Content-Type-Options: nosniff` and `Content-Security-Policy: frame-ancestors 'none'`) and calls the FastAPI Docker service over HTTPS. Query history (questions and SQL only, with a **Clear history** button) and theme preference are kept in the browser's `localStorage`.

### Key features & fallbacks

- **Transparent assumptions:** vague questions (for example, `"best customer"`) return a leading `-- Assumed: ...` line displayed above the results so you can verify or adjust the SQL.
- **Resilient AI handling:** supports an optional `FALLBACK_MODEL` backup and an `ASK_ENABLED=false` kill switch; if AI is paused or unavailable, the SQL editor stays open and `/run` keeps working.
- **Graceful UI states:** disables **Ask** below 3 characters and while loading, clears stale results before each new request, offers **Retry** on `/schema` errors without blocking the question box, wraps charts in `ChartBoundary` so render errors fall back to the table, displays `No value` for `null` cells, and supports persistent light/dark mode plus a mobile **Tables and history** drawer.

### Safety layers

| Layer | What it stops | Where |
|---|---|---|
| Parser check + allowlist | Anything except one read-only `SELECT` over the 11 Chinook tables (plus CTEs); blocks hidden write/DDL/lock nodes (`WITH ... DELETE`, `SELECT ... INTO`, `FOR UPDATE`), system catalogs, and other schemas | `app/safety.py` |
| Off-topic & injection guardrails | Rejects questions with no letters, instructs the model to treat questions as data and return `CANNOT_ANSWER` for greetings/off-topic/write/missing-data requests, and requires `/ask` SQL to read at least one real Chinook table (`uses_data`) | `app/llm.py`, `app/safety.py`, `app/main.py` |
| Function blocklist | Functions starting with `pg_`, `set_config`, `dblink`, `lo_`, `query_to`, `table_to`, `schema_to`, `database_to`, `cursor_to` | `app/safety.py` |
| Read-only `reader` role & DB limits | Writes, temp-table creation, runaway queries, and connection exhaustion (`GRANT SELECT` only, `default_transaction_read_only = on`, `statement_timeout = '5s'`, `CONNECTION LIMIT 10`, `REVOKE TEMPORARY ... FROM PUBLIC`, and `temp_file_limit = '100MB'` where superuser is available) | `db/create_reader.sql`, `scripts/init_hosted_db.py` |
| Server-side cursor + 500-row cap | Downloading huge result sets into API memory (`con.cursor(name="ask")`, `fetchmany(501)`, `truncated` flag) | `app/db.py` |
| Input limits, timeouts & fallbacks | `question` 3–500 chars, `sql` ≤ 5,000 chars, `connect_timeout=5`, LLM `timeout=15, max_retries=0`, optional `FALLBACK_MODEL`, `ASK_ENABLED=false` kill switch, `ENV=production` hides `/docs` & `/openapi.json`, `ChartBoundary` fallback, and SQL editor kept open when AI is unavailable | `app/main.py`, `app/db.py`, `app/llm.py`, `app/errors.py`, `web/src/` |
| Rate limiting & response headers | Abuse of LLM quota and database CPU via `slowapi` (per-IP + shared caps, keyed by right-most `X-Forwarded-For` behind Render's proxy); static site sends `X-Content-Type-Options: nosniff` and `Content-Security-Policy: frame-ancestors 'none'` | `app/main.py`, `render.yaml` |

## Accuracy results

Evaluated on [`eval/questions.json`](eval/questions.json) (50 questions: 20 easy, 20 medium, 10 hard) and [`eval/holdout.json`](eval/holdout.json) (10 unseen questions). Results are saved in [`eval/results/`](eval/results).

| Prompt version | Change | Score | Failed questions |
|---|---|---|---|
| `baseline` | Schema + question | 48/50 (96.0%) | H03, H10 |
| `column_notes` | Table/column notes including `track` → `invoice_line` fan-out warning | 49/50 (98.0%) | H10 |
| `examples` | 4 worked question → SQL examples | 48/50 (96.0%) | M06, H07 |
| `relevant_tables` | Relevant tables + direct FK neighbours | **50/50 (100.0%)** | none |
| `holdout_final` | Final prompt on 10 unseen questions | **10/10 (100.0%)** | none |

Re-run the eval (requires `pg` running and `GEMINI_API_KEY` in `.env`):

```powershell
.\.venv\Scripts\python.exe eval\run_eval.py --label my_run
.\.venv\Scripts\python.exe eval\run_eval.py --set holdout --label my_holdout
```

## Project layout

```text
app/          FastAPI service (main.py, db.py, llm.py, safety.py, errors.py)
web/          React + Vite + TypeScript workbench (Tailwind, TanStack Table, Recharts, CodeMirror)
eval/         50-question eval set, 10-question holdout, runner, saved JSON results
db/           Chinook dump, reader-role SQL with DB limits, Compose init script
scripts/      phase2_check.py, init_hosted_db.py
tests/        pytest suite (unit, safety, DB integration, API tests)
docs/         Live screenshots embedded in README
Dockerfile    Multi-stage API image
compose.yaml  Local Postgres + FastAPI stack
render.yaml   Render Blueprint (API Docker service + static React site)
```

## Run locally

Requires Python 3.11, Node.js 22.12+, Docker, and a `.env` file with `GEMINI_API_KEY` (copy `.env.example`).

### 1. Start PostgreSQL and the API

```powershell
Copy-Item .env.example .env   # then set GEMINI_API_KEY
docker compose up --build     # Postgres + Chinook + reader role + FastAPI on :8000
```

Or run the API directly against the local `pg` container:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
docker start pg
Get-Content -Raw db\create_reader.sql | docker exec -i pg psql -U postgres -d chinook -v ON_ERROR_STOP=1
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

### 2. Start the React workbench

```powershell
cd web
npm install
npm run dev
```

Open <http://localhost:5173>. Vite proxies `/api/*` to `http://localhost:8000`.

### Environment variables

| Variable | Used by | Purpose | Default |
|---|---|---|---|
| `DATABASE_URL` | API | PostgreSQL URL using the read-only `reader` role | required |
| `GEMINI_API_KEY` | API | Google Gemini API key (secret) | required |
| `MODEL` | API | LangChain model id | required (`google_genai:gemini-3.5-flash-lite`) |
| `FALLBACK_MODEL` | API | Optional backup LangChain model id | — |
| `ENV` | API | Set to `production` to hide `/docs` and `/openapi.json` | `development` |
| `ASK_ENABLED` | API | Set to `false` to pause `/ask` while keeping `/run` active | `true` |
| `SITE_URL` | API | Allowed CORS origin (no trailing slash) | `http://localhost:5173` |
| `VITE_API_URL` | `web/` build | API base URL baked into `web/dist` at build time | `/api` |
| `POSTGRES_PASSWORD` | Compose `db` | Superuser password for local Compose Postgres | `admin` |
| `ADMIN_DATABASE_URL` | `scripts/init_hosted_db.py` | Admin URL of a fresh hosted database | — |

### Tests and checks

```powershell
# Backend (DB tests need the local `pg` container running)
.\.venv\Scripts\python.exe -m pytest tests/ -q

# Frontend
cd web
node --test src/chart.test.ts
npm run build
npm run lint

# Dependency audits
npm audit --audit-level=low
cd ..
uvx pip-audit -r requirements.txt
```

## Deploy on Render

[`render.yaml`](render.yaml) defines the API Docker service (`chat-db-api`) and the static React site (`chat-db-web`):

1. Create a free Render Postgres database in **Oregon** and initialize it with `scripts/init_hosted_db.py`.
2. Apply `render.yaml` (or create services via the Render API), setting `DATABASE_URL` (internal `reader` URL), `GEMINI_API_KEY`, `MODEL`, `ENV=production`, `ASK_ENABLED=true`, and `SITE_URL=https://chat-db-web.onrender.com` on `chat-db-api`, and `VITE_API_URL=https://chat-db-api.onrender.com` on `chat-db-web` (plus the two response headers in `render.yaml`).
3. Rebuild `chat-db-web` whenever `VITE_API_URL` changes.

> **Free-plan notes:** The API sleeps after 15 idle minutes (~1 minute wake-up), free Render Postgres expires 30 days after creation, and Render's non-superuser database owner cannot set `temp_file_limit` (`init_hosted_db.py` logs a warning and applies the other four limits).

## Limitations

- **In-memory rate limits** reset on restart and are not shared across multiple API instances; shared caps (`200/day` on `/ask`, `100/min` on `/run`) can be exhausted by heavy traffic.
- **No backup LLM configured on Render yet:** `FALLBACK_MODEL` is supported in code and tested locally, but not currently set in production (requires a second provider package/key).
- **CORS restricts browsers only**, not `curl` or scripted API callers.
- **Single huge value in one cell:** `fetchmany(501)` bounds row count, not the byte size of a single constructed text value. Treat this as a sample-data demo, not a service for private data.
- **Schema selection** uses keyword lists in `app/llm.py` tailored to Chinook's 11 tables.
- **LLM variability:** The model can still write valid SQL with the wrong meaning or misclassify edge-case prompts; read the SQL editor output (and any `Assumed:` note) for high-stakes numbers.
- **Evaluated on Chinook only:** Accuracy scores (`50/50`, `10/10` holdout) were measured before adding the 2-column/genre-revenue notes, `-- Assumed:` rule, and off-topic/injection guardrails; re-run `eval/run_eval.py` to record updated numbers if needed.

## Demo video (2 minutes)

> **Placeholder — add the link here after recording:** `Demo video: <paste Loom / YouTube unlisted / GitHub release URL>`

Suggested flow: empty starter screen → `"How have monthly sales changed over time?"` (line chart) → `"Which genres earn the most?"` (bar chart capped at 20 rows) → edit SQL in CodeMirror → try `DELETE FROM genre` (blocked) → show `eval/results/` and GitHub README.
