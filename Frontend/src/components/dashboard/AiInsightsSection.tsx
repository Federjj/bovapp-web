import { motion } from "framer-motion";
import {
  ArrowRight,
  Lightbulb,
  MessageCircle,
  Sparkles,
  TrendingUp,
  type LucideIcon,
} from "lucide-react";
import type { ReactNode } from "react";

export default function AiInsightsSection() {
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
        <UpcomingPill />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <InsightCard
          index={0}
          icon={TrendingUp}
          title="Análisis del mes"
          subtitle="Explicaciones de los movimientos importantes"
          preview={
            <div className="space-y-1.5 text-sm">
              <p className="text-fg-2 leading-relaxed">
                <span className="text-worked-strong font-semibold">↑ Ingresos +12%</span>{" "}
                principalmente porque{" "}
                <span className="font-mono font-bold text-ink">k1r</span> trabajó 4 días más
                que su promedio histórico.
              </p>
              <p className="text-fg-2 leading-relaxed">
                <span className="text-not-worked-strong font-semibold">↓ Gastos en llantas</span>{" "}
                bajaron, pero combustible subió un 18%.
              </p>
            </div>
          }
        />

        <InsightCard
          index={1}
          icon={Sparkles}
          title="Predicción avanzada"
          subtitle="Considera estacionalidad, eventos y patrones históricos"
          preview={
            <div className="space-y-2 text-sm">
              <p className="text-fg-2 leading-relaxed">
                Para <strong>julio</strong> esperá ganar entre{" "}
                <span className="font-mono font-bold text-ink">S/ 4,200</span> y{" "}
                <span className="font-mono font-bold text-ink">S/ 5,100</span>.
              </p>
              <p className="text-xs text-fg-3">
                Confianza media · basado en últimos 6 julios y feriados patrios.
              </p>
            </div>
          }
        />

        <InsightCard
          index={2}
          icon={Lightbulb}
          title="Recomendaciones"
          subtitle="Acciones sugeridas según tus datos"
          preview={
            <ul className="space-y-1.5 text-sm">
              <li className="flex gap-2 text-fg-2 leading-snug">
                <span className="text-brand mt-0.5">·</span>
                Estás gastando 30% más en combustible que el promedio. ¿Revisar consumo del{" "}
                <span className="font-mono font-bold text-ink">p2r</span>?
              </li>
              <li className="flex gap-2 text-fg-2 leading-snug">
                <span className="text-brand mt-0.5">·</span>
                El <span className="font-mono font-bold text-ink">g5s</span> no trabajó 5
                días seguidos. Verificar si está OK mecánicamente.
              </li>
              <li className="flex gap-2 text-fg-2 leading-snug">
                <span className="text-brand mt-0.5">·</span>
                Subir la tarifa S/ 10 cubriría el aumento de combustible sin perder rentabilidad.
              </li>
            </ul>
          }
        />

        <InsightCard
          index={3}
          icon={MessageCircle}
          title="Preguntale al asistente"
          subtitle="Hablale como a tu papá: 'cuánto gané este año'"
          preview={
            <div className="space-y-3">
              <div className="flex flex-col gap-2">
                <ExamplePrompt>¿Cuánto gané hasta hoy este año?</ExamplePrompt>
                <ExamplePrompt>¿Qué bus me da más rentabilidad?</ExamplePrompt>
                <ExamplePrompt>Hazme un presupuesto para diciembre</ExamplePrompt>
              </div>
              <div className="relative">
                <input
                  disabled
                  placeholder="Pregúntame lo que quieras…"
                  className="w-full px-3 py-2.5 pr-10 rounded-md border border-line bg-bg text-sm cursor-not-allowed text-fg-3"
                />
                <button
                  disabled
                  className="absolute right-1 top-1/2 -translate-y-1/2 w-8 h-8 rounded grid place-items-center text-fg-4 cursor-not-allowed"
                >
                  <ArrowRight size={16} />
                </button>
              </div>
            </div>
          }
        />
      </div>
    </div>
  );
}

function InsightCard({
  icon: Icon,
  title,
  subtitle,
  preview,
  index,
}: {
  icon: LucideIcon;
  title: string;
  subtitle: string;
  preview: ReactNode;
  index: number;
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.32, delay: index * 0.06, ease: [0.2, 0.8, 0.2, 1] }}
      className="relative bg-surface rounded-[16px] border border-line shadow-1 p-5 overflow-hidden"
    >
      {/* Sutil tinte teal en la esquina */}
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
      </div>

      <div className="relative">
        {/* Contenido preview con opacidad reducida */}
        <div className="opacity-70 pointer-events-none select-none">{preview}</div>
      </div>

      <div className="mt-4 pt-3 border-t border-line flex items-center justify-between">
        <span className="inline-flex items-center gap-1.5 text-[11px] font-bold text-brand">
          <Sparkles size={11} />
          Se activa con Fase 4 · voz + IA
        </span>
      </div>
    </motion.div>
  );
}

function ExamplePrompt({ children }: { children: ReactNode }) {
  return (
    <div className="inline-flex items-center gap-1.5 self-start px-2.5 py-1 rounded-pill bg-bg border border-line text-xs text-fg-2">
      <Sparkles size={10} className="text-brand flex-none" />
      <span>{children}</span>
    </div>
  );
}

function UpcomingPill() {
  return (
    <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-pill bg-brand-50 text-brand text-[11px] font-bold uppercase tracking-[0.04em]">
      <Sparkles size={11} />
      Próximamente
    </span>
  );
}
