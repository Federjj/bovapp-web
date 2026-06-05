import { useMemo, useRef, useState, type ChangeEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { AlertCircle, AlertTriangle, Loader2, Receipt, Upload, X } from "lucide-react";
import { api } from "@/lib/api";
import type { Invoice, InvoiceListFilters } from "@/lib/types";
import { useFileDrop } from "@/lib/useFileDrop";
import TopBar from "@/components/TopBar";
import { Button, IconButton, ModalShell } from "@/components/ui";
import InvoiceFilters from "@/components/invoices/InvoiceFilters";
import InvoiceCard from "@/components/invoices/InvoiceCard";
import InvoiceDetailModal from "@/components/invoices/InvoiceDetailModal";
import InvoiceDuplicateDialog from "@/components/invoices/InvoiceDuplicateDialog";
import { formatSoles } from "@/lib/format";

interface OcrHints {
  sugerencia_categoria: string | null;
  notas_ocr: string | null;
  warning: string | null;
}

interface Selection {
  invoice: Invoice;
  ocr: OcrHints | null;
  possibleDuplicates: Invoice[];
}

interface DupState {
  existing: Invoice;
  file: File;
}

const ACCEPT =
  "image/*,.jpg,.jpeg,.png,.webp,.heic,.heif,application/pdf,.pdf,application/xml,text/xml,.xml";

const FACTURA_EXTENSIONS = new Set([
  "jpg", "jpeg", "png", "webp", "heic", "heif", "bmp", "gif", "pdf", "xml",
]);

/** Valida que un archivo sea aceptable como factura. Devuelve mensaje de error
 * o null si está OK. Para drag&drop (que ignora el `accept` del input). */
function validateFacturaFile(file: File): string | null {
  const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
  const isImage = file.type.startsWith("image/");
  const isPdf = file.type === "application/pdf" || ext === "pdf";
  const isXml = file.type === "application/xml" || file.type === "text/xml" || ext === "xml";
  if (isImage || isPdf || isXml || FACTURA_EXTENSIONS.has(ext)) return null;
  return (
    `"${file.name}" no es un tipo aceptado. Para facturas se aceptan imágenes ` +
    `(JPG, PNG, WebP, HEIC), PDF o XML SUNAT.`
  );
}

export default function InvoicesPage() {
  const queryClient = useQueryClient();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [filters, setFilters] = useState<InvoiceListFilters>({});
  const [selected, setSelected] = useState<Selection | null>(null);
  const [dup, setDup] = useState<DupState | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const busesQuery = useQuery({ queryKey: ["buses"], queryFn: api.listBuses });
  const invoicesQuery = useQuery({
    queryKey: ["invoices", filters],
    queryFn: () => api.listInvoices(filters),
  });

  const busAlias = useMemo(() => {
    const map = new Map<number, string>();
    busesQuery.data?.forEach((b) => map.set(b.id, b.alias));
    return map;
  }, [busesQuery.data]);

  const uploadMutation = useMutation({
    mutationFn: (vars: { file: File; force: boolean }) =>
      api.uploadInvoice(vars.file, vars.force),
    onSuccess: (result, vars) => {
      setUploadError(null);
      // Duplicado exacto (mismo archivo): no se creó nada, preguntamos.
      if (!result.invoice && result.duplicate_of) {
        setDup({ existing: result.duplicate_of, file: vars.file });
        return;
      }
      setDup(null);
      queryClient.invalidateQueries({ queryKey: ["invoices"] });
      if (result.invoice) {
        // Abrimos el detalle con los datos extraídos para revisar/editar/registrar.
        setSelected({
          invoice: result.invoice,
          ocr: {
            sugerencia_categoria: result.sugerencia_categoria,
            notas_ocr: result.notas_ocr,
            warning: result.warning,
          },
          possibleDuplicates: result.possible_duplicates ?? [],
        });
      }
    },
    onError: (e: Error) => setUploadError(e.message),
  });

  const onPickFile = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) uploadMutation.mutate({ file, force: false });
    e.target.value = "";
  };

  // Drag & drop: cualquier archivo soltado sobre la página se sube como factura.
  // Validamos client-side primero — si no es un tipo aceptado, modal en vez del
  // error crudo del backend.
  const [unsupported, setUnsupported] = useState<string | null>(null);
  const { over: dragOver, handlers: dropHandlers } = useFileDrop((file) => {
    const err = validateFacturaFile(file);
    if (err) setUnsupported(err);
    else uploadMutation.mutate({ file, force: false });
  });

  const invoices = invoicesQuery.data ?? [];
  const hasActiveFilters = Object.values(filters).some(
    (v) => v !== null && v !== undefined && v !== ""
  );

  const totals = useMemo(() => {
    let gastos = 0;
    let ingresos = 0;
    for (const inv of invoices) {
      const m = inv.monto_total ? Number(inv.monto_total) : 0;
      if (inv.kind === "gasto") gastos += m;
      else if (inv.kind === "ingreso") ingresos += m;
    }
    return { gastos, ingresos };
  }, [invoices]);

  return (
    <div className="relative h-full flex flex-col" {...dropHandlers}>
      {/* Drag overlay con motion + halo pulse, consistente con el chat */}
      <AnimatePresence>
        {dragOver && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.18 }}
            className="absolute inset-3 z-40 rounded-[18px] border-2 border-dashed border-brand bg-brand-50/90 backdrop-blur-sm flex flex-col items-center justify-center pointer-events-none"
          >
            <div className="w-14 h-14 rounded-full bg-brand text-white grid place-items-center mb-3 shadow-glow-brand animate-brand-pulse">
              <Upload size={22} strokeWidth={2.4} />
            </div>
            <span className="text-base font-bold text-brand">
              Suelta para subir la factura
            </span>
            <span className="text-sm text-fg-3 mt-1">
              Sia va a leer el comprobante automáticamente
            </span>
          </motion.div>
        )}
      </AnimatePresence>
      <input
        ref={fileInputRef}
        type="file"
        accept={ACCEPT}
        onChange={onPickFile}
        className="hidden"
      />

      <TopBar
        title="Facturas"
        eyebrow="Comprobantes"
        action={
          <Button
            variant="primary"
            icon={
              uploadMutation.isPending ? (
                <Loader2 size={16} className="animate-spin" />
              ) : (
                <Upload size={16} />
              )
            }
            onClick={() => fileInputRef.current?.click()}
            disabled={uploadMutation.isPending}
          >
            {uploadMutation.isPending ? "Procesando…" : "Subir factura"}
          </Button>
        }
      />

      <div className="flex-1 p-4 sm:p-5 lg:p-7 overflow-auto flex flex-col gap-4 sm:gap-5">
        <InvoiceFilters filters={filters} onChange={setFilters} />

        {/* Error banners con AlertCircle + tinted treatment + AnimatePresence */}
        <AnimatePresence>
          {uploadError && (
            <motion.div
              initial={{ opacity: 0, y: -4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.2 }}
              className="flex items-start gap-2.5 px-4 py-3 rounded-md bg-not-worked-bg/60 border border-not-worked/30 text-[13px] text-not-worked-strong"
            >
              <AlertCircle size={16} className="shrink-0 mt-0.5" />
              <span className="flex-1 leading-snug">
                No se pudo subir la factura: {uploadError}
              </span>
            </motion.div>
          )}
          {invoicesQuery.error && (
            <motion.div
              initial={{ opacity: 0, y: -4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.2 }}
              className="flex items-start gap-2.5 px-4 py-3 rounded-md bg-not-worked-bg/60 border border-not-worked/30 text-[13px] text-not-worked-strong"
            >
              <AlertCircle size={16} className="shrink-0 mt-0.5" />
              <span className="flex-1 leading-snug">
                Error cargando las facturas: {(invoicesQuery.error as Error).message}
              </span>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Resumen rápido — mini-stats consistentes con dashboard.
            Eyebrow + valor mono, divisor real entre stats. */}
        {invoices.length > 0 && (
          <motion.div
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.22 }}
            className="flex flex-wrap items-center gap-x-5 gap-y-2 px-1"
          >
            <MiniStat
              eyebrow="Comprobantes"
              value={String(invoices.length)}
              colorClass="text-ink"
            />
            {totals.gastos > 0 && (
              <>
                <Divider />
                <MiniStat
                  eyebrow="Gastos"
                  value={formatSoles(totals.gastos)}
                  colorClass="text-not-worked-strong"
                />
              </>
            )}
            {totals.ingresos > 0 && (
              <>
                <Divider />
                <MiniStat
                  eyebrow="Ingresos"
                  value={formatSoles(totals.ingresos)}
                  colorClass="text-worked-strong"
                />
              </>
            )}
          </motion.div>
        )}

        {invoicesQuery.isLoading ? (
          <div className="bg-surface rounded-[18px] border border-line p-10 text-center text-fg-3 italic">
            Cargando facturas…
          </div>
        ) : invoices.length === 0 ? (
          <EmptyState
            hasFilters={hasActiveFilters}
            uploading={uploadMutation.isPending}
            onUpload={() => fileInputRef.current?.click()}
          />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3 sm:gap-4">
            {invoices.map((inv, i) => (
              <InvoiceCard
                key={inv.id}
                invoice={inv}
                busAlias={inv.bus_id != null ? busAlias.get(inv.bus_id) ?? null : null}
                index={i}
                onClick={() =>
                  setSelected({ invoice: inv, ocr: null, possibleDuplicates: [] })
                }
              />
            ))}
          </div>
        )}
      </div>

      {selected && (
        <InvoiceDetailModal
          key={selected.invoice.id}
          invoice={selected.invoice}
          ocr={selected.ocr}
          possibleDuplicates={selected.possibleDuplicates}
          onClose={() => setSelected(null)}
        />
      )}

      {dup && (
        <InvoiceDuplicateDialog
          existing={dup.existing}
          uploading={uploadMutation.isPending}
          onUploadAnyway={() =>
            uploadMutation.mutate({ file: dup.file, force: true })
          }
          onCancel={() => setDup(null)}
        />
      )}

      {unsupported && (
        <UnsupportedFileDialog
          message={unsupported}
          onClose={() => setUnsupported(null)}
        />
      )}
    </div>
  );
}

