import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Check,
  CheckCircle2,
  Plus,
  Trash2,
  TrendingUp,
  X,
  XCircle,
} from "lucide-react";
import { api } from "@/lib/api";
import type {
  CalendarMonth,
  DailyRecordUpdate,
  Expense,
  ExpenseCategory,
  ExtraIncome,
} from "@/lib/types";
import { formatSoles } from "@/lib/format";
import { Amount, Button, IconButton } from "@/components/ui";
import EditMovementModal from "@/components/invoices/EditMovementModal";

const CATEGORIES: { value: ExpenseCategory; label: string }[] = [
  { value: "combustible", label: "Combustible" },
  { value: "llantas", label: "Llantas" },
  { value: "sueldo", label: "Sueldo" },
  { value: "mantenimiento", label: "Mantenimiento" },
  { value: "repuestos", label: "Repuestos" },
  { value: "soat_seguro", label: "SOAT / Seguro" },
  { value: "peaje", label: "Peaje" },
  { value: "otro", label: "Otro" },
];

export default function DayDetail({
  data,
  day,
  onClose,
}: {
  data: CalendarMonth;
  day: number;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const fecha = `${data.year}-${String(data.month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
  const dayData = data.days.find((d) => d.fecha === fecha);
  const dayExpenses = data.expenses.filter((e) => e.fecha === fecha);
  const dayExtras = data.extra_incomes.filter((ei) => ei.fecha === fecha);

  const calendarKey = ["calendar", data.bus_id, data.year, data.month];
  const invalidate = () => queryClient.invalidateQueries({ queryKey: calendarKey });

  // Movimiento (gasto/ingreso) abierto para editar en el modal.
  const [editMovement, setEditMovement] = useState<
    { kind: "gasto" | "ingreso"; id: number } | null
  >(null);

  const createRecord = useMutation({
    mutationFn: (trabajado: boolean) =>
      api.createRecord({
        bus_id: data.bus_id,
        fecha,
        trabajado,
        tarifa_aplicada_id: dayData?.tarifa_id ?? null,
        created_by: "manual",
      }),
    onSuccess: invalidate,
  });

  const updateRecord = useMutation({
    mutationFn: ({ id, ...payload }: { id: number } & DailyRecordUpdate) =>
      api.updateRecord(id, payload),
    onSuccess: invalidate,
  });

  const createExpense = useMutation<Expense, Error, Parameters<typeof api.createExpense>[0]>({
    mutationFn: api.createExpense,
    onSuccess: invalidate,
  });

  const deleteExpense = useMutation({
    mutationFn: api.deleteExpense,
    onSuccess: invalidate,
  });

  const createExtra = useMutation<
    ExtraIncome,
    Error,
    Parameters<typeof api.createExtraIncome>[0]
  >({
    mutationFn: api.createExtraIncome,
    onSuccess: invalidate,
  });

  const deleteExtra = useMutation({
    mutationFn: api.deleteExtraIncome,
    onSuccess: invalidate,
  });

  if (!dayData) return null;

  const setStatus = (trabajado: boolean) => {
    if (dayData.trabajado === trabajado) return;
    if (dayData.record_id !== null) {
      updateRecord.mutate({ id: dayData.record_id, trabajado });
    } else {
      createRecord.mutate(trabajado);
    }
  };

  const isMutatingStatus = createRecord.isPending || updateRecord.isPending;
  const status = dayData.trabajado;

  const [notesDraft, setNotesDraft] = useState(dayData.notas ?? "");
  useEffect(() => {
    setNotesDraft(dayData.notas ?? "");
  }, [dayData.notas, dayData.fecha, dayData.record_id]);
  const notesDirty = notesDraft !== (dayData.notas ?? "");
  const saveNotes = () => {
    if (dayData.record_id === null) return;
    updateRecord.mutate({
      id: dayData.record_id,
      notas: notesDraft.trim() ? notesDraft : null,
    });
  };

  return (
    <aside className="w-[380px] flex-none border-l border-line bg-surface flex flex-col overflow-auto">
      <div className="px-5 pt-5 pb-4 border-b border-line flex items-center justify-between">
        <div className="flex items-center gap-3">
          <span className="font-mono font-extrabold text-3xl text-ink">{day}</span>
          <div>
            <div className="text-sm font-semibold">
              {new Date(fecha).toLocaleDateString("es-PE", {
                day: "numeric",
                month: "long",
                year: "numeric",
              })}
            </div>
            <span className="font-mono text-[13px] font-semibold text-brand lowercase">
              {data.bus_alias}
            </span>
          </div>
        </div>
        <IconButton icon={<X size={18} />} onClick={onClose} ariaLabel="Cerrar" />
      </div>

      {/* Estado */}
      <div className="px-5 py-4 border-b border-line">
        <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-2.5">
          Estado
        </div>
        <div className="grid grid-cols-2 gap-2">
          <StatusButton
            active={status === true}
            label="Trabajó"
            Icon={CheckCircle2}
            tone="worked"
            onClick={() => setStatus(true)}
            disabled={isMutatingStatus}
          />
          <StatusButton
            active={status === false}
            label="No trabajó"
            Icon={XCircle}
            tone="not-worked"
            onClick={() => setStatus(false)}
            disabled={isMutatingStatus}
          />
        </div>
        {(createRecord.isError || updateRecord.isError) && (
          <div className="text-xs text-not-worked-strong mt-2">No se pudo guardar.</div>
        )}
      </div>

      {/* Tarifa */}
      <div className="px-5 py-3 border-b border-line flex items-center justify-between">
        <div>
          <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.04em]">
            Tarifa
          </div>
          {dayData.tarifa_valor ? (
            <Amount value={dayData.tarifa_valor} size="md" />
          ) : (
            <span className="text-fg-3 text-sm">Sin tarifa</span>
          )}
        </div>
        {status === true && dayData.tarifa_valor && (
          <span className="text-[13px] text-worked-strong font-semibold">
            = {formatSoles(dayData.tarifa_valor)}
          </span>
        )}
      </div>

      {/* Gastos */}
      <div className="px-5 py-4">
        <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-3">
          Gastos del día ({dayExpenses.length})
        </div>

        {dayExpenses.length === 0 ? (
          <div className="text-sm text-fg-3 mb-3">Sin gastos registrados.</div>
        ) : (
          <ul className="flex flex-col gap-2 mb-3">
            {dayExpenses.map((e) => (
              <li
                key={e.id}
                onClick={() => setEditMovement({ kind: "gasto", id: e.id })}
                className="flex items-center justify-between p-3 bg-bg rounded-md border border-line gap-2 cursor-pointer hover:border-brand-200 transition-colors"
              >
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-semibold text-fg-1 truncate">
                    {e.descripcion}
                  </div>
                  <div className="text-[11px] text-fg-3 capitalize">
                    {e.categoria.replace("_", " ")}
                  </div>
                </div>
                <span className="font-mono font-semibold text-sm text-not-worked-strong whitespace-nowrap">
                  -{formatSoles(e.monto, { prefix: false })}
                </span>
                <button
                  onClick={(ev) => {
                    ev.stopPropagation();
                    deleteExpense.mutate(e.id);
                  }}
                  disabled={deleteExpense.isPending}
                  className="w-8 h-8 grid place-items-center rounded border border-line bg-surface hover:bg-not-worked-bg text-fg-3 hover:text-not-worked-strong transition-colors disabled:opacity-40"
                  aria-label="Borrar gasto"
                >
                  <Trash2 size={14} />
                </button>
              </li>
            ))}
          </ul>
        )}

        <AddExpenseForm
          submitting={createExpense.isPending}
          error={createExpense.isError}
          onSubmit={(payload) =>
            createExpense.mutate(
              { ...payload, bus_id: data.bus_id, fecha, created_by: "manual" },
              { onSuccess: () => createExpense.reset() }
            )
          }
        />
      </div>

      {/* Ingresos extra del día */}
      <div className="px-5 py-4 border-t border-line">
        <div className="flex items-center justify-between mb-3">
          <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] flex items-center gap-1.5">
            <TrendingUp size={11} className="text-worked-strong" />
            Ingresos extra del día ({dayExtras.length})
          </div>
        </div>

        {dayExtras.length === 0 ? (
          <div className="text-sm text-fg-3 mb-3">Sin ingresos extra registrados.</div>
        ) : (
          <ul className="flex flex-col gap-2 mb-3">
            {dayExtras.map((ei) => (
              <li
                key={ei.id}
                onClick={() => setEditMovement({ kind: "ingreso", id: ei.id })}
                className="flex items-center justify-between p-3 bg-worked-bg/40 rounded-md border border-worked-bg gap-2 cursor-pointer hover:border-worked transition-colors"
              >
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-semibold text-fg-1 truncate">
                    {ei.descripcion}
                  </div>
                </div>
                <span className="font-mono font-semibold text-sm text-worked-strong whitespace-nowrap">
                  +{formatSoles(ei.monto, { prefix: false })}
                </span>
                <button
                  onClick={(ev) => {
                    ev.stopPropagation();
                    deleteExtra.mutate(ei.id);
                  }}
                  disabled={deleteExtra.isPending}
                  className="w-8 h-8 grid place-items-center rounded border border-line bg-surface hover:bg-not-worked-bg text-fg-3 hover:text-not-worked-strong transition-colors disabled:opacity-40"
                  aria-label="Borrar ingreso extra"
                >
                  <Trash2 size={14} />
                </button>
              </li>
            ))}
          </ul>
        )}

        <AddExtraIncomeForm
          submitting={createExtra.isPending}
          error={createExtra.isError}
          onSubmit={(payload) =>
            createExtra.mutate(
              { ...payload, bus_id: data.bus_id, fecha, created_by: "manual" },
              { onSuccess: () => createExtra.reset() }
            )
          }
        />
      </div>

      {/* Notas del día */}
      <div className="px-5 py-4 border-t border-line">
        <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-3">
          Notas del día
        </div>
        {dayData.record_id === null ? (
          <div className="text-sm text-fg-3">
            Marca primero el estado para añadir una nota.
          </div>
        ) : (
          <>
            <textarea
              value={notesDraft}
              onChange={(e) => setNotesDraft(e.target.value)}
              placeholder="Ej: Ruta extra a Zona Norte, día libre del operador, etc."
              rows={3}
              className="w-full px-3.5 py-2.5 rounded-md border border-line-2 bg-bg text-sm text-fg-1 resize-none focus:outline-none focus:border-brand"
            />
            <Button
              type="button"
              variant="primary"
              icon={<Check size={16} />}
              disabled={!notesDirty || updateRecord.isPending}
              onClick={saveNotes}
              className="w-full justify-center mt-2 h-10"
            >
              {updateRecord.isPending && notesDirty ? "Guardando…" : "Guardar nota"}
            </Button>
          </>
        )}
      </div>

      {editMovement && (
        <EditMovementModal
          kind={editMovement.kind}
          movementId={editMovement.id}
          showFactura
          onClose={() => setEditMovement(null)}
          onUnlinked={() => {
            invalidate();
            setEditMovement(null);
          }}
        />
      )}
    </aside>
  );
}

function StatusButton({
  active,
  label,
  Icon,
  tone,
  onClick,
  disabled,
}: {
  active: boolean;
  label: string;
  Icon: typeof CheckCircle2;
  tone: "worked" | "not-worked";
  onClick: () => void;
  disabled?: boolean;
}) {
  const tones = {
    worked: { activeBg: "bg-worked-bg", activeFg: "text-worked-strong", activeBorder: "border-worked" },
    "not-worked": {
      activeBg: "bg-not-worked-bg",
      activeFg: "text-not-worked-strong",
      activeBorder: "border-not-worked",
    },
  } as const;
  const t = tones[tone];
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className={`flex items-center justify-center gap-2 py-3.5 rounded-md font-bold text-[15px] transition-colors disabled:opacity-50 ${
        active
          ? `${t.activeBg} ${t.activeFg} border-2 ${t.activeBorder}`
          : "bg-bg text-fg-2 border border-line hover:bg-surface-2"
      }`}
    >
      <Icon size={18} strokeWidth={active ? 2.4 : 2} />
      {label}
    </button>
  );
}

function AddExpenseForm({
  submitting,
  error,
  onSubmit,
}: {
  submitting: boolean;
  error: boolean;
  onSubmit: (payload: { descripcion: string; monto: string; categoria: ExpenseCategory }) => void;
}) {
  const [descripcion, setDescripcion] = useState("");
  const [monto, setMonto] = useState("");
  const [categoria, setCategoria] = useState<ExpenseCategory>("otro");

  const valid = descripcion.trim().length > 0 && Number(monto) > 0;

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!valid) return;
    onSubmit({ descripcion: descripcion.trim(), monto, categoria });
    setDescripcion("");
    setMonto("");
    setCategoria("otro");
  };

  const inputCls =
    "w-full px-3.5 py-2.5 rounded-md border border-line-2 bg-bg text-sm text-fg-1 focus:outline-none focus:border-brand";

  return (
    <form onSubmit={submit} className="border-t border-line pt-3 flex flex-col gap-2">
      <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-1">
        Añadir gasto
      </div>
      <input
        className={inputCls}
        placeholder="Descripción"
        value={descripcion}
        onChange={(e) => setDescripcion(e.target.value)}
      />
      <div className="flex gap-2">
        <div className="relative flex-1">
          <span className="absolute left-3.5 top-1/2 -translate-y-1/2 font-mono text-fg-3 text-sm pointer-events-none">
            S/
          </span>
          <input
            type="number"
            inputMode="decimal"
            step="0.01"
            min="0"
            className={`${inputCls} pl-9 font-mono`}
            placeholder="0"
            value={monto}
            onChange={(e) => setMonto(e.target.value)}
          />
        </div>
        <select
          className={`${inputCls} flex-1`}
          value={categoria}
          onChange={(e) => setCategoria(e.target.value as ExpenseCategory)}
        >
          {CATEGORIES.map((c) => (
            <option key={c.value} value={c.value}>
              {c.label}
            </option>
          ))}
        </select>
      </div>
      <Button
        type="submit"
        variant="primary"
        icon={<Plus size={16} />}
        disabled={!valid || submitting}
        className="w-full justify-center h-11"
      >
        {submitting ? "Guardando…" : "Añadir gasto"}
      </Button>
      {error && (
        <div className="text-xs text-not-worked-strong">No se pudo guardar el gasto.</div>
      )}
    </form>
  );
}

function AddExtraIncomeForm({
  submitting,
  error,
  onSubmit,
}: {
  submitting: boolean;
  error: boolean;
  onSubmit: (payload: { descripcion: string; monto: string }) => void;
}) {
  const [descripcion, setDescripcion] = useState("");
  const [monto, setMonto] = useState("");

  const valid = descripcion.trim().length > 0 && Number(monto) > 0;

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!valid) return;
    onSubmit({ descripcion: descripcion.trim(), monto });
    setDescripcion("");
    setMonto("");
  };

  const inputCls =
    "w-full px-3.5 py-2.5 rounded-md border border-line-2 bg-bg text-sm text-fg-1 focus:outline-none focus:border-brand";

  return (
    <form onSubmit={submit} className="border-t border-line pt-3 flex flex-col gap-2">
      <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-1">
        Añadir ingreso extra
      </div>
      <input
        className={inputCls}
        placeholder="Ej: Ruta extra a Zona Norte"
        value={descripcion}
        onChange={(e) => setDescripcion(e.target.value)}
      />
      <div className="relative">
        <span className="absolute left-3.5 top-1/2 -translate-y-1/2 font-mono text-fg-3 text-sm pointer-events-none">
          S/
        </span>
        <input
          type="number"
          inputMode="decimal"
          step="0.01"
          min="0"
          className={`${inputCls} pl-9 font-mono`}
          placeholder="0"
          value={monto}
          onChange={(e) => setMonto(e.target.value)}
        />
      </div>
      <Button
        type="submit"
        variant="primary"
        icon={<Plus size={16} />}
        disabled={!valid || submitting}
        className="w-full justify-center h-11"
      >
        {submitting ? "Guardando…" : "Añadir ingreso"}
      </Button>
      {error && (
        <div className="text-xs text-not-worked-strong">No se pudo guardar el ingreso.</div>
      )}
    </form>
  );
}
