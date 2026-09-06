import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import {
  AlertCircle,
  BarChart3,
  Calendar as CalendarIcon,
  MessagesSquare,
  PiggyBank,
  Receipt,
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
import { useIsMobile } from "@/lib/useMediaQuery";
import ConversationList from "@/components/chat/ConversationList";
import ChatInput, { type InputAttachment } from "@/components/chat/ChatInput";
import MessageBubble from "@/components/chat/MessageBubble";
import PendingTurn from "@/components/chat/PendingTurn";
import Tooltip from "@/components/Tooltip";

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

  // Auto-scroll al final cuando llegan mensajes nuevos.
  // IMPORTANTE: skip cuando la lista está vacía. En empty state mostramos
  // "Hola, soy Sia" + suggestion cards y el contenido total puede ser
  // más alto que el viewport en mobile. Si scrolleamos al bottom, el
  // saludo queda oculto y solo se ven las suggestions del final, lo que
  // confunde al usuario al entrar al chat.
  useEffect(() => {
    if (chat.messages.length === 0) return;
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

  const isMobile = useIsMobile();
  const [convDrawerOpen, setConvDrawerOpen] = useState(false);

  // En mobile cerramos el drawer cuando el usuario selecciona/crea una
  // conversación así ve enseguida el chat. En desktop no aplica.
  const handleSelectConversationMobile = (id: number) => {
    handleSelectConversation(id);
    if (isMobile) setConvDrawerOpen(false);
  };
  const handleNewConversationMobile = () => {
    handleNewConversation();
    if (isMobile) setConvDrawerOpen(false);
  };

  return (
    <div className="flex-1 flex overflow-hidden relative">
      {/* Desktop: ConversationList embebida como antes.
          Mobile: oculta + drawer overlay que se abre con el botón "Chats"
          flotante del chat. */}
      <div className="hidden md:flex">
        <ConversationList
          activeId={chat.conversationId}
          onSelect={handleSelectConversation}
          onNew={handleNewConversation}
        />
      </div>

      {/* Mobile drawer + backdrop */}
      <AnimatePresence>
        {isMobile && convDrawerOpen && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.18 }}
            onClick={() => setConvDrawerOpen(false)}
            className="md:hidden fixed inset-0 z-40 bg-ink/40 backdrop-blur-sm"
            aria-hidden
          />
        )}
      </AnimatePresence>
      <AnimatePresence>
        {isMobile && convDrawerOpen && (
          <motion.div
            key="conv-drawer"
            initial={{ x: -280 }}
            animate={{ x: 0 }}
            exit={{ x: -280 }}
            transition={{ duration: 0.24, ease: [0.2, 0.8, 0.2, 1] }}
            className="md:hidden fixed inset-y-0 left-0 z-50 max-w-[85vw] bg-surface flex"
          >
            <ConversationList
              activeId={chat.conversationId}
              onSelect={handleSelectConversationMobile}
              onNew={handleNewConversationMobile}
            />
          </motion.div>
        )}
      </AnimatePresence>

      <div
        className="flex-1 flex flex-col overflow-hidden relative"
        {...dropHandlers}
      >
        <AnimatePresence>
          {dragOver && (
            <motion.div
              initial={{ opacity: 0, scale: 0.98 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.18 }}
              className="absolute inset-3 z-30 rounded-[18px] border-2 border-dashed border-brand bg-brand-50/90 backdrop-blur-sm flex flex-col items-center justify-center pointer-events-none"
            >
              <div className="w-14 h-14 rounded-full bg-brand text-white grid place-items-center mb-3 shadow-glow-brand animate-brand-pulse">
                <Upload size={22} strokeWidth={2.4} />
              </div>
              <span className="text-base font-bold text-brand">
                Suelta el archivo para adjuntarlo
              </span>
              <span className="text-sm text-fg-3 mt-1">
                Te voy a preguntar si es factura o documento
              </span>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Botón "Chats" — SOLO mobile. Abre el drawer con la
            ConversationList. Misma estética que los chips de top-right
            (bg-bg-deep/70 backdrop, pill, h-7) para mantener coherencia. */}
        <button
          type="button"
          onClick={() => setConvDrawerOpen(true)}
          aria-label="Abrir lista de conversaciones"
          className="md:hidden absolute top-3 left-3 z-20 pressable inline-flex items-center gap-1.5 rounded-pill px-2.5 h-7 text-[11px] font-semibold bg-bg-deep/70 text-fg-2 backdrop-blur-sm hover:text-fg-1 hover:bg-bg-deep transition-colors"
        >
          <MessagesSquare size={12} strokeWidth={2.4} />
          Chats
        </button>

        {/* Status chips FLOTANTES top-right — sin header chrome.
            Gemini-style: el chat va edge-to-edge, los indicadores de voz +
            conexión son chips minimal con bg-bg-deep/60 (mismo lenguaje del
            sidebar y del rest del rediseño). Float over el messages area
            con z-20 — quedan arriba del top fade y de los mensajes. */}
        <div className="absolute top-3 right-3 sm:right-5 z-20 flex items-center gap-2 text-[11px]">
          <Tooltip
            label={
              muted
                ? "Activar voz de Sia (consume créditos por mensaje)"
                : "Silenciar voz de Sia"
            }
            side="bottom"
          >
            <button
              onClick={() => setMuted((v) => !v)}
              className={`pressable inline-flex items-center gap-1.5 rounded-pill px-2.5 h-7 font-semibold transition-all backdrop-blur-sm ${
                muted
                  ? "bg-bg-deep/70 text-fg-3 hover:text-fg-1 hover:bg-bg-deep"
                  : isPlaying
                    ? "bg-brand-50/90 text-brand shadow-glow-soft"
                    : "bg-worked-bg/70 text-worked-strong"
              }`}
              aria-pressed={!muted}
            >
              {muted ? <VolumeX size={12} /> : <Volume2 size={12} />}
              <span className="hidden sm:inline">
                {muted ? "voz off" : isPlaying ? "hablando…" : "voz on"}
              </span>
            </button>
          </Tooltip>

          <Tooltip
            label={
              chat.status === "connected"
                ? "Sia está conectada"
                : chat.status === "connecting"
                  ? "Conectando con Sia…"
                  : "Sin conexión con el servidor"
            }
            side="bottom"
          >
            <span
              className={`inline-flex items-center gap-1.5 rounded-pill px-2.5 h-7 font-semibold backdrop-blur-sm ${
                chat.status === "connected"
                  ? "bg-worked-bg/70 text-worked-strong"
                  : "bg-bg-deep/70 text-fg-3"
              }`}
            >
              {chat.status === "connected" ? (
                <>
                  <Wifi size={12} />
                  <span className="hidden sm:inline">conectado</span>
                </>
              ) : (
                <>
                  <WifiOff size={12} />
                  <span className="hidden sm:inline">
                    {chat.status === "connecting" ? "conectando…" : "sin conexión"}
                  </span>
                </>
              )}
            </span>
          </Tooltip>
        </div>

        {/* MENSAJES — ambient-mesh-sia + dual fade arriba/abajo (Gemini-style). */}
        <div className="flex-1 relative overflow-hidden">
          {/* Fade arriba — mensajes que tocan el top se desvanecen suaves */}
          <div
            className="absolute top-0 left-0 right-0 h-8 z-10 pointer-events-none"
            style={{
              background:
                "linear-gradient(to bottom, var(--surface) 0%, transparent 100%)",
            }}
            aria-hidden
          />
          {/* Fade abajo — mensajes que se acercan al input se desvanecen */}
          <div
            className="absolute bottom-0 left-0 right-0 h-10 z-10 pointer-events-none"
            style={{
              background:
                "linear-gradient(to top, var(--surface) 0%, transparent 100%)",
            }}
            aria-hidden
          />

          <div
            ref={scrollRef}
            className="absolute inset-0 overflow-auto ambient-mesh-sia"
            style={{ scrollBehavior: "smooth" }}
          >
            {/* AnimatePresence + mode="wait" → al mandar el primer mensaje
                la empty state hace exit (fade + slide-up) ANTES de que
                aparezcan los mensajes. Transición fluida tipo Gemini. */}
            <AnimatePresence mode="wait" initial={false}>
              {chat.messages.length === 0 && !chat.isAwaitingResponse ? (
                <motion.div
                  key="empty"
                  exit={{ opacity: 0, y: -16 }}
                  transition={{ duration: 0.32, ease: [0.4, 0, 1, 1] }}
                  // min-h-full + flex centering → empty state vertical-center
                  // como en Gemini (no pegado arriba).
                  className="min-h-full flex items-center justify-center px-4 sm:px-6 py-6"
                >
                  <EmptyState onPrompt={(p) => handleSendMessage(p, [])} />
                </motion.div>
              ) : (
                <motion.div
                  key="messages"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  transition={{ duration: 0.3, delay: 0.05 }}
                  className="max-w-[760px] mx-auto flex flex-col gap-6 px-4 sm:px-6 py-12 sm:py-6"
                >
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
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </div>

        {/* Error banner — chat o STT */}
        <AnimatePresence>
          {(chat.lastError || stt.lastError) && (
            <motion.div
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: 8 }}
              transition={{ duration: 0.2 }}
              className="px-5 py-2.5 bg-not-worked-bg/80 backdrop-blur-sm border-t border-not-worked/30 flex items-center gap-2 text-sm text-not-worked-strong"
            >
              <AlertCircle size={14} className="shrink-0" />
              <span className="flex-1">{chat.lastError || stt.lastError}</span>
              <button
                onClick={() => {
                  chat.clearError();
                  stt.reset();
                }}
                className="text-xs font-semibold hover:underline pressable"
              >
                cerrar
              </button>
            </motion.div>
          )}
        </AnimatePresence>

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

/** Hero state cuando no hay mensajes. Gemini-style: nombre con gradient brand
 *  + suggestion cards categorizadas (no chips). Cada card tiene icon + categoría
 *  + ejemplo de pregunta. */
function EmptyState({ onPrompt }: { onPrompt: (text: string) => void }) {
  const SUGGESTIONS = [
    {
      icon: <BarChart3 size={16} />,
      category: "Análisis",
      prompt: "¿Cuánto gané este mes y qué bus está rindiendo mejor?",
    },
    {
      icon: <CalendarIcon size={16} />,
      category: "Registrar día",
      prompt: "Hoy trabajó el k1r y tuve S/ 50 en peaje",
    },
    {
      icon: <Receipt size={16} />,
      category: "Tarifa",
      prompt: "Cambia la tarifa del k1r a S/ 270 desde hoy",
    },
    {
      icon: <PiggyBank size={16} />,
      category: "Caja chica",
      prompt: "¿Cuánto debería tener guardado para aguantar 3 meses?",
    },
  ];
  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4, ease: [0.2, 0.8, 0.2, 1] }}
      className="max-w-[720px] mx-auto pt-20 pb-6 px-4"
    >
      {/* Greeting minimal — sin orb arriba, tipografía limpia tipo Apple/Gemini.
          font-medium + tracking-tight + solid fg-1 (NO gradient AI-marketing).
          La presencia brand viene de las suggestion cards abajo. */}
      <motion.h1
        initial={{ opacity: 0, y: 6 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.4, delay: 0.08 }}
        className="text-center text-[36px] sm:text-[42px] font-medium leading-[1.1] tracking-tight text-fg-1 mb-3"
      >
        Hola, <span className="text-fg-3">soy Sia</span>
      </motion.h1>
      <motion.p
        initial={{ opacity: 0, y: 6 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.4, delay: 0.14 }}
        className="text-center text-[14.5px] text-fg-3 mb-10 max-w-[460px] mx-auto leading-snug"
      >
        Pregúntame sobre tus buses, registra gastos o pídeme un análisis. Lo que necesites.
      </motion.p>

      {/* Suggestion cards en grid 2x2 — cada una con categoría + prompt */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {SUGGESTIONS.map((s, i) => (
          <motion.button
            key={s.category}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.32, delay: 0.22 + i * 0.05 }}
            onClick={() => onPrompt(s.prompt)}
            className="group pressable text-left p-4 rounded-[14px] bg-surface/80 backdrop-blur-sm border border-line hover:border-brand/40 hover:bg-surface transition-all duration-200 hover:shadow-glow-soft"
          >
            <div className="flex items-center gap-2 mb-2">
              <div className="w-8 h-8 rounded-md bg-brand-50 border border-brand/10 text-brand grid place-items-center group-hover:bg-brand group-hover:text-white transition-colors">
                {s.icon}
              </div>
              <span className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em]">
                {s.category}
              </span>
            </div>
            <div className="text-[13.5px] text-fg-1 font-medium leading-snug">
              {s.prompt}
            </div>
          </motion.button>
        ))}
      </div>
    </motion.div>
  );
}
