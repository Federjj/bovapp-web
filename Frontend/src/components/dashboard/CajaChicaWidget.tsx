import { PiggyBank, Shield } from "lucide-react";
import type { DashboardCajaChica } from "@/lib/types";
import { formatSoles } from "@/lib/format";
import { Amount } from "@/components/ui";

const MONTHS_OPTIONS = [1, 2, 3, 6, 12];

export default function CajaChicaWidget({
  data,
  monthsToCover,
  onChangeMonthsToCover,
}: {
  data: DashboardCajaChica;
  monthsToCover: number;
  onChangeMonthsToCover: (n: number) => void;
}) {
  const avg = Number(data.avg_monthly_expenses);
  const reserva = Number(data.recommended_reserve);

  return (
    <div className="bg-surface rounded-[16px] border border-line shadow-1 p-5">
      <div className="flex items-start justify-between mb-4 flex-wrap gap-3">
        <div>
          <div className="flex items-center gap-2 text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-0.5">
            <Shield size={12} className="text-brand" />
            Reserva de caja chica
          </div>
          <div className="text-sm text-fg-2">
            Cuánto deberías tener guardado para aguantar sin ingresos
          </div>
        </div>
      </div>

      <div className="flex items-center gap-2 mb-5">
        <span className="text-[11px] text-fg-3 font-semibold mr-1">Aguantar</span>
        {MONTHS_OPTIONS.map((n) => (
          <button
            key={n}
            onClick={() => onChangeMonthsToCover(n)}
            className={`px-3 py-1.5 rounded-pill text-xs font-bold transition-colors ${
              monthsToCover === n
                ? "bg-brand text-white"
                : "bg-bg text-fg-2 border border-line hover:bg-surface-2"
            }`}
          >
            {n === 1 ? "1 mes" : n === 12 ? "1 año" : `${n} meses`}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-[1fr_1px_1fr] gap-5 items-stretch">
        {/* Reserva sugerida (grande) */}
        <div className="flex flex-col justify-center items-start gap-2 p-4 bg-brand-50 rounded-md">
          <div className="flex items-center gap-2">
            <PiggyBank size={18} className="text-brand" />
            <span className="text-[11px] font-bold text-brand uppercase tracking-[0.06em]">
              Reserva sugerida
            </span>
          </div>
          <Amount value={data.recommended_reserve} size="hero" color="var(--teal-500)" />
          <div className="text-xs text-fg-2 leading-snug">
            Equivale a <strong className="font-mono">{formatSoles(avg)}/mes</strong>{" "}
            × {monthsToCover} {monthsToCover === 1 ? "mes" : "meses"} de cobertura.
          </div>
        </div>

        <div className="hidden lg:block w-px bg-line" />

        {/* Breakdown */}
        <div className="flex flex-col gap-2 p-4">
          <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-1">
            Gastos promedio mensual (últ. {data.lookback_months} meses)
          </div>
          <BreakdownRow
            label="Por bus (total)"
            value={data.avg_monthly_expenses_por_bus}
          />
          {data.breakdown.map((b) => (
            <BreakdownRow
              key={b.bus_id}
              label={
                <>
                  <span className="ml-3 text-fg-3">·</span>{" "}
                  <span className="font-mono lowercase">{b.alias}</span>
                </>
              }
              value={b.avg_monthly_expenses}
              dim
            />
          ))}
          <BreakdownRow
            label="Generales (sin bus)"
            value={data.avg_monthly_expenses_generales}
          />
          <div className="border-t border-line my-1" />
          <BreakdownRow
            label="Total mensual"
            value={data.avg_monthly_expenses}
            bold
          />
        </div>
      </div>

      {reserva === 0 && (
        <div className="text-xs text-fg-3 mt-3 italic">
          Sin gastos registrados en los últimos {data.lookback_months} meses.
        </div>
      )}
    </div>
  );
}

function BreakdownRow({
  label,
  value,
  dim,
  bold,
}: {
  label: React.ReactNode;
  value: string;
  dim?: boolean;
  bold?: boolean;
}) {
  return (
    <div className="flex items-baseline justify-between text-sm">
      <span className={`${dim ? "text-fg-3" : "text-fg-1"} ${bold ? "font-bold" : ""}`}>
        {label}
      </span>
      <span
        className={`font-mono tabular ${
          bold ? "font-bold text-ink text-base" : dim ? "text-fg-2" : "text-fg-1 font-semibold"
        }`}
      >
        {formatSoles(value)}
      </span>
    </div>
  );
}
