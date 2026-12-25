import type { Result } from "./api";

const MAX_BARS = 20;

export type Chart = {
  kind: "line" | "bar";
  data: { label: string; value: number }[];
  note?: string;
};

export function pickChart({ columns, types, rows, truncated }: Result): Chart | null {
  if (columns.length !== 2 || rows.length < 2) return null;
  if (types[1] !== "number" || /(^|_)id$/i.test(columns[1])) return null;
  if (rows.some(([a, b]) => a === null || b === null)) return null;
  const data = rows.map(([a, b]) => ({ label: String(a), value: Number(b) }));

  // Dates first.
  if (types[0] === "date") {
    const unique = new Set(data.map((d) => d.label)).size === data.length;
    if (!unique || truncated) return null;
    return { kind: "line", data: data.sort((a, b) => a.label.localeCompare(b.label)) };
  }
  if (types[0] === "text") {
    const cut = data.length > MAX_BARS;
    return {
      kind: "bar",
      data: data.slice(0, MAX_BARS),
      note: cut ? `Chart shows the first ${MAX_BARS} rows.` : undefined,
    };
  }
  return null;
}
