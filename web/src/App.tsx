import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { ask, getSchema, run, type Result, type TableSchema } from "./api";
import { pickChart } from "./chart";
import { ChartBoundary } from "./components/ChartBoundary";
import { ResultChart } from "./components/ResultChart";
import { ResultsTable } from "./components/ResultsTable";
import { Sidebar, type HistoryItem } from "./components/Sidebar";
import { SqlEditor } from "./components/SqlEditor";

function extractAssumption(sqlText: string): string | null {
  const firstLine = sqlText.trimStart().split(/\r?\n/, 1)[0] ?? "";
  const match = /^--\s*Assumed:\s*(.+)$/i.exec(firstLine);
  return match ? match[1].trim() : null;
}

const HISTORY_KEY = "chatdb.history.v1";
const THEME_KEY = "chatdb.theme.v1";
const MAX_HISTORY = 25;

const STARTER_QUESTIONS = [
  "Top 5 customers by total spend",
  "Which genres earn the most?",
  "How have monthly sales changed over time?",
];

function loadInitialDark(): boolean {
  try {
    return document.documentElement.classList.contains("dark");
  } catch {
    return false;
  }
}

function loadHistory(): HistoryItem[] {
  try {
    const raw = localStorage.getItem(HISTORY_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.slice(0, MAX_HISTORY) : [];
  } catch {
    return [];
  }
}

function saveHistory(items: HistoryItem[]): void {
  try {
    localStorage.setItem(HISTORY_KEY, JSON.stringify(items.slice(0, MAX_HISTORY)));
  } catch {
    // Ignore storage quota or privacy-mode errors.
  }
}

function ThemeToggle({ dark, onToggle }: { dark: boolean; onToggle: () => void }) {
  return (
    <button
      type="button"
      onClick={onToggle}
      aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
      title={dark ? "Light mode" : "Dark mode"}
      className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-[4px] border border-[var(--line)] bg-[var(--surface)] text-[var(--ink-muted)] transition-colors duration-150 hover:bg-[var(--surface-subtle)] hover:text-[var(--ink)]"
    >
      {dark ? (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <circle cx="12" cy="12" r="4" stroke="currentColor" strokeWidth="1.8" />
          <path
            d="M12 3v2M12 19v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M3 12h2M19 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
          />
        </svg>
      ) : (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <path
            d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8Z"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      )}
    </button>
  );
}

export default function App() {
  const [dark, setDark] = useState<boolean>(() => loadInitialDark());
  const [question, setQuestion] = useState("");
  const [sql, setSql] = useState("");
  const [sqlOpen, setSqlOpen] = useState(true);
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [tables, setTables] = useState<TableSchema[]>([]);
  const [schemaError, setSchemaError] = useState<string | null>(null);
  const [history, setHistory] = useState<HistoryItem[]>(() => loadHistory());

  const abortRef = useRef<AbortController | null>(null);
  const schemaAbortRef = useRef<AbortController | null>(null);

  const loadTables = useCallback(() => {
    schemaAbortRef.current?.abort();
    const controller = new AbortController();
    schemaAbortRef.current = controller;
    getSchema(controller.signal)
      .then((list) => {
        setTables(list);
        setSchemaError(null);
      })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setSchemaError(
            err instanceof Error ? err.message : "Could not load database tables."
          );
        }
      });
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", dark ? "#0F1419" : "#F7F8FA");
    try {
      localStorage.setItem(THEME_KEY, dark ? "dark" : "light");
    } catch {
      // Ignore storage errors.
    }
  }, [dark]);

  useEffect(() => {
    loadTables();
    return () => {
      schemaAbortRef.current?.abort();
      abortRef.current?.abort();
    };
  }, [loadTables]);

  const chart = useMemo(() => (result ? pickChart(result) : null), [result]);
  const assumption = useMemo(
    () => (result ? extractAssumption(result.sql) : null),
    [result]
  );

  function pushHistory(entry: Omit<HistoryItem, "id" | "timestamp">) {
    setHistory((prev) => {
      const key = entry.kind === "ask" ? entry.question.toLowerCase() : entry.sql;
      const filtered = prev.filter((item) =>
        item.kind === entry.kind
          ? (item.kind === "ask" ? item.question.toLowerCase() : item.sql) !== key
          : true
      );
      const next: HistoryItem[] = [
        {
          ...entry,
          id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
          timestamp: Date.now(),
        },
        ...filtered,
      ].slice(0, MAX_HISTORY);
      saveHistory(next);
      return next;
    });
  }

  async function runAsk(rawQuestion: string) {
    const q = rawQuestion.trim();
    if (q.length < 3) {
      setError("Type at least 3 characters.");
      return;
    }
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setQuestion(q);
    setResult(null);
    setLoading(true);
    setError(null);
    setDrawerOpen(false);

    try {
      const data = await ask(q, controller.signal);
      if (abortRef.current !== controller) return;
      setResult(data);
      setSql(data.sql);
      setSqlOpen(true);
      pushHistory({ question: q, sql: data.sql, kind: "ask" });
    } catch (err) {
      if (abortRef.current !== controller) return;
      const msg = err instanceof Error ? err.message : "Something went wrong.";
      setError(msg);
      if (sql) setSqlOpen(true);
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
        setLoading(false);
      }
    }
  }

  async function runSqlQuery(rawSql: string) {
    const q = rawSql.trim();
    if (!q) {
      setError("Type a SQL query first.");
      return;
    }
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setSql(q);
    setSqlOpen(true);
    setResult(null);
    setLoading(true);
    setError(null);
    setDrawerOpen(false);

    try {
      const data = await run(q, controller.signal);
      if (abortRef.current !== controller) return;
      setResult(data);
      setSql(data.sql);
      pushHistory({ question: "", sql: data.sql, kind: "run" });
    } catch (err) {
      if (abortRef.current !== controller) return;
      const msg = err instanceof Error ? err.message : "Something went wrong.";
      setError(msg);
      setSqlOpen(true);
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
        setLoading(false);
      }
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void runAsk(question);
  }

  function handleCancel() {
    abortRef.current?.abort();
  }

  function handlePickHistory(item: HistoryItem) {
    if (item.kind === "ask") {
      setQuestion(item.question);
      setSql(item.sql);
      setSqlOpen(true);
      void runAsk(item.question);
    } else {
      setSql(item.sql);
      setSqlOpen(true);
      void runSqlQuery(item.sql);
    }
  }

  function handleClearHistory() {
    setHistory([]);
    saveHistory([]);
  }

  function handleInsertTable(tableName: string) {
    const previewSql = `SELECT * FROM ${tableName} LIMIT 20`;
    setSql(previewSql);
    setSqlOpen(true);
    void runSqlQuery(previewSql);
  }

  const sidebar = (
    <Sidebar
      tables={tables}
      schemaError={schemaError}
      onRetrySchema={() => {
        setSchemaError(null);
        loadTables();
      }}
      history={history}
      onPickHistory={handlePickHistory}
      onClearHistory={handleClearHistory}
      onInsertTable={handleInsertTable}
    />
  );

  return (
    <div className="min-h-screen bg-[var(--bg)] text-[var(--ink)]">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-[4px] focus:bg-[var(--accent-btn)] focus:px-3 focus:py-1.5 focus:text-sm focus:font-semibold focus:text-white"
      >
        Skip to content
      </a>

      <div className="flex min-h-screen flex-col md:flex-row">
        <aside className="hidden w-[256px] shrink-0 border-r border-[var(--line)] bg-[var(--bg)] md:sticky md:top-0 md:flex md:h-screen md:flex-col">
          <div className="flex h-[60px] items-center justify-between gap-2 border-b border-[var(--line)] px-4">
            <h1 className="text-sm font-semibold tracking-[-0.01em] text-[var(--ink)]">
              Chinook Workbench
            </h1>
            <ThemeToggle dark={dark} onToggle={() => setDark((d) => !d)} />
          </div>
          <div className="min-h-0 flex-1">{sidebar}</div>
        </aside>

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-20 border-b border-[var(--line)] bg-[var(--surface)]">
            <div className="mx-auto w-full max-w-5xl px-4 py-2.5 sm:px-6 lg:px-8">
              <div className="mb-2.5 flex items-center justify-between gap-2 md:hidden">
                <span className="text-sm font-semibold text-[var(--ink)]">
                  Chinook Workbench
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    aria-expanded={drawerOpen}
                    aria-controls="mobile-sidebar"
                    onClick={() => setDrawerOpen((prev) => !prev)}
                    className="rounded-[4px] border border-[var(--line)] bg-[var(--surface)] px-2.5 py-1 text-xs font-semibold text-[var(--ink)] hover:bg-[var(--surface-subtle)]"
                  >
                    Tables and history
                  </button>
                  <ThemeToggle dark={dark} onToggle={() => setDark((d) => !d)} />
                </div>
              </div>

              <form
                onSubmit={handleSubmit}
                className="flex min-h-[40px] flex-nowrap items-center gap-2"
              >
                <label htmlFor="question-input" className="sr-only">
                  Ask a question
                </label>
                <input
                  id="question-input"
                  name="question"
                  type="text"
                  autoComplete="off"
                  maxLength={500}
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="Ask a question about the music store…"
                  className="min-w-0 flex-1 rounded-[4px] border border-[var(--line)] bg-[var(--bg)] px-3 py-2 text-sm text-[var(--ink)] placeholder:text-[var(--ink-muted)]"
                />
                <button
                  type="submit"
                  disabled={loading || question.trim().length < 3}
                  className="shrink-0 rounded-[4px] bg-[var(--accent-btn)] px-4 py-2 text-sm font-semibold text-white transition-colors duration-150 hover:bg-[var(--accent-btn-hover)] disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Ask
                </button>
                {loading ? (
                  <button
                    type="button"
                    onClick={handleCancel}
                    className="shrink-0 rounded-[4px] border border-[var(--line)] bg-[var(--surface)] px-3.5 py-2 text-sm font-semibold text-[var(--ink)] transition-colors duration-150 hover:bg-[var(--surface-subtle)]"
                  >
                    Cancel
                  </button>
                ) : null}
              </form>
            </div>
          </header>

          {drawerOpen ? (
            <div
              id="mobile-sidebar"
              className="max-h-[60vh] overflow-y-auto border-b border-[var(--line)] bg-[var(--bg)] md:hidden"
            >
              {sidebar}
            </div>
          ) : null}

          <main
            id="main-content"
            className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-5 px-4 py-6 sm:px-6 lg:px-8"
          >
            {error ? (
              <div
                role="alert"
                aria-live="polite"
                className="rounded-[6px] border border-[var(--danger-line)] bg-[var(--danger-bg)] px-4 py-3 text-sm text-[var(--danger)]"
              >
                {error}
              </div>
            ) : null}

            <SqlEditor
              open={sqlOpen}
              onToggle={() => setSqlOpen((prev) => !prev)}
              sql={sql}
              onChange={setSql}
              onRun={() => void runSqlQuery(sql)}
              onCancel={handleCancel}
              loading={loading}
              dark={dark}
            />

            {loading ? (
              <section
                role="status"
                aria-live="polite"
                className="rounded-[6px] border border-[var(--line)] bg-[var(--surface)] px-5 py-5"
              >
                <p className="mb-3 text-sm font-semibold text-[var(--ink)]">
                  Writing and checking SQL
                </p>
                <div className="space-y-2.5" aria-hidden="true">
                  <div className="h-3.5 w-2/3 animate-pulse rounded-[2px] bg-[var(--surface-subtle)]" />
                  <div className="h-3.5 w-1/2 animate-pulse rounded-[2px] bg-[var(--surface-subtle)]" />
                  <div className="h-3.5 w-3/4 animate-pulse rounded-[2px] bg-[var(--surface-subtle)]" />
                </div>
              </section>
            ) : null}

            {!loading && result === null && !error ? (
              <section className="mx-auto w-full max-w-2xl py-6 text-center">
                <h2 className="mb-2 text-lg font-semibold tracking-[-0.01em] text-[var(--ink)]">
                  Explore the Chinook music store
                </h2>
                <p className="mx-auto mb-6 max-w-[54ch] text-sm text-[var(--ink-muted)]">
                  Ask a question in plain English to generate read-only PostgreSQL, or write your own query in the SQL editor above.
                </p>
                <ul className="flex flex-col divide-y divide-[var(--line)] overflow-hidden rounded-[6px] border border-[var(--line)] bg-[var(--surface)] text-left">
                  {STARTER_QUESTIONS.map((item) => (
                    <li key={item}>
                      <button
                        type="button"
                        onClick={() => void runAsk(item)}
                        className="flex w-full items-center justify-between gap-3 px-4 py-3 text-sm text-[var(--ink)] transition-colors duration-150 hover:bg-[var(--bg)]"
                      >
                        <span>{item}</span>
                        <svg
                          width="14"
                          height="14"
                          viewBox="0 0 14 14"
                          fill="none"
                          aria-hidden="true"
                          className="shrink-0 text-[var(--ink-muted)]"
                        >
                          <path
                            d="M5 3l4 4-4 4"
                            stroke="currentColor"
                            strokeWidth="1.5"
                            strokeLinecap="round"
                            strokeLinejoin="round"
                          />
                        </svg>
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}

            {!loading && result !== null ? (
              <>
                {assumption ? (
                  <p className="rounded-[6px] border border-[var(--line)] bg-[var(--surface)] px-4 py-2.5 text-sm text-[var(--ink-muted)]">
                    <span className="font-semibold text-[var(--ink)]">Assumed:</span>{" "}
                    {assumption}
                  </p>
                ) : null}
                {result.rows.length === 0 ? (
                  <section className="rounded-[6px] border border-[var(--line)] bg-[var(--surface)] px-5 py-6 text-sm text-[var(--ink-muted)]">
                    The query ran but returned no rows.
                  </section>
                ) : (
                  <>
                    {chart ? (
                      <ChartBoundary key={result.sql}>
                        <ResultChart
                          chart={chart}
                          yLabel={result.columns[1]}
                          allValues={result.rows.map((r) => Number(r[1]))}
                        />
                      </ChartBoundary>
                    ) : null}
                    <ResultsTable result={result} />
                  </>
                )}
              </>
            ) : null}
          </main>
        </div>
      </div>
    </div>
  );
}
