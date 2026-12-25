import { useId } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { Chart } from "../chart";

const intFmt = new Intl.NumberFormat(undefined, { maximumFractionDigits: 0 });
const decFmt = new Intl.NumberFormat(undefined, {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

function formatValue(value: number, hasDecimals: boolean): string {
  if (!Number.isFinite(value)) return "—";
  return hasDecimals ? decFmt.format(value) : intFmt.format(value);
}

function humanize(name: string): string {
  const cleaned = name.replace(/[_-]+/g, " ").trim();
  if (!cleaned) return name;
  return cleaned.charAt(0).toUpperCase() + cleaned.slice(1);
}

function formatDateLabel(label: string, full: boolean): string {
  const datePart = label.slice(0, 10);
  const parsed = new Date(`${datePart}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return datePart;
  return new Intl.DateTimeFormat(
    undefined,
    full ? { year: "numeric", month: "long", day: "numeric" } : { year: "numeric", month: "short" }
  ).format(parsed);
}

function formatAxisTick(value: number): string {
  const abs = Math.abs(value);
  if (abs >= 1_000_000) return `${(value / 1_000_000).toFixed(1).replace(/\.0$/, "")}M`;
  if (abs >= 10_000) return `${(value / 1_000).toFixed(0)}k`;
  return intFmt.format(value);
}

function truncateText(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, max - 1)}…` : text;
}

type TooltipPayloadItem = {
  value?: number;
  payload?: { label: string; value: number };
};

type CustomTooltipProps = {
  active?: boolean;
  payload?: TooltipPayloadItem[];
  metricLabel: string;
  hasDecimals: boolean;
  isLine: boolean;
  total: number;
  average: number;
};

function CustomTooltip({
  active,
  payload,
  metricLabel,
  hasDecimals,
  isLine,
  total,
  average,
}: CustomTooltipProps) {
  if (!active || !payload?.length) return null;
  const item = payload[0];
  const rawLabel = item.payload?.label ?? "";
  const val = Number(item.value ?? 0);
  const displayLabel = isLine ? formatDateLabel(rawLabel, true) : rawLabel;

  let secondary = "";
  if (isLine && average > 0) {
    const pctDiff = ((val - average) / average) * 100;
    const sign = pctDiff >= 0 ? "+" : "";
    secondary = `${sign}${pctDiff.toFixed(1)}% vs avg`;
  } else if (!isLine && total > 0) {
    secondary = `${((val / total) * 100).toFixed(1)}% of total`;
  }

  return (
    <div className="rounded-[6px] border border-[var(--line)] bg-[var(--surface)] px-3 py-2 text-xs text-[var(--ink)]">
      <div className="mb-1 max-w-[240px] font-semibold text-[var(--ink)]">
        {displayLabel}
      </div>
      <div className="flex items-baseline justify-between gap-4">
        <span className="text-[var(--ink-muted)]">{metricLabel}</span>
        <span className="font-semibold text-[var(--ink)] tabular-nums">
          {formatValue(val, hasDecimals)}
        </span>
      </div>
      {secondary ? (
        <div className="mt-0.5 text-right text-[11px] text-[var(--ink-muted)] tabular-nums">
          {secondary}
        </div>
      ) : null}
    </div>
  );
}

type ResultChartProps = {
  chart: Chart;
  yLabel: string;
  allValues?: number[];
};

export function ResultChart({ chart, yLabel, allValues }: ResultChartProps) {
  const isLine = chart.kind === "line";
  const isHorizontal = !isLine && chart.data.length > 6;
  const metricLabel = humanize(yLabel);

  const values = allValues?.length ? allValues : chart.data.map((d) => d.value);
  const hasDecimals = values.some((v) => !Number.isInteger(v));
  const total = values.reduce((sum, v) => sum + v, 0);
  const average = values.length ? total / values.length : 0;
  const peak = values.length ? Math.max(...values) : 0;

  const height = isHorizontal ? Math.max(260, chart.data.length * 26 + 32) : 290;
  const maxLabelChars = isHorizontal
    ? Math.max(...chart.data.map((d) => d.label.length), 8)
    : 12;
  const yAxisWidth = isHorizontal ? Math.min(180, Math.max(88, maxLabelChars * 7.2 + 12)) : 56;
  const gradientId = `chart-area-fill-${useId().replace(/:/g, "")}`;

  return (
    <section
      aria-label={`${isLine ? "Line" : "Bar"} chart of ${metricLabel}`}
      className="overflow-hidden rounded-[6px] border border-[var(--line)] bg-[var(--surface)] px-4 py-4 sm:px-5"
    >
      <div className="mb-4 flex flex-wrap items-start justify-between gap-x-6 gap-y-2 border-b border-[var(--line)] pb-3">
        <div>
          <h2 className="text-sm font-semibold text-[var(--ink)]">
            {metricLabel}
          </h2>
          {chart.note ? (
            <p className="mt-0.5 text-xs text-[var(--ink-muted)]">{chart.note}</p>
          ) : null}
        </div>

        <dl className="flex flex-wrap items-baseline gap-x-5 gap-y-1 text-xs">
          <div className="flex items-baseline gap-1.5">
            <dt className="text-[var(--ink-muted)]">Peak</dt>
            <dd className="font-semibold text-[var(--ink)] tabular-nums">
              {formatValue(peak, hasDecimals)}
            </dd>
          </div>
          <div className="flex items-baseline gap-1.5">
            <dt className="text-[var(--ink-muted)]">Average</dt>
            <dd className="font-semibold text-[var(--ink)] tabular-nums">
              {formatValue(average, true)}
            </dd>
          </div>
          <div className="flex items-baseline gap-1.5">
            <dt className="text-[var(--ink-muted)]">Total</dt>
            <dd className="font-semibold text-[var(--ink)] tabular-nums">
              {formatValue(total, hasDecimals)}
            </dd>
          </div>
        </dl>
      </div>

      <div className="w-full min-w-0" style={{ height }}>
        <ResponsiveContainer width="100%" height="100%">
          {isLine ? (
            <AreaChart
              data={chart.data}
              margin={{ top: 10, right: 16, bottom: 4, left: 4 }}
            >
              <defs>
                <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="var(--accent)" stopOpacity={0.18} />
                  <stop offset="100%" stopColor="var(--accent)" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid
                stroke="var(--line)"
                strokeDasharray="3 3"
                vertical={false}
              />
              <XAxis
                dataKey="label"
                tickFormatter={(v) => formatDateLabel(String(v), false)}
                tick={{ fill: "var(--ink-muted)", fontSize: 12 }}
                axisLine={{ stroke: "var(--line)" }}
                tickLine={false}
                tickMargin={8}
                minTickGap={32}
              />
              <YAxis
                tickFormatter={(v) => formatAxisTick(Number(v))}
                tick={{ fill: "var(--ink-muted)", fontSize: 12 }}
                axisLine={false}
                tickLine={false}
                tickMargin={6}
                width={52}
              />
              <ReferenceLine
                y={average}
                stroke="var(--ink-muted)"
                strokeDasharray="4 4"
                strokeOpacity={0.65}
              />
              <Tooltip
                cursor={{ stroke: "var(--accent)", strokeWidth: 1, strokeOpacity: 0.35 }}
                content={
                  <CustomTooltip
                    metricLabel={metricLabel}
                    hasDecimals={hasDecimals}
                    isLine
                    total={total}
                    average={average}
                  />
                }
              />
              <Area
                type="monotone"
                dataKey="value"
                stroke="var(--accent)"
                strokeWidth={2}
                fill={`url(#${gradientId})`}
                dot={false}
                activeDot={{
                  r: 4.5,
                  fill: "var(--accent)",
                  stroke: "var(--surface)",
                  strokeWidth: 2,
                }}
                isAnimationActive={false}
              />
            </AreaChart>
          ) : isHorizontal ? (
            <BarChart
              data={chart.data}
              layout="vertical"
              margin={{ top: 2, right: 64, bottom: 2, left: 4 }}
              barCategoryGap="24%"
            >
              <CartesianGrid
                stroke="var(--line)"
                strokeDasharray="3 3"
                horizontal={false}
              />
              <XAxis
                type="number"
                tickFormatter={(v) => formatAxisTick(Number(v))}
                tick={{ fill: "var(--ink-muted)", fontSize: 12 }}
                axisLine={{ stroke: "var(--line)" }}
                tickLine={false}
                hide
              />
              <YAxis
                type="category"
                dataKey="label"
                tickFormatter={(v) => truncateText(String(v), 24)}
                tick={{ fill: "var(--ink)", fontSize: 12 }}
                axisLine={false}
                tickLine={false}
                width={yAxisWidth}
              />
              <Tooltip
                cursor={{ fill: "var(--accent-soft)" }}
                content={
                  <CustomTooltip
                    metricLabel={metricLabel}
                    hasDecimals={hasDecimals}
                    isLine={false}
                    total={total}
                    average={average}
                  />
                }
              />
              <Bar
                dataKey="value"
                fill="var(--accent)"
                radius={[0, 4, 4, 0]}
                isAnimationActive={false}
              >
                <LabelList
                  dataKey="value"
                  position="right"
                  offset={8}
                  formatter={(v) => formatValue(Number(v ?? 0), hasDecimals)}
                  style={{
                    fill: "var(--ink-muted)",
                    fontSize: 12,
                    fontVariantNumeric: "tabular-nums",
                  }}
                />
              </Bar>
            </BarChart>
          ) : (
            <BarChart
              data={chart.data}
              margin={{ top: 24, right: 16, bottom: 8, left: 4 }}
              barCategoryGap="28%"
            >
              <CartesianGrid
                stroke="var(--line)"
                strokeDasharray="3 3"
                vertical={false}
              />
              <XAxis
                dataKey="label"
                tickFormatter={(v) => truncateText(String(v), 20)}
                tick={{ fill: "var(--ink)", fontSize: 12 }}
                axisLine={{ stroke: "var(--line)" }}
                tickLine={false}
                tickMargin={8}
              />
              <YAxis
                tickFormatter={(v) => formatAxisTick(Number(v))}
                tick={{ fill: "var(--ink-muted)", fontSize: 12 }}
                axisLine={false}
                tickLine={false}
                width={52}
              />
              <Tooltip
                cursor={{ fill: "var(--accent-soft)" }}
                content={
                  <CustomTooltip
                    metricLabel={metricLabel}
                    hasDecimals={hasDecimals}
                    isLine={false}
                    total={total}
                    average={average}
                  />
                }
              />
              <Bar
                dataKey="value"
                fill="var(--accent)"
                radius={[4, 4, 0, 0]}
                maxBarSize={72}
                isAnimationActive={false}
              >
                <LabelList
                  dataKey="value"
                  position="top"
                  offset={6}
                  formatter={(v) => formatValue(Number(v ?? 0), hasDecimals)}
                  style={{
                    fill: "var(--ink-muted)",
                    fontSize: 12,
                    fontVariantNumeric: "tabular-nums",
                  }}
                />
              </Bar>
            </BarChart>
          )}
        </ResponsiveContainer>
      </div>
    </section>
  );
}
