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

/** Conveniencia: tablet-y-arriba (≥ 768px). Útil para condicionar layouts
 *  que requieren al menos 2 columnas o un sidebar permanente. */
export function useIsTabletUp(): boolean {
  return useMediaQuery("(min-width: 768px)");
}

/** prefers-reduced-motion (Fase 13.4.E).
 *
 *  Hay una regla CSS global que mata `animation`/`transition` cuando el
 *  usuario lo pide. Pero framer-motion NO usa CSS para sus animaciones
 *  (usa Web Animations API), así que esa regla no las apaga.
 *
 *  Este hook permite condicionar variants de framer en componentes
 *  estratégicos (page transitions, stagger heavy en listas, brand-pulse
 *  intenso, etc).
 *
 *  Patrón de uso:
 *     const reduce = useReducedMotionPref();
 *     <motion.div
 *       initial={reduce ? false : { opacity: 0, y: 8 }}
 *       animate={{ opacity: 1, y: 0 }}
 *       transition={{ duration: reduce ? 0 : 0.3 }}
 *     />
 *
 *  Framer-motion ya exporta su `useReducedMotion`, pero centralizamos acá
 *  para tener una API consistente con `useIsMobile`/`useTouchPrimary` y
 *  para poder cambiar la implementación si hace falta (ej. añadir un
 *  override desde settings del usuario en el futuro). */
export function useReducedMotionPref(): boolean {
  return useMediaQuery("(prefers-reduced-motion: reduce)");
}
