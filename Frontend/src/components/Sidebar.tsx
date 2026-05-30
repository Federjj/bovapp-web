import { useState } from "react";
import { NavLink } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  BarChart3,
  Bell,
  Building2,
  CalendarDays,
  Coins,
  Sparkles,
  FileText,
  Receipt,
  Bus,
  LogOut,
  ShieldCheck,
  type LucideIcon,
} from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/useAuth";

type NavItem = { to: string; label: string; Icon: LucideIcon };

const items: NavItem[] = [
  { to: "/dashboard", label: "Resumen", Icon: BarChart3 },
  { to: "/calendar", label: "Calendario", Icon: CalendarDays },
  { to: "/gastos", label: "Gastos", Icon: Coins },
  { to: "/invoices", label: "Facturas", Icon: Receipt },
  { to: "/chat", label: "Asistente", Icon: Sparkles },
  { to: "/documents", label: "Documentos", Icon: FileText },
  { to: "/notifications", label: "Notificaciones", Icon: Bell },
  { to: "/buses", label: "Buses", Icon: Bus },
  { to: "/business", label: "Mi empresa", Icon: Building2 },
];

export default function Sidebar() {
  const { user, logout } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);

  // Badge de notificaciones: refetch cada 60s para mantenerlo fresco sin
  // pegar mucho al server. Window focus también dispara refetch.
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
    <aside className="w-60 flex-none bg-bg-deep border-r border-line flex flex-col px-3 py-5">
      <div className="flex items-center gap-2.5 px-2 pb-6">
        <div className="w-8 h-8 rounded-md bg-brand grid place-items-center text-white font-bold">
          b
        </div>
        <span className="text-xl font-extrabold tracking-tight text-ink">
          bov<span className="text-brand">App</span>
        </span>
      </div>

      <nav className="flex flex-col gap-0.5">
        {items.map(({ to, label, Icon }) => {
          // El item de notificaciones lleva badge con count de no-leídas.
          const showBadge = to === "/notifications" && unreadCount > 0;
          return (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `flex items-center gap-2.5 px-3 py-2.5 rounded-[10px] font-semibold text-sm transition-colors ${
                  isActive
                    ? "bg-surface text-ink shadow-1"
                    : "text-fg-2 hover:bg-surface/60"
                }`
              }
            >
              {({ isActive }) => (
                <>
                  <Icon
                    size={18}
                    strokeWidth={isActive ? 2.2 : 2}
                    className={isActive ? "text-brand-500" : "text-fg-3"}
                  />
                  <span className="flex-1">{label}</span>
                  {showBadge && (
                    <span className="inline-flex items-center justify-center min-w-[20px] h-5 px-1.5 rounded-pill bg-not-worked text-white text-[11px] font-bold">
                      {unreadCount > 99 ? "99+" : unreadCount}
                    </span>
                  )}
                </>
              )}
            </NavLink>
          );
        })}
      </nav>

      <div className="mt-auto relative">
        {/* Popover menú user (Logout) */}
        {menuOpen && (
          <>
            <button
              type="button"
              onClick={() => setMenuOpen(false)}
              className="fixed inset-0 z-10 cursor-default"
              aria-label="Cerrar menú"
            />
            <div className="absolute z-20 bottom-full left-0 right-0 mb-2 bg-surface rounded-md border border-line shadow-2 py-1">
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

        <button
          type="button"
          onClick={() => setMenuOpen((v) => !v)}
          className="w-full p-3 bg-surface rounded-md border border-line flex items-center gap-2.5 hover:bg-surface/80 transition-colors text-left"
          aria-label="Menú de usuario"
        >
          <div className="w-8 h-8 rounded-full bg-brand-200 text-brand-700 grid place-items-center font-bold text-sm flex-none">
            {initial}
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-[13px] font-bold text-ink truncate">
              {user?.display_name ?? "—"}
            </div>
            <div className="text-[11px] text-fg-3 truncate flex items-center gap-1">
              {user?.is_superadmin && (
                <ShieldCheck size={10} className="text-brand flex-none" />
              )}
              {user?.email || (user?.is_superadmin ? "superadmin" : "sesión activa")}
            </div>
          </div>
        </button>
      </div>
    </aside>
  );
}
