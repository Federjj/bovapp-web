/**
 * Card de preview de slides para el modo Slides del chat.
 *
 * Se renderiza cuando un mensaje del assistant tiene un tool_call
 * `generate_slide_preview` exitoso. Muestra:
 *  - Carrusel con cada slide en un <iframe> que carga el HTML real renderizado
 *    desde GET /api/slide-previews/{id}/slides/{n}.
 *  - Navegación con flechas + indicador de slide actual.
 *  - Menú "..." con 3 opciones:
 *     1. Descargar PDF
 *     2. Descargar PPTX editable
 *     3. Realizar modificaciones (focusea el input del chat con un prefill)
 *
 * El preview vive 1h en el backend (TTL). Si expira, los iframes muestran error
 * 404 y los botones de descarga también fallan — mostramos un mensaje claro.
 */
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  Check,
  ChevronLeft,
  ChevronRight,
  Copy,
  Download,
  FileSpreadsheet,
  FileText,
  Link2,
  Loader2,
  Mail,
  Maximize2,
  MessageCircle,
  MoreVertical,
  Pencil,
  Share2,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import type { ShareLink, SlidePreviewMeta } from "@/lib/types";

const SLIDE_W = 1280;
const SLIDE_H = 720;
// Tamaño MÁXIMO del preview en el chat. En mobile el wrapper mide su ancho
// real y escala dinámicamente — así no se sale del viewport. El alto se
// mantiene proporcional 16:9 vía `aspect-ratio` CSS.
const PREVIEW_MAX_W = 560;

export interface SlidePreviewCardProps {
  previewId: string;
  /** Hint del backend para mostrar el nombre del archivo descargado. */
  baseName?: string;
  /** Callback que el chat usa para focusear el input y pre-llenar con un prompt
   *  cuando el usuario pide "Realizar modificaciones". */
  onRequestEdit: (prompt: string) => void;
}

