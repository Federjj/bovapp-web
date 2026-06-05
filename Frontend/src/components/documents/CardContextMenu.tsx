/** CardContextMenu (Fase 13.4.J — long-press menu).
 *
 * Menú flotante que aparece tras un long-press / right-click sobre una
 * FolderCard o DocumentCard. Vive en un portal así escapa de cualquier
 * overflow:hidden de la card.
 *
 * Posicionamiento: se ancla al punto del puntero/dedo, con clamp dentro
 * del viewport para que nunca se salga del borde.
 *
 * UX:
 *  - Aparece con motion (scale 0.94 → 1, opacity 0 → 1).
 *  - Click fuera o ESC → cierra.
 *  - Mini-orb a la izquierda de cada opción, color por destructividad.
 */
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { motion, AnimatePresence } from "framer-motion";

export interface ContextMenuItem {
  key: string;
  label: string;
  icon: ReactNode;
  onSelect: () => void;
  /** Estilo "destructivo" — rojo. Para eliminar, etc. */
  danger?: boolean;
}

export default function CardContextMenu({
  open,
  position,
  items,
  onClose,
}: {
  open: boolean;
  position: { x: number; y: number } | null;
  items: ContextMenuItem[];
  onClose: () => void;
}) {
  const menuRef = useRef<HTMLDivElement>(null);
  // Posición final tras clamp al viewport. Se calcula en useLayoutEffect
  // (sincronizado antes del paint para evitar flash en una esquina).
  const [clamped, setClamped] = useState<{ x: number; y: number } | null>(null);

  useLayoutEffect(() => {
    if (!open || !position || !menuRef.current) return;
    const rect = menuRef.current.getBoundingClientRect();
    const pad = 8;
    const maxX = window.innerWidth - rect.width - pad;
    const maxY = window.innerHeight - rect.height - pad;
    setClamped({
      x: Math.max(pad, Math.min(position.x, maxX)),
      y: Math.max(pad, Math.min(position.y, maxY)),
    });
  }, [open, position]);

  // Cerrar con ESC.
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  return createPortal(
    <AnimatePresence>
      {open && position && (
        <>
          {/* Backdrop transparente: captura tap fuera y bloquea scroll bajo. */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.12 }}
            onClick={onClose}
            className="fixed inset-0 z-[100]"
            aria-hidden
          />
          <motion.div
            ref={menuRef}
            initial={{ opacity: 0, scale: 0.94, y: -4 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.96, y: -4 }}
            transition={{ duration: 0.16, ease: [0.2, 0.8, 0.2, 1] }}
            role="menu"
            className="fixed z-[110] min-w-[180px] py-1.5 rounded-md bg-surface border border-line shadow-2 select-none"
            style={{
              left: (clamped?.x ?? position.x) + "px",
              top: (clamped?.y ?? position.y) + "px",
              // Origen de la escala desde la esquina sup-izq → animación
              // parece "salir" del dedo del usuario.
              transformOrigin: "top left",
              WebkitTouchCallout: "none",
              WebkitUserSelect: "none",
              userSelect: "none",
            }}
          >
            {items.map((it) => (
              <button
                key={it.key}
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  it.onSelect();
                  onClose();
                }}
                role="menuitem"
                className={`pressable w-full flex items-center gap-2.5 px-3 py-2 text-[13px] font-semibold transition-colors ${
                  it.danger
                    ? "text-not-worked-strong hover:bg-not-worked-bg/50"
                    : "text-fg-1 hover:bg-bg-deep"
                }`}
              >
                <span
                  className={`flex-none w-6 h-6 rounded grid place-items-center ${
                    it.danger
                      ? "bg-not-worked-bg/60 text-not-worked-strong"
                      : "bg-bg-deep text-fg-2"
                  }`}
                >
                  {it.icon}
                </span>
                {it.label}
              </button>
            ))}
          </motion.div>
        </>
      )}
    </AnimatePresence>,
    document.body,
  );
}
