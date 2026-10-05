/** Modal de detalle de documento: preview + edit + delete (Fase 10.2). */
import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Download,
  ExternalLink,
  Loader2,
  Pencil,
  Receipt,
  Save,
  Trash2,
  X,
} from "lucide-react";
import { api, apiErrorMessage } from "@/lib/api";
import type { Bus, Folder, LibraryDocument } from "@/lib/types";
import { Button, IconButton, ModalShell } from "@/components/ui";
import Tooltip from "@/components/Tooltip";
import DocumentScopeFields, {
  type ScopeFieldsValue,
} from "./DocumentScopeFields";
import {
  expiryBadge,
  formatDate,
  formatFileSize,
  iconForExtension,
  isImageExtension,
  isPdfExtension,
} from "./shared";

/** Extensiones que el módulo Facturas sabe leer (foto, PDF o XML). Coinciden
 * con `is_invoice_compatible` del backend (`services/reclassify.py`). */
const INVOICE_COMPATIBLE_EXTS = new Set([
  "pdf", "jpg", "jpeg", "png", "webp", "heic", "xml",
]);

export default function DocumentDetailModal({
  document,
  folders,
  buses,
  onClose,
}: {
  document: LibraryDocument;
  folders: Folder[];
  buses: Bus[];
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);

  const [name, setName] = useState(document.name);
  const [description, setDescription] = useState(document.description ?? "");
  const [folderId, setFolderId] = useState<number | null>(document.folder_id);
  const [fechaVenc, setFechaVenc] = useState<string>(
    document.fecha_vencimiento ?? ""
  );
  const [scopeValue, setScopeValue] = useState<ScopeFieldsValue>({
    scope: document.scope,
    bus_id: document.bus_id,
    bus_ids: document.buses.map((b) => b.bus_id),
  });
  const [error, setError] = useState<string | null>(null);

  const busesById = useMemo(() => {
    const map = new Map<number, Bus>();
    buses.forEach((b) => map.set(b.id, b));
    return map;
  }, [buses]);

  const folderName = useMemo(() => {
    if (document.folder_id == null) return "Raíz";
    return folders.find((f) => f.id === document.folder_id)?.name ?? "—";
  }, [folders, document.folder_id]);

  const saveMutation = useMutation({
    mutationFn: () =>
      api.updateDocument(document.id, {
        name: name.trim(),
        description: description.trim() || null,
        folder_id: folderId,
        fecha_vencimiento: fechaVenc || null,
        scope: scopeValue.scope,
        bus_id: scopeValue.scope === "un_bus" ? scopeValue.bus_id : null,
        bus_ids:
          scopeValue.scope === "varios_buses" ? scopeValue.bus_ids : null,
      }),
    onSuccess: () => {
      setEditing(false);
      setError(null);
      queryClient.invalidateQueries({ queryKey: ["library", "documents"] });
      queryClient.invalidateQueries({ queryKey: ["library", "document", document.id] });
    },
    onError: (e: Error) => setError(e.message),
  });

  const deleteMutation = useMutation({
    mutationFn: () => api.deleteDocument(document.id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["library", "documents"] });
      onClose();
    },
    onError: (e: Error) => setError(e.message),
  });

  const handleDelete = () => {
    if (
      !window.confirm(
        `¿Eliminar "${document.name}"? Esta acción no se puede deshacer.`
      )
    ) {
      return;
    }
    deleteMutation.mutate();
  };

  // ─── Mover a Facturas ───
  // El backend copia el archivo, lee el comprobante (OCR, unos segundos) y
  // borra el documento. Si ya estaba en Facturas, no mueve nada y avisa.
  const navigate = useNavigate();
  const [notice, setNotice] = useState<string | null>(null);
  const canMoveToInvoices = INVOICE_COMPATIBLE_EXTS.has(
    document.file_extension.toLowerCase()
  );

  const goToInvoices = () => {
    queryClient.invalidateQueries({ queryKey: ["library", "documents"] });
    queryClient.invalidateQueries({ queryKey: ["invoices"] });
    // Los avisos de vencimiento del documento se borran con él.
    queryClient.invalidateQueries({ queryKey: ["notifications"] });
    queryClient.invalidateQueries({ queryKey: ["notification-counts"] });
    onClose();
    navigate("/invoices");
  };

  const moveMutation = useMutation({
    mutationFn: async () => {
      const res = await api.moveDocumentToInvoices(document.id);
      if (res.invoice == null && res.duplicate_of) {
        // Ya estaba en Facturas: el documento sigue acá. Preguntamos si
        // quitarlo de Documentos para no tenerlo dos veces.
        if (!window.confirm("Ya está en Facturas. ¿Quitarlo de Documentos?")) {
          return "kept" as const;
        }
        // El backend lo quita de Documentos y guarda su vencimiento, carpeta
        // y buses en esa factura (un DELETE los perdía para siempre).
        await api.moveDocumentToInvoices(document.id, false, true);
      }
      return "moved" as const;
    },
    onSuccess: (outcome) => {
      if (outcome === "kept") {
        setNotice("No se movió nada: este archivo ya está en Facturas.");
        return;
      }
      goToInvoices();
    },
    onError: (e: Error) => setError(apiErrorMessage(e)),
  });

  const handleMoveToInvoices = () => {
    // Si tiene vencimiento, avisamos que el aviso se pausa mientras esté en
    // Facturas (el backend lo guarda y lo restaura si vuelve a Documentos).
    const vencNote = document.fecha_vencimiento
      ? " Mientras esté en Facturas no recibirás el aviso de vencimiento; si lo devuelves a Documentos, se recupera."
      : "";
    if (
      !window.confirm(
        `¿Mover “${document.name}” a Facturas? Se leerán los datos del comprobante y saldrá de Documentos.${vencNote}`
      )
    ) {
      return;
    }
    setError(null);
    setNotice(null);
    moveMutation.mutate();
  };

  const fileUrl = api.documentFileUrl(document.id);
  const badge = expiryBadge(document.fecha_vencimiento);
  const { Icon, color } = iconForExtension(document.file_extension);

  /**
   * Descarga el archivo SIN navegar a la URL del endpoint.
   *
   * Problema con un `<a href={url} download="...">` clásico: el backend sirve
   * con `Content-Disposition: inline` para que el preview funcione en el
   * iframe, y eso anula el atributo `download` del browser → el browser
   * navega al endpoint y reemplaza la ventana actual (queda en blanco o
   * mostrando el PDF).
   *
   * Solución: hacemos `fetch` → Blob → creamos un `<a>` temporal en memoria
   * con `download` y disparamos click programáticamente. Eso fuerza el "save
   * as" del browser sin tocar la ventana actual.
   */
  const [downloading, setDownloading] = useState(false);
  const handleDownload = async () => {
    if (downloading) return;
    setDownloading(true);
    try {
      const res = await fetch(fileUrl, { credentials: "include" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const blob = await res.blob();
      const objectUrl = URL.createObjectURL(blob);
      const a = window.document.createElement("a");
      a.href = objectUrl;
      a.download = document.original_filename || document.name;
      window.document.body.appendChild(a);
      a.click();
      window.document.body.removeChild(a);
      // Revocamos después de un tick para que el browser arranque el guardado
      setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    } catch (e) {
      setError(`No se pudo descargar el archivo: ${(e as Error).message}`);
    } finally {
      setDownloading(false);
    }
  };

  /**
   * Abre el archivo en una pestaña nueva sin reemplazar la ventana actual.
   * Usamos `window.open(..., '_blank')` en lugar de `<a target="_blank">`
   * porque algunos browsers / configs no honran el target cuando el backend
   * manda `Content-Disposition: inline`.
   */
  const handleOpenInNewTab = () => {
    window.open(fileUrl, "_blank", "noopener,noreferrer");
  };

  // Mientras se mueve a Facturas (OCR, 5-15 s) no se cierra: si no, al
  // terminar aparecería un confirm o una navegación "de la nada".
  const guardedClose = () => {
    if (moveMutation.isPending) return;
    onClose();
  };

  return (
    <ModalShell open={true} onClose={guardedClose} zIndex={50}>
      {/* Modal responsive (Fase 13.4.J):
            - En desktop: 1000px ancho × 90vh alto, body split preview/meta.
            - En mobile: ocupa casi todo el viewport (95vw × 95vh) y el body
              pasa a COLUMN: preview arriba (con altura limitada), panel meta
              abajo scrolleable. Sin esto, el panel fijo de 360px aplastaba
              el preview a unos píxeles. */}
      <div className="relative w-[1000px] max-w-[97vw] h-[90vh] max-h-[95vh] bg-surface rounded-[18px] border border-line shadow-2 flex flex-col overflow-hidden">
        {/* Header — padding más compacto en mobile */}
        <div className="flex items-center justify-between p-3 sm:p-4 border-b border-line/40 gap-2">
          <div className="flex items-center gap-2 sm:gap-3 min-w-0 flex-1">
            <Icon size={20} className={`${color} flex-none`} />
            <div className="min-w-0">
              <div className="text-sm sm:text-base font-bold text-fg-1 truncate">
                {document.name}
              </div>
              <div className="text-[11px] sm:text-xs text-fg-3 mt-0.5 flex items-center gap-1.5 sm:gap-2 flex-wrap">
                <span className="font-mono uppercase">
                  {document.file_extension}
                </span>
                <span className="text-line-2">·</span>
                <span>{formatFileSize(document.file_size_bytes)}</span>
                <span className="text-line-2 hidden sm:inline">·</span>
                <span className="hidden sm:inline">
                  Subido {formatDate(document.fecha_subida)}
                </span>
                {badge && (
                  <>
                    <span className="text-line-2">·</span>
                    <span
                      className={`px-1.5 sm:px-2 py-0.5 rounded-pill text-[10px] sm:text-[11px] font-bold whitespace-nowrap ${badge.tone}`}
                    >
                      {badge.fullLabel}
                    </span>
                  </>
                )}
              </div>
            </div>
          </div>
          {/* Botones de acción del header — más compactos en mobile.
              "Abrir en pestaña nueva" se oculta en mobile porque ahí el
              tap en el preview ya hace algo similar y no es prioritario. */}
          <div className="flex items-center gap-1.5 sm:gap-2 flex-none">
            <Tooltip label="Descargar archivo" side="bottom">
              <button
                type="button"
                onClick={handleDownload}
                disabled={downloading}
                className="pressable inline-flex items-center justify-center w-9 h-9 sm:w-10 sm:h-10 rounded-md border border-line bg-surface hover:bg-surface-2 disabled:opacity-50 text-fg-2 transition-colors"
                aria-label="Descargar archivo"
              >
                {downloading ? (
                  <Loader2 size={15} className="animate-spin" />
                ) : (
                  <Download size={15} />
                )}
              </button>
            </Tooltip>
            <Tooltip label="Abrir en pestaña nueva (preview en grande)" side="bottom">
              <button
                type="button"
                onClick={handleOpenInNewTab}
                className="pressable hidden sm:inline-flex items-center justify-center w-10 h-10 rounded-md border border-line bg-surface hover:bg-surface-2 text-fg-2 transition-colors"
                aria-label="Abrir en pestaña nueva"
              >
                <ExternalLink size={16} />
              </button>
            </Tooltip>
            <Tooltip label="Cerrar" side="bottom">
              <IconButton icon={<X size={17} />} onClick={guardedClose} ariaLabel="Cerrar" />
            </Tooltip>
          </div>
        </div>

        {/* Body: split preview + meta en md+, stacked en mobile. */}
        <div className="flex-1 flex flex-col md:flex-row min-h-0">
          {/* Preview — en mobile altura limitada (50% del modal) para dejar
              espacio al panel meta abajo. En md+ flex-1 del row. */}
          <div className="bg-bg-deep p-3 sm:p-4 overflow-auto grid place-items-center basis-[50%] md:basis-auto md:flex-1 min-h-0 border-b md:border-b-0 border-line/40">
            <DocumentPreview
              documentId={document.id}
              extension={document.file_extension}
              fileUrl={fileUrl}
              updatedAt={document.updated_at}
              name={document.name}
            />
          </div>

          {/* Side panel — en mobile w-full debajo del preview, en md+ 360px
              al lado derecho. Border-l solo aplica en md+. */}
          <div className="w-full md:w-[360px] md:flex-none md:border-l border-line overflow-auto p-4 sm:p-5 flex flex-col gap-4 min-h-0 flex-1 md:flex-none">
            {!editing ? (
              <ReadOnlyMeta
                document={document}
                folderName={folderName}
                busesById={busesById}
                onEdit={() => setEditing(true)}
                onDelete={handleDelete}
                deletePending={deleteMutation.isPending}
                onMoveToInvoices={canMoveToInvoices ? handleMoveToInvoices : null}
                movePending={moveMutation.isPending}
              />
            ) : (
              <EditForm
                name={name}
                setName={setName}
                description={description}
                setDescription={setDescription}
                folderId={folderId}
                setFolderId={setFolderId}
                folders={folders}
                fechaVenc={fechaVenc}
                setFechaVenc={setFechaVenc}
                scopeValue={scopeValue}
                setScopeValue={setScopeValue}
                buses={buses}
                onCancel={() => {
                  setEditing(false);
                  setError(null);
                  // Reset al original
                  setName(document.name);
                  setDescription(document.description ?? "");
                  setFolderId(document.folder_id);
                  setFechaVenc(document.fecha_vencimiento ?? "");
                  setScopeValue({
                    scope: document.scope,
                    bus_id: document.bus_id,
                    bus_ids: document.buses.map((b) => b.bus_id),
                  });
                }}
                onSave={() => saveMutation.mutate()}
                savePending={saveMutation.isPending}
              />
            )}

            {error && (
              <div className="bg-not-worked-bg/60 border border-not-worked/30 text-not-worked-strong rounded-md p-3 text-[13px]">
                {error}
              </div>
            )}
            {notice && (
              <div className="bg-surface-2 border border-line rounded-md p-3 text-[13px] text-fg-2">
                {notice}
              </div>
            )}
          </div>
        </div>
      </div>
    </ModalShell>
  );
}

/** Extensiones Office que convertimos a PDF con LibreOffice para preview.
 * Coinciden con `PDF_CONVERTIBLE_EXTS` del backend
 * (`services/document_previews.py`). */
const PDF_CONVERTIBLE_EXTS = new Set([
  "docx", "doc", "odt", "rtf",
  "xlsx", "xls", "xlsm", "ods", "csv",
  "pptx", "ppt", "odp",
]);

/** Extensiones donde el texto extraído ya alcanza como preview (no hay nada
 * visual que renderizar). */
const TEXT_PREVIEW_EXTS = new Set(["xml", "txt", "json"]);

function DocumentPreview({
  documentId,
  extension,
  fileUrl,
  updatedAt,
  name,
}: {
  documentId: number;
  extension: string;
  fileUrl: string;
  /** ISO timestamp del documento. Lo usamos como cache-buster en las URLs
   * para que cuando el doc se reemplaza (mismo id, archivo nuevo) las caches
   * del navegador + react-query se invaliden automáticamente. */
  updatedAt: string;
  name: string;
}) {
  const ext = extension.toLowerCase();
  // Cache-buster: query param que cambia cada vez que `updated_at` cambia.
  const cacheBuster = `v=${encodeURIComponent(updatedAt)}`;

  if (isImageExtension(ext)) {
    return (
      <img
        src={`${fileUrl}?${cacheBuster}`}
        alt={name}
        className="max-w-full max-h-full object-contain bg-white rounded-md shadow-1"
      />
    );
  }
  if (isPdfExtension(ext)) {
    // `#view=FitH&toolbar=1` mejora el render inicial; cookies van solas porque
    // es same-origin (vite proxy).
    return (
      <iframe
        src={`${fileUrl}?${cacheBuster}#view=FitH&toolbar=1`}
        title={name}
        className="w-full h-full min-h-[500px] bg-white rounded-md shadow-1"
      />
    );
  }
  if (PDF_CONVERTIBLE_EXTS.has(ext)) {
    return (
      <ConvertedPdfPreview
        documentId={documentId}
        extension={ext}
        updatedAt={updatedAt}
        name={name}
      />
    );
  }
  if (TEXT_PREVIEW_EXTS.has(ext)) {
    return (
      <TextPreview documentId={documentId} extension={ext} updatedAt={updatedAt} />
    );
  }

  const { Icon, color } = iconForExtension(ext);
  return (
    <div className="text-center flex flex-col items-center gap-3 p-8">
      <Icon size={60} className={color} />
      <div className="text-sm text-fg-2 max-w-xs">
        No tenemos preview para archivos <span className="font-mono uppercase">.{ext}</span>.
        Descarga o abre en una pestaña nueva.
      </div>
    </div>
  );
}

/** Preview de DOCX/XLSX/PPTX/etc — el backend convierte a PDF con LibreOffice.
 *
 * Estrategia:
 *   1. `useQuery` hace un GET al endpoint para verificar que devuelva 200 OK
 *      (dispara la conversión si no estaba cacheada). El cuerpo se descarta —
 *      solo nos importa el status code.
 *   2. Si 200 → el iframe usa la URL del endpoint directamente. El browser
 *      cachea la respuesta vía `Cache-Control: private, max-age=600` que
 *      setea el backend, así que no hay doble round-trip real.
 *   3. Si 4xx/5xx → fallback al `TextPreview`.
 *
 * Usamos URL del endpoint (no blob URL) para que react-query pueda cachear el
 * "ok" entre aperturas sin que el iframe quede apuntando a un blob revocado. */
function ConvertedPdfPreview({
  documentId,
  extension,
  updatedAt,
  name,
}: {
  documentId: number;
  extension: string;
  /** Cache-buster: si el doc se reemplazó (mismo id, archivo nuevo) cambia
   * y dispara refetch + reload del iframe. */
  updatedAt: string;
  name: string;
}) {
  const base = api.documentPreviewPdfUrl(documentId);
  const pdfUrl = `${base}?v=${encodeURIComponent(updatedAt)}`;

  const query = useQuery({
    queryKey: ["library", "document", documentId, "preview-pdf", updatedAt],
    queryFn: async () => {
      const res = await fetch(pdfUrl, { credentials: "include" });
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}`);
      }
      // Consumimos el body para que entre en la cache HTTP del browser; el
      // iframe lo va a reusar sin pegarle al server.
      await res.blob();
      return true;
    },
    staleTime: 5 * 60 * 1000,
    retry: false,
  });

  if (query.isLoading || query.isPending) {
    return (
      <div className="text-sm text-fg-3 p-8 flex flex-col items-center gap-3">
        <Loader2 size={24} className="animate-spin" />
        <div className="text-center">
          Generando vista previa…
          <div className="text-[11px] text-fg-3 mt-1">
            La primera vez puede tardar unos segundos.
          </div>
        </div>
      </div>
    );
  }

  if (query.error) {
    // Fallback: mostrar el texto extraído (al menos algo útil).
    return (
      <div className="w-full h-full flex flex-col gap-2">
        <div className="text-[11px] text-warn px-3 py-1.5 bg-warn-bg rounded-md">
          No pudimos generar la vista previa visual; mostramos el texto extraído.
        </div>
        <div className="flex-1 min-h-0">
          <TextPreview
            documentId={documentId}
            extension={extension}
            updatedAt={updatedAt}
          />
        </div>
      </div>
    );
  }

  return (
    <iframe
      src={`${pdfUrl}#view=FitH&toolbar=1`}
      title={name}
      className="w-full h-full min-h-[500px] bg-white rounded-md shadow-1"
    />
  );
}

/** Preview de DOCX/XLSX/PPTX/XML/TXT — muestra el texto extraído (cacheado en
 * BD al subir, ver `documents_storage.extract_text_from_document`).
 *
 * No es un render visual del documento (eso requeriría LibreOffice o un viewer
 * tipo Office Online), pero alcanza para que el usuario CONFIRME que es el
 * archivo que esperaba y para que Sia tenga el mismo texto disponible. */
function TextPreview({
  documentId,
  extension,
  updatedAt,
}: {
  documentId: number;
  extension: string;
  /** Cache-buster: si cambia, react-query refetchea el texto extraído. */
  updatedAt: string;
}) {
  const textQuery = useQuery({
    queryKey: ["library", "document", documentId, "text", updatedAt],
    queryFn: () => api.documentText(documentId),
    staleTime: 60_000,
  });

  if (textQuery.isLoading) {
    return (
      <div className="text-sm text-fg-3 p-8 flex items-center gap-2">
        <Loader2 size={16} className="animate-spin" />
        Cargando contenido…
      </div>
    );
  }
  if (textQuery.error) {
    return (
      <div className="text-sm text-not-worked-strong p-8">
        No se pudo cargar el texto: {(textQuery.error as Error).message}
      </div>
    );
  }
  const text = textQuery.data?.text;
  if (!text || !text.trim()) {
    const { Icon, color } = iconForExtension(extension);
    return (
      <div className="text-center flex flex-col items-center gap-3 p-8">
        <Icon size={60} className={color} />
        <div className="text-sm text-fg-2 max-w-xs">
          No pudimos extraer texto de este archivo. Descárgalo para verlo en su
          aplicación original.
        </div>
      </div>
    );
  }

  return (
    <div className="w-full h-full bg-white rounded-md shadow-1 overflow-auto p-5">
      <div className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-3">
        Vista de texto · <span className="font-mono">.{extension}</span> · no es
        el render visual original
      </div>
      <pre className="text-[13px] text-fg-1 font-mono whitespace-pre-wrap leading-relaxed break-words">
        {text}
      </pre>
    </div>
  );
}

function ReadOnlyMeta({
  document,
  folderName,
  busesById,
  onEdit,
  onDelete,
  deletePending,
  onMoveToInvoices,
  movePending,
}: {
  document: LibraryDocument;
  folderName: string;
  busesById: Map<number, Bus>;
  onEdit: () => void;
  onDelete: () => void;
  deletePending: boolean;
  /** null = el archivo no se puede pasar a Facturas (DOCX, XLSX…). */
  onMoveToInvoices: (() => void) | null;
  movePending: boolean;
}) {
  let busesLabel: string | null = null;
  if (document.scope === "todos_los_buses") {
    busesLabel = "Todos los buses";
  } else if (document.scope === "un_bus" && document.bus_id != null) {
    const b = busesById.get(document.bus_id);
    busesLabel = b ? `${b.alias} (${b.placa})` : `bus #${document.bus_id}`;
  } else if (document.scope === "varios_buses") {
    busesLabel = document.buses
      .map((bs) => {
        const b = busesById.get(bs.bus_id);
        return b ? b.alias : bs.alias ?? `bus #${bs.bus_id}`;
      })
      .join(", ");
  }

  return (
    <>
      <div className="flex flex-col gap-4 text-sm">
        <MetaField label="Carpeta" value={folderName} />
        <MetaField
          label="Vencimiento"
          value={formatDate(document.fecha_vencimiento ?? null)}
        />
        <MetaField label="Alcance" value={document.scope.replace(/_/g, " ")} />
        {busesLabel && <MetaField label="Buses" value={busesLabel} />}
        {document.description && (
          <MetaField label="Descripción" value={document.description} multiline />
        )}
        <MetaField
          label="Archivo original"
          value={document.original_filename}
          mono
        />
      </div>

      <div className="mt-auto flex flex-col gap-2 pt-4 border-t border-line">
        <Button
          variant="secondary"
          icon={<Pencil size={14} />}
          onClick={onEdit}
          className="w-full justify-center"
        >
          Editar datos
        </Button>
        {onMoveToInvoices && (
          <Button
            variant="secondary"
            icon={
              movePending ? (
                <Loader2 size={14} className="animate-spin" />
              ) : (
                <Receipt size={14} />
              )
            }
            onClick={onMoveToInvoices}
            disabled={movePending || deletePending}
            className="w-full justify-center"
          >
            {movePending ? "Moviendo a Facturas…" : "Mover a Facturas"}
          </Button>
        )}
        <button
          type="button"
          onClick={onDelete}
          disabled={deletePending || movePending}
          className="inline-flex items-center justify-center gap-2 px-4 h-10 rounded-md font-semibold text-sm text-not-worked-strong hover:bg-not-worked-bg disabled:opacity-40 transition-colors"
        >
          {deletePending ? (
            <Loader2 size={14} className="animate-spin" />
          ) : (
            <Trash2 size={14} />
          )}
          Eliminar documento
        </button>
      </div>
    </>
  );
}

function MetaField({
  label,
  value,
  multiline = false,
  mono = false,
}: {
  label: string;
  value: string;
  multiline?: boolean;
  mono?: boolean;
}) {
  return (
    <div>
      <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-1">
        {label}
      </div>
      <div
        className={`text-sm text-fg-1 ${mono ? "font-mono" : ""} ${
          multiline ? "whitespace-pre-line" : "break-words"
        }`}
      >
        {value}
      </div>
    </div>
  );
}

function EditForm({
  name,
  setName,
  description,
  setDescription,
  folderId,
  setFolderId,
  folders,
  fechaVenc,
  setFechaVenc,
  scopeValue,
  setScopeValue,
  buses,
  onCancel,
  onSave,
  savePending,
}: {
  name: string;
  setName: (v: string) => void;
  description: string;
  setDescription: (v: string) => void;
  folderId: number | null;
  setFolderId: (v: number | null) => void;
  folders: Folder[];
  fechaVenc: string;
  setFechaVenc: (v: string) => void;
  scopeValue: ScopeFieldsValue;
  setScopeValue: (v: ScopeFieldsValue) => void;
  buses: Bus[];
  onCancel: () => void;
  onSave: () => void;
  savePending: boolean;
}) {
  const canSave =
    name.trim().length > 0 &&
    !savePending &&
    (scopeValue.scope !== "un_bus" || scopeValue.bus_id != null) &&
    (scopeValue.scope !== "varios_buses" || scopeValue.bus_ids.length >= 2);

  return (
    <>
      <div className="flex flex-col gap-3">
        <div className="flex flex-col gap-1">
          <label className="text-xs font-bold text-fg-2 uppercase tracking-[0.06em]">
            Nombre
          </label>
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="px-3 h-10 text-sm rounded-md border border-line bg-surface text-fg-1 focus:outline-none focus:border-brand"
          />
        </div>

        <div className="flex flex-col gap-1">
          <label className="text-xs font-bold text-fg-2 uppercase tracking-[0.06em]">
            Descripción
          </label>
          <textarea
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            rows={3}
            className="px-3 py-2 text-sm rounded-md border border-line bg-surface text-fg-1 focus:outline-none focus:border-brand resize-none"
          />
        </div>

        <div className="flex flex-col gap-1">
          <label className="text-xs font-bold text-fg-2 uppercase tracking-[0.06em]">
            Carpeta
          </label>
          <select
            value={folderId ?? ""}
            onChange={(e) =>
              setFolderId(e.target.value === "" ? null : Number(e.target.value))
            }
            className="px-3 h-10 text-sm rounded-md border border-line bg-surface text-fg-1 focus:outline-none focus:border-brand"
          >
            <option value="">— Raíz —</option>
            {folders.map((f) => (
              <option key={f.id} value={f.id}>
                {f.name}
              </option>
            ))}
          </select>
        </div>

        <div className="flex flex-col gap-1">
          <label className="text-xs font-bold text-fg-2 uppercase tracking-[0.06em]">
            Vencimiento
          </label>
          <input
            type="date"
            value={fechaVenc}
            onChange={(e) => setFechaVenc(e.target.value)}
            className="px-3 h-10 text-sm rounded-md border border-line bg-surface text-fg-1 focus:outline-none focus:border-brand"
          />
        </div>

        <DocumentScopeFields
          value={scopeValue}
          onChange={setScopeValue}
          buses={buses}
        />
      </div>

      <div className="mt-auto flex gap-2 pt-4 border-t border-line">
        <Button
          variant="secondary"
          onClick={onCancel}
          className="flex-1 justify-center"
        >
          Cancelar
        </Button>
        <Button
          variant="primary"
          icon={
            savePending ? (
              <Loader2 size={14} className="animate-spin" />
            ) : (
              <Save size={14} />
            )
          }
          disabled={!canSave}
          onClick={onSave}
          className="flex-1 justify-center"
        >
          Guardar
        </Button>
      </div>
    </>
  );
}
