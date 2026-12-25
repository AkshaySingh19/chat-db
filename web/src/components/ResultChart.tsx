import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { Chart } from "../chart";

const numberFmt = new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 });

function formatTick(label: string, isDate: boolean): string {
  if (!isDate) return label.length > 18 ? `${label.slice(0, 17)}…` : label;
  const datePart = label.slice(0, 10);
  const parsed = new Date(`${datePart}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return datePart;
  return new Intl.DateTimeFormat(undefined, {
    year: "numeric",
    month: "short",
  }).format(parsed);
}

type ResultChartProps = {
  chart: Chart;
  yLabel: string;
};

export function ResultChart({ chart, yLabel }: ResultChartProps) {
  const isLine = chart.kind === "line";

  return (
    <section
      aria-label={`${isLine ? "Line" : "Bar"} chart of ${yLabel}`}
      className="overflow-hidden rounded-[6px] border border-[var(--line)] bg-[var(--surface)] px-4 py-4 sm:px-5"
    >
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold text-[var(--ink)]">{yLabel}</h2>
        {chart.note ? (
          <p className="text-xs text-[var(--ink-muted)]">{chart.note}</p>
        ) : null}
      </div>

      <div className="h-[260px] w-full min-w-0">
        <ResponsiveContainer width="100%" height="100%">
          {isLine ? (
            <LineChart
              data={chart.data}
              margin={{ top: 8, right: 16, bottom: 8, left: 4 }}
            >
              <CartesianGrid
                stroke="var(--line)"
                strokeDasharray="0"
                vertical={false}
              />
              <XAxis
                dataKey="label"
                tickFormatter={(v) => formatTick(String(v), true)}
                tick={{ fill: "var(--ink-muted)", fontSize: 12 }}
                axisLine={{ stroke: "var(--line)" }}
                tickLine={false}
                minTickGap={24}
              />
              <YAxis
                tickFormatter={(v) => numberFmt.format(Number(v))}
                tick={{ fill: "var(--ink-muted)", fontSize: 12 }}
                axisLine={false}
                tickLine={false}
                width={60}
              />
              <Tooltip
                labelFormatter={(v) => String(v).slice(0, 10)}
                formatter={(value) => [
                  numberFmt.format(Number(value ?? 0)),
                  yLabel,
                ]}
                contentStyle={{
                  backgroundColor: "var(--surface)",
                  border: "1px solid var(--line)",
                  borderRadius: "4px",
                  color: "var(--ink)",
                  fontSize: "12px",
                  boxShadow: "none",
                }}
              />
              <Line
                type="monotone"
                dataKey="value"
                stroke="var(--accent)"
                strokeWidth={2}
                dot={{ r: 3, fill: "var(--accent)", strokeWidth: 0 }}
                activeDot={{ r: 5, fill: "var(--accent)" }}
                isAnimationActive={false}
              />
            </LineChart>
          ) : (
            <BarChart
              data={chart.data}
              margin={{ top: 8, right: 16, bottom: 24, left: 4 }}
            >
              <CartesianGrid
                stroke="var(--line)"
                strokeDasharray="0"
                vertical={false}
              />
              <XAxis
                dataKey="label"
                tickFormatter={(v) => formatTick(String(v), false)}
                tick={{ fill: "var(--ink-muted)", fontSize: 12 }}
                axisLine={{ stroke: "var(--line)" }}
                tickLine={false}
                interval={0}
                angle={chart.data.length > 6 ? -28 : 0}
                textAnchor={chart.data.length > 6 ? "end" : "middle"}
                height={chart.data.length > 6 ? 64 : 30}
              />
              <YAxis
                tickFormatter={(v) => numberFmt.format(Number(v))}
                tick={{ fill: "var(--ink-muted)", fontSize: 12 }}
                axisLine={false}
                tickLine={false}
                width={60}
              />
              <Tooltip
                formatter={(value) => [
                  numberFmt.format(Number(value ?? 0)),
                  yLabel,
                ]}
                cursor={{ fill: "var(--accent-soft)" }}
                contentStyle={{
                  backgroundColor: "var(--surface)",
                  border: "1px solid var(--line)",
                  borderRadius: "4px",
                  color: "var(--ink)",
                  fontSize: "12px",
                  boxShadow: "none",
                }}
              />
              <Bar
                dataKey="value"
                fill="var(--accent)"
                radius={[2, 2, 0, 0]}
                isAnimationActive={false}
              />
            </BarChart>
          )}
        </ResponsiveContainer>
      </div>
    </section>
  );
}
