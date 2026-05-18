import { motion } from "framer-motion";
import { Bot, User } from "lucide-react";
import type { ChatMessage } from "@/lib/types";
import ToolCallCard from "./ToolCallCard";

export default function MessageBubble({ message }: { message: ChatMessage }) {
  const isUser = message.role === "user";
  const isAssistant = message.role === "assistant";

  if (!isUser && !isAssistant) return null; // saltar system/tool

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.22, ease: [0.2, 0.8, 0.2, 1] }}
      className={`flex gap-3 ${isUser ? "justify-end" : "justify-start"}`}
    >
      {!isUser && (
        <div className="w-8 h-8 flex-none rounded-full bg-brand-50 text-brand grid place-items-center">
          <Bot size={16} strokeWidth={2.2} />
        </div>
      )}

      <div
        className={`max-w-[680px] flex flex-col gap-1.5 ${isUser ? "items-end" : "items-start"}`}
      >
        {/* Tool calls del assistant (si hubo) — antes del texto */}
        {isAssistant && message.tool_calls && message.tool_calls.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {message.tool_calls.map((tc, i) => (
              <ToolCallCard key={i} toolCall={tc} />
            ))}
          </div>
        )}

        {message.content && (
          <div
            className={`px-4 py-2.5 rounded-[14px] text-sm leading-relaxed whitespace-pre-wrap break-words ${
              isUser
                ? "bg-brand text-white rounded-br-sm"
                : "bg-surface text-fg-1 border border-line shadow-1 rounded-bl-sm"
            }`}
          >
            {message.content}
          </div>
        )}
      </div>

      {isUser && (
        <div className="w-8 h-8 flex-none rounded-full bg-ink text-white grid place-items-center">
          <User size={16} strokeWidth={2.2} />
        </div>
      )}
    </motion.div>
  );
}
