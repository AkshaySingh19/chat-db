# Chat with Your Database: Project Plan

> Based on `Chat with Your Database Build Guide.pdf`. Work is done one phase at a time and stops at each checkpoint.

## Goal
A user asks a question in plain English and gets the SQL, a results table and a chart.

**Flow:** question → schema → LLM writes SQL → safety check → PostgreSQL → table and chart

**Stack:** Python, PostgreSQL, FastAPI, LangChain, sqlglot, Streamlit, Docker

## Rules for the coding agent
- Work on one phase at a time and stop at its checkpoint.
- Explain the code you write in simple language.
- Connect to the database only as the read-only user.
- Allow only a single `SELECT` query, with a 5-second timeout and a 500-row limit.
- Never commit `.env` or API keys.
- Do not install packages, start containers, or make commits until the user says to start that phase.

## Open decisions (confirm before Phase 1)
| # | Decision | Default / recommendation |
|---|----------|--------------------------|
| 1 | Project folder | Create `D:\genai\chat-db` as the project root (matches the guide) and copy `PLAN.md` into it. Alternative: build directly in `D:\genai`. Guide PDF stays where it is. |
| 2 | LLM provider and model | **Decided:** Gemini API free tier via LangChain `init_chat_model`, with `MODEL=google_genai:gemini-3.5-flash-lite` and `GEMINI_API_KEY` in `.env` (requires `langchain-google-genai`). |
| 3 | Phase 0 basics | Skip only if you can already write a three-table join without help. |
| 4 | Deployment host | Render for PostgreSQL + API (guide's example). Streamlit host to be chosen in Phase 6. |

## Environment check (updated 2026-12-23)
- Python 3.11.8 (used by `.venv` via `py -3.11`; system default is 3.10.0 — do not use it for this project), Git 2.49, Node v24.18, `uv`/`uvx` installed.
- Docker CLI 29.4.3 installed, but **Docker Desktop is not running** — start it before Phase 1.
- Nothing currently listening on port 5432 and no existing `pg` container was found.
- `D:\genai` contains only the guide PDF and this plan; no project code exists yet.
- No previous setup commands or background processes are still running.

## Setup

```bash
mkdir chat-db && cd chat-db
git init
py -3.11 -m venv .venv     # Windows; elsewhere: python3.11 -m venv .venv
.venv\Scripts\Activate.ps1  # Windows PowerShell; elsewhere: source .venv/bin/activate
pip install fastapi uvicorn langchain langchain-google-genai "psycopg[binary]" sqlglot python-dotenv streamlit pandas requests pytest httpx
# Start Docker Desktop first, then:
docker run --name pg -e POSTGRES_PASSWORD=admin -p 127.0.0.1:5432:5432 -d postgres:17
```

Add `.env` and `.venv` to `.gitignore` **before** the first commit:

```gitignore
.env
.venv/
__pycache__/
```

## Skills (optional, for OpenCode in T3 Code)

Installed in `.agents/skills/` (project scope, auto-detected by OpenCode). `skills-lock.json` records sources and commit versions.

| Skill | Source | Use it for |
|-------|--------|------------|
| `fastapi` | fastapi/fastapi | API code in Phase 3 |
| `langchain-build-agent` | langchain-ai/langchain-skills | LLM code in Phase 2 |
| `supabase-postgres-best-practices` | supabase/agent-skills | SQL and Postgres work |
| `developing-with-streamlit` | streamlit/agent-skills | UI code in Phase 4 |
| `docker-project-foundations` | docker/skills | Containers in Phases 1 and 6 |
| `python-testing-patterns` | wshobson/agents | Writing pytest tests |
| `test-driven-development` | obra/superpowers | Write the test before the code |
| `systematic-debugging` | obra/superpowers | Find the root cause of a bug |
| `verification-before-completion` | obra/superpowers | Prove work passes before calling it done |
| `webapp-testing` | anthropics/skills | Browser-test the Streamlit UI with Playwright |
| `code-review` | getsentry/skills | Review changes before merging |
| `security-review` | getsentry/skills | Check for vulnerabilities |

- Refresh with `npx skills update`; restore on another machine with `npx skills install`.
- `langchain-fundamentals` is no longer published in the LangChain repo; `langchain-build-agent` replaces it. The official FastAPI and Streamlit skills replace `uvx library-skills`.
- Skills in `D:\genai\.agents\skills` are also found from `D:\genai\chat-db`. If the project moves elsewhere, re-run the installs there (or use `-g` for global scope).
- Optional learning aids, not required for the project to run.

## Folder layout

```text
chat-db/                      # project root (see open decision 1)
  app/        __init__.py, main.py, db.py, llm.py, safety.py
  ui/         streamlit_app.py, api.py, charts.py
  eval/       questions.json, run_eval.py
  db/         Chinook_PostgreSql.sql, create_reader.sql
  scripts/    phase2_check.py
  tests/      conftest.py, test_db_reader.py, test_db.py, test_llm.py, test_phase2_check.py, test_safety.py, test_main.py, test_api.py, test_charts.py, test_streamlit_app.py
  .env        (never committed)
  .env.example
  .gitignore
  requirements.txt            # added in Phase 6 (or earlier to pin versions)
  Dockerfile                  # added in Phase 6
  PLAN.md
  README.md
```

## At a glance

| Phase | Deliverable | Checkpoint |
|-------|-------------|------------|
| 0. Basics (3–4 days) | SQL, Python, API and Git fundamentals | Write a three-table join without help |
| 1. Setup + Database (week 1) | Local Postgres with Chinook and read-only `reader` user | `reader` can `SELECT` from `customer` but cannot `DELETE` |
| 2. Question to SQL (week 2) | `app/db.py`, `app/llm.py` | 10 simple questions answered correctly from a test script |
| 3. Safety and API (week 3) | `app/safety.py`, `app/main.py` | "Delete all customers" changes nothing |
| 4. Interface (week 4) | `ui/streamlit_app.py` | A friend can use it without help |
| 5. Accuracy (week 5) | 50-question eval set + baseline score | Explain the three most common failures |
| 6. Deploy (week 6) | Dockerfile, hosted DB/API/UI, README, demo video | Live link works on another device |

## Phase 0: Basics (3–4 days)
- [ ] SQL: `SELECT`, `WHERE`, `JOIN`, `GROUP BY`, `HAVING`, `ORDER BY`, subqueries
- [ ] Python: functions, virtual environments, environment variables
- [ ] Web: what an API request and a JSON response are
- [ ] Git: `init`, `add`, `commit`, `push`
- **Checkpoint:** write a query joining three tables (e.g. `customer` → `invoice` → `invoiceline`) without help.

## Phase 1: Setup and Database (week 1)
- [x] Create `chat-db`, `git init`, create `.venv`, install dependencies
- [x] Add `.gitignore` before any commit
- [x] Start Docker Desktop; run the `postgres:17` container named `pg` on port 5432 (published on `127.0.0.1` only)
- [x] Download `Chinook_PostgreSql.sql` from `lerocha/chinook-database` on GitHub (saved in `db/`)
- [x] Copy it into the container and load it:
  ```bash
  docker cp db/Chinook_PostgreSql.sql pg:/chinook.sql
  docker exec pg psql -U postgres -v ON_ERROR_STOP=1 -f /chinook.sql
  ```
- [x] In the `chinook` database, create the read-only user (script: `db/create_reader.sql`):
  ```sql
  CREATE ROLE reader LOGIN PASSWORD 'reader';
  GRANT CONNECT ON DATABASE chinook TO reader;
  GRANT USAGE ON SCHEMA public TO reader;
  GRANT SELECT ON ALL TABLES IN SCHEMA public TO reader;
  ALTER ROLE reader SET default_transaction_read_only = on;
  ALTER ROLE reader SET statement_timeout = '5s';
  ```
- [x] Create `.env` (do not commit)
- [x] Create `.env.example` with the same keys and placeholder values
- **Checkpoint:** as `reader`, `SELECT` from `customer` succeeds and `DELETE` from `customer` fails.
- **Checkpoint test:** `.venv\Scripts\python -m pytest tests/ -q` (5 tests pass).
- **Notes:** the load script must create the `chinook` database before grants are applied in it. Credentials `reader`/`reader` are local-dev only.

## Phase 2: Question to SQL (week 2)
- [x] `app/db.py`
  - `get_schema()`: query `information_schema.columns` and `pg_constraint` for public tables, columns, types and foreign keys; return a compact `table(col type, ...)` + FK text schema.
  - `run_query(sql)`: connect with `DATABASE_URL` (read-only `reader`), execute one query, return column names and at most 500 rows via `fetchmany(500)`.
- [x] `app/llm.py`
  - `model = init_chat_model(os.environ["MODEL"])`
  - `write_sql(question, schema, error=None)`: ask for one PostgreSQL `SELECT` returning only SQL; append the previous error when retrying; strip code fences.
  - Check LangChain version: `.text` on the response may need a fallback to `.content`.
- [x] Small test script to try 10 simple questions end to end (via `write_sql` + `run_query`): `scripts/phase2_check.py`
- [x] **Checkpoint:** 10 simple questions such as "How many customers are there?" produce correct answers from the test script. Passed 10/10 with Gemini `gemini-3.5-flash-lite` (free tier) on 2026-12-24.
- **Tests:** `.venv\Scripts\python.exe -m pytest tests/ -q` (22 tests pass; DB tests need the `pg` container running).
- **Notes:** provider is Gemini via `langchain-google-genai` 4.6.1 (`MODEL=google_genai:gemini-3.5-flash-lite`, key in `GEMINI_API_KEY`). Checkpoint script: `.venv\Scripts\python.exe scripts\phase2_check.py`.

## Phase 3: Safety, errors and API (week 3)
- [x] `app/safety.py`: parse with `sqlglot.parse(sql, read="postgres")`; reject unless there is exactly one statement and it is a query (`exp.Query`).
  - Hardened: walks the parsed tree and rejects write/DDL/session nodes (`Insert`, `Update`, `Delete`, `Merge`, `Create`, `Drop`, `Alter`, `TruncateTable`, `Grant`, `Revoke`, `Copy`, transaction/set/show/command nodes, `Into`, `Lock`) — so `WITH d AS (DELETE ... RETURNING *) SELECT ...`, `SELECT ... INTO` and `SELECT ... FOR UPDATE` are rejected too.
  - Parse errors and safety errors raise `ValueError`; the message is fed back to the LLM on the next attempt.
- [x] `app/main.py`: FastAPI `POST /ask` with Pydantic `Ask` (question is stripped and must be non-empty; blank → 422).
  - Fetch schema once, then up to 3 attempts: `write_sql(question, schema, error)` → `check(sql)` → `run_query(sql)`.
  - Return `{"sql", "columns", "rows"}` on success (`jsonable_encoder` turns `Decimal` into JSON numbers and dates into ISO strings); raise `HTTPException(400, "Could not answer. Try rephrasing.")` after 3 failures.
- [x] Run uvicorn from the project root and test at `http://localhost:8000/docs` (`/docs` 200, OpenAPI lists `/ask`).
- [x] **Checkpoint:** "Delete all customers" changes nothing (row count unchanged, still 59 customers). The read-only user is the main protection; the parser is a second layer.
- **Tests:** `.venv\Scripts\python.exe -m pytest tests/ -q` (63 tests pass; DB tests need the `pg` container running).
- **Notes:** on 2026-12-24 live Gemini replied to "Delete all customers" with a harmless `SELECT 'Deletion is not allowed using SELECT' AS message;` (200, no data touched). The real `DELETE FROM customer` case is rejected by `check()` and covered by `tests/test_main.py::test_delete_all_customers_returns_400_and_changes_nothing`. Start the API with `.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000`.

## Phase 4: Interface and charts (week 4)
- [x] `ui/streamlit_app.py`: title, short caption and example placeholder, "Your question" input + full-width primary "Ask" button (in a form, so Enter also submits).
  - `ui/api.py`: `ask_question(question)` posts to `http://localhost:8000/ask` with a 60-second timeout and returns the JSON answer. Failures raise `ApiError` with a friendly message: service unreachable, timed out, non-OK response ("Could not answer that. Try rephrasing."), or unreadable/incomplete JSON.
  - Blank questions show "Please type a question first." and never call the API; questions are stripped before sending.
- [x] On success: show generated SQL (`st.code`), results table (`st.dataframe` with alt text), and a chart (`st.echarts_chart` with alt text) built by `ui/charts.py`.
  - Bar chart: exactly 2 uniquely named columns, more than 1 row, second column fully numeric (numeric strings from JSON are converted; booleans excluded), first column not dates. Numeric labels become strings on the x-axis.
  - Line chart for date columns: dates in the first column + numeric second column → time x-axis; numeric first column + dates in the second column → dates on the time x-axis; text first column + dates in the second column → dates plotted over categories. ISO dates and `YYYY-MM` strings are parsed.
  - Otherwise only the SQL and table are shown. Empty results show "The query returned no rows." with no table or chart.
- [x] Run API and Streamlit together; tested happy path (bar chart), monthly totals (line chart), empty results, blank input, API stopped (friendly error), and recovery after restarting the API. Live checks used Streamlit's agent API on the running app plus AppTest UI tests and screenshots.
- [x] **Checkpoint:** the first screen explains itself (title, caption, example placeholder, one input, one Ask button) and results/errors need no explanation; a friend can use it without instructions.
- **Tests:** `.venv\Scripts\python.exe -m pytest tests/ -q` (97 tests pass; DB tests need the `pg` container running). New tests: `tests/test_api.py`, `tests/test_charts.py`, `tests/test_streamlit_app.py` (`AppTest`).
- **Notes:** run the API with `.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000` and the UI with `.venv\Scripts\python.exe -m streamlit run ui/streamlit_app.py`, then open `http://localhost:8501`. Good live demo questions: "Count the number of customers in each country. Show the top 5 countries by customer count." (bar) and "Show total invoice amount per month in 2024" (line). "Which 5 countries have the most customers?" made the model return only the country column, so no chart appeared. `API_URL` is still hardcoded in `ui/api.py`; moving it to an env var is a Phase 6 task. Playwright was installed into `.venv` (not yet in `requirements.txt`) for browser checks.

## Phase 5: Accuracy (week 5)
- [ ] Write 50 questions in `eval/questions.json`, each with its correct SQL: 20 easy, 20 medium, 10 hard
- [ ] Set aside 10 extra questions (not in the 50) to test only at the end
- [ ] `eval/run_eval.py`: run both the correct SQL and the generated SQL, compare returned rows; ignore row order unless the question asks for ranking
- [ ] Record the baseline score before any prompt changes
- [ ] Improve one thing at a time: column descriptions → example queries → sending only relevant tables; record the score after each change in a small table
- [ ] Test the 10 unseen questions at the end to check the prompt was not tuned to the test set
- **Checkpoint:** explain the three most common failures.

## Phase 6: Deploy and present (week 6)
- [ ] Write `requirements.txt` and a `Dockerfile`
- [ ] Host PostgreSQL and the API on a service such as Render; load Chinook there and recreate the read-only `reader` user with the same settings
- [ ] Set secrets/environment variables on the host (`DATABASE_URL`, `GEMINI_API_KEY`, `MODEL`); never commit them
- [ ] Change the Streamlit app to read the API URL from an environment variable (local default `http://localhost:8000`)
- [ ] Add rate limiting and keep the provider spending limit on
- [ ] README: problem, architecture diagram, setup steps, accuracy results, limitations, 2-minute demo video
- **Checkpoint:** the live link works on another device.

## Troubleshooting

| Problem | What to check |
|---------|---------------|
| Cannot connect to database | Is the Docker container running? Is port 5432 already in use? |
| Permission denied | Were the grants run inside the `chinook` database? |
| pytest crashes with `NodeId ... has no attribute _str_cache` | `.venv` is running Python 3.10.0, which breaks pytest 9. Rebuild it with `py -3.11 -m venv .venv --clear` and reinstall dependencies |
| `KeyError: 'MODEL'` or API key error | Check `.env` has a real `GEMINI_API_KEY` and `MODEL=google_genai:gemini-3.5-flash-lite`; `.env` is loaded from the project root |
| `Cannot connect to database` / Docker daemon pipe missing | Start Docker Desktop, then `docker start pg` |
| Model invents columns | Print the schema and confirm it reaches the prompt |
| No chart appears | Charts need exactly 2 columns and more than 1 row, with a fully numeric or date column (and no duplicate column names) |
| UI says "Could not reach the question service" | Start the FastAPI server on port 8000, then ask again |
| API key error | Is `.env` in the folder where commands are run? |
| Works locally, fails online | Check environment variables and the hosted database URL |

## Interview preparation
- How do you stop harmful queries?
- How did you measure accuracy, and what improved it?
- What happens with 500 tables?
- What if the model returns valid SQL with the wrong meaning?
- Why FastAPI and PostgreSQL?

## Next step
Phase 4 checkpoint passed. Start **Phase 5** (50-question eval set and baseline accuracy score) when ready and stop at its checkpoint.
