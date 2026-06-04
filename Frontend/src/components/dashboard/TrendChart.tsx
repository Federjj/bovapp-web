import { useMemo } from "react";
import { motion } from "framer-motion";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceDot,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { TrendingDown, TrendingUp } from "lucide-react";
import type { TrendPoint } from "@/lib/types";
import { formatSoles, monthShortLabel } from "@/lib/format";

/** Estilo de tooltip reutilizable — coherente con el resto del rediseño. */
const TOOLTIP_STYLE: React.CSSProperties = {
  background: "var(--glass-bg-strong)",
  backdropFilter: "var(--glass-blur)",
  WebkitBackdropFilter: "var(--glass-blur)",
  border: "1px solid var(--glass-border)",
  borderRadius: 10,
  fontSize: 12,
  boxShadow: "var(--shadow-2)",
};

export default function TrendChart({ points }: { points: TrendPoint[] }) {
  const data = useMemo(
    () =>
      points.map((p) => ({
        label: `${monthShortLabel(p.year, p.month)} ${String(p.year).slice(2)}`,
        year: p.year,
        month: p.month,
        ingresos: Number(p.ganancia_bruta),
        gastos: Number(p.total_gastos),
        ganancia: Number(p.ganancia_liquida),
      })),
    [points]
  );

  const { bestIdx, worstIdx } = useMemo(() => {
    if (data.length === 0) return { bestIdx: -1, worstIdx: -1 };
    let bi = 0;
    let wi = 0;
    for (let i = 1; i < data.length; i++) {
      if (data[i].ganancia > data[bi].ganancia) bi = i;
      if (data[i].ganancia < data[wi].ganancia) wi = i;
    }
    return { bestIdx: bi, worstIdx: wi };
  }, [data]);

  const best = bestIdx >= 0 ? data[bestIdx] : null;
  const worst = worstIdx >= 0 ? data[worstIdx] : null;

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.32, ease: [0.2, 0.8, 0.2, 1] }}
      className="bg-surface rounded-[18px] border border-line shadow-1 p-5"
    >
      <div className="flex items-start justify-between mb-3 flex-wrap gap-2">
        <div>
          <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-0.5">
            Tendencia mensual
          </div>
          <div className="text-sm text-fg-2">
            Últimos {data.length} meses · ganancia líquida, ingresos y gastos
          </div>
        </div>

        <div className="flex gap-3">
          {best && best !== worst && (
            <Highlight
              label="Mejor mes"
              monthLabel={best.label}
              value={best.ganancia}
              tone="worked"
            />
          )}
          {worst && best !== worst && (
            <Highlight
              label="Peor mes"
              monthLabel={worst.label}
              value={worst.ganancia}
              tone="not-worked"
            />
          )}
        </div>
      </div>

      <div className="h-[320px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 12, right: 16, left: 4, bottom: 4 }}>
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
              cursor={{ stroke: "var(--line-2)", strokeWidth: 1, strokeDasharray: "3 3" }}
              formatter={((v: unknown, name: unknown) => [
                formatSoles(Number(v)),
                labelFor(String(name)),
              ]) as never}
            />
            <Legend
              wrapperStyle={{ fontSize: 12, paddingTop: 12 }}
              iconType="circle"
              formatter={(v) => <span className="text-fg-2">{labelFor(String(v))}</span>}
            />
            <Line
              type="monotone"
              dataKey="ingresos"
              stroke="var(--teal-400)"
              strokeWidth={2.5}
              dot={{ r: 3, fill: "var(--teal-400)", strokeWidth: 0 }}
              activeDot={{ r: 5, strokeWidth: 2, stroke: "var(--surface)" }}
              animationDuration={600}
              animationEasing="ease-out"
            />
            <Line
              type="monotone"
              dataKey="gastos"
              stroke="var(--not-worked)"
              strokeWidth={2}
              dot={{ r: 3, fill: "var(--not-worked)", strokeWidth: 0 }}
              activeDot={{ r: 5, strokeWidth: 2, stroke: "var(--surface)" }}
              strokeDasharray="4 4"
              animationDuration={600}
              animationBegin={80}
              animationEasing="ease-out"
            />
            <Line
              type="monotone"
              dataKey="ganancia"
              stroke="var(--ink)"
              strokeWidth={2.5}
              dot={{ r: 3, fill: "var(--ink)", strokeWidth: 0 }}
              activeDot={{ r: 5, strokeWidth: 2, stroke: "var(--surface)" }}
              animationDuration={600}
              animationBegin={160}
              animationEasing="ease-out"
            />
            {best && (
              <ReferenceDot
                x={best.label}
                y={best.ganancia}
                r={7}
                fill="var(--worked)"
                stroke="var(--surface)"
                strokeWidth={2}
              />
            )}
            {worst && best !== worst && (
              <ReferenceDot
                x={worst.label}
                y={worst.ganancia}
                r={7}
                fill="var(--not-worked)"
                stroke="var(--surface)"
                strokeWidth={2}
              />
            )}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </motion.div>
  );
}

function labelFor(key: string): string {
  if (key === "ingresos") return "Ingresos";
  if (key === "gastos") return "Gastos";
  if (key === "ganancia") return "Ganancia líquida";
  return key;
}

function Highlight({
  label,
  monthLabel,
  value,
  tone,
}: {
  label: string;
  monthLabel: string;
  value: number;
  tone: "worked" | "not-worked";
}) {
  const Icon = tone === "worked" ? TrendingUp : TrendingDown;
  const bg = tone === "worked" ? "bg-worked-bg" : "bg-not-worked-bg";
  const fg = tone === "worked" ? "text-worked-strong" : "text-not-worked-strong";
  const border = tone === "worked" ? "border-worked/20" : "border-not-worked/20";
  return (
    <div
      className={`flex items-center gap-2 px-3 py-1.5 rounded-[10px] border ${bg} ${border}`}
    >
      <Icon size={14} className={fg} />
      <div className="flex flex-col">
        <span className={`text-[10px] font-bold uppercase tracking-[0.04em] ${fg}`}>
          {label}
        </span>
        <span className="text-xs font-semibold text-fg-1">
          {monthLabel} ·{" "}
          <span className="font-mono tabular">{formatSoles(value)}</span>
        </span>
      </div>
    </div>
  );
}
