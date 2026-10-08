import { motion } from "framer-motion";
import { Download, FileSpreadsheet, FileText, Receipt } from "lucide-react";
import ReactMarkdown from "react-markdown";
import SiaOrb from "@/components/SiaOrb";
import remarkGfm from "remark-gfm";
import type { ChatMessage } from "@/lib/types";
import InvoiceChatCard from "./InvoiceChatCard";
import ReportFormatCard from "./ReportFormatCard";
import SlidePreviewCard from "./SlidePreviewCard";
import ToolCallCard from "./ToolCallCard";

// Detecta URLs absolutas o relativas a /api/documents/<id>/download.
// El download_id es un UUID hex de 32 caracteres (sin guiones, así lo arma el backend).
// Lo seguimos detectando en texto como FALLBACK por compatibilidad con mensajes viejos,
// pero la fuente preferida es `message.tool_calls` (ver getToolCallDownloads abajo).
const DOWNLOAD_URL_RE =
  /(?:https?:\/\/[^\s/]+)?\/api\/documents\/([a-f0-9]{32})\/download/gi;

// El LLM a veces alucina markdown del tipo [aquí](sandbox:) o [link](https:/) cuando le
// decimos que no incluya URLs. Limpiamos esos residuos del texto antes de mostrarlo.
const HALLUCINATED_LINK_RE =
  /\[([^\]]{1,40})\]\((?:sandbox:|https?:\/?\/?|\/api\/[^\s)]*)?\)/gi;

interface DetectedDownload {
  downloadId: string;
  format?: "pdf" | "pptx" | "docx";
  filename?: string;
}

/** Extrae descargas a partir de los tool_calls persistidos del mensaje del assistant.
 *  Soporta dos tools:
 *  - `generate_document` (deprecated, legacy): un solo download_id en el result.
 *  - `generate_business_document` (Fase 6): array `downloads[]` con uno por formato. */
function getToolCallDownloads(message: ChatMessage): DetectedDownload[] {
  if (!message.tool_calls) return [];
  const out: DetectedDownload[] = [];
  const seen = new Set<string>();

  type DocDownload = {
    download_id?: string;
    format?: "pdf" | "pptx" | "docx";
    filename?: string;
  };

  for (const tc of message.tool_calls) {
    const result = (tc.result ?? {}) as {
      ok?: boolean;
      download_id?: string;
      format?: "pdf" | "pptx" | "docx";
      filename?: string;
      downloads?: DocDownload[];
    };
    if (!result.ok) continue;

    // generate_business_document: múltiples descargas. generar_preliminar_factura
    // devuelve el PDF de la preliminar con la misma forma.
    if (
      (tc.name === "generate_business_document" || tc.name === "generar_preliminar_factura") &&
      Array.isArray(result.downloads)
    ) {
      for (const d of result.downloads) {
        if (!d.download_id || seen.has(d.download_id)) continue;
        seen.add(d.download_id);
        out.push({
          downloadId: d.download_id,
          format: d.format,
          filename: d.filename,
        });
      }
      continue;
    }

    // generate_document (legacy): single download
    if (tc.name === "generate_document" && result.download_id) {
      if (seen.has(result.download_id)) continue;
      seen.add(result.download_id);
      out.push({
        downloadId: result.download_id,
        format: result.format,
        filename: result.filename,
      });
    }
  }
  return out;
}

interface DetectedSlidePreview {
  previewId: string;
  baseName?: string;
}

/** Detecta tool_calls de generate_slide_preview en el mensaje. Cada uno se renderiza
 *  como un carrusel inline (SlidePreviewCard). */
function getToolCallSlidePreviews(message: ChatMessage): DetectedSlidePreview[] {
  if (!message.tool_calls) return [];
  const out: DetectedSlidePreview[] = [];
  const seen = new Set<string>();
  for (const tc of message.tool_calls) {
    if (tc.name !== "generate_slide_preview") continue;
    const result = (tc.result ?? {}) as {
      ok?: boolean;
      preview_id?: string;
      base_name?: string;
    };
    if (!result.ok || !result.preview_id) continue;
    if (seen.has(result.preview_id)) continue;
    seen.add(result.preview_id);
    out.push({
      previewId: result.preview_id,
      baseName: result.base_name,
    });
  }
  return out;
}

