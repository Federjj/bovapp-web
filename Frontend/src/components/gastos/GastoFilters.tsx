import { useQuery } from "@tanstack/react-query";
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
  "flex items-center gap-1.5 text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em]";
const pill = (active: boolean) =>
  `px-3 py-1.5 rounded-pill text-sm font-semibold transition-colors ${
    active
      ? "bg-ink text-white"
      : "bg-bg text-fg-2 hover:bg-surface-2 border border-line"
  }`;
const dateCls =
  "px-2 py-1.5 rounded-md border border-line bg-bg text-sm font-mono w-[140px]";
const numCls =
  "px-2 py-1.5 rounded-md border border-line bg-bg text-sm font-mono w-[110px]";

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
    <div className="bg-surface rounded-[16px] border border-line shadow-1 p-5 flex flex-col gap-4">
      {/* Búsqueda */}
      <div className="relative">
        <Search
          size={15}
          className="absolute left-3 top-1/2 -translate-y-1/2 text-fg-3"
        />
        <input
          value={filters.q ?? ""}
          onChange={(e) => set({ q: e.target.value || null })}
          placeholder="Buscar en la descripción…"
          className="w-full pl-9 pr-3 py-2 rounded-md border border-line bg-bg text-sm focus:outline-none focus:border-brand"
        />
      </div>

      {/* Alcance */}
      <div className="flex flex-wrap items-center gap-2">
        <div className={`${labelCls} mr-1`}>
          <Layers size={14} />
          Alcance
        </div>
        {SCOPE_FILTER_OPTIONS.map((o) => {
          const active =
            o.id === "all" ? !filters.scope : filters.scope === o.id;
          return (
            <button
              key={o.id}
              onClick={() => set({ scope: o.id === "all" ? null : o.id })}
              className={pill(active)}
            >
              {o.label}
            </button>
          );
        })}
      </div>

      {/* Buses */}
      <div className="flex flex-wrap items-center gap-2">
        <div className={`${labelCls} mr-1`}>
          <BusIcon size={14} />
          Buses
        </div>
        <button
          onClick={() => set({ bus_ids: [] })}
          className={pill(busIds.length === 0)}
        >
          Todos
        </button>
        {busesQuery.data?.map((b) => (
          <button
            key={b.id}
            onClick={() => toggleBus(b.id)}
            className={`${pill(busIds.includes(b.id))} font-mono lowercase`}
          >
            {b.alias}
          </button>
        ))}
      </div>

      {/* Categoría + factura + fechas + montos */}
      <div className="flex flex-wrap items-end gap-x-6 gap-y-3">
        <div className="flex flex-col gap-1.5">
          <div className={labelCls}>
            <Tags size={14} />
            Categoría
          </div>
          <select
            value={filters.categoria ?? ""}
            onChange={(e) =>
              set({ categoria: (e.target.value || null) as ExpenseCategory | null })
            }
            className="px-2 py-1.5 rounded-md border border-line bg-bg text-sm"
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
          <div className={labelCls}>
            <Receipt size={14} />
            Factura
          </div>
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
                className={pill(filters.con_factura === o.id)}
              >
                {o.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-col gap-1.5">
          <div className={labelCls}>
            <CalendarDays size={14} />
            Fecha
          </div>
          <div className="flex items-center gap-1.5">
            <input
              type="date"
              value={filters.desde ?? ""}
              onChange={(e) => set({ desde: e.target.value || null })}
              className={dateCls}
            />
            <span className="text-fg-3 text-sm">–</span>
            <input
              type="date"
              value={filters.hasta ?? ""}
              onChange={(e) => set({ hasta: e.target.value || null })}
              className={dateCls}
            />
          </div>
        </div>

        <div className="flex flex-col gap-1.5">
          <div className={labelCls}>
            <Coins size={14} />
            Monto (S/)
          </div>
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
            <span className="text-fg-3 text-sm">–</span>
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

        {hasAny && (
          <button
            onClick={() => onChange({})}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-pill text-sm font-semibold text-not-worked-strong hover:bg-not-worked-bg transition-colors"
          >
            <X size={14} />
            Limpiar
          </button>
        )}
      </div>
    </div>
  );
}
