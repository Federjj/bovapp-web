/** GastosPage (Fase 13.8 — rediseño).
 *
 * Lenguaje consistente con Facturas / Dashboard / Calendar:
 *  - Error banners con AlertCircle + tinted + AnimatePresence
 *  - Mini-stats con eyebrows + dividers reales
 *  - Empty state con orb pulsando + tipografía refinada
 *  - GastoRow: stripe izquierda por scope, chips refinados,
 *    motion entrance staggered, hover sutil con glow
 */
import { useMemo, useRef, useState, type ChangeEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import {
  AlertCircle,
  Coins,
  Loader2,
  Receipt,
  Upload,
} from "lucide-react";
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
  const [openInvoiceId, setOpenInvoiceId] = useState<number | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [attachTarget, setAttachTarget] = useState<number | null>(null);
  const [attachError, setAttachError] = useState<string | null>(null);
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
      if (res.duplicate_of && !res.invoice) {
        setPendingAttach({ expenseId: vars.expenseId, file: vars.file });
        setDupExisting(res.duplicate_of);
        return;
      }
      setAttachError(null);
      setPendingAttach(null);
      setDupExisting(null);
      queryClient.invalidateQueries({ queryKey: ["expenses"] });
      if (res.invoice) setOpenInvoiceId(res.invoice.id);
    },
    onError: (e: Error) => setAttachError(e.message),
  });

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

      <div className="flex-1 p-4 sm:p-5 lg:p-7 overflow-auto flex flex-col gap-4 sm:gap-5">
        <GastoFilters filters={filters} onChange={setFilters} />

        {/* Error banners con AlertCircle + AnimatePresence */}
        <AnimatePresence>
          {query.error && (
            <motion.div
              initial={{ opacity: 0, y: -4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.2 }}
              className="flex items-start gap-2.5 px-4 py-3 rounded-md bg-not-worked-bg/60 border border-not-worked/30 text-[13px] text-not-worked-strong"
            >
              <AlertCircle size={16} className="shrink-0 mt-0.5" />
              <span className="flex-1 leading-snug">
                Error cargando los gastos: {(query.error as Error).message}
              </span>
            </motion.div>
          )}
          {attachError && (
            <motion.div
              initial={{ opacity: 0, y: -4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.2 }}
              className="flex items-start gap-2.5 px-4 py-3 rounded-md bg-not-worked-bg/60 border border-not-worked/30 text-[13px] text-not-worked-strong"
            >
              <AlertCircle size={16} className="shrink-0 mt-0.5" />
              <span className="flex-1 leading-snug">
                No se pudo subir la factura: {attachError}
              </span>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Mini-stats con eyebrows + dividers */}
        {items.length > 0 && (
          <motion.div
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.22 }}
            className="flex flex-wrap items-center gap-x-5 gap-y-2 px-1"
          >
            <MiniStat
              eyebrow="Gastos"
              value={String(items.length)}
              colorClass="text-ink"
            />
            <Divider />
            <MiniStat
              eyebrow="Total"
              value={formatSoles(totals.total)}
              colorClass="text-not-worked-strong"
            />
            <Divider />
            <MiniStat
              eyebrow="Con factura"
              value={`${totals.conFactura}/${items.length}`}
              colorClass="text-fg-2"
            />
          </motion.div>
        )}

        {query.isLoading ? (
          <div className="bg-surface rounded-[18px] border border-line p-10 text-center text-fg-3 italic">
            Cargando gastos…
          </div>
        ) : items.length === 0 ? (
          <EmptyState hasFilters={hasActiveFilters} />
        ) : (
          <div className="flex flex-col gap-2">
            {items.map((e, i) => (
              <GastoRow
                key={e.id}
                gasto={e}
                index={i}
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
            queryClient.invalidateQueries({ queryKey: ["expenses"] });
          }}
        />
      )}

      {dupExisting && pendingAttach && (
        <InvoiceDuplicateDialog
          existing={dupExisting}
          uploading={attachMutation.isPending || useExistingMutation.isPending}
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

/* ============================================================
 * Sub-componentes
 * ============================================================ */

function MiniStat({
  eyebrow,
  value,
  colorClass = "text-ink",
}: {
  eyebrow: string;
  value: string;
  colorClass?: string;
}) {
  return (
    <div className="flex flex-col leading-tight">
      <span className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em]">
        {eyebrow}
      </span>
      <span className={`font-mono tabular font-bold text-[15px] mt-0.5 ${colorClass}`}>
        {value}
      </span>
    </div>
  );
}

function Divider() {
  return <span className="w-px h-7 bg-line-2 self-center" aria-hidden />;
}

function EmptyState({ hasFilters }: { hasFilters: boolean }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.32, ease: [0.2, 0.8, 0.2, 1] }}
      className="bg-surface rounded-[18px] border border-line shadow-1 p-8 sm:p-12 flex flex-col items-center gap-4 text-center"
    >
      <div className="relative w-16 h-16">
        <span
          className="absolute inset-0 rounded-full animate-brand-pulse"
          style={{
            background:
              "radial-gradient(circle, rgb(20 82 94 / 0.18) 0%, transparent 70%)",
          }}
          aria-hidden
        />
        <div className="relative w-full h-full rounded-full bg-brand-50 border border-brand/15 grid place-items-center text-brand">
          <Coins size={28} strokeWidth={2.2} />
        </div>
      </div>
      <div>
        <div className="text-[18px] font-bold text-ink tracking-tightest">
          {hasFilters
            ? "No hay gastos con esos filtros"
            : "Todavía no hay gastos registrados"}
        </div>
        <div className="text-[13.5px] text-fg-3 mt-1.5 max-w-md leading-snug">
          Los gastos se registran desde el chat, el calendario o al subir una
          factura. Una vez creados, vas a verlos acá listados con filtros y totales.
        </div>
      </div>
    </motion.div>
  );
}

