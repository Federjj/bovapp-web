/** SiaFab (Fase 13.6).
 *
 * Floating Action Button para Sia, presente en TODAS las páginas excepto
 * `/chat` (donde el user ya está en chat completo, FAB sería redundante).
 *
 * Comportamiento:
 *  - Botón circular bottom-right con halo brand-pulse.
 *  - Click → abre un panel compacto in-place que CRECE desde el origen del FAB
 *    (transform-origin bottom-right + scale anim).
 *  - El panel reusa MessageBubble + PendingTurn del chat completo.
 *  - Input simplificado: solo texto + send (sin STT/upload). Para esos
 *    features hay un botón "pantalla completa" que navega a /chat.
 *
 * Decisión clave: `everOpened` flag + visibility-based hide (no unmount):
 *  - Antes del primer open: nada montado (cero overhead WS).
 *  - Después del primer open: el panel queda mounted siempre, sólo cambia
 *    su opacity/scale/pointer-events. Eso preserva la conversación entre
 *    close → reopen, lo cual es UX crítico para un quick-chat widget.
 */
import { forwardRef, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import {
  ExternalLink,
  Loader2,
  Minus,
  SendHorizontal,
  Sparkles,
} from "lucide-react";
import { useChat } from "@/lib/useChat";
import MessageBubble from "@/components/chat/MessageBubble";
import PendingTurn from "@/components/chat/PendingTurn";
import Tooltip from "@/components/Tooltip";

export default function SiaFab() {
  const location = useLocation();
  const [open, setOpen] = useState(false);
  const [everOpened, setEverOpened] = useState(false);

  // No mostrar el FAB en /chat — el user ya está en chat completo.
  // También ocultar en /login (no auth aún).
  const hideOnRoute =
    location.pathname.startsWith("/chat") || location.pathname.startsWith("/login");
  if (hideOnRoute) return null;

  const handleOpen = () => {
    setOpen(true);
    setEverOpened(true);
  };

  return (
    <>
      {/* FAB button — sólo visible cuando el panel está cerrado.
          AnimatePresence: el botón hace fade-out cuando el panel se abre,
          y vuelve con scale al cerrarse. */}
      <AnimatePresence>
        {!open && (
          <motion.div
            key="sia-fab-btn"
            initial={{ scale: 0.5, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            exit={{ scale: 0.6, opacity: 0 }}
            transition={{ duration: 0.28, ease: [0.2, 0.8, 0.2, 1] }}
            className="fixed bottom-6 right-6 z-40"
          >
            <Tooltip label="Preguntale a Sia" side="left">
              <motion.button
                whileHover={{ scale: 1.06 }}
                whileTap={{ scale: 0.94 }}
                onClick={handleOpen}
                className="relative w-14 h-14 rounded-full bg-brand text-white grid place-items-center shadow-glow-brand hover:shadow-glow-soft transition-shadow"
                aria-label="Abrir Sia"
              >
                {/* Halo pulse animado — sugiere "AI presence" */}
                <span
                  className="absolute inset-0 rounded-full border-2 border-brand/50 animate-brand-pulse pointer-events-none"
                  aria-hidden
                />
                <Sparkles size={22} strokeWidth={2.3} />
              </motion.button>
            </Tooltip>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Compact panel — sólo se monta después del primer open. Su visibilidad
          después se controla via opacity+scale+pointer-events (no unmount),
          así la conversación persiste entre close/reopen en la misma sesión. */}
      {everOpened && <CompactSiaPanel open={open} onClose={() => setOpen(false)} />}
    </>
  );
}

/* ============================================================
 * Compact panel — el "mini chat" anclado al FAB
 * ============================================================ */

function CompactSiaPanel({ open, onClose }: { open: boolean; onClose: () => void }) {
  const chat = useChat();
  const navigate = useNavigate();
  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const [text, setText] = useState("");

  // Auto-scroll al final cuando llegan mensajes nuevos.
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [chat.messages, chat.pendingAck, chat.pendingToolCalls]);

  // Focus al input cuando se abre el panel.
  useEffect(() => {
    if (open) {
      const t = setTimeout(() => inputRef.current?.focus(), 280);
      return () => clearTimeout(t);
    }
  }, [open]);

  // Auto-resize del textarea (max 4 lines).
  useEffect(() => {
    const ta = inputRef.current;
    if (!ta) return;
    ta.style.height = "auto";
    ta.style.height = Math.min(ta.scrollHeight, 112) + "px";
  }, [text]);

  const canSend =
    text.trim().length > 0 && !chat.isAwaitingResponse && chat.status === "connected";

  const handleSend = () => {
    if (!canSend) return;
    chat.sendMessage(text.trim(), [], { ttsEnabled: false });
    setText("");
  };

  const handleKey = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
    if (e.key === "Escape") {
      e.preventDefault();
      onClose();
    }
  };

  const goFullChat = () => {
    onClose();
    navigate("/chat");
  };

  return (
    <motion.div
      // Animado por prop (no AnimatePresence) → el div queda mounted siempre
      // después del primer open, preservando state del chat.
      animate={{
        opacity: open ? 1 : 0,
        scale: open ? 1 : 0.86,
        y: open ? 0 : 24,
      }}
      transition={{ duration: 0.28, ease: [0.2, 0.8, 0.2, 1] }}
      style={{
        transformOrigin: "bottom right",
        pointerEvents: open ? "auto" : "none",
      }}
      className="fixed bottom-6 right-6 z-50 w-[400px] max-w-[calc(100vw-2rem)] h-[620px] max-h-[calc(100vh-3rem)] bg-surface border border-line/60 rounded-[20px] shadow-3 flex flex-col overflow-hidden"
      role="dialog"
      aria-label="Chat con Sia"
      aria-hidden={!open}
    >
      <PanelHeader
        isPending={chat.isAwaitingResponse}
        onMinimize={onClose}
        onExpand={goFullChat}
      />

      {/* Messages area con ambient mesh sutil */}
      <div
        ref={scrollRef}
        className="flex-1 overflow-auto px-4 py-4 ambient-mesh-sia"
        style={{ scrollBehavior: "smooth" }}
      >
        {chat.messages.length === 0 && !chat.isAwaitingResponse ? (
          <CompactEmptyState onPrompt={(p) => chat.sendMessage(p, [], { ttsEnabled: false })} />
        ) : (
          <div className="flex flex-col gap-5">
            {chat.messages.map((m) => (
              <MessageBubble key={m.id} message={m} />
            ))}
            {chat.isAwaitingResponse && (
              <PendingTurn ack={chat.pendingAck} toolCalls={chat.pendingToolCalls} />
            )}
          </div>
        )}
      </div>

      {/* Error banner */}
      <AnimatePresence>
        {chat.lastError && (
          <motion.div
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 6 }}
            transition={{ duration: 0.18 }}
            className="px-3 py-1.5 bg-not-worked-bg/80 border-t border-not-worked/30 text-[11.5px] text-not-worked-strong flex items-center justify-between gap-2"
          >
            <span className="truncate">{chat.lastError}</span>
            <button
              onClick={() => chat.clearError()}
              className="font-semibold hover:underline shrink-0 pressable"
            >
              cerrar
            </button>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Input simplificado: solo texto + send. Para STT/upload → pantalla completa. */}
      <MiniInput
        ref={inputRef}
        text={text}
        setText={setText}
        onSend={handleSend}
        onKeyDown={handleKey}
        canSend={canSend}
        isAwaiting={chat.isAwaitingResponse}
        connected={chat.status === "connected"}
      />
    </motion.div>
  );
}

/* ============================================================
 * Panel header — orb Sia + acciones (full chat / minimize)
 * ============================================================ */

function PanelHeader({
  isPending,
  onMinimize,
  onExpand,
}: {
  isPending: boolean;
  onMinimize: () => void;
  onExpand: () => void;
}) {
  return (
    <header className="flex items-center justify-between px-4 py-3 border-b border-line/40 bg-surface/80 backdrop-blur-md shrink-0">
      <div className="flex items-center gap-2.5 min-w-0">
        <div className="relative w-8 h-8 rounded-full bg-brand-50 border border-brand/15 grid place-items-center shrink-0">
          <Sparkles size={14} className="text-brand" strokeWidth={2.3} />
          {isPending && (
            <span
              className="absolute inset-0 rounded-full border-2 border-brand/40 animate-brand-pulse pointer-events-none"
              aria-hidden
            />
          )}
        </div>
        <div className="min-w-0">
          <div className="font-bold text-ink text-[13px] leading-tight">Sia</div>
          <div className="text-[10.5px] text-fg-3 mt-0.5">
            {isPending ? "pensando…" : "asistente de BovApp"}
          </div>
        </div>
      </div>

      <div className="flex items-center gap-1 shrink-0">
        <Tooltip label="Pantalla completa" side="bottom">
          <button
            onClick={onExpand}
            className="pressable w-8 h-8 grid place-items-center rounded-md text-fg-3 hover:text-brand hover:bg-bg-deep transition-colors"
            aria-label="Abrir chat completo"
          >
            <ExternalLink size={14} strokeWidth={2.2} />
          </button>
        </Tooltip>
        <Tooltip label="Minimizar" side="bottom">
          <button
            onClick={onMinimize}
            className="pressable w-8 h-8 grid place-items-center rounded-md text-fg-3 hover:text-fg-1 hover:bg-bg-deep transition-colors"
            aria-label="Minimizar"
          >
            <Minus size={15} strokeWidth={2.3} />
          </button>
        </Tooltip>
      </div>
    </header>
  );
}

/* ============================================================
 * Compact empty state — mini-hero + quick prompts
 * ============================================================ */

function CompactEmptyState({ onPrompt }: { onPrompt: (text: string) => void }) {
  const QUICK = [
    "¿Cuánto gané este mes?",
    "¿Qué bus rinde mejor?",
    "Tarifa actual del k1r",
  ];
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.32 }}
      className="flex flex-col items-center text-center py-6 px-3"
    >
      <div className="relative w-12 h-12 mb-3">
        <span
          className="absolute inset-0 rounded-full animate-brand-pulse"
          style={{
            background:
              "radial-gradient(circle, rgb(20 82 94 / 0.25) 0%, transparent 70%)",
          }}
          aria-hidden
        />
        <div className="relative w-full h-full rounded-full bg-brand text-white grid place-items-center shadow-glow-brand">
          <Sparkles size={20} strokeWidth={2.3} />
        </div>
      </div>
      <h3
        className="text-[20px] font-extrabold leading-tight tracking-tightest mb-1"
        style={{
          backgroundImage: "var(--hero-text-gradient)",
          WebkitBackgroundClip: "text",
          WebkitTextFillColor: "transparent",
          backgroundClip: "text",
        }}
      >
        Preguntale a Sia
      </h3>
      <p className="text-[12px] text-fg-2 leading-snug mb-4 max-w-[260px]">
        Consultá tus ganancias, registrá un día, lo que necesites.
      </p>
      <div className="flex flex-col gap-1.5 w-full max-w-[280px]">
        {QUICK.map((q) => (
          <button
            key={q}
            onClick={() => onPrompt(q)}
            className="pressable text-left text-[12.5px] text-fg-1 bg-bg-deep/60 hover:bg-bg-deep border border-line/40 hover:border-brand/30 rounded-md px-3 py-2 transition-all"
          >
            {q}
          </button>
        ))}
      </div>
    </motion.div>
  );
}

