import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Download,
  Receipt,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import type { Invoice } from "@/lib/types";
import { Amount, IconButton, ModalShell } from "@/components/ui";
import Tooltip from "@/components/Tooltip";
import MovementQuickViewModal from "./MovementQuickViewModal";
import {
  FILE_KIND_ICON,
  KindBadge,
  formatBytes,
  formatDate,
  invoiceLabel,
} from "./shared";

/** Visor de SOLO LECTURA de una factura. Se usa apilado encima del detalle
 * (z más alto) para comparar un posible duplicado sin perder el borrador que
 * se está editando debajo.
 *
 * Si la factura tiene posibles duplicados en la BD (mismo archivo o
 * RUC+serie+número) muestra un aviso arriba; al cliquearlos se navega entre
 * ellos dentro del mismo visor. */
export default function InvoicePreviewModal({
  invoice: invoiceProp,
  onClose,
  zIndex = 60,
  /** @deprecated usar `zIndex` numérico — se mantiene para callers viejos. */
  zClass,
}: {
  invoice: Invoice;
  onClose: () => void;
  /** Para apilar por encima de otros modales (default 60). */
  zIndex?: number;
  /** Compat legacy: si viene "z-[N]" lo parseamos a number. */
  zClass?: string;
}) {
  // Compat: si vinieron como zClass="z-[100]" lo parseamos a 100.
  const effectiveZ = zClass
    ? Number(zClass.match(/\d+/)?.[0] ?? zIndex)
    : zIndex;
  // Estado interno: permite navegar entre duplicados sin cerrar el modal.
  const [invoice, setInvoice] = useState<Invoice>(invoiceProp);
  useEffect(() => {
    setInvoice(invoiceProp);
  }, [invoiceProp]);

  const dupesQuery = useQuery({
    queryKey: ["invoice-dupes", invoice.id],
    queryFn: () => api.getInvoiceDuplicates(invoice.id),
    staleTime: 0,
  });
  const dupes = dupesQuery.data ?? [];

  // Indicador visual: estamos viendo una factura DISTINTA a la que abrió el
  // modal (el usuario navegó a un duplicado).
  const isShowingDup = invoice.id !== invoiceProp.id;
  // Quick-view del movimiento vinculado al clickear el chip "Registrada".
  const [viewMovement, setViewMovement] = useState<
    { kind: "gasto" | "ingreso"; id: number } | null
  >(null);
  const linkedMovementId = invoice.expense_id ?? invoice.extra_income_id ?? null;
  const FileIcon = FILE_KIND_ICON[invoice.file_kind];
  const fileUrl = api.invoiceFileUrl(invoice.id);
  const linkedKind: "gasto" | "ingreso" | null =
    invoice.expense_id != null
      ? "gasto"
      : invoice.extra_income_id != null
        ? "ingreso"
        : null;
  const linkedTitle =
    invoice.expense_id != null
      ? `Gasto #${invoice.expense_id}`
      : invoice.extra_income_id != null
        ? `Ingreso #${invoice.extra_income_id}`
        : "";

  const Row = ({ label, value }: { label: string; value: React.ReactNode }) => (
    <div className="flex items-center justify-between gap-3 py-1.5 border-b border-line last:border-0">
      <span className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.04em]">
        {label}
      </span>
      <span className="text-sm text-fg-1 text-right truncate">{value || "—"}</span>
    </div>
  );

  return (
    <ModalShell open={true} onClose={onClose} zIndex={effectiveZ}>
      <div
        className={`relative w-[820px] max-w-[95vw] max-h-[90vh] bg-surface rounded-[18px] border border-line shadow-2 flex flex-col overflow-hidden ${
          isShowingDup ? "ring-2 ring-warn/60" : ""
        }`}
      >
        <div
          className={`flex items-center justify-between px-6 py-4 border-b border-line/40 flex-none ${
            isShowingDup ? "bg-warn-bg/60" : ""
          }`}
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <FileIcon size={18} className="text-fg-3 flex-none" />
            <h3
              className="m-0 text-base font-bold truncate"
              title={`Factura #${invoice.id}`}
            >
              Factura {invoiceLabel(invoice)} ·{" "}
              {invoice.emisor_razon_social || invoice.original_filename}
            </h3>
          </div>
          <IconButton icon={<X size={18} />} onClick={onClose} ariaLabel="Cerrar" />
        </div>

        {isShowingDup && (
          <div className="px-6 py-2.5 bg-warn-bg/40 border-b border-warn/40 flex items-center justify-between gap-3 flex-none">
            <span className="inline-flex items-center gap-1.5 text-xs font-bold text-warn uppercase tracking-[0.05em]">
              <AlertTriangle size={13} />
              Viendo duplicada
            </span>
            <button
              onClick={() => setInvoice(invoiceProp)}
              className="inline-flex items-center gap-1 text-xs font-semibold text-brand hover:underline"
            >
              <ArrowLeft size={13} />
              Volver a factura {invoiceLabel(invoiceProp)}
            </button>
          </div>
        )}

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
            {dupes.length > 0 && (
              <div className="bg-warn-bg/70 border border-warn/30 rounded-md p-3 mb-2 flex flex-col gap-1.5">
                <div className="flex items-start gap-2 text-[12.5px] text-fg-2 leading-snug">
                  <AlertTriangle
                    size={13}
                    className="text-warn flex-none mt-0.5"
                    strokeWidth={2.4}
                  />
                  <span>
                    <strong className="font-bold text-fg-1">
                      Esta factura ya fue subida antes.
                    </strong>{" "}
                    {dupes.length === 1
                      ? "Hay 1 versión más antigua:"
                      : `Hay ${dupes.length} versiones más antiguas:`}
                  </span>
                </div>
                {dupes.map((d) => {
                  const reg =
                    d.expense_id != null || d.extra_income_id != null;
                  const kind =
                    d.expense_id != null
                      ? "gasto"
                      : d.extra_income_id != null
                        ? "ingreso"
                        : null;
                  const status = reg
                    ? kind && d.linked_movement_fecha
                      ? `registrada como ${kind} del ${formatDate(d.linked_movement_fecha)}`
                      : `registrada como ${kind ?? "movimiento"}`
                    : "sin vincular";
                  return (
                    <Tooltip
                      key={d.id}
                      label={`Cambiar el visor a la factura #${d.id}`}
                      side="top"
                    >
                      <button
                        onClick={() => setInvoice(d)}
                        className="pressable text-left inline-flex items-start gap-2 text-[12px] text-brand hover:underline font-semibold"
                      >
                        <Receipt size={12} className="mt-0.5 flex-none" strokeWidth={2.2} />
                        <span>
                          Ver factura {invoiceLabel(d)} — {status}
                        </span>
                      </button>
                    </Tooltip>
                  );
                })}
              </div>
            )}
            <div className="flex items-center justify-between mb-1">
              <KindBadge kind={invoice.kind} />
              {linkedKind && linkedMovementId != null && (
                <Tooltip
                  label={`Ver detalle del ${linkedTitle.toLowerCase()}`}
                  side="top"
                >
                  <button
                    onClick={() =>
                      setViewMovement({ kind: linkedKind, id: linkedMovementId })
                    }
                    className="pressable inline-flex items-center gap-1 text-[12px] text-worked-strong font-semibold hover:underline"
                  >
                    <CheckCircle2 size={13} strokeWidth={2.2} />
                    Registrada como {linkedKind}
                  </button>
                </Tooltip>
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
      {viewMovement && (
        <MovementQuickViewModal
          kind={viewMovement.kind}
          movementId={viewMovement.id}
          zIndex={110}
          onClose={() => setViewMovement(null)}
        />
      )}
    </ModalShell>
  );
}
