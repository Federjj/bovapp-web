import { useMemo } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  Area,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  ReferenceLine,
  CartesianGrid,
} from "recharts";
import { TrendingUp, Sparkles } from "lucide-react";
import type { DashboardProjection, TrendPoint } from "@/lib/types";
import { formatSoles, monthShortLabel } from "@/lib/format";
import { Amount } from "@/components/ui";

const MONTHS_OPTIONS = [1, 3, 6];

/** Pill consistente con el resto del dashboard. */
function pillClass(active: boolean): string {
  return [
    "px-2.5 py-1 rounded-pill text-xs font-bold transition-all duration-150 pressable",
    active
      ? "bg-brand text-white shadow-glow-brand"
      : "bg-bg-deep text-fg-2 border border-line-2 hover:text-fg-1 hover:bg-surface-2",
  ].join(" ");
}

/** Tooltip glass-strong — coherente con otros charts. */
const TOOLTIP_STYLE: React.CSSProperties = {
  background: "var(--glass-bg-strong)",
  backdropFilter: "var(--glass-blur)",
  WebkitBackdropFilter: "var(--glass-blur)",
  border: "1px solid var(--glass-border)",
  borderRadius: 10,
  fontSize: 12,
  boxShadow: "var(--shadow-2)",
};

export default function BudgetProjection({
  trend,
  projection,
  monthsAhead,
  onChangeMonthsAhead,
}: {
  trend: TrendPoint[];
  projection: DashboardProjection;
  monthsAhead: number;
  onChangeMonthsAhead: (n: number) => void;
}) {
  const { data, splitLabel } = useMemo(() => {
    // Histórico (últimos meses ya cerrados) + proyección (mes actual en adelante)
    const histPoints = trend.map((p) => ({
      label: `${monthShortLabel(p.year, p.month)} ${String(p.year).slice(2)}`,
      hist_liquida: Number(p.ganancia_liquida),
      hist_ingresos: Number(p.ganancia_bruta),
      proj_liquida: null as number | null,
      proj_ingresos: null as number | null,
      isFuture: false,
    }));

    // Encontrar el primer punto del projection (= mes actual)
    const firstProj = projection.points[0];
    const projLabel = firstProj
      ? `${monthShortLabel(firstProj.year, firstProj.month)} ${String(firstProj.year).slice(2)}`
      : "";

    const projPoints = projection.points.map((p) => ({
      label: `${monthShortLabel(p.year, p.month)} ${String(p.year).slice(2)}`,
      hist_liquida: null as number | null,
      hist_ingresos: null as number | null,
      proj_liquida: Number(p.ganancia_liquida_estimada),
      proj_ingresos: Number(p.ganancia_bruta_estimada),
      isFuture: true,
    }));

    // Si el último histórico coincide con el primer proyectado, dedup (el actual ya está en proyección)
    const histFiltered = histPoints.filter((h) => h.label !== projLabel);

    // Punto de conexión: agregar el último histórico también como "proyectado" para que la línea no se corte
    const last = histFiltered[histFiltered.length - 1];
    if (last && projPoints.length > 0) {
      last.proj_liquida = last.hist_liquida;
      last.proj_ingresos = last.hist_ingresos;
    }

    return { data: [...histFiltered, ...projPoints], splitLabel: projLabel };
  }, [trend, projection]);

  const nextMonth = projection.points[0];
  const nextMonthLabel = nextMonth
    ? new Date(nextMonth.year, nextMonth.month - 1, 1).toLocaleDateString("es-PE", {
        month: "long",
        year: "numeric",
      })
    : "";

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.32, ease: [0.2, 0.8, 0.2, 1] }}
      className="bg-surface rounded-[18px] border border-line shadow-1 p-5"
    >
      <div className="flex items-start justify-between mb-4 flex-wrap gap-3">
        <div>
          <div className="flex items-center gap-2 text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-0.5">
            <Sparkles size={12} className="text-brand" />
            Proyección de ingresos y ganancia
          </div>
          <div className="text-sm text-fg-2">
            Basada en el promedio de los últimos {projection.lookback_months} meses
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          <span className="text-[11px] text-fg-3 font-semibold mr-1 uppercase tracking-[0.06em]">
            Proyectar
          </span>
          {MONTHS_OPTIONS.map((n) => (
            <button
              key={n}
              onClick={() => onChangeMonthsAhead(n)}
              className={pillClass(monthsAhead === n)}
            >
              {n === 1 ? "1 mes" : `${n} meses`}
            </button>
          ))}
        </div>
      </div>

      {/* Cards de resumen del próximo mes. AnimatePresence key=monthsAhead
          dispara fade-out/in al cambiar de pill, en lugar de un "snap" raro. */}
      <AnimatePresence mode="wait" initial={false}>
        <motion.div
          key={monthsAhead}
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -6 }}
          transition={{ duration: 0.22, ease: [0.2, 0.8, 0.2, 1] }}
          className="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-4"
        >
          <ProjectionStat
            eyebrow={`Esperado · ${nextMonthLabel}`}
            label="Ingresos estimados"
            value={projection.avg_ganancia_bruta}
            tone="brand"
          />
          <ProjectionStat
            eyebrow="Estimado"
            label="Gastos estimados"
            value={projection.avg_total_gastos}
            tone="not-worked"
          />
          <ProjectionStat
            eyebrow="Resultado"
            label="Ganancia líquida"
            value={projection.avg_ganancia_liquida}
            tone={
              Number(projection.avg_ganancia_liquida) >= 0 ? "worked" : "not-worked"
            }
            rightIcon={
              Number(projection.avg_ganancia_liquida) >= 0 ? (
                <TrendingUp size={14} className="text-worked-strong" />
              ) : undefined
            }
          />
        </motion.div>
      </AnimatePresence>

      <div className="h-[280px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={{ top: 4, right: 16, left: 4, bottom: 4 }}>
            <defs>
              <linearGradient id="projAreaIngresos" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="var(--teal-400)" stopOpacity={0.18} />
                <stop offset="100%" stopColor="var(--teal-400)" stopOpacity={0} />
              </linearGradient>
            </defs>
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
              formatter={((v: unknown, name: unknown) => {
                if (v === null || v === undefined) return [null, null] as never;
                const key = String(name);
                const label =
                  key === "hist_liquida"
                    ? "Ganancia (real)"
                    : key === "proj_liquida"
                      ? "Ganancia (proy.)"
                      : key === "hist_ingresos"
                        ? "Ingresos (real)"
                        : "Ingresos (proy.)";
                return [formatSoles(Number(v)), label];
              }) as never}
            />
            <ReferenceLine
              x={splitLabel}
              stroke="var(--brand)"
              strokeDasharray="3 3"
              strokeOpacity={0.6}
              label={{
                value: "Hoy",
                position: "top",
                fill: "var(--brand)",
                fontSize: 11,
                fontWeight: 700,
              }}
            />
            <Area
              type="monotone"
              dataKey="hist_ingresos"
              stroke="var(--teal-400)"
              fill="url(#projAreaIngresos)"
              strokeWidth={2}
              connectNulls={false}
              animationDuration={600}
              animationEasing="ease-out"
            />
            <Line
              type="monotone"
              dataKey="proj_ingresos"
              stroke="var(--teal-400)"
              strokeWidth={2}
              strokeDasharray="6 4"
              dot={{ r: 3, fill: "var(--teal-400)", strokeWidth: 0 }}
              activeDot={{ r: 5, strokeWidth: 2, stroke: "var(--surface)" }}
              connectNulls={false}
              animationDuration={600}
              animationBegin={80}
              animationEasing="ease-out"
            />
            <Line
              type="monotone"
              dataKey="hist_liquida"
              stroke="var(--ink)"
              strokeWidth={2.5}
              dot={{ r: 3, fill: "var(--ink)", strokeWidth: 0 }}
              activeDot={{ r: 5, strokeWidth: 2, stroke: "var(--surface)" }}
              connectNulls={false}
              animationDuration={600}
              animationBegin={160}
              animationEasing="ease-out"
            />
            <Line
              type="monotone"
              dataKey="proj_liquida"
              stroke="var(--ink)"
              strokeWidth={2}
              strokeDasharray="6 4"
              dot={{ r: 3, fill: "var(--ink)", strokeWidth: 0 }}
              activeDot={{ r: 5, strokeWidth: 2, stroke: "var(--surface)" }}
              connectNulls={false}
              animationDuration={600}
              animationBegin={240}
              animationEasing="ease-out"
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      <div className="text-[11px] text-fg-3 mt-2 flex flex-wrap gap-x-4 gap-y-1 justify-center">
        <span className="inline-flex items-center gap-1.5">
          <span className="w-4 h-0.5 bg-brand" />
          Ingresos (histórico)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-4 h-0.5 bg-brand opacity-60" style={{ borderTop: "1px dashed var(--teal-400)" }} />
          Ingresos (proyectado)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-4 h-0.5 bg-ink" />
          Ganancia líquida
        </span>
      </div>
    </motion.div>
  );
}

