import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, CheckCircle2, Loader2, Pencil, Receipt } from "lucide-react";
import { api } from "@/lib/api";
import { Amount, Button } from "@/components/ui";
import InvoiceDetailModal from "@/components/invoices/InvoiceDetailModal";
import {
  FILE_KIND_ICON,
  KindBadge,
  formatDate,
} from "@/components/invoices/shared";

/** Tarjeta interactiva que aparece en el chat cuando Sia procesó una factura
 * (tool `process_invoice`). Muestra el resumen + botones de acción que reutilizan
 * el `InvoiceDetailModal` para registrar/editar. */
export default function InvoiceChatCard({
  invoiceId,
  sugerenciaCategoria,
  notasOcr,
}: {
  invoiceId: number;
  sugerenciaCategoria?: string | null;
  notasOcr?: string | null;
}) {
  const queryClient = useQueryClient();
  const [modalOpen, setModalOpen] = useState(false);

  const invQuery = useQuery({
    queryKey: ["invoice", invoiceId],
    queryFn: () => api.getInvoice(invoiceId),
    // Un 404 no se arregla reintentando (se borró o se movió a Documentos).
    retry: (count, e) => !e.message.startsWith("404") && count < 3,
  });
  // Tras un 404 react-query conserva la data vieja: sin esto la card seguía
  // mostrando la factura (con botones) aunque ya se movió a Documentos.
  const gone = invQuery.isError && invQuery.error.message.startsWith("404");
  const inv = gone ? undefined : invQuery.data;

  const saveMutation = useMutation({
    mutationFn: () => api.updateInvoice(invoiceId, { guardada: true }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["invoice", invoiceId] });
      queryClient.invalidateQueries({ queryKey: ["invoices"] });
    },
  });

  if (invQuery.isLoading) {
    return (
      <div className="bg-surface rounded-[14px] border border-line shadow-1 p-3 w-full max-w-[420px] flex items-center gap-2 text-sm text-fg-3">
        <Loader2 size={15} className="animate-spin" /> Leyendo la factura…
      </div>
    );
  }
  if (!inv) {
    return (
      <div className="bg-surface rounded-[14px] border border-line shadow-1 p-3 w-full max-w-[420px] text-sm text-fg-3">
        <Receipt size={15} className="inline mr-1" />
        No pude cargar la factura #{invoiceId} (puede haber sido borrada).
      </div>
    );
  }

  const FileIcon = FILE_KIND_ICON[inv.file_kind];
  const registered = inv.expense_id != null || inv.extra_income_id != null;
  const linkedLabel =
    inv.expense_id != null
      ? `gasto #${inv.expense_id}`
      : inv.extra_income_id != null
        ? `ingreso #${inv.extra_income_id}`
        : null;
  const regVerb = inv.kind === "ingreso" ? "ingreso" : "gasto";
  const title = inv.emisor_razon_social || inv.original_filename;

  return (
    <div className="bg-surface rounded-[14px] border border-line shadow-1 p-3 w-full max-w-[420px] flex flex-col gap-3">
      <div className="flex gap-3">
        <div className="w-14 h-14 flex-none rounded-md overflow-hidden bg-bg-deep border border-line grid place-items-center">
          {inv.file_kind === "image" ? (
            <img
              src={api.invoiceFileUrl(inv.id)}
              alt=""
              className="w-full h-full object-cover"
            />
          ) : (
            <FileIcon size={22} className="text-fg-3" />
          )}
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <div className="text-sm font-bold text-fg-1 truncate">{title}</div>
            <KindBadge kind={inv.kind} />
          </div>
          <div className="text-xs text-fg-3 mt-0.5">
            {inv.serie && inv.numero && (
              <span className="font-mono">
                {inv.serie}-{inv.numero} ·{" "}
              </span>
            )}
            {formatDate(inv.fecha_factura)}
          </div>
          {inv.monto_total != null && (
            <div className="mt-1">
              <Amount
                value={inv.monto_total}
                size="sm"
                prefix={inv.moneda === "PEN" ? "S/" : inv.moneda}
              />
            </div>
          )}
        </div>
      </div>

      {notasOcr && (
        <div className="text-[11px] text-fg-3 italic">Nota del OCR: {notasOcr}</div>
      )}

      {registered ? (
        <div className="flex items-center justify-between gap-2 border-t border-line pt-2.5">
          <span className="inline-flex items-center gap-1.5 text-xs text-worked-strong font-semibold">
            <CheckCircle2 size={14} /> Registrada ({linkedLabel})
          </span>
          <button
            onClick={() => setModalOpen(true)}
            className="text-xs font-semibold text-brand hover:underline"
          >
            Ver detalle
          </button>
        </div>
      ) : (
        <div className="flex flex-wrap gap-2 border-t border-line pt-2.5">
          <Button
            variant="primary"
            icon={<CheckCircle2 size={14} />}
            onClick={() => setModalOpen(true)}
            className="!h-9"
          >
            Registrar {regVerb}
          </Button>
          <Button
            variant="secondary"
            icon={
              saveMutation.isPending ? (
                <Loader2 size={14} className="animate-spin" />
              ) : (
                <Archive size={14} />
              )
            }
            onClick={() => saveMutation.mutate()}
            disabled={saveMutation.isPending || inv.guardada}
            className="!h-9"
          >
            {inv.guardada
              ? "Guardada"
              : saveMutation.isPending
                ? "Guardando…"
                : "Solo guardar"}
          </Button>
          <Button
            variant="secondary"
            icon={<Pencil size={14} />}
            onClick={() => setModalOpen(true)}
            className="!h-9"
          >
            Ver y editar
          </Button>
        </div>
      )}

      {modalOpen && (
        <InvoiceDetailModal
          invoice={inv}
          ocr={{
            sugerencia_categoria: sugerenciaCategoria ?? null,
            notas_ocr: notasOcr ?? null,
            warning: null,
          }}
          discardDraftOnClose={false}
          onClose={() => {
            setModalOpen(false);
            queryClient.invalidateQueries({ queryKey: ["invoice", invoiceId] });
          }}
        />
      )}
    </div>
  );
}