/* ============================================================
 * Mini input — solo texto + send (no STT/upload)
 * ============================================================ */

interface MiniInputProps {
  text: string;
  setText: (t: string) => void;
  onSend: () => void;
  onKeyDown: (e: React.KeyboardEvent<HTMLTextAreaElement>) => void;
  canSend: boolean;
  isAwaiting: boolean;
  connected: boolean;
}

const MiniInput = forwardRef<HTMLTextAreaElement, MiniInputProps>(function MiniInput(
  { text, setText, onSend, onKeyDown, canSend, isAwaiting, connected },
  ref,
) {
  return (
    <div className="border-t border-line/40 bg-surface/80 backdrop-blur-md px-3 py-2.5 shrink-0">
      <div className="flex items-end gap-2 bg-bg-deep border border-line-2 rounded-[16px] px-3 py-1.5 transition-all focus-within:border-brand/60 focus-within:shadow-glow-soft">
        <textarea
          ref={ref}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder={
            !connected
              ? "Conectando…"
              : isAwaiting
                ? "Sia está pensando…"
                : "Preguntale algo a Sia…"
          }
          rows={1}
          disabled={!connected || isAwaiting}
          className="flex-1 resize-none bg-transparent border-0 outline-none text-[13.5px] leading-relaxed py-1.5 placeholder:text-fg-3 text-fg-1 disabled:opacity-60"
        />
        <button
          type="button"
          onClick={onSend}
          disabled={!canSend}
          className={`pressable w-8 h-8 grid place-items-center rounded-full transition-all shrink-0 ${
            canSend
              ? "bg-brand text-white hover:bg-brand-500 shadow-glow-brand"
              : "bg-bg-deep text-fg-3 border border-line-2 cursor-not-allowed"
          }`}
          aria-label="Enviar"
        >
          {isAwaiting ? (
            <Loader2 size={13} className="animate-spin" />
          ) : (
            <SendHorizontal size={13} strokeWidth={2.5} />
          )}
        </button>
      </div>
      <div className="text-[10px] text-fg-3 text-center mt-1.5">
        Enter para enviar · Esc para minimizar
      </div>
    </div>
  );
});
