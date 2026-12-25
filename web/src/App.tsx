import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { ask, getSchema, run, type Result, type TableSchema } from "./api";
import { pickChart } from "./chart";
import { ResultChart } from "./components/ResultChart";
import { ResultsTable } from "./components/ResultsTable";
import { Sidebar, type HistoryItem } from "./components/Sidebar";
import { SqlEditor } from "./components/SqlEditor";

const HISTORY_KEY = "chatdb.history.v1";
const MAX_HISTORY = 25;

const STARTER_QUESTIONS = [
  "Top 5 customers by total spend",
  "Which genres earn the most?",
  "How have monthly sales changed over time?",
];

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

export default function App() {
  const [question, setQuestion] = useState("");
  const [sql, setSql] = useState("");
  const [sqlOpen, setSqlOpen] = useState(false);
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [tables, setTables] = useState<TableSchema[]>([]);
  const [schemaError, setSchemaError] = useState<string | null>(null);
  const [history, setHistory] = useState<HistoryItem[]>(() => loadHistory());

  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    const controller = new AbortController();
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
    return () => {
      controller.abort();
      abortRef.current?.abort();
    };
  }, []);

  const chart = useMemo(() => (result ? pickChart(result) : null), [result]);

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
    if (!q) {
      setError("Type a question first.");
      return;
    }
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setQuestion(q);
    setLoading(true);
    setError(null);
    setDrawerOpen(false);

    try {
      const data = await ask(q, controller.signal);
      setResult(data);
      setSql(data.sql);
      if (data.rows.length === 0) setSqlOpen(true);
      pushHistory({ question: q, sql: data.sql, kind: "ask" });
    } catch (err) {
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
    setLoading(true);
    setError(null);
    setDrawerOpen(false);

    try {
      const data = await run(q, controller.signal);
      setResult(data);
      setSql(data.sql);
      pushHistory({ question: "", sql: data.sql, kind: "run" });
    } catch (err) {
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
      history={history}
      onPickHistory={handlePickHistory}
      onClearHistory={handleClearHistory}
      onInsertTable={handleInsertTable}
    />
  );

  return (
    <div className="min-h-screen bg-[#F7F8FA] text-[#17202A]">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-[4px] focus:bg-[#2447D5] focus:px-3 focus:py-1.5 focus:text-sm focus:font-semibold focus:text-white"
      >
        Skip to content
      </a>

      <div className="flex min-h-screen flex-col md:flex-row">
        <aside className="hidden w-[264px] shrink-0 border-r border-[#D9DEE5] bg-[#F7F8FA] md:flex md:flex-col md:sticky md:top-0 md:h-screen">
          <div className="border-b border-[#D9DEE5] px-4 py-3.5">
            <h1 className="text-sm font-semibold tracking-[-0.01em] text-[#17202A]">
              Chinook Workbench
            </h1>
          </div>
          <div className="min-h-0 flex-1">{sidebar}</div>
        </aside>

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-20 border-b border-[#D9DEE5] bg-white px-4 py-3 sm:px-6">
            <div className="mb-2.5 flex items-center justify-between gap-2 md:hidden">
              <span className="text-sm font-semibold text-[#17202A]">
                Chinook Workbench
              </span>
              <button
                type="button"
                aria-expanded={drawerOpen}
                aria-controls="mobile-sidebar"
                onClick={() => setDrawerOpen((prev) => !prev)}
                className="rounded-[4px] border border-[#D9DEE5] bg-white px-2.5 py-1 text-xs font-semibold text-[#17202A] hover:bg-[#F7F8FA]"
              >
                Tables and history
              </button>
            </div>

            <form
              onSubmit={handleSubmit}
              className="flex flex-nowrap items-center gap-2"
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
                className="min-w-0 flex-1 rounded-[4px] border border-[#D9DEE5] bg-[#F7F8FA] px-3 py-2 text-sm text-[#17202A] placeholder:text-[#52606D]"
              />
              <button
                type="submit"
                disabled={loading}
                className="shrink-0 rounded-[4px] bg-[#2447D5] px-4 py-2 text-sm font-semibold text-white transition-colors duration-150 hover:bg-[#1C39B0] disabled:cursor-not-allowed disabled:opacity-50"
              >
                Ask
              </button>
              {loading ? (
                <button
                  type="button"
                  onClick={handleCancel}
                  className="shrink-0 rounded-[4px] border border-[#D9DEE5] bg-white px-3.5 py-2 text-sm font-semibold text-[#17202A] transition-colors duration-150 hover:bg-[#F7F8FA]"
                >
                  Cancel
                </button>
              ) : null}
            </form>
          </header>

          {drawerOpen ? (
            <div
              id="mobile-sidebar"
              className="max-h-[60vh] overflow-y-auto border-b border-[#D9DEE5] bg-[#F7F8FA] md:hidden"
            >
              {sidebar}
            </div>
          ) : null}

          <main id="main-content" className="flex min-w-0 flex-1 flex-col">
            {loading ? (
              <section
                role="status"
                aria-live="polite"
                className="border-b border-[#D9DEE5] bg-white px-4 py-5 sm:px-6"
              >
                <p className="mb-3 text-sm font-semibold text-[#17202A]">
                  Writing and checking SQL
                </p>
                <div className="space-y-2.5" aria-hidden="true">
                  <div className="h-3.5 w-2/3 animate-pulse rounded-[2px] bg-[#EBEEF3]" />
                  <div className="h-3.5 w-1/2 animate-pulse rounded-[2px] bg-[#EBEEF3]" />
                  <div className="h-3.5 w-3/4 animate-pulse rounded-[2px] bg-[#EBEEF3]" />
                </div>
              </section>
            ) : null}

            {error ? (
              <div
                role="alert"
                aria-live="polite"
                className="border-b border-[#FECDCA] bg-[#FEF3F2] px-4 py-3 text-sm text-[#B42318] sm:px-6"
              >
                {error}
              </div>
            ) : null}

            {!loading && result === null && !error ? (
              <section className="px-4 py-10 sm:px-6">
                <h2 className="mb-1 text-base font-semibold text-[#17202A]">
                  Explore the Chinook music store
                </h2>
                <p className="mb-5 max-w-[60ch] text-sm text-[#52606D]">
                  Ask a question in plain English to generate read-only PostgreSQL, or open the SQL editor below to write your own query.
                </p>
                <ul className="flex max-w-[68ch] flex-col divide-y divide-[#D9DEE5] overflow-hidden rounded-[4px] border border-[#D9DEE5] bg-white">
                  {STARTER_QUESTIONS.map((item) => (
                    <li key={item}>
                      <button
                        type="button"
                        onClick={() => void runAsk(item)}
                        className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left text-sm text-[#17202A] hover:bg-[#F7F8FA]"
                      >
                        <span>{item}</span>
                        <svg
                          width="14"
                          height="14"
                          viewBox="0 0 14 14"
                          fill="none"
                          aria-hidden="true"
                          className="shrink-0 text-[#52606D]"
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
                {result.rows.length === 0 ? (
                  error ? null : (
                    <section className="border-b border-[#D9DEE5] bg-white px-4 py-6 text-sm text-[#52606D] sm:px-6">
                      The query ran but returned no rows.
                    </section>
                  )
                ) : (
                  <>
                    {chart ? (
                      <ResultChart chart={chart} yLabel={result.columns[1]} />
                    ) : null}
                    <ResultsTable result={result} />
                  </>
                )}
              </>
            ) : null}

            <SqlEditor
              open={sqlOpen}
              onToggle={() => setSqlOpen((prev) => !prev)}
              sql={sql}
              onChange={setSql}
              onRun={() => void runSqlQuery(sql)}
              onCancel={handleCancel}
              loading={loading}
            />
          </main>
        </div>
      </div>
    </div>
  );
}
