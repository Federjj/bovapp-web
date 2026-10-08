/** Sidebar (Fase 13.2 — retráctil + hover expand + glass).
 *
 * Estados visuales:
 *  - colapsado (64px): solo iconos centrados, sin labels
 *  - expandido (240px): iconos + labels + badges
 *  - hover-expandido: igual que expandido pero NO empuja el contenido
 *    (el `aside` es `fixed`)
 *
 * Animaciones aplicadas (ver useSidebarPin para el modelo):
 *  - Width: motion.aside con ease-out-soft 280ms
 *  - Labels: scale 0.95 + opacity 0 → scale 1 + opacity 1 (no "aparecen
 *    de la nada")
 *  - Icono activo: indicador de pill verde a la izquierda (color brand)
 */
import { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { NavLink } from "react-router-dom";
import SiaOrb from "@/components/SiaOrb";
import { useQuery } from "@tanstack/react-query";
import {
  BarChart3,
  Bell,
  Building2,
  CalendarDays,
  ChevronsLeft,
  ChevronsRight,
  Coins,
  Sparkles,
  FileText,
  Receipt,
  ScrollText,
  Bus,
  LogOut,
  ShieldCheck,
  type LucideIcon,
} from "lucide-react";
import FeelingMenu from "@/components/FeelingMenu";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/useAuth";
import { useSidebarPin } from "@/lib/useSidebarPin";

type NavItem = { to: string; label: string; Icon: LucideIcon };

const items: NavItem[] = [
  { to: "/dashboard", label: "Resumen", Icon: BarChart3 },
  { to: "/calendar", label: "Calendario", Icon: CalendarDays },
  { to: "/gastos", label: "Gastos", Icon: Coins },
  { to: "/invoices", label: "Facturas", Icon: Receipt },
  { to: "/facturacion", label: "Facturación", Icon: ScrollText },
  { to: "/chat", label: "Asistente", Icon: Sparkles },
  { to: "/documents", label: "Documentos", Icon: FileText },
  { to: "/notifications", label: "Notificaciones", Icon: Bell },
  { to: "/buses", label: "Buses", Icon: Bus },
  { to: "/business", label: "Mi empresa", Icon: Building2 },
];

const COLLAPSED_PX = 64;
const EXPANDED_PX = 240;

/** Variants para labels que aparecen/desaparecen.
 *  Nada en el mundo real aparece de la nada → scale 0.92 + opacity. */
const labelVariants = {
  collapsed: {
    opacity: 0,
    x: -6,
    transition: { duration: 0.16, ease: [0.4, 0, 1, 1] as [number, number, number, number] },
  },
  expanded: {
    opacity: 1,
    x: 0,
    transition: { duration: 0.22, ease: [0.2, 0.8, 0.2, 1] as [number, number, number, number] },
  },
};

export default function Sidebar() {
  const { user, logout } = useAuth();
  const {
    pinned,
    expanded,
    touchPrimary,
    togglePin,
    onMouseEnter,
    onMouseLeave,
    collapseHover,
  } = useSidebarPin();
  const [menuOpen, setMenuOpen] = useState(false);

  const notifCountsQuery = useQuery({
    queryKey: ["notification-counts"],
    queryFn: api.getNotificationCounts,
    refetchInterval: 60_000,
    staleTime: 30_000,
  });
  const unreadCount = notifCountsQuery.data?.unread ?? 0;

  const initial =
    (user?.display_name?.trim()?.[0] || user?.email?.trim()?.[0] || "?").toUpperCase();

  return (
    <motion.aside
      onMouseEnter={onMouseEnter}
      onMouseLeave={onMouseLeave}
      initial={false}
      animate={{ width: expanded ? EXPANDED_PX : COLLAPSED_PX }}
      transition={{ duration: 0.28, ease: [0.2, 0.8, 0.2, 1] }}
      // Fixed para que hover-expand no empuje el main (ver AppLayout).
      // Glass tinted con borde sutil para que se sienta una capa que flota.
      className="fixed inset-y-0 left-0 z-30 flex flex-col py-4 glass-tinted border-r border-line overflow-hidden"
      // Sombra glow brand del lado derecho cuando expanded — sutil presencia
      style={{
        boxShadow: expanded
          ? "4px 0 32px rgb(20 82 94 / 0.04), 0 0 0 1px var(--glass-border)"
          : undefined,
      }}
    >
      {/* ─── Header con logo + toggle pin ─── */}
      <div
        className={`flex items-center gap-2.5 px-3 mb-4 ${
          expanded ? "justify-between" : "justify-center"
        }`}
      >
        <div className="flex items-center gap-2.5 overflow-hidden">
          <div className="w-9 h-9 rounded-md bg-brand grid place-items-center text-white font-bold flex-none shadow-glow-brand">
            b
          </div>
          <AnimatePresence initial={false}>
            {expanded && (
              <motion.span
                key="logo-text"
                variants={labelVariants}
                initial="collapsed"
                animate="expanded"
                exit="collapsed"
                className="text-xl font-extrabold tracking-tight text-ink whitespace-nowrap"
              >
                bov<span className="text-brand">App</span>
              </motion.span>
            )}
          </AnimatePresence>
        </div>

        {/* Toggle pin — solo visible cuando expanded Y no es touch-primary.
            En mobile/touch el pin no aplica (la sidebar siempre queda colapsada). */}
        <AnimatePresence initial={false}>
          {expanded && !touchPrimary && (
            <motion.button
              key="pin-toggle"
              type="button"
              onClick={togglePin}
              variants={labelVariants}
              initial="collapsed"
              animate="expanded"
              exit="collapsed"
              className="w-7 h-7 grid place-items-center rounded-md text-fg-3 hover:text-fg-1 hover:bg-surface/60 transition-colors flex-none pressable"
              aria-label={pinned ? "Colapsar sidebar" : "Mantener sidebar abierto"}
              title={pinned ? "Colapsar (Ctrl+B)" : "Mantener abierto"}
            >
              {pinned ? <ChevronsLeft size={16} /> : <ChevronsRight size={16} />}
            </motion.button>
          )}
        </AnimatePresence>
      </div>

      {/* ─── Nav items ─── */}
      <nav className="flex flex-col gap-0.5 px-2 flex-1 overflow-y-auto overflow-x-hidden">
        {items.map(({ to, label, Icon }) => {
          const showBadge = to === "/notifications" && unreadCount > 0;
          return (
            <NavLink
              key={to}
              to={to}
              title={!expanded ? label : undefined}
              onClick={collapseHover}
              className={({ isActive }) =>
                `relative flex items-center gap-3 rounded-[10px] font-semibold text-sm transition-colors group pressable ${
                  expanded ? "px-3 py-2.5" : "px-2 py-2.5 justify-center"
                } ${
                  isActive
                    ? "bg-surface text-ink shadow-1"
                    : "text-fg-2 hover:bg-surface/60 hover:text-fg-1"
                }`
              }
            >
              {({ isActive }) => (
                <>
                  {/* Indicador activo: pill brand al borde izquierdo */}
                  {isActive && (
                    <motion.span
                      layoutId="sidebar-active-pill"
                      className="absolute left-0 top-1.5 bottom-1.5 w-[3px] rounded-r bg-brand"
                      transition={{ duration: 0.24, ease: [0.2, 0.8, 0.2, 1] }}
                    />
                  )}
                  {to === "/chat" ? (
                    // Excepción: la ruta "Asistente" usa el SiaOrb
                    // (esfera cristalina con agua girando) como identidad
                    // visual de Sia. NO usa el Sparkles genérico de la
                    // lista de items para que se distinga fácil — es lo
                    // que el padre del usuario va a buscar para hablar
                    // con Sia.
                    <span className="flex-none w-[18px] h-[18px] grid place-items-center">
                      <SiaOrb size={18} />
                    </span>
                  ) : (
                    <Icon
                      size={18}
                      strokeWidth={isActive ? 2.2 : 2}
                      className={`flex-none ${
                        isActive ? "text-brand" : "text-fg-3 group-hover:text-fg-1"
                      }`}
                    />
                  )}
                  <AnimatePresence initial={false}>
                    {expanded && (
                      <motion.span
                        key="label"
                        variants={labelVariants}
                        initial="collapsed"
                        animate="expanded"
                        exit="collapsed"
                        className="flex-1 whitespace-nowrap"
                      >
                        {label}
                      </motion.span>
                    )}
                  </AnimatePresence>
                  {showBadge && (
                    <span
                      className={`inline-flex items-center justify-center min-w-[18px] h-[18px] px-1.5 rounded-pill bg-not-worked text-white text-[10px] font-bold flex-none ${
                        !expanded ? "absolute top-1 right-1 min-w-[16px] h-[16px] text-[9px]" : ""
                      }`}
                    >
                      {unreadCount > 99 ? "99+" : unreadCount}
                    </span>
                  )}
                </>
              )}
            </NavLink>
          );
        })}
      </nav>

      {/* ─── Footer: feeling (tema + warmth en 1) + usuario ─── */}
      <div className="px-2 mt-2 relative flex flex-col gap-1.5">
        {/* Botón "Feeling" — abre popover con Modo (claro/oscuro/sistema)
            + Tono cálido (off/suave/medio/fuerte). Consolida los 2 botones
            que había antes (theme + warmth) en uno solo → sidebar más limpia. */}
        <FeelingMenu expanded={expanded} labelVariants={labelVariants} />

        {/* Popover menú user (Logout) — solo accesible expandido */}
        {menuOpen && expanded && (
          <>
            <button
              type="button"
              onClick={() => setMenuOpen(false)}
              className="fixed inset-0 z-10 cursor-default"
              aria-label="Cerrar menú"
            />
            <div className="absolute z-20 bottom-full left-2 right-2 mb-2 bg-surface rounded-md border border-line shadow-2 py-1 overflow-hidden">
              <button
                type="button"
                onClick={() => {
                  setMenuOpen(false);
                  void logout();
                }}
                className="w-full flex items-center gap-2 px-3 py-2 text-sm text-fg-1 hover:bg-bg-deep transition-colors"
              >
                <LogOut size={14} className="text-fg-3" />
                Cerrar sesión
              </button>
            </div>
          </>
        )}

        {/* Card de usuario — adapta el contenido al estado */}
        <button
          type="button"
          onClick={() => {
            // Cuando está colapsado, click hace logout directo (no hay menu)
            if (expanded) setMenuOpen((v) => !v);
            else void logout();
          }}
          className={`relative w-full bg-surface rounded-md border border-line flex items-center hover:bg-surface/80 transition-colors text-left pressable overflow-hidden ${
            expanded ? "p-3 gap-2.5" : "p-2 justify-center"
          }`}
          aria-label={expanded ? "Menú de usuario" : "Cerrar sesión"}
          title={!expanded ? `${user?.display_name ?? ""} — click para cerrar sesión` : undefined}
        >
          <div className="w-8 h-8 rounded-full bg-brand-200 text-brand-700 grid place-items-center font-bold text-sm flex-none">
            {initial}
          </div>
          <AnimatePresence initial={false}>
            {expanded && (
              <motion.div
                key="user-info"
                variants={labelVariants}
                initial="collapsed"
                animate="expanded"
                exit="collapsed"
                className="min-w-0 flex-1 overflow-hidden"
              >
                <div className="text-[13px] font-bold text-ink truncate">
                  {user?.display_name ?? "—"}
                </div>
                <div className="text-[11px] text-fg-3 truncate flex items-center gap-1">
                  {user?.is_superadmin && (
                    <ShieldCheck size={10} className="text-brand flex-none" />
                  )}
                  {user?.email || (user?.is_superadmin ? "superadmin" : "sesión activa")}
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </button>
      </div>
    </motion.aside>
  );
}