interface DetectedInvoice {
  invoiceId: number;
  sugerenciaCategoria?: string | null;
  notasOcr?: string | null;
}

/** Detecta tool_calls de `process_invoice`: cada uno renderiza una InvoiceChatCard
 *  con el resumen del comprobante + botones de acción (registrar / solo guardar). */
function getToolCallInvoices(message: ChatMessage): DetectedInvoice[] {
  if (!message.tool_calls) return [];
  const out: DetectedInvoice[] = [];
  const seen = new Set<number>();
  for (const tc of message.tool_calls) {
    if (tc.name !== "process_invoice") continue;
    const result = (tc.result ?? {}) as {
      ok?: boolean;
      invoice_id?: number;
      sugerencia_categoria?: string | null;
      notas_ocr?: string | null;
    };
    if (!result.ok || result.invoice_id == null) continue;
    if (seen.has(result.invoice_id)) continue;
    seen.add(result.invoice_id);
    out.push({
      invoiceId: result.invoice_id,
      sugerenciaCategoria: result.sugerencia_categoria,
      notasOcr: result.notas_ocr,
    });
  }
  return out;
}

/** Detecta tool_calls de `ask_report_format`: cada uno renderiza una tarjeta con
 *  los 3 botones de elección de formato (slides / documento formal / ambos). */
function getToolCallFormatChoices(message: ChatMessage): string[] {
  if (!message.tool_calls) return [];
  const out: string[] = [];
  for (const tc of message.tool_calls) {
    if (tc.name !== "ask_report_format") continue;
    const result = (tc.result ?? {}) as {
      ok?: boolean;
      kind?: string;
      topic?: string;
    };
    if (!result.ok || result.kind !== "format_choice") continue;
    out.push(result.topic || "el reporte");
  }
  return out;
}

/** Fallback: descargas detectadas en el texto. Solo aplica para mensajes viejos
 *  generados antes del refactor que NO tenían `tool_calls` poblado correctamente. */
function detectDownloadsFromText(content: string): DetectedDownload[] {
  const matches = Array.from(content.matchAll(DOWNLOAD_URL_RE));
  const seen = new Set<string>();
  const out: DetectedDownload[] = [];
  for (const m of matches) {
    const id = m[1];
    if (seen.has(id)) continue;
    seen.add(id);
    out.push({ downloadId: id });
  }
  return out;
}

/** Quita las URLs de descarga del texto + cualquier markdown link alucinado por el LLM.
 *  Si después de limpiar queda texto vacío, devolvemos null para que solo se renderice
 *  la download card. */
function cleanContent(content: string): string | null {
  const cleaned = content
    .replace(DOWNLOAD_URL_RE, "")
    .replace(HALLUCINATED_LINK_RE, "$1") // [aquí](sandbox:) → aquí
    .replace(/\s+([.,;:!?])/g, "$1") // limpiar espacios antes de signos
    .replace(/\n{3,}/g, "\n\n")
    .trim();
  return cleaned.length > 0 ? cleaned : null;
}

/** Lee los attachments del usuario que metimos como "tool_calls" especiales en el
 *  optimistic update (ver useChat.ts > sendMessage). */
function readUserAttachments(message: ChatMessage): Array<{
  kind?: string;
  file_id?: string;
  invoice_id?: number;
  display_name?: string;
}> {
  if (!message.tool_calls) return [];
  return message.tool_calls
    .filter((tc) => tc.name === "__attachment__")
    .map((tc) => {
      const args = tc.args as {
        file_id?: string;
        invoice_id?: number;
        kind?: string;
        display_name?: string;
      };
      return {
        kind: args.kind,
        file_id: args.file_id,
        invoice_id: args.invoice_id,
        display_name: args.display_name,
      };
    })
    .filter((a) => a.file_id || a.invoice_id != null);
}