export default function SlidePreviewCard({
  previewId,
  baseName,
  onRequestEdit,
}: SlidePreviewCardProps) {
  const [meta, setMeta] = useState<SlidePreviewMeta | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [activeIndex, setActiveIndex] = useState(0);
  const [menuOpen, setMenuOpen] = useState(false);
  const [downloadingFmt, setDownloadingFmt] = useState<"pdf" | "pptx" | null>(null);
  const [fullscreen, setFullscreen] = useState(false);
  const [shareOpen, setShareOpen] = useState(false);
  // Ref al wrapper completo (botón + menú) — usado para "click fuera" cierra menú.
  // Antes solo refeaba al botón, pero los menu items son siblings absolute-positioned
  // y el listener mousedown disparaba ANTES del click del item, cerrando el menú
  // y haciendo que el click se perdiera (item desmontado).
  const menuWrapperRef = useRef<HTMLDivElement>(null);

  // Ref + estado del ancho real del preview (responsive). En mobile el
  // viewport puede ser <360px, así que el preview 560px fijo se salía.
  // Medimos con ResizeObserver y aplicamos el scale del iframe SLIDE_W →
  // ancho real disponible para que el slide se vea completo siempre.
  const previewWrapperRef = useRef<HTMLDivElement>(null);
  const [previewWidth, setPreviewWidth] = useState(PREVIEW_MAX_W);
  useEffect(() => {
    const el = previewWrapperRef.current;
    if (!el) return;
    const update = () => {
      const w = Math.min(el.clientWidth, PREVIEW_MAX_W);
      if (w > 0) setPreviewWidth(w);
    };
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  // previewHeight ya no se usa: el outer del carrusel define su altura
  // por `aspect-ratio` CSS (16:9), no por JS. Eso evita layout shifts
  // entre el initial render (previewWidth=560) y el ResizeObserver.

  useEffect(() => {
    let cancelled = false;
    setMeta(null);
    setError(null);
    setActiveIndex(0);
    api
      .getSlidePreview(previewId)
      .then((m) => {
        if (cancelled) return;
        setMeta(m);
      })
      .catch((e) => {
        if (cancelled) return;
        const msg = e instanceof Error ? e.message : "No se pudo cargar el preview";
        // 404: significa que ni el cache ni la BD tienen el spec — caso raro
        // (típicamente solo pasa si el mensaje fue borrado o si es un preview
        // generado en una versión anterior del backend).
        setError(
          msg.includes("404")
            ? "No se encontró este preview. Pídele a Sia que regenere el reporte."
            : `No se pudo cargar el preview: ${msg}`,
        );
      });
    return () => {
      cancelled = true;
    };
  }, [previewId]);

  // Cerrar el menú al hacer click fuera. CRÍTICO: el wrapper contiene tanto el
  // botón "⋮" como el menú flotante, así que un click dentro de cualquiera de
  // los dos NO cierra. Antes el ref iba solo al botón → el click en un menu item
  // se consideraba "fuera" → el menú se desmontaba antes de procesar el click,
  // y por eso las opciones del menú no funcionaban.
  // Usamos `click` (no `mousedown`) para que el listener se dispare DESPUÉS de
  // que el button onClick del item haya ejecutado handleDownload/handleEdit.
  useEffect(() => {
    if (!menuOpen) return;
    const onClick = (e: MouseEvent) => {
      if (menuWrapperRef.current && menuWrapperRef.current.contains(e.target as Node)) return;
      setMenuOpen(false);
    };
    document.addEventListener("click", onClick);
    return () => document.removeEventListener("click", onClick);
  }, [menuOpen]);

  const handleDownload = async (format: "pdf" | "pptx") => {
    if (!meta || downloadingFmt) return;
    setMenuOpen(false);
    setDownloadingFmt(format);
    try {
      // Descargar con fetch+blob para mantener el modal abierto durante toda
      // la conversión (~5-10s PDF, ~3-5s PPTX) y disparar el "save dialog" del
      // browser SIN abrir una pestaña en blanco. La URL persistente regenera
      // el doc desde Message.tool_calls cada vez (no expira).
      const url = api.slidePreviewDownloadUrl(previewId, format);
      const res = await fetch(url, { credentials: "include" });
      if (!res.ok) {
        throw new Error(`${res.status} ${res.statusText}`);
      }
      const blob = await res.blob();
      const objectUrl = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = objectUrl;
      a.download = `${baseName || meta.base_name}.${format}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      // pequeño delay para evitar revocar antes de que el browser tome el blob
      setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Error al generar";
      setError(`No se pudo generar el ${format.toUpperCase()}: ${msg}`);
    } finally {
      setDownloadingFmt(null);
    }
  };

  const handleEdit = () => {
    setMenuOpen(false);
    if (!meta) return;
    const slideLabel =
      meta.slides_count > 1 ? `el slide ${activeIndex + 1} de ${meta.slides_count}` : "este slide";
    onRequestEdit(`Modifica ${slideLabel}: `);
  };

  const handleShare = () => {
    setMenuOpen(false);
    setShareOpen(true);
  };

  if (error) {
    return (
      <div className="px-3 py-2.5 rounded-[12px] bg-not-worked-bg border border-not-worked/30 text-not-worked-strong text-[12px]">
        {error}
      </div>
    );
  }

  if (!meta) {
    return (
      <div
        className="rounded-[14px] bg-surface border border-line shadow-1 flex items-center justify-center text-fg-3 gap-2 w-full"
        style={{ maxWidth: PREVIEW_MAX_W, aspectRatio: `${SLIDE_W} / ${SLIDE_H}` }}
      >
        <Loader2 size={16} className="animate-spin" />
        <span className="text-[12px]">Preparando preview…</span>
      </div>
    );
  }

  const slidesCount = meta.slides_count;
  const canPrev = activeIndex > 0;
  const canNext = activeIndex < slidesCount - 1;

  return (
    // w-full + max-w-[560px] al wrapper outer. Sin esto, el flex-col
    // crecía al ancho intrínseco de su content (el preview wrapper de
    // 560px en su estado inicial), forzando scroll horizontal en mobile.
    // Ahora el flex-col respeta el ancho del padre y el preview se mide
    // correctamente con ResizeObserver.
    <div className="flex flex-col gap-2 w-full max-w-[560px] min-w-0">
      {/* Header de la card: nombre + contador + menú */}
      <div className="flex items-center gap-2 px-1">
        <div className="w-7 h-7 rounded-md bg-brand-50 text-brand grid place-items-center flex-none">
          <FileText size={14} />
        </div>
        <div className="min-w-0 flex-1">
          <div className="text-[13px] font-bold text-ink truncate">
            {baseName || meta.base_name || "Presentación"}
          </div>
          <div className="text-[11px] text-fg-3">
            {slidesCount} {slidesCount === 1 ? "slide" : "slides"} ·{" "}
            {activeIndex + 1} / {slidesCount}
          </div>
        </div>
        <div ref={menuWrapperRef} className="relative flex-none">
          <button
            type="button"
            onClick={() => setMenuOpen((v) => !v)}
            className="w-8 h-8 grid place-items-center rounded-md text-fg-2 hover:bg-bg hover:text-brand transition-colors"
            aria-label="Opciones"
            aria-haspopup="menu"
            aria-expanded={menuOpen}
          >
            <MoreVertical size={18} />
          </button>
          {menuOpen && (
            <div
              role="menu"
              className="absolute right-0 top-9 z-20 min-w-[220px] bg-surface border border-line rounded-[10px] shadow-2 py-1"
            >
              <MenuItem
                icon={<FileText size={14} />}
                label="Descargar PDF"
                onClick={() => handleDownload("pdf")}
                loading={downloadingFmt === "pdf"}
              />
              <MenuItem
                icon={<FileSpreadsheet size={14} />}
                label="Descargar PPTX editable"
                onClick={() => handleDownload("pptx")}
                loading={downloadingFmt === "pptx"}
              />
              <div className="my-1 h-px bg-line" />
              <MenuItem
                icon={<Share2 size={14} />}
                label="Compartir por link"
                onClick={handleShare}
              />
              <MenuItem
                icon={<Pencil size={14} />}
                label="Realizar modificaciones"
                onClick={handleEdit}
              />
            </div>
          )}
        </div>
      </div>

      {/* Carrusel.
          IMPORTANTE: el outer NO usa JS para su width — es 100% CSS para
          que NUNCA renderice más ancho que el viewport. Antes el outer
          tenía `style={{ width: previewWidth }}` que empezaba en 560
          (state inicial) y el primer paint forzaba scroll horizontal
          hasta que ResizeObserver corregía. Ahora `w-full max-w-[560px]`
          + `aspect-ratio` mantienen la proporción 16:9 nativamente, y el
          JS solo se usa para el scale del iframe interno. */}
      <div ref={previewWrapperRef} className="relative w-full max-w-[560px] min-w-0">
        <div
          className="rounded-[14px] overflow-hidden bg-surface border border-line shadow-1 w-full"
          style={{ aspectRatio: `${SLIDE_W} / ${SLIDE_H}` }}
        >
          <div
            style={{
              width: SLIDE_W,
              height: SLIDE_H,
              transform: `scale(${previewWidth / SLIDE_W})`,
              transformOrigin: "top left",
            }}
          >
            <iframe
              key={activeIndex}
              src={api.slidePreviewSlideUrl(previewId, activeIndex)}
              title={`Slide ${activeIndex + 1} de ${slidesCount}`}
              sandbox="allow-scripts allow-same-origin"
              className="w-full h-full border-0 block"
              style={{ width: SLIDE_W, height: SLIDE_H }}
              loading="lazy"
            />
          </div>
        </div>

        {/* Botón "agrandar" — esquina superior derecha del preview.
            NO envolver en Tooltip: el span del Tooltip es `relative
            inline-flex`, lo que captura el `absolute` del button y lo
            posiciona respecto al span (32×32) en lugar del wrapper del
            preview, dejandolo afuera de la esquina superior. Los botones
            de prev/next siguen el mismo patrón sin Tooltip por la misma
            razón. El icono Maximize2 + aria-label son suficientes para
            comunicar la acción.
            Color: usamos tokens del design system (`bg-surface/95`,
            `text-fg-1`) en lugar de `bg-white/95` para que en dark mode
            no queden botones blancos brillantes que rompen la coherencia
            visual con el resto de la app. */}
        <button
          type="button"
          onClick={() => setFullscreen(true)}
          title="Ver más grande"
          className="pressable absolute right-2 top-2 w-8 h-8 grid place-items-center rounded-full bg-surface/95 backdrop-blur shadow-2 text-fg-1 hover:bg-surface transition-colors"
          aria-label="Agrandar slide"
        >
          <Maximize2 size={14} strokeWidth={2.2} />
        </button>

        {/* Flechas de navegación — solo si hay más de un slide */}
        {slidesCount > 1 && (
          <>
            <button
              type="button"
              disabled={!canPrev}
              onClick={() => canPrev && setActiveIndex((i) => i - 1)}
              className="absolute left-2 top-1/2 -translate-y-1/2 w-8 h-8 grid place-items-center rounded-full bg-surface/95 backdrop-blur shadow-2 text-fg-1 hover:bg-surface disabled:opacity-30 disabled:cursor-not-allowed transition-opacity"
              aria-label="Slide anterior"
            >
              <ChevronLeft size={18} />
            </button>
            <button
              type="button"
              disabled={!canNext}
              onClick={() => canNext && setActiveIndex((i) => i + 1)}
              className="absolute right-2 top-1/2 -translate-y-1/2 w-8 h-8 grid place-items-center rounded-full bg-surface/95 backdrop-blur shadow-2 text-fg-1 hover:bg-surface disabled:opacity-30 disabled:cursor-not-allowed transition-opacity"
              aria-label="Slide siguiente"
            >
              <ChevronRight size={18} />
            </button>
          </>
        )}
      </div>

      {/* Modal fullscreen — agrandar el slide actual */}
      {fullscreen && meta && (
        <FullscreenViewer
          previewId={previewId}
          activeIndex={activeIndex}
          slidesCount={slidesCount}
          baseName={baseName || meta.base_name}
          onClose={() => setFullscreen(false)}
          onNavigate={(idx) => setActiveIndex(idx)}
        />
      )}

      {/* Modal de progreso al descargar */}
      {downloadingFmt && (
        <ProgressModal format={downloadingFmt} />
      )}

      {/* Botones de acción rápida (atajos a las opciones del menú) */}
      <div className="flex flex-wrap items-center gap-1.5">
        <ActionButton
          icon={<FileText size={13} />}
          label="PDF"
          loading={downloadingFmt === "pdf"}
          onClick={() => handleDownload("pdf")}
        />
        <ActionButton
          icon={<FileSpreadsheet size={13} />}
          label="PPTX"
          loading={downloadingFmt === "pptx"}
          onClick={() => handleDownload("pptx")}
        />
        <ActionButton
          icon={<Share2 size={13} />}
          label="Compartir"
          onClick={handleShare}
        />
        <ActionButton
          icon={<Pencil size={13} />}
          label="Modificar"
          onClick={handleEdit}
        />
      </div>

      {/* Modal de compartir por link público */}
      {shareOpen && meta && (
        <ShareModal
          previewId={previewId}
          baseName={baseName || meta.base_name}
          onClose={() => setShareOpen(false)}
        />
      )}
    </div>
  );
}

function MenuItem({
  icon,
  label,
  onClick,
  loading,
}: {
  icon: React.ReactNode;
  label: string;
  onClick: () => void;
  loading?: boolean;
}) {
  return (
    <button
      type="button"
      role="menuitem"
      onClick={onClick}
      disabled={loading}
      className="w-full flex items-center gap-2.5 px-3 py-1.5 text-[13px] text-fg-1 hover:bg-bg disabled:opacity-60 disabled:cursor-wait text-left"
    >
      <span className="w-4 grid place-items-center text-fg-2">
        {loading ? <Loader2 size={14} className="animate-spin" /> : icon}
      </span>
      <span className="flex-1">{label}</span>
    </button>
  );
}

function ActionButton({
  icon,
  label,
  onClick,
  loading,
}: {
  icon: React.ReactNode;
  label: string;
  onClick: () => void;
  loading?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={loading}
      className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-surface border border-line text-fg-1 text-[12px] font-semibold hover:border-brand hover:text-brand disabled:opacity-60 disabled:cursor-wait transition-colors"
    >
      {loading ? <Loader2 size={13} className="animate-spin" /> : icon}
      <span>{loading ? "Generando…" : label}</span>
      {!loading && (label === "PDF" || label === "PPTX") && <Download size={11} />}
    </button>
  );
}

/** Viewer fullscreen del slide actual. Renderiza el iframe en tamaño real
 *  (1280×720) centrado, con backdrop oscuro, flechas para navegar entre slides
 *  y soporte de Escape para cerrar. Se monta vía portal sobre el body. */
function FullscreenViewer({
  previewId,
  activeIndex,
  slidesCount,
  baseName,
  onClose,
  onNavigate,
}: {
  previewId: string;
  activeIndex: number;
  slidesCount: number;
  baseName: string;
  onClose: () => void;
  onNavigate: (idx: number) => void;
}) {
  // Scale dinámico del iframe — calculado contra el viewport disponible
  // (NO contra un container con aspect-ratio fijo). Antes el container
  // tenía aspect-ratio 16:9 + maxHeight; cuando la pantalla era ancha
  // pero no muy alta, el maxHeight ganaba y el container quedaba "más
  // bajo" que su 16:9 nominal — el iframe se escalaba al alto disponible
  // pero su ancho real era menor que el ancho del container, dejando
  // espacio blanco a un costado.
  //
  // Solución: calculamos `slideScale` directamente desde
  // `window.innerWidth × 0.92` (máximo permitido) y `window.innerHeight
  // - chrome` (alto disponible tras header + controles), y al container
  // le damos `width = SLIDE_W * scale, height = SLIDE_H * scale`. Así el
  // container coincide exactamente con el área visual del iframe.
  const [slideScale, setSlideScale] = useState(0);
  useEffect(() => {
    const update = () => {
      const availableW = Math.min(window.innerWidth * 0.92, SLIDE_W);
      // 160px aprox = padding del modal (48px) + header (60px) +
      // controles bajo el slide (50px). Dejamos margen para no
      // pegarse al borde.
      const availableH = window.innerHeight - 160;
      const scaleX = availableW / SLIDE_W;
      const scaleY = availableH / SLIDE_H;
      setSlideScale(Math.max(0, Math.min(scaleX, scaleY)));
    };
    update();
    window.addEventListener("resize", update);
    return () => window.removeEventListener("resize", update);
  }, []);

  // Escape para cerrar + flechas para navegar
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      else if (e.key === "ArrowLeft" && activeIndex > 0) onNavigate(activeIndex - 1);
      else if (e.key === "ArrowRight" && activeIndex < slidesCount - 1)
        onNavigate(activeIndex + 1);
    };
    window.addEventListener("keydown", onKey);
    // Bloquear scroll del body mientras está abierto el modal
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = prevOverflow;
    };
  }, [activeIndex, slidesCount, onClose, onNavigate]);

  const canPrev = activeIndex > 0;
  const canNext = activeIndex < slidesCount - 1;

  return createPortal(
    <div
      className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex flex-col items-center justify-center p-6"
      onClick={onClose}
    >
      {/* Header con nombre + contador. El botón close se mueve a
          `fixed top-4 right-4` del viewport (ver más abajo) para que
          siempre tenga respiro del borde, independiente del padding
          y del max-w-[1280px] del header. */}
      <div className="w-full max-w-[1280px] flex items-center gap-3 mb-3 text-white pr-12">
        <div className="min-w-0 flex-1">
          <div className="text-[14px] font-bold truncate">{baseName}</div>
          <div className="text-[12px] opacity-80">
            Slide {activeIndex + 1} de {slidesCount}
          </div>
        </div>
      </div>
      <button
        type="button"
        onClick={(e) => {
          e.stopPropagation();
          onClose();
        }}
        className="fixed top-4 right-4 w-9 h-9 grid place-items-center rounded-full bg-white/15 hover:bg-white/25 text-white transition-colors z-10"
        aria-label="Cerrar"
      >
        <X size={18} />
      </button>

      {/* Container del iframe — sus dimensiones COINCIDEN exactamente con
          el tamaño visual del iframe scaled (SLIDE_W × scale, SLIDE_H × scale).
          Eso evita el espacio blanco lateral que pasaba cuando el container
          tenía aspect-ratio 16:9 pero el iframe scaled era más chico por
          el clamp vertical. */}
      <div
        className="bg-white rounded-[12px] overflow-hidden shadow-2 relative"
        style={{
          width: SLIDE_W * slideScale,
          height: SLIDE_H * slideScale,
        }}
        onClick={(e) => e.stopPropagation()}
      >
        <iframe
          key={activeIndex}
          src={api.slidePreviewSlideUrl(previewId, activeIndex)}
          title={`Slide ${activeIndex + 1} ampliado`}
          sandbox="allow-scripts allow-same-origin"
          className="border-0 block"
          // El iframe usa width nativo del slide (1280×720) + transform
          // scale. El container fue dimensionado para coincidir con el
          // tamaño visual final del iframe, así que no hay espacios
          // sobrantes ni overflows.
          style={{
            width: SLIDE_W,
            height: SLIDE_H,
            transform: `scale(${slideScale})`,
            transformOrigin: "top left",
          }}
        />
      </div>

      {/* Flechas */}
      {slidesCount > 1 && (
        <div className="flex items-center gap-3 mt-4">
          <button
            type="button"
            disabled={!canPrev}
            onClick={(e) => {
              e.stopPropagation();
              if (canPrev) onNavigate(activeIndex - 1);
            }}
            className="w-10 h-10 grid place-items-center rounded-full bg-white/15 hover:bg-white/25 text-white disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
            aria-label="Slide anterior"
          >
            <ChevronLeft size={20} />
          </button>
          <div className="text-white text-[12px] opacity-80 min-w-[60px] text-center">
            {activeIndex + 1} / {slidesCount}
          </div>
          <button
            type="button"
            disabled={!canNext}
            onClick={(e) => {
              e.stopPropagation();
              if (canNext) onNavigate(activeIndex + 1);
            }}
            className="w-10 h-10 grid place-items-center rounded-full bg-white/15 hover:bg-white/25 text-white disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
            aria-label="Slide siguiente"
          >
            <ChevronRight size={20} />
          </button>
        </div>
      )}

      <div className="mt-3 text-white/60 text-[11px]">
        Esc para cerrar · ← → para navegar
      </div>
    </div>,
    document.body,
  );
}

