/** DayDetail (Fase 13.5.D — rediseño).
 *
 * Side panel que aparece a la derecha del calendario al clickear un día.
 * Audit findings aplicados:
 *  - Slide-in animation (no entrada brusca)
 *  - StatusButton: subtle tinted bg + ring (no border-2 saturado) + .pressable
 *  - Items de gasto/ingreso: stripe izquierda consistente con calendar cells,
 *    delete button hover-reveal (menos noise)
 *  - AnimatePresence + layout para add/remove suave
 *  - Focus rings en todos los inputs (accesibilidad)
 *  - Save note button condicional (sólo si dirty) con AnimatePresence
 *  - Empty states con mini-icono + copy con respiro
 *  - Panel con shadow-left sutil para separarse del calendar
 *  - Width 400px (en lugar de 380) para que el form de gastos respire
 *  - Header con typography refinada + bus_alias como pill brand
 */
import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import {
  Check,
  CheckCircle2,
  CircleOff,
  Coins,
  Pencil,
  Plus,
  Receipt,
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
  PayrollWeek,
} from "@/lib/types";
import { formatSoles } from "@/lib/format";
import { useIsMobile } from "@/lib/useMediaQuery";
import { Amount, Button, IconButton } from "@/components/ui";
import EditMovementModal from "@/components/invoices/EditMovementModal";

const CATEGORIES: { value: ExpenseCategory; label: string }[] = [
  { value: "combustible", label: "Combustible" },
  { value: "llantas", label: "Llantas" },
  { value: "sueldo", label: "Sueldo" },
  { value: "adelanto_sueldo", label: "Adelanto de sueldo" },
  { value: "mantenimiento", label: "Mantenimiento" },
  { value: "repuestos", label: "Repuestos" },
  { value: "soat_seguro", label: "SOAT / Seguro" },
  { value: "peaje", label: "Peaje" },
  { value: "otro", label: "Otro" },
];

const PANEL_VARIANTS = {
  hidden: { opacity: 0, x: 24 },
  visible: {
    opacity: 1,
    x: 0,
    transition: { duration: 0.28, ease: [0.2, 0.8, 0.2, 1] as [number, number, number, number] },
  },
  exit: {
    opacity: 0,
    x: 24,
    transition: { duration: 0.18, ease: [0.4, 0, 1, 1] as [number, number, number, number] },
  },
};

const ITEM_VARIANTS = {
  hidden: { opacity: 0, y: -4, scale: 0.98 },
  visible: {
    opacity: 1,
    y: 0,
    scale: 1,
    transition: { duration: 0.22, ease: [0.2, 0.8, 0.2, 1] as [number, number, number, number] },
  },
  exit: {
    opacity: 0,
    x: 24,
    transition: { duration: 0.16, ease: [0.4, 0, 1, 1] as [number, number, number, number] },
  },
};

