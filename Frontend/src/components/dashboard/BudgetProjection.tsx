import { useMemo } from "react";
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
    <div className="bg-surface rounded-[16px] border border-line shadow-1 p-5">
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

        <div className="flex items-center gap-1">
          <span className="text-[11px] text-fg-3 font-semibold mr-1">Proyectar</span>
          {MONTHS_OPTIONS.map((n) => (
            <button
              key={n}
              onClick={() => onChangeMonthsAhead(n)}
              className={`px-2.5 py-1 rounded-pill text-xs font-bold transition-colors ${
                monthsAhead === n
                  ? "bg-ink text-white"
                  : "bg-bg text-fg-2 border border-line hover:bg-surface-2"
              }`}
            >
              {n === 1 ? "1 mes" : `${n} meses`}
            </button>
          ))}
        </div>
      </div>

      {/* Card resumen del próximo mes */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-4">
        <div className="bg-brand-50 border border-brand/20 rounded-md p-3">
          <div className="text-[10px] font-bold text-brand uppercase tracking-[0.04em] mb-1">
            Esperado · {nextMonthLabel}
          </div>
          <div className="text-[11px] text-fg-3 mb-1">Ingresos estimados</div>
          <Amount value={projection.avg_ganancia_bruta} size="md" color="var(--teal-500)" />
        </div>
        <div className="bg-not-worked-bg border border-not-worked/20 rounded-md p-3">
          <div className="text-[10px] font-bold text-not-worked-strong uppercase tracking-[0.04em] mb-1">
            Estimado
          </div>
          <div className="text-[11px] text-fg-3 mb-1">Gastos estimados</div>
          <Amount value={projection.avg_total_gastos} size="md" color="var(--not-worked-strong)" />
        </div>
        <div className="bg-worked-bg border border-worked/20 rounded-md p-3">
          <div className="text-[10px] font-bold text-worked-strong uppercase tracking-[0.04em] mb-1">
            Resultado
          </div>
          <div className="text-[11px] text-fg-3 mb-1">Ganancia líquida</div>
          <div className="flex items-center gap-1.5">
            <Amount
              value={projection.avg_ganancia_liquida}
              size="md"
              color={
                Number(projection.avg_ganancia_liquida) >= 0
                  ? "var(--worked-strong)"
                  : "var(--not-worked-strong)"
              }
            />
            <TrendingUp size={14} className="text-worked-strong" />
          </div>
        </div>
      </div>

      <div className="h-[280px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={{ top: 4, right: 16, left: 4, bottom: 4 }}>
            <defs>
              <linearGradient id="projAreaIngresos" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="var(--teal-400)" stopOpacity={0.18} />
                <stop offset="100%" stopColor="var(--teal-400)" stopOpacity={0} />
              </linearGradient>
            </defs>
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
              stroke="var(--fg-3)"
              strokeDasharray="3 3"
              label={{ value: "Hoy", position: "top", fill: "var(--fg-3)", fontSize: 11 }}
            />
            <Area
              type="monotone"
              dataKey="hist_ingresos"
              stroke="var(--teal-400)"
              fill="url(#projAreaIngresos)"
              strokeWidth={2}
              connectNulls={false}
            />
            <Line
              type="monotone"
              dataKey="proj_ingresos"
              stroke="var(--teal-400)"
              strokeWidth={2}
              strokeDasharray="6 4"
              dot={{ r: 3, fill: "var(--teal-400)" }}
              connectNulls={false}
            />
            <Line
              type="monotone"
              dataKey="hist_liquida"
              stroke="var(--ink)"
              strokeWidth={2.5}
              dot={{ r: 3, fill: "var(--ink)" }}
              connectNulls={false}
            />
            <Line
              type="monotone"
              dataKey="proj_liquida"
              stroke="var(--ink)"
              strokeWidth={2}
              strokeDasharray="6 4"
              dot={{ r: 3, fill: "var(--ink)" }}
              connectNulls={false}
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
    </div>
  );
}
