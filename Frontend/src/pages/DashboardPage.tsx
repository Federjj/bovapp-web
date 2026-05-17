import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Bus as BusIcon,
  ChevronLeft,
  ChevronRight,
  TrendingDown,
  TrendingUp,
  Wallet,
} from "lucide-react";
import { api } from "@/lib/api";
import type { DashboardBus, DashboardTotals } from "@/lib/types";
import { formatSoles, monthLabel } from "@/lib/format";
import TopBar from "@/components/TopBar";
import { Amount, Card, IconButton } from "@/components/ui";

const TODAY = new Date();

export default function DashboardPage() {
  const [year, setYear] = useState(TODAY.getFullYear());
  const [month, setMonth] = useState(TODAY.getMonth() + 1);

  const query = useQuery({
    queryKey: ["dashboard", year, month],
    queryFn: () => api.getDashboard(year, month),
  });

  const goPrev = () => {
    if (month === 1) {
      setYear((y) => y - 1);
      setMonth(12);
    } else {
      setMonth((m) => m - 1);
    }
  };
  const goNext = () => {
    if (month === 12) {
      setYear((y) => y + 1);
      setMonth(1);
    } else {
      setMonth((m) => m + 1);
    }
  };

  return (
    <>
      <TopBar
        eyebrow={monthLabel(year, month)}
        title="Resumen"
        action={
          <div className="flex items-center gap-2">
            <IconButton icon={<ChevronLeft size={18} />} onClick={goPrev} ariaLabel="Mes anterior" />
            <span className="font-bold text-lg min-w-[160px] text-center">
              {monthLabel(year, month)}
            </span>
            <IconButton icon={<ChevronRight size={18} />} onClick={goNext} ariaLabel="Mes siguiente" />
          </div>
        }
      />

      <div className="flex-1 p-7 overflow-auto flex flex-col gap-5">
        {query.isLoading && <Card>Cargando…</Card>}
        {query.isError && <Card>Error cargando el resumen.</Card>}
        {query.data && (
          <>
            <TotalsHero totals={query.data.totals} />
            <BusesGrid buses={query.data.buses} totals={query.data.totals} />
          </>
        )}
      </div>
    </>
  );
}

function TotalsHero({ totals }: { totals: DashboardTotals }) {
  const ganancia = Number(totals.ganancia_neta);
  const positive = ganancia >= 0;

  return (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
      <Card>
        <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-2">
          Ingresos del mes
        </div>
        <Amount value={totals.ingresos} size="xl" color="var(--worked-strong)" />
        <div className="text-xs text-fg-3 mt-2">
          {totals.dias_trabajados} días trabajados en total
        </div>
      </Card>

      <Card>
        <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-2">
          Gastos del mes
        </div>
        <Amount value={totals.total_gastos} size="xl" color="var(--not-worked-strong)" />
        <div className="text-xs text-fg-3 mt-2">
          {formatSoles(totals.gastos_por_bus)} por bus ·{" "}
          {formatSoles(totals.gastos_generales)} generales
        </div>
      </Card>

      <Card>
        <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-2">
          Ganancia neta
        </div>
        <div className="flex items-baseline gap-2">
          <Amount
            value={totals.ganancia_neta}
            size="xl"
            color={positive ? "var(--ink)" : "var(--not-worked-strong)"}
          />
          {positive ? (
            <TrendingUp size={20} className="text-worked-strong" />
          ) : (
            <TrendingDown size={20} className="text-not-worked-strong" />
          )}
        </div>
        <div className="text-xs text-fg-3 mt-2">
          Ingresos − Gastos
        </div>
      </Card>
    </div>
  );
}

function BusesGrid({
  buses,
  totals,
}: {
  buses: DashboardBus[];
  totals: DashboardTotals;
}) {
  if (buses.length === 0) {
    return <Card>No hay buses cargados.</Card>;
  }

  // Para barras: % del ingreso de cada bus sobre el total
  const totalIngresos = Number(totals.ingresos) || 1;

  return (
    <Card padding="p-0">
      <div className="px-5 py-4 border-b border-line flex items-center gap-2">
        <Wallet size={18} className="text-brand" />
        <span className="font-bold text-base">Detalle por bus</span>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 divide-y md:divide-y-0 md:divide-x divide-line">
        {buses.map((bus) => {
          const ganancia = Number(bus.ganancia_neta);
          const positive = ganancia >= 0;
          const pct = (Number(bus.ingresos) / totalIngresos) * 100;
          return (
            <div key={bus.bus_id} className="p-5 flex flex-col gap-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <BusIcon size={18} className="text-brand" />
                  <span className="font-mono font-bold text-lg lowercase text-ink">
                    {bus.alias}
                  </span>
                </div>
                <span className="text-xs font-mono text-fg-3">{bus.placa}</span>
              </div>

              <div>
                <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.04em] mb-1">
                  Ingresos
                </div>
                <Amount value={bus.ingresos} size="lg" color="var(--worked-strong)" />
                <div className="h-1.5 bg-bg rounded-full mt-2 overflow-hidden">
                  <div
                    className="h-full bg-worked rounded-full"
                    style={{ width: `${Math.min(100, pct)}%` }}
                  />
                </div>
                <div className="text-[11px] text-fg-3 mt-1">
                  {pct.toFixed(0)}% del total · {bus.dias_trabajados} días trabajados
                </div>
              </div>

              <div className="flex items-baseline justify-between">
                <div>
                  <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.04em]">
                    Gastos
                  </div>
                  <Amount value={bus.total_gastos} size="md" color="var(--not-worked-strong)" />
                </div>
                <div className="text-right">
                  <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.04em]">
                    Ganancia
                  </div>
                  <Amount
                    value={bus.ganancia_neta}
                    size="md"
                    color={positive ? "var(--ink)" : "var(--not-worked-strong)"}
                  />
                </div>
              </div>

              <div className="flex gap-3 text-[11px] text-fg-3 pt-2 border-t border-line">
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-worked" />
                  {bus.dias_trabajados}
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-not-worked" />
                  {bus.dias_no_trabajados}
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-no-record" />
                  {bus.dias_sin_registro}
                </span>
              </div>
            </div>
          );
        })}
      </div>
    </Card>
  );
}
