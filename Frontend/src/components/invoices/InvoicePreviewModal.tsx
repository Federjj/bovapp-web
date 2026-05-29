import { CheckCircle2, Download, X } from "lucide-react";
import { api } from "@/lib/api";
import type { Invoice } from "@/lib/types";
import { Amount, IconButton } from "@/components/ui";
import { FILE_KIND_ICON, KindBadge, formatBytes, formatDate } from "./shared";

/** Visor de SOLO LECTURA de una factura. Se usa apilado encima del detalle
 * (z más alto) para comparar un posible duplicado sin perder el borrador que
 * se está editando debajo. */
export default function InvoicePreviewModal({
  invoice,
  onClose,
}: {
  invoice: Invoice;
  onClose: () => void;
}) {
  const FileIcon = FILE_KIND_ICON[invoice.file_kind];
  const fileUrl = api.invoiceFileUrl(invoice.id);
  const linkedLabel =
    invoice.expense_id != null
      ? `gasto #${invoice.expense_id}`
      : invoice.extra_income_id != null
        ? `ingreso #${invoice.extra_income_id}`
        : null;

  const Row = ({ label, value }: { label: string; value: React.ReactNode }) => (
    <div className="flex items-center justify-between gap-3 py-1.5 border-b border-line last:border-0">
      <span className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.04em]">
        {label}
      </span>
      <span className="text-sm text-fg-1 text-right truncate">{value || "—"}</span>
    </div>
  );

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center p-4">
      <div onClick={onClose} className="absolute inset-0 bg-ink/55" />
      <div className="relative w-[820px] max-w-[95vw] max-h-[90vh] bg-surface rounded-lg shadow-3 flex flex-col overflow-hidden">
        <div className="flex items-center justify-between px-6 py-4 border-b border-line flex-none">
          <div className="flex items-center gap-2.5 min-w-0">
            <FileIcon size={18} className="text-fg-3 flex-none" />
            <h3 className="m-0 text-base font-bold truncate">
              Factura #{invoice.id} ·{" "}
              {invoice.emisor_razon_social || invoice.original_filename}
            </h3>
          </div>
          <IconButton icon={<X size={18} />} onClick={onClose} ariaLabel="Cerrar" />
        </div>

        <div className="flex-1 overflow-auto grid grid-cols-1 lg:grid-cols-2">
          {/* Preview */}
          <div className="bg-bg-deep border-b lg:border-b-0 lg:border-r border-line p-4 flex flex-col gap-3">
            <div className="flex-1 min-h-[240px] grid place-items-center rounded-md overflow-hidden bg-surface border border-line">
              {invoice.file_kind === "image" ? (
                <img
                  src={fileUrl}
                  alt={invoice.original_filename}
                  className="max-w-full max-h-[420px] object-contain"
                />
              ) : invoice.file_kind === "pdf" ? (
                <iframe
                  src={fileUrl}
                  title={invoice.original_filename}
                  className="w-full h-[420px]"
                />
              ) : (
                <div className="flex flex-col items-center gap-3 text-fg-3 p-8">
                  <FileIcon size={44} />
                  <span className="text-sm">Archivo XML (comprobante SUNAT)</span>
                </div>
              )}
            </div>
            <div className="flex items-center justify-between text-xs text-fg-3">
              <span className="truncate">
                {invoice.original_filename} · {formatBytes(invoice.file_size_bytes)}
              </span>
              <a
                href={fileUrl}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-brand hover:underline font-semibold flex-none"
              >
                <Download size={13} />
                Abrir original
              </a>
            </div>
          </div>

          {/* Datos (solo lectura) */}
          <div className="p-5 flex flex-col gap-1">
            <div className="flex items-center justify-between mb-1">
              <KindBadge kind={invoice.kind} />
              {linkedLabel && (
                <span className="inline-flex items-center gap-1 text-xs text-worked-strong font-semibold">
                  <CheckCircle2 size={13} />
                  Registrada ({linkedLabel})
                </span>
              )}
            </div>
            <Row label="Emisor" value={invoice.emisor_razon_social} />
            <Row label="RUC" value={<span className="font-mono">{invoice.emisor_ruc}</span>} />
            <Row
              label="Comprobante"
              value={
                invoice.serie && invoice.numero ? (
                  <span className="font-mono">
                    {invoice.serie}-{invoice.numero}
                  </span>
                ) : null
              }
            />
            <Row label="Fecha factura" value={formatDate(invoice.fecha_factura)} />
            <Row label="Fecha de subida" value={formatDate(invoice.fecha_subida)} />
            <Row
              label="Monto"
              value={
                invoice.monto_total != null ? (
                  <Amount
                    value={invoice.monto_total}
                    size="sm"
                    prefix={invoice.moneda === "PEN" ? "S/" : invoice.moneda}
                  />
                ) : null
              }
            />
            {invoice.descripcion && (
              <Row label="Descripción" value={invoice.descripcion} />
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
