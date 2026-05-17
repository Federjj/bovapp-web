import { NavLink } from "react-router-dom";
import {
  BarChart3,
  CalendarDays,
  Sparkles,
  FileText,
  Bus,
  type LucideIcon,
} from "lucide-react";

type NavItem = { to: string; label: string; Icon: LucideIcon };

const items: NavItem[] = [
  { to: "/dashboard", label: "Resumen", Icon: BarChart3 },
  { to: "/calendar", label: "Calendario", Icon: CalendarDays },
  { to: "/chat", label: "Asistente", Icon: Sparkles },
  { to: "/documents", label: "Documentos", Icon: FileText },
  { to: "/buses", label: "Buses", Icon: Bus },
];

export default function Sidebar() {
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
        {items.map(({ to, label, Icon }) => (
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
                {label}
              </>
            )}
          </NavLink>
        ))}
      </nav>

      <div className="mt-auto p-3 bg-surface rounded-md border border-line flex items-center gap-2.5">
        <div className="w-8 h-8 rounded-full bg-brand-200 text-brand-700 grid place-items-center font-bold text-sm">
          E
        </div>
        <div className="min-w-0">
          <div className="text-[13px] font-bold">Ramiro</div>
          <div className="text-[11px] text-fg-3">3 buses · Trujillo</div>
        </div>
      </div>
    </aside>
  );
}
