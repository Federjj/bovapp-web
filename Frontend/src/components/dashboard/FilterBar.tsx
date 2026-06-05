/** FilterBar del Dashboard (Fase 13.3.A — rediseño).
 *
 * Audit findings aplicados:
 *  - Antes había DOS lenguajes para chips activos: `bg-ink` (Período) y
 *    `bg-brand` (Buses). Unificamos en `bg-brand` para que el sistema sea
 *    coherente: "lo activo es brand, punto."
 *  - Botones inactivos con `bg-bg` quedaban invisibles en dark. Ahora
 *    `bg-bg-deep` + border `line-2` → contraste consistente en ambos modos.
 *  - Inputs de fecha sin `font-mono` (las fechas no son código).
 *  - Active scale microfeedback con `.pressable` global.
 *  - Glass-strong opcional cuando el container debe flotar sobre contenido.
 */
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { CalendarDays, Bus as BusIcon, Check } from "lucide-react";
import { api } from "@/lib/api";
import { formatPeriod, presetRange, type PeriodRange } from "@/lib/format";

type Preset =
  | "this_month"
  | "last_month"
  | "last_3_months"
  | "last_6_months"
  | "this_year"
  | "custom";

const PRESETS: { id: Exclude<Preset, "custom">; label: string }[] = [
  { id: "this_month", label: "Este mes" },
  { id: "last_month", label: "Mes pasado" },
  { id: "last_3_months", label: "Últimos 3 meses" },
  { id: "last_6_months", label: "Últimos 6 meses" },
  { id: "this_year", label: "Este año" },
];

export interface FilterState {
  range: PeriodRange;
  busIds: number[]; // [] = todos
}

/* Estilo único para chips. Pasa `active` y listo. */
function chipClass(active: boolean): string {
  return [
    "px-3 py-1.5 rounded-pill text-sm font-semibold transition-all duration-150 pressable",
    active
      ? "bg-brand text-white shadow-glow-brand"
      : "bg-bg-deep text-fg-2 hover:bg-surface-2 hover:text-fg-1 border border-line-2",
  ].join(" ");
}

export default function FilterBar({
  state,
  onChange,
}: {
  state: FilterState;
  onChange: (next: FilterState) => void;
}) {
  const [preset, setPreset] = useState<Preset>("this_month");
  const busesQuery = useQuery({ queryKey: ["buses"], queryFn: api.listBuses });

  const applyPreset = (p: Exclude<Preset, "custom">) => {
    setPreset(p);
    onChange({ ...state, range: presetRange(p) });
  };
  const applyCustom = (key: "desde" | "hasta", value: string) => {
    setPreset("custom");
    onChange({ ...state, range: { ...state.range, [key]: value } });
  };

  const toggleBus = (id: number) => {
    const has = state.busIds.includes(id);
    onChange({
      ...state,
      busIds: has ? state.busIds.filter((x) => x !== id) : [...state.busIds, id],
    });
  };
  const allBuses = () => onChange({ ...state, busIds: [] });

  return (
    <div className="bg-surface rounded-[16px] border border-line shadow-1 p-4 sm:p-5 flex flex-wrap items-center gap-x-5 sm:gap-x-6 gap-y-3 sm:gap-y-4">
      {/* ─── Período ─── */}
      <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
        <div className="flex items-center gap-1.5 text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mr-1">
          <CalendarDays size={13} />
          Período
        </div>
        {PRESETS.map((p) => (
          <button
            key={p.id}
            onClick={() => applyPreset(p.id)}
            className={chipClass(preset === p.id)}
          >
            {p.label}
          </button>
        ))}
        <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 ml-0 sm:ml-1 w-full sm:w-auto">
          {/* Inputs date — más compactos en mobile (Fase 13.4.F).
              Un `<input type="date">` natural en Chrome mide ~165px (icon +
              padding + texto). Dos de esos + "-" llenan casi 350px, que es
              prácticamente el ancho del card en mobile. Reducimos font y
              padding en mobile para que respiren. */}
          <input
            type="date"
            value={state.range.desde}
            onChange={(e) => applyCustom("desde", e.target.value)}
            className="w-full sm:w-auto px-2 sm:px-2.5 py-1 sm:py-1.5 rounded-md border border-line bg-bg-deep text-xs sm:text-sm text-fg-1 focus:outline-none focus:border-brand transition-colors ring-focus"
          />
          <span className="hidden sm:inline text-fg-3 text-sm">–</span>
          <input
            type="date"
            value={state.range.hasta}
            onChange={(e) => applyCustom("hasta", e.target.value)}
            className="w-full sm:w-auto px-2 sm:px-2.5 py-1 sm:py-1.5 rounded-md border border-line bg-bg-deep text-xs sm:text-sm text-fg-1 focus:outline-none focus:border-brand transition-colors ring-focus"
          />
        </div>
      </div>

      <div className="hidden lg:block w-px h-8 bg-line-2" />

      {/* ─── Buses ─── */}
      <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
        <div className="flex items-center gap-1.5 text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mr-1">
          <BusIcon size={13} />
          Buses
        </div>
        <button onClick={allBuses} className={chipClass(state.busIds.length === 0)}>
          Todos
        </button>
        {busesQuery.data?.map((b) => {
          const active = state.busIds.includes(b.id);
          return (
            <button
              key={b.id}
              onClick={() => toggleBus(b.id)}
              className={[
                "inline-flex items-center gap-1.5 font-mono lowercase",
                chipClass(active),
              ].join(" ")}
            >
              {active && <Check size={12} strokeWidth={3} />}
              {b.alias}
            </button>
          );
        })}
      </div>

      <div className="ml-auto text-xs text-fg-3 font-medium">
        {formatPeriod(state.range.desde, state.range.hasta)}
      </div>
    </div>
  );
}
