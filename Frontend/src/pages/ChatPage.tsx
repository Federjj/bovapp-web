import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, Sparkles, Wifi, WifiOff } from "lucide-react";
import { api } from "@/lib/api";
import { useChat } from "@/lib/useChat";
import ConversationList from "@/components/chat/ConversationList";
import ChatInput from "@/components/chat/ChatInput";
import MessageBubble from "@/components/chat/MessageBubble";
import PendingTurn from "@/components/chat/PendingTurn";

export default function ChatPage() {
  const chat = useChat();
  const queryClient = useQueryClient();
  const [muted, setMuted] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  // Cargar historial cuando se selecciona una conversación existente
  const detailQuery = useQuery({
    queryKey: ["conversation", chat.conversationId],
    queryFn: () =>
      chat.conversationId !== null
        ? api.getConversation(chat.conversationId)
        : Promise.resolve(null),
    enabled: chat.conversationId !== null,
  });

  // Auto-scroll al final cuando llegan mensajes nuevos
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [chat.messages, chat.pendingAck, chat.pendingToolCalls]);

  // Refrescar lista de conversaciones cuando llega respuesta del assistant
  useEffect(() => {
    if (!chat.isAwaitingResponse && chat.messages.length > 0) {
      queryClient.invalidateQueries({ queryKey: ["conversations"] });
    }
  }, [chat.isAwaitingResponse, chat.messages.length, queryClient]);

  const handleSelectConversation = async (id: number) => {
    // Cargar mensajes y setearlos en el hook
    try {
      const detail = await api.getConversation(id);
      chat.setConversation(id, detail.messages);
    } catch {
      chat.setConversation(id, []);
    }
  };

  const handleNewConversation = () => chat.setConversation(null, []);

  return (
    <div className="flex-1 flex overflow-hidden">
      <ConversationList
        activeId={chat.conversationId}
        onSelect={handleSelectConversation}
        onNew={handleNewConversation}
      />

      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Header del chat */}
        <div className="flex items-center justify-between px-6 py-3 border-b border-line bg-bg">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-full bg-brand-50 grid place-items-center">
              <Sparkles size={16} className="text-brand" />
            </div>
            <div>
              <div className="font-bold text-ink text-sm leading-tight">
                {detailQuery.data?.title ||
                  chat.messages.find((m) => m.role === "user")?.content?.slice(0, 50) ||
                  "Asistente BovApp"}
              </div>
              {!chat.conversationId && (
                <div className="text-[11px] text-fg-3">Nueva conversación</div>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2 text-[11px]">
            {chat.status === "connected" ? (
              <span className="inline-flex items-center gap-1 text-worked-strong">
                <Wifi size={12} />
                conectado
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 text-fg-3">
                <WifiOff size={12} />
                {chat.status === "connecting" ? "conectando…" : "sin conexión"}
              </span>
            )}
          </div>
        </div>

        {/* Mensajes */}
        <div
          ref={scrollRef}
          className="flex-1 overflow-auto px-6 py-5"
          style={{ scrollBehavior: "smooth" }}
        >
          {chat.messages.length === 0 && !chat.isAwaitingResponse && (
            <EmptyState onPrompt={(p) => chat.sendMessage(p)} />
          )}

          <div className="max-w-[900px] mx-auto flex flex-col gap-4">
            {chat.messages.map((m) => (
              <MessageBubble key={m.id} message={m} />
            ))}
            {chat.isAwaitingResponse && (
              <PendingTurn ack={chat.pendingAck} toolCalls={chat.pendingToolCalls} />
            )}
          </div>
        </div>

        {/* Error banner */}
        {chat.lastError && (
          <div className="px-5 py-2 bg-not-worked-bg border-t border-not-worked/30 flex items-center gap-2 text-sm text-not-worked-strong">
            <AlertCircle size={14} />
            <span className="flex-1">{chat.lastError}</span>
            <button
              onClick={chat.clearError}
              className="text-xs font-semibold hover:underline"
            >
              cerrar
            </button>
          </div>
        )}

        {/* Input */}
        <ChatInput
          onSend={chat.sendMessage}
          disabled={chat.isAwaitingResponse || chat.status !== "connected"}
          muted={muted}
          onToggleMute={() => setMuted((v) => !v)}
        />
      </div>
    </div>
  );
}

function EmptyState({ onPrompt }: { onPrompt: (text: string) => void }) {
  const suggestions = [
    "¿Cuánto gané este mes?",
    "Hoy trabajó el k1r y tuve S/ 50 en peaje",
    "¿Qué bus está rindiendo mejor?",
    "Cambiá la tarifa del k1r a S/ 270 desde hoy",
  ];
  return (
    <div className="max-w-[680px] mx-auto py-12 text-center">
      <div className="w-14 h-14 rounded-full bg-brand-50 text-brand grid place-items-center mx-auto mb-4">
        <Sparkles size={26} strokeWidth={2.2} />
      </div>
      <h2 className="text-xl font-bold text-ink mb-2">
        Preguntá lo que quieras sobre tus buses
      </h2>
      <p className="text-sm text-fg-2 mb-6">
        Registrá gastos, marcá días trabajados, consultá tus ganancias, lo que sea.
      </p>
      <div className="flex flex-wrap gap-2 justify-center">
        {suggestions.map((s) => (
          <button
            key={s}
            onClick={() => onPrompt(s)}
            className="px-3 py-1.5 rounded-pill text-xs font-medium bg-bg border border-line text-fg-2 hover:bg-surface-2 hover:border-brand transition-colors"
          >
            {s}
          </button>
        ))}
      </div>
    </div>
  );
}
