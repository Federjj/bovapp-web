/**
 * FeelingMenu (Fase 13.5 polish).
 *
 * Botón único en el sidebar que abre un popover con DOS controles:
 *  1. Modo: Claro / Oscuro / Sistema
 *  2. Tono cálido: Off / Suave / Medio / Fuerte
 *
 * Consolida en un solo punto lo que antes eran 2 botones sueltos →
 * sidebar más limpia, jerarquía visual mejor.
 *
 * Patrón de popover:
 *  - Anchored al botón vía createPortal + getBoundingClientRect()
 *  - Position: a la derecha del botón (porque el sidebar está pegado al
 *    edge izquierdo del viewport)
 *  - Cierra: click outside / Esc
 */
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { AnimatePresence, motion } from "framer-motion";
import { Palette, Monitor, Moon, Sun } from "lucide-react";
import { useTheme, type ThemePreference, type Warmth } from "@/lib/useTheme";
import Tooltip from "@/components/Tooltip";

const POPOVER_W = 268;
const POPOVER_OFFSET = 12; // px a la derecha del botón

interface FeelingMenuProps {
  expanded: boolean;
  /** Variants para labels (mantienen el feel del resto del sidebar). */
  labelVariants: Record<string, unknown>;
}

export default function FeelingMenu({ expanded, labelVariants }: FeelingMenuProps) {
  const { theme, resolvedTheme, setTheme, warmth, setWarmth } = useTheme();
  const [open, setOpen] = useState(false);
  // Usamos `bottom` (no `top`) para anclar el popover al BOTTOM del trigger
  // → el popover crece hacia ARRIBA, lo que evita que se corte cuando el
  // botón está en el footer del sidebar (que es siempre).
  const [pos, setPos] = useState<{ bottom: number; left: number } | null>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const popRef = useRef<HTMLDivElement>(null);

  // Calcular posición del popover relativo al trigger.
  // `bottom` = distancia desde el bottom del viewport al bottom del botón
  // → el popover queda alineado con el bottom del botón y crece hacia arriba.
  const computePos = () => {
    if (!triggerRef.current) return;
    const r = triggerRef.current.getBoundingClientRect();
    setPos({
      bottom: window.innerHeight - r.bottom,
      left: r.right + POPOVER_OFFSET,
    });
  };

  // Re-computar cuando se abre + listeners de cierre
  useEffect(() => {
    if (!open) return;
    computePos();
    const onClick = (e: MouseEvent) => {
      if (
        !popRef.current?.contains(e.target as Node) &&
        !triggerRef.current?.contains(e.target as Node)
      ) {
        setOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    const onScroll = () => computePos();
    window.addEventListener("mousedown", onClick);
    window.addEventListener("keydown", onKey);
    window.addEventListener("resize", onScroll);
    return () => {
      window.removeEventListener("mousedown", onClick);
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("resize", onScroll);
    };
  }, [open]);

  // Indicador visual: el botón se "ilumina" cuando warmth está activo
  // o estás en dark forzado, comunicando "hay preferencias personalizadas"
  const hasCustomization = warmth !== "off" || theme !== "system";

  return (
    <>
      <Tooltip
        label={expanded ? "Personalizar apariencia" : "Feeling"}
        side="right"
      >
        <button
          ref={triggerRef}
          type="button"
          onClick={() => setOpen((v) => !v)}
          className={`group relative rounded-[10px] transition-colors flex items-center gap-2.5 pressable w-full ${
            expanded ? "px-3 py-2" : "px-2 py-2.5 justify-center"
          } ${
            open
              ? "bg-surface text-ink"
              : hasCustomization
                ? "text-fg-1 hover:bg-surface/60"
                : "text-fg-2 hover:bg-surface/60 hover:text-fg-1"
          }`}
          aria-label="Personalizar apariencia"
          aria-expanded={open}
        >
          <Palette
            size={18}
            strokeWidth={2}
            className={`flex-none transition-colors ${
              hasCustomization ? "text-brand" : "text-fg-3 group-hover:text-fg-1"
            }`}
          />
          <AnimatePresence initial={false}>
            {expanded && (
              <motion.span
                key="feeling-label"
                variants={labelVariants as never}
                initial="collapsed"
                animate="expanded"
                exit="collapsed"
                className="text-sm font-semibold whitespace-nowrap flex-1 text-left"
              >
                Feeling
              </motion.span>
            )}
          </AnimatePresence>
          {/* Mini-dot brand cuando hay customización activa (solo colapsado) */}
          {!expanded && hasCustomization && (
            <span
              className="absolute top-1.5 right-1.5 w-1.5 h-1.5 rounded-full bg-brand"
              aria-hidden
            />
          )}
        </button>
      </Tooltip>

      {/* Popover en portal — escapa del overflow-hidden del sidebar */}
      {pos &&
        createPortal(
          <AnimatePresence>
            {open && (
              <motion.div
                ref={popRef}
                initial={{ opacity: 0, scale: 0.92, x: -8 }}
                animate={{ opacity: 1, scale: 1, x: 0 }}
                exit={{ opacity: 0, scale: 0.94, x: -4 }}
                transition={{ duration: 0.18, ease: [0.2, 0.8, 0.2, 1] }}
                style={{
                  bottom: pos.bottom,
                  left: pos.left,
                  width: POPOVER_W,
                  // El popover crece hacia arriba desde la esquina inferior
                  // izquierda — esa es la que está más cerca del botón.
                  transformOrigin: "left bottom",
                }}
                className="fixed z-[100] bg-surface border border-line rounded-[14px] shadow-2 p-3 backdrop-blur-md"
                role="dialog"
                aria-label="Personalizar apariencia"
              >
                {/* ── Sección: Modo ── */}
                <SectionLabel>Modo</SectionLabel>
                <SegmentedGroup>
                  <SegmentedOption
                    icon={<Sun size={14} />}
                    label="Claro"
                    active={theme === "light"}
                    onClick={() => setTheme("light")}
                  />
                  <SegmentedOption
                    icon={<Moon size={14} />}
                    label="Oscuro"
                    active={theme === "dark"}
                    onClick={() => setTheme("dark")}
                  />
                  <SegmentedOption
                    icon={<Monitor size={14} />}
                    label="Sistema"
                    active={theme === "system"}
                    onClick={() => setTheme("system")}
                  />
                </SegmentedGroup>
                <p className="text-[10.5px] text-fg-3 mt-1.5 leading-tight">
                  Actualmente: <strong className="text-fg-2">{resolvedTheme === "dark" ? "oscuro" : "claro"}</strong>
                </p>

                {/* Divisor sutil */}
                <div className="h-px bg-line/40 my-3" />

                {/* ── Sección: Tono cálido ── */}
                <SectionLabel>Tono cálido</SectionLabel>
                <SegmentedGroup>
                  <WarmthOption
                    label="Off"
                    value="off"
                    active={warmth === "off"}
                    onClick={() => setWarmth("off")}
                  />
                  <WarmthOption
                    label="Suave"
                    value="low"
                    active={warmth === "low"}
                    onClick={() => setWarmth("low")}
                  />
                  <WarmthOption
                    label="Medio"
                    value="medium"
                    active={warmth === "medium"}
                    onClick={() => setWarmth("medium")}
                  />
                  <WarmthOption
                    label="Fuerte"
                    value="high"
                    active={warmth === "high"}
                    onClick={() => setWarmth("high")}
                  />
                </SegmentedGroup>
                <p className="text-[10.5px] text-fg-3 mt-1.5 leading-tight">
                  Reduce el azul de la pantalla. Tipo lentes amarillos para compu.
                </p>
              </motion.div>
            )}
          </AnimatePresence>,
          document.body,
        )}
    </>
  );
}

/* ============================================================
 * Sub-componentes del popover
 * ============================================================ */

function SectionLabel({ children }: { children: React.ReactNode }) {
  return (
    <div className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em] mb-1.5">
      {children}
    </div>
  );
}

function SegmentedGroup({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex items-stretch gap-1 bg-bg-deep/60 border border-line-2 rounded-md p-1">
      {children}
    </div>
  );
}

function SegmentedOption({
  icon,
  label,
  active,
  onClick,
}: {
  icon?: React.ReactNode;
  label: string;
  active: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`pressable flex-1 inline-flex items-center justify-center gap-1.5 px-1.5 py-1.5 rounded text-[11.5px] font-semibold transition-all ${
        active
          ? "bg-brand text-white shadow-glow-soft"
          : "text-fg-2 hover:text-fg-1 hover:bg-surface/60"
      }`}
      aria-pressed={active}
    >
      {icon}
      {label}
    </button>
  );
}