/* ─────────── Stat card sub-componente (con presencia) ─────────── */

type StatTone = "brand" | "worked" | "not-worked";

const STAT_TONES: Record<
  StatTone,
  { bg: string; border: string; eyebrow: string; valueColor: string; decor: string }
> = {
  brand: {
    bg: "linear-gradient(135deg, rgb(20 82 94 / 0.06) 0%, rgb(20 82 94 / 0.02) 60%, transparent 100%)",
    border: "border-brand/20",
    eyebrow: "text-brand",
    valueColor: "var(--teal-500)",
    decor: "radial-gradient(circle at 92% 0%, rgb(20 82 94 / 0.08), transparent 55%)",
  },
  worked: {
    bg: "linear-gradient(135deg, rgb(47 143 102 / 0.07) 0%, rgb(47 143 102 / 0.02) 60%, transparent 100%)",
    border: "border-worked/20",
    eyebrow: "text-worked-strong",
    valueColor: "var(--worked-strong)",
    decor: "radial-gradient(circle at 92% 0%, rgb(47 143 102 / 0.08), transparent 55%)",
  },
  "not-worked": {
    bg: "linear-gradient(135deg, rgb(201 74 74 / 0.06) 0%, rgb(201 74 74 / 0.02) 60%, transparent 100%)",
    border: "border-not-worked/20",
    eyebrow: "text-not-worked-strong",
    valueColor: "var(--not-worked-strong)",
    decor: "radial-gradient(circle at 92% 0%, rgb(201 74 74 / 0.08), transparent 55%)",
  },
};

function ProjectionStat({
  eyebrow,
  label,
  value,
  tone,
  rightIcon,
}: {
  eyebrow: string;
  label: string;
  value: string | number;
  tone: StatTone;
  rightIcon?: React.ReactNode;
}) {
  const palette = STAT_TONES[tone];
  return (
    <div
      className={`relative rounded-[12px] border p-3 overflow-hidden ${palette.border}`}
      style={{ background: palette.bg }}
    >
      <div
        className="absolute inset-0 pointer-events-none"
        style={{ background: palette.decor }}
        aria-hidden
      />
      <div
        className={`text-[10px] font-bold uppercase tracking-[0.04em] mb-1 relative ${palette.eyebrow}`}
      >
        {eyebrow}
      </div>
      <div className="text-[11px] text-fg-3 mb-1 relative">{label}</div>
      <div className="flex items-center gap-1.5 relative">
        <Amount value={value} size="md" color={palette.valueColor} />
        {rightIcon}
      </div>
    </div>
  );
}