/* ============================================================
 * GastoRow — fila individual
 * ============================================================ */

function GastoRow({
  gasto: e,
  index = 0,
  onOpenInvoice,
  onUploadInvoice,
  onDropFile,
  uploading,
}: {
  gasto: ExpenseListItem;
  index?: number;
  onOpenInvoice: (id: number) => void;
  onUploadInvoice: (expenseId: number) => void;
  onDropFile: (expenseId: number, file: File) => void;
  uploading: boolean;
}) {
  const scopeMeta = SCOPE_META[e.scope];
  const isShared = e.scope === "varios_buses" || e.scope === "todos_los_buses";

  const canAccept = e.invoice_id == null && !uploading;
  const { over: dragOver, handlers: dropHandlers } = useFileDrop((file) => {
    if (canAccept) onDropFile(e.id, file);
  });

  return (
    <motion.div
      initial={{ opacity: 0, y: 4 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{
        duration: 0.2,
        delay: Math.min(index * 0.02, 0.3),
        ease: [0.2, 0.8, 0.2, 1],
      }}
      {...(canAccept ? dropHandlers : {})}
      // En mobile el row pasa a column: main info arriba, footer
      // (button factura + monto) abajo. En sm+ vuelve a ser row con
      // todo alineado vertical en el centro.
      className={`relative bg-surface rounded-[14px] border shadow-1 p-3.5 pl-4 flex flex-col sm:flex-row sm:items-center gap-2.5 sm:gap-3 transition-all duration-150 hover:shadow-glow-soft ${
        dragOver && canAccept
          ? "border-brand border-dashed bg-brand-50/60"
          : "border-line hover:border-brand/20"
      }`}
    >
      {/* Stripe izquierda por scope */}
      <span
        className={`absolute left-0 top-3 bottom-3 w-[3px] rounded-r-full ${scopeMeta.stripe}`}
        aria-hidden
      />

      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-[13.5px] font-bold text-fg-1 truncate">
            {e.descripcion}
          </span>
          <span className="px-2 py-0.5 rounded-pill bg-bg-deep border border-line-2 text-[10.5px] font-semibold text-fg-2">
            {CATEGORY_LABELS[e.categoria]}
          </span>
          <span
            className={`px-2 py-0.5 rounded-pill text-[10.5px] font-bold ${scopeMeta.badge}`}
          >
            {scopeMeta.label}
          </span>
        </div>
        <div className="flex items-center gap-1.5 flex-wrap mt-1.5 text-[11px] text-fg-3">
          <span className="font-medium">{formatDate(e.fecha)}</span>
          {/* Bus (un_bus) */}
          {e.scope === "un_bus" && e.bus_alias && (
            <span className="px-1.5 py-0.5 rounded bg-bg-deep border border-line-2 font-mono font-bold lowercase text-fg-2">
              {e.bus_alias}
            </span>
          )}
          {/* Repartos (compartidos) */}
          {isShared &&
            e.buses.map((b) => (
              <span
                key={b.bus_id}
                className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-bg-deep border border-line-2 font-mono text-fg-2"
              >
                <span className="font-bold lowercase">
                  {b.alias ?? `#${b.bus_id}`}
                </span>{" "}
                <span className="tabular">{formatSoles(b.monto_parte)}</span>
              </span>
            ))}
        </div>
      </div>

      {/* Footer del row con button factura + monto.
          En mobile: fila propia con justify-between (botón a la izquierda,
          monto a la derecha). En sm+ contents se inlinean con el main info. */}
      <div className="flex items-center justify-between sm:justify-end gap-2 sm:gap-3 sm:contents">
        {e.invoice_id != null ? (
          <button
            onClick={() => onOpenInvoice(e.invoice_id as number)}
            title="Ver la factura vinculada"
            className="pressable inline-flex items-center gap-1.5 px-2.5 h-8 rounded-pill bg-brand-50/60 text-brand text-[12px] font-semibold hover:bg-brand-50 transition-colors flex-none"
          >
            <Receipt size={12} strokeWidth={2.4} />
            Ver factura
          </button>
        ) : (
          <button
            onClick={() => onUploadInvoice(e.id)}
            disabled={uploading}
            title="Subir una factura y vincularla a este gasto"
            className="pressable inline-flex items-center gap-1.5 px-2.5 h-8 rounded-pill bg-bg-deep border border-line-2 text-fg-3 text-[12px] font-semibold hover:text-brand hover:border-brand/30 disabled:opacity-50 transition-colors flex-none"
          >
            {uploading ? (
              <Loader2 size={12} className="animate-spin" />
            ) : (
              <Upload size={12} strokeWidth={2.4} />
            )}
            {uploading ? "Subiendo…" : "Subir factura"}
          </button>
        )}

        <div className="flex-none text-right min-w-[90px]">
          <Amount value={e.monto} size="sm" />
        </div>
      </div>
    </motion.div>
  );
}
