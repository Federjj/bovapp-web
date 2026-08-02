/** Drill-down de "Gastos por categoría" del dashboard (Fase 11).
 *
 * Modal que abre desde `ExpensesBreakdown` (o el widget completo). Permite
 * cruzar filtros de fecha, categorías (multi), y buses (multi) y muestra la
 * lista completa de gastos resultante en una tabla scrolleable.
 *
 * - Filtros iniciales vienen de `DashboardPage` (rango actual del dashboard
 *   + buses del FilterBar). Si el user clickeó una categoría puntual del pie
 *   chart, esa viene pre-seleccionada en `initialCategorias`.
 * - El user puede editar cualquier filtro adentro del modal sin afectar el
 *   estado del dashboard (es local del modal).
 */
import { useMemo, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Loader2, Receipt, Wallet, X } from "lucide-react";
import { api } from "@/lib/api";
import type {
  Bus,
  ExpenseCategory,
  ExpenseListItem,
  ExpenseScope,
} from "@/lib/types";
import { formatSoles } from "@/lib/format";
import { IconButton, ModalShell } from "@/components/ui";

const CATEGORY_LABELS: Record<ExpenseCategory, string> = {
  combustible: "Combustible",
  llantas: "Llantas",
  sueldo: "Sueldo",
  adelanto_sueldo: "Adelanto de sueldo",
  mantenimiento: "Mantenimiento",
  repuestos: "Repuestos",
  soat_seguro: "SOAT / Seguro",
  peaje: "Peaje",
  otro: "Otro",
};

const ALL_CATEGORIES: ExpenseCategory[] = [
  "combustible",
  "llantas",
  "sueldo",
  "adelanto_sueldo",
  "mantenimiento",
  "repuestos",
  "soat_seguro",
  "peaje",
  "otro",
];

const SCOPE_LABEL: Record<ExpenseScope, string> = {
  un_bus: "1 bus",
  varios_buses: "varios",
  todos_los_buses: "todos",
  extracurricular: "extra",
};

