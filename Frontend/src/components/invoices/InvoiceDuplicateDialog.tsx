import { AlertTriangle, Eye, Upload, X } from "lucide-react";
import { api } from "@/lib/api";
import type { Invoice } from "@/lib/types";
import { Amount, Button, IconButton } from "@/components/ui";
import { FILE_KIND_ICON, KindBadge, formatDate } from "./shared";

/** Aviso de duplicado EXACTO (mismo archivo). Deja ver la existente, subir
 * igual (force), o cancelar. */
export default function InvoiceDuplicateDialog({
  existing,
  uploading,
  onUploadAnyway,
  onViewExisting,
  onCancel,
}: {
  existing: Invoice;
  uploading: boolean;
  onUploadAnyway: () => void;
  onViewExisting: () => void;
  onCancel: () => void;
}) {
  const FileIcon = FILE_KIND_ICON[existing.file_kind];
  const title =
    existing.emisor_razon_social || existing.original_filename || "Comprobante";

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center p-4">
      <div onClick={onCancel} className="absolute inset-0 bg-ink/45" />
      <div className="relative w-[460px] max-w-[95vw] bg-surface rounded-lg p-6 shadow-3">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2 text-warn">
            <AlertTriangle size={20} />
            <h3 className="m-0 text-lg font-bold text-fg-1">Factura repetida</h3>
          </div>
          <IconButton icon={<X size={18} />} onClick={onCancel} ariaLabel="Cerrar" />
        </div>

        <p className="text-sm text-fg-2 mb-4">
          Este archivo es <strong>idéntico</strong> a una factura que ya subiste.
          ¿Querés subirla igual o ver la que ya tenés?
        </p>

        {/* Preview de la existente */}
        <div className="flex gap-3 bg-bg rounded-md border border-line p-3 mb-5">
          <div className="w-16 h-16 flex-none rounded-md overflow-hidden bg-bg-deep border border-line grid place-items-center">
            {existing.file_kind === "image" ? (
              <img
                src={api.invoiceFileUrl(existing.id)}
                alt={title}
                className="w-full h-full object-cover"
              />
            ) : (
              <FileIcon size={24} className="text-fg-3" />
            )}
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex items-start justify-between gap-2">
              <div className="text-sm font-bold text-fg-1 truncate">{title}</div>
              <KindBadge kind={existing.kind} />
            </div>
            <div className="text-xs text-fg-3 mt-0.5">
              Subida el {formatDate(existing.fecha_subida)}
              {existing.serie && existing.numero && (
                <> · <span className="font-mono">{existing.serie}-{existing.numero}</span></>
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
            onClick={onViewExisting}
            className="justify-center"
          >
            Ver la que ya tengo
          </Button>
          <div className="flex gap-2">
            <Button
              variant="secondary"
              onClick={onCancel}
              className="flex-1 justify-center"
            >
              Cancelar
            </Button>
            <Button
              variant="primary"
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
    </div>
  );
}
