import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { Bus as BusIcon, Calendar, X } from "lucide-react";
import { api } from "@/lib/api";
import type {
  Bus,
  Expense,
  ExpenseCategory,
  ExpenseScope,
  ExtraIncome,
} from "@/lib/types";
import { formatSoles } from "@/lib/format";
import { Amount, IconButton, ModalShell } from "@/components/ui";
import { CATEGORY_LABELS, formatDate } from "./shared";

const SCOPE_LABEL: Record<ExpenseScope, string> = {
  un_bus: "Un bus",
  varios_buses: "Varios buses",
  todos_los_buses: "Todos los buses",
  extracurricular: "Extracurricular",
};

/** Visor de SOLO LECTURA de un gasto/ingreso. Se abre al clickear un id (ej.
 * en avisos de duplicado), así el usuario ve los detalles + acceso a la factura
 * vinculada sin tener que ir al módulo Gastos / Calendario. */
export default function MovementQuickViewModal({
  kind,
  movementId,
  zIndex = 85,
  onClose,
}: {
  kind: "gasto" | "ingreso";
  movementId: number;
  /** Para apilar por encima de otros modales (default 85). */
  zIndex?: number;
  onClose: () => void;
}) {
  const isExpense = kind === "gasto";
  const movementQuery = useQuery<Expense | ExtraIncome>({
    queryKey: [isExpense ? "expense" : "extra-income", movementId],
    queryFn: () =>
      isExpense ? api.getExpense(movementId) : api.getExtraIncome(movementId),
    staleTime: 0,
  });

  // Buses del usuario para mostrar alias + placa en el bus directo del gasto
  // (un_bus) o del ingreso. Para compartidos las partes ya traen `alias`.
  const busesQuery = useQuery({ queryKey: ["buses"], queryFn: api.listBuses });
  const busById = useMemo(() => {
    const m = new Map<number, Bus>();
    busesQuery.data?.forEach((b) => m.set(b.id, b));
    return m;
  }, [busesQuery.data]);

  const movement = movementQuery.data;
  // Título humano: "Gasto del 25 abr 2026". Mientras carga, fallback con id.
  const titleId = movement
    ? `${isExpense ? "Gasto" : "Ingreso"} del ${formatDate(movement.fecha)}`
    : `${isExpense ? "Gasto" : "Ingreso"} #${movementId}`;
  const expense = isExpense ? (movement as Expense | undefined) : undefined;
  const shares = expense?.buses ?? [];
  // Bus directo: para un_bus es expense.bus_id; para ingreso es movement.bus_id.
  const directBus = (() => {
    if (!movement) return null;
    if (isExpense) {
      if (expense?.scope !== "un_bus" || expense.bus_id == null) return null;
      return busById.get(expense.bus_id) ?? null;
    }
    return busById.get((movement as ExtraIncome).bus_id) ?? null;
  })();

  return (
    <ModalShell open={true} onClose={onClose} zIndex={zIndex}>
      <div className="relative w-[520px] max-w-[95vw] max-h-[90vh] bg-surface rounded-[18px] border border-line shadow-2 flex flex-col overflow-hidden">
        <div className="flex items-center justify-between px-6 py-4 border-b border-line/40 flex-none">
          <h3 className="m-0 text-[18px] font-bold text-ink tracking-tightest">
            {titleId}
          </h3>
          <IconButton
            icon={<X size={16} />}
            onClick={onClose}
            ariaLabel="Cerrar"
            className="!w-8 !h-8 shrink-0"
          />
        </div>
        <div className="p-5 overflow-auto flex flex-col gap-3">
          {movementQuery.isLoading || !movement ? (
            <div className="text-sm text-fg-3">Cargando…</div>
          ) : (
            <>
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="text-base font-bold text-fg-1">
                    {movement.descripcion}
                  </div>
                  {isExpense && expense && (
                    <div className="text-xs text-fg-3 capitalize mt-0.5">
                      {CATEGORY_LABELS[expense.categoria as ExpenseCategory]}
                    </div>
                  )}
                </div>
                <div
                  className={
                    isExpense
                      ? "text-not-worked-strong"
                      : "text-worked-strong"
                  }
                >
                  <Amount value={movement.monto} size="lg" prefix="S/" />
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-sm text-fg-2 pt-1">
                <span className="inline-flex items-center gap-1.5">
                  <Calendar size={14} className="text-fg-3" />
                  {formatDate(movement.fecha)}
                </span>
                {isExpense && expense?.scope && (
                  <span className="px-2 py-0.5 rounded-pill text-[11px] font-bold bg-bg border border-line">
                    {SCOPE_LABEL[expense.scope]}
                  </span>
                )}
              </div>

              {/* Bus directo (un_bus o ingreso) */}
              {directBus && (
                <div className="flex items-center gap-2 px-3 py-2 rounded-md bg-bg border border-line text-sm">
                  <BusIcon size={14} className="text-fg-3 flex-none" />
                  <span className="font-mono font-bold lowercase text-fg-1">
                    {directBus.alias}
                  </span>
                  <span className="text-fg-3">·</span>
                  <span className="font-mono text-fg-2">{directBus.placa}</span>
                </div>
              )}

              {/* Reparto (compartido): alias + placa + monto */}
              {shares.length > 0 && (
                <div className="flex flex-col gap-1.5 mt-1">
                  <span className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.04em]">
                    Reparto entre buses
                  </span>
                  <div className="flex flex-col gap-1.5">
                    {shares.map((b) => {
                      const bus = busById.get(b.bus_id);
                      return (
                        <div
                          key={b.bus_id}
                          className="flex items-center gap-2 px-3 py-2 rounded-md bg-bg border border-line text-sm"
                        >
                          <BusIcon size={14} className="text-fg-3 flex-none" />
                          <span className="font-mono font-bold lowercase text-fg-1">
                            {bus?.alias ?? b.alias ?? `#${b.bus_id}`}
                          </span>
                          {bus?.placa && (
                            <>
                              <span className="text-fg-3">·</span>
                              <span className="font-mono text-fg-2">
                                {bus.placa}
                              </span>
                            </>
                          )}
                          <span className="ml-auto font-mono font-semibold text-fg-1">
                            {formatSoles(b.monto_parte)}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}

            </>
          )}
        </div>
      </div>
    </ModalShell>
  );
}