/** Modal de progreso mientras se genera el PDF/PPTX. Muestra un spinner circular
 *  + barra de progreso animada simulada (1-10 min) + mensaje del estado.
 *
 *  Nota técnica: el backend no expone progreso real de la generación (Playwright
 *  arranca Chromium headless por slide; toma típicamente 5-30s para 8 slides en
 *  PDF y 30-120s en PPTX). En vez de pollear, simulamos una barra que progresa
 *  rápido al inicio (los primeros 60%) y se ralentiza después para no llegar a
 *  100% antes de tiempo. Cuando la promise del export resuelve, el componente
 *  se desmonta. */
function ProgressModal({ format }: { format: "pdf" | "pptx" }) {
  const [progress, setProgress] = useState(0);
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    // Bloquear scroll mientras está abierto
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = prev;
    };
  }, []);

  useEffect(() => {
    // Progreso simulado con curva asintótica que nunca llega a 100 hasta que
    // el modal se desmonta (cuando termina el export real).
    const start = Date.now();
    const id = window.setInterval(() => {
      const ms = Date.now() - start;
      setElapsed(Math.floor(ms / 1000));
      // Curva: progress = 95 * (1 - exp(-t / TAU)). PDF típico ~10s → TAU=15;
      // PPTX más lento → TAU=30.
      const tau = format === "pdf" ? 15000 : 30000;
      const p = 95 * (1 - Math.exp(-ms / tau));
      setProgress(p);
    }, 200);
    return () => window.clearInterval(id);
  }, [format]);

  const minutes = Math.floor(elapsed / 60);
  const seconds = elapsed % 60;
  const elapsedLabel = minutes > 0 ? `${minutes}m ${seconds}s` : `${seconds}s`;

  return createPortal(
    <div className="fixed inset-0 z-[60] bg-black/70 backdrop-blur-sm grid place-items-center px-6">
      <div className="bg-surface rounded-[16px] shadow-2 border border-line max-w-[420px] w-full p-7 flex flex-col items-center gap-5">
        {/* Spinner circular + ícono del formato */}
        <div className="relative w-20 h-20 grid place-items-center">
          <svg
            className="absolute inset-0 -rotate-90"
            viewBox="0 0 80 80"
            width="80"
            height="80"
          >
            <circle
              cx="40"
              cy="40"
              r="34"
              fill="none"
              stroke="currentColor"
              strokeWidth="6"
              className="text-bg"
            />
            <circle
              cx="40"
              cy="40"
              r="34"
              fill="none"
              stroke="currentColor"
              strokeWidth="6"
              strokeDasharray={2 * Math.PI * 34}
              strokeDashoffset={2 * Math.PI * 34 * (1 - progress / 100)}
              strokeLinecap="round"
              className="text-brand transition-all duration-200 ease-out"
            />
          </svg>
          <div className="text-brand">
            {format === "pdf" ? <FileText size={26} /> : <FileSpreadsheet size={26} />}
          </div>
        </div>

        {/* Título + descripción */}
        <div className="text-center">
          <div className="text-[15px] font-bold text-ink mb-1">
            Generando {format === "pdf" ? "PDF" : "PPTX editable"}
          </div>
          <div className="text-[12px] text-fg-2 leading-relaxed">
            Esto puede tardar entre 1 y 10 minutos según la cantidad de slides.
            <br />
            No cierres esta ventana.
          </div>
        </div>

        {/* Barra de progreso */}
        <div className="w-full">
          <div className="h-2 rounded-full bg-bg overflow-hidden">
            <div
              className="h-full bg-brand rounded-full transition-all duration-200 ease-out"
              style={{ width: `${progress}%` }}
            />
          </div>
          <div className="flex items-center justify-between mt-2 text-[11px] text-fg-3">
            <span>{Math.round(progress)}%</span>
            <span>Tiempo transcurrido: {elapsedLabel}</span>
          </div>
        </div>

        {/* Mensaje de estado contextual */}
        <div className="text-[11px] text-fg-3 text-center italic">
          {progress < 30 && "Renderizando slides…"}
          {progress >= 30 && progress < 70 && "Procesando contenido…"}
          {progress >= 70 && "Casi listo…"}
        </div>
      </div>
    </div>,
    document.body,
  );
}

