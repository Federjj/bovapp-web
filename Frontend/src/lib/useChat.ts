/**
 * Hook que maneja la conexión WebSocket con `/api/chat/ws`, el estado de los
 * mensajes de un chat y la reconexión automática.
 *
 * El WebSocket envía dos tipos de frames:
 * - **Texto (JSON):** mensajes del protocolo (ack, assistant_ack, tool_call,
 *   assistant_message, error).
 * - **Binario (Blob):** audio MP3 del TTS de Sia, inmediatamente después de
 *   cada assistant_message. Se expone como `pendingAudio`.
 *
 * Diseñado para una sola conversación a la vez. Cuando cambiás `conversationId`,
 * volvés a llamar `loadHistory(id)` desde el caller (que usa TanStack Query para
 * cachear).
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { triggerUnauthorized } from "./authState";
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
  /** Audio MP3 recibido del TTS vía WS binario. Se limpia automáticamente al recibir el siguiente. */
  pendingAudio: Blob | null;
  sendMessage: (
    content: string,
    attachments?: ChatAttachment[],
    options?: { ttsEnabled?: boolean },
  ) => void;
  setConversation: (id: number | null, messages?: ChatMessage[]) => void;
  clearError: () => void;
}

/** Adjunto que el usuario manda con un mensaje.
 *  - Documento (PDF/DOCX/…): viaja con `file_id` (upload temporal).
 *  - Factura: viaja con `invoice_id` (ya subida a /api/invoices) + kind="factura". */
export interface ChatAttachment {
  file_id?: string;
  invoice_id?: number;
  kind?: "pdf" | "factura";
  /** Solo UI: nombre original para mostrar en el bubble del usuario. No se manda al server. */
  display_name?: string;
}

export function useChat(): UseChatReturn {
  const [status, setStatus] = useState<ChatStatus>("connecting");
  const [conversationId, setConversationId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [pendingAck, setPendingAck] = useState<string | null>(null);
  const [pendingToolCalls, setPendingToolCalls] = useState<ToolCallSummary[]>([]);
  const [isAwaitingResponse, setIsAwaiting] = useState(false);
  const [lastError, setLastError] = useState<string | null>(null);
  const [pendingAudio, setPendingAudio] = useState<Blob | null>(null);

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
        // Insertar mensaje del assistant en la lista y limpiar pending state.
        // CRÍTICO: usamos un functional update de `pendingToolCalls` para leer
        // el state actual (no la ref, que puede estar stale si llegaron muchos
        // frames `tool_call` muy rápido y React no rerenderó entre cada uno).
        // El último frame `generate_slide_preview` era el que se perdía con la
        // ref desactualizada → la SlidePreviewCard no aparecía hasta recargar.
        setPendingToolCalls((current) => {
          const snapshot = current;
          setMessages((prev) => [
            ...prev,
            {
              id: msg.message_id,
              conversation_id: conversationIdRef.current ?? 0,
              role: "assistant",
              content: msg.content,
              tool_calls: snapshot.length ? snapshot : null,
              tool_call_id: null,
              name: null,
              model: null,
              tokens_prompt: null,
              tokens_completion: null,
              created_at: new Date().toISOString(),
            },
          ]);
          return [];
        });
        setPendingAck(null);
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

  const connect = useCallback(() => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) return;
    setStatus("connecting");
    const ws = new WebSocket(WS_URL());
    wsRef.current = ws;

    ws.onopen = () => {
      setStatus("connected");
    };
    ws.onmessage = (event) => {
      // Los frames binarios (Blob) son audio TTS
      if (event.data instanceof Blob) {
        setPendingAudio(event.data);
        return;
      }
      // Los frames de texto son JSON del protocolo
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
    ws.onclose = (event) => {
      setStatus("disconnected");
      wsRef.current = null;
      // 1008 (Policy Violation) = backend rechazó por falta de auth. NO reconectar
      // en loop — disparar el flow de unauthorized para que el AuthProvider
      // limpie la sesión local y ProtectedRoute redirija a /login.
      if (event.code === 1008) {
        triggerUnauthorized();
        return;
      }
      // Reconectar para todo lo demás (cierre normal, problema de red, etc.)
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
    (
      content: string,
      attachments?: ChatAttachment[],
      options?: { ttsEnabled?: boolean },
    ) => {
      const trimmed = content.trim();
      if (!trimmed) return;
      const ws = wsRef.current;
      if (!ws || ws.readyState !== WebSocket.OPEN) {
        setLastError("Sin conexión. Reintenta en un segundo.");
        return;
      }

      // Agregar mensaje del usuario optimísticamente.
      // Si hay adjuntos, los guardamos en el campo `tool_calls` con un marker
      // especial. No es lo más limpio pero evita agregar otra columna al modelo
      // y solo se usa para UI local (no se persiste así en BD).
      const optimisticAttachments = (attachments ?? []).map((a) => ({
        name: "__attachment__",
        args:
          a.invoice_id != null
            ? {
                invoice_id: a.invoice_id,
                kind: "factura",
                display_name: a.display_name,
              }
            : { file_id: a.file_id, kind: a.kind ?? "pdf", display_name: a.display_name },
        result: {},
      }));
      const optimisticUserMsg: ChatMessage = {
        id: -Date.now(),
        conversation_id: conversationIdRef.current ?? 0,
        role: "user",
        content: trimmed,
        tool_calls: optimisticAttachments.length > 0 ? optimisticAttachments : null,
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

      const payload: Record<string, unknown> = {
        type: "user_message",
        conversation_id: conversationIdRef.current,
        content: trimmed,
      };
      if (attachments && attachments.length > 0) {
        payload.attachments = attachments.map((a) =>
          a.invoice_id != null
            ? { invoice_id: a.invoice_id, kind: "factura" }
            : { file_id: a.file_id, kind: a.kind ?? "pdf" }
        );
      }
      // Solo pedimos TTS si el usuario tiene la voz activada — así el backend
      // no quema créditos de ElevenLabs sintetizando audio que nadie va a oír.
      if (options?.ttsEnabled) {
        payload.tts_enabled = true;
      }
      ws.send(JSON.stringify(payload));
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
      setPendingAudio(null);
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
    pendingAudio,
    sendMessage,
    setConversation,
    clearError,
  };
}
