import { useState } from "react";
import CodeMirror, { EditorView } from "@uiw/react-codemirror";
import { PostgreSQL, sql as sqlLang } from "@codemirror/lang-sql";

type SqlEditorProps = {
  open: boolean;
  onToggle: () => void;
  sql: string;
  onChange: (value: string) => void;
  onRun: () => void;
  onCancel: () => void;
  loading: boolean;
  dark: boolean;
};

export function SqlEditor({
  open,
  onToggle,
  sql,
  onChange,
  onRun,
  onCancel,
  loading,
  dark,
}: SqlEditorProps) {
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    if (!sql.trim()) return;
    try {
      await navigator.clipboard.writeText(sql);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard unavailable in restricted contexts.
    }
  }

  return (
    <section className="overflow-hidden rounded-[6px] border border-[var(--line)] bg-[var(--surface)]">
      <div className="flex items-center justify-between gap-2 px-4 py-2.5">
        <button
          type="button"
          onClick={onToggle}
          aria-expanded={open}
          aria-controls="sql-editor-panel"
          className="flex items-center gap-2 text-left text-sm font-semibold text-[var(--ink)] hover:text-[var(--accent)]"
        >
          <svg
            width="14"
            height="14"
            viewBox="0 0 14 14"
            fill="none"
            aria-hidden="true"
            className={`shrink-0 text-[var(--ink-muted)] transition-transform duration-150 ${
              open ? "rotate-90" : ""
            }`}
          >
            <path
              d="M5 3l4 4-4 4"
              stroke="currentColor"
              strokeWidth="1.5"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
          <span>SQL (edit and run)</span>
        </button>

        <div className="flex items-center gap-2">
          {sql.trim() ? (
            <button
              type="button"
              onClick={() => void handleCopy()}
              aria-live="polite"
              className="rounded-[4px] border border-[var(--line)] bg-[var(--surface)] px-2.5 py-1 text-xs font-semibold text-[var(--ink)] transition-colors duration-150 hover:bg-[var(--surface-subtle)]"
            >
              {copied ? "Copied" : "Copy"}
            </button>
          ) : null}
          {open ? (
            <button
              type="button"
              onClick={onRun}
              disabled={loading || !sql.trim()}
              className="rounded-[4px] bg-[var(--accent-btn)] px-3 py-1 text-xs font-semibold text-white transition-colors duration-150 hover:bg-[var(--accent-btn-hover)] disabled:cursor-not-allowed disabled:opacity-50"
            >
              Run SQL
            </button>
          ) : null}
          {open && loading ? (
            <button
              type="button"
              onClick={onCancel}
              className="rounded-[4px] border border-[var(--line)] bg-[var(--surface)] px-2.5 py-1 text-xs font-semibold text-[var(--ink)] transition-colors duration-150 hover:bg-[var(--surface-subtle)]"
            >
              Cancel
            </button>
          ) : null}
        </div>
      </div>

      {open ? (
        <div
          id="sql-editor-panel"
          className="border-t border-[var(--line)]"
        >
          <CodeMirror
            value={sql}
            theme={dark ? "dark" : "light"}
            minHeight="96px"
            maxHeight="260px"
            extensions={[sqlLang({ dialect: PostgreSQL }), EditorView.lineWrapping]}
            onChange={onChange}
            basicSetup={{
              lineNumbers: true,
              highlightActiveLine: false,
              foldGutter: false,
              bracketMatching: true,
            }}
            aria-label="SQL query editor"
            placeholder="SELECT count(*) FROM customer"
          />
          <div className="border-t border-[var(--line)] bg-[var(--bg)] px-4 py-1.5 text-xs text-[var(--ink-muted)]">
            Read-only SELECT queries only, up to 500 rows, 5&nbsp;s timeout.
          </div>
        </div>
      ) : null}
    </section>
  );
}
