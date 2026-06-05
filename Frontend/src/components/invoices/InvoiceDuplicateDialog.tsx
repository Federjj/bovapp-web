import { useState } from "react";
import { AlertTriangle, Eye, Link2, Upload, X } from "lucide-react";
import { api } from "@/lib/api";
import type { Invoice } from "@/lib/types";
import { Amount, Button, IconButton, ModalShell } from "@/components/ui";
import InvoicePreviewModal from "./InvoicePreviewModal";
import { FILE_KIND_ICON, KindBadge, formatDate } from "./shared";

/** Aviso de duplicado EXACTO (mismo archivo). Deja ver la existente (en un visor
 * apilado, sin perder el diálogo), subir igual (force), o cancelar.
 *
 * Si la existente NO está vinculada a un movimiento y se pasa `onUseExisting`,
 * además ofrece vincular la existente en vez de subir un duplicado nuevo. */
export default function InvoiceDuplicateDialog({
  existing,
  uploading,
  onUploadAnyway,
  onUseExisting,
  onCancel,
}: {
  existing: Invoice;
  uploading: boolean;
  onUploadAnyway: () => void;
  /** Solo aplicable si `existing` no está vinculada a ningún movimiento. */
  onUseExisting?: () => void;
  onCancel: () => void;
}) {
  const [showExisting, setShowExisting] = useState(false);
  const FileIcon = FILE_KIND_ICON[existing.file_kind];
  const title =
    existing.emisor_razon_social || existing.original_filename || "Comprobante";

  const isLinked =
    existing.expense_id != null || existing.extra_income_id != null;
  const canUseExisting = !isLinked && !!onUseExisting;
  const movementLabel = existing.expense_id != null ? "gasto" : "ingreso";

  return (
    <ModalShell open={true} onClose={onCancel} zIndex={60}>
      <div className="relative w-[460px] max-w-[95vw] bg-surface rounded-[18px] border border-line shadow-2 p-6 overflow-hidden">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-md bg-warn-bg/70 grid place-items-center shrink-0">
              <AlertTriangle size={16} className="text-warn" strokeWidth={2.4} />
            </div>
            <h3 className="m-0 text-[18px] font-bold text-ink tracking-tightest">
              Factura repetida
            </h3>
          </div>
          <IconButton
            icon={<X size={16} />}
            onClick={onCancel}
            ariaLabel="Cerrar"
            className="!w-8 !h-8 shrink-0"
          />
        </div>

        <p className="text-[13.5px] text-fg-2 mb-4 leading-relaxed">
          {isLinked ? (
            <>
              Este archivo ya está en tu base de datos, registrado como{" "}
              <strong>{movementLabel}</strong>
              {existing.linked_movement_fecha && (
                <>
                  {" "}
                  del día{" "}
                  <strong>{formatDate(existing.linked_movement_fecha)}</strong>
                </>
              )}
              .
            </>
          ) : (
            <>
              Este archivo ya está en tu base de datos, pero{" "}
              <strong>no está vinculado a ningún gasto o ingreso</strong>.
              {canUseExisting && " Puedes usar la existente o subir igual la nueva."}
            </>
          )}
        </p>

        {/* Preview de la existente */}
        <div className="flex gap-3 bg-bg-deep rounded-md border border-line-2 p-3 mb-5">
          <div className="w-16 h-16 flex-none rounded-md overflow-hidden bg-surface border border-line-2 grid place-items-center">
            {existing.file_kind === "image" ? (
              <img
                src={api.invoiceFileUrl(existing.id)}
                alt={title}
                className="w-full h-full object-cover"
              />
            ) : (
              <FileIcon size={24} className="text-fg-3" strokeWidth={2.2} />
            )}
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex items-start justify-between gap-2">
              <div className="text-[13.5px] font-bold text-fg-1 truncate">{title}</div>
              <KindBadge kind={existing.kind} />
            </div>
            <div className="text-[11px] text-fg-3 mt-0.5">
              Subida el {formatDate(existing.fecha_subida)}
              {existing.serie && existing.numero && (
                <> · <span className="font-mono tabular">{existing.serie}-{existing.numero}</span></>
              )}
            </div>
            {existing.monto_total != null && (
              <div className="mt-1">
                <Amount
                  value={existing.monto_total}
                  size="sm"
                  prefix={existing.moneda === "PEN" ? "S/" : existing.moneda}
                />
              </div>
            )}
          </div>
        </div>

        <div className="flex flex-col gap-2">
          <Button
            variant="secondary"
            icon={<Eye size={15} />}
            onClick={() => setShowExisting(true)}
            className="justify-center"
          >
            Ver la que ya tengo
          </Button>
          {canUseExisting && (
            <Button
              variant="primary"
              icon={<Link2 size={15} />}
              onClick={onUseExisting}
              disabled={uploading}
              className="justify-center"
            >
              {uploading ? "Vinculando…" : "Usar la existente"}
            </Button>
          )}
          <div className="flex gap-2">
            <Button
              variant="secondary"
              onClick={onCancel}
              className="flex-1 justify-center"
            >
              Cancelar
            </Button>
            <Button
              variant="secondary"
              icon={<Upload size={15} />}
              onClick={onUploadAnyway}
              disabled={uploading}
              className="flex-1 justify-center"
            >
              {uploading ? "Subiendo…" : "Subir igual"}
            </Button>
          </div>
        </div>
      </div>
      {/* Visor apilado de la factura existente — al cerrarlo se vuelve al diálogo. */}
      {showExisting && (
        <InvoicePreviewModal
          invoice={existing}
          onClose={() => setShowExisting(false)}
        />
      )}
    </ModalShell>
  );
}
