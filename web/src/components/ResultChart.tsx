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
      className="border-b border-[#D9DEE5] bg-white px-4 py-4 sm:px-6"
    >
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold text-[#17202A]">{yLabel}</h2>
        {chart.note ? (
          <p className="text-xs text-[#52606D]">{chart.note}</p>
        ) : null}
      </div>

      <div className="h-[260px] w-full min-w-0">
        <ResponsiveContainer width="100%" height="100%">
          {isLine ? (
            <LineChart
              data={chart.data}
              margin={{ top: 8, right: 16, bottom: 8, left: 8 }}
            >
              <CartesianGrid
                stroke="#D9DEE5"
                strokeDasharray="0"
                vertical={false}
              />
              <XAxis
                dataKey="label"
                tickFormatter={(v) => formatTick(String(v), true)}
                tick={{ fill: "#52606D", fontSize: 12 }}
                axisLine={{ stroke: "#D9DEE5" }}
                tickLine={false}
                minTickGap={24}
              />
              <YAxis
                tickFormatter={(v) => numberFmt.format(Number(v))}
                tick={{ fill: "#52606D", fontSize: 12 }}
                axisLine={false}
                tickLine={false}
                width={64}
              />
              <Tooltip
                labelFormatter={(v) => String(v).slice(0, 10)}
                formatter={(value) => [
                  numberFmt.format(Number(value ?? 0)),
                  yLabel,
                ]}
                contentStyle={{
                  backgroundColor: "#FFFFFF",
                  border: "1px solid #D9DEE5",
                  borderRadius: "4px",
                  color: "#17202A",
                  fontSize: "12px",
                  boxShadow: "none",
                }}
              />
              <Line
                type="monotone"
                dataKey="value"
                stroke="#2447D5"
                strokeWidth={2}
                dot={{ r: 3, fill: "#2447D5", strokeWidth: 0 }}
                activeDot={{ r: 5, fill: "#2447D5" }}
                isAnimationActive={false}
              />
            </LineChart>
          ) : (
            <BarChart
              data={chart.data}
              margin={{ top: 8, right: 16, bottom: 24, left: 8 }}
            >
              <CartesianGrid
                stroke="#D9DEE5"
                strokeDasharray="0"
                vertical={false}
              />
              <XAxis
                dataKey="label"
                tickFormatter={(v) => formatTick(String(v), false)}
                tick={{ fill: "#52606D", fontSize: 12 }}
                axisLine={{ stroke: "#D9DEE5" }}
                tickLine={false}
                interval={0}
                angle={chart.data.length > 6 ? -28 : 0}
                textAnchor={chart.data.length > 6 ? "end" : "middle"}
                height={chart.data.length > 6 ? 64 : 30}
              />
              <YAxis
                tickFormatter={(v) => numberFmt.format(Number(v))}
                tick={{ fill: "#52606D", fontSize: 12 }}
                axisLine={false}
                tickLine={false}
                width={64}
              />
              <Tooltip
                formatter={(value) => [
                  numberFmt.format(Number(value ?? 0)),
                  yLabel,
                ]}
                cursor={{ fill: "rgba(36, 71, 213, 0.06)" }}
                contentStyle={{
                  backgroundColor: "#FFFFFF",
                  border: "1px solid #D9DEE5",
                  borderRadius: "4px",
                  color: "#17202A",
                  fontSize: "12px",
                  boxShadow: "none",
                }}
              />
              <Bar
                dataKey="value"
                fill="#2447D5"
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
