import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Divide,
  Eye,
  Loader2,
  Receipt,
  Save,
  Trash2,
  Unlink,
  Upload,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import type {
  Bus,
  Expense,
  ExpenseCategory,
  ExpenseScope,
  ExtraIncome,
  Invoice,
} from "@/lib/types";
import { toISODate } from "@/lib/format";
import { Button, IconButton } from "@/components/ui";
import InvoicePreviewModal from "./InvoicePreviewModal";
import InvoiceDuplicateDialog from "./InvoiceDuplicateDialog";
import MovementQuickViewModal from "./MovementQuickViewModal";
import PickInvoiceModal from "./PickInvoiceModal";
import {
  CATEGORIES,
  CATEGORY_LABELS,
  equalSplit,
  Field,
  FIELD_LABEL_CLS,
  INPUT_CLS,
  invoiceLabel,
  movementLabel,
  rebalanceShares,
} from "./shared";

const FACTURA_ACCEPT =
  "image/*,.jpg,.jpeg,.png,.webp,.heic,.heif,application/pdf,.pdf," +
  "application/xml,text/xml,.xml";

const SHARED_SCOPES: ExpenseScope[] = ["varios_buses", "todos_los_buses"];

const SCOPE_OPTIONS: { id: ExpenseScope; label: string }[] = [
  { id: "un_bus", label: "Un bus" },
  { id: "varios_buses", label: "Varios buses" },
  { id: "todos_los_buses", label: "Todos los buses" },
  { id: "extracurricular", label: "Extracurricular" },
];

/** Editor de un gasto/ingreso registrado.
 *
 * Permite corregir bus(es), fecha, monto, categoría (gasto) y descripción, o
 * quitarlo del calendario. Para gastos compartidos muestra el reparto por bus
 * editable. Con `showFactura`, muestra además la factura vinculada (ver / subir
 * / reemplazar) y ofrece sincronizar los datos OCR al reemplazarla. */
