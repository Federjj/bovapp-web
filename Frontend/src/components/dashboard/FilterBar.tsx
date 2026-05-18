import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { CalendarDays, Bus as BusIcon, Check } from "lucide-react";
import { api } from "@/lib/api";
import { formatPeriod, presetRange, type PeriodRange } from "@/lib/format";

type Preset = "this_month" | "last_month" | "last_3_months" | "last_6_months" | "this_year" | "custom";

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
    <div className="bg-surface rounded-[16px] border border-line shadow-1 p-5 flex flex-wrap items-center gap-x-6 gap-y-4">
      {/* Período */}
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex items-center gap-1.5 text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mr-1">
          <CalendarDays size={14} />
          Período
        </div>
        {PRESETS.map((p) => {
          const active = preset === p.id;
          return (
            <button
              key={p.id}
              onClick={() => applyPreset(p.id)}
              className={`px-3 py-1.5 rounded-pill text-sm font-semibold transition-colors ${
                active
                  ? "bg-ink text-white"
                  : "bg-bg text-fg-2 hover:bg-surface-2 border border-line"
              }`}
            >
              {p.label}
            </button>
          );
        })}
        <div className="flex items-center gap-1.5 ml-1">
          <input
            type="date"
            value={state.range.desde}
            onChange={(e) => applyCustom("desde", e.target.value)}
            className="px-2 py-1.5 rounded-md border border-line bg-bg text-sm font-mono"
          />
          <span className="text-fg-3 text-sm">–</span>
          <input
            type="date"
            value={state.range.hasta}
            onChange={(e) => applyCustom("hasta", e.target.value)}
            className="px-2 py-1.5 rounded-md border border-line bg-bg text-sm font-mono"
          />
        </div>
      </div>

      <div className="hidden lg:block w-px h-8 bg-line" />

      {/* Buses */}
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex items-center gap-1.5 text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mr-1">
          <BusIcon size={14} />
          Buses
        </div>
        <button
          onClick={allBuses}
          className={`px-3 py-1.5 rounded-pill text-sm font-semibold transition-colors ${
            state.busIds.length === 0
              ? "bg-brand text-white"
              : "bg-bg text-fg-2 hover:bg-surface-2 border border-line"
          }`}
        >
          Todos
        </button>
        {busesQuery.data?.map((b) => {
          const active = state.busIds.includes(b.id);
          return (
            <button
              key={b.id}
              onClick={() => toggleBus(b.id)}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-pill text-sm font-mono font-bold lowercase transition-colors ${
                active
                  ? "bg-brand text-white"
                  : "bg-bg text-fg-2 hover:bg-surface-2 border border-line"
              }`}
            >
              {active && <Check size={12} />}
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
