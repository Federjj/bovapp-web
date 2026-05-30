import type { ExpenseScope } from "@/lib/types";

export const SCOPE_META: Record<
  ExpenseScope,
  { label: string; badge: string }
> = {
  un_bus: {
    label: "Un bus",
    badge: "bg-bg text-fg-2 border border-line",
  },
  varios_buses: {
    label: "Varios buses",
    badge: "bg-brand-50 text-brand border border-brand-200",
  },
  todos_los_buses: {
    label: "Todos los buses",
    badge: "bg-brand-50 text-brand border border-brand-200",
  },
  extracurricular: {
    label: "Extracurricular",
    badge: "bg-warn-bg text-fg-2 border border-warn/40",
  },
};

export const SCOPE_FILTER_OPTIONS: { id: ExpenseScope | "all"; label: string }[] = [
  { id: "all", label: "Todos" },
  { id: "un_bus", label: "Un bus" },
  { id: "varios_buses", label: "Varios buses" },
  { id: "todos_los_buses", label: "Todos los buses" },
  { id: "extracurricular", label: "Extracurricular" },
];