function formatDate(iso: string): string {
  const d = new Date(`${iso}T00:00:00`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("es-PE", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

function busLabel(expense: ExpenseListItem, busAlias: Map<number, string>): string {
  // Para gastos compartidos, el listado trae `buses[]` con todos los alias.
  if (expense.buses.length > 0) {
    if (expense.scope === "todos_los_buses") return "toda la flota";
    return expense.buses
      .map((b) => b.alias ?? `#${b.bus_id}`)
      .join(", ");
  }
  if (expense.bus_alias) return expense.bus_alias;
  if (expense.bus_id != null) {
    return busAlias.get(expense.bus_id) ?? `#${expense.bus_id}`;
  }
  // extracurricular sin bus
  return "—";
}

export default function ExpensesDrillDownModal({
  initialDesde,
  initialHasta,
  initialBusIds,
  initialCategorias,
  onClose,
}: {
  initialDesde: string;
  initialHasta: string;
  initialBusIds: number[];
  /** Si null, arranca con todas seleccionadas. */
  initialCategorias?: ExpenseCategory[] | null;
  onClose: () => void;
}) {
  const [desde, setDesde] = useState(initialDesde);
  const [hasta, setHasta] = useState(initialHasta);
  const [busIds, setBusIds] = useState<number[]>(initialBusIds);
  const [categorias, setCategorias] = useState<ExpenseCategory[]>(
    initialCategorias && initialCategorias.length > 0
      ? initialCategorias
      : [...ALL_CATEGORIES]
  );

  const busesQuery = useQuery({
    queryKey: ["buses"],
    queryFn: api.listBuses,
  });
  const buses: Bus[] = busesQuery.data ?? [];
  const busAliasMap = useMemo(() => {
    const m = new Map<number, string>();
    buses.forEach((b) => m.set(b.id, b.alias));
    return m;
  }, [buses]);

  const expensesQuery = useQuery({
    queryKey: [
      "expenses",
      "drilldown",
      desde,
      hasta,
      busIds,
      categorias,
    ],
    queryFn: () =>
      api.listExpenses({
        desde,
        hasta,
        bus_ids: busIds.length > 0 ? busIds : null,
        categorias: categorias.length === ALL_CATEGORIES.length ? null : categorias,
      }),
    // `keepPreviousData` evita flash de "Cargando…" entre cambios de filtro:
    // mientras llega la nueva data, mostramos la anterior con opacidad
    // reducida (la marcamos via `isFetching` abajo).
    placeholderData: keepPreviousData,
  });
  const expenses = expensesQuery.data ?? [];

  const totals = useMemo(() => {
    const total = expenses.reduce((acc, e) => acc + Number(e.monto), 0);
    return { count: expenses.length, total };
  }, [expenses]);

  const toggleCategoria = (c: ExpenseCategory) => {
    setCategorias((prev) =>
      prev.includes(c) ? prev.filter((x) => x !== c) : [...prev, c]
    );
  };
  const toggleBus = (id: number) => {
    setBusIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  const selectAllCategorias = () => setCategorias([...ALL_CATEGORIES]);
  const clearCategorias = () => setCategorias([]);
  const allBusesSelected = busIds.length === 0;

  return (
    <ModalShell open onClose={onClose}>
      <div className="relative w-[1100px] max-w-[97vw] h-[85vh] bg-surface rounded-[18px] border border-line shadow-3 flex flex-col">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-line flex-none">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-md bg-brand-50 grid place-items-center text-brand">
              <Wallet size={16} />
            </div>
            <div>
              <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em]">
                Gastos por categoría
              </div>
              <div className="text-base font-bold text-fg-1">
                Detalle filtrable
              </div>
            </div>
          </div>
          <IconButton icon={<X size={18} />} onClick={onClose} ariaLabel="Cerrar" />
        </div>

        {/* Filtros */}
        <div className="px-5 py-3 border-b border-line bg-bg-deep/40 flex flex-col gap-3 flex-none">
          {/* Fechas */}
          <div className="flex items-center gap-3 flex-wrap">
            <span className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em]">
              Período
            </span>
            <input
              type="date"
              value={desde}
              onChange={(e) => setDesde(e.target.value)}
              className="px-2 h-8 text-sm rounded-md border border-line bg-surface text-fg-1 focus:outline-none focus:border-brand"
            />
            <span className="text-fg-3 text-xs">hasta</span>
            <input
              type="date"
              value={hasta}
              onChange={(e) => setHasta(e.target.value)}
              className="px-2 h-8 text-sm rounded-md border border-line bg-surface text-fg-1 focus:outline-none focus:border-brand"
            />
          </div>

          {/* Categorías (multi) */}
          <div className="flex items-start gap-2 flex-wrap">
            <span className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mt-1.5">
              Categorías
            </span>
            <div className="flex items-center gap-1.5 flex-wrap flex-1">
              {ALL_CATEGORIES.map((c) => {
                const active = categorias.includes(c);
                return (
                  <button
                    key={c}
                    type="button"
                    onClick={() => toggleCategoria(c)}
                    className={`px-2.5 py-1 text-[11px] font-bold rounded-pill border transition-all pressable ${
                      active
                        ? "bg-brand text-white border-brand"
                        : "bg-surface text-fg-2 border-line hover:border-brand-200"
                    }`}
                  >
                    {CATEGORY_LABELS[c]}
                  </button>
                );
              })}
              <button
                type="button"
                onClick={
                  categorias.length === ALL_CATEGORIES.length
                    ? clearCategorias
                    : selectAllCategorias
                }
                className="text-[11px] font-semibold text-fg-3 hover:text-fg-1 ml-1 underline-offset-2 hover:underline"
              >
                {categorias.length === ALL_CATEGORIES.length
                  ? "Limpiar"
                  : "Seleccionar todas"}
              </button>
            </div>
          </div>

          {/* Buses (multi) */}
          {buses.length > 0 && (
            <div className="flex items-start gap-2 flex-wrap">
              <span className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mt-1.5">
                Buses
              </span>
              <div className="flex items-center gap-1.5 flex-wrap flex-1">
                <button
                  type="button"
                  onClick={() => setBusIds([])}
                  className={`px-2.5 py-1 text-[11px] font-bold rounded-pill border transition-all pressable ${
                    allBusesSelected
                      ? "bg-brand text-white border-brand"
                      : "bg-surface text-fg-2 border-line hover:border-brand-200"
                  }`}
                >
                  Todos
                </button>
                {buses.map((b) => {
                  const active = busIds.includes(b.id);
                  return (
                    <button
                      key={b.id}
                      type="button"
                      onClick={() => toggleBus(b.id)}
                      className={`px-2.5 py-1 text-[11px] font-mono font-bold lowercase rounded-pill border transition-all pressable ${
                        active
                          ? "bg-brand text-white border-brand"
                          : "bg-surface text-fg-2 border-line hover:border-brand-200"
                      }`}
                    >
                      {b.alias}
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </div>

        {/* Tabla — al cambiar filtros, el contenido se atenúa a 55% mientras
            la query refetchea (gracias a placeholderData seguimos viendo data
            anterior), y vuelve a 100% cuando llega la nueva. Patrón Linear-style.
            Para la primera carga sí mostramos el loader. */}
        <motion.div
          className="flex-1 overflow-auto px-1"
          animate={{
            opacity:
              expensesQuery.isFetching && !expensesQuery.isLoading ? 0.55 : 1,
          }}
          transition={{ duration: 0.18, ease: [0.2, 0.8, 0.2, 1] }}
        >
          {expensesQuery.isLoading || expensesQuery.isPending ? (
            <div className="py-10 text-center text-fg-3 text-sm flex items-center justify-center gap-2">
              <Loader2 size={14} className="animate-spin" />
              Cargando…
            </div>
          ) : expensesQuery.error ? (
            <div className="py-10 text-center text-not-worked-strong text-sm">
              Error: {(expensesQuery.error as Error).message}
            </div>
          ) : expenses.length === 0 ? (
            <div className="py-12 text-center text-fg-3 text-sm">
              No hay gastos con esos filtros.
            </div>
          ) : (
            <table className="w-full text-sm">
              <thead className="bg-bg-deep sticky top-0 z-10">
                <tr className="text-left text-[11px] uppercase tracking-[0.04em] text-fg-3">
                  <th className="px-4 py-2 font-bold">Fecha</th>
                  <th className="px-4 py-2 font-bold">Categoría</th>
                  <th className="px-4 py-2 font-bold">Descripción</th>
                  <th className="px-4 py-2 font-bold">Bus</th>
                  <th className="px-4 py-2 font-bold">Alcance</th>
                  <th className="px-4 py-2 font-bold text-right">Monto</th>
                  <th className="px-4 py-2 font-bold text-center">Factura</th>
                </tr>
              </thead>
              <tbody>
                {expenses.map((e) => (
                  <tr
                    key={e.id}
                    className="border-b border-line last:border-b-0 hover:bg-bg-deep/40 transition-colors"
                  >
                    <td className="px-4 py-2 text-fg-1 whitespace-nowrap">
                      {formatDate(e.fecha)}
                    </td>
                    <td className="px-4 py-2 text-fg-1">
                      {CATEGORY_LABELS[e.categoria]}
                    </td>
                    <td className="px-4 py-2 text-fg-1 max-w-[280px] truncate" title={e.descripcion}>
                      {e.descripcion}
                    </td>
                    <td className="px-4 py-2 text-fg-2 font-mono lowercase text-xs">
                      {busLabel(e, busAliasMap)}
                    </td>
                    <td className="px-4 py-2 text-fg-3 text-xs">
                      {SCOPE_LABEL[e.scope]}
                    </td>
                    <td className="px-4 py-2 font-mono tabular text-fg-1 font-semibold text-right whitespace-nowrap">
                      {formatSoles(e.monto)}
                    </td>
                    <td className="px-4 py-2 text-center">
                      {e.invoice_id != null ? (
                        <Receipt
                          size={14}
                          className="inline text-worked-strong"
                          aria-label="Tiene factura adjunta"
                        />
                      ) : (
                        <span className="text-fg-4">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </motion.div>

        {/* Footer con totales — count y total se animan en fade-y al cambiar.
            Subtle pero hace que el total "se sienta" en lugar de cambiar
            por arte de magia. */}
        <div className="flex items-center justify-between px-5 py-3 border-t border-line bg-bg-deep/40 flex-none">
          <AnimatePresence mode="wait" initial={false}>
            <motion.div
              key={totals.count}
              initial={{ opacity: 0, y: 4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.18, ease: [0.2, 0.8, 0.2, 1] }}
              className="text-xs text-fg-3"
            >
              {totals.count} {totals.count === 1 ? "gasto" : "gastos"}
            </motion.div>
          </AnimatePresence>
          <div className="flex items-center gap-2">
            <span className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em]">
              Total
            </span>
            <AnimatePresence mode="wait" initial={false}>
              <motion.span
                key={totals.total}
                initial={{ opacity: 0, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -4 }}
                transition={{ duration: 0.18, ease: [0.2, 0.8, 0.2, 1] }}
                className="font-mono tabular font-bold text-lg text-ink"
              >
                {formatSoles(totals.total)}
              </motion.span>
            </AnimatePresence>
          </div>
        </div>
      </div>
    </ModalShell>
  );
}
