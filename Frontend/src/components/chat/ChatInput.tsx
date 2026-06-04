import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { createPortal } from "react-dom";
import { AnimatePresence, motion } from "framer-motion";
import {
  FileText,
  Loader2,
  Mic,
  MicOff,
  Paperclip,
  Plus,
  Receipt,
  SendHorizontal,
  Square,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import type { Invoice, UploadInfo } from "@/lib/types";
import { Button, IconButton, ModalShell } from "@/components/ui";
import Tooltip from "@/components/Tooltip";
import InvoiceDuplicateDialog from "@/components/invoices/InvoiceDuplicateDialog";

/** Sugerencia automática de tipo según el archivo: imágenes → factura,
 * docs ofimáticos → adjunto, PDF/XML → neutral (el usuario elige). */
export function suggestAttachmentKind(
  file: File
): "factura" | "document" | "neutral" {
  const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
  if (
    file.type.startsWith("image/") ||
    ["jpg", "jpeg", "png", "webp", "heic", "heif", "bmp", "gif"].includes(ext)
  )
    return "factura";
  if (["docx", "pptx", "xlsx", "xlsm", "xls"].includes(ext)) return "document";
  return "neutral";
}

export type RecordingStatus = "idle" | "connecting" | "listening" | "finalizing" | "error";

/** Adjunto local del input (ya subido al backend, listo para enviar con el mensaje).
 *  - `document`: PDF/DOCX/PPTX/XLSX/XML → upload temporal, viaja con `file_id`.
 *  - `factura`: imagen/PDF/XML de comprobante → /api/invoices, viaja con `invoice_id`. */
export interface InputAttachment {
  kind: "document" | "factura";
  file_id?: string;
  invoice_id?: number;
  name: string;
  size_bytes: number;
  pages?: number;
  file_type?: "pdf" | "docx" | "pptx" | "xlsx" | "xml" | "image";
}

/** Clave estable para React (file_id para docs, inv-<id> para facturas). */
function _attachmentKey(a: InputAttachment): string {
  return a.kind === "factura" ? `inv-${a.invoice_id}` : (a.file_id ?? a.name);
}

/** Texto resumen según el tipo de archivo. */
function _formatAttachmentMeta(a: InputAttachment): string {
  if (a.kind === "factura") return "factura / comprobante";
  switch (a.file_type) {
    case "pptx":
      return `${a.pages ?? 0} ${a.pages === 1 ? "slide" : "slides"}`;
    case "xlsx":
      return `${a.pages ?? 0} ${a.pages === 1 ? "hoja" : "hojas"}`;
    case "docx":
      return "documento Word";
    case "xml":
      return "archivo XML";
    case "image":
      return "imagen";
    case "pdf":
    default:
      return `${a.pages ?? 0} ${a.pages === 1 ? "página" : "páginas"}`;
  }
}

const MAX_INVOICE_BYTES = 15 * 1024 * 1024; // alineado con el backend (facturas)
const FACTURA_INPUT_ACCEPT =
  "image/*,.jpg,.jpeg,.png,.webp,.heic,.heif,application/pdf,.pdf," +
  "application/xml,text/xml,.xml";

// Tipos válidos para FACTURAS: imágenes (Vision OCR) + PDF + XML SUNAT.
// Usados para validación client-side ANTES del upload, así no esperamos al
// 422 del backend para un PPTX o un DOCX (que sí valen como documento normal
// pero NO como factura).
const FACTURA_ALLOWED_MIMES = new Set([
  "application/pdf",
  "application/xml",
  "text/xml",
  "image/jpeg",
  "image/png",
  "image/webp",
  "image/heic",
  "image/heif",
  "image/gif",
  "image/bmp",
]);
const FACTURA_ALLOWED_EXTS = new Set([
  "pdf", "xml",
  "jpg", "jpeg", "png", "webp", "heic", "heif", "gif", "bmp",
]);

/**
 * Convierte un error de fetch del backend en un mensaje amigable para el user.
 *
 * Los errores que vienen de `httpForm` y `http` tienen el formato
 * `"422 Unprocessable Entity: {\"detail\":\"mensaje real\"}"`. Si lo mostramos
 * tal cual al usuario, ve los códigos HTTP y las llaves del JSON — feo. Esta
 * función extrae solo el `detail` (o el mensaje plano si no es JSON).
 *
 * `fallback` es el mensaje a mostrar si no podemos extraer nada útil
 * (errores de red, mensajes sin formato esperado, etc.).
 */
function friendlyError(err: unknown, fallback: string): string {
  if (!(err instanceof Error)) return fallback;
  const raw = err.message ?? "";
  // Quitar el prefijo "NNN Status Text: " del httpForm
  const stripped = raw.replace(/^\d{3}\s+[^:]+:\s*/, "").trim();
  if (!stripped) return fallback;
  // Si lo que queda es JSON, sacar el `detail`
  try {
    const parsed = JSON.parse(stripped);
    if (typeof parsed === "string") return parsed;
    if (typeof parsed?.detail === "string") return parsed.detail;
    if (typeof parsed?.message === "string") return parsed.message;
  } catch {
    // No era JSON — devolvemos el texto plano
  }
  return stripped || fallback;
}

const MAX_PDF_BYTES = 10 * 1024 * 1024; // alineado con el backend

// MIME types aceptados por /api/uploads/pdf (despite the name, acepta múltiples).
// El backend usa `detect_file_type` que también acepta por extensión si el
// content-type viene vacío o es genérico, así que la validación client-side
// es solo un fast-fail para que el user no espere el upload por nada.
const ALLOWED_MIME_TYPES = new Set([
  "application/pdf",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "application/vnd.openxmlformats-officedocument.presentationml.presentation",
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  "application/vnd.ms-excel.sheet.macroEnabled.12",
  "application/vnd.ms-excel",
  "text/xml",
  "application/xml",
  // Imágenes: el backend usa GPT-4o Vision al leerlas.
  "image/jpeg",
  "image/png",
  "image/webp",
  "image/heic",
  "image/heif",
  "image/gif",
  "image/bmp",
]);
const ALLOWED_EXTENSIONS = new Set([
  "pdf", "docx", "pptx", "xlsx", "xlsm", "xls", "xml",
  "jpg", "jpeg", "png", "webp", "heic", "heif", "gif", "bmp",
]);
const FILE_INPUT_ACCEPT =
  ".pdf,.docx,.pptx,.xlsx,.xlsm,.xls,.xml,image/*,.jpg,.jpeg,.png,.webp,.heic,.heif," +
  "application/pdf," +
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document," +
  "application/vnd.openxmlformats-officedocument.presentationml.presentation," +
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet," +
  "application/vnd.ms-excel.sheet.macroEnabled.12," +
  "application/vnd.ms-excel,text/xml,application/xml";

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
  /** Archivo soltado en el área del chat (drag&drop desde la página). Cuando
   *  cambia a un File no-null se abre el modal "¿Cómo lo adjuntamos?". */
  externalDroppedFile,
  onDroppedFileHandled,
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
  externalDroppedFile?: File | null;
  onDroppedFileHandled?: () => void;
}) {
  const taRef = useRef<HTMLTextAreaElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const facturaRef = useRef<HTMLInputElement>(null);
  const [attachments, setAttachments] = useState<InputAttachment[]>([]);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  // Si al subir una factura se detecta duplicado exacto, guardamos el archivo
  // pendiente + la existente para mostrar el diálogo (ver / usar la existente /
  // subir igual / cancelar).
  const [dupFile, setDupFile] = useState<File | null>(null);
  const [dupExisting, setDupExisting] = useState<Invoice | null>(null);
  // Drag & drop: el padre (ChatPage) detecta el drop sobre cualquier parte del
  // chat y nos pasa el File. Acá lo recibimos y mostramos el modal de tipo.
  const [droppedFile, setDroppedFile] = useState<File | null>(null);
  useEffect(() => {
    if (externalDroppedFile) setDroppedFile(externalDroppedFile);
  }, [externalDroppedFile]);
  const clearDroppedFile = () => {
    setDroppedFile(null);
    onDroppedFileHandled?.();
  };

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
    const hasFactura = attachments.some((a) => a.kind === "factura");
    const defaultText = hasFactura ? "Te paso esta factura." : "Mirá este archivo.";
    const effective = t || (attachments.length > 0 ? defaultText : "");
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

  /** Sube un archivo como ADJUNTO (documento). Devuelve true si se adjuntó. */
  const uploadAndAttachDocument = async (file: File): Promise<void> => {
    setUploadError(null);
    const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
    const isMimeOk = file.type ? ALLOWED_MIME_TYPES.has(file.type) : false;
    const isExtOk = ALLOWED_EXTENSIONS.has(ext);
    if (!isMimeOk && !isExtOk) {
      setUploadError(
        `Tipo no soportado (${file.type || ext}). Se aceptan PDF, DOCX, PPTX, XLSX o XML.`,
      );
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
          kind: "document",
          file_id: info.file_id,
          name: info.original_name,
          pages: info.pages,
          size_bytes: info.size_bytes,
          file_type: info.file_type,
        },
      ]);
    } catch (err) {
      setUploadError(friendlyError(err, "No se pudo subir el archivo"));
    } finally {
      setUploading(false);
    }
  };

  const onFilePick = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = ""; // permitir re-pick del mismo archivo
    if (file) await uploadAndAttachDocument(file);
  };

  /** Añade una factura ya subida al panel de adjuntos del chat. */
  const attachInvoice = (inv: Invoice) => {
    setAttachments((prev) => [
      ...prev,
      {
        kind: "factura",
        invoice_id: inv.id,
        name: inv.original_filename,
        size_bytes: inv.file_size_bytes,
        file_type: inv.file_kind,
      },
    ]);
  };

  /** Sube una factura al backend. Si `force=true`, sube aunque exista una
   * idéntica. Devuelve true si se adjuntó (o se abrió el diálogo de duplicado). */
  const uploadAndAttach = async (file: File, force: boolean): Promise<void> => {
    setUploading(true);
    try {
      const res = await api.uploadInvoice(file, force);
      if (!res.invoice) {
        // Duplicado exacto sin force → guardamos para el diálogo.
        if (res.duplicate_of) {
          setDupFile(file);
          setDupExisting(res.duplicate_of);
          return;
        }
        setUploadError("No se pudo procesar la factura.");
        return;
      }
      attachInvoice(res.invoice);
      setDupFile(null);
      setDupExisting(null);
    } catch (err) {
      setUploadError(friendlyError(err, "No se pudo subir la factura"));
    } finally {
      setUploading(false);
    }
  };

  /**
   * Verifica si un archivo es válido como factura (imagen, PDF o XML).
   * Devuelve null si está OK o un mensaje amigable si no.
   */
  const validateFacturaFile = (file: File): string | null => {
    const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
    const okMime = file.type ? FACTURA_ALLOWED_MIMES.has(file.type) : false;
    const okExt = FACTURA_ALLOWED_EXTS.has(ext);
    if (!okMime && !okExt) {
      const what = ext ? `.${ext}` : file.type || "ese tipo de archivo";
      return (
        `No se puede subir ${what} como factura. ` +
        "Las facturas solo aceptan fotos (JPG, PNG, WebP, HEIC), PDF o XML de SUNAT. " +
        "Si querés mandar este archivo a Sia como referencia general, usá el botón de adjuntar documento."
      );
    }
    return null;
  };

  /**
   * Centraliza tipo + tamaño + upload de una factura. Se llama desde:
   *  - El botón "Adjuntar factura" → `onFacturaPick`
   *  - El modal de "¿Qué tipo es?" cuando el user droppea un archivo → onPickFactura
   * Así garantizamos que SIEMPRE se valide el tipo antes de subir, evitando
   * el 422 feo del backend.
   */
  const tryUploadAsFactura = async (file: File, force = false) => {
    setUploadError(null);
    const typeError = validateFacturaFile(file);
    if (typeError) {
      setUploadError(typeError);
      return;
    }
    if (file.size > MAX_INVOICE_BYTES) {
      setUploadError(
        `Archivo demasiado grande: ${(file.size / 1024 / 1024).toFixed(1)} MB (máx 15 MB)`
      );
      return;
    }
    await uploadAndAttach(file, force);
  };

  const onFacturaPick = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    await tryUploadAsFactura(file, false);
  };

  const removeAttachment = async (idx: number) => {
    const a = attachments[idx];
    setAttachments((prev) => prev.filter((_, i) => i !== idx));
    if (!a) return;
    // Borrado optimista en backend (no bloqueamos UX si falla). Para facturas
    // borramos el borrador; para documentos, el upload temporal.
    if (a.kind === "factura" && a.invoice_id != null) {
      api.deleteInvoice(a.invoice_id).catch(() => {});
    } else if (a.file_id) {
      api.deleteUpload(a.file_id).catch(() => {});
    }
  };

  const showPartial = isRecording && partialText.length > 0;
  const hasAttachments = attachments.length > 0;
  const canSend =
    (!!value.trim() || hasAttachments) && !disabled && !isRecording && !uploading;

  // Estado del popover de attach (Plus → menu con 2 opciones).
  // Consolida los 2 botones que había antes (Paperclip + Receipt) en uno
  // solo, como hace Gemini. Reduce visual noise del input.
  const [attachMenuOpen, setAttachMenuOpen] = useState(false);
  const attachMenuRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!attachMenuOpen) return;
    const handler = (e: MouseEvent) => {
      if (!attachMenuRef.current?.contains(e.target as Node)) {
        setAttachMenuOpen(false);
      }
    };
    const escHandler = (e: KeyboardEvent) => {
      if (e.key === "Escape") setAttachMenuOpen(false);
    };
    document.addEventListener("mousedown", handler);
    document.addEventListener("keydown", escHandler);
    return () => {
      document.removeEventListener("mousedown", handler);
      document.removeEventListener("keydown", escHandler);
    };
  }, [attachMenuOpen]);

  return (
    <div className="bg-surface/70 backdrop-blur-md px-5 py-3.5 relative z-10">
      <div className="max-w-[760px] mx-auto">
        {/* Chips de attachments */}
        {(hasAttachments || uploadError) && (
          <div className="mb-2 flex flex-wrap gap-1.5">
            {attachments.map((a, i) => (
              <div
                key={_attachmentKey(a)}
                className="inline-flex items-center gap-2 max-w-[300px] pl-2 pr-1 py-1 rounded-md bg-brand-50 border border-brand-200 text-brand"
              >
                {a.kind === "factura" ? (
                  <Receipt size={14} className="flex-none" />
                ) : (
                  <FileText size={14} className="flex-none" />
                )}
                <div className="min-w-0 flex-1">
                  <div className="text-[12px] font-semibold truncate">{a.name}</div>
                  <div className="text-[10px] text-brand/70 leading-none">
                    {_formatAttachmentMeta(a)} · {(a.size_bytes / 1024).toFixed(0)} KB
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

        <div className="flex items-end gap-2 bg-surface border border-line-2 rounded-[20px] px-3 py-2 shadow-1 transition-all duration-200 focus-within:border-brand/60 focus-within:shadow-glow-soft">
          <input
            ref={fileRef}
            type="file"
            accept={FILE_INPUT_ACCEPT}
            onChange={onFilePick}
            className="hidden"
          />
          <input
            ref={facturaRef}
            type="file"
            accept={FACTURA_INPUT_ACCEPT}
            onChange={onFacturaPick}
            className="hidden"
          />
          {/* Botón único `+` con popover menu — consolida los 2 botones anteriores
              (Paperclip + Receipt) en uno solo, estilo Gemini. Reduce visual
              noise del input + se siente "más pareja" la barra. */}
          <div className="relative shrink-0" ref={attachMenuRef}>
            <Tooltip
              label={uploading ? "Subiendo…" : "Adjuntar"}
              side="top"
            >
              <button
                type="button"
                onClick={() => setAttachMenuOpen((v) => !v)}
                disabled={uploading || disabled}
                className={`pressable w-9 h-9 grid place-items-center rounded-md transition-all ${
                  attachMenuOpen
                    ? "bg-bg-deep text-brand"
                    : uploading
                      ? "text-brand bg-brand-50"
                      : "text-fg-3 hover:bg-bg-deep hover:text-brand disabled:opacity-40 disabled:cursor-not-allowed"
                }`}
                aria-label="Adjuntar archivo o factura"
                aria-expanded={attachMenuOpen}
              >
                {uploading ? (
                  <Loader2 size={17} className="animate-spin" />
                ) : (
                  <motion.span
                    animate={{ rotate: attachMenuOpen ? 45 : 0 }}
                    transition={{ duration: 0.2, ease: [0.2, 0.8, 0.2, 1] }}
                    className="inline-flex"
                  >
                    <Plus size={18} strokeWidth={2.4} />
                  </motion.span>
                )}
              </button>
            </Tooltip>

            {/* Popover menu — aparece arriba del botón con scale anim
                desde bottom-left (origen lógico del `+`). */}
            <AnimatePresence>
              {attachMenuOpen && (
                <motion.div
                  initial={{ opacity: 0, scale: 0.92, y: 4 }}
                  animate={{ opacity: 1, scale: 1, y: 0 }}
                  exit={{ opacity: 0, scale: 0.94, y: 4 }}
                  transition={{ duration: 0.18, ease: [0.2, 0.8, 0.2, 1] }}
                  style={{ transformOrigin: "bottom left" }}
                  className="absolute bottom-full left-0 mb-2 w-[240px] bg-surface border border-line-2 rounded-[12px] shadow-2 backdrop-blur-md p-1 z-30"
                  role="menu"
                >
                  <AttachMenuItem
                    icon={<Paperclip size={15} strokeWidth={2.2} />}
                    title="Adjuntar archivo"
                    desc="PDF, DOCX, PPTX, XLSX, XML"
                    onClick={() => {
                      setAttachMenuOpen(false);
                      fileRef.current?.click();
                    }}
                  />
                  <AttachMenuItem
                    icon={<Receipt size={15} strokeWidth={2.2} />}
                    title="Subir factura"
                    desc="Foto, PDF o XML → OCR"
                    onClick={() => {
                      setAttachMenuOpen(false);
                      facturaRef.current?.click();
                    }}
                  />
                </motion.div>
              )}
            </AnimatePresence>
          </div>

          {/* Wrapper relativo para overlay del partial.
              Textarea con line-height EXACTO de 20px + py-2 (16px total) →
              altura single-line = 36px = exact match con los botones h-9.
              Eso garantiza alineación perfecta del texto con los iconos. */}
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
              className={`block w-full resize-none bg-transparent border-0 outline-none text-[14px] leading-[20px] py-2 placeholder:text-fg-3 disabled:opacity-70 ${
                isRecording ? "text-fg-3" : "text-fg-1"
              }`}
            />
            {showPartial && (
              <div className="absolute left-0 right-0 -bottom-1 text-[12px] text-brand italic truncate pointer-events-none">
                {partialText}
              </div>
            )}
          </div>

          {/* Botón de mic STT — con halo pulse cuando está escuchando */}
          <Tooltip
            label={
              recordingStatus === "error"
                ? "Error con el micrófono"
                : isRecording
                  ? "Parar de grabar"
                  : "Hablar a Sia"
            }
            side="top"
          >
            <button
              type="button"
              onClick={isRecording ? onStopRecording : onStartRecording}
              disabled={(disabled && !isRecording) || uploading}
              className={`pressable relative w-9 h-9 grid place-items-center rounded-md transition-all shrink-0 ${
                recordingStatus === "listening"
                  ? "bg-not-worked text-white hover:bg-not-worked-strong shadow-[0_0_0_4px_rgb(220_38_38/0.2)]"
                  : recordingStatus === "connecting" || recordingStatus === "finalizing"
                    ? "bg-brand-50 text-brand"
                    : recordingStatus === "error"
                      ? "bg-not-worked-bg text-not-worked-strong hover:bg-not-worked-bg/70"
                      : "text-fg-3 hover:bg-bg-deep hover:text-brand"
              }`}
              aria-label={isRecording ? "Detener grabación" : "Iniciar grabación"}
            >
              {recordingStatus === "connecting" || recordingStatus === "finalizing" ? (
                <Loader2 size={17} className="animate-spin" />
              ) : recordingStatus === "listening" ? (
                <Square size={14} fill="currentColor" />
              ) : recordingStatus === "error" ? (
                <MicOff size={17} strokeWidth={2.2} />
              ) : (
                <Mic size={17} strokeWidth={2.2} />
              )}
            </button>
          </Tooltip>

          {/* Send button — Gemini-style: SÓLO aparece cuando hay algo que mandar.
              AnimatePresence con scale+opacity → entra suave al escribir,
              sale suave al limpiar (o tras enviar). Eso reduce visual noise
              en el estado vacío. */}
          <AnimatePresence initial={false}>
            {canSend && (
              <motion.div
                key="send"
                initial={{ opacity: 0, scale: 0.6, width: 0, marginLeft: 0 }}
                animate={{ opacity: 1, scale: 1, width: 36, marginLeft: 0 }}
                exit={{ opacity: 0, scale: 0.6, width: 0, marginLeft: 0 }}
                transition={{ duration: 0.18, ease: [0.2, 0.8, 0.2, 1] }}
                className="overflow-hidden shrink-0"
              >
                <Tooltip label="Enviar" side="top">
                  <button
                    type="button"
                    onClick={send}
                    className="pressable w-9 h-9 grid place-items-center rounded-full bg-brand text-white hover:bg-brand-500 shadow-glow-brand transition-all"
                    aria-label="Enviar"
                  >
                    <SendHorizontal size={16} strokeWidth={2.5} />
                  </button>
                </Tooltip>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
        <div className="text-[11px] text-fg-3 text-center mt-2">
          {isRecording
            ? "Tocá el botón rojo para detener · podés editar antes de enviar"
            : "Enter para enviar · Shift+Enter para nueva línea · clip para adjuntar · Mic para hablar"}
        </div>
      </div>

      {/* Modales en PORTAL para escapar del containing block creado por
          backdrop-blur-md (que rompe position:fixed). Sin esto, el modal se
          renderizaba clipeado al fondo de la barra del input. */}
      {dupExisting &&
        dupFile &&
        createPortal(
          <InvoiceDuplicateDialog
            existing={dupExisting}
            uploading={uploading}
            onUploadAnyway={() => {
              const f = dupFile;
              setDupFile(null);
              setDupExisting(null);
              uploadAndAttach(f, true);
            }}
            // "Usar la existente" en el chat = adjuntar la que ya estaba en la BD,
            // así Sia la lee directamente sin subir un duplicado.
            onUseExisting={() => {
              attachInvoice(dupExisting);
              setDupFile(null);
              setDupExisting(null);
            }}
            onCancel={() => {
              setDupFile(null);
              setDupExisting(null);
            }}
          />,
          document.body,
        )}

      {droppedFile &&
        createPortal(
          <AttachmentKindDialog
            file={droppedFile}
            onPickFactura={() => {
              const f = droppedFile;
              clearDroppedFile();
              // Pasamos por la validación de tipo (PPTX/DOCX que no van como
              // factura caen acá con mensaje amigable).
              tryUploadAsFactura(f, false);
            }}
            onPickDocument={() => {
              const f = droppedFile;
              clearDroppedFile();
              uploadAndAttachDocument(f);
            }}
            onCancel={clearDroppedFile}
          />,
          document.body,
        )}
    </div>
  );
}

/** Item del popover menu del botón `+` del input. Icon + título + desc breve.
 *  Hover/active matchean el lenguaje del resto del rediseño. */
function AttachMenuItem({
  icon,
  title,
  desc,
  onClick,
}: {
  icon: React.ReactNode;
  title: string;
  desc: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      role="menuitem"
      className="pressable w-full flex items-start gap-3 px-2.5 py-2 rounded-md text-left hover:bg-bg-deep transition-colors group"
    >
      <span className="w-7 h-7 rounded-md bg-brand-50 border border-brand/10 grid place-items-center text-brand shrink-0 mt-0.5 group-hover:bg-brand group-hover:text-white transition-colors">
        {icon}
      </span>
      <div className="min-w-0 flex-1">
        <div className="text-[13px] font-semibold text-fg-1 leading-tight">
          {title}
        </div>
        <div className="text-[11px] text-fg-3 mt-0.5 leading-tight">{desc}</div>
      </div>
    </button>
  );
}

/** Modal que aparece al hacer drop de un archivo en el chat: pregunta si va
 * como factura o como documento adjunto, con el más probable resaltado según
 * la extensión. Usa ModalShell para tener entry/exit anim consistente con
 * el resto de modales de la app. */
function AttachmentKindDialog({
  file,
  onPickFactura,
  onPickDocument,
  onCancel,
}: {
  file: File;
  onPickFactura: () => void;
  onPickDocument: () => void;
  onCancel: () => void;
}) {
  const suggested = suggestAttachmentKind(file);
  const sizeStr = `${(file.size / 1024 / 1024).toFixed(1)} MB`;
  const Option = ({
    icon,
    title,
    desc,
    highlighted,
    onClick,
  }: {
    icon: React.ReactNode;
    title: string;
    desc: string;
    highlighted: boolean;
    onClick: () => void;
  }) => (
    <button
      onClick={onClick}
      className={`pressable flex items-start gap-3 p-4 rounded-md text-left transition-all duration-150 ${
        highlighted
          ? "bg-brand-50/60 border border-brand/30 ring-1 ring-brand/15"
          : "bg-bg-deep border border-line-2 hover:bg-surface-2 hover:border-brand-200"
      }`}
    >
      <div className={`shrink-0 ${highlighted ? "text-brand" : "text-fg-3"}`}>
        {icon}
      </div>
      <div className="min-w-0 flex-1">
        <div
          className={`text-[14px] font-bold ${
            highlighted ? "text-brand-500" : "text-fg-1"
          }`}
        >
          {title}
        </div>
        <div className="text-[12px] text-fg-3 mt-0.5 leading-snug">{desc}</div>
      </div>
    </button>
  );

  return (
    <ModalShell open={true} onClose={onCancel} zIndex={60}>
      <div className="relative w-[460px] max-w-[95vw] bg-surface rounded-[18px] border border-line shadow-2 overflow-hidden">
        <div className="px-6 pt-5 pb-4 border-b border-line/40 flex items-center justify-between">
          <h3 className="m-0 text-[18px] font-bold text-ink tracking-tightest">
            ¿Cómo lo adjuntamos?
          </h3>
          <IconButton
            icon={<X size={16} />}
            onClick={onCancel}
            ariaLabel="Cerrar"
            className="!w-8 !h-8 shrink-0"
          />
        </div>
        <div className="px-6 py-5">
          <div className="mb-4">
            <div className="text-[13.5px] text-fg-1 font-semibold truncate" title={file.name}>
              {file.name}
            </div>
            <div className="text-[11px] text-fg-3 mt-0.5 font-mono tabular">{sizeStr}</div>
          </div>
          <div className="flex flex-col gap-2 mb-4">
            <Option
              icon={<Receipt size={20} strokeWidth={2.2} />}
              title="Como factura"
              desc="Sia corre OCR y te ofrece registrarla como gasto/ingreso."
              highlighted={suggested === "factura"}
              onClick={onPickFactura}
            />
            <Option
              icon={<FileText size={20} strokeWidth={2.2} />}
              title="Como documento"
              desc="Sia lee el contenido y responde según lo que le pidas."
              highlighted={suggested === "document"}
              onClick={onPickDocument}
            />
          </div>
          <Button
            variant="secondary"
            onClick={onCancel}
            className="w-full justify-center"
          >
            Cancelar
          </Button>
        </div>
      </div>
    </ModalShell>
  );
}
