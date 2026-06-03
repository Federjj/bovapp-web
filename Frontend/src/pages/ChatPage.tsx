import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  Sparkles,
  Upload,
  Volume2,
  VolumeX,
  Wifi,
  WifiOff,
} from "lucide-react";
import { api } from "@/lib/api";
import { useChat } from "@/lib/useChat";
import { useTts } from "@/lib/useTts";
import { useStt } from "@/lib/useStt";
import { useFileDrop } from "@/lib/useFileDrop";
import ConversationList from "@/components/chat/ConversationList";
import ChatInput, { type InputAttachment } from "@/components/chat/ChatInput";
import MessageBubble from "@/components/chat/MessageBubble";
import PendingTurn from "@/components/chat/PendingTurn";

export default function ChatPage() {
  const chat = useChat();
  const queryClient = useQueryClient();
  // Voz de Sia (TTS): OFF por default para no gastar créditos de ElevenLabs.
  // Persistido en localStorage para respetar la preferencia del usuario entre
  // sesiones. Cuando está silenciada, el cliente manda `tts_enabled: false`
  // al WS y el backend NO sintetiza (no consume créditos).
  const [muted, setMuted] = useState<boolean>(() => {
    if (typeof localStorage === "undefined") return true;
    const stored = localStorage.getItem("bov_chat_muted");
    // Default true si no hay valor guardado (primera vez del usuario).
    return stored === null ? true : stored === "1";
  });
  useEffect(() => {
    if (typeof localStorage !== "undefined") {
      localStorage.setItem("bov_chat_muted", muted ? "1" : "0");
    }
  }, [muted]);
  const [inputText, setInputText] = useState("");
  // Signal incremental para forzar focus al input del chat. Lo bumpean handlers
  // como "Modificar" de la SlidePreviewCard, que también pre-llenan el texto.
  const [focusSignal, setFocusSignal] = useState(0);

  const handleRequestSlideEdit = (prompt: string) => {
    setInputText((prev) => (prev ? `${prev} ${prompt}` : prompt));
    setFocusSignal((n) => n + 1);
  };
  const scrollRef = useRef<HTMLDivElement>(null);

  const { speakBlob, stop: stopTts, isPlaying } = useTts(muted);
  const stt = useStt();

  // Tracking de qué porción del finalText acumulado del STT ya volcamos al input.
  // Esto permite que mientras el usuario habla y van llegando finales (commits del VAD),
  // se vayan agregando al input en tiempo real sin duplicar lo ya consumido.
  const consumedFinalRef = useRef("");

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

  // Auto-speak: cuando llega un Blob de audio TTS por el WS, lo reproduce
  useEffect(() => {
    if (!chat.pendingAudio) return;
    speakBlob(chat.pendingAudio);
  }, [chat.pendingAudio, speakBlob]);

  // Volcar al input cada nuevo "final" del STT (commit del VAD) sin duplicar
  useEffect(() => {
    const cur = stt.finalText;
    const consumed = consumedFinalRef.current;
    if (!cur || cur === consumed) return;
    // Calcular delta: lo nuevo respecto a lo ya consumido
    const delta = cur.startsWith(consumed) ? cur.slice(consumed.length).trim() : cur;
    consumedFinalRef.current = cur;
    if (!delta) return;
    setInputText((prev) => (prev ? `${prev} ${delta}` : delta));
  }, [stt.finalText]);

  const handleSelectConversation = async (id: number) => {
    try {
      const detail = await api.getConversation(id);
      chat.setConversation(id, detail.messages);
    } catch {
      chat.setConversation(id, []);
    }
  };

  const handleNewConversation = () => {
    stopTts();
    stt.stop();
    consumedFinalRef.current = "";
    stt.reset();
    setInputText("");
    chat.setConversation(null, []);
  };

  // Wrapper de sendMessage que corta audio y graba al enviar
  const handleSendMessage = (
    content: string,
    attachments?: InputAttachment[]
  ) => {
    stopTts();
    if (stt.status !== "idle") stt.stop();
    consumedFinalRef.current = "";
    stt.reset();
    chat.sendMessage(
      content,
      attachments?.map((a) =>
        a.kind === "factura"
          ? {
              invoice_id: a.invoice_id,
              kind: "factura" as const,
              display_name: a.name,
            }
          : { file_id: a.file_id, kind: "pdf" as const, display_name: a.name }
      ),
      { ttsEnabled: !muted },
    );
    setInputText("");
  };

  // Deep link desde el dashboard: /chat?q=<pregunta>
  // Cuando el usuario aprieta "Enviar" en la card "Preguntale al asistente"
  // del dashboard, esta página se monta con ?q=<pregunta encoded>. Auto-envía
  // la pregunta una sola vez y limpia el query param para que un refresh no
  // la re-mande.
  const [searchParams, setSearchParams] = useSearchParams();
  const initialQuestionRef = useRef<string | null>(null);
  useEffect(() => {
    const q = searchParams.get("q");
    if (!q || initialQuestionRef.current === q) return;
    // Esperamos a que el WS esté listo antes de enviar.
    if (chat.status !== "connected") return;
    initialQuestionRef.current = q;
    handleSendMessage(q.trim());
    // Limpiar query param para que no se re-envíe en refresh
    setSearchParams({}, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams, chat.status]);

  const handleStartRecording = () => {
    // Si hay audio sonando, lo cortamos así no se mete en el mic
    stopTts();
    consumedFinalRef.current = "";
    stt.reset();
    void stt.start();
  };

  const handleStopRecording = () => {
    stt.stop();
  };

  // Drag & drop a TODA la columna del chat: el archivo soltado se pasa al
  // ChatInput, que muestra el modal "¿Cómo lo adjuntamos?" (factura/documento).
  const [droppedFile, setDroppedFile] = useState<File | null>(null);
  const { over: dragOver, handlers: dropHandlers } = useFileDrop(setDroppedFile);

  return (
    <div className="flex-1 flex overflow-hidden">
      <ConversationList
        activeId={chat.conversationId}
        onSelect={handleSelectConversation}
        onNew={handleNewConversation}
      />

      <div
        className="flex-1 flex flex-col overflow-hidden relative"
        {...dropHandlers}
      >
        {dragOver && (
          <div className="absolute inset-2 z-30 rounded-[16px] border-2 border-dashed border-brand bg-brand-50/90 flex flex-col items-center justify-center pointer-events-none">
            <Upload size={36} className="text-brand mb-2" />
            <span className="text-base font-bold text-brand">
              Soltá el archivo para adjuntarlo
            </span>
            <span className="text-sm text-fg-3 mt-1">
              Te voy a preguntar si es factura o documento
            </span>
          </div>
        )}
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

          <div className="flex items-center gap-3 text-[11px]">
            {/* Mute / unmute TTS — afecta también si el backend gasta créditos
                de ElevenLabs (cuando está muteado mandamos tts_enabled=false). */}
            <button
              onClick={() => setMuted((v) => !v)}
              className={`inline-flex items-center gap-1 rounded-pill px-2 py-0.5 transition-colors ${
                muted
                  ? "text-fg-3 hover:text-fg-2"
                  : isPlaying
                    ? "text-brand bg-brand-50"
                    : "text-worked-strong"
              }`}
              title={
                muted
                  ? "Activar voz de Sia (consume créditos ElevenLabs por mensaje)"
                  : "Silenciar voz de Sia"
              }
              aria-pressed={!muted}
            >
              {muted ? <VolumeX size={13} /> : <Volume2 size={13} />}
              <span className="hidden sm:inline">
                {muted ? "voz off" : isPlaying ? "hablando…" : "voz on"}
              </span>
            </button>

            <div className="w-px h-4 bg-line self-center" />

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
            <EmptyState onPrompt={(p) => handleSendMessage(p, [])} />
          )}

          <div className="max-w-[900px] mx-auto flex flex-col gap-4">
            {chat.messages.map((m) => (
              <MessageBubble
                key={m.id}
                message={m}
                onRequestSlideEdit={handleRequestSlideEdit}
                onSendMessage={(text) => handleSendMessage(text, [])}
              />
            ))}
            {chat.isAwaitingResponse && (
              <PendingTurn ack={chat.pendingAck} toolCalls={chat.pendingToolCalls} />
            )}
          </div>
        </div>

        {/* Error banner — chat o STT */}
        {(chat.lastError || stt.lastError) && (
          <div className="px-5 py-2 bg-not-worked-bg border-t border-not-worked/30 flex items-center gap-2 text-sm text-not-worked-strong">
            <AlertCircle size={14} />
            <span className="flex-1">{chat.lastError || stt.lastError}</span>
            <button
              onClick={() => {
                chat.clearError();
                stt.reset();
              }}
              className="text-xs font-semibold hover:underline"
            >
              cerrar
            </button>
          </div>
        )}

        {/* Input */}
        <ChatInput
          value={inputText}
          onChange={setInputText}
          onSend={handleSendMessage}
          disabled={chat.isAwaitingResponse || chat.status !== "connected"}
          recordingStatus={stt.status}
          partialText={stt.partialText}
          onStartRecording={handleStartRecording}
          onStopRecording={handleStopRecording}
          focusSignal={focusSignal}
          externalDroppedFile={droppedFile}
          onDroppedFileHandled={() => setDroppedFile(null)}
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
