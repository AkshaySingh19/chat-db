import assert from "node:assert/strict";
import test from "node:test";
import { pickChart } from "./chart.ts";

test("draws a line chart for unique dates and numeric second column, sorted", () => {
  const chart = pickChart({
    sql: "SELECT ...",
    columns: ["month", "sales"],
    types: ["date", "number"],
    rows: [
      ["2024-03-01", 90],
      ["2024-01-01", 110],
      ["2024-02-01", 250],
    ],
    truncated: false,
  });

  assert.deepEqual(chart, {
    kind: "line",
    data: [
      { label: "2024-01-01", value: 110 },
      { label: "2024-02-01", value: 250 },
      { label: "2024-03-01", value: 90 },
    ],
  });
});

test("skips line chart when dates repeat or rows are truncated", () => {
  assert.equal(
    pickChart({
      sql: "SELECT ...",
      columns: ["day", "sales"],
      types: ["date", "number"],
      rows: [
        ["2024-01-01", 10],
        ["2024-01-01", 20],
      ],
      truncated: false,
    }),
    null
  );
  assert.equal(
    pickChart({
      sql: "SELECT ...",
      columns: ["day", "sales"],
      types: ["date", "number"],
      rows: [
        ["2024-01-01", 10],
        ["2024-01-02", 20],
      ],
      truncated: true,
    }),
    null
  );
});

test("draws a bar chart for text + number and caps at 20 rows with note", () => {
  const rows = Array.from({ length: 22 }, (_, i) => [`Item ${i}`, i + 1]);
  const chart = pickChart({
    sql: "SELECT ...",
    columns: ["name", "total"],
    types: ["text", "number"],
    rows,
    truncated: false,
  });

  assert.equal(chart?.kind, "bar");
  assert.equal(chart?.data.length, 20);
  assert.equal(chart?.note, "Chart shows the first 20 rows.");
});

test("returns null for ID columns, nulls, fewer than 2 rows, or number-first", () => {
  assert.equal(
    pickChart({
      sql: "SELECT ...",
      columns: ["name", "customer_id"],
      types: ["text", "number"],
      rows: [
        ["Alice", 1],
        ["Bob", 2],
      ],
      truncated: false,
    }),
    null
  );
  assert.equal(
    pickChart({
      sql: "SELECT ...",
      columns: ["year", "total"],
      types: ["number", "number"],
      rows: [
        [2023, 10],
        [2024, 20],
      ],
      truncated: false,
    }),
    null
  );
  assert.equal(
    pickChart({
      sql: "SELECT ...",
      columns: ["name", "total"],
      types: ["text", "number"],
      rows: [
        ["Rock", 10],
        ["Jazz", null],
      ],
      truncated: false,
    }),
    null
  );
  assert.equal(
    pickChart({
      sql: "SELECT ...",
      columns: ["name", "total"],
      types: ["text", "number"],
      rows: [["Rock", 10]],
      truncated: false,
    }),
    null
  );
});