export default function DayDetail({
  data,
  fecha,
  onClose,
}: {
  data: CalendarMonth;
  /** ISO YYYY-MM-DD. Puede ser un día de OTRO mes (celda de relleno del
   *  grid): en ese caso traemos ese mes sin mover el calendario. */
  fecha: string;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  // Mobile: el panel debe ser un drawer overlay sobre TODA la pantalla,
  // no un side panel dentro del row del calendar (no caben 400px en 380px
  // de viewport). En sm+ se mantiene como side panel embebido.
  const isMobile = useIsMobile();
  const day = Number(fecha.slice(-2));
  const targetYear = Number(fecha.slice(0, 4));
  const targetMonth = Number(fecha.slice(5, 7));
  const isSameMonth = targetYear === data.year && targetMonth === data.month;

  // Si el día es de OTRO mes (celda de relleno del grid), traemos ese mes en
  // vez de navegar — el calendario se queda quieto y el detalle abre igual.
  // Para días del mes actual usamos `data` directo (sin fetch extra).
  const otherMonthQuery = useQuery({
    queryKey: ["calendar", data.bus_id, targetYear, targetMonth],
    queryFn: () => api.getCalendar(data.bus_id, targetYear, targetMonth),
    enabled: !isSameMonth,
  });
  const monthData = isSameMonth ? data : otherMonthQuery.data;

  const dayData = monthData?.days.find((d) => d.fecha === fecha) ?? null;
  const dayExpenses = monthData?.expenses.filter((e) => e.fecha === fecha) ?? [];
  const dayExtras =
    monthData?.extra_incomes.filter((ei) => ei.fecha === fecha) ?? [];

  // La invalidación apunta al mes que REALMENTE contiene el día (puede no
  // ser el mes visible). El bus es el mismo, así que bus_id sale de `data`.
  const calendarKey = ["calendar", data.bus_id, targetYear, targetMonth];
  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: calendarKey });
    // Si editamos un día de OTRO mes, el mes VISIBLE también puede tener que
    // refrescar sus rellenos, así que invalidamos todo el calendario del bus.
    queryClient.invalidateQueries({ queryKey: ["calendar", data.bus_id] });
    // La liquidación del chofer depende de días/ingresos/adelantos, así que
    // se refresca cuando cambia cualquiera de ellos.
    queryClient.invalidateQueries({ queryKey: ["payroll", data.bus_id] });
  };

  // Liquidación semanal del chofer para la semana lun–sáb de este día.
  const payroll = useQuery({
    queryKey: ["payroll", data.bus_id, fecha],
    queryFn: () => api.getPayrollWeek(data.bus_id, fecha),
  });

  // Recalcula la liquidación cada vez que cambian los datos del calendario
  // (días trabajados, gastos —incluidos adelantos— o ingresos), venga el
  // cambio desde este panel o desde cualquier otro lado. Se dispara porque
  // al mutar, `invalidate` refresca el calendario y estas arrays cambian de
  // referencia. Es el mecanismo robusto: si el dato que alimenta el sueldo
  // cambió, la liquidación se rehace sí o sí.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => {
    payroll.refetch();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [monthData?.days, monthData?.expenses, monthData?.extra_incomes]);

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

  // Cambio de tarifa SOLO para este día (fecha_inicio = fecha_fin = fecha).
  // El backend en `/tarifas/change` parte la tarifa anterior automáticamente
  // (línea 165+) para que los días alrededor sigan con la tarifa original.
  const changeTarifa = useMutation({
    mutationFn: (nuevo_valor: string) =>
      api.changeTarifa({
        bus_id: data.bus_id,
        fecha_inicio: fecha,
        fecha_fin: fecha,
        nuevo_valor,
      }),
    onSuccess: invalidate,
  });

  // ── HOOKS primero (ANTES de cualquier return) — null-safe ──────────
  // `dayData` puede ser null mientras carga el mes de un día de relleno.
  // Si el `return null` quedara antes de estos hooks, al pasar dayData de
  // null→cargado cambiaría la CANTIDAD de hooks entre renders y React
  // crashea (pantalla en blanco). Por eso van acá, con `?.`.
  const [notesDraft, setNotesDraft] = useState(dayData?.notas ?? "");
  useEffect(() => {
    setNotesDraft(dayData?.notas ?? "");
  }, [dayData?.notas, dayData?.fecha, dayData?.record_id]);

  // Editor inline de tarifa del día. Resetea si se cambia de día sin guardar.
  const [editingTarifa, setEditingTarifa] = useState(false);
  const [tarifaDraft, setTarifaDraft] = useState("");
  useEffect(() => {
    setEditingTarifa(false);
    setTarifaDraft("");
  }, [fecha]);

  // Día de otro mes que todavía carga su calendario → recién ACÁ (después
  // de TODOS los hooks) evitamos renderizar sin datos. Suele estar en
  // caché, así que es un flash.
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

  const startEditTarifa = () => {
    setTarifaDraft(dayData.tarifa_valor ?? "");
    setEditingTarifa(true);
  };
  const cancelEditTarifa = () => {
    setEditingTarifa(false);
    setTarifaDraft("");
  };
  const tarifaValid =
    tarifaDraft.trim().length > 0 &&
    Number(tarifaDraft) > 0 &&
    tarifaDraft !== (dayData.tarifa_valor ?? "");
  const saveTarifa = () => {
    if (!tarifaValid) return;
    changeTarifa.mutate(tarifaDraft, {
      onSuccess: () => {
        setEditingTarifa(false);
        setTarifaDraft("");
      },
    });
  };
  const notesDirty = notesDraft !== (dayData.notas ?? "");
  const saveNotes = () => {
    if (dayData.record_id === null) return;
    updateRecord.mutate({
      id: dayData.record_id,
      notas: notesDraft.trim() ? notesDraft : null,
    });
  };

  return (
    <>
      {/* Backdrop solo en mobile: tappeable para cerrar el drawer.
          En desktop el panel vive embebido en el row del calendar, no
          necesita backdrop. */}
      {isMobile && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.2 }}
          onClick={onClose}
          className="fixed inset-0 z-40 bg-ink/40 backdrop-blur-sm"
          aria-hidden
        />
      )}
      <motion.aside
        key={fecha}
        variants={PANEL_VARIANTS}
        initial="hidden"
        animate="visible"
        exit="exit"
        className={
          isMobile
            ? // Mobile: drawer overlay full-height pegado a la derecha,
              // con un margen izquierdo (max-w) para que el contenido del
              // calendar siga visible un poco por debajo.
              "fixed inset-y-0 right-0 z-50 w-full max-w-[420px] border-l border-line bg-surface flex flex-col overflow-auto"
            : // Desktop: side panel embebido en el row del calendar.
              "w-[400px] flex-none shrink-0 border-l border-line bg-surface flex flex-col overflow-auto"
        }
        style={{
          // Sombra izquierda sutil — el panel se "levanta" del calendar sin
          // necesidad de un divider duro. Tinted con el ink token para coherencia.
          boxShadow: "-16px 0 32px -8px rgb(0 0 0 / 0.08)",
        }}
      >
      {/* HEADER — sticky con backdrop sutil para que el día siempre sea visible
          al scrollear la columna del panel. */}
      <header className="sticky top-0 z-10 px-5 pt-5 pb-4 bg-surface/85 backdrop-blur-md border-b border-line/80 flex items-start justify-between gap-3">
        <div className="flex items-start gap-3.5 min-w-0">
          <span
            className="font-mono font-extrabold text-[40px] leading-none text-ink tracking-tightest tabular"
            aria-hidden
          >
            {day}
          </span>
          <div className="flex flex-col gap-1 pt-0.5 min-w-0">
            <div className="text-[13px] font-semibold text-fg-1 leading-tight truncate">
              {(() => {
                // Parsear ISO como fecha LOCAL — sino `new Date("2025-12-29")`
                // se interpreta UTC y en Perú (UTC-5) sale el día anterior.
                const [y, m, d] = fecha.split("-").map(Number);
                return new Date(y, m - 1, d).toLocaleDateString("es-PE", {
                  weekday: "long",
                  day: "numeric",
                  month: "long",
                });
              })()}
            </div>
            <span className="inline-flex items-center gap-1 self-start px-2 py-0.5 rounded-pill bg-brand-50 border border-brand/15 font-mono text-[11px] font-bold text-brand lowercase">
              {data.bus_alias}
            </span>
          </div>
        </div>
        <IconButton
          icon={<X size={16} />}
          onClick={onClose}
          ariaLabel="Cerrar detalle del día"
          className="!w-8 !h-8 shrink-0"
        />
      </header>

      {/* ESTADO */}
      <section className="px-5 py-4 border-b border-line">
        <SectionLabel>Estado del día</SectionLabel>
        <div className="grid grid-cols-2 gap-2 mt-2.5">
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
          <div className="text-xs text-not-worked-strong mt-2.5">
            No se pudo guardar. Reintenta.
          </div>
        )}
      </section>

      {/* TARIFA — clickeable para editar solo este día. El backend crea
          una Tarifa con fecha_inicio = fecha_fin = este día, y parte la
          tarifa global anterior para que los demás días no se vean
          afectados. Útil para "medio día" o tarifas puntuales. */}
      <section className="px-5 py-3.5 border-b border-line">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0 flex-1">
            <div className="w-8 h-8 rounded-md bg-brand-50 border border-brand/10 grid place-items-center shrink-0">
              <Receipt size={14} className="text-brand" />
            </div>
            <div className="flex flex-col leading-tight min-w-0 flex-1">
              <span className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.06em]">
                Tarifa aplicada
              </span>
              {editingTarifa ? (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    saveTarifa();
                  }}
                  className="flex items-center gap-1.5 mt-1"
                >
                  <div className="relative flex-1 min-w-0">
                    <span className="absolute left-2 top-1/2 -translate-y-1/2 font-mono text-fg-3 text-[11px] pointer-events-none">
                      S/
                    </span>
                    <input
                      type="number"
                      inputMode="decimal"
                      step="0.01"
                      min="0"
                      autoFocus
                      value={tarifaDraft}
                      onChange={(e) => setTarifaDraft(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Escape") cancelEditTarifa();
                      }}
                      disabled={changeTarifa.isPending}
                      placeholder="0"
                      className="w-full pl-7 pr-2 py-1.5 rounded-md border border-brand/40 bg-bg-deep text-[14px] font-mono tabular text-fg-1 placeholder:text-fg-3 focus:outline-none focus:border-brand focus-visible:ring-2 focus-visible:ring-brand/25"
                    />
                  </div>
                  <button
                    type="submit"
                    disabled={!tarifaValid || changeTarifa.isPending}
                    className="w-7 h-7 grid place-items-center rounded-md bg-brand text-on-brand hover:bg-brand-600 transition-colors disabled:opacity-40 disabled:cursor-not-allowed pressable"
                    aria-label="Guardar tarifa"
                  >
                    <Check size={14} strokeWidth={2.5} />
                  </button>
                  <button
                    type="button"
                    onClick={cancelEditTarifa}
                    disabled={changeTarifa.isPending}
                    className="w-7 h-7 grid place-items-center rounded-md text-fg-3 hover:text-fg-1 hover:bg-bg-deep transition-colors disabled:opacity-40 pressable"
                    aria-label="Cancelar"
                  >
                    <X size={14} />
                  </button>
                </form>
              ) : (
                <button
                  type="button"
                  onClick={startEditTarifa}
                  className="group inline-flex items-center gap-1.5 -mx-1.5 px-1.5 py-0.5 rounded text-left transition-colors hover:bg-bg-deep self-start"
                  aria-label="Editar tarifa solo para este día"
                >
                  {dayData.tarifa_valor ? (
                    <Amount value={dayData.tarifa_valor} size="md" />
                  ) : (
                    <span className="text-brand text-sm font-semibold">
                      Toca para añadir
                    </span>
                  )}
                  <Pencil
                    size={11}
                    className="text-fg-3 opacity-50 group-hover:opacity-100 transition-opacity"
                  />
                </button>
              )}
            </div>
          </div>
          {!editingTarifa && status === true && dayData.tarifa_valor && (
            <motion.span
              initial={{ opacity: 0, x: 8 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ duration: 0.22 }}
              className="text-[12px] text-worked-strong font-semibold inline-flex items-center gap-1 shrink-0"
            >
              <span className="font-mono tabular">
                +{formatSoles(dayData.tarifa_valor, { prefix: false })}
              </span>
              <span className="text-fg-3 font-medium">ingresó</span>
            </motion.span>
          )}
        </div>
        {editingTarifa && (
          <div className="text-[11px] text-fg-3 mt-1.5 ml-[42px]">
            Solo cambia este día. La tarifa general del bus queda igual.
          </div>
        )}
        {changeTarifa.isError && (
          <div className="text-[12px] text-not-worked-strong mt-1.5 ml-[42px]">
            No se pudo guardar la tarifa. Reintenta.
          </div>
        )}
      </section>

      {/* GASTOS */}
      <section className="px-5 py-4 border-b border-line">
        <SectionHeader
          label="Gastos del día"
          count={dayExpenses.length}
          tone="not-worked"
        />

        {dayExpenses.length === 0 ? (
          <EmptyHint icon={<CircleOff size={12} />} text="Sin gastos registrados" />
        ) : (
          <ul className="flex flex-col gap-2 mb-3">
            <AnimatePresence initial={false}>
              {dayExpenses.map((e) => (
                <motion.li
                  key={e.id}
                  layout
                  variants={ITEM_VARIANTS}
                  initial="hidden"
                  animate="visible"
                  exit="exit"
                  onClick={() => setEditMovement({ kind: "gasto", id: e.id })}
                  className="group relative flex items-center justify-between p-3 pl-4 bg-bg-deep rounded-md border border-line-2 gap-2 cursor-pointer hover:border-not-worked/40 hover:bg-bg-deep/60 transition-colors pressable"
                >
                  {/* Stripe izquierda — color tinted del status */}
                  <span
                    className="absolute left-0 top-2 bottom-2 w-[3px] rounded-r-full bg-not-worked"
                    aria-hidden
                  />
                  <div className="min-w-0 flex-1">
                    <div className="text-[13.5px] font-semibold text-fg-1 truncate">
                      {e.descripcion}
                    </div>
                    <div className="text-[11px] text-fg-3 capitalize mt-0.5">
                      {e.categoria.replace("_", " ")}
                    </div>
                  </div>
                  <span className="font-mono tabular font-bold text-[13.5px] text-not-worked-strong whitespace-nowrap">
                    −{formatSoles(e.monto, { prefix: false })}
                  </span>
                  <button
                    onClick={(ev) => {
                      ev.stopPropagation();
                      deleteExpense.mutate(e.id);
                    }}
                    disabled={deleteExpense.isPending}
                    className="w-7 h-7 grid place-items-center rounded text-fg-3 hover:text-not-worked-strong hover:bg-not-worked-bg/60 transition-all opacity-0 group-hover:opacity-100 disabled:opacity-30 pressable"
                    aria-label="Borrar gasto"
                  >
                    <Trash2 size={13} />
                  </button>
                </motion.li>
              ))}
            </AnimatePresence>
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
      </section>

      {/* INGRESOS EXTRA */}
      <section className="px-5 py-4 border-b border-line">
        <SectionHeader
          label="Ingresos extra"
          count={dayExtras.length}
          tone="worked"
          icon={<TrendingUp size={11} className="text-worked-strong" />}
        />

        {dayExtras.length === 0 ? (
          <EmptyHint
            icon={<TrendingUp size={12} />}
            text="Sin ingresos extra registrados"
          />
        ) : (
          <ul className="flex flex-col gap-2 mb-3">
            <AnimatePresence initial={false}>
              {dayExtras.map((ei) => (
                <motion.li
                  key={ei.id}
                  layout
                  variants={ITEM_VARIANTS}
                  initial="hidden"
                  animate="visible"
                  exit="exit"
                  onClick={() => setEditMovement({ kind: "ingreso", id: ei.id })}
                  className="group relative flex items-center justify-between p-3 pl-4 bg-bg-deep rounded-md border border-line-2 gap-2 cursor-pointer hover:border-worked/40 hover:bg-bg-deep/60 transition-colors pressable"
                >
                  <span
                    className="absolute left-0 top-2 bottom-2 w-[3px] rounded-r-full bg-worked"
                    aria-hidden
                  />
                  <div className="min-w-0 flex-1">
                    <div className="text-[13.5px] font-semibold text-fg-1 truncate">
                      {ei.descripcion}
                    </div>
                  </div>
                  <span className="font-mono tabular font-bold text-[13.5px] text-worked-strong whitespace-nowrap">
                    +{formatSoles(ei.monto, { prefix: false })}
                  </span>
                  <button
                    onClick={(ev) => {
                      ev.stopPropagation();
                      deleteExtra.mutate(ei.id);
                    }}
                    disabled={deleteExtra.isPending}
                    className="w-7 h-7 grid place-items-center rounded text-fg-3 hover:text-not-worked-strong hover:bg-not-worked-bg/60 transition-all opacity-0 group-hover:opacity-100 disabled:opacity-30 pressable"
                    aria-label="Borrar ingreso extra"
                  >
                    <Trash2 size={13} />
                  </button>
                </motion.li>
              ))}
            </AnimatePresence>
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
      </section>

      {/* SUELDO DEL CHOFER — liquidación de la semana lun–sáb que contiene
          este día. El papá lo ve donde ya mira (al clickear un día). */}
      <section className="px-5 py-4 border-b border-line">
        {payroll.isLoading ? (
          <>
            <SectionLabel>Sueldo del chofer</SectionLabel>
            <div className="text-[12.5px] text-fg-3 italic mt-2">Calculando…</div>
          </>
        ) : payroll.isError || !payroll.data ? (
          <>
            <SectionLabel>Sueldo del chofer</SectionLabel>
            <div className="text-[12px] text-not-worked-strong mt-2">
              No se pudo calcular el sueldo.
            </div>
          </>
        ) : (
          <PayrollSummary data={payroll.data} />
        )}
      </section>

      {/* NOTAS */}
      <section className="px-5 py-4">
        <SectionLabel>Notas del día</SectionLabel>
        {dayData.record_id === null ? (
          <div className="text-sm text-fg-3 mt-2 italic">
            Marca primero el estado para añadir una nota.
          </div>
        ) : (
          <div className="mt-2.5">
            <textarea
              value={notesDraft}
              onChange={(e) => setNotesDraft(e.target.value)}
              placeholder="Ej: ruta extra a Zona Norte, día libre del operador, llanta pinchada…"
              rows={3}
              className="w-full px-3.5 py-2.5 rounded-md border border-line-2 bg-bg-deep text-sm text-fg-1 placeholder:text-fg-3 resize-none transition-shadow focus:outline-none focus:border-brand focus-visible:ring-2 focus-visible:ring-brand/25"
            />
            {/* Save button only when dirty — menos noise visual */}
            <AnimatePresence>
              {notesDirty && (
                <motion.div
                  initial={{ opacity: 0, height: 0 }}
                  animate={{ opacity: 1, height: "auto" }}
                  exit={{ opacity: 0, height: 0 }}
                  transition={{ duration: 0.2 }}
                  className="overflow-hidden"
                >
                  <Button
                    type="button"
                    variant="primary"
                    icon={<Check size={14} />}
                    disabled={updateRecord.isPending}
                    onClick={saveNotes}
                    className="w-full justify-center mt-2 !h-9 !text-[13px]"
                  >
                    {updateRecord.isPending ? "Guardando…" : "Guardar nota"}
                  </Button>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        )}
      </section>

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
    </motion.aside>
    </>
  );
}

/* ============================================================
 * Helpers de presentación
 * ============================================================ */

function SectionLabel({ children }: { children: React.ReactNode }) {
  return (
    <div className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em]">
      {children}
    </div>
  );
}

function SectionHeader({
  label,
  count,
  tone,
  icon,
}: {
  label: string;
  count: number;
  tone: "worked" | "not-worked";
  icon?: React.ReactNode;
}) {
  const countColor =
    tone === "worked" ? "text-worked-strong" : "text-not-worked-strong";
  return (
    <div className="flex items-center justify-between mb-3">
      <div className="inline-flex items-center gap-1.5">
        {icon}
        <span className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em]">
          {label}
        </span>
      </div>
      {count > 0 && (
        <span
          className={`font-mono tabular font-bold text-[11px] ${countColor} bg-bg-deep border border-line-2 rounded-pill px-2 py-0.5`}
        >
          {count}
        </span>
      )}
    </div>
  );
}

function EmptyHint({ icon, text }: { icon: React.ReactNode; text: string }) {
  return (
    <div className="flex items-center gap-2 mb-3 text-[12.5px] text-fg-3 italic">
      <span className="opacity-60">{icon}</span>
      {text}
    </div>
  );
}

/* ============================================================
 * PayrollSummary — liquidación semanal del chofer
 * ============================================================ */

function fmtWeekRange(inicioIso: string, finIso: string): string {
  const parse = (iso: string) => {
    const [y, m, d] = iso.split("-").map(Number);
    return new Date(y, m - 1, d);
  };
  const ini = parse(inicioIso);
  const fin = parse(finIso);
  const diaMes = (dt: Date) =>
    dt.toLocaleDateString("es-PE", { day: "numeric", month: "short" });
  return `${diaMes(ini)} – ${diaMes(fin)}`;
}

function PayrollSummary({ data }: { data: PayrollWeek }) {
  const aPagarNum = Number(data.a_pagar);
  return (
    <>
      <div className="flex items-center justify-between mb-3">
        <div className="inline-flex items-center gap-1.5">
          <Coins size={12} className="text-amber-500" />
          <span className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em]">
            Sueldo del chofer
          </span>
        </div>
        <span className="text-[11px] font-medium text-fg-3 capitalize">
          {fmtWeekRange(data.semana_inicio, data.semana_fin)}
        </span>
      </div>

      <div className="flex flex-col gap-1.5 text-[13px]">
        <PayrollRow
          label={`Días trabajados (${data.dias_trabajados} × ${formatSoles(data.sueldo_diario)})`}
          value={`+${formatSoles(data.monto_dias, { prefix: false })}`}
          tone="fg"
        />
        <PayrollRow
          label={`Viajes internos (${data.viajes_internos} × ${formatSoles(data.monto_por_viaje)})`}
          value={`+${formatSoles(data.monto_viajes, { prefix: false })}`}
          tone="fg"
        />
        {Number(data.total_adelantos) > 0 && (
          <PayrollRow
            label={`Adelantos (${data.adelantos.length})`}
            value={`−${formatSoles(data.total_adelantos, { prefix: false })}`}
            tone="down"
          />
        )}
        <div className="h-px bg-line-2 my-1" />
        <div className="flex items-center justify-between">
          <span className="text-[13px] font-bold text-fg-1">A pagar</span>
          <span
            className={`font-mono tabular font-extrabold text-[16px] ${
              aPagarNum >= 0 ? "text-worked-strong" : "text-not-worked-strong"
            }`}
          >
            {formatSoles(data.a_pagar)}
          </span>
        </div>
      </div>

      {data.usa_default && (
        <div className="text-[11px] text-fg-3 mt-2.5 leading-snug">
          Usando tarifa por defecto (S/90 diario · S/15 por viaje). Puedes
          fijar la del chofer en la ficha del bus.
        </div>
      )}
    </>
  );
}

function PayrollRow({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone: "fg" | "down";
}) {
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="text-fg-2 leading-tight">{label}</span>
      <span
        className={`font-mono tabular font-semibold whitespace-nowrap ${
          tone === "down" ? "text-not-worked-strong" : "text-fg-1"
        }`}
      >
        {value}
      </span>
    </div>
  );
}

