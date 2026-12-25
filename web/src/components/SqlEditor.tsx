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
};

export function SqlEditor({
  open,
  onToggle,
  sql,
  onChange,
  onRun,
  onCancel,
  loading,
}: SqlEditorProps) {
  return (
    <section className="border-t border-[#D9DEE5] bg-white">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        aria-controls="sql-editor-panel"
        className="flex w-full items-center gap-2 px-4 py-3 text-left text-sm font-semibold text-[#17202A] hover:bg-[#F7F8FA] sm:px-6"
      >
        <svg
          width="14"
          height="14"
          viewBox="0 0 14 14"
          fill="none"
          aria-hidden="true"
          className={`shrink-0 text-[#52606D] transition-transform duration-150 ${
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

      {open ? (
        <div
          id="sql-editor-panel"
          className="border-t border-[#D9DEE5] px-4 py-3 sm:px-6"
        >
          <div className="overflow-hidden rounded-[4px] border border-[#D9DEE5]">
            <CodeMirror
              value={sql}
              height="140px"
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
          </div>

          <div className="mt-3 flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={onRun}
              disabled={loading || !sql.trim()}
              className="rounded-[4px] bg-[#2447D5] px-3.5 py-1.5 text-sm font-semibold text-white transition-colors duration-150 hover:bg-[#1C39B0] disabled:cursor-not-allowed disabled:opacity-50"
            >
              Run SQL
            </button>
            {loading ? (
              <button
                type="button"
                onClick={onCancel}
                className="rounded-[4px] border border-[#D9DEE5] bg-white px-3.5 py-1.5 text-sm font-semibold text-[#17202A] transition-colors duration-150 hover:bg-[#F7F8FA]"
              >
                Cancel
              </button>
            ) : null}
            <span className="text-xs text-[#52606D]">
              Read-only SELECT queries only, up to 500 rows, 5&nbsp;s timeout.
            </span>
          </div>
        </div>
      ) : null}
    </section>
  );
}
