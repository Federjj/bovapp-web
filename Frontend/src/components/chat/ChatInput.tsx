import { useEffect, useRef, useState, type ChangeEvent } from "react";
import {
  FileText,
  Loader2,
  Mic,
  MicOff,
  Paperclip,
  SendHorizontal,
  Square,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import type { UploadInfo } from "@/lib/types";

export type RecordingStatus = "idle" | "connecting" | "listening" | "finalizing" | "error";

/** Adjunto local del input (PDF ya subido al backend, listo para enviar con el mensaje). */
export interface InputAttachment {
  file_id: string;
  name: string;
  pages: number;
  size_bytes: number;
}

const MAX_PDF_BYTES = 10 * 1024 * 1024; // alineado con el backend

export default function ChatInput({
  value,
  onChange,
  onSend,
  disabled,
  // STT
  recordingStatus,
  partialText,
  onStartRecording,
  onStopRecording,
  /** Cualquier cambio de este número fuerza un focus + scroll al textarea
   *  (lo usa el botón "Modificar" de SlidePreviewCard para hacer foco rápido). */
  focusSignal,
}: {
  value: string;
  onChange: (v: string) => void;
  onSend: (text: string, attachments: InputAttachment[]) => void;
  disabled?: boolean;
  recordingStatus: RecordingStatus;
  partialText: string;
  onStartRecording: () => void;
  onStopRecording: () => void;
  focusSignal?: number;
}) {
  const taRef = useRef<HTMLTextAreaElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const [attachments, setAttachments] = useState<InputAttachment[]>([]);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const isRecording =
    recordingStatus === "listening" ||
    recordingStatus === "connecting" ||
    recordingStatus === "finalizing";

  // Auto-resize textarea (max 5 lines)
  useEffect(() => {
    const ta = taRef.current;
    if (!ta) return;
    ta.style.height = "auto";
    ta.style.height = Math.min(ta.scrollHeight, 140) + "px";
  }, [value, partialText]);

  // Focus externo: cuando focusSignal cambia, ponemos el cursor al final del textarea.
  // Lo usa el botón "Modificar" de la SlidePreviewCard.
  useEffect(() => {
    if (focusSignal === undefined) return;
    const ta = taRef.current;
    if (!ta) return;
    ta.focus();
    const end = ta.value.length;
    ta.setSelectionRange(end, end);
    ta.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [focusSignal]);

  const send = () => {
    const t = value.trim();
    // Permitir enviar SOLO adjunto sin texto (ej: "esto es un PDF, decime qué dice")
    // pero el back requiere content no-vacío. Si solo hay adjunto y no hay texto,
    // metemos un texto por defecto.
    const effective = t || (attachments.length > 0 ? "Mirá este archivo." : "");
    if (!effective || disabled || isRecording) return;
    onSend(effective, attachments);
    setAttachments([]);
  };

  const handleKey = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  };

  const onFilePick = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = ""; // permitir re-pick del mismo archivo
    if (!file) return;
    setUploadError(null);

    // Validaciones rápidas client-side antes de subir
    if (file.type && file.type !== "application/pdf") {
      setUploadError(`Solo PDF por ahora (recibido: ${file.type})`);
      return;
    }
    if (file.size > MAX_PDF_BYTES) {
      setUploadError(
        `Archivo demasiado grande: ${(file.size / 1024 / 1024).toFixed(1)} MB (máx 10 MB)`
      );
      return;
    }

    setUploading(true);
    try {
      const info: UploadInfo = await api.uploadPdf(file);
      setAttachments((prev) => [
        ...prev,
        {
          file_id: info.file_id,
          name: info.original_name,
          pages: info.pages,
          size_bytes: info.size_bytes,
        },
      ]);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "No se pudo subir el archivo";
      setUploadError(msg);
    } finally {
      setUploading(false);
    }
  };

  const removeAttachment = async (idx: number) => {
    const a = attachments[idx];
    setAttachments((prev) => prev.filter((_, i) => i !== idx));
    // Borrado optimista en backend (no bloqueamos UX si falla)
    if (a) api.deleteUpload(a.file_id).catch(() => {});
  };

  const showPartial = isRecording && partialText.length > 0;
  const hasAttachments = attachments.length > 0;
  const canSend =
    (!!value.trim() || hasAttachments) && !disabled && !isRecording && !uploading;

  return (
    <div className="border-t border-line bg-bg px-5 py-3">
      <div className="max-w-[900px] mx-auto">
        {/* Chips de attachments */}
        {(hasAttachments || uploadError) && (
          <div className="mb-2 flex flex-wrap gap-1.5">
            {attachments.map((a, i) => (
              <div
                key={a.file_id}
                className="inline-flex items-center gap-2 max-w-[300px] pl-2 pr-1 py-1 rounded-md bg-brand-50 border border-brand-200 text-brand"
              >
                <FileText size={14} className="flex-none" />
                <div className="min-w-0 flex-1">
                  <div className="text-[12px] font-semibold truncate">{a.name}</div>
                  <div className="text-[10px] text-brand/70 leading-none">
                    {a.pages} {a.pages === 1 ? "página" : "páginas"} ·{" "}
                    {(a.size_bytes / 1024).toFixed(0)} KB
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => removeAttachment(i)}
                  className="p-1 rounded hover:bg-brand-200/60"
                  aria-label="Quitar adjunto"
                >
                  <X size={12} />
                </button>
              </div>
            ))}
            {uploadError && (
              <div className="inline-flex items-center gap-2 px-2 py-1 rounded-md bg-not-worked-bg text-not-worked-strong text-[12px]">
                {uploadError}
                <button
                  onClick={() => setUploadError(null)}
                  className="hover:underline font-semibold"
                >
                  cerrar
                </button>
              </div>
            )}
          </div>
        )}

        <div className="flex items-end gap-2 bg-surface border border-line-2 rounded-[16px] px-3 py-2 shadow-1 focus-within:border-brand transition-colors">
          <input
            ref={fileRef}
            type="file"
            accept="application/pdf"
            onChange={onFilePick}
            className="hidden"
          />
          {/* Botón adjuntar — ahora activo */}
          <button
            type="button"
            onClick={() => fileRef.current?.click()}
            disabled={uploading || disabled}
            title={uploading ? "Subiendo…" : "Adjuntar PDF"}
            className={`w-9 h-9 grid place-items-center rounded-md transition-colors ${
              uploading
                ? "text-brand bg-brand-50"
                : "text-fg-2 hover:bg-bg hover:text-brand disabled:opacity-40 disabled:cursor-not-allowed"
            }`}
            aria-label="Adjuntar PDF"
          >
            {uploading ? (
              <Loader2 size={18} className="animate-spin" />
            ) : (
              <Paperclip size={18} />
            )}
          </button>

          {/* Wrapper relativo para overlay del partial */}
          <div className="flex-1 relative">
            <textarea
              ref={taRef}
              value={value}
              onChange={(e) => onChange(e.target.value)}
              onKeyDown={handleKey}
              placeholder={
                isRecording
                  ? recordingStatus === "connecting"
                    ? "Conectando con Sia…"
                    : recordingStatus === "finalizing"
                      ? "Procesando lo último que dijiste…"
                      : "Escuchando… hablá tranquilo"
                  : hasAttachments
                    ? "Decile a Sia qué hacer con este archivo…"
                    : "Escribí o preguntá lo que quieras…"
              }
              rows={1}
              disabled={disabled || isRecording}
              className={`w-full resize-none bg-transparent border-0 outline-none text-sm leading-relaxed py-2 placeholder:text-fg-3 disabled:opacity-70 ${
                isRecording ? "text-fg-3" : "text-fg-1"
              }`}
            />
            {showPartial && (
              <div className="absolute left-0 right-0 -bottom-1 text-[12px] text-brand italic truncate pointer-events-none">
                {partialText}
              </div>
            )}
          </div>

          {/* Botón de mic STT */}
          <button
            type="button"
            onClick={isRecording ? onStopRecording : onStartRecording}
            disabled={(disabled && !isRecording) || uploading}
            title={
              recordingStatus === "error"
                ? "Error con el micrófono"
                : isRecording
                  ? "Parar de grabar"
                  : "Hablar a Sia"
            }
            className={`w-9 h-9 grid place-items-center rounded-md transition-colors ${
              recordingStatus === "listening"
                ? "bg-not-worked text-white animate-pulse hover:bg-not-worked-strong"
                : recordingStatus === "connecting" || recordingStatus === "finalizing"
                  ? "bg-brand-50 text-brand"
                  : recordingStatus === "error"
                    ? "bg-not-worked-bg text-not-worked-strong hover:bg-not-worked-bg/70"
                    : "text-fg-2 hover:bg-bg hover:text-brand"
            }`}
            aria-label={isRecording ? "Detener grabación" : "Iniciar grabación"}
          >
            {recordingStatus === "connecting" || recordingStatus === "finalizing" ? (
              <Loader2 size={18} className="animate-spin" />
            ) : recordingStatus === "listening" ? (
              <Square size={16} fill="currentColor" />
            ) : recordingStatus === "error" ? (
              <MicOff size={18} />
            ) : (
              <Mic size={18} />
            )}
          </button>

          <button
            type="button"
            onClick={send}
            disabled={!canSend}
            className="w-9 h-9 grid place-items-center rounded-md bg-brand text-white hover:bg-brand-500 transition-colors disabled:opacity-30 disabled:cursor-not-allowed"
            aria-label="Enviar"
          >
            <SendHorizontal size={18} strokeWidth={2.4} />
          </button>
        </div>
        <div className="text-[11px] text-fg-3 text-center mt-1.5">
          {isRecording
            ? "Tocá el botón rojo para detener la grabación · podés editar antes de enviar"
            : "Enter para enviar · Shift+Enter para nueva línea · adjuntá un PDF con el clip · Mic para hablar"}
        </div>
      </div>
    </div>
  );
}
