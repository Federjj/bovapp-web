/** useMediaQuery (Fase 13.4).
 *
 * Hook simple para suscribirse a un `window.matchMedia`. Re-renderiza el
 * componente cuando el match cambia (rotate, resize, etc).
 *
 * Uso:
 *   const isMobile = useMediaQuery("(max-width: 767px)");
 *   const isTouch = useMediaQuery("(hover: none)");
 *
 * Notas:
 *  - Soporta SSR (devuelve `false` cuando no hay window).
 *  - El listener se quita en unmount.
 */
import { useEffect, useState } from "react";

export function useMediaQuery(query: string): boolean {
  const [matches, setMatches] = useState<boolean>(() => {
    if (typeof window === "undefined") return false;
    return window.matchMedia(query).matches;
  });

  useEffect(() => {
    if (typeof window === "undefined") return;
    const mq = window.matchMedia(query);
    const handler = (e: MediaQueryListEvent) => setMatches(e.matches);
    // Sincronizar el estado por si el query cambió entre el render inicial
    // y el efecto (raro pero posible con hot-reload).
    setMatches(mq.matches);
    mq.addEventListener("change", handler);
    return () => mq.removeEventListener("change", handler);
  }, [query]);

  return matches;
}

/** Conveniencia: detecta dispositivos cuyo input primario NO es hover
 *  (touch screens — celulares, tablets). En esos casos queremos:
 *   - Desactivar el hover-expand de la sidebar.
 *   - Cualquier UX que dependa de hover.
 *  PCs con mouse devuelven false. */
export function useTouchPrimary(): boolean {
  return useMediaQuery("(hover: none)");
}

/** Conveniencia: mobile-narrow (< 768px). Útil para layouts más densos. */
export function useIsMobile(): boolean {
  return useMediaQuery("(max-width: 767px)");
}
