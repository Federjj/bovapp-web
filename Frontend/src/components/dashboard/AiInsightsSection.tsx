/** Sección de insights con IA en el dashboard (Fase 12 + rediseño 13.3.E).
 *
 * 4 cards:
 *  1. Análisis del mes
 *  2. Predicción avanzada
 *  3. Recomendaciones
 *  4. Preguntale al asistente (la MÁS prominente — es lo que más diferencia
 *     a BovApp y queremos enfatizarlo)
 *
 * Audit visual:
 *  - Header de sección con orb brand → señaliza "esto es IA"
 *  - InsightCards con radial decor sutil del icono (presencia sin peso)
 *  - AskAssistantCard con `ambient-mesh-sia` + border brand → destaca
 *    visualmente del resto sin ser estridente
 *  - Chips de ejemplo con glass tinted + hover glow → invitan a clickear
 *  - rounded 16 → 18 consistencia con el resto del dashboard
 */
import { useMemo, useState } from "react";
import { motion } from "framer-motion";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Clock,
  Lightbulb,
  Loader2,
  MessageCircle,
  RefreshCw,
  Sparkles,
  TrendingUp,
  type LucideIcon,
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import Tooltip from "@/components/Tooltip";
import { api } from "@/lib/api";
import { useReducedMotionPref } from "@/lib/useMediaQuery";
import type { DashboardInsight } from "@/lib/types";

/** "hace X" en español compacto. Usado en el subtítulo "Generado hace X"
 *  del card de insight. */
function formatRelativeEs(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return null;
  const diffMs = Date.now() - then;
  const sec = Math.max(0, Math.floor(diffMs / 1000));
  if (sec < 60) return "hace unos segundos";
  const min = Math.floor(sec / 60);
  if (min < 60) return `hace ${min} min`;
  const hr = Math.floor(min / 60);
  if (hr < 24) return `hace ${hr} h`;
  const day = Math.floor(hr / 24);
  if (day === 1) return "ayer";
  if (day < 7) return `hace ${day} días`;
  if (day < 30) return `hace ${Math.floor(day / 7)} sem`;
  if (day < 365) return `hace ${Math.floor(day / 30)} meses`;
  return `hace ${Math.floor(day / 365)} años`;
}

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

  const { analysisYear, analysisMonth } = useMemo(() => {
    const d = new Date(`${hasta}T00:00:00`);
    return {
      analysisYear: d.getFullYear(),
      analysisMonth: d.getMonth() + 1,
    };
  }, [hasta]);

  return (
    <div>
      {/* Header de sección con orb brand */}
      <div className="flex items-center justify-between mb-4 flex-wrap gap-2">
        <div className="flex items-center gap-3">
          <div
            className="w-9 h-9 rounded-md grid place-items-center flex-none animate-brand-pulse"
            style={{
              background: "rgb(20 82 94 / 0.10)",
              color: "var(--teal-400)",
            }}
            aria-hidden
          >
            <Sparkles size={18} strokeWidth={2.2} />
          </div>
          <div>
            <div className="flex items-center gap-2 text-[11px] font-bold text-fg-3 uppercase tracking-[0.08em] mb-0.5">
              Asistente
            </div>
            <div className="text-base font-bold text-ink leading-tight">
              Análisis y predicciones con IA
            </div>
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
          fetcher={(force) =>
            api.getMonthlyInsight(analysisYear, analysisMonth, force)
          }
        />

        <InsightCard
          index={1}
          icon={Sparkles}
          title="Predicción avanzada"
          subtitle="Tendencia, estacionalidad y proyección a 1-3 meses"
          queryKey={["dashboard", "insight", "forecast"]}
          fetcher={(force) => api.getForecastInsight(12, force)}
        />

        <InsightCard
          index={2}
          icon={Lightbulb}
          title="Recomendaciones"
          subtitle="Acciones sugeridas según tus datos"
          queryKey={["dashboard", "insight", "recommendations", desde, hasta]}
          fetcher={(force) => api.getRecommendationsInsight(desde, hasta, force)}
        />

        <AskAssistantCard
          index={3}
          onAsk={(q) => navigate(`/chat?q=${encodeURIComponent(q)}`)}
        />
      </div>
    </div>
  );
}

/* ──────────────────────────────────────────────────────────────────── */

