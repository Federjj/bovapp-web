import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Divide, Loader2, X } from "lucide-react";
import { api } from "@/lib/api";
import type { ExpenseCategory, ExpenseScope, Invoice } from "@/lib/types";
import { toISODate } from "@/lib/format";
import { Button, IconButton, ModalShell } from "@/components/ui";
import {
  CATEGORIES,
  CATEGORY_LABELS,
  equalSplit,
  Field,
  FIELD_LABEL_CLS,
  INPUT_CLS,
  rebalanceShares,
} from "./shared";

type FechaMode = "factura" | "hoy" | "custom";

const SCOPE_OPTIONS: { id: ExpenseScope; label: string }[] = [
  { id: "un_bus", label: "Un bus" },
  { id: "varios_buses", label: "Varios buses" },
  { id: "todos_los_buses", label: "Todos los buses" },
  { id: "extracurricular", label: "Extracurricular" },
];

export default function RegisterMovementModal({
  invoice,
  mode,
  defaultCategoria,
  onClose,
  onRegistered,
}: {
  invoice: Invoice;
  mode: "gasto" | "ingreso";
  defaultCategoria?: string | null;
  onClose: () => void;
  onRegistered: () => void;
}) {
  const queryClient = useQueryClient();
  const busesQuery = useQuery({ queryKey: ["buses"], queryFn: api.listBuses });
  const buses = busesQuery.data ?? [];
  const allBusIds = buses.map((b) => b.id);

  const [monto, setMonto] = useState(invoice.monto_total ?? "");
  const [descripcion, setDescripcion] = useState(invoice.descripcion ?? "");
  const [fechaMode, setFechaMode] = useState<FechaMode>(
    invoice.fecha_factura ? "factura" : "hoy"
  );
  const [customFecha, setCustomFecha] = useState<string>(
    invoice.fecha_factura ?? toISODate(new Date())
  );

  const [scope, setScope] = useState<ExpenseScope>("un_bus");
  const [unBusId, setUnBusId] = useState<number | null>(invoice.bus_id ?? null);
  const [selectedBuses, setSelectedBuses] = useState<number[]>([]);
  const [shares, setShares] = useState<Record<number, string>>({});

  const initialCat = (defaultCategoria ?? "") as ExpenseCategory;
  const [categoria, setCategoria] = useState<ExpenseCategory>(
    CATEGORIES.includes(initialCat) ? initialCat : "otro"
  );
  const [error, setError] = useState<string | null>(null);

  const isShared = scope === "varios_buses" || scope === "todos_los_buses";
  const activeBusIds = scope === "todos_los_buses" ? allBusIds : selectedBuses;
  const selectedKey = [...activeBusIds].sort((a, b) => a - b).join(",");

  // "Todos los buses" → seleccionar todos automáticamente.
  useEffect(() => {
    if (scope === "todos_los_buses") setSelectedBuses(allBusIds);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scope, buses.length]);

  // Al cambiar el conjunto de buses (no el monto), repartir equitativo.
  useEffect(() => {
    if (isShared) setShares(equalSplit(Number(monto) || 0, activeBusIds));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scope, selectedKey]);

  const toggleBus = (id: number) =>
    setSelectedBuses((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );

  const redistribute = () =>
    setShares(equalSplit(Number(monto) || 0, activeBusIds));

  const montoNum = Number(monto) || 0;
  const sharesSum = activeBusIds.reduce(
    (s, id) => s + (Number(shares[id]) || 0),
    0
  );
  const sharesMatch = Math.abs(sharesSum - montoNum) < 0.005;

  const effectiveFecha = (): string | undefined => {
    if (fechaMode === "hoy") return toISODate(new Date());
    if (fechaMode === "custom") return customFecha || undefined;
    return invoice.fecha_factura ?? undefined;
  };

  const registerMutation = useMutation({
    mutationFn: () => {
      const fecha = effectiveFecha();
      const montoStr = monto.trim() || undefined;
      const desc = descripcion.trim() || undefined;
      if (mode === "ingreso") {
        if (unBusId == null) throw new Error("Elegí un bus para el ingreso.");
        return api.registerInvoiceAsIncome(invoice.id, {
          bus_id: unBusId,
          fecha,
          monto: montoStr,
          descripcion: desc,
        });
      }
      // gasto
      if (scope === "un_bus") {
        if (unBusId == null) throw new Error("Elegí el bus del gasto.");
        return api.registerInvoiceAsExpense(invoice.id, {
          scope: "un_bus",
          bus_id: unBusId,
          categoria,
          fecha,
          monto: montoStr,
          descripcion: desc,
        });
      }
      if (scope === "extracurricular") {
        return api.registerInvoiceAsExpense(invoice.id, {
          scope: "extracurricular",
          categoria,
          fecha,
          monto: montoStr,
          descripcion: desc,
        });
      }
      // compartido
      if (activeBusIds.length === 0) {
        throw new Error("Elegí al menos un bus para repartir el gasto.");
      }
      if (!sharesMatch) {
        throw new Error("El reparto no coincide con el monto total.");
      }
      return api.registerInvoiceAsExpense(invoice.id, {
        scope,
        categoria,
        fecha,
        monto: montoStr,
        descripcion: desc,
        buses: activeBusIds.map((id) => ({
          bus_id: id,
          monto_parte: shares[id] ?? "0",
        })),
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["invoices"] });
      queryClient.invalidateQueries({ queryKey: ["invoice", invoice.id] });
      queryClient.invalidateQueries({ queryKey: ["expenses"] });
      queryClient.invalidateQueries({ queryKey: ["calendar"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      onRegistered();
    },
    onError: (e: Error) => setError(e.message),
  });

  const canRegister =
    mode === "ingreso"
      ? unBusId != null
      : scope === "un_bus"
        ? unBusId != null
        : scope === "extracurricular"
          ? true
          : activeBusIds.length > 0 && sharesMatch;

  return (
    <ModalShell open={true} onClose={onClose} zIndex={65}>
      <div className="relative w-[560px] max-w-[95vw] max-h-[92vh] bg-surface rounded-[18px] border border-line shadow-2 flex flex-col overflow-hidden">
        <div className="flex items-center justify-between px-6 py-4 border-b border-line/40 flex-none">
          <h3 className="m-0 text-[18px] font-bold text-ink tracking-tightest">
            {mode === "ingreso" ? "Registrar ingreso" : "Registrar gasto"}
          </h3>
          <IconButton
            icon={<X size={16} />}
            onClick={onClose}
            ariaLabel="Cerrar"
            className="!w-8 !h-8 shrink-0"
          />
        </div>

        <div className="flex-1 overflow-auto p-5 flex flex-col gap-4">
          {/* Alcance (solo gasto) */}
          {mode === "gasto" && (
            <div className="flex flex-col gap-1.5">
              <span className={FIELD_LABEL_CLS}>Alcance</span>
              <div className="flex flex-wrap gap-2">
                {SCOPE_OPTIONS.map((o) => (
                  <button
                    key={o.id}
                    onClick={() => setScope(o.id)}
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

          {/* Selección de bus(es) */}
          {(mode === "ingreso" || scope === "un_bus") && (
            <Field label={mode === "ingreso" ? "Bus del ingreso" : "Bus del gasto"}>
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

          {mode === "gasto" && scope === "extracurricular" && (
            <div className="text-xs text-fg-3">
              Gasto del negocio sin bus (administrativo). Cuenta en el total pero no
              en la rentabilidad de un bus.
            </div>
          )}

          {/* Reparto (compartido) */}
          {mode === "gasto" && isShared && (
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
                  const checked = activeBusIds.includes(b.id);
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
                                  Number(monto) || 0,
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

          {/* Monto + categoría */}
          <div className="grid grid-cols-2 gap-3">
            <Field label="Monto total">
              <input
                type="number"
                min={0}
                step="0.01"
                className={`${INPUT_CLS} font-mono`}
                value={monto}
                onChange={(e) => setMonto(e.target.value)}
              />
            </Field>
            {mode === "gasto" && (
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
          </div>

          <Field label="Descripción">
            <input
              className={INPUT_CLS}
              value={descripcion}
              onChange={(e) => setDescripcion(e.target.value)}
            />
          </Field>

          {/* Fecha */}
          <div className="flex flex-col gap-1.5">
            <span className={FIELD_LABEL_CLS}>Fecha del movimiento</span>
            <div className="flex flex-wrap items-center gap-2">
              {(
                [
                  { id: "factura", label: "Fecha de la factura", dis: !invoice.fecha_factura },
                  { id: "hoy", label: "Hoy", dis: false },
                  { id: "custom", label: "Personalizada", dis: false },
                ] as { id: FechaMode; label: string; dis: boolean }[]
              ).map((o) => (
                <button
                  key={o.id}
                  disabled={o.dis}
                  onClick={() => setFechaMode(o.id)}
                  className={`px-2.5 py-1.5 rounded-md text-xs font-semibold border transition-colors disabled:opacity-40 ${
                    fechaMode === o.id
                      ? "bg-brand text-white border-brand"
                      : "bg-bg text-fg-2 border-line hover:bg-surface-2"
                  }`}
                >
                  {o.label}
                </button>
              ))}
              {fechaMode === "custom" && (
                <input
                  type="date"
                  className={`${INPUT_CLS} font-mono w-[150px]`}
                  value={customFecha}
                  onChange={(e) => setCustomFecha(e.target.value)}
                />
              )}
            </div>
          </div>

          {error && <div className="text-sm text-not-worked-strong">{error}</div>}
        </div>

        <div className="flex gap-2 px-5 py-4 border-t border-line flex-none">
          <Button
            variant="secondary"
            onClick={onClose}
            className="flex-1 justify-center"
          >
            Cancelar
          </Button>
          <Button
            variant="primary"
            icon={
              registerMutation.isPending ? (
                <Loader2 size={15} className="animate-spin" />
              ) : (
                <CheckCircle2 size={15} />
              )
            }
            onClick={() => registerMutation.mutate()}
            disabled={!canRegister || registerMutation.isPending}
            className="flex-1 justify-center"
          >
            {registerMutation.isPending
              ? "Registrando…"
              : mode === "ingreso"
                ? "Registrar ingreso"
                : "Registrar gasto"}
          </Button>
        </div>
      </div>
    </ModalShell>
  );
}
