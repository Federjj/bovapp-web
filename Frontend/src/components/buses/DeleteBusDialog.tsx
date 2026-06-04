/** DeleteBusDialog (Fase 13.11.B).
 *
 * Diálogo de confirmación destructiva para eliminar un bus. Reemplaza al
 * `window.confirm()` que se usaba antes (UX nativa fea + sin animación).
 *
 * Avisa explícitamente que se borran tarifas + registros + gastos vinculados,
 * con un botón rojo claramente destructivo + cancelar.
 */
import { AlertTriangle, CalendarDays, Coins, Loader2, Receipt, Trash2, X } from "lucide-react";
import type { Bus } from "@/lib/types";
import { Button, IconButton, ModalShell } from "@/components/ui";

export default function DeleteBusDialog({
  bus,
  pending,
  onCancel,
  onConfirm,
}: {
  bus: Bus;
  /** Spinner mientras corre el deleteMutation. */
  pending: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  return (
    <ModalShell open={true} onClose={onCancel} zIndex={70}>
      <div className="relative w-[480px] max-w-[95vw] bg-surface rounded-[18px] border border-line shadow-2 overflow-hidden">
        {/* Header con mini-orb rojo */}
        <div className="px-6 pt-5 pb-4 border-b border-line/40 flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-8 h-8 rounded-md bg-not-worked-bg/70 grid place-items-center shrink-0">
              <AlertTriangle
                size={16}
                className="text-not-worked-strong"
                strokeWidth={2.4}
              />
            </div>
            <h3 className="m-0 text-[18px] font-bold text-ink tracking-tightest leading-tight">
              Eliminar bus
            </h3>
          </div>
          <IconButton
            icon={<X size={16} />}
            onClick={onCancel}
            ariaLabel="Cerrar"
            className="!w-8 !h-8 shrink-0"
          />
        </div>

        {/* Body */}
        <div className="px-6 py-5 flex flex-col gap-4">
          <div className="text-[13.5px] text-fg-2 leading-relaxed">
            Vas a eliminar el bus{" "}
            <strong className="font-bold text-fg-1 font-mono lowercase">
              {bus.alias}
            </strong>{" "}
            <span className="text-fg-3 font-mono">({bus.placa})</span>.{" "}
            <span className="font-bold text-not-worked-strong">
              Esta acción no se puede deshacer.
            </span>
          </div>

          {/* Card destructiva: qué se va a borrar */}
          <div className="bg-not-worked-bg/40 border border-not-worked/30 rounded-md p-3.5 flex flex-col gap-2">
            <div className="text-[10.5px] font-bold text-not-worked-strong uppercase tracking-[0.07em] mb-0.5">
              Se borrarán también
            </div>
            <DeleteItem
              icon={<Receipt size={13} strokeWidth={2.2} />}
              label="Todas sus tarifas históricas"
            />
            <DeleteItem
              icon={<CalendarDays size={13} strokeWidth={2.2} />}
              label="Los registros diarios (calendario)"
            />
            <DeleteItem
              icon={<Coins size={13} strokeWidth={2.2} />}
              label="Los gastos y ingresos extra del bus"
            />
          </div>

          {/* Botones */}
          <div className="flex gap-2 mt-1">
            <Button
              variant="secondary"
              onClick={onCancel}
              disabled={pending}
              className="flex-1 justify-center"
            >
              Cancelar
            </Button>
            <button
              type="button"
              onClick={onConfirm}
              disabled={pending}
              className="pressable flex-1 inline-flex items-center justify-center gap-2 px-4 h-10 rounded-md font-semibold text-sm text-white bg-not-worked-strong hover:opacity-90 disabled:opacity-40 transition-all"
            >
              {pending ? (
                <Loader2 size={14} className="animate-spin" />
              ) : (
                <Trash2 size={14} strokeWidth={2.4} />
              )}
              {pending ? "Eliminando…" : "Eliminar bus"}
            </button>
          </div>
        </div>
      </div>
    </ModalShell>
  );
}

function DeleteItem({
  icon,
  label,
}: {
  icon: React.ReactNode;
  label: string;
}) {
  return (
    <div className="flex items-center gap-2 text-[12.5px] text-fg-2">
      <span className="text-not-worked-strong shrink-0">{icon}</span>
      {label}
    </div>
  );
}
