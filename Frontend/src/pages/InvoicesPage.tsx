import { useMemo, useRef, useState, type ChangeEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, Receipt, Upload } from "lucide-react";
import { api } from "@/lib/api";
import type { Invoice, InvoiceListFilters } from "@/lib/types";
import TopBar from "@/components/TopBar";
import { Button } from "@/components/ui";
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
    <>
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

      <div className="flex-1 p-7 overflow-auto flex flex-col gap-5">
        <InvoiceFilters filters={filters} onChange={setFilters} />

        {uploadError && (
          <div className="bg-not-worked-bg border border-not-worked text-not-worked-strong rounded-md p-4 text-sm">
            No se pudo subir la factura: {uploadError}
          </div>
        )}
        {invoicesQuery.error && (
          <div className="bg-not-worked-bg border border-not-worked text-not-worked-strong rounded-md p-4 text-sm">
            Error cargando las facturas: {(invoicesQuery.error as Error).message}
          </div>
        )}

        {/* Resumen rápido */}
        {invoices.length > 0 && (
          <div className="flex flex-wrap items-center gap-x-6 gap-y-1 text-sm text-fg-2 px-1">
            <span className="font-semibold">
              {invoices.length} comprobante{invoices.length !== 1 ? "s" : ""}
            </span>
            {totals.gastos > 0 && (
              <span>
                Gastos:{" "}
                <span className="font-mono font-bold text-not-worked-strong">
                  {formatSoles(totals.gastos)}
                </span>
              </span>
            )}
            {totals.ingresos > 0 && (
              <span>
                Ingresos:{" "}
                <span className="font-mono font-bold text-worked-strong">
                  {formatSoles(totals.ingresos)}
                </span>
              </span>
            )}
          </div>
        )}

        {invoicesQuery.isLoading ? (
          <div className="bg-surface rounded-[16px] border border-line p-10 text-center text-fg-3">
            Cargando facturas…
          </div>
        ) : invoices.length === 0 ? (
          <div className="bg-surface rounded-[16px] border border-line shadow-1 p-12 flex flex-col items-center gap-4 text-center">
            <div className="w-16 h-16 rounded-full bg-brand-50 grid place-items-center text-brand">
              <Receipt size={30} />
            </div>
            <div>
              <div className="text-lg font-bold text-fg-1">
                {hasActiveFilters
                  ? "No hay facturas con esos filtros"
                  : "Todavía no subiste ninguna factura"}
              </div>
              <div className="text-sm text-fg-3 mt-1 max-w-md">
                Subí una foto, PDF o XML de una boleta/factura y la leemos
                automáticamente para registrarla como gasto o ingreso.
              </div>
            </div>
            <Button
              variant="primary"
              icon={<Upload size={16} />}
              onClick={() => fileInputRef.current?.click()}
              disabled={uploadMutation.isPending}
            >
              Subir factura
            </Button>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {invoices.map((inv) => (
              <InvoiceCard
                key={inv.id}
                invoice={inv}
                busAlias={inv.bus_id != null ? busAlias.get(inv.bus_id) ?? null : null}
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
          onViewExisting={() => {
            setSelected({
              invoice: dup.existing,
              ocr: null,
              possibleDuplicates: [],
            });
            setDup(null);
          }}
          onCancel={() => setDup(null)}
        />
      )}
    </>
  );
}