/** Variante específica para warmth — incluye un mini-pip naranja que
 *  crece con el nivel (visual hint de "qué tan cálido"). */
function WarmthOption({
  label,
  value,
  active,
  onClick,
}: {
  label: string;
  value: Warmth;
  active: boolean;
  onClick: () => void;
}) {
  // Indicador chiquito del nivel (sólo cuando active)
  const dotSize =
    value === "off"
      ? 0
      : value === "low"
        ? 4
        : value === "medium"
          ? 6
          : 8;

  return (
    <button
      type="button"
      onClick={onClick}
      className={`pressable flex-1 relative inline-flex items-center justify-center gap-1.5 px-1.5 py-1.5 rounded text-[11.5px] font-semibold transition-all ${
        active
          ? "bg-brand text-white shadow-glow-soft"
          : "text-fg-2 hover:text-fg-1 hover:bg-surface/60"
      }`}
      aria-pressed={active}
      aria-label={`Tono cálido ${label}`}
    >
      {label}
      {dotSize > 0 && (
        <span
          className={`rounded-full ${active ? "bg-white/80" : "bg-brand/60"}`}
          style={{ width: dotSize, height: dotSize }}
          aria-hidden
        />
      )}
    </button>
  );
}

// Tipo helper para evitar warning de unused-import
export type { ThemePreference };
