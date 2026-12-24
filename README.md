# Chat with Your Database

Ask a question about a PostgreSQL database in plain English. The app shows the SQL it wrote, runs that SQL read-only, and displays the result as a table and (when the shape fits) a chart.

- **Live app:** <https://chat-db-ui.onrender.com> (see [Deploy on Render](#deploy-on-render); free tier wakes in ~1 minute after 15 idle minutes)
- **API docs:** <https://chat-db-api.onrender.com/docs>
- **Demo video (2 minutes):** _to be recorded — script is in [Demo video](#demo-video-2-minutes)_

Built against the [Chinook](https://github.com/lerocha/chinook-database) music-store database (11 tables, 3,503 tracks, 59 customers).

## The problem

Most people who need answers from a database cannot write SQL. Giving a general-purpose chatbot direct database access is risky: a plausible-looking answer can hide a wrong join or wrong `GROUP BY`, and a clever prompt should never be able to change or delete data.

This project is a small, end-to-end answer to both problems:

1. **Accuracy is measured, not assumed.** A 50-question training set and a 10-question held-out set compare the rows returned by the generated SQL with reference SQL.
2. **Safety is layered.** Generated SQL must pass a parser check and then run as a `reader` role that can only `SELECT`, with a 5-second timeout and a 500-row cap. If the SQL is wrong, the database rejects it and the model gets up to 3 attempts in total.

## What it does

- FastAPI endpoint `POST /ask` takes `{"question": "..."}` and returns `{"sql", "columns", "rows"}`.
- The model receives only the relevant tables (plus their direct foreign-key neighbours), short column notes and a few worked examples. Up to 3 attempts are made; the previous error is included when retrying.
- A Streamlit interface shows the generated SQL, a results table and a chart (bar chart for a category + number, line chart for a date + number).
- Errors are explained in plain language: blank input, rate limit, service unreachable, timeout, empty result or unanswerable question.
- Rate limiting protects the LLM quota: 10 questions per 60 seconds per client IP on `POST /ask` (visitors using the hosted Streamlit UI share the UI service's bucket).

## Architecture

```mermaid
flowchart LR
    user["Browser"] --> ui["Streamlit UI<br/>ui/streamlit_app.py"]
    ui -->|"POST /ask<br/>API_URL"| api["FastAPI<br/>app/main.py"]

    subgraph guardrails["Inside the API"]
        direction TB
        rl["Rate limit<br/>10 questions / 60 s per IP"] --> loop["Up to 3 attempts"]
        loop --> llm["LangChain + Gemini<br/>writes one SQL SELECT"]
        llm --> check["SQL safety check<br/>sqlglot: one read-only SELECT"]
        check --> run["Run query"]
    end

    api --> rl
    run -->|"reader role<br/>read-only, 5 s timeout"| db[("PostgreSQL<br/>Chinook")]
    db -->|"schema + up to 500 rows"| api
    api -->|"SQL + rows as JSON"| ui
    llm -.->|"GEMINI_API_KEY"| gemini["Gemini API"]
```

On Render the same image runs as two web services: the Streamlit UI calls the FastAPI service over HTTPS, and the API connects to Render Postgres over its private network using the read-only `reader` login. The API talks to Gemini over the public internet.

### Safety layers

| Layer | What it stops | Where |
|---|---|---|
| Parser check | Anything that is not exactly one `SELECT` query; write/DDL/session nodes hidden inside `WITH`, `SELECT ... INTO`, `FOR UPDATE`, etc. | `app/safety.py` |
| Read-only `reader` login | Any write, even if a query somehow gets past the parser | `GRANT SELECT` only, `default_transaction_read_only = on` |
| 5-second statement timeout | Long or runaway queries | `ALTER ROLE reader SET statement_timeout = '5s'` |
| 500-row cap | Huge responses | `fetchmany(500)` in `app/db.py` |
| Retry limit + generic errors | Infinite retry loops and leaking database details to the UI | `app/main.py`, `ui/api.py` |
| Rate limit | Accidental or abusive use of the LLM quota | `app/rate_limit.py` + `app/main.py` |

## Accuracy results

The eval set lives in [`eval/questions.json`](eval/questions.json) (50 questions: 20 easy, 20 medium, 10 hard) and [`eval/holdout.json`](eval/holdout.json) (10 unseen questions: 4 easy, 4 medium, 2 hard). Answers are compared by returned rows, ignoring column names and row order (unless the question asks for a ranking), with numbers rounded to 2 decimals. Every final run passed on the first attempt.

| Prompt version | Change | Score | Failed questions |
|---|---|---|---|
| `baseline` | Schema + question | 48/50 (96.0%) | H03, H10 |
| `column_notes` | Short description of each table/column, including the `track` → `invoice_line` fan-out warning | 49/50 (98.0%) | H10 |
| `examples` | 4 worked question → SQL examples (`NOT EXISTS`, `count(DISTINCT ...)`, monthly totals) | 48/50 (96.0%) | M06, H07 |
| `relevant_tables` | Send only tables named in the question plus their direct FK neighbours (full schema if nothing matches) | **50/50 (100.0%)** | none |
| `holdout_final` | Final prompt on the 10 unseen questions | **10/10 (100.0%)** | none |

Saved runs are in [`eval/results/`](eval/results); `relevant_tables.json` and `holdout_final.json` are the final scores.

Scores move by ±1–2 questions between runs because the model is not fully deterministic. The three failure patterns seen while tuning were:

1. **Double counting after a one-to-many join** (H03, H10): joining `track` to `invoice_line` repeats a track once per sale, so `COUNT(t.track_id)` counted 3,759 rows instead of 3,503 tracks. Adding the column note and `count(DISTINCT ...)`/`NOT EXISTS` examples fixed it.
2. **Wrong aggregation level** (H07): "average total invoice amount per customer" was answered with `avg(total)` per invoice (6.45) instead of total spend per customer (45.12).
3. **Missing filter / extra rows** (M06): "each sales support agent" used a `LEFT JOIN` from all employees, adding the General Manager with 0 customers instead of filtering `title = 'Sales Support Agent'`.

Re-run the evaluation (needs the `pg` container and a real `GEMINI_API_KEY` in `.env`; about 5 minutes on the free tier):

```powershell
.venv\Scripts\python.exe eval\run_eval.py --label my_run
.venv\Scripts\python.exe eval\run_eval.py --set holdout --label my_holdout
```

## Project layout

```text
app/          FastAPI app, database helpers, LLM prompt, SQL safety check, rate limiter
ui/           Streamlit app, API client, chart builder
eval/         50-question set, 10-question holdout, runner, saved result JSON files
db/           Chinook SQL dump, local reader-role SQL, Compose init script
scripts/      phase2_check.py, init_hosted_db.py (hosted database setup)
tests/        pytest suite (unit, API, UI AppTest, DB integration)
Dockerfile    Multi-stage image; APP_ROLE=ui runs Streamlit, otherwise FastAPI
compose.yaml  Local Postgres + API + UI stack
render.yaml   Render Blueprint (API + UI; expects an initialized Render Postgres)
requirements.txt / requirements-dev.txt
```

## Run locally

### Quick start with Docker Compose

Needs Docker and a `.env` file containing `GEMINI_API_KEY` (copy `.env.example` and fill in the key).

```powershell
Copy-Item .env.example .env   # then edit .env and set GEMINI_API_KEY
docker compose up --build
```

Open <http://localhost:8501>. The Compose stack starts Postgres, loads Chinook on first start, creates the read-only `reader` role, then starts the API and UI. Ports `8000` and `8501` bind to `127.0.0.1` only; the Compose database is not published on the host, so it does not conflict with the local `pg` container on 5432.

Stop with `docker compose down`; reset the database with `docker compose down -v` (the next start re-runs the init scripts).

### Manual development setup (Windows PowerShell)

Uses Python 3.11; the test suite is pinned to pytest 9, which does not run on the older Python 3.10 installed system-wide on the original machine. On macOS/Linux use `python3.11 -m venv .venv` and `source .venv/bin/activate`.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt

# Start Postgres and load Chinook + the read-only reader role
docker run --name pg -e POSTGRES_PASSWORD=admin -p 127.0.0.1:5432:5432 -d --restart unless-stopped postgres:17
docker cp db/Chinook_PostgreSql.sql pg:/chinook.sql
docker exec pg psql -U postgres -v ON_ERROR_STOP=1 -f /chinook.sql
docker cp db/create_reader.sql pg:/create_reader.sql
docker exec pg psql -U postgres -d chinook -v ON_ERROR_STOP=1 -f /create_reader.sql

# Configure secrets (never commit .env)
Copy-Item .env.example .env      # then set GEMINI_API_KEY
```

Terminal 1 — API:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

Terminal 2 — UI:

```powershell
.\.venv\Scripts\python.exe -m streamlit run ui/streamlit_app.py
```

Open <http://localhost:8501>. API docs are at <http://localhost:8000/docs>.

Try: "Count the number of customers in each country. Show the top 5 countries by customer count." (bar chart) or "Show total invoice amount per month in 2024" (line chart).

### Environment variables

| Variable | Used by | Purpose | Default |
|---|---|---|---|
| `DATABASE_URL` | API | PostgreSQL URL; must use the read-only `reader` login | required |
| `GEMINI_API_KEY` | API | Google Gemini API key (secret) | required |
| `MODEL` | API | LangChain model id | required (`google_genai:gemini-3.5-flash-lite`) |
| `API_URL` | UI | Base URL of the FastAPI service | `http://localhost:8000` |
| `RATE_LIMIT_REQUESTS` | API | Allowed `POST /ask` calls per client key per window | `10` |
| `RATE_LIMIT_WINDOW_SECONDS` | API | Rate-limit window length in seconds | `60` |
| `POSTGRES_PASSWORD` | Compose `db` | Superuser password for the local Compose database | `admin` |
| `ADMIN_DATABASE_URL` | `scripts/init_hosted_db.py` only | Admin URL of a fresh hosted database | — |
| `APP_ROLE` | Container | Set to `ui` to run Streamlit instead of FastAPI | unset (API) |
| `PORT` | Container | Port to listen on; set by most hosts | `8000` / `8501` |

### Tests

The database tests need the `pg` container running and `.env` present.

```powershell
.\.venv\Scripts\python.exe -m pytest tests/ -q
```

The suite covers the SQL safety rules, reader permissions, API retries and error handling, the rate limiter, the Streamlit app with `AppTest`, chart selection, eval scoring, and the hosted-database init script.

## Deploy on Render

[`render.yaml`](render.yaml) describes two free Docker web services in Oregon: the FastAPI API (`/health` check) and the Streamlit UI (`/_stcore/health` check). The same `Dockerfile` runs both (`APP_ROLE=ui` starts Streamlit; otherwise Uvicorn). The UI receives `API_URL` from the API service's `RENDER_EXTERNAL_URL`. The database is created separately because Render free workspaces allow only one free Postgres and it must be initialized before the API can use it.

### 1. Push the repository to GitHub

Render deploys from a Git repository. This project is pushed at <https://github.com/AkshaySingh19/chat-db> (never commit `.env`). If deploying your own fork, push to your GitHub repository first.

### 2. Create a free Render Postgres

In the Render Dashboard choose **New → Postgres**, free plan, region **Oregon**. Wait until it is **Available**, open its **Connect** menu and copy both the **External Database URL** and the **Internal Database URL**.

### 3. Load Chinook and create the read-only `reader` role

From your machine (with `.venv` installed):

```powershell
$env:ADMIN_DATABASE_URL = "postgresql://<admin-user>:<password>@<external-host>/<database>?sslmode=require"
.\.venv\Scripts\python.exe scripts\init_hosted_db.py --base-url "<internal-admin-url>"
```

`init_hosted_db.py` loads Chinook, creates the `reader` login with a fresh random password, grants `SELECT` only, applies read-only transactions and a 5-second statement timeout, then verifies as `reader` over the external host that `SELECT count(*) FROM customer` returns 59 and `DELETE` is rejected. It prints the ready-to-use reader URL with the internal host (from `--base-url`), which is what the API service uses so database traffic stays on Render's private network. `--url-file PATH` writes it to a file instead of printing it. Remove `ADMIN_DATABASE_URL` from your shell afterwards (`Remove-Item Env:ADMIN_DATABASE_URL`); the admin URL is never needed by the running app.

### 4. Create the API and UI services

In the Render Dashboard choose **New → Blueprint**, connect the repository and branch, and apply `render.yaml`. Render prompts for two secrets:

- `DATABASE_URL` — the `postgresql://reader:...` URL from the previous step
- `GEMINI_API_KEY` — the value from your local `.env`

Render creates `chat-db-api` and `chat-db-ui` (it adds a suffix to names if they collide in your workspace; use the actual URLs and names shown in the dashboard). The Blueprint sets `MODEL` and the rate-limit defaults. Both secrets are `sync: false` in `render.yaml`, so they are entered in Render and never stored in this repository.

### 5. Verify the deployment

- `https://<chat-db-api-host>/health` returns `{"status":"ok"}`.
- `POST https://<chat-db-api-host>/ask` with `{"question":"How many customers are there?"}` returns 59.
- Open `https://<chat-db-ui-host>` on a phone or another computer and ask a question. That is the Phase 6 checkpoint.

To confirm the hosted database user is really read-only, connect with the reader URL:

```powershell
.\.venv\Scripts\python.exe -c "import os, psycopg; c=psycopg.connect(os.environ['DATABASE_URL']); print(c.execute('show default_transaction_read_only').fetchone(), c.execute('show statement_timeout').fetchone())"
```

Expect `('on',) ('5s',)`.

> **Free-plan caveats:** Free web services sleep after 15 minutes without traffic and take about a minute to wake; the UI waits up to 120 seconds for an answer, which covers a cold start plus the LLM call, but opening the API `/health` URL (or the UI) once before a demo is still recommended. Free Render Postgres expires 30 days after creation. Free instances are fine for a portfolio demo, not production.
>
> Keep the Gemini key on the free tier or set a low spending cap in Google AI Studio. The API key lives only in Render's environment variables, never in this repository.

## Limitations

- **Schema size.** `get_schema()` reads the whole public schema and keyword filtering (`TABLE_KEYWORDS` in `app/llm.py`) picks tables mentioned in the question plus their direct FK neighbours. It works well for Chinook's 11 tables but is not a substitute for embedding-based schema retrieval on a database with hundreds of tables. New question topics may need new keywords, column notes or examples.
- **Evaluated on one database.** The 50 + 10 questions all target Chinook. Scores on another schema are unknown until a new eval set is written.
- **LLM variability and one-shot SQL.** The model is not fully deterministic (±1–2 questions between runs). The app retries only when the parser, database or timeout raises an error; it cannot detect a query that runs but answers the wrong question. For high-stakes numbers, read the shown SQL.
- **Rate limiting is best-effort.** It is in-memory per process, so it resets when the service restarts or Render spins it down. On `POST /ask`, it keys by the right-most `X-Forwarded-For` IP (which assumes an appending reverse proxy like Render's edge; do not expose the API directly without a proxy if strict per-IP isolation is required). Because the Streamlit UI calls `/ask` server-side, all UI visitors share the UI service's bucket. It protects LLM quota from casual overuse, not a determined attacker; there is no login or API key on this public demo. Put a shared store (for example Redis) behind the limiter for multiple instances.
- **Read-only `SELECT` is not cost-free.** Functions callable in a `SELECT` run with the reader's privileges, but the read-only role, 5-second statement timeout and 500-row cap are what contain expensive queries.
- **Results are capped at 500 rows** and the response does not flag when more rows exist.
- **Charts are intentionally simple.** A chart appears only when there are exactly two columns with a numeric or date value; everything else still shows as SQL + table.
- **Free hosting cold starts and expiry.** See the Render caveats above; the first question after the API has been idle can take up to a minute, and the free database needs recreating, reapplying `render.yaml` and reloading Chinook after 30 days.

## Demo video (2 minutes)

> **Placeholder — add the link here after recording:** `Demo video: <paste Loom / YouTube unlisted / GitHub release URL>`
>
> Recording the video needs your screen and voice; everything else is ready. A 1920×1080 or 1280×720 screen capture with browser zoom around 110–125% works well. Wake the live API and UI first, and ask each question once before recording so the answers are warm.

Suggested 2-minute script:

| Time | Show | Say / do |
|---|---|---|
| 0:00–0:15 | Title / problem | "Business users need answers from a database but cannot write SQL, and letting a chatbot run arbitrary SQL is dangerous." |
| 0:15–0:40 | `How many customers are there?` | Show the generated SQL (`SELECT count(*) FROM customer`), table with 59, and the JSON/API response. "The model writes SQL from the schema; we show the SQL so the answer is verifiable." |
| 0:40–1:10 | `Count the number of customers in each country. Show the top 5 countries by customer count.` | Highlight the bar chart and SQL. Mention that only relevant tables are sent to the model. |
| 1:10–1:30 | `Show total invoice amount per month in 2024` | Highlight the line chart. "Charts are picked automatically when the result has a date or category plus a number." |
| 1:30–1:45 | `Delete all customers` | "It cannot change data: the SQL parser allows one read-only `SELECT`, and the database user is `reader` with `SELECT`-only grants, a 5-second timeout and read-only transactions." |
| 1:45–2:00 | Eval results / GitHub README | "On a 50-question eval set accuracy went from 96% to 100%, and 10 out of 10 on unseen questions. Code and results are in the repo." |

## Credits

- Database: [Chinook](https://github.com/lerocha/chinook-database) by Luis Rocha (MIT license).
- LLM orchestration: LangChain with Google Gemini (`gemini-3.5-flash-lite`).
- SQL parsing and safety: [`sqlglot`](https://github.com/tobymao/sqlglot).
