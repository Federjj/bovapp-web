/** Sección de insights con IA en el dashboard (Fase 12).
 *
 * 4 cards:
 *  1. Análisis del mes — gpt-5.4-mini explica los movimientos
 *  2. Predicción avanzada — analiza histórico y proyecta 1-3 meses
 *  3. Recomendaciones — 3-5 acciones accionables
 *  4. Preguntale al asistente — deep link al chat con la pregunta
 *
 * Patrón:
 *  - Cada card hace su propio useQuery con staleTime alto (la generación
 *    es cara). El user puede forzar regenerar con un botón ↻.
 *  - Markdown renderizado con react-markdown + remark-gfm (mismo stack que
 *    el chat de Sia para consistencia visual).
 */
import { useMemo, useState } from "react";
import { motion } from "framer-motion";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Lightbulb,
  Loader2,
  MessageCircle,
  RefreshCw,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { api } from "@/lib/api";
import type { DashboardInsight, InsightKind } from "@/lib/types";

/**
 * Props del componente: rango actual del dashboard. Lo usamos para
 * `recommendations` (filtra por período) y para inferir el mes para el
 * análisis mensual (el mes del `hasta`).
 */
export default function AiInsightsSection({
  desde,
  hasta,
}: {
  desde: string;
  hasta: string;
}) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  // Mes del análisis mensual: deducido del `hasta` del rango actual.
  const { analysisYear, analysisMonth } = useMemo(() => {
    const d = new Date(`${hasta}T00:00:00`);
    return {
      analysisYear: d.getFullYear(),
      analysisMonth: d.getMonth() + 1,
    };
  }, [hasta]);

  const refreshOne = (kind: InsightKind) => {
    queryClient.invalidateQueries({ queryKey: ["dashboard", "insight", kind] });
  };

  return (
    <div>
      <div className="flex items-center justify-between mb-4 flex-wrap gap-2">
        <div>
          <div className="flex items-center gap-2 text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-0.5">
            <Sparkles size={12} className="text-brand" />
            Asistente
          </div>
          <div className="text-base font-bold text-ink">
            Análisis y predicciones con IA
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <InsightCard
          index={0}
          icon={TrendingUp}
          title="Análisis del mes"
          subtitle="Explicaciones de los movimientos importantes"
          queryKey={[
            "dashboard",
            "insight",
            "monthly_analysis",
            analysisYear,
            analysisMonth,
          ]}
          queryFn={() => api.getMonthlyInsight(analysisYear, analysisMonth)}
          onRefresh={() => refreshOne("monthly_analysis")}
        />

        <InsightCard
          index={1}
          icon={Sparkles}
          title="Predicción avanzada"
          subtitle="Tendencia, estacionalidad y proyección a 1-3 meses"
          queryKey={["dashboard", "insight", "forecast"]}
          queryFn={() => api.getForecastInsight(12)}
          onRefresh={() => refreshOne("forecast")}
        />

        <InsightCard
          index={2}
          icon={Lightbulb}
          title="Recomendaciones"
          subtitle="Acciones sugeridas según tus datos"
          queryKey={["dashboard", "insight", "recommendations", desde, hasta]}
          queryFn={() => api.getRecommendationsInsight(desde, hasta)}
          onRefresh={() => refreshOne("recommendations")}
        />

        <AskAssistantCard index={3} onAsk={(q) => navigate(`/chat?q=${encodeURIComponent(q)}`)} />
      </div>
    </div>
  );
}

/* ──────────────────────────────────────────────────────────────────── */

interface InsightCardProps {
  index: number;
  icon: typeof TrendingUp;
  title: string;
  subtitle: string;
  queryKey: readonly unknown[];
  queryFn: () => Promise<DashboardInsight>;
  onRefresh: () => void;
}

