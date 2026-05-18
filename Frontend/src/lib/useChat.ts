/**
 * Hook que maneja la conexión WebSocket con `/api/chat/ws`, el estado de los
 * mensajes de un chat y la reconexión automática.
 *
 * Diseñado para una sola conversación a la vez. Cuando cambiás `conversationId`,
 * volvés a llamar `loadHistory(id)` desde el caller (que usa TanStack Query para
 * cachear).
 */
import { useCallback, useEffect, useRef, useState } from "react";
import type { ChatMessage, ServerWsMessage, ToolCallSummary } from "./types";

const WS_URL = () => {
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}/api/chat/ws`;
};

const RECONNECT_DELAY_MS = 1500;

export type ChatStatus = "connecting" | "connected" | "disconnected" | "error";

export interface UseChatReturn {
  status: ChatStatus;
  conversationId: number | null;
  messages: ChatMessage[];
  /** Acknowledgment del turno actual (en curso). Se limpia al llegar la respuesta final. */
  pendingAck: string | null;
  /** Tool calls del turno actual (en curso). Se limpian al llegar la respuesta final. */
  pendingToolCalls: ToolCallSummary[];
  /** True mientras hay un turno en progreso (entre user_message y assistant_message). */
  isAwaitingResponse: boolean;
  /** Error del último turno (limpiable). */
  lastError: string | null;
  sendMessage: (content: string) => void;
  setConversation: (id: number | null, messages?: ChatMessage[]) => void;
  clearError: () => void;
}

export function useChat(): UseChatReturn {
  const [status, setStatus] = useState<ChatStatus>("connecting");
  const [conversationId, setConversationId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [pendingAck, setPendingAck] = useState<string | null>(null);
  const [pendingToolCalls, setPendingToolCalls] = useState<ToolCallSummary[]>([]);
  const [isAwaitingResponse, setIsAwaiting] = useState(false);
  const [lastError, setLastError] = useState<string | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<number | null>(null);
  // Tracking el conversationId actual en una ref para no cerrar sobre el state viejo
  const conversationIdRef = useRef<number | null>(null);
  conversationIdRef.current = conversationId;

  const handleServerMessage = useCallback((msg: ServerWsMessage) => {
    switch (msg.type) {
      case "ack": {
        // Se asignó (o re-confirmó) el conversation_id
        setConversationId(msg.conversation_id);
        break;
      }
      case "assistant_ack": {
        setPendingAck(msg.content);
        break;
      }
      case "tool_call": {
        setPendingToolCalls((prev) => [
          ...prev,
          { name: msg.name, args: msg.args, result: msg.result },
        ]);
        break;
      }
      case "assistant_message": {
        // Insertar mensaje del assistant en la lista y limpiar pending state
        setMessages((prev) => [
          ...prev,
          {
            id: msg.message_id,
            conversation_id: conversationIdRef.current ?? 0,
            role: "assistant",
            content: msg.content,
            tool_calls: pendingToolCallsRef.current.length
              ? pendingToolCallsRef.current
              : null,
            tool_call_id: null,
            name: null,
            model: null,
            tokens_prompt: null,
            tokens_completion: null,
            created_at: new Date().toISOString(),
          },
        ]);
        setPendingAck(null);
        setPendingToolCalls([]);
        setIsAwaiting(false);
        break;
      }
      case "error": {
        setLastError(msg.message);
        setIsAwaiting(false);
        setPendingAck(null);
        break;
      }
    }
  }, []);

  // Necesito una ref de pendingToolCalls para usar dentro de handleServerMessage
  // sin cerrar sobre el state viejo
  const pendingToolCallsRef = useRef<ToolCallSummary[]>([]);
  pendingToolCallsRef.current = pendingToolCalls;

  const connect = useCallback(() => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) return;
    setStatus("connecting");
    const ws = new WebSocket(WS_URL());
    wsRef.current = ws;

    ws.onopen = () => {
      setStatus("connected");
    };
    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data) as ServerWsMessage;
        handleServerMessage(data);
      } catch (e) {
        console.error("WS parse error", e);
      }
    };
    ws.onerror = () => {
      setStatus("error");
    };
    ws.onclose = () => {
      setStatus("disconnected");
      wsRef.current = null;
      // Reconectar
      if (reconnectTimerRef.current) window.clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = window.setTimeout(() => {
        connect();
      }, RECONNECT_DELAY_MS);
    };
  }, [handleServerMessage]);

  useEffect(() => {
    connect();
    return () => {
      if (reconnectTimerRef.current) window.clearTimeout(reconnectTimerRef.current);
      const ws = wsRef.current;
      wsRef.current = null;
      if (ws) {
        ws.onclose = null; // evitar reconectar al desmontar
        ws.close();
      }
    };
  }, [connect]);

  const sendMessage = useCallback(
    (content: string) => {
      const trimmed = content.trim();
      if (!trimmed) return;
      const ws = wsRef.current;
      if (!ws || ws.readyState !== WebSocket.OPEN) {
        setLastError("Sin conexión. Reintentá en un segundo.");
        return;
      }

      // Agregar mensaje del usuario optimísticamente
      const optimisticUserMsg: ChatMessage = {
        id: -Date.now(), // id temporal negativo para no chocar con reales
        conversation_id: conversationIdRef.current ?? 0,
        role: "user",
        content: trimmed,
        tool_calls: null,
        tool_call_id: null,
        name: null,
        model: null,
        tokens_prompt: null,
        tokens_completion: null,
        created_at: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, optimisticUserMsg]);
      setPendingAck(null);
      setPendingToolCalls([]);
      setIsAwaiting(true);
      setLastError(null);

      ws.send(
        JSON.stringify({
          type: "user_message",
          conversation_id: conversationIdRef.current,
          content: trimmed,
        })
      );
    },
    []
  );

  const setConversation = useCallback(
    (id: number | null, initialMessages?: ChatMessage[]) => {
      setConversationId(id);
      setMessages(initialMessages ?? []);
      setPendingAck(null);
      setPendingToolCalls([]);
      setIsAwaiting(false);
      setLastError(null);
    },
    []
  );

  const clearError = useCallback(() => setLastError(null), []);

  return {
    status,
    conversationId,
    messages,
    pendingAck,
    pendingToolCalls,
    isAwaitingResponse,
    lastError,
    sendMessage,
    setConversation,
    clearError,
  };
}