export default function RegisteredMovementCard({
  kind,
  movementId,
  buses,
  onUnlinked,
  showFactura = false,
}: {
  kind: "gasto" | "ingreso";
  movementId: number;
  buses: Bus[];
  onUnlinked: () => void;
  showFactura?: boolean;
}) {
  const queryClient = useQueryClient();
  const isExpense = kind === "gasto";
  const allBusIds = buses.map((b) => b.id);
  // En el calendario de un bus no ofrecemos "Extracurricular" (un gasto sin bus
  // no pertenece al calendario de ningún bus). Sí se ofrece al editar desde la
  // factura (showFactura=false).
  const scopeOptions = showFactura
    ? SCOPE_OPTIONS.filter((o) => o.id !== "extracurricular")
    : SCOPE_OPTIONS;

  const movementKey = [isExpense ? "expense" : "extra-income", movementId];
  const movementQuery = useQuery<Expense | ExtraIncome>({
    queryKey: movementKey,
    queryFn: (): Promise<Expense | ExtraIncome> =>
      isExpense ? api.getExpense(movementId) : api.getExtraIncome(movementId),
    // Siempre fresco al abrir (evita mostrar el bus viejo cacheado tras editar).
    staleTime: 0,
    refetchOnMount: "always",
  });

  // Campos comunes.
  const [fecha, setFecha] = useState("");
  const [monto, setMonto] = useState("");
  const [descripcion, setDescripcion] = useState("");
  const [categoria, setCategoria] = useState<ExpenseCategory>("otro");

  // Bus / alcance.
  const [scope, setScope] = useState<ExpenseScope>("un_bus");
  const [unBusId, setUnBusId] = useState<number | null>(null);
  const [selectedBuses, setSelectedBuses] = useState<number[]>([]);
  const [shares, setShares] = useState<Record<number, string>>({});

  const [error, setError] = useState<string | null>(null);
  const [savedFlash, setSavedFlash] = useState(false);
  const [appliedHint, setAppliedHint] = useState(false);
  // Duplicado exacto al adjuntar (guardamos el archivo para reintentar con force).
  const [pendingFile, setPendingFile] = useState<File | null>(null);
  const [dupExisting, setDupExisting] = useState<Invoice | null>(null);
  // Confirmación al quitar del calendario (cuando hay factura vinculada).
  const [confirmRemove, setConfirmRemove] = useState(false);
  // Quick-view de otro gasto/ingreso (ej. el registrado por la factura duplicada).
  const [quickView, setQuickView] = useState<
    { kind: "gasto" | "ingreso"; id: number } | null
  >(null);
  // Picker de facturas sin vincular (modo "Subir factura" = attach, modo
  // "Reemplazar foto" = replace; la elegida sustituye a la actual).
  const [pickerMode, setPickerMode] = useState<"attach" | "replace" | null>(null);

  // Cargar datos del movimiento al form.
  useEffect(() => {
    const m = movementQuery.data;
    if (!m) return;
    setFecha(m.fecha);
    setMonto(m.monto);
    setDescripcion(m.descripcion);
    if (isExpense) {
      const e = m as Expense;
      setCategoria((e.categoria as ExpenseCategory) ?? "otro");
      const sc = e.scope ?? "un_bus";
      setScope(sc);
      setUnBusId(sc === "un_bus" ? (e.bus_id ?? null) : null);
      if (e.buses && e.buses.length) {
        setSelectedBuses(e.buses.map((b) => b.bus_id));
        setShares(
          Object.fromEntries(e.buses.map((b) => [b.bus_id, b.monto_parte]))
        );
      } else {
        setSelectedBuses([]);
        setShares({});
      }
    } else {
      setUnBusId(m.bus_id ?? null);
    }
  }, [movementQuery.data, isExpense]);

  const isShared = isExpense && SHARED_SCOPES.includes(scope);
  const activeBusIds = selectedBuses;
  const montoNum = Number(monto) || 0;
  const sharesSum = activeBusIds.reduce(
    (s, id) => s + (Number(shares[id]) || 0),
    0
  );
  const sharesMatch = Math.abs(sharesSum - montoNum) < 0.005;

  const changeScope = (s: ExpenseScope) => {
    setScope(s);
    if (s === "todos_los_buses") {
      setSelectedBuses(allBusIds);
      setShares(equalSplit(montoNum, allBusIds));
    } else if (s === "varios_buses") {
      if (selectedBuses.length) setShares(equalSplit(montoNum, selectedBuses));
    }
  };

  const toggleBus = (id: number) => {
    const next = selectedBuses.includes(id)
      ? selectedBuses.filter((x) => x !== id)
      : [...selectedBuses, id];
    setSelectedBuses(next);
    setShares(equalSplit(montoNum, next));
  };

  const redistribute = () => setShares(equalSplit(montoNum, activeBusIds));

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["invoices"] });
    queryClient.invalidateQueries({ queryKey: ["calendar"] });
    queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    queryClient.invalidateQueries({ queryKey: ["expenses"] });
  };

  const saveMutation = useMutation({
    mutationFn: (): Promise<Expense | ExtraIncome> => {
      const desc = descripcion.trim();
      if (!isExpense) {
        if (unBusId == null) throw new Error("El ingreso necesita un bus.");
        return api.updateExtraIncome(movementId, {
          bus_id: unBusId,
          fecha,
          monto,
          descripcion: desc,
        });
      }
      if (scope === "un_bus") {
        if (unBusId == null) throw new Error("Elegí el bus del gasto.");
        return api.updateExpense(movementId, {
          scope: "un_bus",
          bus_id: unBusId,
          fecha,
          monto,
          descripcion: desc,
          categoria,
        });
      }
      if (scope === "extracurricular") {
        return api.updateExpense(movementId, {
          scope: "extracurricular",
          bus_id: null,
          fecha,
          monto,
          descripcion: desc,
          categoria,
        });
      }
      // compartido
      if (activeBusIds.length === 0) {
        throw new Error("Elegí al menos un bus para repartir el gasto.");
      }
      if (!sharesMatch) {
        throw new Error("El reparto no coincide con el monto total.");
      }
      return api.updateExpense(movementId, {
        scope,
        fecha,
        monto,
        descripcion: desc,
        categoria,
        buses: activeBusIds.map((id) => ({
          bus_id: id,
          monto_parte: shares[id] ?? "0",
        })),
      });
    },
    onSuccess: (data) => {
      // Refrescar la caché de este movimiento con lo guardado (sino al reabrir
      // el form se rellena con datos viejos, ej. el bus anterior).
      queryClient.setQueryData(movementKey, data);
      invalidate();
      setError(null);
      setAppliedHint(false);
      setSavedFlash(true);
      setTimeout(() => setSavedFlash(false), 2000);
    },
    onError: (e: Error) => setError(e.message),
  });

  const removeMutation = useMutation({
    mutationFn: async ({ alsoInvoice }: { alsoInvoice: boolean }) => {
      // Borrar la factura primero (si se pidió); luego el movimiento.
      if (alsoInvoice && linkedInvoice) {
        await api.deleteInvoice(linkedInvoice.id);
      }
      return isExpense
        ? api.deleteExpense(movementId)
        : api.deleteExtraIncome(movementId);
    },
    onSuccess: () => {
      setConfirmRemove(false);
      invalidate();
      onUnlinked();
    },
    onError: (e: Error) => setError(e.message),
  });

  const onRemoveClick = () => {
    // Si hay factura vinculada, preguntamos si también borrarla.
    if (showFactura && linkedInvoice) setConfirmRemove(true);
    else removeMutation.mutate({ alsoInvoice: false });
  };

  // ─── Factura vinculada (opcional) ───
  const facturaInputRef = useRef<HTMLInputElement>(null);
  const [previewInvoice, setPreviewInvoice] = useState<Invoice | null>(null);
  const [pendingInvoice, setPendingInvoice] = useState<Invoice | null>(null);
  const facturaQuery = useQuery({
    queryKey: ["invoice-for-movement", kind, movementId],
    queryFn: () =>
      api.getInvoiceForMovement(
        isExpense ? { expenseId: movementId } : { incomeId: movementId }
      ),
    enabled: showFactura,
    staleTime: 0,
  });
  const linkedInvoice = facturaQuery.data ?? null;

  // Posibles duplicados de la factura vinculada (para avisar en el calendario).
  const dupesQuery = useQuery({
    queryKey: ["invoice-dupes", linkedInvoice?.id],
    queryFn: () => api.getInvoiceDuplicates(linkedInvoice!.id),
    enabled: showFactura && !!linkedInvoice,
    staleTime: 0,
  });
  const linkedDupes = dupesQuery.data ?? [];

  const attachMutation = useMutation({
    mutationFn: ({ file, force }: { file: File; force?: boolean }) => {
      // El backend reemplaza (borra la anterior) y chequea duplicados por hash.
      const opts = { force, replace: !!linkedInvoice };
      return isExpense
        ? api.attachInvoiceToExpense(movementId, file, opts)
        : api.attachInvoiceToIncome(movementId, file, opts);
    },
    onSuccess: (res, vars) => {
      // Duplicado exacto: guardamos el archivo para reintentar con "Subir igual".
      if (res.duplicate_of && !res.invoice) {
        setPendingFile(vars.file);
        setDupExisting(res.duplicate_of);
        return;
      }
      setError(null);
      setPendingFile(null);
      setDupExisting(null);
      facturaQuery.refetch();
      queryClient.invalidateQueries({ queryKey: ["invoices"] });
      queryClient.invalidateQueries({ queryKey: ["expenses"] });
      // Ofrecer sincronizar los datos OCR de la nueva factura al registro.
      if (res.invoice) setPendingInvoice(res.invoice);
    },
    onError: (e: Error) => setError(e.message),
  });

  const onPickFactura = (ev: ChangeEvent<HTMLInputElement>) => {
    const file = ev.target.files?.[0];
    ev.target.value = "";
    if (file) attachMutation.mutate({ file });
  };

  // Vincular una factura existente (sin movimiento) a este gasto/ingreso, en
  // vez de subir un duplicado nuevo. Solo aplica cuando el movimiento no tiene
  // factura todavía.
  const useExistingMutation = useMutation({
    mutationFn: ({
      existingId,
      replace,
    }: {
      existingId: number;
      replace?: boolean;
    }) =>
      isExpense
        ? api.linkInvoiceToExpense(existingId, movementId, { replace })
        : api.linkInvoiceToIncome(existingId, movementId, { replace }),
    onSuccess: (linkedInv) => {
      setError(null);
      setDupExisting(null);
      setPendingFile(null);
      setPickerMode(null);
      facturaQuery.refetch();
      queryClient.invalidateQueries({ queryKey: ["invoices"] });
      queryClient.invalidateQueries({ queryKey: ["expenses"] });
      // Ofrecer sincronizar datos OCR de la factura recién vinculada.
      setPendingInvoice(linkedInv);
    },
    onError: (e: Error) => setError(e.message),
  });

  // Aplicar monto/descripción/fecha detectados de la nueva factura al form
  // (el usuario revisa y guarda con el botón de abajo).
  const applyInvoiceData = (newFecha: string) => {
    const inv = pendingInvoice;
    if (!inv) return;
    if (inv.monto_total != null) {
      setMonto(inv.monto_total);
      if (isShared) {
        setShares(equalSplit(Number(inv.monto_total) || 0, activeBusIds));
      }
    }
    setDescripcion(inv.descripcion || inv.emisor_razon_social || descripcion);
    if (newFecha) setFecha(newFecha);
    setPendingInvoice(null);
    setAppliedHint(true);
  };

  if (movementQuery.isLoading) {
    return (
      <div className="text-sm text-fg-3">Cargando el {kind} registrado…</div>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      {/* Alcance (solo gasto) */}
      {isExpense && (
        <div className="flex flex-col gap-1.5">
          <span className={FIELD_LABEL_CLS}>Alcance</span>
          <div className="flex flex-wrap gap-2">
            {scopeOptions.map((o) => (
              <button
                key={o.id}
                onClick={() => changeScope(o.id)}
                className={`px-3 py-1.5 rounded-pill text-sm font-semibold border transition-colors ${
                  scope === o.id
                    ? "bg-brand text-white border-brand"
                    : "bg-bg text-fg-2 border-line hover:bg-surface-2"
                }`}
              >
                {o.label}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Bus (un_bus o ingreso) */}
      {(!isExpense || scope === "un_bus") && (
        <Field label={isExpense ? "Bus del gasto" : "Bus del ingreso"}>
          <select
            className={INPUT_CLS}
            value={unBusId ?? ""}
            onChange={(e) =>
              setUnBusId(e.target.value ? Number(e.target.value) : null)
            }
          >
            <option value="">— Elegí un bus —</option>
            {buses.map((b) => (
              <option key={b.id} value={b.id}>
                {b.alias} · {b.placa}
              </option>
            ))}
          </select>
        </Field>
      )}

      {isExpense && scope === "extracurricular" && (
        <div className="text-xs text-fg-3">
          Gasto del negocio sin bus (administrativo). Cuenta en el total pero no
          en la rentabilidad de un bus.
        </div>
      )}

      {/* Reparto (compartido) */}
      {isShared && (
        <div className="flex flex-col gap-2">
          <div className="flex items-center justify-between">
            <span className={FIELD_LABEL_CLS}>
              {scope === "todos_los_buses"
                ? "Reparto entre todos los buses"
                : "Elegí los buses y su parte"}
            </span>
            <button
              onClick={redistribute}
              className="inline-flex items-center gap-1 text-xs font-semibold text-brand hover:underline"
            >
              <Divide size={12} /> Repartir equitativo
            </button>
          </div>
          <div className="flex flex-col gap-1.5">
            {buses.map((b) => {
              const checked = selectedBuses.includes(b.id);
              const locked = scope === "todos_los_buses";
              return (
                <div
                  key={b.id}
                  className={`flex items-center gap-3 rounded-md border p-2 ${
                    checked ? "border-brand-200 bg-brand-50/40" : "border-line"
                  }`}
                >
                  <label className="flex items-center gap-2 flex-1 min-w-0 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={checked}
                      disabled={locked}
                      onChange={() => toggleBus(b.id)}
                    />
                    <span className="font-mono font-bold lowercase text-sm">
                      {b.alias}
                    </span>
                    <span className="text-xs text-fg-3 truncate">{b.placa}</span>
                  </label>
                  {checked && (
                    <div className="flex items-center gap-1 flex-none">
                      <span className="text-xs text-fg-3">S/</span>
                      <input
                        type="number"
                        min={0}
                        step="0.01"
                        value={shares[b.id] ?? ""}
                        onChange={(e) =>
                          setShares((p) =>
                            rebalanceShares(
                              p,
                              b.id,
                              e.target.value,
                              montoNum,
                              activeBusIds
                            )
                          )
                        }
                        className="w-24 px-2 py-1 rounded border border-line-2 bg-bg text-sm font-mono text-right"
                      />
                    </div>
                  )}
                </div>
              );
            })}
          </div>
          <div
            className={`text-xs font-semibold flex items-center gap-1.5 ${
              sharesMatch ? "text-worked-strong" : "text-warn"
            }`}
          >
            {sharesMatch ? (
              <CheckCircle2 size={13} />
            ) : (
              <AlertTriangle size={13} />
            )}
            Reparto: S/ {sharesSum.toFixed(2)} de S/ {montoNum.toFixed(2)}
            {!sharesMatch && " — debe coincidir con el total"}
          </div>
        </div>
      )}

      {/* Fecha + monto + categoría + descripción */}
      <div className="grid grid-cols-2 gap-3">
        <Field label="Fecha en el calendario">
          <input
            type="date"
            className={`${INPUT_CLS} font-mono`}
            value={fecha}
            onChange={(e) => setFecha(e.target.value)}
          />
        </Field>
        <Field label={isShared ? "Monto total" : "Monto"}>
          <input
            type="number"
            min={0}
            step="0.01"
            className={`${INPUT_CLS} font-mono`}
            value={monto}
            onChange={(e) => setMonto(e.target.value)}
          />
        </Field>
        {isExpense && (
          <Field label="Categoría">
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
        <div className={isExpense ? "col-span-1" : "col-span-2"}>
          <Field label="Descripción">
            <input
              className={INPUT_CLS}
              value={descripcion}
              onChange={(e) => setDescripcion(e.target.value)}
            />
          </Field>
        </div>
      </div>

      {error && <div className="text-sm text-not-worked-strong">{error}</div>}
      {appliedHint && (
        <div className="text-xs font-semibold text-warn flex items-center gap-1.5">
          <AlertTriangle size={13} />
          Apliqué los datos de la factura. Revisá y guardá los cambios.
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <Button
          variant="primary"
          icon={savedFlash ? <CheckCircle2 size={15} /> : <Save size={15} />}
          onClick={() => saveMutation.mutate()}
          disabled={saveMutation.isPending}
        >
          {savedFlash
            ? "Guardado"
            : saveMutation.isPending
              ? "Guardando…"
              : "Guardar cambios del registro"}
        </Button>
        <button
          onClick={onRemoveClick}
          disabled={removeMutation.isPending}
          className="inline-flex items-center gap-1.5 text-sm text-not-worked-strong hover:underline font-semibold disabled:opacity-50"
        >
          <Unlink size={14} />
          {removeMutation.isPending ? "Quitando…" : "Quitar del calendario"}
        </button>
      </div>

      {/* Factura vinculada (en el contexto del calendario) */}
      {showFactura && (
        <div className="border-t border-line pt-3 flex flex-col gap-2">
          <input
            ref={facturaInputRef}
            type="file"
            accept={FACTURA_ACCEPT}
            onChange={onPickFactura}
            className="hidden"
          />
          <span className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.04em]">
            Factura / comprobante
          </span>

          {/* Aviso: la factura vinculada tiene posibles duplicados. */}
          {linkedInvoice && linkedDupes.length > 0 && (
            <div className="flex flex-col gap-1.5 bg-warn-bg border border-warn/40 rounded-md p-2.5">
              {linkedDupes.map((d) => {
                const dupRegistered =
                  d.expense_id != null || d.extra_income_id != null;
                const dupKind =
                  d.expense_id != null
                    ? "gasto"
                    : d.extra_income_id != null
                      ? "ingreso"
                      : null;
                return (
                  <div
                    key={d.id}
                    className="flex items-start gap-2 text-xs text-fg-2"
                  >
                    <AlertTriangle
                      size={13}
                      className="text-warn flex-none mt-0.5"
                    />
                    <div className="min-w-0 flex-1">
                      <div>
                        {dupRegistered && dupKind ? (
                          <>
                            Posible duplicado: ya registrada como{" "}
                            <strong>
                              {d.linked_movement_fecha
                                ? movementLabel(
                                    dupKind,
                                    d.linked_movement_fecha,
                                    d.monto_total
                                  )
                                : `${dupKind === "gasto" ? "Gasto" : "Ingreso"} #${
                                    d.expense_id ?? d.extra_income_id
                                  }`}
                            </strong>
                            .
                          </>
                        ) : (
                          <>
                            Posible duplicado en la base de datos —{" "}
                            factura <strong>{invoiceLabel(d)}</strong> sin
                            vincular a ningún movimiento.
                          </>
                        )}
                      </div>
                      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 mt-0.5">
                        {dupRegistered && dupKind && (
                          <button
                            onClick={() =>
                              setQuickView({
                                kind: dupKind,
                                id: (d.expense_id ?? d.extra_income_id) as number,
                              })
                            }
                            title={`Ver ${dupKind} #${d.expense_id ?? d.extra_income_id}`}
                            className="inline-flex items-center gap-1 text-xs font-semibold text-brand hover:underline"
                          >
                            <Eye size={12} /> Ver {dupKind}
                          </button>
                        )}
                        <button
                          onClick={() => setPreviewInvoice(d)}
                          title={`Factura #${d.id}`}
                          className="inline-flex items-center gap-1 text-xs font-semibold text-brand hover:underline"
                        >
                          <Receipt size={12} /> Ver factura {invoiceLabel(d)}
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {facturaQuery.isLoading ? (
            <span className="text-xs text-fg-3">Buscando factura…</span>
          ) : linkedInvoice ? (
            <div className="flex flex-wrap items-center gap-3">
              <button
                onClick={() => setPreviewInvoice(linkedInvoice)}
                title={`Factura #${linkedInvoice.id}`}
                className="inline-flex items-center gap-1 text-xs font-semibold text-brand hover:underline"
              >
                <Receipt size={13} /> Ver factura {invoiceLabel(linkedInvoice)}
              </button>
              <button
                onClick={() => setPickerMode("replace")}
                disabled={attachMutation.isPending}
                className="inline-flex items-center gap-1 text-xs font-semibold text-fg-3 hover:text-brand disabled:opacity-50"
              >
                {attachMutation.isPending ? (
                  <Loader2 size={13} className="animate-spin" />
                ) : (
                  <Upload size={13} />
                )}
                {attachMutation.isPending ? "Subiendo…" : "Reemplazar factura"}
              </button>
            </div>
          ) : (
            <button
              onClick={() => setPickerMode("attach")}
              disabled={attachMutation.isPending}
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-fg-3 hover:text-brand disabled:opacity-50 self-start"
            >
              {attachMutation.isPending ? (
                <Loader2 size={13} className="animate-spin" />
              ) : (
                <Upload size={13} />
              )}
              {attachMutation.isPending ? "Subiendo…" : "Adjuntar factura"}
            </button>
          )}
        </div>
      )}

      {previewInvoice && (
        <InvoicePreviewModal
          invoice={previewInvoice}
          zClass="z-[80]"
          onClose={() => setPreviewInvoice(null)}
        />
      )}

      {pendingInvoice && (
        <ApplyInvoiceDataModal
          invoice={pendingInvoice}
          onApply={applyInvoiceData}
          onClose={() => setPendingInvoice(null)}
        />
      )}

      {dupExisting && pendingFile && (
        <InvoiceDuplicateDialog
          existing={dupExisting}
          uploading={
            attachMutation.isPending || useExistingMutation.isPending
          }
          onUploadAnyway={() =>
            attachMutation.mutate({ file: pendingFile, force: true })
          }
          // "Usar la existente" solo aplica cuando NO hay factura vinculada
          // (en "reemplazar foto" no se puede porque el gasto ya tiene factura).
          onUseExisting={
            !linkedInvoice
              ? () =>
                  useExistingMutation.mutate({ existingId: dupExisting.id })
              : undefined
          }
          onCancel={() => {
            setDupExisting(null);
            setPendingFile(null);
          }}
        />
      )}

      {confirmRemove && (
        <RemoveMovementDialog
          kind={kind}
          invoice={linkedInvoice}
          pending={removeMutation.isPending}
          onCancel={() => setConfirmRemove(false)}
          onConfirm={(alsoInvoice) => removeMutation.mutate({ alsoInvoice })}
        />
      )}

      {quickView && (
        <MovementQuickViewModal
          kind={quickView.kind}
          movementId={quickView.id}
          onClose={() => setQuickView(null)}
        />
      )}

      {pickerMode && (
        <PickInvoiceModal
          mode={pickerMode}
          onPickExisting={(inv) =>
            useExistingMutation.mutate({
              existingId: inv.id,
              replace: pickerMode === "replace",
            })
          }
          onUploadNew={() => {
            setPickerMode(null);
            facturaInputRef.current?.click();
          }}
          onClose={() => setPickerMode(null)}
        />
      )}
    </div>
  );
}

/** Confirmación al quitar un gasto/ingreso del calendario que tiene factura
 * vinculada: pregunta si borrar también la factura de la base de datos. */
function RemoveMovementDialog({
  kind,
  invoice,
  pending,
  onCancel,
  onConfirm,
}: {
  kind: "gasto" | "ingreso";
  invoice: Invoice | null;
  pending: boolean;
  onCancel: () => void;
  onConfirm: (alsoInvoice: boolean) => void;
}) {
  return (
    <div className="fixed inset-0 z-[80] flex items-center justify-center p-4">
      <div onClick={onCancel} className="absolute inset-0 bg-ink/55" />
      <div className="relative w-[460px] max-w-[95vw] bg-surface rounded-lg p-6 shadow-3">
        <div className="flex items-center gap-2 text-not-worked-strong mb-3">
          <AlertTriangle size={20} />
          <h3 className="m-0 text-lg font-bold text-fg-1">
            Quitar {kind} del calendario
          </h3>
        </div>
        <p className="text-sm text-fg-2 mb-5">
          Vas a quitar este {kind} del calendario. Tiene la factura{" "}
          <span className="font-mono font-semibold">
            {invoice ? invoiceLabel(invoice) : "—"}
          </span>{" "}
          vinculada. ¿Querés borrar también la factura de la base de datos, o
          dejarla guardada (quedará como "sin registrar")?
        </p>
        <div className="flex flex-col gap-2">
          <Button
            variant="secondary"
            onClick={() => onConfirm(false)}
            disabled={pending}
            className="justify-center"
          >
            Quitar solo el {kind} (dejar la factura)
          </Button>
          <button
            onClick={() => onConfirm(true)}
            disabled={pending}
            className="inline-flex items-center justify-center gap-2 px-4 h-10 rounded-md font-semibold text-sm bg-not-worked-strong text-white hover:opacity-90 disabled:opacity-50 transition-opacity"
          >
            <Trash2 size={15} />
            {pending ? "Quitando…" : "Quitar y borrar la factura"}
          </button>
          <button
            onClick={onCancel}
            disabled={pending}
            className="text-sm text-fg-3 hover:underline mt-1 disabled:opacity-50"
          >
            Cancelar
          </button>
        </div>
      </div>
    </div>
  );
}

/** Modal que aparece tras subir/reemplazar una factura: ofrece usar los datos
 * OCR (monto, descripción) y elegir qué fecha aplicar al registro. */
function ApplyInvoiceDataModal({
  invoice,
  onApply,
  onClose,
}: {
  invoice: Invoice;
  onApply: (fecha: string) => void;
  onClose: () => void;
}) {
  const today = toISODate(new Date());
  const [mode, setMode] = useState<"factura" | "hoy" | "custom">(
    invoice.fecha_factura ? "factura" : "hoy"
  );
  const [customFecha, setCustomFecha] = useState(
    invoice.fecha_factura ?? today
  );

  const chosenFecha =
    mode === "factura"
      ? (invoice.fecha_factura ?? "")
      : mode === "hoy"
        ? today
        : customFecha;

  const fechaOpts: {
    id: "factura" | "hoy" | "custom";
    label: string;
    dis: boolean;
  }[] = [
    { id: "factura", label: "Fecha de la factura", dis: !invoice.fecha_factura },
    { id: "hoy", label: "Hoy", dis: false },
    { id: "custom", label: "Manual", dis: false },
  ];

  return (
    <div className="fixed inset-0 z-[80] flex items-center justify-center p-4">
      <div onClick={onClose} className="absolute inset-0 bg-ink/55" />
      <div className="relative w-[460px] max-w-[95vw] bg-surface rounded-lg shadow-3 flex flex-col overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4 border-b border-line">
          <h3 className="m-0 text-base font-bold">Datos de la nueva factura</h3>
          <IconButton
            icon={<X size={18} />}
            onClick={onClose}
            ariaLabel="Cerrar"
          />
        </div>
        <div className="p-5 flex flex-col gap-4">
          <p className="text-sm text-fg-2 m-0">
            Detecté estos datos del comprobante. ¿Querés usarlos para actualizar
            el registro?
          </p>
          <div className="flex flex-col gap-1.5 text-sm">
            <div className="flex items-center justify-between gap-3">
              <span className="text-fg-3 flex-none">Monto</span>
              <span className="font-mono font-semibold">
                {invoice.monto_total != null
                  ? `S/ ${invoice.monto_total}`
                  : "— no detectado —"}
              </span>
            </div>
            <div className="flex items-center justify-between gap-3">
              <span className="text-fg-3 flex-none">Descripción</span>
              <span className="text-right truncate">
                {invoice.descripcion || invoice.emisor_razon_social || "—"}
              </span>
            </div>
          </div>

          <div className="flex flex-col gap-1.5">
            <span className={FIELD_LABEL_CLS}>Fecha en el calendario</span>
            <div className="flex flex-wrap items-center gap-2">
              {fechaOpts.map((o) => (
                <button
                  key={o.id}
                  disabled={o.dis}
                  onClick={() => setMode(o.id)}
                  className={`px-2.5 py-1.5 rounded-md text-xs font-semibold border transition-colors disabled:opacity-40 ${
                    mode === o.id
                      ? "bg-brand text-white border-brand"
                      : "bg-bg text-fg-2 border-line hover:bg-surface-2"
                  }`}
                >
                  {o.label}
                </button>
              ))}
              {mode === "custom" && (
                <input
                  type="date"
                  className={`${INPUT_CLS} font-mono w-[150px]`}
                  value={customFecha}
                  onChange={(e) => setCustomFecha(e.target.value)}
                />
              )}
            </div>
          </div>
        </div>
        <div className="flex gap-2 px-5 py-4 border-t border-line">
          <Button
            variant="secondary"
            onClick={onClose}
            className="flex-1 justify-center"
          >
            Mantener actual
          </Button>
          <Button
            variant="primary"
            icon={<CheckCircle2 size={15} />}
            onClick={() => onApply(chosenFecha)}
            className="flex-1 justify-center"
          >
            Usar estos datos
          </Button>
        </div>
      </div>
    </div>
  );
}