export default function MessageBubble({
  message,
  onRequestSlideEdit,
  onSendMessage,
}: {
  message: ChatMessage;
  /** Cuando el usuario aprieta "Modificar" en una SlidePreviewCard. El chat
   *  page lo usa para focusear el input y pre-llenarlo. */
  onRequestSlideEdit?: (prompt: string) => void;
  /** Para tarjetas con quick-actions que envían un mensaje al chat (ej. los
   *  3 botones de elección de formato de reporte). */
  onSendMessage?: (text: string) => void;
}) {
  const isUser = message.role === "user";
  const isAssistant = message.role === "assistant";

  if (!isUser && !isAssistant) return null; // saltar system/tool

  // Prioridad: tool_calls (fuente estructurada) → texto (fallback para mensajes viejos).
  // Si hay match estructural, ignoramos el texto entero por seguridad.
  const downloadsFromTools = isAssistant ? getToolCallDownloads(message) : [];
  const downloadsFromText =
    isAssistant && downloadsFromTools.length === 0 && message.content
      ? detectDownloadsFromText(message.content)
      : [];
  const downloads = [...downloadsFromTools, ...downloadsFromText];
  const slidePreviews = isAssistant ? getToolCallSlidePreviews(message) : [];
  const invoiceCards = isAssistant ? getToolCallInvoices(message) : [];
  const formatChoices = isAssistant ? getToolCallFormatChoices(message) : [];
  // Siempre limpiamos URLs y links alucinados del texto cuando es del assistant,
  // incluso si no detectamos descarga (por si el LLM alucinó `[aquí](sandbox:)`
  // sin url real, eso queda feo en pantalla).
  const visibleContent = isAssistant && message.content
    ? cleanContent(message.content)
    : message.content;
  const userAttachments = isUser ? readUserAttachments(message) : [];

  // Para el assistant filtramos los "tool_calls" reales:
  //  - excluimos el marker de attachment (interno UI)
  //  - excluimos generate_slide_preview porque YA lo renderizamos abajo como
  //    SlidePreviewCard (carrusel) — mostrarlo también como tool-card sería redundante.
  //  - excluimos generate_document por la misma razón: la DownloadCard ya lo cubre.
  const realToolCalls =
    isAssistant && message.tool_calls
      ? message.tool_calls.filter(
          (tc) =>
            tc.name !== "__attachment__" &&
            tc.name !== "generate_slide_preview" &&
            tc.name !== "generate_document" &&
            tc.name !== "generate_business_document" &&
            // La preliminar de factura ya se muestra como DownloadCard (si salió bien).
            !(tc.name === "generar_preliminar_factura" && tc.result?.ok) &&
            // Las tools de facturas ya se renderizan como InvoiceChatCard.
            tc.name !== "process_invoice" &&
            tc.name !== "register_invoice_expense" &&
            tc.name !== "register_invoice_income" &&
            // La elección de formato se renderiza como ReportFormatCard.
            tc.name !== "ask_report_format",
        )
      : [];

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.26, ease: [0.2, 0.8, 0.2, 1] }}
      // min-w-0 permite que los flex children se encojan por debajo de su
      // min-content (necesario para que strings largos sin espacios respeten
      // max-w del bubble).
      //
      // Mobile: stack vertical. El avatar de Sia va ARRIBA del content para
      // que la respuesta use TODO el ancho del viewport. Con el layout flex
      // horizontal anterior el content area quedaba en ~220px tras restar
      // sidebar + padding + avatar + gap, demasiado angosto para tablas y
      // markdown largo.
      // Desktop (sm+): vuelve al layout row con el avatar a la izquierda.
      className={`flex flex-col sm:flex-row gap-2 sm:gap-3 min-w-0 ${
        isUser ? "items-end" : "items-start"
      } ${isUser ? "sm:justify-end" : "sm:justify-start"}`}
    >
      {/* Avatar Sia — solo para assistant. Esfera cristalina con anillo
          de agua/hielo girando (SiaOrb). Reemplazó al Sparkles original. */}
      {!isUser && (
        <div className="w-8 h-8 flex-none grid place-items-center sm:mt-0.5">
          <SiaOrb size={28} />
        </div>
      )}

      <div
        className={`w-full sm:w-auto max-w-full sm:max-w-[680px] min-w-0 flex flex-col gap-2 ${
          isUser ? "items-end" : "items-start sm:flex-1"
        }`}
      >
        {/* Adjuntos del usuario (chips arriba del bubble) */}
        {userAttachments.length > 0 && (
          <div className="flex flex-wrap gap-1.5 justify-end">
            {userAttachments.map((a) => {
              const isFactura = a.kind === "factura";
              return (
                <div
                  key={a.file_id ?? `inv-${a.invoice_id}`}
                  className="inline-flex items-center gap-1.5 px-2 py-1 rounded-md bg-brand-50 border border-brand-200 text-brand text-[12px] font-semibold max-w-[260px]"
                >
                  {isFactura ? (
                    <Receipt size={12} className="flex-none" />
                  ) : (
                    <FileText size={12} className="flex-none" />
                  )}
                  <span className="truncate">
                    {a.display_name ?? (isFactura ? "factura" : "documento.pdf")}
                  </span>
                </div>
              );
            })}
          </div>
        )}

        {/* Tool calls del assistant (excluyendo el marker de attachment) */}
        {isAssistant && realToolCalls.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {realToolCalls.map((tc, i) => (
              <ToolCallCard key={i} toolCall={tc} />
            ))}
          </div>
        )}

        {/* Texto del mensaje. Gemini-style:
             - USER: pill brand a la derecha con rounded-[18px] (sin border-radius corner cut)
             - ASSISTANT: FLAT — sin bg, sin border, sólo prose fluyendo. Más
               conversacional, menos "burbuja de chat".
            Markdown habilitado solo en assistant.
            max-w-full + [overflow-wrap:anywhere] + break-words = el bubble
            nunca puede exceder al padre (680px). Si llega contenido sin
            espacios (ej: dddddddd...), rompe en cualquier carácter. */}
        {visibleContent && (
          <div
            className={`max-w-full text-[14.5px] leading-relaxed break-words [overflow-wrap:anywhere] ${
              isUser
                ? "px-4 py-2.5 rounded-[18px] bg-brand text-white whitespace-pre-wrap shadow-glow-soft"
                : "text-fg-1 chat-markdown w-full"
            }`}
          >
            {isUser ? (
              visibleContent
            ) : (
              <ReactMarkdown
                // `remark-gfm` habilita: tablas, listas con tareas ([x]),
                // tachado (~~texto~~), autolinks. Las tablas son el caso
                // estrella — Sia las usa cuando compara cosas (ej. 3 SOAT).
                remarkPlugins={[remarkGfm]}
                components={{
                  // Sin nodos de bloque pesados (h1, blockquote, etc.) que rompen
                  // la estética del bubble — los aplanamos a párrafos.
                  h1: ({ children }) => <p className="font-bold">{children}</p>,
                  h2: ({ children }) => <p className="font-bold">{children}</p>,
                  h3: ({ children }) => <p className="font-bold">{children}</p>,
                  p: ({ children }) => <p className="mb-2 last:mb-0">{children}</p>,
                  ul: ({ children }) => (
                    <ul className="list-disc pl-5 my-1 space-y-0.5">{children}</ul>
                  ),
                  ol: ({ children }) => (
                    <ol className="list-decimal pl-5 my-1 space-y-0.5">{children}</ol>
                  ),
                  code: ({ children }) => (
                    <code className="px-1 py-0.5 rounded bg-bg text-[0.85em] font-mono">
                      {children}
                    </code>
                  ),
                  a: ({ children, href }) => (
                    <a
                      href={href}
                      target="_blank"
                      rel="noreferrer"
                      className="text-brand underline"
                    >
                      {children}
                    </a>
                  ),
                  // Tabla: la envolvemos en un div con overflow-x para que en
                  // bubbles angostos el usuario pueda scrollear horizontalmente
                  // si la tabla es más ancha que el contenedor.
                  table: ({ children }) => (
                    <div className="my-2 -mx-1 overflow-x-auto">
                      <table className="text-[12.5px] border-collapse w-full">
                        {children}
                      </table>
                    </div>
                  ),
                  thead: ({ children }) => (
                    <thead className="bg-bg-deep">{children}</thead>
                  ),
                  tbody: ({ children }) => <tbody>{children}</tbody>,
                  tr: ({ children }) => (
                    <tr className="border-b border-line last:border-b-0">
                      {children}
                    </tr>
                  ),
                  th: ({ children }) => (
                    <th className="text-left font-bold px-2.5 py-1.5 border-b border-line text-fg-1 whitespace-nowrap">
                      {children}
                    </th>
                  ),
                  td: ({ children }) => (
                    <td className="px-2.5 py-1.5 text-fg-1 align-top">
                      {children}
                    </td>
                  ),
                  // GFM strikethrough — útil para "vencido" o cosas marcadas.
                  del: ({ children }) => (
                    <del className="text-fg-3">{children}</del>
                  ),
                }}
              >
                {visibleContent}
              </ReactMarkdown>
            )}
          </div>
        )}

        {/* Slide previews (modo Slides — carrusel inline con menú 3 puntos) */}
        {slidePreviews.length > 0 && (
          <div className="flex flex-col gap-3 w-full max-w-full min-w-0">
            {slidePreviews.map((p) => (
              <SlidePreviewCard
                key={p.previewId}
                previewId={p.previewId}
                baseName={p.baseName}
                onRequestEdit={(prompt) => onRequestSlideEdit?.(prompt)}
              />
            ))}
          </div>
        )}

        {/* Tarjetas de factura (cuando Sia procesó un comprobante) */}
        {invoiceCards.length > 0 && (
          <div className="flex flex-col gap-3 w-full max-w-full min-w-0">
            {invoiceCards.map((inv) => (
              <InvoiceChatCard
                key={inv.invoiceId}
                invoiceId={inv.invoiceId}
                sugerenciaCategoria={inv.sugerenciaCategoria}
                notasOcr={inv.notasOcr}
              />
            ))}
          </div>
        )}

        {/* Tarjeta de elección de formato (cuando Sia pidió aclaración: slides
            / documento formal / ambos). Se deshabilita si ya hay tool_calls
            posteriores en el mensaje, asumiendo que ya se decidió. */}
        {formatChoices.length > 0 && (
          <div className="flex flex-col gap-3 w-full max-w-full min-w-0">
            {formatChoices.map((topic, i) => (
              <ReportFormatCard
                key={`${topic}-${i}`}
                topic={topic}
                onChoose={(text) => onSendMessage?.(text)}
              />
            ))}
          </div>
        )}

        {/* Download cards (cuando el assistant generó un documento) */}
        {downloads.length > 0 && (
          <div className="flex flex-col gap-1.5 w-full max-w-full min-w-0">
            {downloads.map((d) => (
              <DownloadCard
                key={d.downloadId}
                downloadId={d.downloadId}
                format={d.format}
                filename={d.filename}
              />
            ))}
          </div>
        )}
      </div>

      {/* User: sin avatar — Gemini-style. La pill brand a la derecha es suficiente
          indicador visual. Esto da más respiro y prose-like flow al chat. */}
    </motion.div>
  );
}