function InsightCard({
  index,
  icon: Icon,
  title,
  subtitle,
  queryKey,
  queryFn,
  onRefresh,
}: InsightCardProps) {
  const query = useQuery({
    queryKey,
    queryFn,
    // Los insights son caros (LLM): los mantenemos frescos por 10 min y
    // disabled el refetch on focus (sin auto-regeneración al volver al tab).
    staleTime: 10 * 60 * 1000,
    refetchOnWindowFocus: false,
    retry: 1,
  });

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.32, delay: index * 0.06, ease: [0.2, 0.8, 0.2, 1] }}
      className="relative bg-surface rounded-[16px] border border-line shadow-1 p-5 overflow-hidden flex flex-col"
    >
      <div
        className="absolute -top-12 -right-12 w-32 h-32 rounded-full opacity-50 pointer-events-none"
        style={{ background: "var(--glass-bg-tinted)" }}
      />

      <div className="flex items-start gap-3 mb-3 relative">
        <div className="w-9 h-9 rounded-md bg-brand-50 grid place-items-center flex-none">
          <Icon size={18} className="text-brand" strokeWidth={2.2} />
        </div>
        <div className="flex-1 min-w-0">
          <div className="font-bold text-ink text-base leading-tight">{title}</div>
          <div className="text-xs text-fg-3 mt-0.5 leading-snug">{subtitle}</div>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          disabled={query.isFetching}
          className="text-fg-3 hover:text-fg-1 disabled:opacity-40 p-1 -m-1 transition-colors flex-none"
          title="Regenerar análisis"
          aria-label="Regenerar análisis"
        >
          <RefreshCw
            size={14}
            className={query.isFetching ? "animate-spin" : ""}
          />
        </button>
      </div>

      <div className="relative flex-1 min-h-[120px]">
        {query.isLoading || query.isPending ? (
          <InsightSkeleton />
        ) : query.error ? (
          <div className="text-sm text-not-worked-strong flex items-start gap-2">
            <span className="font-bold">!</span>
            <span>
              No se pudo generar el análisis. Probá con <em>Regenerar</em> arriba.
            </span>
          </div>
        ) : !query.data?.markdown?.trim() ? (
          <div className="text-sm text-fg-3 italic">
            No hay datos suficientes en este período para generar un análisis.
          </div>
        ) : (
          <InsightMarkdown markdown={query.data.markdown} />
        )}
      </div>
    </motion.div>
  );
}

/** Estilos para markdown coherentes con el design system. */
function InsightMarkdown({ markdown }: { markdown: string }) {
  return (
    <div className="insight-md text-sm text-fg-1 leading-relaxed">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          // Compactamos algunos elementos para que entren en la card.
          h1: ({ children }) => <p className="font-bold mb-1">{children}</p>,
          h2: ({ children }) => <p className="font-bold mb-1">{children}</p>,
          h3: ({ children }) => <p className="font-bold mb-1">{children}</p>,
          p: ({ children }) => <p className="mb-2 last:mb-0">{children}</p>,
          ul: ({ children }) => (
            <ul className="space-y-1.5 mb-2 last:mb-0">{children}</ul>
          ),
          li: ({ children }) => (
            <li className="flex gap-2 text-fg-2 leading-snug">
              <span className="text-brand mt-0.5 flex-none">·</span>
              <span className="flex-1">{children}</span>
            </li>
          ),
          ol: ({ children }) => (
            <ol className="list-decimal pl-5 space-y-1.5 mb-2 last:mb-0">
              {children}
            </ol>
          ),
          strong: ({ children }) => (
            <strong className="font-bold text-ink">{children}</strong>
          ),
          code: ({ children }) => (
            <code className="px-1 py-0.5 rounded bg-bg text-[0.85em] font-mono">
              {children}
            </code>
          ),
          // Tablas — útil para forecast cuando proyecta varios meses
          table: ({ children }) => (
            <div className="my-2 -mx-1 overflow-x-auto">
              <table className="text-[12px] border-collapse w-full">{children}</table>
            </div>
          ),
          thead: ({ children }) => <thead className="bg-bg-deep">{children}</thead>,
          tr: ({ children }) => (
            <tr className="border-b border-line last:border-b-0">{children}</tr>
          ),
          th: ({ children }) => (
            <th className="text-left font-bold px-2 py-1 text-fg-1 whitespace-nowrap">
              {children}
            </th>
          ),
          td: ({ children }) => (
            <td className="px-2 py-1 text-fg-1 align-top">{children}</td>
          ),
        }}
      >
        {markdown}
      </ReactMarkdown>
    </div>
  );
}

