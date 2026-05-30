import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Eye, Loader2, Receipt, Search, Upload, X } from "lucide-react";
import { api } from "@/lib/api";
import type { Invoice } from "@/lib/types";
import { Amount, Button, IconButton } from "@/components/ui";
import InvoicePreviewModal from "./InvoicePreviewModal";
import { FILE_KIND_ICON, formatDate, invoiceLabel } from "./shared";

/** Modal para elegir una factura ya subida (sin vincular a ningún movimiento)
 * y vincularla al gasto/ingreso actual. Alternativa al "subir foto nueva".
 *
 * - `mode="attach"`: el gasto/ingreso aún NO tiene factura (botón "Vincular").
 * - `mode="replace"`: ya tiene una; usar otra existente la reemplaza (el backend
 *   borra la actual al vincular con `replace=true`). */
export default function PickInvoiceModal({
  mode,
  onPickExisting,
  onUploadNew,
  onClose,
}: {
  mode: "attach" | "replace";
  onPickExisting: (invoice: Invoice) => void;
  onUploadNew: () => void;
  onClose: () => void;
}) {
  const [search, setSearch] = useState("");
  const [previewInvoice, setPreviewInvoice] = useState<Invoice | null>(null);

  const query = useQuery({
    queryKey: ["invoices", "unlinked"],
    queryFn: () => api.listInvoices({ unlinked: true }),
    staleTime: 30_000,
  });
  const invoices = query.data ?? [];

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return invoices;
    return invoices.filter((i) => {
      const fields = [
        i.emisor_razon_social,
        i.emisor_ruc,
        i.serie,
        i.numero,
        i.descripcion,
        i.original_filename,
        invoiceLabel(i),
      ];
      return fields.some((f) => f && String(f).toLowerCase().includes(q));
    });
  }, [invoices, search]);

  const title =
    mode === "replace" ? "Reemplazar la factura" : "Elegir una factura";

  return (
    <div className="fixed inset-0 z-[80] flex items-center justify-center p-4">
      <div onClick={onClose} className="absolute inset-0 bg-ink/55" />
      <div className="relative w-[640px] max-w-[95vw] max-h-[90vh] bg-surface rounded-lg shadow-3 flex flex-col overflow-hidden">
        <div className="flex items-center justify-between px-6 py-4 border-b border-line flex-none">
          <h3 className="m-0 text-lg font-bold">{title}</h3>
          <IconButton
            icon={<X size={18} />}
            onClick={onClose}
            ariaLabel="Cerrar"
          />
        </div>

        <div className="p-4 flex flex-col gap-3 border-b border-line flex-none">
          <p className="text-sm text-fg-2 m-0">
            {mode === "replace"
              ? "Elegí una factura ya subida (sin vincular) para usar en lugar de la actual, o subí una foto nueva."
              : "Elegí una factura ya subida (sin vincular a ningún gasto o ingreso), o subí una foto nueva."}
          </p>
          <div className="flex items-center gap-2">
            <div className="relative flex-1">
              <Search
                size={14}
                className="absolute left-3 top-1/2 -translate-y-1/2 text-fg-3 pointer-events-none"
              />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Buscar por emisor, RUC, serie-número, descripción…"
                className="w-full pl-9 pr-3 py-2 rounded-md border border-line-2 bg-bg text-sm focus:outline-none focus:border-brand"
              />
            </div>
            <Button
              variant="primary"
              icon={<Upload size={15} />}
              onClick={onUploadNew}
            >
              Subir foto nueva
            </Button>
          </div>
        </div>

        <div className="flex-1 overflow-auto p-4 flex flex-col gap-2">
          {query.isLoading ? (
            <div className="text-sm text-fg-3 grid place-items-center py-10">
              <Loader2 size={20} className="animate-spin" />
            </div>
          ) : filtered.length === 0 ? (
            <div className="text-sm text-fg-3 text-center py-10">
              {invoices.length === 0
                ? "No hay facturas sin vincular en tu base de datos. Subí una foto nueva 👆"
                : "Ninguna factura coincide con la búsqueda."}
            </div>
          ) : (
            filtered.map((inv) => {
              const Icon = FILE_KIND_ICON[inv.file_kind];
              const title =
                inv.emisor_razon_social ||
                inv.original_filename ||
                "Sin emisor";
              return (
                <div
                  key={inv.id}
                  className="flex items-center gap-3 p-3 bg-bg rounded-md border border-line hover:border-brand-200 transition-colors"
                >
                  {/* Thumbnail */}
                  <div className="w-14 h-14 flex-none rounded overflow-hidden bg-bg-deep border border-line grid place-items-center">
                    {inv.file_kind === "image" ? (
                      <img
                        src={api.invoiceFileUrl(inv.id)}
                        alt={title}
                        className="w-full h-full object-cover"
                      />
                    ) : (
                      <Icon size={22} className="text-fg-3" />
                    )}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div
                      className="text-sm font-bold text-fg-1 truncate"
                      title={`Factura #${inv.id}`}
                    >
                      {title}
                    </div>
                    <div className="text-xs text-fg-3 mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5">
                      <span className="font-mono">{invoiceLabel(inv)}</span>
                      {inv.fecha_factura && (
                        <>
                          <span>·</span>
                          <span>{formatDate(inv.fecha_factura)}</span>
                        </>
                      )}
                      {inv.emisor_ruc && (
                        <>
                          <span>·</span>
                          <span className="font-mono">RUC {inv.emisor_ruc}</span>
                        </>
                      )}
                    </div>
                  </div>
                  {inv.monto_total != null && (
                    <div className="flex-none">
                      <Amount value={inv.monto_total} size="sm" prefix="S/" />
                    </div>
                  )}
                  <button
                    onClick={() => setPreviewInvoice(inv)}
                    title="Previsualizar"
                    className="flex-none w-9 h-9 grid place-items-center rounded border border-line bg-surface hover:bg-surface-2 text-fg-3 hover:text-fg-1 transition-colors"
                  >
                    <Eye size={15} />
                  </button>
                  <Button
                    variant="primary"
                    icon={<Receipt size={14} />}
                    onClick={() => onPickExisting(inv)}
                  >
                    {mode === "replace" ? "Usar esta" : "Vincular"}
                  </Button>
                </div>
              );
            })
          )}
        </div>
      </div>

      {previewInvoice && (
        <InvoicePreviewModal
          invoice={previewInvoice}
          zClass="z-[100]"
          onClose={() => setPreviewInvoice(null)}
        />
      )}
    </div>
  );
}