/** Modal "Compartir por link". Al abrirse crea (o reutiliza) el link público
 *  de la presentación y muestra:
 *   - El link con botón copiar.
 *   - Accesos directos a WhatsApp, correo y "compartir" nativo (celular).
 *   - "Dejar de compartir" (revoca el link → deja de funcionar al instante).
 *
 *  El visitante del link SOLO puede VER la presentación (solo lectura). No entra
 *  a la cuenta ni puede editar nada. */
function ShareModal({
  previewId,
  baseName,
  onClose,
}: {
  previewId: string;
  baseName: string;
  onClose: () => void;
}) {
  const [link, setLink] = useState<ShareLink | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [revoking, setRevoking] = useState(false);

  // Crear/reutilizar el link al abrir.
  useEffect(() => {
    let cancelled = false;
    setError(null);
    api
      .createShareLink(previewId)
      .then((l) => {
        if (!cancelled) setLink(l);
      })
      .catch((e) => {
        if (cancelled) return;
        setError(e instanceof Error ? e.message : "No se pudo crear el link");
      });
    return () => {
      cancelled = true;
    };
  }, [previewId]);

  // Escape para cerrar + bloquear scroll del body.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
    };
  }, [onClose]);

  const url = link ? `${window.location.origin}${link.share_path}` : "";
  const shareText = `Mira esta presentación: ${baseName}`;

  const copy = async () => {
    if (!url) return;
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Fallback: seleccionar el input para copiar a mano.
      const inp = document.getElementById("share-url-input") as HTMLInputElement | null;
      inp?.select();
    }
  };

  const openWhatsApp = () => {
    window.open(
      `https://wa.me/?text=${encodeURIComponent(`${shareText}\n${url}`)}`,
      "_blank",
      "noopener,noreferrer",
    );
  };

  const openEmail = () => {
    const subject = encodeURIComponent(`Presentación: ${baseName}`);
    const body = encodeURIComponent(
      `Te comparto esta presentación (solo lectura):\n\n${url}`,
    );
    window.location.href = `mailto:?subject=${subject}&body=${body}`;
  };

  const nativeShare = () => {
    if (navigator.share) {
      void navigator.share({ title: baseName, text: shareText, url }).catch(() => {});
    }
  };

  const revoke = async () => {
    if (!link || revoking) return;
    setRevoking(true);
    try {
      await api.revokeShareLink(link.token);
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo dejar de compartir");
      setRevoking(false);
    }
  };

  const canNativeShare = typeof navigator !== "undefined" && !!navigator.share;

  return createPortal(
    <div
      className="fixed inset-0 z-[60] bg-black/70 backdrop-blur-sm grid place-items-center px-4"
      onClick={onClose}
    >
      <div
        className="bg-surface rounded-[16px] shadow-2 border border-line max-w-[440px] w-full p-6 flex flex-col gap-4"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-start gap-3">
          <div className="w-9 h-9 rounded-md bg-brand-50 text-brand grid place-items-center flex-none">
            <Share2 size={17} />
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-[15px] font-bold text-ink leading-tight">
              Compartir presentación
            </div>
            <div className="text-[12px] text-fg-3 mt-0.5 leading-snug">
              Cualquiera con el link puede <strong>ver</strong> esta presentación.
              Solo lectura: no entra a tu cuenta ni puede editar nada.
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="w-8 h-8 grid place-items-center rounded-md text-fg-3 hover:bg-bg hover:text-fg-1 transition-colors flex-none"
            aria-label="Cerrar"
          >
            <X size={16} />
          </button>
        </div>

        {error ? (
          <div className="px-3 py-2.5 rounded-md bg-not-worked-bg border border-not-worked/30 text-not-worked-strong text-[12.5px]">
            {error}
          </div>
        ) : !link ? (
          <div className="flex items-center gap-2 text-fg-3 text-[13px] py-4 justify-center">
            <Loader2 size={16} className="animate-spin" />
            Generando link…
          </div>
        ) : (
          <>
            {/* Link + copiar */}
            <div className="flex items-center gap-2">
              <div className="flex-1 flex items-center gap-2 px-3 h-10 rounded-md bg-bg-deep border border-line-2 min-w-0">
                <Link2 size={14} className="text-fg-3 flex-none" />
                <input
                  id="share-url-input"
                  readOnly
                  value={url}
                  onFocus={(e) => e.target.select()}
                  className="flex-1 bg-transparent border-0 outline-none text-[12.5px] text-fg-1 min-w-0"
                />
              </div>
              <button
                type="button"
                onClick={copy}
                className={`inline-flex items-center gap-1.5 px-3 h-10 rounded-md font-semibold text-[12.5px] transition-colors flex-none ${
                  copied
                    ? "bg-worked-bg text-worked-strong"
                    : "bg-brand text-white hover:bg-brand-500"
                }`}
              >
                {copied ? <Check size={14} /> : <Copy size={14} />}
                {copied ? "Copiado" : "Copiar"}
              </button>
            </div>

            {/* Destinos de compartir */}
            <div className="flex items-center gap-2">
              <ShareTarget
                icon={<MessageCircle size={18} />}
                label="WhatsApp"
                onClick={openWhatsApp}
                colorClass="text-[#25D366]"
              />
              <ShareTarget
                icon={<Mail size={18} />}
                label="Correo"
                onClick={openEmail}
                colorClass="text-brand"
              />
              {canNativeShare && (
                <ShareTarget
                  icon={<Share2 size={18} />}
                  label="Más…"
                  onClick={nativeShare}
                  colorClass="text-fg-2"
                />
              )}
            </div>

            {/* Dejar de compartir */}
            <div className="flex items-center justify-between pt-1 border-t border-line/60">
              <span className="text-[11.5px] text-fg-3">
                ¿Ya no quieres compartirla?
              </span>
              <button
                type="button"
                onClick={revoke}
                disabled={revoking}
                className="inline-flex items-center gap-1.5 px-3 h-8 rounded-md text-[12px] font-semibold text-not-worked-strong hover:bg-not-worked-bg/50 disabled:opacity-50 transition-colors"
              >
                {revoking ? <Loader2 size={13} className="animate-spin" /> : <X size={13} />}
                Dejar de compartir
              </button>
            </div>
          </>
        )}
      </div>
    </div>,
    document.body,
  );
}

function ShareTarget({
  icon,
  label,
  onClick,
  colorClass,
}: {
  icon: React.ReactNode;
  label: string;
  onClick: () => void;
  colorClass: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex-1 flex flex-col items-center gap-1.5 py-3 rounded-md bg-bg-deep border border-line-2 hover:border-brand/30 hover:bg-surface-2 transition-colors"
    >
      <span className={colorClass}>{icon}</span>
      <span className="text-[11px] font-semibold text-fg-2">{label}</span>
    </button>
  );
}