interface InsightCardProps {
  index: number;
  icon: LucideIcon;
  title: string;
  subtitle: string;
  queryKey: readonly unknown[];
  /** `force=true` salta el cache del backend y regenera con LLM. */
  fetcher: (force: boolean) => Promise<DashboardInsight>;
}

/** Card de insight con cache server-side (Fase 14.A).
 *
 *  Estrategia de fetching:
 *  - La query normal (mount, reload, cambio de filtros) llama SIN force →
 *    el backend devuelve el cache si existe. Token cost ≈ 0.
 *  - El botón "Actualizar" dispara una `useMutation` con force=true →
 *    backend regenera con LLM, persiste, devuelve. El resultado se escribe
 *    en el cache de React Query con `setQueryData` para evitar un fetch
 *    extra después de la mutation.
 *
 *  `staleTime: Infinity` + `refetchOnWindowFocus: false` aseguran que React
 *  Query NO dispare refetches silenciosos. El backend ya cachea, pero igual
 *  evitamos viajes innecesarios al servidor mientras el componente está
 *  montado en el dashboard.
 */
function InsightCard({
  index,
  icon: Icon,
  title,
  subtitle,
  queryKey,
  fetcher,
}: InsightCardProps) {
  const queryClient = useQueryClient();

  const query = useQuery({
    queryKey,
    queryFn: () => fetcher(false),
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    retry: 1,
  });

  const refreshMut = useMutation({
    mutationFn: () => fetcher(true),
    onSuccess: (fresh) => {
      // Inyectamos el resultado fresco directo en el cache para que el card
      // se actualice sin disparar otro GET.
      queryClient.setQueryData(queryKey, fresh);
    },
  });

  const isWorking = query.isFetching || refreshMut.isPending;
  const generatedRel = formatRelativeEs(query.data?.generated_at);
  const reduce = useReducedMotionPref();

  return (
    <motion.div
      initial={reduce ? { opacity: 0 } : { opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{
        duration: reduce ? 0.15 : 0.32,
        delay: reduce ? 0 : index * 0.06,
        ease: [0.2, 0.8, 0.2, 1],
      }}
      className="relative bg-surface rounded-[18px] border border-line shadow-1 p-5 overflow-hidden flex flex-col"
    >
      {/* Decor radial brand sutil en esquina superior derecha */}
      <div
        className="absolute inset-0 pointer-events-none"
        style={{
          background:
            "radial-gradient(circle at 92% 0%, rgb(20 82 94 / 0.06), transparent 55%)",
        }}
        aria-hidden
      />

      <div className="flex items-start gap-3 mb-3 relative">
        <div
          className="w-9 h-9 rounded-md grid place-items-center flex-none"
          style={{
            background: "rgb(20 82 94 / 0.10)",
            color: "var(--teal-400)",
          }}
        >
          <Icon size={18} strokeWidth={2.2} />
        </div>
        <div className="flex-1 min-w-0">
          <div className="font-bold text-ink text-base leading-tight">{title}</div>
          <div className="text-xs text-fg-3 mt-0.5 leading-snug">{subtitle}</div>
        </div>
        <Tooltip
          label={
            isWorking
              ? "Generando…"
              : generatedRel
                ? `Regenerar (último: ${generatedRel})`
                : "Generar análisis"
          }
          side="top"
        >
          <button
            type="button"
            onClick={() => refreshMut.mutate()}
            disabled={isWorking}
            className="text-fg-3 hover:text-brand disabled:opacity-40 p-1 -m-1 transition-colors flex-none pressable"
            aria-label="Regenerar análisis"
          >
            <RefreshCw size={14} className={isWorking ? "animate-spin" : ""} />
          </button>
        </Tooltip>
      </div>

      <div className="relative flex-1 min-h-[120px]">
        {query.isLoading || query.isPending ? (
          <InsightSkeleton />
        ) : query.error ? (
          <div className="text-sm text-not-worked-strong flex items-start gap-2">
            <span className="font-bold">!</span>
            <span>
              No se pudo generar el análisis. Prueba con <em>Regenerar</em> arriba.
            </span>
          </div>
        ) : !query.data?.markdown?.trim() ? (
          <div className="text-sm text-fg-3 italic">
            No hay datos suficientes en este período para generar un análisis.
          </div>
        ) : (
          <div className={refreshMut.isPending ? "opacity-60 transition-opacity" : ""}>
            <InsightMarkdown markdown={query.data.markdown} />
          </div>
        )}
      </div>

      {/* Footer: "Generado hace X" sutil al pie del card. Solo si hay data. */}
      {generatedRel && query.data?.markdown?.trim() && (
        <div className="relative mt-3 pt-3 border-t border-line/60 flex items-center gap-1.5 text-[10.5px] text-fg-3 tracking-[0.04em]">
          <Clock size={10} strokeWidth={2.2} className="text-fg-4" />
          <span>Generado {generatedRel}</span>
          {query.data?.cached && (
            <span className="ml-auto inline-flex items-center gap-1 text-[10px] text-fg-4 uppercase tracking-[0.06em]">
              <span className="w-1 h-1 rounded-full bg-fg-4" />
              Cache
            </span>
          )}
        </div>
      )}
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
            <code className="px-1 py-0.5 rounded bg-bg-deep text-[0.85em] font-mono">
              {children}
            </code>
          ),
          table: ({ children }) => (
            <div className="my-2 -mx-1 overflow-x-auto">
              <table className="text-[12px] border-collapse w-full">
                {children}
              </table>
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

/**
 * Card destacada — la 4ta del grid. Es la MÁS importante porque enfatiza
 * el diferencial de BovApp (la IA). Por eso:
 *  - Fondo con `ambient-mesh-sia` (gradient mesh más intenso)
 *  - Border brand sutil
 *  - Icono con animación brand-pulse
 *  - Glow brand al hover
 *  - Chips de ejemplo con glass tinted (sensación de "toca esto")
 *  - Input con focus ring brand
 */
function AskAssistantCard({
  index,
  onAsk,
}: {
  index: number;
  onAsk: (question: string) => void;
}) {
  const [value, setValue] = useState("");
  const reduce = useReducedMotionPref();

  const submit = () => {
    const v = value.trim();
    if (!v) return;
    onAsk(v);
  };

  return (
    <motion.div
      initial={reduce ? { opacity: 0 } : { opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{
        duration: reduce ? 0.15 : 0.32,
        delay: reduce ? 0 : index * 0.06,
        ease: [0.2, 0.8, 0.2, 1],
      }}
      whileHover={
        reduce
          ? undefined
          : {
              y: -2,
              boxShadow:
                "0 0 0 1px rgb(20 82 94 / 0.18), 0 12px 36px rgb(20 82 94 / 0.18)",
              transition: { duration: 0.2 },
            }
      }
      className="relative ambient-mesh-sia rounded-[18px] border border-brand/20 shadow-1 p-5 overflow-hidden flex flex-col bg-surface"
    >
      <div className="flex items-start gap-3 mb-3 relative">
        <div
          className="w-9 h-9 rounded-md grid place-items-center flex-none animate-brand-pulse"
          style={{
            background:
              "linear-gradient(135deg, var(--teal-400) 0%, var(--teal-300) 100%)",
            color: "white",
          }}
        >
          <MessageCircle size={18} strokeWidth={2.2} />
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

      <div className="flex flex-col gap-3 flex-1 relative">
        {/* Chips de ejemplo con glass + hover glow */}
        <div className="flex flex-wrap gap-1.5">
          {EXAMPLE_PROMPTS.map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => onAsk(p)}
              className="inline-flex items-center gap-1.5 self-start px-2.5 py-1 rounded-pill glass-tinted text-xs text-fg-2 hover:text-fg-1 hover:shadow-glow-soft transition-all duration-150 pressable border border-brand/15"
            >
              <Sparkles size={10} className="text-brand flex-none" />
              {p}
            </button>
          ))}
        </div>

        {/* Input — focus ring brand */}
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
            className="w-full px-3.5 py-2.5 pr-11 rounded-md border border-line bg-surface text-sm text-fg-1 placeholder:text-fg-3 focus:outline-none focus:border-brand focus:shadow-ring-focus transition-all duration-150"
          />
          <button
            type="submit"
            disabled={!value.trim()}
            className="absolute right-1.5 top-1/2 -translate-y-1/2 w-8 h-8 rounded grid place-items-center text-white bg-brand hover:bg-brand-500 disabled:bg-bg-deep disabled:text-fg-4 transition-all duration-150 pressable"
            aria-label="Enviar al chat"
          >
            <ArrowRight size={15} strokeWidth={2.5} />
          </button>
        </form>
      </div>
    </motion.div>
  );
}
