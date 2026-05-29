import { CheckCircle2 } from "lucide-react";
import { api } from "@/lib/api";
import type { Invoice } from "@/lib/types";
import { Amount } from "@/components/ui";
import { FILE_KIND_ICON, KindBadge, formatDate } from "./shared";

export default function InvoiceCard({
  invoice,
  busAlias,
  onClick,
}: {
  invoice: Invoice;
  busAlias: string | null;
  onClick: () => void;
}) {
  const FileIcon = FILE_KIND_ICON[invoice.file_kind];
  const registered =
    invoice.expense_id != null || invoice.extra_income_id != null;
  const title =
    invoice.emisor_razon_social || invoice.original_filename || "Comprobante";
  const ref =
    invoice.serie && invoice.numero
      ? `${invoice.serie}-${invoice.numero}`
      : invoice.serie || invoice.numero || null;

  return (
    <button
      onClick={onClick}
      className="text-left bg-surface rounded-[16px] border border-line shadow-1 p-3.5 flex gap-3.5 hover:border-brand-200 hover:shadow-2 transition-all duration-150 w-full"
    >
      {/* Thumbnail / icono */}
      <div className="w-16 h-16 flex-none rounded-md overflow-hidden bg-bg-deep border border-line grid place-items-center">
        {invoice.file_kind === "image" ? (
          <img
            src={api.invoiceFileUrl(invoice.id)}
            alt={title}
            loading="lazy"
            className="w-full h-full object-cover"
          />
        ) : (
          <FileIcon size={26} className="text-fg-3" />
        )}
      </div>

      {/* Contenido */}
      <div className="min-w-0 flex-1">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="text-sm font-bold text-fg-1 truncate">{title}</div>
            <div className="text-xs text-fg-3 mt-0.5 flex items-center gap-1.5 flex-wrap">
              {ref && <span className="font-mono">{ref}</span>}
              {ref && <span className="text-line-2">·</span>}
              <span>{formatDate(invoice.fecha_factura)}</span>
            </div>
          </div>
          <KindBadge kind={invoice.kind} />
        </div>

        <div className="flex items-end justify-between gap-2 mt-2">
          <div className="flex items-center gap-1.5 flex-wrap">
            {busAlias && (
              <span className="px-2 py-0.5 rounded-pill bg-bg text-fg-2 border border-line text-[11px] font-mono font-bold lowercase">
                {busAlias}
              </span>
            )}
            {registered && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-pill bg-worked-bg text-worked-strong text-[11px] font-bold">
                <CheckCircle2 size={11} />
                Registrada
              </span>
            )}
          </div>
          {invoice.monto_total != null ? (
            <Amount
              value={invoice.monto_total}
              size="sm"
              prefix={invoice.moneda === "PEN" ? "S/" : invoice.moneda}
            />
          ) : (
            <span className="text-xs text-fg-3">sin monto</span>
          )}
        </div>
      </div>
    </button>
  );
}
