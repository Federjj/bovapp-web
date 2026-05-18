import { useMemo } from "react";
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
    <div className="bg-surface rounded-[16px] border border-line shadow-1 p-5">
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
            <CartesianGrid stroke="var(--line)" strokeDasharray="3 3" vertical={false} />
            <XAxis
              dataKey="label"
              tick={{ fill: "var(--fg-3)", fontSize: 11 }}
              axisLine={{ stroke: "var(--line)" }}
              tickLine={false}
            />
            <YAxis
              tick={{ fill: "var(--fg-3)", fontSize: 11 }}
              axisLine={false}
              tickLine={false}
              tickFormatter={(v) => (v >= 1000 ? `${Math.round(v / 1000)}k` : String(v))}
              width={48}
            />
            <Tooltip
              contentStyle={{
                background: "var(--surface)",
                border: "1px solid var(--line)",
                borderRadius: 8,
                fontSize: 12,
                fontFamily: "Manrope",
                boxShadow: "var(--shadow-2)",
              }}
              labelStyle={{ fontWeight: 700, color: "var(--ink)" }}
              formatter={((v: unknown, name: unknown) => [
                formatSoles(Number(v)),
                labelFor(String(name)),
              ]) as never}
            />
            <Legend
              wrapperStyle={{ fontSize: 12, paddingTop: 8 }}
              iconType="circle"
              formatter={(v) => <span className="text-fg-2">{labelFor(String(v))}</span>}
            />
            <Line
              type="monotone"
              dataKey="ingresos"
              stroke="var(--teal-400)"
              strokeWidth={2.5}
              dot={{ r: 3, fill: "var(--teal-400)" }}
              activeDot={{ r: 5 }}
            />
            <Line
              type="monotone"
              dataKey="gastos"
              stroke="var(--not-worked)"
              strokeWidth={2}
              dot={{ r: 3, fill: "var(--not-worked)" }}
              activeDot={{ r: 5 }}
              strokeDasharray="4 4"
            />
            <Line
              type="monotone"
              dataKey="ganancia"
              stroke="var(--ink)"
              strokeWidth={2.5}
              dot={{ r: 3, fill: "var(--ink)" }}
              activeDot={{ r: 5 }}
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
    </div>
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
  return (
    <div className={`flex items-center gap-2 px-3 py-1.5 rounded-md ${bg}`}>
      <Icon size={14} className={fg} />
      <div className="flex flex-col">
        <span className={`text-[10px] font-bold uppercase tracking-[0.04em] ${fg}`}>
          {label}
        </span>
        <span className="text-xs font-semibold text-fg-1">
          {monthLabel} · <span className="font-mono">{formatSoles(value)}</span>
        </span>
      </div>
    </div>
  );
}
