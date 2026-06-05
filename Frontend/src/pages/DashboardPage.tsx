import { useMemo, useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { CalendarCheck, TrendingDown, TrendingUp, Wallet } from "lucide-react";
import { api } from "@/lib/api";
import type { ExpenseCategory } from "@/lib/types";
import { presetRange, previousPeriod } from "@/lib/format";
import TopBar from "@/components/TopBar";
import FilterBar, { type FilterState } from "@/components/dashboard/FilterBar";
import KpiCard from "@/components/dashboard/KpiCard";
import BusRanking from "@/components/dashboard/BusRanking";
import ExpensesBreakdown from "@/components/dashboard/ExpensesBreakdown";
import ExpensesDrillDownModal from "@/components/dashboard/ExpensesDrillDownModal";
import TrendChart from "@/components/dashboard/TrendChart";
import BudgetProjection from "@/components/dashboard/BudgetProjection";
import CajaChicaWidget from "@/components/dashboard/CajaChicaWidget";
import YearOverYearChart from "@/components/dashboard/YearOverYearChart";
import AiInsightsSection from "@/components/dashboard/AiInsightsSection";

export default function DashboardPage() {
  const [filter, setFilter] = useState<FilterState>(() => ({
    range: presetRange("this_month"),
    busIds: [],
  }));
  const [projectionMonthsAhead, setProjectionMonthsAhead] = useState(3);
  const [cajaChicaMonths, setCajaChicaMonths] = useState(3);
  // Drill-down de "Gastos por categoría" (Fase 11). Si NO es null, mostramos
  // el modal. Si las categorías son undefined → todas pre-seleccionadas.
  // Si trae una/varias → ésas pre-seleccionadas.
  const [drillDown, setDrillDown] = useState<{
    categorias?: ExpenseCategory[];
  } | null>(null);

  // `placeholderData: keepPreviousData` evita el "flash" de desaparecer/reaparecer
  // cuando el usuario cambia un filtro o un toggle (ej. los botones de meses en
  // CajaChicaWidget o BudgetProjection). Mantiene visible la data anterior
  // mientras la nueva está en vuelo, así no hay layout shift.
  const summaryQuery = useQuery({
    queryKey: ["dashboard", "summary", filter.range.desde, filter.range.hasta, filter.busIds],
    queryFn: () =>
      api.getDashboard(
        filter.range.desde,
        filter.range.hasta,
        filter.busIds.length > 0 ? filter.busIds : null
      ),
    placeholderData: keepPreviousData,
  });

  const prevRange = useMemo(
    () => previousPeriod(filter.range.desde, filter.range.hasta),
    [filter.range.desde, filter.range.hasta]
  );
  const prevQuery = useQuery({
    queryKey: ["dashboard", "summary-prev", prevRange.desde, prevRange.hasta, filter.busIds],
    queryFn: () =>
      api.getDashboard(
        prevRange.desde,
        prevRange.hasta,
        filter.busIds.length > 0 ? filter.busIds : null
      ),
    placeholderData: keepPreviousData,
  });

  const trendQuery = useQuery({
    queryKey: ["dashboard", "trend", 12, filter.busIds],
    queryFn: () =>
      api.getDashboardTrend(12, filter.busIds.length > 0 ? filter.busIds : null),
    placeholderData: keepPreviousData,
  });

  const projectionQuery = useQuery({
    queryKey: ["dashboard", "projection", projectionMonthsAhead, filter.busIds],
    queryFn: () =>
      api.getDashboardProjection(
        projectionMonthsAhead,
        6,
        filter.busIds.length > 0 ? filter.busIds : null
      ),
    placeholderData: keepPreviousData,
  });

  const cajaChicaQuery = useQuery({
    queryKey: ["dashboard", "caja-chica", cajaChicaMonths, filter.busIds],
    queryFn: () =>
      api.getCajaChica(
        cajaChicaMonths,
        6,
        filter.busIds.length > 0 ? filter.busIds : null
      ),
    placeholderData: keepPreviousData,
  });

  const yoyQuery = useQuery({
    queryKey: ["dashboard", "yoy", filter.busIds],
    queryFn: () =>
      api.getYearOverYear(null, filter.busIds.length > 0 ? filter.busIds : null),
    placeholderData: keepPreviousData,
  });

  const summary = summaryQuery.data;
  const prev = prevQuery.data;
  const trend = trendQuery.data;

  const deltaPct = (curr: number, prevVal: number): number | null => {
    if (prevVal === 0) return curr === 0 ? 0 : null;
    return ((curr - prevVal) / Math.abs(prevVal)) * 100;
  };

  const ingresosNow = summary ? Number(summary.totals.ganancia_bruta) : 0;
  const gastosNow = summary ? Number(summary.totals.total_gastos) : 0;
  const liquidaNow = summary ? Number(summary.totals.ganancia_liquida) : 0;
  const diasNow = summary?.totals.dias_trabajados ?? 0;

  const ingresosPrev = prev ? Number(prev.totals.ganancia_bruta) : 0;
  const gastosPrev = prev ? Number(prev.totals.total_gastos) : 0;
  const liquidaPrev = prev ? Number(prev.totals.ganancia_liquida) : 0;
  const diasPrev = prev?.totals.dias_trabajados ?? 0;

  // Sparklines de los últimos 12 meses (a partir del trend)
  const sparks = useMemo(() => {
    if (!trend) return null;
    return {
      ingresos: trend.points.map((p) => ({ value: Number(p.ganancia_bruta) })),
      gastos: trend.points.map((p) => ({ value: Number(p.total_gastos) })),
      liquida: trend.points.map((p) => ({ value: Number(p.ganancia_liquida) })),
      dias: trend.points.map((p) => ({ value: p.dias_trabajados })),
    };
  }, [trend]);

  const loading = summaryQuery.isLoading || trendQuery.isLoading;
  const error = summaryQuery.error ?? trendQuery.error;

  return (
    <>
      <TopBar
        title="Resumen"
        eyebrow="Dashboard"
      />

      {/* Responsive padding (Fase 13.4.F): en mobile reducimos p-4 para no
          comerse el 15-20% del width en márgenes. Tablet p-5, desktop p-7. */}
      <div className="flex-1 p-4 sm:p-5 lg:p-7 overflow-auto flex flex-col gap-4 sm:gap-5">
        <FilterBar state={filter} onChange={setFilter} />

        {error && (
          <div className="bg-not-worked-bg border border-not-worked text-not-worked-strong rounded-md p-4 text-sm">
            Error cargando el dashboard: {error.message}
          </div>
        )}

        {/* KPIs — 1col móvil / 2col tablet / 4col desktop */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-5">
          <KpiCard
            label="Ganancia bruta"
            value={ingresosNow}
            deltaPct={prev ? deltaPct(ingresosNow, ingresosPrev) : null}
            spark={sparks?.ingresos}
            accent="brand"
            icon={<TrendingUp size={16} />}
            index={0}
            hint="ingresos totales"
          />
          <KpiCard
            label="Gastos"
            value={gastosNow}
            deltaPct={prev ? -deltaPct(gastosNow, gastosPrev)! || 0 : null}
            spark={sparks?.gastos}
            accent="not-worked"
            icon={<TrendingDown size={16} />}
            index={1}
            hint={summary ? `${summary.expenses_by_category.length} categorías` : undefined}
          />
          <KpiCard
            label="Ganancia líquida"
            value={liquidaNow}
            deltaPct={prev ? deltaPct(liquidaNow, liquidaPrev) : null}
            spark={sparks?.liquida}
            accent={liquidaNow >= 0 ? "worked" : "not-worked"}
            icon={<Wallet size={16} />}
            index={2}
            hint="bruta − gastos"
          />
          <KpiCard
            label="Días trabajados"
            value={diasNow}
            prefix={null}
            deltaPct={prev ? deltaPct(diasNow, diasPrev) : null}
            spark={sparks?.dias}
            accent="ink"
            icon={<CalendarCheck size={16} />}
            index={3}
            hint={summary ? `${summary.totals.dias_no_trabajados} no trabajados` : undefined}
          />
        </div>

        {loading && !summary && (
          <div className="bg-surface rounded-[16px] border border-line p-8 text-center text-fg-3">
            Cargando…
          </div>
        )}

        {/* Rendimiento por bus */}
        {summary && (
          <BusRanking buses={summary.buses} ranking={summary.ranking} />
        )}

        {/* Gastos por categoría — clickeable abre drill-down filtrable */}
        {summary && (
          <ExpensesBreakdown
            breakdown={summary.expenses_by_category}
            onDrillDown={(categorias) => setDrillDown({ categorias })}
          />
        )}

        {/* Tendencia mensual */}
        {trend && <TrendChart points={trend.points} />}

        {/* Proyección + Caja Chica (Iter 2) */}
        {trend && projectionQuery.data && (
          <BudgetProjection
            trend={trend.points}
            projection={projectionQuery.data}
            monthsAhead={projectionMonthsAhead}
            onChangeMonthsAhead={setProjectionMonthsAhead}
          />
        )}

        {cajaChicaQuery.data && (
          <CajaChicaWidget
            data={cajaChicaQuery.data}
            monthsToCover={cajaChicaMonths}
            onChangeMonthsToCover={setCajaChicaMonths}
          />
        )}

        {yoyQuery.data && yoyQuery.data.points.length > 0 && (
          <YearOverYearChart data={yoyQuery.data} />
        )}

        {/* Insights con IA (Fase 12) */}
        <AiInsightsSection
          desde={filter.range.desde}
          hasta={filter.range.hasta}
        />
      </div>

      {/* Drill-down de "Gastos por categoría" — Fase 11. */}
      {drillDown && (
        <ExpensesDrillDownModal
          initialDesde={filter.range.desde}
          initialHasta={filter.range.hasta}
          initialBusIds={filter.busIds}
          initialCategorias={drillDown.categorias ?? null}
          onClose={() => setDrillDown(null)}
        />
      )}
    </>
  );
}