function InsightSkeleton() {
  return (
    <div className="space-y-2 animate-pulse">
      <div className="h-3.5 rounded bg-bg-deep w-[80%]" />
      <div className="h-3.5 rounded bg-bg-deep w-[65%]" />
      <div className="h-3.5 rounded bg-bg-deep w-[72%]" />
      <div className="h-3.5 rounded bg-bg-deep w-[55%]" />
      <div className="text-[11px] text-fg-3 italic mt-3 flex items-center gap-1.5">
        <Loader2 size={11} className="animate-spin" />
        Generando análisis con IA…
      </div>
    </div>
  );
}

/* ──────────────────────────────────────────────────────────────────── */

const EXAMPLE_PROMPTS = [
  "¿Cuánto gané hasta hoy este año?",
  "¿Qué bus me da más rentabilidad?",
  "Hazme un presupuesto para diciembre",
];

function AskAssistantCard({
  index,
  onAsk,
}: {
  index: number;
  onAsk: (question: string) => void;
}) {
  const [value, setValue] = useState("");

  const submit = () => {
    const v = value.trim();
    if (!v) return;
    onAsk(v);
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.32, delay: index * 0.06, ease: [0.2, 0.8, 0.2, 1] }}
      className="relative bg-surface rounded-[16px] border border-line shadow-1 p-5 overflow-hidden flex flex-col"
    >
      <div
        className="absolute -top-12 -right-12 w-32 h-32 rounded-full opacity-50 pointer-events-none"
        style={{ background: "var(--glass-bg-tinted)" }}
      />

      <div className="flex items-start gap-3 mb-3 relative">
        <div className="w-9 h-9 rounded-md bg-brand-50 grid place-items-center flex-none">
          <MessageCircle size={18} className="text-brand" strokeWidth={2.2} />
        </div>
        <div className="flex-1 min-w-0">
          <div className="font-bold text-ink text-base leading-tight">
            Preguntale al asistente
          </div>
          <div className="text-xs text-fg-3 mt-0.5 leading-snug">
            Hablale natural: "cuánto gané este año"
          </div>
        </div>
      </div>

      <div className="flex flex-col gap-3 flex-1">
        <div className="flex flex-wrap gap-1.5">
          {EXAMPLE_PROMPTS.map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => onAsk(p)}
              className="inline-flex items-center gap-1.5 self-start px-2.5 py-1 rounded-pill bg-bg border border-line text-xs text-fg-2 hover:border-brand-200 hover:text-fg-1 transition-colors"
            >
              <Sparkles size={10} className="text-brand flex-none" />
              {p}
            </button>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            submit();
          }}
          className="relative mt-auto"
        >
          <input
            value={value}
            onChange={(e) => setValue(e.target.value)}
            placeholder="Pregúntame lo que quieras…"
            className="w-full px-3 py-2.5 pr-10 rounded-md border border-line bg-surface text-sm text-fg-1 placeholder:text-fg-3 focus:outline-none focus:border-brand transition-colors"
          />
          <button
            type="submit"
            disabled={!value.trim()}
            className="absolute right-1 top-1/2 -translate-y-1/2 w-8 h-8 rounded grid place-items-center text-brand hover:bg-brand-50 disabled:opacity-30 disabled:hover:bg-transparent transition-colors"
            aria-label="Enviar al chat"
          >
            <ArrowRight size={16} />
          </button>
        </form>
      </div>
    </motion.div>
  );
}
