/** TopBar (Fase 13.3.A — rediseño).
 *
 * Header de página: eyebrow chiquito uppercase + título grande + action slot.
 * El TopBar es un hermano flex-none de un contenedor con `overflow-auto`,
 * así que naturalmente queda "fijo" arriba mientras el contenido scrollea.
 *
 * Decisiones de diseño:
 *  - Title 32px (antes 28) — escala Apple-like con tracking -0.022em
 *  - Bg distinto al contenido (`bg-surface/40` con backdrop-blur) → diferencia
 *    visual + sensación de capa flotante
 *  - Border bottom muy sutil (`border-line/60`) — separador sin peso
 *  - Padding vertical generoso (py-6) para respirar
 */
import type { ReactNode } from "react";

export default function TopBar({
  title,
  eyebrow,
  action,
}: {
  title: string;
  eyebrow?: string;
  action?: ReactNode;
}) {
  return (
    <div
      className="flex items-end justify-between px-8 py-6 border-b border-line/60 bg-surface/40 backdrop-blur-sm flex-none"
    >
      <div>
        {eyebrow && (
          <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.08em] mb-1.5">
            {eyebrow}
          </div>
        )}
        <h1 className="m-0 text-[32px] font-bold tracking-tightest text-ink leading-none">
          {title}
        </h1>
      </div>
      {action && <div className="flex items-center gap-2">{action}</div>}
    </div>
  );
}
