/** CajaChicaWidget (Fase 13.3.D — rediseño).
 *
 * Audit findings aplicados:
 *  - Pills `bg-brand` plain vs `bg-bg + border-line` → ahora consistente con
 *    FilterBar: `bg-brand + shadow-glow-brand` activo, `bg-bg-deep + border-line-2`
 *    inactivo
 *  - Divider `w-px bg-line` casi invisible en dark → `bg-line-2` con gradient
 *    radial sutil que se difumina arriba/abajo (mejor presencia)
 *  - Reserva sugerida card: era `bg-brand-50` plain → ahora gradient teal-50 →
 *    transparente con border-brand/15 y glow-soft → "respira" el color brand
 *  - Animación de entrada con motion (fade + y)
 *  - Container 16 → 18 (consistencia con el resto del dashboard rediseñado)
 */
import { AnimatePresence, motion } from "framer-motion";
import { PiggyBank, Shield } from "lucide-react";
import type { DashboardCajaChica } from "@/lib/types";
import { formatSoles } from "@/lib/format";
import { Amount } from "@/components/ui";

const MONTHS_OPTIONS = [1, 2, 3, 6, 12];

/** Pill consistente con el resto del dashboard. */
function pillClass(active: boolean): string {
  return [
    "px-3 py-1.5 rounded-pill text-xs font-bold transition-all duration-150 pressable",
    active
      ? "bg-brand text-white shadow-glow-brand"
      : "bg-bg-deep text-fg-2 border border-line-2 hover:text-fg-1 hover:bg-surface-2",
  ].join(" ");
}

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
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.32, ease: [0.2, 0.8, 0.2, 1] }}
      className="bg-surface rounded-[18px] border border-line shadow-1 p-5"
    >
      {/* Header */}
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

      {/* Pills de cobertura */}
      <div className="flex items-center gap-2 mb-5 flex-wrap">
        <span className="text-[11px] text-fg-3 font-semibold mr-1 uppercase tracking-[0.06em]">
          Aguantar
        </span>
        {MONTHS_OPTIONS.map((n) => (
          <button
            key={n}
            onClick={() => onChangeMonthsToCover(n)}
            className={pillClass(monthsToCover === n)}
          >
            {n === 1 ? "1 mes" : n === 12 ? "1 año" : `${n} meses`}
          </button>
        ))}
      </div>

      {/* Split: Reserva sugerida + Breakdown */}
      <div className="grid grid-cols-1 lg:grid-cols-[1fr_1px_1fr] gap-5 items-stretch">
        {/* Reserva sugerida — card con presencia brand */}
        <div
          className="relative flex flex-col justify-center items-start gap-2 p-5 rounded-[14px] border border-brand/15 overflow-hidden"
          style={{
            background:
              "linear-gradient(135deg, rgb(20 82 94 / 0.06) 0%, rgb(20 82 94 / 0.02) 60%, transparent 100%)",
          }}
        >
          <div
            className="absolute inset-0 pointer-events-none"
            style={{
              background:
                "radial-gradient(circle at 92% 0%, rgb(20 82 94 / 0.08), transparent 55%)",
            }}
            aria-hidden
          />
          <div className="flex items-center gap-2 relative">
            <div className="w-7 h-7 rounded-md bg-brand-50 grid place-items-center">
              <PiggyBank size={15} className="text-brand" />
            </div>
            <span className="text-[11px] font-bold text-brand uppercase tracking-[0.06em]">
              Reserva sugerida
            </span>
          </div>

          {/* Valor + leyenda — AnimatePresence con key=monthsToCover hace
              que cambiar de pill dispare fade-out del valor viejo + fade-in
              del nuevo. El usuario ve el cambio en lugar de un "jump". */}
          <AnimatePresence mode="wait" initial={false}>
            <motion.div
              key={monthsToCover}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.22, ease: [0.2, 0.8, 0.2, 1] }}
              className="relative flex flex-col gap-2 w-full"
            >
              <Amount
                value={data.recommended_reserve}
                size="hero"
                color="var(--teal-500)"
              />
              <div className="text-xs text-fg-2 leading-snug">
                Equivale a{" "}
                <strong className="font-mono tabular">
                  {formatSoles(avg)}/mes
                </strong>{" "}
                × {monthsToCover} {monthsToCover === 1 ? "mes" : "meses"} de
                cobertura.
              </div>
            </motion.div>
          </AnimatePresence>
        </div>

        {/* Divider con gradient fade — más visible que línea sólida en dark */}
        <div
          className="hidden lg:block w-px"
          style={{
            background:
              "linear-gradient(to bottom, transparent 0%, var(--line-2) 30%, var(--line-2) 70%, transparent 100%)",
          }}
        />

        {/* Breakdown */}
        <div className="flex flex-col gap-2 p-1">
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
          <div className="border-t border-line-2 my-1" />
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
    </motion.div>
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
          bold
            ? "font-bold text-ink text-base"
            : dim
              ? "text-fg-2"
              : "text-fg-1 font-semibold"
        }`}
      >
        {formatSoles(value)}
      </span>
    </div>
  );
}
