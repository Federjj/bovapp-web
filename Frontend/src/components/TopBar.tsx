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
    // Responsive (Fase 13.4.F+):
    //  - padding más compacto en mobile (px-4 vs px-8)
    //  - title 24px en mobile, 32px desktop
    //  - flex-wrap para que el action se baje a una segunda fila en mobile
    //    cuando no entra al lado del título
    <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-3 px-4 sm:px-8 py-4 sm:py-6 border-b border-line/60 bg-surface/40 backdrop-blur-sm flex-none">
      <div className="min-w-0">
        {eyebrow && (
          <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.08em] mb-1 sm:mb-1.5">
            {eyebrow}
          </div>
        )}
        <h1 className="m-0 text-[24px] sm:text-[32px] font-bold tracking-tightest text-ink leading-none">
          {title}
        </h1>
      </div>
      {action && (
        <div className="flex items-center gap-2 flex-wrap">{action}</div>
      )}
    </div>
  );
}
