import { useQuery } from "@tanstack/react-query";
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
    <div className="bg-surface rounded-[16px] border border-line shadow-1 p-5 flex flex-col gap-4">
      {/* Tipo */}
      <div className="flex flex-wrap items-center gap-2">
        <div className={`${labelCls} mr-1`}>
          <Tags size={14} />
          Tipo
        </div>
        {KIND_OPTIONS.map((o) => {
          const active =
            o.id === "all" ? !filters.kind : filters.kind === o.id;
          return (
            <button
              key={o.id}
              onClick={() => set({ kind: o.id === "all" ? null : o.id })}
              className={pill(active)}
            >
              {o.label}
            </button>
          );
        })}
      </div>

      {/* Bus */}
      <div className="flex flex-wrap items-center gap-2">
        <div className={`${labelCls} mr-1`}>
          <BusIcon size={14} />
          Bus
        </div>
        <button
          onClick={() => set({ bus_id: null })}
          className={pill(filters.bus_id == null)}
        >
          Todos
        </button>
        {busesQuery.data?.map((b) => (
          <button
            key={b.id}
            onClick={() => set({ bus_id: b.id })}
            className={`${pill(filters.bus_id === b.id)} font-mono lowercase`}
          >
            {b.alias}
          </button>
        ))}
      </div>

      {/* Fechas + montos */}
      <div className="flex flex-wrap items-end gap-x-6 gap-y-3">
        <div className="flex flex-col gap-1.5">
          <div className={labelCls}>
            <CalendarDays size={14} />
            Fecha factura
          </div>
          <div className="flex items-center gap-1.5">
            <input
              type="date"
              value={filters.fecha_desde ?? ""}
              onChange={(e) => set({ fecha_desde: e.target.value || null })}
              className={dateCls}
            />
            <span className="text-fg-3 text-sm">–</span>
            <input
              type="date"
              value={filters.fecha_hasta ?? ""}
              onChange={(e) => set({ fecha_hasta: e.target.value || null })}
              className={dateCls}
            />
          </div>
        </div>

        <div className="flex flex-col gap-1.5">
          <div className={labelCls}>
            <CalendarDays size={14} />
            Fecha de subida
          </div>
          <div className="flex items-center gap-1.5">
            <input
              type="date"
              value={filters.subida_desde ?? ""}
              onChange={(e) => set({ subida_desde: e.target.value || null })}
              className={dateCls}
            />
            <span className="text-fg-3 text-sm">–</span>
            <input
              type="date"
              value={filters.subida_hasta ?? ""}
              onChange={(e) => set({ subida_hasta: e.target.value || null })}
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
            Limpiar filtros
          </button>
        )}
      </div>
    </div>
  );
}
