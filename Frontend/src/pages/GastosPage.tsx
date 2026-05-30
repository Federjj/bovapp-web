import { useMemo, useRef, useState, type ChangeEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Coins, Loader2, Receipt, Upload } from "lucide-react";
import { api } from "@/lib/api";
import type { ExpenseListFilters, ExpenseListItem, Invoice } from "@/lib/types";
import { useFileDrop } from "@/lib/useFileDrop";
import { formatSoles } from "@/lib/format";
import TopBar from "@/components/TopBar";
import { Amount } from "@/components/ui";
import { CATEGORY_LABELS, formatDate } from "@/components/invoices/shared";
import { SCOPE_META } from "@/components/gastos/shared";
import GastoFilters from "@/components/gastos/GastoFilters";
import InvoiceDetailModal from "@/components/invoices/InvoiceDetailModal";
import InvoiceDuplicateDialog from "@/components/invoices/InvoiceDuplicateDialog";

const ATTACH_ACCEPT =
  "image/*,.jpg,.jpeg,.png,.webp,.heic,.heif,application/pdf,.pdf," +
  "application/xml,text/xml,.xml";

export default function GastosPage() {
  const queryClient = useQueryClient();
  const [filters, setFilters] = useState<ExpenseListFilters>({});
  // Factura abierta en el preview modal (al tocar "Ver factura").
  const [openInvoiceId, setOpenInvoiceId] = useState<number | null>(null);
  // Subir factura a un gasto existente.
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [attachTarget, setAttachTarget] = useState<number | null>(null);
  const [attachError, setAttachError] = useState<string | null>(null);
  // Duplicado exacto al subir (guardamos para reintentar con "Subir igual").
  const [dupExisting, setDupExisting] = useState<Invoice | null>(null);
  const [pendingAttach, setPendingAttach] = useState<{
    expenseId: number;
    file: File;
  } | null>(null);

  const query = useQuery({
    queryKey: ["expenses", "list", filters],
    queryFn: () => api.listExpenses(filters),
  });
  const items = query.data ?? [];

  const invoiceQuery = useQuery({
    queryKey: ["invoice", openInvoiceId],
    queryFn: () => api.getInvoice(openInvoiceId as number),
    enabled: openInvoiceId != null,
  });

  const attachMutation = useMutation({
    mutationFn: (vars: { expenseId: number; file: File; force?: boolean }) =>
      api.attachInvoiceToExpense(vars.expenseId, vars.file, { force: vars.force }),
    onSuccess: (res, vars) => {
      // Duplicado exacto: avisar antes de crear.
      if (res.duplicate_of && !res.invoice) {
        setPendingAttach({ expenseId: vars.expenseId, file: vars.file });
        setDupExisting(res.duplicate_of);
        return;
      }
      setAttachError(null);
      setPendingAttach(null);
      setDupExisting(null);
      queryClient.invalidateQueries({ queryKey: ["expenses"] });
      // Abrimos el preview para que revise/edite los datos del comprobante.
      if (res.invoice) setOpenInvoiceId(res.invoice.id);
    },
    onError: (e: Error) => setAttachError(e.message),
  });

  // Vincular una factura ya existente (sin movimiento) en vez de subir un duplicado.
  const useExistingMutation = useMutation({
    mutationFn: (vars: { invoiceId: number; expenseId: number }) =>
      api.linkInvoiceToExpense(vars.invoiceId, vars.expenseId),
    onSuccess: (invoice) => {
      setAttachError(null);
      setDupExisting(null);
      setPendingAttach(null);
      queryClient.invalidateQueries({ queryKey: ["expenses"] });
      setOpenInvoiceId(invoice.id);
    },
    onError: (e: Error) => setAttachError(e.message),
  });

  const onPickFile = (ev: ChangeEvent<HTMLInputElement>) => {
    const file = ev.target.files?.[0];
    const target = attachTarget;
    ev.target.value = "";
    setAttachTarget(null);
    if (file && target != null) {
      attachMutation.mutate({ expenseId: target, file });
    }
  };

  const totals = useMemo(() => {
    let total = 0;
    let conFactura = 0;
    for (const e of items) {
      total += Number(e.monto);
      if (e.invoice_id != null) conFactura += 1;
    }
    return { total, conFactura };
  }, [items]);

  const hasActiveFilters = Object.values(filters).some((v) =>
    Array.isArray(v) ? v.length > 0 : v !== null && v !== undefined && v !== ""
  );

  return (
    <>
      <input
        ref={fileInputRef}
        type="file"
        accept={ATTACH_ACCEPT}
        onChange={onPickFile}
        className="hidden"
      />
      <TopBar title="Gastos" eyebrow="Registrados" />

      <div className="flex-1 p-7 overflow-auto flex flex-col gap-5">
        <GastoFilters filters={filters} onChange={setFilters} />

        {query.error && (
          <div className="bg-not-worked-bg border border-not-worked text-not-worked-strong rounded-md p-4 text-sm">
            Error cargando los gastos: {(query.error as Error).message}
          </div>
        )}
        {attachError && (
          <div className="bg-not-worked-bg border border-not-worked text-not-worked-strong rounded-md p-4 text-sm">
            No se pudo subir la factura: {attachError}
          </div>
        )}

        {/* KPIs */}
        {items.length > 0 && (
          <div className="flex flex-wrap items-center gap-x-6 gap-y-1 text-sm text-fg-2 px-1">
            <span className="font-semibold">
              {items.length} gasto{items.length !== 1 ? "s" : ""}
            </span>
            <span>
              Total:{" "}
              <span className="font-mono font-bold text-not-worked-strong">
                {formatSoles(totals.total)}
              </span>
            </span>
            <span className="text-fg-3">
              {totals.conFactura} con factura · {items.length - totals.conFactura} sin
              factura
            </span>
          </div>
        )}

        {query.isLoading ? (
          <div className="bg-surface rounded-[16px] border border-line p-10 text-center text-fg-3">
            Cargando gastos…
          </div>
        ) : items.length === 0 ? (
          <div className="bg-surface rounded-[16px] border border-line shadow-1 p-12 flex flex-col items-center gap-3 text-center">
            <div className="w-16 h-16 rounded-full bg-brand-50 grid place-items-center text-brand">
              <Coins size={30} />
            </div>
            <div className="text-lg font-bold text-fg-1">
              {hasActiveFilters
                ? "No hay gastos con esos filtros"
                : "Todavía no hay gastos registrados"}
            </div>
            <div className="text-sm text-fg-3 max-w-md">
              Los gastos se registran desde el chat, el calendario o al registrar una
              factura.
            </div>
          </div>
        ) : (
          <div className="flex flex-col gap-2">
            {items.map((e) => (
              <GastoRow
                key={e.id}
                gasto={e}
                onOpenInvoice={setOpenInvoiceId}
                onUploadInvoice={(id) => {
                  setAttachError(null);
                  setAttachTarget(id);
                  fileInputRef.current?.click();
                }}
                onDropFile={(id, file) => {
                  setAttachError(null);
                  attachMutation.mutate({ expenseId: id, file });
                }}
                uploading={
                  attachMutation.isPending &&
                  attachMutation.variables?.expenseId === e.id
                }
              />
            ))}
          </div>
        )}
      </div>

      {openInvoiceId != null && invoiceQuery.data && (
        <InvoiceDetailModal
          key={invoiceQuery.data.id}
          invoice={invoiceQuery.data}
          discardDraftOnClose={false}
          onClose={() => {
            setOpenInvoiceId(null);
            // El movimiento vinculado pudo cambiar desde el modal.
            queryClient.invalidateQueries({ queryKey: ["expenses"] });
          }}
        />
      )}

      {dupExisting && pendingAttach && (
        <InvoiceDuplicateDialog
          existing={dupExisting}
          uploading={
            attachMutation.isPending || useExistingMutation.isPending
          }
          onUploadAnyway={() =>
            attachMutation.mutate({ ...pendingAttach, force: true })
          }
          onUseExisting={() =>
            useExistingMutation.mutate({
              invoiceId: dupExisting.id,
              expenseId: pendingAttach.expenseId,
            })
          }
          onCancel={() => {
            setDupExisting(null);
            setPendingAttach(null);
          }}
        />
      )}
    </>
  );
}

