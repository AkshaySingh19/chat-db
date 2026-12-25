import { useState } from "react";
import type { TableSchema } from "../api";

export type HistoryItem = {
  id: string;
  question: string;
  sql: string;
  kind: "ask" | "run";
  timestamp: number;
};

type SidebarProps = {
  tables: TableSchema[];
  schemaError: string | null;
  onRetrySchema: () => void;
  history: HistoryItem[];
  onPickHistory: (item: HistoryItem) => void;
  onClearHistory: () => void;
  onInsertTable: (tableName: string) => void;
};

export function Sidebar({
  tables,
  schemaError,
  onRetrySchema,
  history,
  onPickHistory,
  onClearHistory,
  onInsertTable,
}: SidebarProps) {
  const [expanded, setExpanded] = useState<string | null>(null);

  return (
    <div className="flex h-full flex-col divide-y divide-[var(--line)] overflow-y-auto text-sm">
      <section aria-label="Database tables" className="px-4 py-4">
        <h2 className="mb-2 text-xs font-semibold text-[var(--ink-muted)]">
          Tables{tables.length ? ` (${tables.length})` : ""}
        </h2>

        {schemaError ? (
          <div className="space-y-2">
            <p className="text-xs text-[var(--danger)]">{schemaError}</p>
            <button
              type="button"
              onClick={onRetrySchema}
              className="rounded-[4px] border border-[var(--line)] bg-[var(--surface)] px-2.5 py-1 text-xs font-semibold text-[var(--ink)] hover:bg-[var(--surface-subtle)]"
            >
              Retry
            </button>
          </div>
        ) : tables.length === 0 ? (
          <p className="text-xs text-[var(--ink-muted)]">Loading tables…</p>
        ) : (
          <ul className="space-y-0.5">
            {tables.map((table) => {
              const isOpen = expanded === table.name;
              return (
                <li key={table.name}>
                  <button
                    type="button"
                    aria-expanded={isOpen}
                    onClick={() => setExpanded(isOpen ? null : table.name)}
                    className="flex w-full items-center gap-1.5 rounded-[4px] px-1.5 py-1 text-left text-[var(--ink)] hover:bg-[var(--surface-subtle)]"
                  >
                    <svg
                      width="12"
                      height="12"
                      viewBox="0 0 12 12"
                      fill="none"
                      aria-hidden="true"
                      className={`shrink-0 text-[var(--ink-muted)] transition-transform duration-150 ${
                        isOpen ? "rotate-90" : ""
                      }`}
                    >
                      <path
                        d="M4.25 2.5L7.75 6l-3.5 3.5"
                        stroke="currentColor"
                        strokeWidth="1.4"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      />
                    </svg>
                    <span className="truncate font-semibold" translate="no">
                      {table.name}
                    </span>
                  </button>

                  {isOpen ? (
                    <div className="ml-4 mt-1 mb-2 border-l border-[var(--line)] pl-3">
                      <ul className="space-y-0.5">
                        {table.columns.map((col) => (
                          <li
                            key={col.name}
                            className="flex items-baseline justify-between gap-2 py-0.5 text-xs"
                          >
                            <span className="truncate text-[var(--ink)]" translate="no">
                              {col.name}
                            </span>
                            <span className="shrink-0 text-[var(--ink-muted)]">
                              {col.type}
                            </span>
                          </li>
                        ))}
                      </ul>
                      <button
                        type="button"
                        onClick={() => onInsertTable(table.name)}
                        className="mt-2 text-xs font-semibold text-[var(--accent)] hover:underline"
                      >
                        Preview 20 rows
                      </button>
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ul>
        )}
      </section>

      <section aria-label="Query history" className="px-4 py-4">
        <div className="mb-2 flex items-center justify-between gap-2">
          <h2 className="text-xs font-semibold text-[var(--ink-muted)]">History</h2>
          {history.length > 0 ? (
            <button
              type="button"
              onClick={onClearHistory}
              className="text-xs text-[var(--ink-muted)] hover:text-[var(--ink)] hover:underline"
            >
              Clear history
            </button>
          ) : null}
        </div>

        {history.length === 0 ? (
          <p className="text-xs text-[var(--ink-muted)]">
            Asked questions appear here and stay across refreshes.
          </p>
        ) : (
          <ul className="space-y-1">
            {history.map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  onClick={() => onPickHistory(item)}
                  className="block w-full rounded-[4px] px-1.5 py-1.5 text-left text-xs text-[var(--ink)] hover:bg-[var(--surface-subtle)]"
                  title={item.question || item.sql}
                >
                  <span
                    className={`block truncate ${
                      item.kind === "run" ? "font-mono" : ""
                    }`}
                  >
                    {item.kind === "ask" ? item.question : item.sql}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
