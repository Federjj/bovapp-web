import { useEffect, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { AnimatePresence, motion } from "framer-motion";

export function Card({
  children,
  className = "",
  padding = "p-5",
}: {
  children: ReactNode;
  className?: string;
  padding?: string;
}) {
  return (
    <div
      className={`bg-surface rounded-[16px] border border-line shadow-1 ${padding} ${className}`}
    >
      {children}
    </div>
  );
}

type ButtonVariant = "primary" | "secondary" | "ink";

export function Button({
  children,
  variant = "primary",
  icon,
  onClick,
  className = "",
  disabled = false,
  type = "button",
}: {
  children?: ReactNode;
  variant?: ButtonVariant;
  icon?: ReactNode;
  onClick?: () => void;
  className?: string;
  disabled?: boolean;
  type?: "button" | "submit";
}) {
  const variants: Record<ButtonVariant, string> = {
    primary: "bg-brand text-white hover:bg-brand-500 disabled:opacity-40",
    secondary:
      "bg-surface text-fg-1 border border-line-2 hover:bg-surface-2 disabled:opacity-40",
    ink: "bg-ink text-white hover:bg-ink-2 disabled:opacity-40",
  };
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      className={`inline-flex items-center justify-center gap-2 px-4 h-10 rounded-md font-semibold text-sm font-sans transition-all duration-150 ease-out-soft pressable ${variants[variant]} ${className}`}
    >
      {icon}
      {children}
    </button>
  );
}

export function IconButton({
  icon,
  onClick,
  className = "",
  ariaLabel,
}: {
  icon: ReactNode;
  onClick?: () => void;
  className?: string;
  ariaLabel?: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={ariaLabel}
      className={`inline-flex items-center justify-center w-10 h-10 rounded-md border border-line bg-surface hover:bg-surface-2 text-fg-2 hover:text-fg-1 transition-all duration-150 pressable ${className}`}
    >
      {icon}
    </button>
  );
}

export function Amount({
  value,
  size = "md",
  color,
  prefix = "S/",
  className = "",
}: {
  value: string | number;
  size?: "sm" | "md" | "lg" | "xl" | "hero";
  color?: string;
  prefix?: string | null;
  className?: string;
}) {
  // Sizes responsive (Fase 13.4.F): los tamaños grandes (xl/hero) son
  // los que se desbordan en mobile cuando el card es estrecho. Escala
  // gradual mobile → tablet → desktop. `sm`/`md`/`lg` son chicos y caben
  // bien en todos lados.
  const sizeClass = {
    sm: "text-sm",
    md: "text-lg",
    lg: "text-xl sm:text-2xl",
    xl: "text-[28px] sm:text-[32px] lg:text-[38px]",
    hero: "text-[36px] sm:text-[44px] lg:text-[56px]",
  }[size];
  const n = typeof value === "string" ? Number(value) : value;
  const formatted = Number.isNaN(n)
    ? "0"
    : n.toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: 2 });
  return (
    <span
      className={`font-mono tabular font-semibold leading-tight tracking-tight ${sizeClass} ${className}`}
      style={color ? { color } : undefined}
    >
      {prefix && <span className="text-fg-3 font-medium mr-1">{prefix}</span>}
      {formatted}
    </span>
  );
}

export function Eyebrow({ children }: { children: ReactNode }) {
  return (
    <div className="text-xs font-bold text-fg-3 uppercase tracking-[0.06em]">
      {children}
    </div>
  );
}

/* ============================================================
 * <ModalShell> — wrapper estándar para modales (Fase 13.4.A)
 *
 * Provee de forma consistente:
 *  - Backdrop con fade + blur sutil (`bg-ink/55 + backdrop-blur-sm`)
 *  - Content con scale + opacity al entrar/salir (motion grammar Apple-like)
 *  - Click en backdrop → onClose
 *  - ESC key → onClose
 *  - Lock del scroll del body mientras está abierto
 *  - role="dialog" + aria-modal accesible
 *
 * Uso:
 *   <ModalShell open={isOpen} onClose={closeFn}>
 *     <ModalContent>...</ModalContent>
 *   </ModalShell>
 *
 * El children debe ser el "panel" del modal (la card blanca). El
 * ModalShell pone el backdrop, el centering, y las animaciones.
 * ============================================================ */

const MODAL_VARIANTS = {
  hidden: {
    opacity: 0,
    scale: 0.96,
    y: 8,
  },
  visible: {
    opacity: 1,
    scale: 1,
    y: 0,
    transition: {
      duration: 0.25,
      ease: [0.2, 0.8, 0.2, 1] as [number, number, number, number],
    },
  },
  exit: {
    opacity: 0,
    scale: 0.97,
    y: 4,
    transition: {
      duration: 0.18,
      ease: [0.4, 0, 1, 1] as [number, number, number, number],
    },
  },
};

const BACKDROP_VARIANTS = {
  hidden: { opacity: 0 },
  visible: { opacity: 1, transition: { duration: 0.2 } },
  exit: { opacity: 0, transition: { duration: 0.15 } },
};

export function ModalShell({
  open,
  onClose,
  children,
  /** zIndex base (algunos modales se apilan; default 50). */
  zIndex = 50,
  /** Centering. "center" (default) o "top" (para drawers desde arriba). */
  align = "center",
  /** Si false, click en backdrop NO cierra (útil para modales destructivos). */
  closeOnBackdrop = true,
  /** Si false, ESC NO cierra. */
  closeOnEsc = true,
}: {
  open: boolean;
  onClose: () => void;
  children: ReactNode;
  zIndex?: number;
  align?: "center" | "top";
  closeOnBackdrop?: boolean;
  closeOnEsc?: boolean;
}) {
  // ESC para cerrar
  useEffect(() => {
    if (!open || !closeOnEsc) return;
    const handler = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [open, closeOnEsc, onClose]);

  // Lock body scroll mientras está abierto (evita doble scroll detrás del modal)
  useEffect(() => {
    if (!open) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = prev;
    };
  }, [open]);

  const alignClass = align === "top" ? "items-start pt-[10vh]" : "items-center";

  // createPortal a document.body → escape de cualquier ancestor con
  // `backdrop-filter`, `transform`, `filter`, `overflow-hidden`, etc.
  // que pueda romper el `position: fixed`. Pasó por ejemplo en la
  // sidebar de Documents (backdrop-blur-sm clipeaba el DeleteFolderDialog
  // al ancho del aside).
  return createPortal(
    <AnimatePresence>
      {open && (
        <div
          className={`fixed inset-0 flex justify-center p-4 ${alignClass}`}
          style={{ zIndex }}
          role="dialog"
          aria-modal="true"
        >
          <motion.div
            key="backdrop"
            variants={BACKDROP_VARIANTS}
            initial="hidden"
            animate="visible"
            exit="exit"
            onClick={closeOnBackdrop ? onClose : undefined}
            className="absolute inset-0 bg-ink/60 backdrop-blur-sm"
            aria-hidden
          />
          <motion.div
            key="panel"
            variants={MODAL_VARIANTS}
            initial="hidden"
            animate="visible"
            exit="exit"
            className="relative w-full flex justify-center"
          >
            {children}
          </motion.div>
        </div>
      )}
    </AnimatePresence>,
    document.body,
  );
}
