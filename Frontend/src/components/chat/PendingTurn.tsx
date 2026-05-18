/**
 * Renderiza el "turno en progreso" del asistente: el acknowledgment
 * + las tool calls que van llegando + spinner mientras espera la respuesta final.
 */
import { motion } from "framer-motion";
import { Bot } from "lucide-react";
import type { ToolCallSummary } from "@/lib/types";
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
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      className="flex gap-3 justify-start"
    >
      <div className="w-8 h-8 flex-none rounded-full bg-brand-50 text-brand grid place-items-center">
        <Bot size={16} strokeWidth={2.2} />
      </div>
      <div className="max-w-[680px] flex flex-col gap-1.5 items-start">
        {ack && (
          <div className="px-4 py-2 rounded-[14px] text-sm italic text-fg-3 bg-bg border border-line rounded-bl-sm">
            {ack}
          </div>
        )}
        {toolCalls.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {toolCalls.map((tc, i) => (
              <ToolCallCard key={i} toolCall={tc} inFlight={i === toolCalls.length - 1} />
            ))}
          </div>
        )}
        <div className="inline-flex items-center gap-1 text-fg-3 text-xs px-2">
          <Dot delay={0} />
          <Dot delay={0.15} />
          <Dot delay={0.3} />
        </div>
      </div>
    </motion.div>
  );
}

function Dot({ delay }: { delay: number }) {
  return (
    <motion.span
      className="w-1.5 h-1.5 rounded-full bg-fg-3"
      animate={{ opacity: [0.3, 1, 0.3] }}
      transition={{ duration: 1.2, repeat: Infinity, delay }}
    />
  );
}
