import type { ReactNode } from "react";
import { FileCode2, FileText, ImageIcon, type LucideIcon } from "lucide-react";
import type { ExpenseCategory, InvoiceFileKind, InvoiceKind } from "@/lib/types";

export const INPUT_CLS =
  "w-full px-3 py-2 rounded-md border border-line-2 bg-bg text-sm text-fg-1 focus:outline-none focus:border-brand";
export const FIELD_LABEL_CLS =
  "text-[11px] font-bold text-fg-3 uppercase tracking-[0.04em]";

export function Field({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <label className="flex flex-col gap-1">
      <span className={FIELD_LABEL_CLS}>{label}</span>
      {children}
    </label>
  );
}

export const KIND_META: Record<
  InvoiceKind,
  { label: string; badge: string; dot: string }
> = {
  gasto: {
    label: "Gasto",
    badge: "bg-not-worked-bg text-not-worked-strong border border-not-worked/30",
    dot: "bg-not-worked-strong",
  },
  ingreso: {
    label: "Ingreso",
    badge: "bg-worked-bg text-worked-strong border border-worked/30",
    dot: "bg-worked-strong",
  },
  indeterminado: {
    label: "Sin clasificar",
    badge: "bg-warn-bg text-fg-2 border border-warn/40",
    dot: "bg-warn",
  },
};

export const FILE_KIND_ICON: Record<InvoiceFileKind, LucideIcon> = {
  image: ImageIcon,
  pdf: FileText,
  xml: FileCode2,
};

export const CATEGORY_LABELS: Record<ExpenseCategory, string> = {
  llantas: "Llantas",
  combustible: "Combustible",
  sueldo: "Sueldo",
  mantenimiento: "Mantenimiento",
  repuestos: "Repuestos",
  soat_seguro: "SOAT / Seguro",
  peaje: "Peaje",
  otro: "Otro",
};

export const CATEGORIES: ExpenseCategory[] = [
  "combustible",
  "llantas",
  "repuestos",
  "mantenimiento",
  "sueldo",
  "soat_seguro",
  "peaje",
  "otro",
];

export function KindBadge({ kind }: { kind: InvoiceKind }) {
  const meta = KIND_META[kind];
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-pill text-xs font-bold ${meta.badge}`}
    >
      <span className={`w-1.5 h-1.5 rounded-full ${meta.dot}`} />
      {meta.label}
    </span>
  );
}

/** Formatea fecha ISO (YYYY-MM-DD o ISO datetime) a "21 may 2026". */
export function formatDate(iso: string | null): string {
  if (!iso) return "—";
  const datePart = iso.slice(0, 10);
  const [y, m, d] = datePart.split("-").map(Number);
  if (!y || !m || !d) return "—";
  const date = new Date(y, m - 1, d);
  const label = date.toLocaleDateString("es-PE", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
  return label;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
