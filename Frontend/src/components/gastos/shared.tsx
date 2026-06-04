import type { ExpenseScope } from "@/lib/types";

/** Meta de cada scope: label + badge sutil + stripe izquierda para GastoRow.
 *  Aplicamos el lenguaje del rediseño (bg-tinted/60 sin border duro). */
export const SCOPE_META: Record<
  ExpenseScope,
  { label: string; badge: string; stripe: string }
> = {
  un_bus: {
    label: "Un bus",
    badge: "bg-bg-deep/60 text-fg-2",
    stripe: "bg-line-2",
  },
  varios_buses: {
    label: "Varios buses",
    badge: "bg-brand-50/70 text-brand",
    stripe: "bg-brand/40",
  },
  todos_los_buses: {
    label: "Todos los buses",
    badge: "bg-brand-50/70 text-brand",
    stripe: "bg-brand/60",
  },
  extracurricular: {
    label: "Extracurricular",
    badge: "bg-warn-bg/70 text-fg-2",
    stripe: "bg-warn/50",
  },
};

export const SCOPE_FILTER_OPTIONS: { id: ExpenseScope | "all"; label: string }[] = [
  { id: "all", label: "Todos" },
  { id: "un_bus", label: "Un bus" },
  { id: "varios_buses", label: "Varios buses" },
  { id: "todos_los_buses", label: "Todos los buses" },
  { id: "extracurricular", label: "Extracurricular" },
];
