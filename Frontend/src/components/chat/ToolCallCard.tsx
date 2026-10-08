import { motion } from "framer-motion";
import {
  Bus as BusIcon,
  CalendarCheck,
  CalendarDays,
  CheckCircle2,
  FileText,
  PenLine,
  Presentation,
  Receipt,
  Search,
  Sparkles,
  Trash2,
  TrendingUp,
  XCircle,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { ToolCallSummary } from "@/lib/types";

interface ToolMeta {
  icon: LucideIcon;
  label: string;
  tone: "neutral" | "write" | "read" | "delete";
}

const META: Record<string, ToolMeta> = {
  list_buses: { icon: BusIcon, label: "Consultó buses", tone: "read" },
  query_calendar: { icon: CalendarDays, label: "Consultó calendario", tone: "read" },
  query_dashboard: { icon: Search, label: "Consultó dashboard", tone: "read" },
  query_projection: { icon: Sparkles, label: "Calculó proyección", tone: "read" },
  register_expense: { icon: Receipt, label: "Registró gasto", tone: "write" },
  register_extra_income: {
    icon: TrendingUp,
    label: "Registró ingreso extra",
    tone: "write",
  },
  mark_day: { icon: CalendarCheck, label: "Marcó día", tone: "write" },
  set_day_note: { icon: PenLine, label: "Editó nota del día", tone: "write" },
  set_month_note: { icon: PenLine, label: "Editó nota del mes", tone: "write" },
  change_tarifa: { icon: Receipt, label: "Cambió tarifa", tone: "write" },
  delete_expense: { icon: Trash2, label: "Borró gasto", tone: "delete" },
  delete_extra_income: { icon: Trash2, label: "Borró ingreso extra", tone: "delete" },
  generate_slide_preview: { icon: Presentation, label: "Armó preview", tone: "read" },
  generate_document: { icon: FileText, label: "Generó documento", tone: "write" },
  generate_business_document: { icon: FileText, label: "Armó documento", tone: "write" },
  generar_preliminar_factura: { icon: FileText, label: "Armó preliminar", tone: "write" },
  confirm_data_for_document: { icon: FileText, label: "Confirmando datos", tone: "read" },
  get_business_profile: { icon: BusIcon, label: "Leyó tu empresa", tone: "read" },
  analyze_uploaded_pdf: { icon: FileText, label: "Leyó tu archivo", tone: "read" },
};

const FALLBACK: ToolMeta = { icon: Sparkles, label: "Acción", tone: "neutral" };

export default function ToolCallCard({
  toolCall,
  inFlight = false,
}: {
  toolCall: ToolCallSummary;
  inFlight?: boolean;
}) {
  const meta = META[toolCall.name] ?? FALLBACK;
  const Icon = meta.icon;
  const hasError = "error" in toolCall.result;
  const summary = describeResult(toolCall);

  // PALETA UNIFICADA: bg-bg-deep + border-line-2 base para TODOS los tones,
  // así el texto fg-1 contrasta bien en light y dark. El "tone" sólo afecta
  // al mini-orb del ícono y al check status. Antes: bg coloreado + text-fg-1
  // → en dark mode el text blanco quedaba sobre verde claro = ilegible.
  const iconOrbStyle = {
    neutral: "bg-bg border border-line-2 text-fg-3",
    read: "bg-brand-50 border border-brand/15 text-brand",
    write: "bg-worked-bg/70 border border-worked/15 text-worked-strong",
    delete: "bg-not-worked-bg/70 border border-not-worked/15 text-not-worked-strong",
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 4, scale: 0.98 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.2, ease: [0.2, 0.8, 0.2, 1] }}
      className="inline-flex items-center gap-2 pl-1 pr-3 py-1 rounded-md bg-bg-deep/80 border border-line-2 text-[12.5px] backdrop-blur-sm"
    >
      <span
        className={`w-5 h-5 rounded-[5px] grid place-items-center shrink-0 ${iconOrbStyle[meta.tone]} ${
          inFlight ? "animate-pulse" : ""
        }`}
      >
        <Icon size={11} strokeWidth={2.4} />
      </span>
      <span className="font-semibold text-fg-1">{meta.label}</span>
      {summary && (
        <>
          <span className="text-fg-4 text-[10px]">·</span>
          <span className="text-fg-2 truncate max-w-[280px]">{summary}</span>
        </>
      )}
      {hasError ? (
        <XCircle size={12} className="text-not-worked-strong flex-none ml-0.5" />
      ) : (
        <CheckCircle2 size={12} className="text-worked-strong flex-none ml-0.5" />
      )}
    </motion.div>
  );
}

function describeResult(tc: ToolCallSummary): string {
  const r = tc.result as Record<string, unknown>;
  if ("error" in r) return String(r.error).slice(0, 80);

  switch (tc.name) {
    case "list_buses":
      return `${r.count} buses`;
    case "register_expense":
      return `S/ ${num(r.monto)} · ${str(r.categoria)}`;
    case "register_extra_income":
      return `S/ ${num(r.monto)} · ${str(r.descripcion)}`;
    case "mark_day":
      return r.trabajado ? "trabajó" : "no trabajó";
    case "change_tarifa":
      return `nueva tarifa S/ ${num(r.nuevo_valor)}`;
    case "delete_expense":
    case "delete_extra_income": {
      const d = r.deleted as Record<string, unknown> | undefined;
      return d ? `S/ ${num(d.monto)} · ${str(d.descripcion)}` : "";
    }
    case "query_calendar":
      return `${str((r.bus as Record<string, unknown>)?.alias ?? "")} · ${r.month}/${r.year}`;
    case "query_dashboard":
      return `S/ ${num(r.ganancia_liquida)} líquido`;
    case "query_projection":
      return `S/ ${num(r.promedio_mensual_ganancia)} promedio`;
    case "generate_slide_preview":
      return `${num(r.slides_count)} slides`;
    case "generate_document":
      return r.format ? `${String(r.format).toUpperCase()} listo` : "documento listo";
    default:
      return "";
  }
}

function num(v: unknown): string {
  const n = typeof v === "number" ? v : Number(v ?? 0);
  return n.toLocaleString("en-US", { maximumFractionDigits: 2 });
}
function str(v: unknown): string {
  return typeof v === "string" ? v : String(v ?? "");
}
