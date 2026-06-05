/**
 * PendingTurn (Fase 13.5 — rediseño chat Gemini-style).
 *
 * Renderiza el "turno en progreso" del asistente: ack + tool calls + estado
 * "pensando". Cambios principales:
 *  - Avatar: Bot → Sparkles brand (consistencia con MessageBubble)
 *  - Halo pulse brand cuando Sia está activa
 *  - Ack: italic gris plano → flat prose-style en lugar de bubble
 *  - "Pensando" indicator: dots → shimmer gradient en texto + dots refinados
 */
import { motion } from "framer-motion";
import type { ToolCallSummary } from "@/lib/types";
import SiaOrb from "@/components/SiaOrb";
import ToolCallCard from "./ToolCallCard";

export default function PendingTurn({
  ack,
  toolCalls,
}: {
  ack: string | null;
  toolCalls: ToolCallSummary[];
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.26, ease: [0.2, 0.8, 0.2, 1] }}
      className="flex gap-3 justify-start"
    >
      {/* Avatar Sia con halo pulse — está activa. SiaOrb (esfera
          cristalina con agua/hielo girando) reemplazó al Sparkles. */}
      <div className="relative w-8 h-8 flex-none mt-0.5">
        <span
          className="absolute inset-0 rounded-full border-2 border-brand/40 animate-brand-pulse pointer-events-none"
          aria-hidden
        />
        <div className="relative w-full h-full grid place-items-center">
          <SiaOrb size={28} />
        </div>
      </div>

      <div className="max-w-[680px] flex-1 flex flex-col gap-2 items-start">
        {/* Ack: prose-flat italic (sin bubble pesada) */}
        {ack && (
          <div className="text-[14px] italic text-fg-3 leading-relaxed">{ack}</div>
        )}

        {/* Tool calls en progreso */}
        {toolCalls.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {toolCalls.map((tc, i) => (
              <ToolCallCard key={i} toolCall={tc} inFlight={i === toolCalls.length - 1} />
            ))}
          </div>
        )}

        {/* Thinking indicator — shimmer text + dots brand */}
        <div className="inline-flex items-center gap-2 mt-0.5">
          <ShimmerText>Sia está pensando</ShimmerText>
          <div className="inline-flex items-center gap-1">
            <Dot delay={0} />
            <Dot delay={0.18} />
            <Dot delay={0.36} />
          </div>
        </div>
      </div>
    </motion.div>
  );
}

/** Texto con gradient animado — efecto "shimmer" sutil que sugiere
 *  procesamiento. Más refinado que un dot pulse plano.
 *  Usa --fg-2 como base (visible en ambos modos) + brand luminoso en el sweep. */
function ShimmerText({ children }: { children: React.ReactNode }) {
  return (
    <span
      className="text-[12.5px] font-semibold italic tracking-tight"
      style={{
        backgroundImage:
          "linear-gradient(90deg, var(--fg-2) 0%, var(--teal-hi) 50%, var(--fg-2) 100%)",
        backgroundSize: "200% 100%",
        WebkitBackgroundClip: "text",
        WebkitTextFillColor: "transparent",
        backgroundClip: "text",
        animation: "chat-shimmer 2.2s ease-in-out infinite",
      }}
    >
      {children}
    </span>
  );
}

function Dot({ delay }: { delay: number }) {
  return (
    <motion.span
      className="w-1.5 h-1.5 rounded-full bg-brand"
      animate={{ opacity: [0.25, 1, 0.25], scale: [0.85, 1, 0.85] }}
      transition={{ duration: 1.2, repeat: Infinity, delay, ease: "easeInOut" }}
    />
  );
}
