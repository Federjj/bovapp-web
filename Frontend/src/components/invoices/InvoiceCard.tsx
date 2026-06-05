/** InvoiceCard (Fase 13.7.B — rediseño).
 *
 * Audit findings aplicados:
 *  - rounded-[16px] → 18px (consistencia con dashboard/calendar)
 *  - Stripe izquierda con color del kind (worked/not-worked) — consistente
 *    con DayCell del calendar y items de DayDetail
 *  - Motion entrance staggered por index (lo aplica el parent vía variants)
 *  - Hover: border + shadow-glow-soft + leve scale up del thumb
 *  - Thumbnail con border refinado, bg-bg-deep
 *  - KindBadge ahora más sutil (bg-tinted/60 sin border duro)
 *  - Registrada badge: mismo lenguaje
 *  - .pressable para feedback al click
 *  - Layout más respirado: gap-3.5 entre thumb y contenido
 */
import { motion } from "framer-motion";
import { CheckCircle2 } from "lucide-react";
import { api } from "@/lib/api";
import { useReducedMotionPref } from "@/lib/useMediaQuery";
import type { Invoice } from "@/lib/types";
import { Amount } from "@/components/ui";
import { FILE_KIND_ICON, KIND_META, KindBadge, formatDate } from "./shared";

export default function InvoiceCard({
  invoice,
  busAlias,
  onClick,
  index = 0,
}: {
  invoice: Invoice;
  busAlias: string | null;
  onClick: () => void;
  /** Para stagger entrance — opcional, default 0 */
  index?: number;
}) {
  const reduce = useReducedMotionPref();
  const FileIcon = FILE_KIND_ICON[invoice.file_kind];
  const registered =
    invoice.expense_id != null || invoice.extra_income_id != null;
  const title =
    invoice.emisor_razon_social || invoice.original_filename || "Comprobante";
  const ref =
    invoice.serie && invoice.numero
      ? `${invoice.serie}-${invoice.numero}`
      : invoice.serie || invoice.numero || null;
  const kindMeta = KIND_META[invoice.kind];

  return (
    <motion.button
      initial={reduce ? { opacity: 0 } : { opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{
        duration: reduce ? 0.12 : 0.22,
        delay: reduce ? 0 : Math.min(index * 0.025, 0.3),
        ease: [0.2, 0.8, 0.2, 1],
      }}
      whileHover={reduce ? undefined : { y: -2 }}
      onClick={onClick}
      className="group pressable relative text-left bg-surface rounded-[18px] border border-line shadow-1 p-3.5 pl-4 flex gap-3.5 hover:border-brand/30 hover:shadow-glow-soft transition-all duration-200 w-full overflow-hidden"
    >
      {/* Stripe izquierda — color por kind. Consistente con DayCell del calendar. */}
      <span
        className={`absolute left-0 top-3 bottom-3 w-[3px] rounded-r-full ${kindMeta.stripe}`}
        aria-hidden
      />

      {/* Thumbnail / icono */}
      <div className="w-16 h-16 flex-none rounded-md overflow-hidden bg-bg-deep border border-line-2 grid place-items-center transition-transform duration-200 group-hover:scale-[1.03]">
        {invoice.file_kind === "image" ? (
          <img
            src={api.invoiceFileUrl(invoice.id)}
            alt={title}
            loading="lazy"
            className="w-full h-full object-cover"
          />
        ) : (
          <FileIcon size={24} className="text-fg-3" strokeWidth={2.2} />
        )}
      </div>

      {/* Contenido */}
      <div className="min-w-0 flex-1 flex flex-col gap-2">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="text-[13.5px] font-bold text-fg-1 truncate leading-tight">
              {title}
            </div>
            <div className="text-[11px] text-fg-3 mt-0.5 flex items-center gap-1.5 flex-wrap">
              {ref && <span className="font-mono tabular">{ref}</span>}
              {ref && <span className="text-line-2">·</span>}
              <span>{formatDate(invoice.fecha_factura)}</span>
            </div>
          </div>
          <KindBadge kind={invoice.kind} />
        </div>

        <div className="flex items-end justify-between gap-2 mt-auto">
          <div className="flex items-center gap-1.5 flex-wrap">
            {busAlias && (
              <span className="inline-flex items-center px-2 py-0.5 rounded-pill bg-bg-deep text-fg-2 text-[10.5px] font-mono font-bold lowercase border border-line-2">
                {busAlias}
              </span>
            )}
            {registered && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-pill bg-worked-bg/60 text-worked-strong text-[10.5px] font-bold">
                <CheckCircle2 size={10} strokeWidth={2.4} />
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
            <span className="text-[11px] text-fg-3 italic">sin monto</span>
          )}
        </div>
      </div>
    </motion.button>
  );
}
