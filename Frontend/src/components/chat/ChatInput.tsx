import { useState, useRef, useEffect } from "react";
import { Mic, MicOff, Paperclip, SendHorizontal } from "lucide-react";

export default function ChatInput({
  onSend,
  disabled,
  muted,
  onToggleMute,
}: {
  onSend: (text: string) => void;
  disabled?: boolean;
  muted: boolean;
  onToggleMute: () => void;
}) {
  const [text, setText] = useState("");
  const taRef = useRef<HTMLTextAreaElement>(null);

  // Auto-resize textarea (max 5 lines)
  useEffect(() => {
    const ta = taRef.current;
    if (!ta) return;
    ta.style.height = "auto";
    ta.style.height = Math.min(ta.scrollHeight, 140) + "px";
  }, [text]);

  const send = () => {
    const t = text.trim();
    if (!t || disabled) return;
    onSend(t);
    setText("");
  };

  const handleKey = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  };

  return (
    <div className="border-t border-line bg-bg px-5 py-3">
      <div className="max-w-[900px] mx-auto flex items-end gap-2 bg-surface border border-line-2 rounded-[16px] px-3 py-2 shadow-1 focus-within:border-brand transition-colors">
        {/* Botón adjuntar (placeholder para Fase 4 — uploads) */}
        <button
          type="button"
          disabled
          title="Subir archivo (próximamente)"
          className="w-9 h-9 grid place-items-center rounded-md text-fg-4 cursor-not-allowed"
        >
          <Paperclip size={18} />
        </button>

        <textarea
          ref={taRef}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={handleKey}
          placeholder="Escribí o preguntá lo que quieras…"
          rows={1}
          disabled={disabled}
          className="flex-1 resize-none bg-transparent border-0 outline-none text-sm text-fg-1 placeholder:text-fg-3 py-2 leading-relaxed disabled:opacity-50"
        />

        {/* Botón mute (preparado para voz) */}
        <button
          type="button"
          onClick={onToggleMute}
          title={muted ? "Activar voz" : "Silenciar voz"}
          className={`w-9 h-9 grid place-items-center rounded-md transition-colors ${
            muted
              ? "text-fg-3 hover:bg-bg"
              : "text-brand bg-brand-50 hover:bg-brand-100"
          }`}
        >
          {muted ? <MicOff size={18} /> : <Mic size={18} />}
        </button>

        <button
          type="button"
          onClick={send}
          disabled={!text.trim() || disabled}
          className="w-9 h-9 grid place-items-center rounded-md bg-brand text-white hover:bg-brand-500 transition-colors disabled:opacity-30 disabled:cursor-not-allowed"
          aria-label="Enviar"
        >
          <SendHorizontal size={18} strokeWidth={2.4} />
        </button>
      </div>
      <div className="text-[11px] text-fg-3 text-center mt-1.5">
        Enter para enviar · Shift+Enter para nueva línea
      </div>
    </div>
  );
}