/* ============================================================
 * StatusButton — Worked / Not worked
 * ============================================================ */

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
  // Active = tinted bg sutil + ring-1 tinted + texto fuerte.
  // Antes era bg-worked-bg con border-2 (heavy/saturado).
  const tones = {
    worked: {
      activeBg: "bg-worked-bg/60",
      activeFg: "text-worked-strong",
      activeRing: "ring-1 ring-worked/40",
    },
    "not-worked": {
      activeBg: "bg-not-worked-bg/60",
      activeFg: "text-not-worked-strong",
      activeRing: "ring-1 ring-not-worked/40",
    },
  } as const;
  const t = tones[tone];
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className={`pressable inline-flex items-center justify-center gap-2 py-3 rounded-md font-bold text-[14px] transition-all duration-150 disabled:opacity-50 ${
        active
          ? `${t.activeBg} ${t.activeFg} ${t.activeRing}`
          : "bg-bg-deep text-fg-2 border border-line-2 hover:bg-surface-2 hover:text-fg-1 hover:border-brand-200"
      }`}
    >
      <Icon size={16} strokeWidth={active ? 2.4 : 2} />
      {label}
    </button>
  );
}

/* ============================================================
 * AddExpenseForm
 * ============================================================ */

const INPUT_CLS =
  "w-full px-3 py-2.5 rounded-md border border-line-2 bg-bg-deep text-[13.5px] text-fg-1 placeholder:text-fg-3 transition-shadow focus:outline-none focus:border-brand focus-visible:ring-2 focus-visible:ring-brand/25";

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

  return (
    <form
      onSubmit={submit}
      className="border-t border-line-2/60 pt-3.5 mt-1 flex flex-col gap-2"
    >
      <SectionLabel>Añadir gasto</SectionLabel>
      <input
        className={INPUT_CLS}
        placeholder="Descripción"
        value={descripcion}
        onChange={(e) => setDescripcion(e.target.value)}
      />
      <div className="flex gap-2">
        <div className="relative flex-1">
          <span className="absolute left-3 top-1/2 -translate-y-1/2 font-mono text-fg-3 text-[12px] pointer-events-none">
            S/
          </span>
          <input
            type="number"
            inputMode="decimal"
            step="0.01"
            min="0"
            className={`${INPUT_CLS} pl-8 font-mono tabular`}
            placeholder="0"
            value={monto}
            onChange={(e) => setMonto(e.target.value)}
          />
        </div>
        <select
          className={`${INPUT_CLS} flex-1 cursor-pointer`}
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
        icon={<Plus size={14} />}
        disabled={!valid || submitting}
        className="w-full justify-center !h-10 !text-[13px]"
      >
        {submitting ? "Guardando…" : "Añadir gasto"}
      </Button>
      {error && (
        <div className="text-xs text-not-worked-strong">No se pudo guardar el gasto.</div>
      )}
    </form>
  );
}