/** Card visual para descargar un documento generado por el agente. */
function DownloadCard({
  downloadId,
  format,
  filename,
}: {
  downloadId: string;
  format?: "pdf" | "pptx" | "docx";
  filename?: string;
}) {
  const url = `/api/documents/${downloadId}/download`;
  const isPptx = format === "pptx";
  const isDocx = format === "docx";
  // PPTX y DOCX comparten icono de hoja con líneas (FileSpreadsheet queda más
  // distintivo que FileText). PDF se queda con FileText.
  const Icon = isPptx || isDocx ? FileSpreadsheet : FileText;
  const formatLabel =
    isPptx ? "PPTX editable"
    : isDocx ? "DOCX editable"
    : format === "pdf" ? "PDF"
    : "Documento";
  const title = filename || `${formatLabel} generado por Sia`;
  return (
    <a
      href={url}
      target="_blank"
      rel="noreferrer"
      className="pressable flex items-center gap-3 w-full max-w-full px-3.5 py-3 rounded-[14px] bg-surface border border-line shadow-1 hover:border-brand/40 hover:shadow-glow-soft transition-all duration-200 group"
    >
      <div className="w-11 h-11 flex-none grid place-items-center rounded-md bg-brand-50 border border-brand/10 text-brand">
        <Icon size={20} />
      </div>
      <div className="min-w-0 flex-1">
        <div className="text-[13.5px] font-bold text-ink truncate">{title}</div>
        <div className="text-[11px] text-fg-3 truncate mt-0.5">
          Toca para descargar · expira en 24 h
        </div>
      </div>
      <div className="text-brand group-hover:translate-x-1 transition-transform flex-none">
        <Download size={18} strokeWidth={2.3} />
      </div>
    </a>
  );
}
