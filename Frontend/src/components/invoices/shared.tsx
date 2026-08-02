import type { ReactNode } from "react";
import { FileCode2, FileText, ImageIcon, type LucideIcon } from "lucide-react";
import type { ExpenseCategory, InvoiceFileKind, InvoiceKind } from "@/lib/types";
import { formatSoles } from "@/lib/format";

export const INPUT_CLS =
  "w-full px-3 py-2 rounded-md border border-line-2 bg-bg-deep text-[13.5px] text-fg-1 transition-shadow focus:outline-none focus:border-brand focus-visible:ring-2 focus-visible:ring-brand/25";
export const FIELD_LABEL_CLS =
  "text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em]";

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
  { label: string; badge: string; dot: string; stripe: string }
> = {
  gasto: {
    label: "Gasto",
    // Más sutil: bg-tinted/60 SIN border duro (rediseño language)
    badge: "bg-not-worked-bg/60 text-not-worked-strong",
    dot: "bg-not-worked-strong",
    stripe: "bg-not-worked",
  },
  ingreso: {
    label: "Ingreso",
    badge: "bg-worked-bg/60 text-worked-strong",
    dot: "bg-worked-strong",
    stripe: "bg-worked",
  },
  indeterminado: {
    label: "Sin clasificar",
    badge: "bg-warn-bg/60 text-fg-2",
    dot: "bg-warn",
    stripe: "bg-line-2",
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
  adelanto_sueldo: "Adelanto de sueldo",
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
  "adelanto_sueldo",
  "soat_seguro",
  "peaje",
  "otro",
];

export function KindBadge({ kind }: { kind: InvoiceKind }) {
  const meta = KIND_META[kind];
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-pill text-[11px] font-bold ${meta.badge}`}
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

/** Etiqueta humana para una factura: serie-número si está, sino `#id`. */
export function invoiceLabel(invoice: {
  id: number;
  serie?: string | null;
  numero?: string | null;
}): string {
  if (invoice.serie && invoice.numero) return `${invoice.serie}-${invoice.numero}`;
  return `#${invoice.id}`;
}

/** Etiqueta humana para un gasto/ingreso: "Gasto del 25 abr (S/ 304)". */
export function movementLabel(
  kind: "gasto" | "ingreso",
  fecha: string,
  monto?: string | number | null
): string {
  const dateStr = formatDate(fecha);
  const word = kind === "gasto" ? "Gasto" : "Ingreso";
  if (monto != null && monto !== "") {
    return `${word} del ${dateStr} (${formatSoles(monto, { prefix: true })})`;
  }
  return `${word} del ${dateStr}`;
}

/** Reparto equitativo en centavos (la suma da exactamente el total). */
export function equalSplit(
  total: number,
  busIds: number[]
): Record<number, string> {
  const out: Record<number, string> = {};
  const n = busIds.length;
  if (n === 0 || !Number.isFinite(total) || total <= 0) {
    busIds.forEach((id) => (out[id] = "0"));
    return out;
  }
  const cents = Math.round(total * 100);
  const base = Math.floor(cents / n);
  const rem = cents - base * n;
  busIds.forEach((id, i) => {
    out[id] = ((base + (i < rem ? 1 : 0)) / 100).toFixed(2);
  });
  return out;
}

/** Al editar la parte de un bus, redistribuye el remanente equitativamente
 * entre los demás (así la suma siempre queda igual al total y el usuario no
 * tiene que calcular). El bus editado guarda el valor raw que el usuario tipeó. */
export function rebalanceShares(
  prev: Record<number, string>,
  editedId: number,
  newVal: string,
  total: number,
  busIds: number[]
): Record<number, string> {
  const editedNum = Math.max(0, Number(newVal) || 0);
  const others = busIds.filter((id) => id !== editedId);
  if (others.length === 0) {
    return { ...prev, [editedId]: newVal };
  }
  const remaining = Math.max(0, total - editedNum);
  const distributed = equalSplit(remaining, others);
  // El editado conserva el string raw (permite "0.5" mientras escriben).
  return { ...prev, ...distributed, [editedId]: newVal };
}