/* ============================================================
 * Helpers de presentación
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

function EmptyState({
  hasFilters,
  uploading,
  onUpload,
}: {
  hasFilters: boolean;
  uploading: boolean;
  onUpload: () => void;
}) {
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
          <Receipt size={28} strokeWidth={2.2} />
        </div>
      </div>
      <div>
        <div className="text-[18px] font-bold text-ink tracking-tightest">
          {hasFilters
            ? "No hay facturas con esos filtros"
            : "Todavía no subiste ninguna factura"}
        </div>
        <div className="text-[13.5px] text-fg-3 mt-1.5 max-w-md leading-snug">
          Sube una foto, PDF o XML de una boleta/factura. Sia la lee
          automáticamente y te ofrece registrarla como gasto o ingreso.
        </div>
      </div>
      <Button
        variant="primary"
        icon={<Upload size={16} />}
        onClick={onUpload}
        disabled={uploading}
      >
        Subir factura
      </Button>
    </motion.div>
  );
}

/** Modal informativo cuando el usuario arrastra un archivo no soportado.
 *  Usa ModalShell para tener entry/exit anim, ESC, scroll lock. */
function UnsupportedFileDialog({
  message,
  onClose,
}: {
  message: string;
  onClose: () => void;
}) {
  return (
    <ModalShell open={true} onClose={onClose} zIndex={60}>
      <div className="relative w-[460px] max-w-[95vw] bg-surface rounded-[18px] border border-line shadow-2 overflow-hidden">
        <div className="px-6 pt-5 pb-4 border-b border-line/40 flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-8 h-8 rounded-md bg-warn-bg/70 grid place-items-center shrink-0">
              <AlertTriangle size={16} className="text-warn" strokeWidth={2.4} />
            </div>
            <h3 className="m-0 text-[18px] font-bold text-ink tracking-tightest leading-tight">
              Archivo no soportado
            </h3>
          </div>
          <IconButton
            icon={<X size={16} />}
            onClick={onClose}
            ariaLabel="Cerrar"
            className="!w-8 !h-8 shrink-0"
          />
        </div>
        <div className="px-6 py-5">
          <p className="text-[13.5px] text-fg-2 mb-5 leading-relaxed">{message}</p>
          <Button
            variant="primary"
            onClick={onClose}
            className="w-full justify-center"
          >
            Entendido
          </Button>
        </div>
      </div>
    </ModalShell>
  );
}
