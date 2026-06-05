/** AppLayout (Fase 13.2 + page transitions Fase 13.4.B).
 *
 * Sidebar `fixed` izquierda + `<main>` con padding-left dinámico que sigue
 * SOLO al estado pinned (no al hover temporal).
 *
 * Decisión clave: cuando el sidebar hace hover-expand, no empuja el main.
 * Crece sobre el contenido como un drawer. Eso evita layout shift y se
 * siente mucho más fluido (una expansión no disruptiva).
 *
 * Page transitions: el `<Outlet>` se envuelve en AnimatePresence + motion
 * con `key={location.pathname}`. Cambiar de ruta hace un cross-fade suave
 * (mode="wait" → la nueva ruta entra DESPUÉS de que la vieja salga). Sin
 * page transitions el cambio se sentía abrupto.
 */
import { Outlet, useLocation } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import Sidebar from "./Sidebar";
import SiaFab from "./SiaFab";
import { SidebarPinProvider, useSidebarPin } from "@/lib/useSidebarPin";
import { useReducedMotionPref } from "@/lib/useMediaQuery";

function LayoutShell() {
  const { pinned } = useSidebarPin();
  const location = useLocation();
  const reduce = useReducedMotionPref();
  return (
    // h-dvh (Dynamic Viewport Height) en lugar de h-screen para que el
    // contenido NO quede detrás de la URL bar de Chrome/Safari mobile.
    // Con h-screen (100vh), el viewport incluye la zona donde Chrome
    // overlay-ea la URL bar → el input del chat quedaba parcialmente
    // cortado. h-dvh se ajusta dinámicamente al chrome visible del browser.
    <div className="h-dvh relative overflow-hidden bg-bg ambient-mesh">
      <Sidebar />
      <main
        // padding-left controlado por pin state (no hover) → no shift.
        // En touch-primary `pinned` siempre es false → padding mínimo 64px.
        className="h-full flex flex-col overflow-hidden transition-[padding-left] duration-280 ease-out-soft"
        style={{
          paddingLeft: pinned ? "240px" : "64px",
        }}
      >
        {/* Page transition: cada ruta entra con fade + slide-up sutil,
            sale con fade + slide-down. mode="wait" evita overlap.
            Si el usuario pidió reduced-motion → crossfade plano sin Y. */}
        <AnimatePresence mode="wait">
          <motion.div
            key={location.pathname}
            initial={reduce ? { opacity: 0 } : { opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={reduce ? { opacity: 0 } : { opacity: 0, y: -4 }}
            transition={{
              duration: reduce ? 0.12 : 0.2,
              ease: [0.2, 0.8, 0.2, 1],
            }}
            className="h-full flex flex-col min-h-0"
          >
            <Outlet />
          </motion.div>
        </AnimatePresence>
      </main>
      {/* FAB global de Sia — presente en todas las páginas excepto /chat.
          Se renderiza como hermano del main, por lo que su position:fixed
          escapa al padding-left dinámico del sidebar (queda anclado al
          viewport completo). */}
      <SiaFab />
    </div>
  );
}

export default function AppLayout() {
  return (
    <SidebarPinProvider>
      <LayoutShell />
    </SidebarPinProvider>
  );
}
