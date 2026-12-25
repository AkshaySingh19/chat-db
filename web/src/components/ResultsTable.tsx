import { useMemo, useState } from "react";
import {
  createSortedRowModel,
  rowSortingFeature,
  sortFn_alphanumeric,
  sortFn_basic,
  sortFn_datetime,
  tableFeatures,
  useTable,
  type ColumnDef,
  type SortingState,
} from "@tanstack/react-table";
import type { ColumnType, Result } from "../api";

const features = tableFeatures({
  rowSortingFeature,
  sortedRowModel: createSortedRowModel(),
  sortFns: {
    alphanumeric: sortFn_alphanumeric,
    basic: sortFn_basic,
    datetime: sortFn_datetime,
  },
});

const intFmt = new Intl.NumberFormat(undefined, { maximumFractionDigits: 0 });
const decimalFmt = new Intl.NumberFormat(undefined, {
  minimumFractionDigits: 2,
  maximumFractionDigits: 4,
});

function formatCell(value: unknown, type: ColumnType, hasDecimals: boolean): string {
  if (value === null || value === undefined) return "No value";
  if (type === "number" && typeof value === "number" && Number.isFinite(value)) {
    return hasDecimals ? decimalFmt.format(value) : intFmt.format(value);
  }
  if (type === "date") {
    const str = String(value);
    if (/^\d{4}-\d{2}-\d{2}T00:00:00/.test(str)) return str.slice(0, 10);
    return str.replace("T", " ").slice(0, 19);
  }
  return String(value);
}

type ResultsTableProps = {
  result: Result;
};

export function ResultsTable({ result }: ResultsTableProps) {
  const [sorting, setSorting] = useState<SortingState>([]);

  const columns = useMemo<ColumnDef<typeof features, unknown[]>[]>(() => {
    const seen = new Map<string, number>();
    return result.columns.map((name, idx) => {
      const count = (seen.get(name) ?? 0) + 1;
      seen.set(name, count);
      const colType = result.types[idx] ?? "other";
      const hasDecimals =
        colType === "number" &&
        result.rows.some(
          (row) => typeof row[idx] === "number" && !Number.isInteger(row[idx])
        );
      return {
        id: `col_${idx}`,
        accessorFn: (row) => row[idx],
        header: count === 1 ? name : `${name} (${count})`,
        sortFn:
          colType === "number"
            ? "basic"
            : colType === "date"
              ? "datetime"
              : "alphanumeric",
        cell: (info) => formatCell(info.getValue(), colType, hasDecimals),
      };
    });
  }, [result.columns, result.types, result.rows]);

  const table = useTable(
    {
      features,
      data: result.rows,
      columns,
      state: { sorting },
      onSortingChange: setSorting,
    },
    (state) => ({ sorting: state.sorting })
  );

  const rowCount = result.rows.length;
  const rowLabel = rowCount === 1 ? "1 row" : `${intFmt.format(rowCount)} rows`;

  return (
    <section
      aria-label="Query results"
      className="overflow-hidden rounded-[6px] border border-[var(--line)] bg-[var(--surface)]"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-[var(--line)] px-4 py-2.5 sm:px-5">
        <h2 className="text-sm font-semibold text-[var(--ink)]">
          Results
          <span className="ml-2 font-normal text-[var(--ink-muted)] tabular-nums">
            {rowLabel}
          </span>
        </h2>
        {result.truncated ? (
          <p
            role="status"
            className="rounded-[4px] border border-[var(--warn-line)] bg-[var(--warn-bg)] px-2 py-0.5 text-xs font-semibold text-[var(--warn)]"
          >
            Showing the first 500 rows.
          </p>
        ) : null}
      </div>

      <div className="max-h-[460px] overflow-auto">
        <table className="w-full border-collapse text-left text-sm">
          <thead className="sticky top-0 z-10 bg-[var(--bg)]">
            {table.getHeaderGroups().map((headerGroup) => (
              <tr key={headerGroup.id} className="border-b border-[var(--line)]">
                {headerGroup.headers.map((header, idx) => {
                  const colType = result.types[idx] ?? "other";
                  const dir = header.column.getIsSorted();
                  const ariaSort =
                    dir === "asc"
                      ? "ascending"
                      : dir === "desc"
                        ? "descending"
                        : "none";
                  return (
                    <th
                      key={header.id}
                      scope="col"
                      aria-sort={ariaSort}
                      className={`whitespace-nowrap px-4 py-2 font-semibold text-[var(--ink)] sm:px-5 ${
                        colType === "number" ? "text-right" : "text-left"
                      }`}
                    >
                      <button
                        type="button"
                        onClick={header.column.getToggleSortingHandler()}
                        className={`inline-flex items-center gap-1 hover:text-[var(--accent)] ${
                          colType === "number" ? "flex-row-reverse" : ""
                        }`}
                      >
                        <span>
                          <table.FlexRender header={header} />
                        </span>
                        <span
                          aria-hidden="true"
                          className={`text-[11px] leading-none ${
                            dir ? "text-[var(--accent)]" : "text-[var(--sort-idle)]"
                          }`}
                        >
                          {dir === "asc" ? "▲" : dir === "desc" ? "▼" : "↕"}
                        </span>
                      </button>
                    </th>
                  );
                })}
              </tr>
            ))}
          </thead>
          <tbody className="divide-y divide-[var(--line)]">
            {table.getRowModel().rows.map((row) => (
              <tr key={row.id} className="hover:bg-[var(--bg)]">
                {row.getAllCells().map((cell, idx) => {
                  const colType = result.types[idx] ?? "other";
                  const raw = cell.getValue();
                  return (
                    <td
                      key={cell.id}
                      className={`max-w-[360px] truncate px-4 py-2 sm:px-5 ${
                        colType === "number"
                          ? "text-right tabular-nums"
                          : "text-left"
                      } ${
                        raw === null || raw === undefined
                          ? "text-[var(--ink-muted)]"
                          : "text-[var(--ink)]"
                      }`}
                      title={
                        raw === null || raw === undefined ? undefined : String(raw)
                      }
                    >
                      <table.FlexRender cell={cell} />
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
