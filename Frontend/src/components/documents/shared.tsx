/** Helpers compartidos del módulo Documentos (Fase 10.2). */
import {
  File,
  FileArchive,
  FileCode,
  FileImage,
  FileSpreadsheet,
  FileText,
  FileType,
  type LucideIcon,
} from "lucide-react";

const EXT_GROUPS: Record<string, { Icon: LucideIcon; color: string }> = {
  pdf: { Icon: FileText, color: "text-red-500" },
  docx: { Icon: FileText, color: "text-blue-500" },
  doc: { Icon: FileText, color: "text-blue-500" },
  xlsx: { Icon: FileSpreadsheet, color: "text-emerald-500" },
  xls: { Icon: FileSpreadsheet, color: "text-emerald-500" },
  xlsm: { Icon: FileSpreadsheet, color: "text-emerald-500" },
  csv: { Icon: FileSpreadsheet, color: "text-emerald-500" },
  pptx: { Icon: FileType, color: "text-orange-500" },
  ppt: { Icon: FileType, color: "text-orange-500" },
  jpg: { Icon: FileImage, color: "text-violet-500" },
  jpeg: { Icon: FileImage, color: "text-violet-500" },
  png: { Icon: FileImage, color: "text-violet-500" },
  webp: { Icon: FileImage, color: "text-violet-500" },
  heic: { Icon: FileImage, color: "text-violet-500" },
  heif: { Icon: FileImage, color: "text-violet-500" },
  gif: { Icon: FileImage, color: "text-violet-500" },
  bmp: { Icon: FileImage, color: "text-violet-500" },
  xml: { Icon: FileCode, color: "text-amber-500" },
  json: { Icon: FileCode, color: "text-amber-500" },
  txt: { Icon: FileText, color: "text-fg-3" },
  zip: { Icon: FileArchive, color: "text-fg-3" },
  rar: { Icon: FileArchive, color: "text-fg-3" },
};

export function iconForExtension(extension: string): { Icon: LucideIcon; color: string } {
  return EXT_GROUPS[extension.toLowerCase()] ?? { Icon: File, color: "text-fg-3" };
}

const IMAGE_EXTENSIONS = new Set([
  "jpg",
  "jpeg",
  "png",
  "webp",
  "heic",
  "heif",
  "gif",
  "bmp",
]);

export function isImageExtension(extension: string): boolean {
  return IMAGE_EXTENSIONS.has(extension.toLowerCase());
}

export function isPdfExtension(extension: string): boolean {
  return extension.toLowerCase() === "pdf";
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** Formatea una fecha ISO (yyyy-mm-dd o ISO completo). */
export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("es-PE", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

/** Días entre hoy y `iso`. Negativo = ya venció. Null si no hay fecha. */
export function daysUntil(iso: string | null | undefined): number | null {
  if (!iso) return null;
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
  if (Number.isNaN(d.getTime())) return null;
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  d.setHours(0, 0, 0, 0);
  return Math.round((d.getTime() - today.getTime()) / 86_400_000);
}

export interface ExpiryBadgeInfo {
  label: string;
  /** Tailwind classes (bg + text). */
  tone: string;
  /** Tooltip con la versión larga (para que se vea en hover en las cards). */
  fullLabel: string;
}

/** Etiqueta de vencimiento — formato COMPACTO para tarjetas en grid donde
 * el espacio horizontal es escaso. Para texto detallado usar el `fullLabel`
 * en un tooltip o el header del modal de detalle. */
export function expiryBadge(iso: string | null | undefined): ExpiryBadgeInfo | null {
  const d = daysUntil(iso);
  if (d === null) return null;

  if (d < 0) {
    const abs = Math.abs(d);
    // Compacto: "Vencido" (corto si pasaron muchos días); en cards más \
    // espaciosas mostramos el detalle.
    const compact = abs <= 30
      ? `Vencido hace ${abs}d`
      : "Vencido";
    return {
      label: compact,
      fullLabel: `Vencido hace ${abs} ${abs === 1 ? "día" : "días"}`,
      tone: "bg-not-worked-bg text-not-worked-strong",
    };
  }
  if (d === 0) {
    return {
      label: "Vence hoy",
      fullLabel: "Vence hoy",
      tone: "bg-warn-bg text-warn",
    };
  }
  if (d <= 30) {
    return {
      label: `Vence en ${d}d`,
      fullLabel: `Vence en ${d} ${d === 1 ? "día" : "días"}`,
      tone: "bg-warn-bg text-warn",
    };
  }
  return {
    label: formatDate(iso ?? null),
    fullLabel: `Vence ${formatDate(iso ?? null)}`,
    tone: "bg-bg text-fg-2 border border-line",
  };
}
