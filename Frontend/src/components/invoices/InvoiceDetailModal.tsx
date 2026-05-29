import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Eye,
  Save,
  Trash2,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import type {
  ExpenseCategory,
  Invoice,
  InvoiceKind,
  InvoiceUpdate,
} from "@/lib/types";
import { toISODate } from "@/lib/format";
import { Amount, Button, IconButton } from "@/components/ui";
import ConfirmInvoiceDeleteDialog from "./ConfirmInvoiceDeleteDialog";
import InvoicePreviewModal from "./InvoicePreviewModal";
import RegisteredMovementCard from "./RegisteredMovementCard";
import {
  CATEGORIES,
  CATEGORY_LABELS,
  FIELD_LABEL_CLS,
  FILE_KIND_ICON,
  Field,
  INPUT_CLS,
  KIND_META,
  KindBadge,
  formatBytes,
  formatDate,
} from "./shared";

interface OcrHints {
  sugerencia_categoria: string | null;
  notas_ocr: string | null;
  warning: string | null;
}

type FechaMode = "factura" | "hoy" | "custom";

export default function InvoiceDetailModal({
  invoice: initial,
  ocr,
  possibleDuplicates = [],
  discardDraftOnClose = true,
  onClose,
}: {
  invoice: Invoice;
  ocr?: OcrHints | null;
  possibleDuplicates?: Invoice[];
  /** Si true (módulo Facturas), cerrar un borrador no guardado lo descarta.
   *  El chat lo pasa en false: ahí el borrador lo referencia un mensaje, así que
   *  no lo borramos al cerrar (lo limpia el job periódico si queda abandonado). */
  discardDraftOnClose?: boolean;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [current, setCurrent] = useState<Invoice>(initial);
  const busesQuery = useQuery({ queryKey: ["buses"], queryFn: api.listBuses });

  // Posibles duplicados (mismo emisor RUC + serie + número). Se recalculan en
  // vivo, así el aviso aparece también al reabrir desde el listado.
  const dupesQuery = useQuery({
    queryKey: ["invoice-dupes", current.id],
    queryFn: () => api.getInvoiceDuplicates(current.id),
    initialData: possibleDuplicates.length ? possibleDuplicates : undefined,
  });
  const dupes = dupesQuery.data ?? [];

  // ─── Form de edición de los datos de la FACTURA ───
  const [form, setForm] = useState({
    emisor_razon_social: initial.emisor_razon_social ?? "",
    emisor_ruc: initial.emisor_ruc ?? "",
    serie: initial.serie ?? "",
    numero: initial.numero ?? "",
    fecha_factura: initial.fecha_factura ?? "",
    monto_total: initial.monto_total ?? "",
    moneda: initial.moneda ?? "PEN",
    descripcion: initial.descripcion ?? "",
    kind: initial.kind as InvoiceKind,
    bus_id: initial.bus_id,
    notes: initial.notes ?? "",
  });
  const setField = <K extends keyof typeof form>(k: K, v: (typeof form)[K]) =>
    setForm((p) => ({ ...p, [k]: v }));

  // ─── Estado del registro ───
  const registered =
    current.expense_id != null || current.extra_income_id != null;
  const [regMode, setRegMode] = useState<"gasto" | "ingreso">(
    initial.kind === "ingreso" ? "ingreso" : "gasto"
  );
  const initialCat = (ocr?.sugerencia_categoria ?? "") as ExpenseCategory;
  const [categoria, setCategoria] = useState<ExpenseCategory>(
    CATEGORIES.includes(initialCat) ? initialCat : "otro"
  );
  // Fecha con la que se registra el movimiento en el calendario.
  const [fechaMode, setFechaMode] = useState<FechaMode>(
    initial.fecha_factura ? "factura" : "hoy"
  );
  const [customFecha, setCustomFecha] = useState<string>(
    initial.fecha_factura ?? toISODate(new Date())
  );

  const [error, setError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [savedFlash, setSavedFlash] = useState(false);
  // Factura duplicada que se está viendo en el visor apilado (solo comparar).
  const [previewDup, setPreviewDup] = useState<Invoice | null>(null);

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["invoices"] });
    queryClient.invalidateQueries({ queryKey: ["calendar"] });
    queryClient.invalidateQueries({ queryKey: ["dashboard"] });
  };

  /** Fecha efectiva con la que registrar según el modo elegido. */
  const effectiveFecha = (): string | undefined => {
    if (fechaMode === "hoy") return toISODate(new Date());
    if (fechaMode === "custom") return customFecha || undefined;
    return form.fecha_factura || undefined; // "factura"
  };

  const saveMutation = useMutation({
    mutationFn: () => {
      const payload: InvoiceUpdate = {
        emisor_razon_social: form.emisor_razon_social.trim() || null,
        emisor_ruc: form.emisor_ruc.trim() || null,
        serie: form.serie.trim() || null,
        numero: form.numero.trim() || null,
        fecha_factura: form.fecha_factura || null,
        monto_total: form.monto_total.trim() || null,
        moneda: form.moneda || null,
        descripcion: form.descripcion.trim() || null,
        kind: form.kind,
        bus_id: form.bus_id,
        notes: form.notes.trim() || null,
        guardada: true, // guardar = archivar el borrador
      };
      return api.updateInvoice(current.id, payload);
    },
    onSuccess: (data) => {
      setCurrent(data);
      invalidate();
      queryClient.invalidateQueries({ queryKey: ["invoice-dupes", current.id] });
      setError(null);
      setSavedFlash(true);
      setTimeout(() => setSavedFlash(false), 2000);
    },
    onError: (e: Error) => setError(e.message),
  });

  const registerMutation = useMutation({
    mutationFn: () => {
      const fecha = effectiveFecha();
      const monto = form.monto_total.trim() || undefined;
      const descripcion = form.descripcion.trim() || undefined;
      if (regMode === "ingreso") {
        if (form.bus_id == null) {
          throw new Error("Para registrar un ingreso necesitás elegir un bus.");
        }
        return api.registerInvoiceAsIncome(current.id, {
          bus_id: form.bus_id,
          fecha,
          monto,
          descripcion,
        });
      }
      return api.registerInvoiceAsExpense(current.id, {
        bus_id: form.bus_id,
        fecha,
        monto,
        descripcion,
        categoria,
      });
    },
    onSuccess: (data) => {
      setCurrent(data);
      setForm((p) => ({ ...p, kind: data.kind, bus_id: data.bus_id }));
      invalidate();
      setError(null);
    },
    onError: (e: Error) => setError(e.message),
  });

  const deleteMutation = useMutation({
    mutationFn: (deleteLinked: boolean) =>
      api.deleteInvoice(current.id, deleteLinked),
    onSuccess: () => {
      invalidate();
      onClose();
    },
    onError: (e: Error) => {
      setError(e.message);
      setConfirmDelete(false);
    },
  });

  /** Si la factura sigue siendo borrador (nunca se guardó ni registró), la
   *  descartamos para no dejar basura en la BD. */
  const discardDraft = () => {
    if (discardDraftOnClose && !current.guardada) {
      api.deleteInvoice(current.id).catch(() => {});
      queryClient.invalidateQueries({ queryKey: ["invoices"] });
    }
  };
  const handleClose = () => {
    discardDraft();
    onClose();
  };

  /** Tras quitar el movimiento del calendario, recargamos la factura para que
   *  el vínculo (expense_id/extra_income_id) quede en null y reaparezca el
   *  formulario de registro. */
  const handleUnlinked = async () => {
    try {
      const fresh = await api.getInvoice(current.id);
      setCurrent(fresh);
    } catch {
      // si falla el refetch, al menos limpiamos los vínculos localmente
      setCurrent((c) => ({ ...c, expense_id: null, extra_income_id: null }));
    }
  };

  const FileIcon = FILE_KIND_ICON[current.file_kind];
  const fileUrl = api.invoiceFileUrl(current.id);
  const linkedLabel =
    current.expense_id != null
      ? `gasto #${current.expense_id}`
      : current.extra_income_id != null
        ? `ingreso #${current.extra_income_id}`
        : null;
  const linkedKind: "gasto" | "ingreso" | null =
    current.expense_id != null
      ? "gasto"
      : current.extra_income_id != null
        ? "ingreso"
        : null;
  const linkedId = current.expense_id ?? current.extra_income_id ?? null;
  const busLabel =
    current.bus_id != null
      ? busesQuery.data?.find((b) => b.id === current.bus_id)?.alias ?? null
      : null;

  const fechaModeBtn = (mode: FechaMode, label: string, disabled = false) => (
    <button
      onClick={() => setFechaMode(mode)}
      disabled={disabled}
      className={`px-2.5 py-1.5 rounded-md text-xs font-semibold border transition-colors disabled:opacity-40 ${
        fechaMode === mode
          ? "bg-brand text-white border-brand"
          : "bg-bg text-fg-2 border-line hover:bg-surface-2"
      }`}
    >
      {label}
    </button>
  );

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div onClick={handleClose} className="absolute inset-0 bg-ink/45" />
      <div className="relative w-[920px] max-w-[96vw] max-h-[92vh] bg-surface rounded-lg shadow-3 flex flex-col overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-line flex-none">
          <div className="flex items-center gap-2.5 min-w-0">
            <FileIcon size={20} className="text-fg-3 flex-none" />
            <h3 className="m-0 text-lg font-bold truncate">
              {current.emisor_razon_social || current.original_filename}
            </h3>
            {!current.guardada && (
              <span className="px-2 py-0.5 rounded-pill bg-warn-bg text-fg-2 border border-warn/40 text-[11px] font-bold flex-none">
                Borrador
              </span>
            )}
          </div>
          <IconButton icon={<X size={18} />} onClick={handleClose} ariaLabel="Cerrar" />
        </div>

        <div className="flex-1 overflow-auto grid grid-cols-1 lg:grid-cols-[1fr_1.1fr]">
          {/* ─── Preview del archivo ─── */}
          <div className="bg-bg-deep border-b lg:border-b-0 lg:border-r border-line p-4 flex flex-col gap-3">
            <div className="flex-1 min-h-[260px] grid place-items-center rounded-md overflow-hidden bg-surface border border-line">
              {current.file_kind === "image" ? (
                <img
                  src={fileUrl}
                  alt={current.original_filename}
                  className="max-w-full max-h-[440px] object-contain"
                />
              ) : current.file_kind === "pdf" ? (
                <iframe
                  src={fileUrl}
                  title={current.original_filename}
                  className="w-full h-[440px]"
                />
              ) : (
                <div className="flex flex-col items-center gap-3 text-fg-3 p-8">
                  <FileIcon size={48} />
                  <span className="text-sm">Archivo XML (comprobante SUNAT)</span>
                </div>
              )}
            </div>
            <div className="flex items-center justify-between text-xs text-fg-3">
              <span className="truncate">
                {current.original_filename} · {formatBytes(current.file_size_bytes)}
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
            {current.confidence_score != null && (
              <div className="text-[11px] text-fg-3">
                Confianza del OCR:{" "}
                <span className="font-mono font-bold">
                  {Math.round(current.confidence_score * 100)}%
                </span>
              </div>
            )}
          </div>

          {/* ─── Datos editables + acciones ─── */}
          <div className="p-5 flex flex-col gap-4">
            {ocr?.warning && (
              <div className="flex items-start gap-2 bg-warn-bg border border-warn/40 rounded-md p-3 text-xs text-fg-2">
                <AlertTriangle size={15} className="text-warn flex-none mt-0.5" />
                <span>{ocr.warning}</span>
              </div>
            )}
            {ocr?.notas_ocr && (
              <div className="text-xs text-fg-3 italic">Nota del OCR: {ocr.notas_ocr}</div>
            )}
            {dupes.length > 0 && (
              <div className="flex flex-col gap-2 bg-warn-bg border border-warn/40 rounded-md p-3">
                <div className="flex items-start gap-2 text-xs text-fg-2">
                  <AlertTriangle size={15} className="text-warn flex-none mt-0.5" />
                  <span>
                    Posible duplicado:{" "}
                    {dupes.length === 1
                      ? "ya tenés esta factura"
                      : `ya tenés ${dupes.length} facturas`}{" "}
                    con el mismo emisor, serie y número. Revisá antes de registrar
                    para no duplicar el movimiento.
                  </span>
                </div>
                <div className="flex flex-col gap-1.5">
                  {dupes.map((d) => {
                    const DupIcon = FILE_KIND_ICON[d.file_kind];
                    return (
                      <button
                        key={d.id}
                        onClick={() => setPreviewDup(d)}
                        title="Ver la factura existente para comparar"
                        className="flex items-center gap-2.5 bg-surface rounded-md border border-line p-2 text-left transition-colors hover:border-brand-200"
                      >
                        <div className="w-10 h-10 flex-none rounded overflow-hidden bg-bg-deep border border-line grid place-items-center">
                          {d.file_kind === "image" ? (
                            <img
                              src={api.invoiceFileUrl(d.id)}
                              alt=""
                              className="w-full h-full object-cover"
                            />
                          ) : (
                            <DupIcon size={16} className="text-fg-3" />
                          )}
                        </div>
                        <div className="min-w-0 flex-1">
                          <div className="text-xs font-bold text-fg-1 truncate">
                            #{d.id} · {d.emisor_razon_social || d.original_filename}
                          </div>
                          <div className="text-[11px] text-fg-3">
                            {d.serie && d.numero && (
                              <span className="font-mono">
                                {d.serie}-{d.numero} ·{" "}
                              </span>
                            )}
                            subida {formatDate(d.fecha_subida)}
                          </div>
                        </div>
                        {d.monto_total != null && (
                          <Amount
                            value={d.monto_total}
                            size="sm"
                            prefix={d.moneda === "PEN" ? "S/" : d.moneda}
                          />
                        )}
                        <KindBadge kind={d.kind} />
                        <Eye size={14} className="text-fg-3 flex-none" />
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Tipo */}
            <div className="flex flex-col gap-1.5">
              <span className={FIELD_LABEL_CLS}>Tipo de comprobante</span>
              <div className="flex gap-2">
                {(["gasto", "ingreso", "indeterminado"] as InvoiceKind[]).map((k) => {
                  const active = form.kind === k;
                  return (
                    <button
                      key={k}
                      onClick={() => setField("kind", k)}
                      className={`px-3 py-1.5 rounded-pill text-sm font-semibold transition-colors ${
                        active
                          ? `${KIND_META[k].badge} ring-1 ring-inset ring-current`
                          : "bg-bg text-fg-2 border border-line hover:bg-surface-2"
                      }`}
                    >
                      {KIND_META[k].label}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="col-span-2">
                <Field label="Emisor / razón social">
                  <input
                    className={INPUT_CLS}
                    value={form.emisor_razon_social}
                    onChange={(e) => setField("emisor_razon_social", e.target.value)}
                  />
                </Field>
              </div>
              <Field label="RUC">
                <input
                  className={`${INPUT_CLS} font-mono`}
                  value={form.emisor_ruc}
                  maxLength={11}
                  inputMode="numeric"
                  onChange={(e) => setField("emisor_ruc", e.target.value)}
                />
              </Field>
              <Field label="Fecha de factura">
                <input
                  type="date"
                  className={`${INPUT_CLS} font-mono`}
                  value={form.fecha_factura}
                  onChange={(e) => setField("fecha_factura", e.target.value)}
                />
              </Field>
              <Field label="Serie">
                <input
                  className={`${INPUT_CLS} font-mono uppercase`}
                  value={form.serie}
                  maxLength={10}
                  onChange={(e) => setField("serie", e.target.value.toUpperCase())}
                />
              </Field>
              <Field label="Número">
                <input
                  className={`${INPUT_CLS} font-mono`}
                  value={form.numero}
                  maxLength={20}
                  onChange={(e) => setField("numero", e.target.value)}
                />
              </Field>
              <Field label="Monto total">
                <input
                  type="number"
                  min={0}
                  step="0.01"
                  className={`${INPUT_CLS} font-mono`}
                  value={form.monto_total}
                  onChange={(e) => setField("monto_total", e.target.value)}
                />
              </Field>
              <Field label="Moneda">
                <select
                  className={INPUT_CLS}
                  value={form.moneda}
                  onChange={(e) => setField("moneda", e.target.value)}
                >
                  <option value="PEN">PEN (S/)</option>
                  <option value="USD">USD ($)</option>
                  <option value="EUR">EUR (€)</option>
                </select>
              </Field>
              <div className="col-span-2">
                <Field label="Descripción">
                  <textarea
                    className={`${INPUT_CLS} resize-none`}
                    rows={2}
                    value={form.descripcion}
                    onChange={(e) => setField("descripcion", e.target.value)}
                  />
                </Field>
              </div>
              <div className="col-span-2">
                <Field label="Bus asociado (opcional)">
                  <select
                    className={INPUT_CLS}
                    value={form.bus_id ?? ""}
                    onChange={(e) =>
                      setField("bus_id", e.target.value ? Number(e.target.value) : null)
                    }
                  >
                    <option value="">— Sin bus —</option>
                    {busesQuery.data?.map((b) => (
                      <option key={b.id} value={b.id}>
                        {b.alias} · {b.placa}
                      </option>
                    ))}
                  </select>
                </Field>
              </div>
              <div className="col-span-2">
                <Field label="Notas">
                  <textarea
                    className={`${INPUT_CLS} resize-none`}
                    rows={2}
                    value={form.notes}
                    onChange={(e) => setField("notes", e.target.value)}
                  />
                </Field>
              </div>
            </div>

            <Button
              variant={current.guardada ? "primary" : "secondary"}
              icon={
                savedFlash || current.guardada ? (
                  <CheckCircle2 size={15} />
                ) : (
                  <Save size={15} />
                )
              }
              onClick={() => saveMutation.mutate()}
              disabled={saveMutation.isPending}
              className={
                current.guardada
                  ? "self-start !bg-worked-strong hover:!opacity-90"
                  : "self-start"
              }
            >
              {savedFlash
                ? "Guardado"
                : saveMutation.isPending
                  ? "Guardando…"
                  : current.guardada
                    ? "Datos guardados"
                    : "Guardar datos de factura"}
            </Button>
            {!current.guardada && (
              <span className="text-[11px] text-fg-3 -mt-2">
                La factura todavía está como borrador. Apretá "Guardar datos de
                factura" o registrá el gasto/ingreso para archivarla en el módulo.
              </span>
            )}

            {/* ─── Registro en el calendario ─── */}
            <div className="border-t border-line pt-4 mt-1">
              {registered && linkedKind && linkedId != null ? (
                <div className="flex flex-col gap-3">
                  <div className="flex items-center gap-2 bg-worked-bg border border-worked/30 rounded-md p-3 text-sm text-worked-strong font-semibold">
                    <CheckCircle2 size={16} />
                    Registrada como {linkedLabel} en el calendario. Podés
                    corregirla abajo.
                  </div>
                  <RegisteredMovementCard
                    kind={linkedKind}
                    movementId={linkedId}
                    buses={busesQuery.data ?? []}
                    onUnlinked={handleUnlinked}
                  />
                </div>
              ) : (
                <div className="flex flex-col gap-3">
                  <span className={FIELD_LABEL_CLS}>Registrar en el calendario como</span>
                  <div className="flex gap-2">
                    <button
                      onClick={() => setRegMode("gasto")}
                      className={`flex-1 px-3 py-2 rounded-md text-sm font-semibold border transition-colors ${
                        regMode === "gasto"
                          ? "bg-not-worked-bg border-not-worked text-not-worked-strong"
                          : "bg-bg border-line text-fg-2 hover:bg-surface-2"
                      }`}
                    >
                      Gasto (compra)
                    </button>
                    <button
                      onClick={() => setRegMode("ingreso")}
                      className={`flex-1 px-3 py-2 rounded-md text-sm font-semibold border transition-colors ${
                        regMode === "ingreso"
                          ? "bg-worked-bg border-worked text-worked-strong"
                          : "bg-bg border-line text-fg-2 hover:bg-surface-2"
                      }`}
                    >
                      Ingreso (venta)
                    </button>
                  </div>

                  {/* Fecha del registro */}
                  <div className="flex flex-col gap-1.5">
                    <span className={FIELD_LABEL_CLS}>Fecha del movimiento</span>
                    <div className="flex flex-wrap items-center gap-2">
                      {fechaModeBtn(
                        "factura",
                        "Fecha de la factura",
                        !form.fecha_factura
                      )}
                      {fechaModeBtn("hoy", "Hoy")}
                      {fechaModeBtn("custom", "Personalizada")}
                      {fechaMode === "custom" && (
                        <input
                          type="date"
                          className={`${INPUT_CLS} font-mono w-[150px]`}
                          value={customFecha}
                          onChange={(e) => setCustomFecha(e.target.value)}
                        />
                      )}
                    </div>
                    {fechaMode === "factura" && !form.fecha_factura && (
                      <span className="text-[11px] text-warn">
                        La factura no tiene fecha; elegí "Hoy" o "Personalizada".
                      </span>
                    )}
                  </div>

                  {regMode === "gasto" && (
                    <Field label="Categoría del gasto">
                      <select
                        className={INPUT_CLS}
                        value={categoria}
                        onChange={(e) => setCategoria(e.target.value as ExpenseCategory)}
                      >
                        {CATEGORIES.map((c) => (
                          <option key={c} value={c}>
                            {CATEGORY_LABELS[c]}
                          </option>
                        ))}
                      </select>
                    </Field>
                  )}

                  {regMode === "gasto" && form.bus_id == null && (
                    <span className="text-[11px] text-fg-3">
                      Sin bus se registra como gasto general (lo ves en el Resumen,
                      no en el calendario de un bus).
                    </span>
                  )}
                  {regMode === "ingreso" && form.bus_id == null && (
                    <div className="text-xs text-warn flex items-center gap-1.5">
                      <AlertTriangle size={13} />
                      Elegí un bus arriba para poder registrar el ingreso.
                    </div>
                  )}

                  {!current.guardada && (
                    <span className="text-[11px] text-fg-3">
                      Al registrar, la factura también se archiva en el módulo.
                    </span>
                  )}

                  <Button
                    variant="primary"
                    icon={<CheckCircle2 size={15} />}
                    onClick={() => registerMutation.mutate()}
                    disabled={
                      registerMutation.isPending ||
                      (regMode === "ingreso" && form.bus_id == null)
                    }
                    className="self-start"
                  >
                    {registerMutation.isPending
                      ? "Registrando…"
                      : `Registrar el ${regMode} en el calendario`}
                  </Button>
                </div>
              )}
            </div>

            {error && <div className="text-sm text-not-worked-strong">{error}</div>}

            {/* ─── Borrar la factura ─── */}
            <div className="border-t border-line pt-4">
              <button
                onClick={() => setConfirmDelete(true)}
                className="inline-flex items-center gap-1.5 text-sm text-not-worked-strong hover:underline font-semibold"
              >
                <Trash2 size={14} />
                Borrar factura
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Visor apilado para comparar un duplicado, sin perder el borrador. */}
      {previewDup && (
        <InvoicePreviewModal
          invoice={previewDup}
          onClose={() => setPreviewDup(null)}
        />
      )}

      {/* Confirmación de borrado (con sí/no explícito sobre el movimiento vinculado). */}
      {confirmDelete && (
        <ConfirmInvoiceDeleteDialog
          invoice={current}
          busLabel={busLabel}
          deleting={deleteMutation.isPending}
          onConfirm={(deleteLinked) => deleteMutation.mutate(deleteLinked)}
          onCancel={() => setConfirmDelete(false)}
        />
      )}
    </div>
  );
}