function GastoRow({
  gasto: e,
  onOpenInvoice,
  onUploadInvoice,
  onDropFile,
  uploading,
}: {
  gasto: ExpenseListItem;
  onOpenInvoice: (id: number) => void;
  onUploadInvoice: (expenseId: number) => void;
  /** Solo se invoca si el gasto aún NO tiene factura. */
  onDropFile: (expenseId: number, file: File) => void;
  uploading: boolean;
}) {
  const scopeMeta = SCOPE_META[e.scope];
  const isShared = e.scope === "varios_buses" || e.scope === "todos_los_buses";

  // Drag & drop solo si la fila no tiene factura vinculada.
  const canAccept = e.invoice_id == null && !uploading;
  const { over: dragOver, handlers: dropHandlers } = useFileDrop((file) => {
    if (canAccept) onDropFile(e.id, file);
  });

  return (
    <div
      {...(canAccept ? dropHandlers : {})}
      className={`bg-surface rounded-[14px] border shadow-1 p-3.5 flex items-center gap-3 transition-colors ${
        dragOver && canAccept
          ? "border-brand border-dashed bg-brand-50"
          : "border-line"
      }`}
    >
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-sm font-bold text-fg-1 truncate">
            {e.descripcion}
          </span>
          <span className="px-2 py-0.5 rounded-pill bg-bg border border-line text-[11px] font-semibold text-fg-2">
            {CATEGORY_LABELS[e.categoria]}
          </span>
          <span
            className={`px-2 py-0.5 rounded-pill text-[11px] font-bold ${scopeMeta.badge}`}
          >
            {scopeMeta.label}
          </span>
        </div>
        <div className="flex items-center gap-1.5 flex-wrap mt-1 text-xs text-fg-3">
          <span>{formatDate(e.fecha)}</span>
          {/* Bus (un_bus) */}
          {e.scope === "un_bus" && e.bus_alias && (
            <span className="px-1.5 py-0.5 rounded bg-bg border border-line font-mono font-bold lowercase text-fg-2">
              {e.bus_alias}
            </span>
          )}
          {/* Repartos (compartidos) */}
          {isShared &&
            e.buses.map((b) => (
              <span
                key={b.bus_id}
                className="px-1.5 py-0.5 rounded bg-bg border border-line font-mono text-fg-2"
              >
                <span className="font-bold lowercase">{b.alias ?? `#${b.bus_id}`}</span>{" "}
                {formatSoles(b.monto_parte)}
              </span>
            ))}
        </div>
      </div>

      {/* Factura */}
      {e.invoice_id != null ? (
        <button
          onClick={() => onOpenInvoice(e.invoice_id as number)}
          title="Ver la factura vinculada"
          className="inline-flex items-center gap-1 text-xs font-semibold text-brand hover:underline flex-none"
        >
          <Receipt size={13} />
          Ver factura
        </button>
      ) : (
        <button
          onClick={() => onUploadInvoice(e.id)}
          disabled={uploading}
          title="Subir una factura y vincularla a este gasto"
          className="inline-flex items-center gap-1 text-xs font-semibold text-fg-3 hover:text-brand disabled:opacity-50 flex-none"
        >
          {uploading ? (
            <Loader2 size={13} className="animate-spin" />
          ) : (
            <Upload size={13} />
          )}
          {uploading ? "Subiendo…" : "Subir factura"}
        </button>
      )}

      <div className="flex-none text-right min-w-[90px]">
        <Amount value={e.monto} size="sm" />
      </div>
    </div>
  );
}
