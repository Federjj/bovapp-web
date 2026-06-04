import { useMemo, useState } from "react";
import { motion } from "framer-motion";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ArrowDown, ArrowUp, GitCompareArrows } from "lucide-react";
import type { DashboardYearOverYear } from "@/lib/types";
import { formatSoles, monthShortLabel } from "@/lib/format";

type Metric = "ganancia_liquida" | "ganancia_bruta" | "total_gastos";

const METRIC_LABELS: Record<Metric, string> = {
  ganancia_liquida: "Ganancia líquida",
  ganancia_bruta: "Ingresos",
  total_gastos: "Gastos",
};

/** Pill consistente con FilterBar. */
function pillClass(active: boolean): string {
  return [
    "px-2.5 py-1 rounded-pill text-xs font-bold transition-all duration-150 pressable",
    active
      ? "bg-brand text-white shadow-glow-brand"
      : "bg-bg-deep text-fg-2 border border-line-2 hover:text-fg-1 hover:bg-surface-2",
  ].join(" ");
}

/** Estilo de tooltip glass-strong — coherente con TrendChart. */
const TOOLTIP_STYLE: React.CSSProperties = {
  background: "var(--glass-bg-strong)",
  backdropFilter: "var(--glass-blur)",
  WebkitBackdropFilter: "var(--glass-blur)",
  border: "1px solid var(--glass-border)",
  borderRadius: 10,
  fontSize: 12,
  boxShadow: "var(--shadow-2)",
};

export default function YearOverYearChart({ data }: { data: DashboardYearOverYear }) {
  const [metric, setMetric] = useState<Metric>("ganancia_liquida");

  const chartData = useMemo(
    () =>
      data.points.map((p) => ({
        label: monthShortLabel(2000, p.month),
        current: Number(p[`current_${metric}` as const]),
        previous: Number(p[`previous_${metric}` as const]),
      })),
    [data.points, metric]
  );

  const totals = useMemo(() => {
    const cur = chartData.reduce((acc, p) => acc + p.current, 0);
    const prev = chartData.reduce((acc, p) => acc + p.previous, 0);
    const delta = prev === 0 ? null : ((cur - prev) / Math.abs(prev)) * 100;
    return { cur, prev, delta };
  }, [chartData]);

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.32, ease: [0.2, 0.8, 0.2, 1] }}
      className="bg-surface rounded-[18px] border border-line shadow-1 p-5"
    >
      <div className="flex items-start justify-between mb-3 flex-wrap gap-3">
        <div>
          <div className="flex items-center gap-2 text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-0.5">
            <GitCompareArrows size={12} className="text-brand" />
            {data.current_year} vs {data.previous_year}
          </div>
          <div className="text-sm text-fg-2">
            Comparativa mes a mes — total año:{" "}
            <strong className="font-mono text-fg-1">{formatSoles(totals.cur)}</strong>{" "}
            vs <strong className="font-mono text-fg-3">{formatSoles(totals.prev)}</strong>
            {totals.delta !== null && (
              <DeltaPill pct={totals.delta} positiveBetter={metric !== "total_gastos"} />
            )}
          </div>
        </div>
        <div className="flex items-center gap-1.5">
          {(Object.keys(METRIC_LABELS) as Metric[]).map((m) => (
            <button
              key={m}
              onClick={() => setMetric(m)}
              className={pillClass(metric === m)}
            >
              {METRIC_LABELS[m]}
            </button>
          ))}
        </div>
      </div>

      <div className="h-[260px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={chartData}
            margin={{ top: 8, right: 16, left: 4, bottom: 4 }}
            barGap={4}
          >
            <CartesianGrid
              stroke="var(--line)"
              strokeDasharray="2 4"
              strokeOpacity={0.6}
              vertical={false}
            />
            <XAxis
              dataKey="label"
              tick={{ fill: "var(--fg-3)", fontSize: 11 }}
              axisLine={{ stroke: "var(--line-2)" }}
              tickLine={false}
              dy={4}
            />
            <YAxis
              tick={{ fill: "var(--fg-3)", fontSize: 11 }}
              axisLine={false}
              tickLine={false}
              tickFormatter={(v) => (v >= 1000 ? `${Math.round(v / 1000)}k` : String(v))}
              width={48}
            />
            <Tooltip
              contentStyle={TOOLTIP_STYLE}
              labelStyle={{ fontWeight: 700, color: "var(--ink)" }}
              cursor={{ fill: "var(--bg-deep)", opacity: 0.5 }}
              formatter={((v: unknown, name: unknown) => [
                formatSoles(Number(v)),
                name === "current"
                  ? String(data.current_year)
                  : String(data.previous_year),
              ]) as never}
            />
            <Legend
              wrapperStyle={{ fontSize: 12, paddingTop: 12 }}
              iconType="circle"
              formatter={(v) => (
                <span className="text-fg-2">
                  {v === "current" ? data.current_year : data.previous_year}
                </span>
              )}
            />
            <Bar
              dataKey="previous"
              fill="var(--line-2)"
              radius={[6, 6, 0, 0]}
              maxBarSize={28}
              animationDuration={520}
              animationEasing="ease-out"
            />
            <Bar
              dataKey="current"
              fill="var(--teal-400)"
              radius={[6, 6, 0, 0]}
              maxBarSize={28}
              animationDuration={520}
              animationBegin={80}
              animationEasing="ease-out"
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </motion.div>
  );
}

function DeltaPill({
  pct,
  positiveBetter,
}: {
  pct: number;
  positiveBetter: boolean;
}) {
  const positive = pct > 0;
  const good = positive === positiveBetter;
  const Icon = positive ? ArrowUp : ArrowDown;
  const cls = good
    ? "bg-worked-bg text-worked-strong"
    : "bg-not-worked-bg text-not-worked-strong";
  return (
    <span
      className={`inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded-pill text-[10px] font-bold ml-2 ${cls}`}
    >
      <Icon size={10} strokeWidth={3} />
      {positive ? "+" : ""}
      {pct.toFixed(1)}%
    </span>
  );
}
