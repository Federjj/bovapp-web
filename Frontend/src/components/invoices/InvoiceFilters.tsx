/** InvoiceFilters (Fase 13.7.A — rediseño).
 *
 * Audit findings aplicados:
 *  - Pills "Todas/Gastos/Ingresos/..." `bg-ink text-white` activo → ahora
 *    `bg-brand + shadow-glow-brand` activo, `bg-bg-deep + border-line-2`
 *    inactivo (consistencia con FilterBar del dashboard)
 *  - Inputs date/number con `bg-bg + border-line` plano → ahora
 *    `bg-bg-deep + border-line-2 + focus-visible:ring-brand/25`
 *  - Container rounded-[16px] → 18px
 *  - `.pressable` en todos los interactivos
 *  - Bus pills mantienen lowercase mono pero con el nuevo lenguaje
 *  - Limpiar filtros: more refined, AnimatePresence al aparecer/desaparecer
 */
import { useQuery } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { Bus as BusIcon, CalendarDays, Coins, Tags, X } from "lucide-react";
import { api } from "@/lib/api";
import type { InvoiceKind, InvoiceListFilters } from "@/lib/types";

const KIND_OPTIONS: { id: InvoiceKind | "all"; label: string }[] = [
  { id: "all", label: "Todas" },
  { id: "gasto", label: "Gastos" },
  { id: "ingreso", label: "Ingresos" },
  { id: "indeterminado", label: "Sin clasificar" },
];

const labelCls =
  "inline-flex items-center gap-1.5 text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em]";

/** Pill consistente con el resto del rediseño. */
function chipClass(active: boolean): string {
  return [
    "pressable px-3 py-1.5 rounded-pill text-[13px] font-semibold transition-all duration-150",
    active
      ? "bg-brand text-white shadow-glow-brand"
      : "bg-bg-deep text-fg-2 border border-line-2 hover:text-fg-1 hover:bg-surface-2",
  ].join(" ");
}

// Inputs base. El `<input type="date">` nativo de Chrome Android tiene
// un min-width de ~130-150px que ignora width fijos chicos, lo que
// hace que dos inputs date + separador no entren en cards de 280px.
// Solución: en mobile cada input toma w-full (su propia fila), en sm+
// el width tabular cómodo de antes.
const inputCls =
  "px-2 sm:px-3 py-1.5 sm:py-2 rounded-md border border-line-2 bg-bg-deep text-xs sm:text-[13px] text-fg-1 font-mono tabular transition-shadow focus:outline-none focus:border-brand focus-visible:ring-2 focus-visible:ring-brand/25";

const dateCls = `${inputCls} w-full sm:w-[148px]`;
const numCls = `${inputCls} w-full sm:w-[110px]`;

export default function InvoiceFilters({
  filters,
  onChange,
}: {
  filters: InvoiceListFilters;
  onChange: (next: InvoiceListFilters) => void;
}) {
  const busesQuery = useQuery({ queryKey: ["buses"], queryFn: api.listBuses });

  const set = (patch: Partial<InvoiceListFilters>) =>
    onChange({ ...filters, ...patch });

  const hasAny =
    !!filters.kind ||
    filters.bus_id != null ||
    !!filters.subida_desde ||
    !!filters.subida_hasta ||
    !!filters.fecha_desde ||
    !!filters.fecha_hasta ||
    !!filters.monto_min ||
    !!filters.monto_max;

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.32, ease: [0.2, 0.8, 0.2, 1] }}
      className="bg-surface rounded-[18px] border border-line shadow-1 p-4 sm:p-5 flex flex-col gap-3.5 sm:gap-4"
    >
      {/* Tipo */}
      <div className="flex flex-wrap items-center gap-2">
        <span className={`${labelCls} mr-1`}>
          <Tags size={12} className="text-brand" />
          Tipo
        </span>
        {KIND_OPTIONS.map((o) => {
          const active =
            o.id === "all" ? !filters.kind : filters.kind === o.id;
          return (
            <button
              key={o.id}
              onClick={() => set({ kind: o.id === "all" ? null : o.id })}
              className={chipClass(active)}
            >
              {o.label}
            </button>
          );
        })}
      </div>

      {/* Bus */}
      <div className="flex flex-wrap items-center gap-2">
        <span className={`${labelCls} mr-1`}>
          <BusIcon size={12} className="text-brand" />
          Bus
        </span>
        <button
          onClick={() => set({ bus_id: null })}
          className={chipClass(filters.bus_id == null)}
        >
          Todos
        </button>
        {busesQuery.data?.map((b) => (
          <button
            key={b.id}
            onClick={() => set({ bus_id: b.id })}
            className={`${chipClass(filters.bus_id === b.id)} font-mono lowercase`}
          >
            {b.alias}
          </button>
        ))}
      </div>

      {/* Fechas + montos */}
      <div className="flex flex-wrap items-end gap-x-4 sm:gap-x-6 gap-y-3">
        <div className="flex flex-col gap-1.5">
          <span className={labelCls}>
            <CalendarDays size={12} className="text-brand" />
            Fecha factura
          </span>
          <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 w-full sm:w-auto">
            <input
              type="date"
              value={filters.fecha_desde ?? ""}
              onChange={(e) => set({ fecha_desde: e.target.value || null })}
              className={dateCls}
            />
            <span className="hidden sm:inline text-fg-3 text-sm font-medium">–</span>
            <input
              type="date"
              value={filters.fecha_hasta ?? ""}
              onChange={(e) => set({ fecha_hasta: e.target.value || null })}
              className={dateCls}
            />
          </div>
        </div>

        <div className="flex flex-col gap-1.5">
          <span className={labelCls}>
            <CalendarDays size={12} className="text-brand" />
            Fecha de subida
          </span>
          <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 w-full sm:w-auto">
            <input
              type="date"
              value={filters.subida_desde ?? ""}
              onChange={(e) => set({ subida_desde: e.target.value || null })}
              className={dateCls}
            />
            <span className="hidden sm:inline text-fg-3 text-sm font-medium">–</span>
            <input
              type="date"
              value={filters.subida_hasta ?? ""}
              onChange={(e) => set({ subida_hasta: e.target.value || null })}
              className={dateCls}
            />
          </div>
        </div>

        <div className="flex flex-col gap-1.5">
          <span className={labelCls}>
            <Coins size={12} className="text-brand" />
            Monto (S/)
          </span>
          <div className="flex items-center gap-1.5">
            <input
              type="number"
              min={0}
              step="0.01"
              placeholder="mín"
              value={filters.monto_min ?? ""}
              onChange={(e) => set({ monto_min: e.target.value || null })}
              className={numCls}
            />
            <span className="hidden sm:inline text-fg-3 text-sm font-medium">–</span>
            <input
              type="number"
              min={0}
              step="0.01"
              placeholder="máx"
              value={filters.monto_max ?? ""}
              onChange={(e) => set({ monto_max: e.target.value || null })}
              className={numCls}
            />
          </div>
        </div>

        <AnimatePresence>
          {hasAny && (
            <motion.button
              initial={{ opacity: 0, scale: 0.92 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.92 }}
              transition={{ duration: 0.18 }}
              onClick={() => onChange({})}
              className="pressable inline-flex items-center gap-1.5 px-3 h-9 rounded-pill text-[13px] font-semibold text-not-worked-strong bg-not-worked-bg/40 hover:bg-not-worked-bg/70 transition-colors"
            >
              <X size={13} />
              Limpiar filtros
            </motion.button>
          )}
        </AnimatePresence>
      </div>
    </motion.div>
  );
}
