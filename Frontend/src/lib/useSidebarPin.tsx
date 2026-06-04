/** Sidebar pin state (Fase 13.2 + mobile fix Fase 13.4.A).
 *
 * Distinguimos dos cosas:
 *  - `pinned`: el user clickeó el toggle. Cuando está pinned, el sidebar
 *    queda expandido permanentemente. Este es el único state que afecta
 *    el LAYOUT (la `<main>` reserva ese ancho).
 *  - `hovered`: hover temporal sobre el sidebar colapsado. Expande visual
 *    sobre el contenido SIN empujar nada. Cuando se va el mouse, vuelve.
 *
 * El estado efectivo para el render del sidebar = `pinned || hovered`.
 *
 * Persistimos solo `pinned` en localStorage. Default: pinned=true (la app
 * arranca con el sidebar abierto, igual que antes — el usuario decide si
 * lo colapsa).
 *
 * ── Comportamiento mobile (touch primary, `hover: none`) ──
 *  - El hover-expand se desactiva (touch no triggea hover correctamente:
 *    se queda pegado en hover hasta el próximo tap fuera).
 *  - `pinned` se fuerza a false (el sidebar pinneado a 240px ocuparía
 *    demasiado de la pantalla en celular).
 *  - Resultado: la sidebar siempre se ve en su versión colapsada de 64px
 *    en mobile. Los íconos solos son suficientes para navegar.
 *  - Cuando el usuario toca un NavLink se llama `collapseHover()` para
 *    limpiar cualquier hover residual.
 */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useTouchPrimary } from "./useMediaQuery";

const STORAGE_KEY = "bov_sidebar_pinned";
/** Delay al hover-enter para evitar expand accidental al pasar el mouse. */
const HOVER_ENTER_DELAY = 120;
/** Delay al hover-leave: más corto pero no instantáneo para que no parpadee
 * si el cursor cruza una zona muerta. */
const HOVER_LEAVE_DELAY = 80;

interface SidebarPinContextValue {
  /** El user pinneó el sidebar (toggleable). */
  pinned: boolean;
  /** Hover temporal está activo. */
  hovered: boolean;
  /** El que importa visualmente: pinned || hovered. */
  expanded: boolean;
  /** True si el dispositivo es touch-primary (no hace hover). */
  touchPrimary: boolean;
  /** Togglea el pin. */
  togglePin: () => void;
  /** Handlers para el `<aside>` — incluyen debounce. */
  onMouseEnter: () => void;
  onMouseLeave: () => void;
  /** Limpia el hover state (lo invocan los NavLink al navegar). */
  collapseHover: () => void;
}

const SidebarPinContext = createContext<SidebarPinContextValue | null>(null);

function readStoredPin(): boolean {
  if (typeof window === "undefined") return true;
  const v = localStorage.getItem(STORAGE_KEY);
  if (v === null) return true; // default: abierto
  return v === "1";
}

export function SidebarPinProvider({ children }: { children: ReactNode }) {
  const touchPrimary = useTouchPrimary();
  const [pinned, setPinned] = useState<boolean>(() => readStoredPin());
  const [hovered, setHovered] = useState(false);
  const enterTimerRef = useRef<number | null>(null);
  const leaveTimerRef = useRef<number | null>(null);

  // Persistir cambios de pin (sólo en desktop — en mobile no aplica)
  useEffect(() => {
    if (touchPrimary) return;
    localStorage.setItem(STORAGE_KEY, pinned ? "1" : "0");
  }, [pinned, touchPrimary]);

  // Cuando se cambia a touch-primary (raro pero posible: rotar tablet,
  // conectar/desconectar mouse), limpiar el hover state que pudo quedar
  // pegado del estado anterior.
  useEffect(() => {
    if (touchPrimary) {
      setHovered(false);
    }
  }, [touchPrimary]);

  const clearTimers = useCallback(() => {
    if (enterTimerRef.current !== null) {
      window.clearTimeout(enterTimerRef.current);
      enterTimerRef.current = null;
    }
    if (leaveTimerRef.current !== null) {
      window.clearTimeout(leaveTimerRef.current);
      leaveTimerRef.current = null;
    }
  }, []);

  // Limpiar timers en unmount
  useEffect(() => clearTimers, [clearTimers]);

  const togglePin = useCallback(() => {
    setPinned((p) => !p);
    // Al togglear, descartamos cualquier hover state pendiente
    clearTimers();
    setHovered(false);
  }, [clearTimers]);

  const onMouseEnter = useCallback(() => {
    // En touch-primary el hover no es real (queda pegado) → ignoramos.
    if (touchPrimary) return;
    // Si ya está pinned, el hover no aporta nada
    if (pinned) return;
    if (leaveTimerRef.current !== null) {
      window.clearTimeout(leaveTimerRef.current);
      leaveTimerRef.current = null;
    }
    if (hovered) return;
    enterTimerRef.current = window.setTimeout(() => {
      setHovered(true);
      enterTimerRef.current = null;
    }, HOVER_ENTER_DELAY);
  }, [pinned, hovered, touchPrimary]);

  const onMouseLeave = useCallback(() => {
    if (enterTimerRef.current !== null) {
      window.clearTimeout(enterTimerRef.current);
      enterTimerRef.current = null;
    }
    if (!hovered) return;
    leaveTimerRef.current = window.setTimeout(() => {
      setHovered(false);
      leaveTimerRef.current = null;
    }, HOVER_LEAVE_DELAY);
  }, [hovered]);

  /** Limpia el hover state inmediatamente (sin delay). Lo usa el Sidebar
   *  al hacer click en un NavLink → la sidebar se colapsa al navegar,
   *  evitando que en mobile/touch quede pegada abierta. */
  const collapseHover = useCallback(() => {
    clearTimers();
    setHovered(false);
  }, [clearTimers]);

  // En touch-primary la sidebar nunca se expande (ni pinned ni hovered)
  const expanded = touchPrimary ? false : pinned || hovered;
  // En touch-primary `pinned` no afecta el layout (siempre colapsada)
  const effectivePinned = touchPrimary ? false : pinned;

  const value = useMemo<SidebarPinContextValue>(
    () => ({
      pinned: effectivePinned,
      hovered,
      expanded,
      touchPrimary,
      togglePin,
      onMouseEnter,
      onMouseLeave,
      collapseHover,
    }),
    [
      effectivePinned,
      hovered,
      expanded,
      touchPrimary,
      togglePin,
      onMouseEnter,
      onMouseLeave,
      collapseHover,
    ],
  );

  return (
    <SidebarPinContext.Provider value={value}>
      {children}
    </SidebarPinContext.Provider>
  );
}

export function useSidebarPin(): SidebarPinContextValue {
  const ctx = useContext(SidebarPinContext);
  if (!ctx) {
    throw new Error(
      "useSidebarPin debe usarse dentro de <SidebarPinProvider>."
    );
  }
  return ctx;
}
