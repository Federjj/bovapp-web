import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Eye,
  FolderInput,
  Loader2,
  Pencil,
  Save,
  Trash2,
  X,
} from "lucide-react";
import { api, apiErrorMessage } from "@/lib/api";
import type {
  Invoice,
  InvoiceKind,
  InvoiceUpdate,
  MoveConflict,
} from "@/lib/types";
import { Amount, Button, IconButton, ModalShell } from "@/components/ui";
import Tooltip from "@/components/Tooltip";
import ConfirmInvoiceDeleteDialog from "./ConfirmInvoiceDeleteDialog";
import EditMovementModal from "./EditMovementModal";
import InvoicePreviewModal from "./InvoicePreviewModal";
import MovementQuickViewModal from "./MovementQuickViewModal";
import RegisterMovementModal from "./RegisterMovementModal";
import {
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
    // Siempre fresco al abrir la factura (no servir un resultado viejo cacheado).
    staleTime: 0,
    refetchOnMount: "always",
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

  // ─── Detección de cambios sin guardar (dirty) ───
  // Baseline = snapshot del último valor guardado en el servidor (current).
  // Si `form` difiere, hay cambios pendientes y el botón cambia de estado.
  // useMemo evita recomputar el JSON.stringify en cada keystroke salvo cuando
  // `current` cambia (que es poco frecuente: al cargar, al guardar, al refetch).
  const baseline = useMemo(
    () =>
      JSON.stringify({
        emisor_razon_social: current.emisor_razon_social ?? "",
        emisor_ruc: current.emisor_ruc ?? "",
        serie: current.serie ?? "",
        numero: current.numero ?? "",
        fecha_factura: current.fecha_factura ?? "",
        monto_total: current.monto_total ?? "",
        moneda: current.moneda ?? "PEN",
        descripcion: current.descripcion ?? "",
        kind: current.kind,
        bus_id: current.bus_id,
        notes: current.notes ?? "",
      }),
    [current],
  );
  const isDirty = JSON.stringify(form) !== baseline;

  // ─── Estado del registro ───
  const registered =
    current.expense_id != null || current.extra_income_id != null;
  // Modal de registro (gasto/ingreso) abierto, con scope + reparto.
  const [registerMode, setRegisterMode] = useState<"gasto" | "ingreso" | null>(
    null
  );
  // Modal para modificar el movimiento ya registrado.
  const [editingReg, setEditingReg] = useState(false);

  const [error, setError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [savedFlash, setSavedFlash] = useState(false);
  // Factura duplicada que se está viendo en el visor apilado (solo comparar).
  const [previewDup, setPreviewDup] = useState<Invoice | null>(null);
  // Quick-view del gasto/ingreso vinculado al hacer click en el chip "Registrada".
  const [viewMovement, setViewMovement] = useState<
    { kind: "gasto" | "ingreso"; id: number } | null
  >(null);

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["invoices"] });
    queryClient.invalidateQueries({ queryKey: ["calendar"] });
    queryClient.invalidateQueries({ queryKey: ["dashboard"] });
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

  /** Tras registrar desde el RegisterMovementModal, recargamos la factura para
   *  reflejar el vínculo y el estado archivado. */
  const handleRegistered = async () => {
    setRegisterMode(null);
    try {
      setCurrent(await api.getInvoice(current.id));
    } catch {
      /* el modal ya invalidó las queries; si falla el refetch, no rompe */
    }
  };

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
    // Mientras se mueve a Documentos no se cierra (ver DocumentDetailModal).
    if (moving) return;
    discardDraft();
    onClose();
  };

  // ─── Mover a Documentos ───
  // El backend copia el archivo a Documentos y borra la factura. Si está
  // registrada como gasto/ingreso, responde un conflicto y preguntamos qué
  // hacer con ese movimiento (mantenerlo o borrarlo) antes de reintentar.
  const navigate = useNavigate();
  const [moving, setMoving] = useState(false);
  const [linkedConflict, setLinkedConflict] = useState<MoveConflict | null>(
    null
  );

  const finishMove = (linkedDeleted: boolean) => {
    queryClient.invalidateQueries({ queryKey: ["invoices"] });
    queryClient.invalidateQueries({ queryKey: ["library", "documents"] });
    if (linkedDeleted) {
      queryClient.invalidateQueries({ queryKey: ["calendar"] });
      queryClient.invalidateQueries({ queryKey: ["expenses"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    }
    // onClose (no handleClose): la factura ya no existe, no hay borrador que
    // descartar.
    onClose();
    navigate("/documents");
  };

  const runMove = async (linked?: "keep" | "delete") => {
    if (moving) return;
    setMoving(true);
    setError(null);
    try {
      const res = await api.moveInvoiceToDocuments(
        current.id,
        linked ? { linked } : {}
      );
      if (res.kind === "ok") {
        setLinkedConflict(null);
        finishMove(linked === "delete");
        return;
      }
      const conflict = res.conflict;
      if (conflict.error === "linked_movement") {
        setLinkedConflict(conflict);
        return;
      }
      // El mismo archivo ya está en Documentos: ofrecemos quitarla de Facturas
      // (respetando lo que se eligió para el gasto/ingreso vinculado).
      setLinkedConflict(null);
      const where = conflict.existing_name
        ? `“${conflict.existing_name}”`
        : "otro documento";
      if (
        !window.confirm(`Ya está en Documentos como ${where}. ¿La quito de Facturas?`)
      ) {
        return;
      }
      await api.deleteInvoice(current.id, linked === "delete");
      finishMove(linked === "delete");
    } catch (e) {
      setLinkedConflict(null);
      setError(apiErrorMessage(e));
    } finally {
      setMoving(false);
    }
  };

  const handleMoveToDocuments = () => {
    if (!window.confirm("¿Mover esta factura a Documentos? Saldrá de Facturas.")) {
      return;
    }
    void runMove();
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
  // Chip "Registrada como gasto/ingreso" — ahora sin id visible (se accede al
  // detalle clickeando el chip → MovementQuickViewModal).
  const linkedLabel =
    current.expense_id != null
      ? "gasto"
      : current.extra_income_id != null
        ? "ingreso"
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

  return (
    <ModalShell open={true} onClose={handleClose} zIndex={50}>
      <div className="relative w-[920px] max-w-[96vw] max-h-[92vh] bg-surface rounded-[18px] border border-line shadow-2 flex flex-col overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-line/40 flex-none">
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
              <div className="flex flex-col gap-2 bg-warn-bg/70 border border-warn/30 rounded-md p-3">
                <div className="flex items-start gap-2 text-[12.5px] text-fg-2 leading-snug">
                  <AlertTriangle
                    size={14}
                    className="text-warn flex-none mt-0.5"
                    strokeWidth={2.4}
                  />
                  <span>
                    <strong className="font-bold text-fg-1">
                      Esta factura ya la habías subido antes.
                    </strong>{" "}
                    {dupes.length === 1
                      ? "Hay 1 versión más antigua con el mismo emisor, serie y número."
                      : `Hay ${dupes.length} versiones más antiguas con el mismo emisor, serie y número.`}{" "}
                    Revisa antes de registrar para no duplicar el movimiento.
                  </span>
                </div>
                <div className="flex flex-col gap-1.5">
                  {dupes.map((d) => {
                    const DupIcon = FILE_KIND_ICON[d.file_kind];
                    return (
                      <Tooltip
                        key={d.id}
                        label="Ver la factura existente para comparar"
                        side="top"
                        block
                      >
                        <button
                          onClick={() => setPreviewDup(d)}
                          className="pressable flex items-center gap-2.5 bg-surface rounded-md border border-line-2 p-2 text-left transition-all hover:border-brand/30 hover:shadow-glow-soft w-full"
                        >
                          <div className="w-10 h-10 flex-none rounded overflow-hidden bg-bg-deep border border-line-2 grid place-items-center">
                            {d.file_kind === "image" ? (
                              <img
                                src={api.invoiceFileUrl(d.id)}
                                alt=""
                                className="w-full h-full object-cover"
                              />
                            ) : (
                              <DupIcon
                                size={16}
                                className="text-fg-3"
                                strokeWidth={2.2}
                              />
                            )}
                          </div>
                          <div className="min-w-0 flex-1">
                            <div className="text-[12.5px] font-bold text-fg-1 truncate">
                              #{d.id} ·{" "}
                              {d.emisor_razon_social || d.original_filename}
                            </div>
                            <div className="text-[11px] text-fg-3 mt-0.5">
                              {d.serie && d.numero && (
                                <span className="font-mono tabular">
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
                          <Eye
                            size={13}
                            className="text-fg-3 flex-none"
                            strokeWidth={2.2}
                          />
                        </button>
                      </Tooltip>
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

            {/* ─── Save state machine ───
                Cinco estados visuales según (guardada × dirty × isPending × savedFlash):

                  1. Borrador (!guardada)                    → botón primary "Guardar datos"
                  2. Guardada limpio (!dirty, !flash)         → indicador pasivo sutil
                  3. Guardada con cambios (dirty)             → dot warn + botón "Actualizar datos"
                  4. Guardando (isPending)                    → botón con spinner
                  5. Recién guardada (flash 2s)               → "Cambios guardados ✓" + chequecito

                El passive indicator NO es un botón: es un texto pequeño con un
                check verde sutil. Esto rompe el patrón "success-state-as-button"
                que se sentía muy IA. */}
            <div className="self-start min-h-[42px] flex items-center gap-3 flex-wrap">
              <AnimatePresence mode="wait" initial={false}>
                {!current.guardada || isDirty || saveMutation.isPending ? (
                  // Estados activos: hay algo que hacer → botón visible
                  <motion.div
                    key="save-button"
                    initial={{ opacity: 0, y: 4 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -4 }}
                    transition={{ duration: 0.18, ease: [0.2, 0.8, 0.2, 1] }}
                    className="flex items-center gap-3"
                  >
                    {isDirty && current.guardada && !saveMutation.isPending && (
                      <span className="inline-flex items-center gap-1.5 text-[11.5px] text-warn font-semibold">
                        <span className="w-1.5 h-1.5 rounded-full bg-warn animate-pulse" />
                        Cambios sin guardar
                      </span>
                    )}
                    <Button
                      variant="primary"
                      icon={
                        saveMutation.isPending ? (
                          <Loader2 size={15} className="animate-spin" />
                        ) : (
                          <Save size={15} />
                        )
                      }
                      onClick={() => saveMutation.mutate()}
                      disabled={saveMutation.isPending}
                    >
                      {saveMutation.isPending
                        ? "Guardando…"
                        : current.guardada
                          ? "Actualizar datos"
                          : "Guardar datos"}
                    </Button>
                  </motion.div>
                ) : (
                  // Estado pasivo: nada que hacer → indicador sutil de estado.
                  // NO es un botón. Es solo un sello de "todo en orden".
                  <motion.div
                    key="save-indicator"
                    initial={{ opacity: 0, y: 4 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -4 }}
                    transition={{ duration: 0.18, ease: [0.2, 0.8, 0.2, 1] }}
                    className="inline-flex items-center gap-1.5 text-[12.5px] text-fg-3"
                    aria-live="polite"
                  >
                    <CheckCircle2
                      size={13}
                      className="text-worked-strong flex-none"
                      strokeWidth={2.4}
                    />
                    <span>
                      {savedFlash ? "Cambios guardados" : "Datos guardados"}
                    </span>
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
            {!current.guardada && (
              <span className="text-[11px] text-fg-3 -mt-2">
                La factura está como borrador. Pulsa "Guardar datos" o registra
                el gasto/ingreso para archivarla en el módulo.
              </span>
            )}

            {/* ─── Registro en el calendario ─── */}
            <div className="border-t border-line pt-4 mt-1">
              {registered && linkedKind && linkedId != null ? (
                <div className="flex items-center justify-between gap-2 bg-worked-bg border border-worked/30 rounded-md p-3">
                  <button
                    onClick={() => setViewMovement({ kind: linkedKind, id: linkedId })}
                    title={`Ver detalle del ${linkedKind} #${linkedId}`}
                    className="inline-flex items-center gap-2 text-sm text-worked-strong font-semibold hover:underline text-left"
                  >
                    <CheckCircle2 size={16} />
                    Registrada como {linkedLabel} en el calendario.
                  </button>
                  <Button
                    variant="secondary"
                    icon={<Pencil size={14} />}
                    onClick={() => setEditingReg(true)}
                    className="!h-9 flex-none"
                  >
                    Modificar registro
                  </Button>
                </div>
              ) : (
                <div className="flex flex-col gap-2">
                  <span className={FIELD_LABEL_CLS}>Registrar en el calendario</span>
                  {form.kind === "indeterminado" ? (
                    <span className="text-[11px] text-warn flex items-center gap-1.5">
                      <AlertTriangle size={13} />
                      Elige arriba el tipo de comprobante (Gasto o Ingreso) para
                      poder registrarlo.
                    </span>
                  ) : (
                    !current.guardada && (
                      <span className="text-[11px] text-fg-3">
                        Al registrar, la factura también se archiva en el módulo.
                      </span>
                    )
                  )}
                  <div className="flex gap-2">
                    <Button
                      variant="primary"
                      icon={<CheckCircle2 size={15} />}
                      onClick={() => setRegisterMode("gasto")}
                      disabled={form.kind !== "gasto"}
                      className="flex-1 justify-center"
                    >
                      Registrar gasto
                    </Button>
                    <Button
                      variant="secondary"
                      onClick={() => setRegisterMode("ingreso")}
                      disabled={form.kind !== "ingreso"}
                      className="flex-1 justify-center"
                    >
                      Registrar ingreso
                    </Button>
                  </div>
                </div>
              )}
            </div>

            {error && <div className="text-sm text-not-worked-strong">{error}</div>}

            {/* ─── Mover a Documentos / borrar la factura ─── */}
            <div className="border-t border-line pt-4 flex items-center gap-x-5 gap-y-2 flex-wrap">
              <button
                onClick={handleMoveToDocuments}
                disabled={moving}
                className="inline-flex items-center gap-1.5 text-sm text-brand hover:underline font-semibold disabled:opacity-40 disabled:no-underline"
              >
                {moving ? (
                  <Loader2 size={14} className="animate-spin" />
                ) : (
                  <FolderInput size={14} />
                )}
                {moving ? "Moviendo…" : "Mover a Documentos"}
              </button>
              <button
                onClick={() => setConfirmDelete(true)}
                disabled={moving}
                className="inline-flex items-center gap-1.5 text-sm text-not-worked-strong hover:underline font-semibold disabled:opacity-40"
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

      {/* Mover a Documentos una factura registrada: ¿qué pasa con el gasto/ingreso? */}
      {linkedConflict && (
        <ConfirmMoveLinkedDialog
          conflict={linkedConflict}
          moving={moving}
          onChoose={(linked) => void runMove(linked)}
          onCancel={() => setLinkedConflict(null)}
        />
      )}

      {/* Modal de registro (gasto con scope/reparto, o ingreso). */}
      {registerMode && (
        <RegisterMovementModal
          invoice={current}
          mode={registerMode}
          defaultCategoria={ocr?.sugerencia_categoria ?? null}
          onClose={() => setRegisterMode(null)}
          onRegistered={handleRegistered}
        />
      )}

      {/* Modal para modificar el movimiento ya registrado. */}
      {editingReg && linkedKind && linkedId != null && (
        <EditMovementModal
          kind={linkedKind}
          movementId={linkedId}
          onClose={() => setEditingReg(false)}
          onUnlinked={handleUnlinked}
        />
      )}

      {/* Quick-view del movimiento vinculado (al cliquear el chip "Registrada"). */}
      {viewMovement && (
        <MovementQuickViewModal
          kind={viewMovement.kind}
          movementId={viewMovement.id}
          onClose={() => setViewMovement(null)}
        />
      )}
    </ModalShell>
  );
}

/** Al mover a Documentos una factura registrada como gasto/ingreso, pregunta
 * con botones claros qué pasa con ese movimiento: se mantiene (queda en el
 * calendario, solo sin comprobante) o se borra también. Mismo patrón que
 * `ConfirmInvoiceDeleteDialog`. */
function ConfirmMoveLinkedDialog({
  conflict,
  moving,
  onChoose,
  onCancel,
}: {
  conflict: MoveConflict;
  moving: boolean;
  onChoose: (linked: "keep" | "delete") => void;
  onCancel: () => void;
}) {
  const kind = conflict.movement_kind ?? "gasto";
  const [choice, setChoice] = useState<"keep" | "delete" | null>(null);

  // Un gasto repartido entre varios buses se borra para TODOS: lo avisamos.
  const expenseId = conflict.expense_id ?? null;
  const expenseQuery = useQuery({
    queryKey: ["expense", expenseId],
    queryFn: () => api.getExpense(expenseId as number),
    enabled: kind === "gasto" && expenseId != null,
    staleTime: 60_000,
  });
  const shared =
    expenseQuery.data?.scope === "varios_buses" ||
    expenseQuery.data?.scope === "todos_los_buses";

  const choose = (linked: "keep" | "delete") => {
    setChoice(linked);
    onChoose(linked);
  };

  return (
    <ModalShell open={true} onClose={onCancel} zIndex={70}>
      <div className="relative w-[460px] max-w-[95vw] bg-surface rounded-[18px] border border-line shadow-2 p-6 overflow-hidden">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-md bg-warn-bg grid place-items-center shrink-0">
              <FolderInput size={16} className="text-warn" strokeWidth={2.4} />
            </div>
            <h3 className="m-0 text-[18px] font-bold text-ink tracking-tightest">
              Mover a Documentos
            </h3>
          </div>
          <IconButton
            icon={<X size={16} />}
            onClick={onCancel}
            ariaLabel="Cerrar"
            className="!w-8 !h-8 shrink-0"
          />
        </div>

        <p className="text-sm text-fg-1 font-semibold mb-2">{conflict.message}</p>
        <p className="text-sm text-fg-2 mb-4">
          La factura saldrá de Facturas y pasará a Documentos.
        </p>

        <div className="flex flex-col gap-3">
          <div className="flex flex-col gap-1">
            <Button
              variant="secondary"
              onClick={() => choose("keep")}
              disabled={moving}
              className="justify-center"
            >
              {moving && choice === "keep" ? "Moviendo…" : `Mantener el ${kind}`}
            </Button>
            <span className="text-[11.5px] text-fg-3 text-center">
              El {kind} se queda en el calendario, solo sin comprobante.
            </span>
          </div>
          <div className="flex flex-col gap-1">
            <Button
              variant="ink"
              icon={<Trash2 size={15} />}
              onClick={() => choose("delete")}
              disabled={moving}
              className="justify-center !bg-not-worked-strong hover:!opacity-90"
            >
              {moving && choice === "delete"
                ? "Moviendo…"
                : `Borrar el ${kind} también`}
            </Button>
            <span
              className={`text-[11.5px] text-center ${
                shared ? "text-not-worked-strong font-semibold" : "text-fg-3"
              }`}
            >
              {shared
                ? "Este gasto está repartido entre varios buses: se borrará en todos."
                : `El ${kind} se borra del calendario y de los reportes.`}
            </span>
          </div>
          <Button
            variant="secondary"
            onClick={onCancel}
            disabled={moving}
            className="justify-center !border-0 !bg-transparent text-fg-3"
          >
            Cancelar
          </Button>
        </div>
      </div>
    </ModalShell>
  );
}
