/**
 * Tooltip (Fase 13.5 polish — v2 con portal).
 *
 * Tooltip custom estilo Gemini — pill con bg-fg-1 (auto-flip light/dark) +
 * texto contrastante, scale+fade en entrada/salida.
 *
 * v2 (este file): renderizado vía `createPortal` en document.body para
 * ESCAPAR de cualquier ancestor con `overflow-hidden`, `transform`,
 * `backdrop-filter`, etc. Antes el tooltip se cortaba en sidebars
 * colapsadas y popovers porque el wrapper padre clipeaba el contenido.
 *
 * Posición se calcula con `getBoundingClientRect` cada vez que se abre.
 *
 * Uso:
 *   <Tooltip label="Adjuntar" side="top">
 *     <button>...</button>
 *   </Tooltip>
 */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { AnimatePresence, motion } from "framer-motion";
import { useTouchPrimary } from "@/lib/useMediaQuery";

export type TooltipSide = "top" | "bottom" | "left" | "right";

const OFFSET = 8; // px entre el trigger y el tooltip

// Alineación del tooltip respecto al punto anchor calculado.
// Ej: side="top" pone el tooltip CENTRADO horizontalmente y ENCIMA del trigger,
// por eso x="-50%" (centra) y y="-100%" (sube su altura completa).
const ALIGN: Record<TooltipSide, { x: string; y: string }> = {
  top: { x: "-50%", y: "-100%" },
  bottom: { x: "-50%", y: "0%" },
  left: { x: "-100%", y: "-50%" },
  right: { x: "0%", y: "-50%" },
};

// transformOrigin para que el scale-in "crezca" desde el lado del trigger.
const ORIGIN: Record<TooltipSide, string> = {
  top: "bottom center",
  bottom: "top center",
  left: "right center",
  right: "left center",
};

interface TooltipProps {
  label: string;
  side?: TooltipSide;
  delay?: number;
  children: ReactNode;
  /** Si true, el wrapper usa `flex w-full` en vez de `inline-flex` →
   *  útil cuando el children debe ocupar el ancho completo del padre
   *  (ej: items de una lista en sidebar). Default: false (inline). */
  block?: boolean;
}

export default function Tooltip({
  label,
  side = "top",
  delay = 350,
  children,
  block = false,
}: TooltipProps) {
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState<{ top: number; left: number } | null>(null);
  const wrapperRef = useRef<HTMLSpanElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  // En dispositivos sin hover (touch-primary: celulares, tablets), los
  // tooltips no aportan — un tap los dispara y se quedan "en el aire"
  // hasta el próximo tap. El usuario los percibe como ruido. Detectamos
  // `(hover: none)` para deshabilitar totalmente el renderizado y los
  // handlers en mobile/touch, manteniendo el `aria-label` del children
  // para accesibilidad. En desktop con mouse funciona como siempre.
  const touchPrimary = useTouchPrimary();

  const compute = (): { top: number; left: number } | null => {
    if (!wrapperRef.current) return null;
    const r = wrapperRef.current.getBoundingClientRect();
    const cx = r.left + r.width / 2;
    const cy = r.top + r.height / 2;
    switch (side) {
      case "top":
        return { top: r.top - OFFSET, left: cx };
      case "bottom":
        return { top: r.bottom + OFFSET, left: cx };
      case "left":
        return { top: cy, left: r.left - OFFSET };
      case "right":
        return { top: cy, left: r.right + OFFSET };
    }
  };

  const show = () => {
    if (touchPrimary) return;
    timer.current = setTimeout(() => {
      setPos(compute());
      setOpen(true);
    }, delay);
  };
  const hide = () => {
    if (timer.current) clearTimeout(timer.current);
    setOpen(false);
  };

  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
    },
    [],
  );

  // Touch-primary: render solo el wrapper con sus children, sin handlers
  // de hover ni portal del tooltip. Mantenemos el wrapper (con el `block`
  // flag) para no cambiar el layout del DOM y romper estilos del caller.
  if (touchPrimary) {
    return (
      <span className={block ? "flex w-full" : "inline-flex"}>
        {children}
      </span>
    );
  }

  return (
    <>
      <span
        ref={wrapperRef}
        className={`relative ${block ? "flex w-full" : "inline-flex"}`}
        onMouseEnter={show}
        onMouseLeave={hide}
        onFocus={show}
        onBlur={hide}
        onPointerDown={hide}
      >
        {children}
      </span>
      {pos &&
        createPortal(
          <AnimatePresence>
            {open && (
              <motion.span
                role="tooltip"
                initial={{ opacity: 0, scale: 0.85 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.85 }}
                transition={{ duration: 0.15, ease: [0.2, 0.8, 0.2, 1] }}
                className="fixed pointer-events-none whitespace-nowrap z-[200] px-2.5 py-1 rounded-md bg-fg-1 text-surface text-[11.5px] font-medium shadow-2"
                style={{
                  top: pos.top,
                  left: pos.left,
                  // motion's `x` / `y` aceptan % string y se aplican como
                  // translateX/Y. Componen con el scale del animate.
                  x: ALIGN[side].x,
                  y: ALIGN[side].y,
                  transformOrigin: ORIGIN[side],
                }}
              >
                {label}
              </motion.span>
            )}
          </AnimatePresence>,
          document.body,
        )}
    </>
  );
}
