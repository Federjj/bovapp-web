import { AlertTriangle, Trash2, X } from "lucide-react";
import type { Invoice } from "@/lib/types";
import { Button, IconButton, ModalShell } from "@/components/ui";

/** Diálogo de confirmación para borrar una factura. Si está registrada (tiene un
 * gasto/ingreso vinculado en el calendario), pregunta EXPLÍCITAMENTE si también
 * se borra ese movimiento — con botones claros, no un checkbox que se pase por alto. */
export default function ConfirmInvoiceDeleteDialog({
  invoice,
  busLabel,
  deleting,
  onConfirm,
  onCancel,
}: {
  invoice: Invoice;
  busLabel: string | null;
  deleting: boolean;
  onConfirm: (deleteLinked: boolean) => void;
  onCancel: () => void;
}) {
  const linkedKind =
    invoice.expense_id != null
      ? "gasto"
      : invoice.extra_income_id != null
        ? "ingreso"
        : null;
  const linkedId = invoice.expense_id ?? invoice.extra_income_id ?? null;
  const registered = linkedKind != null;

  return (
    <ModalShell open={true} onClose={onCancel} zIndex={70}>
      <div className="relative w-[440px] max-w-[95vw] bg-surface rounded-[18px] border border-line shadow-2 p-6 overflow-hidden">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-md bg-not-worked-bg/70 grid place-items-center shrink-0">
              <AlertTriangle size={16} className="text-not-worked-strong" strokeWidth={2.4} />
            </div>
            <h3 className="m-0 text-[18px] font-bold text-ink tracking-tightest">
              Borrar factura
            </h3>
          </div>
          <IconButton
            icon={<X size={16} />}
            onClick={onCancel}
            ariaLabel="Cerrar"
            className="!w-8 !h-8 shrink-0"
          />
        </div>

        {registered ? (
          <>
            <p className="text-sm text-fg-2 mb-3">
              Esta factura está <strong>registrada como {linkedKind} #{linkedId}</strong>
              {busLabel ? (
                <>
                  {" "}
                  en el calendario del bus{" "}
                  <span className="font-mono font-bold lowercase">{busLabel}</span>
                </>
              ) : (
                " en el calendario"
              )}
              .
            </p>
            <p className="text-sm text-fg-1 font-semibold mb-4">
              ¿Quieres borrar también ese {linkedKind} del calendario?
            </p>
            <div className="flex flex-col gap-2">
              <Button
                variant="ink"
                icon={<Trash2 size={15} />}
                onClick={() => onConfirm(true)}
                disabled={deleting}
                className="justify-center !bg-not-worked-strong hover:!opacity-90"
              >
                {deleting ? "Borrando…" : `Sí, borrar la factura y el ${linkedKind}`}
              </Button>
              <Button
                variant="secondary"
                onClick={() => onConfirm(false)}
                disabled={deleting}
                className="justify-center"
              >
                No, borrar solo la factura (dejar el {linkedKind})
              </Button>
              <Button
                variant="secondary"
                onClick={onCancel}
                disabled={deleting}
                className="justify-center !border-0 !bg-transparent text-fg-3"
              >
                Cancelar
              </Button>
            </div>
          </>
        ) : (
          <>
            <p className="text-sm text-fg-2 mb-5">
              Se va a borrar la factura y su archivo. Esta acción no se puede
              deshacer.
            </p>
            <div className="flex gap-2">
              <Button
                variant="secondary"
                onClick={onCancel}
                disabled={deleting}
                className="flex-1 justify-center"
              >
                Cancelar
              </Button>
              <Button
                variant="ink"
                icon={<Trash2 size={15} />}
                onClick={() => onConfirm(false)}
                disabled={deleting}
                className="flex-1 justify-center !bg-not-worked-strong hover:!opacity-90"
              >
                {deleting ? "Borrando…" : "Sí, borrar"}
              </Button>
            </div>
          </>
        )}
      </div>
    </ModalShell>
  );
}
