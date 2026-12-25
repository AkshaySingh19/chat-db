export type ColumnType = "number" | "date" | "text" | "other";

export type Result = {
  sql: string;
  columns: string[];
  types: ColumnType[];
  rows: unknown[][];
  truncated: boolean;
};

export type TableSchema = {
  name: string;
  columns: { name: string; type: string }[];
};

const BASE = (import.meta.env.VITE_API_URL ?? "/api").replace(/\/$/, "");

async function post(path: string, body: object, cancel: AbortSignal): Promise<Result> {
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, 120_000);
  const stop = () => controller.abort();
  cancel.addEventListener("abort", stop);
  if (cancel.aborted) stop();

  try {
    const res = await fetch(BASE + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: controller.signal,
    });
    if (res.status === 429) throw new Error("Too many requests. Wait and try again.");
    const data = await res.json().catch(() => null);
    if (res.status === 422) throw new Error("The input is empty or too long.");
    if (!res.ok) {
      throw new Error(
        typeof data?.detail === "string"
          ? data.detail
          : "The server is not responding properly."
      );
    }
    return data as Result;
  } catch (e) {
    if (timedOut) throw new Error("This took too long. Try again.");
    if (cancel.aborted) throw new Error("Cancelled.");
    if (e instanceof TypeError) {
      throw new Error("Cannot reach the server. Check your connection.");
    }
    throw e;
  } finally {
    clearTimeout(timer);
    cancel.removeEventListener("abort", stop);
  }
}

export async function getSchema(cancel?: AbortSignal): Promise<TableSchema[]> {
  const res = await fetch(BASE + "/schema", { signal: cancel });
  if (!res.ok) throw new Error("Could not load database tables.");
  const data = (await res.json()) as { tables?: TableSchema[] };
  return Array.isArray(data?.tables) ? data.tables : [];
}

export const ask = (question: string, cancel: AbortSignal) =>
  post("/ask", { question }, cancel);
export const run = (sql: string, cancel: AbortSignal) =>
  post("/run", { sql }, cancel);