/* ============================================================
 * AddExtraIncomeForm
 * ============================================================ */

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

  return (
    <form
      onSubmit={submit}
      className="border-t border-line-2/60 pt-3.5 mt-1 flex flex-col gap-2"
    >
      <SectionLabel>Añadir ingreso extra</SectionLabel>
      <input
        className={INPUT_CLS}
        placeholder="Ej: ruta extra a Zona Norte"
        value={descripcion}
        onChange={(e) => setDescripcion(e.target.value)}
      />
      <div className="relative">
        <span className="absolute left-3 top-1/2 -translate-y-1/2 font-mono text-fg-3 text-[12px] pointer-events-none">
          S/
        </span>
        <input
          type="number"
          inputMode="decimal"
          step="0.01"
          min="0"
          className={`${INPUT_CLS} pl-8 font-mono tabular`}
          placeholder="0"
          value={monto}
          onChange={(e) => setMonto(e.target.value)}
        />
      </div>
      <Button
        type="submit"
        variant="primary"
        icon={<Plus size={14} />}
        disabled={!valid || submitting}
        className="w-full justify-center !h-10 !text-[13px]"
      >
        {submitting ? "Guardando…" : "Añadir ingreso"}
      </Button>
      {error && (
        <div className="text-xs text-not-worked-strong">No se pudo guardar el ingreso.</div>
      )}
    </form>
  );
}
