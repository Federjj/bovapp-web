/** GastoFilters (Fase 13.8 — rediseño).
 *
 * Mismo lenguaje que InvoiceFilters: chipClass consistente, inputs con
 * focus-visible ring, container rounded-[18px], motion entrance,
 * AnimatePresence para el botón "Limpiar".
 */
import { useQuery } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import {
  Bus as BusIcon,
  CalendarDays,
  Coins,
  Layers,
  Receipt,
  Search,
  Tags,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import type { ExpenseCategory, ExpenseListFilters } from "@/lib/types";
import { CATEGORIES, CATEGORY_LABELS } from "@/components/invoices/shared";
import { SCOPE_FILTER_OPTIONS } from "./shared";

const labelCls =
  "inline-flex items-center gap-1.5 text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em]";

function chipClass(active: boolean): string {
  return [
    "pressable px-3 py-1.5 rounded-pill text-[13px] font-semibold transition-all duration-150",
    active
      ? "bg-brand text-white shadow-glow-brand"
      : "bg-bg-deep text-fg-2 border border-line-2 hover:text-fg-1 hover:bg-surface-2",
  ].join(" ");
}

// Inputs base. En mobile reducimos font + padding + width como en
// InvoiceFilters para que entren cómodos en cards estrechos.
const inputCls =
  "px-2 sm:px-3 py-1.5 sm:py-2 rounded-md border border-line-2 bg-bg-deep text-xs sm:text-[13px] text-fg-1 font-mono tabular transition-shadow focus:outline-none focus:border-brand focus-visible:ring-2 focus-visible:ring-brand/25";

const dateCls = `${inputCls} w-full sm:w-[148px]`;
const numCls = `${inputCls} w-full sm:w-[110px]`;
const selectCls =
  "px-2 sm:px-3 py-1.5 sm:py-2 rounded-md border border-line-2 bg-bg-deep text-xs sm:text-[13px] text-fg-1 transition-shadow focus:outline-none focus:border-brand focus-visible:ring-2 focus-visible:ring-brand/25 cursor-pointer";

export default function GastoFilters({
  filters,
  onChange,
}: {
  filters: ExpenseListFilters;
  onChange: (next: ExpenseListFilters) => void;
}) {
  const busesQuery = useQuery({ queryKey: ["buses"], queryFn: api.listBuses });
  const set = (patch: Partial<ExpenseListFilters>) =>
    onChange({ ...filters, ...patch });

  const busIds = filters.bus_ids ?? [];
  const toggleBus = (id: number) =>
    set({
      bus_ids: busIds.includes(id)
        ? busIds.filter((x) => x !== id)
        : [...busIds, id],
    });

  const hasAny =
    !!filters.scope ||
    (filters.bus_ids && filters.bus_ids.length > 0) ||
    !!filters.categoria ||
    !!filters.desde ||
    !!filters.hasta ||
    !!filters.monto_min ||
    !!filters.monto_max ||
    filters.con_factura != null ||
    !!filters.q;

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.32, ease: [0.2, 0.8, 0.2, 1] }}
      className="bg-surface rounded-[18px] border border-line shadow-1 p-4 sm:p-5 flex flex-col gap-3.5 sm:gap-4"
    >
      {/* Búsqueda */}
      <div className="relative">
        <Search
          size={14}
          strokeWidth={2.2}
          className="absolute left-3 top-1/2 -translate-y-1/2 text-fg-3 pointer-events-none"
        />
        <input
          value={filters.q ?? ""}
          onChange={(e) => set({ q: e.target.value || null })}
          placeholder="Buscar en la descripción…"
          className="w-full pl-9 pr-3 py-2 rounded-md border border-line-2 bg-bg-deep text-[13px] text-fg-1 placeholder:text-fg-3 transition-shadow focus:outline-none focus:border-brand focus-visible:ring-2 focus-visible:ring-brand/25"
        />
      </div>

      {/* Alcance */}
      <div className="flex flex-wrap items-center gap-2">
        <span className={`${labelCls} mr-1`}>
          <Layers size={12} className="text-brand" />
          Alcance
        </span>
        {SCOPE_FILTER_OPTIONS.map((o) => {
          const active =
            o.id === "all" ? !filters.scope : filters.scope === o.id;
          return (
            <button
              key={o.id}
              onClick={() => set({ scope: o.id === "all" ? null : o.id })}
              className={chipClass(active)}
            >
              {o.label}
            </button>
          );
        })}
      </div>

      {/* Buses */}
      <div className="flex flex-wrap items-center gap-2">
        <span className={`${labelCls} mr-1`}>
          <BusIcon size={12} className="text-brand" />
          Buses
        </span>
        <button
          onClick={() => set({ bus_ids: [] })}
          className={chipClass(busIds.length === 0)}
        >
          Todos
        </button>
        {busesQuery.data?.map((b) => (
          <button
            key={b.id}
            onClick={() => toggleBus(b.id)}
            className={`${chipClass(busIds.includes(b.id))} font-mono lowercase`}
          >
            {b.alias}
          </button>
        ))}
      </div>

      {/* Categoría + factura + fechas + montos */}
      <div className="flex flex-wrap items-end gap-x-4 sm:gap-x-6 gap-y-3">
        <div className="flex flex-col gap-1.5">
          <span className={labelCls}>
            <Tags size={12} className="text-brand" />
            Categoría
          </span>
          <select
            value={filters.categoria ?? ""}
            onChange={(e) =>
              set({ categoria: (e.target.value || null) as ExpenseCategory | null })
            }
            className={selectCls}
          >
            <option value="">Todas</option>
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {CATEGORY_LABELS[c]}
              </option>
            ))}
          </select>
        </div>

        <div className="flex flex-col gap-1.5">
          <span className={labelCls}>
            <Receipt size={12} className="text-brand" />
            Factura
          </span>
          <div className="flex items-center gap-1.5">
            {(
              [
                { id: null, label: "Todos" },
                { id: true, label: "Con" },
                { id: false, label: "Sin" },
              ] as { id: boolean | null; label: string }[]
            ).map((o) => (
              <button
                key={String(o.id)}
                onClick={() => set({ con_factura: o.id })}
                className={chipClass(filters.con_factura === o.id)}
              >
                {o.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-col gap-1.5">
          <span className={labelCls}>
            <CalendarDays size={12} className="text-brand" />
            Fecha
          </span>
          <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 w-full sm:w-auto">
            <input
              type="date"
              value={filters.desde ?? ""}
              onChange={(e) => set({ desde: e.target.value || null })}
              className={dateCls}
            />
            <span className="hidden sm:inline text-fg-3 text-sm font-medium">–</span>
            <input
              type="date"
              value={filters.hasta ?? ""}
              onChange={(e) => set({ hasta: e.target.value || null })}
              className={dateCls}
            />
          </div>
        </div>

        <div className="flex flex-col gap-1.5">
          <span className={labelCls}>
            <Coins size={12} className="text-brand" />
            Monto (S/)
          </span>
          <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 w-full sm:w-auto">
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
              Limpiar
            </motion.button>
          )}
        </AnimatePresence>
      </div>
    </motion.div>
  );
}
