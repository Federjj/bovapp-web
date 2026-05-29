import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Save, Unlink } from "lucide-react";
import { api } from "@/lib/api";
import type { Bus, Expense, ExpenseCategory, ExtraIncome } from "@/lib/types";
import { Button } from "@/components/ui";
import { CATEGORIES, CATEGORY_LABELS, Field, INPUT_CLS } from "./shared";

/** Editor del gasto/ingreso YA vinculado a una factura.

 * Permite corregir bus, fecha, monto, categoría (gasto) y descripción del
 * movimiento real, o quitarlo del calendario (lo desvincula de la factura). */
export default function RegisteredMovementCard({
  kind,
  movementId,
  buses,
  onUnlinked,
}: {
  kind: "gasto" | "ingreso";
  movementId: number;
  buses: Bus[];
  onUnlinked: () => void;
}) {
  const queryClient = useQueryClient();
  const isExpense = kind === "gasto";

  const movementQuery = useQuery<Expense | ExtraIncome>({
    queryKey: [isExpense ? "expense" : "extra-income", movementId],
    queryFn: (): Promise<Expense | ExtraIncome> =>
      isExpense ? api.getExpense(movementId) : api.getExtraIncome(movementId),
  });

  const [form, setForm] = useState({
    bus_id: null as number | null,
    fecha: "",
    monto: "",
    descripcion: "",
    categoria: "otro" as ExpenseCategory,
  });
  const [error, setError] = useState<string | null>(null);
  const [savedFlash, setSavedFlash] = useState(false);

  useEffect(() => {
    const m = movementQuery.data;
    if (!m) return;
    setForm({
      bus_id: m.bus_id ?? null,
      fecha: m.fecha,
      monto: m.monto,
      descripcion: m.descripcion,
      categoria: "categoria" in m ? (m.categoria as ExpenseCategory) : "otro",
    });
  }, [movementQuery.data]);

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["invoices"] });
    queryClient.invalidateQueries({ queryKey: ["calendar"] });
    queryClient.invalidateQueries({ queryKey: ["dashboard"] });
  };

  const saveMutation = useMutation({
    mutationFn: (): Promise<Expense | ExtraIncome> => {
      if (isExpense) {
        return api.updateExpense(movementId, {
          bus_id: form.bus_id,
          fecha: form.fecha,
          monto: form.monto,
          descripcion: form.descripcion.trim(),
          categoria: form.categoria,
        });
      }
      if (form.bus_id == null) {
        throw new Error("El ingreso necesita un bus.");
      }
      return api.updateExtraIncome(movementId, {
        bus_id: form.bus_id,
        fecha: form.fecha,
        monto: form.monto,
        descripcion: form.descripcion.trim(),
      });
    },
    onSuccess: () => {
      invalidate();
      setError(null);
      setSavedFlash(true);
      setTimeout(() => setSavedFlash(false), 2000);
    },
    onError: (e: Error) => setError(e.message),
  });

  const removeMutation = useMutation({
    mutationFn: () =>
      isExpense
        ? api.deleteExpense(movementId)
        : api.deleteExtraIncome(movementId),
    onSuccess: () => {
      invalidate();
      onUnlinked();
    },
    onError: (e: Error) => setError(e.message),
  });

  if (movementQuery.isLoading) {
    return (
      <div className="text-sm text-fg-3">Cargando el {kind} registrado…</div>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="grid grid-cols-2 gap-3">
        <Field label="Bus">
          <select
            className={INPUT_CLS}
            value={form.bus_id ?? ""}
            onChange={(e) =>
              setForm((p) => ({
                ...p,
                bus_id: e.target.value ? Number(e.target.value) : null,
              }))
            }
          >
            {isExpense && <option value="">— Sin bus (general) —</option>}
            {!isExpense && form.bus_id == null && (
              <option value="">— Elegí un bus —</option>
            )}
            {buses.map((b) => (
              <option key={b.id} value={b.id}>
                {b.alias} · {b.placa}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Fecha en el calendario">
          <input
            type="date"
            className={`${INPUT_CLS} font-mono`}
            value={form.fecha}
            onChange={(e) => setForm((p) => ({ ...p, fecha: e.target.value }))}
          />
        </Field>
        <Field label="Monto">
          <input
            type="number"
            min={0}
            step="0.01"
            className={`${INPUT_CLS} font-mono`}
            value={form.monto}
            onChange={(e) => setForm((p) => ({ ...p, monto: e.target.value }))}
          />
        </Field>
        {isExpense && (
          <Field label="Categoría">
            <select
              className={INPUT_CLS}
              value={form.categoria}
              onChange={(e) =>
                setForm((p) => ({
                  ...p,
                  categoria: e.target.value as ExpenseCategory,
                }))
              }
            >
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {CATEGORY_LABELS[c]}
                </option>
              ))}
            </select>
          </Field>
        )}
        <div className="col-span-2">
          <Field label="Descripción">
            <input
              className={INPUT_CLS}
              value={form.descripcion}
              onChange={(e) =>
                setForm((p) => ({ ...p, descripcion: e.target.value }))
              }
            />
          </Field>
        </div>
      </div>

      {error && <div className="text-sm text-not-worked-strong">{error}</div>}

      <div className="flex flex-wrap items-center gap-2">
        <Button
          variant="primary"
          icon={
            savedFlash ? <CheckCircle2 size={15} /> : <Save size={15} />
          }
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
          onClick={() => removeMutation.mutate()}
          disabled={removeMutation.isPending}
          className="inline-flex items-center gap-1.5 text-sm text-not-worked-strong hover:underline font-semibold disabled:opacity-50"
        >
          <Unlink size={14} />
          {removeMutation.isPending ? "Quitando…" : "Quitar del calendario"}
        </button>
      </div>
    </div>
  );
}
