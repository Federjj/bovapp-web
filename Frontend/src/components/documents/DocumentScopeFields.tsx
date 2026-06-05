/** Fragmento reutilizable: radio de scope + selector de bus(es) (Fase 10.2).
 *
 * Lo usan tanto `UploadDocumentModal` (crear) como `DocumentDetailModal` (editar).
 */
import type { Bus } from "@/lib/types";
import type { DocumentScope } from "@/lib/types";

export interface ScopeFieldsValue {
  scope: DocumentScope;
  bus_id: number | null;
  bus_ids: number[];
}

const SCOPE_LABELS: Record<DocumentScope, string> = {
  general: "General (sin bus)",
  un_bus: "Un bus",
  varios_buses: "Varios buses",
  todos_los_buses: "Todos los buses",
};

const SCOPE_DESCRIPTION: Record<DocumentScope, string> = {
  general:
    "Documento del negocio o sin relación con un bus específico (ej. licencia, escritura).",
  un_bus: "Asociado a un solo bus (ej. RT del k1r).",
  varios_buses: "Compartido entre 2 o más buses (ej. seguro de flota parcial).",
  todos_los_buses: "Aplica a TODOS los buses (ej. póliza de toda la flota).",
};

export default function DocumentScopeFields({
  value,
  onChange,
  buses,
}: {
  value: ScopeFieldsValue;
  onChange: (next: ScopeFieldsValue) => void;
  buses: Bus[];
}) {
  const scopes: DocumentScope[] = ["general", "un_bus", "varios_buses", "todos_los_buses"];

  const handleScopeChange = (next: DocumentScope) => {
    // Al cambiar de scope reseteamos los buses que correspondan.
    onChange({
      scope: next,
      bus_id: next === "un_bus" ? value.bus_id : null,
      bus_ids: next === "varios_buses" ? value.bus_ids : [],
    });
  };

  const toggleBus = (id: number) => {
    const has = value.bus_ids.includes(id);
    onChange({
      ...value,
      bus_ids: has ? value.bus_ids.filter((b) => b !== id) : [...value.bus_ids, id],
    });
  };

  return (
    <div className="flex flex-col gap-3">
      <div className="text-xs font-bold text-fg-2 uppercase tracking-[0.06em]">
        Alcance
      </div>
      <div className="grid grid-cols-2 gap-2">
        {scopes.map((s) => (
          <button
            key={s}
            type="button"
            onClick={() => handleScopeChange(s)}
            className={`text-left p-2.5 rounded-md border transition-colors ${
              value.scope === s
                ? "border-brand bg-brand-50 text-brand-700"
                : "border-line bg-surface hover:border-line-2 text-fg-1"
            }`}
          >
            <div className="text-xs font-bold">{SCOPE_LABELS[s]}</div>
            <div className="text-[11px] text-fg-3 mt-0.5 leading-snug">
              {SCOPE_DESCRIPTION[s]}
            </div>
          </button>
        ))}
      </div>

      {value.scope === "un_bus" && (
        <div className="flex flex-col gap-1">
          <label className="text-xs font-bold text-fg-2 uppercase tracking-[0.06em]">
            Bus
          </label>
          <select
            value={value.bus_id ?? ""}
            onChange={(e) =>
              onChange({
                ...value,
                bus_id: e.target.value === "" ? null : Number(e.target.value),
              })
            }
            className="px-3 h-10 text-sm rounded-md border border-line bg-surface text-fg-1 focus:outline-none focus:border-brand"
          >
            <option value="">Elige un bus…</option>
            {buses.map((b) => (
              <option key={b.id} value={b.id}>
                {b.alias} ({b.placa})
              </option>
            ))}
          </select>
        </div>
      )}

      {value.scope === "varios_buses" && (
        <div className="flex flex-col gap-1.5">
          <label className="text-xs font-bold text-fg-2 uppercase tracking-[0.06em]">
            Buses ({value.bus_ids.length} seleccionados)
          </label>
          <div className="flex flex-wrap gap-1.5 max-h-40 overflow-auto p-1 border border-line rounded-md bg-bg-deep">
            {buses.map((b) => {
              const checked = value.bus_ids.includes(b.id);
              return (
                <button
                  key={b.id}
                  type="button"
                  onClick={() => toggleBus(b.id)}
                  className={`px-2.5 py-1 text-[11px] font-mono font-bold lowercase rounded-pill border transition-colors ${
                    checked
                      ? "bg-brand text-white border-brand"
                      : "bg-surface text-fg-2 border-line hover:border-brand-200"
                  }`}
                >
                  {b.alias}
                </button>
              );
            })}
            {buses.length === 0 && (
              <span className="text-xs text-fg-3">No hay buses registrados.</span>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
