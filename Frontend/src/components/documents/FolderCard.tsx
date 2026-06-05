/** FolderCard (Fase 13.9.A — rediseño + Fase 13.4.J long-press).
 *
 * Tarjeta de carpeta en el grid principal. Rediseño aplicado:
 *  - rounded-[18px] consistente con dashboard/calendar
 *  - Motion entrance staggered (delay por index)
 *  - Hover refinado: y:-2 + shadow-glow-soft + border-brand/30
 *  - Folder icon orb más prominente con border-brand/15
 *  - Stripe brand sutil izquierda (consistencia visual con resto del rediseño)
 *  - Mini-badge con count de subcarpetas a la derecha
 *
 * Fase 13.4.J: long-press / right-click → menú contextual con
 * Renombrar y Eliminar. Los handlers se pasan como props (opcional —
 * si no se pasan, el menú no aparece). Esto permite que el callsite
 * decida si esa card debe ser editable o no.
 */
import { useState } from "react";
import { motion } from "framer-motion";
import { Folder as FolderIcon, Pencil, Trash2 } from "lucide-react";
import type { Folder } from "@/lib/types";
import { useLongPress, type LongPressPosition } from "@/lib/useLongPress";
import { useReducedMotionPref } from "@/lib/useMediaQuery";
import Tooltip from "@/components/Tooltip";
import CardContextMenu from "./CardContextMenu";

export default function FolderCard({
  folder,
  childCount,
  index = 0,
  onOpen,
  onRename,
  onDelete,
}: {
  folder: Folder;
  childCount: number;
  index?: number;
  onOpen: () => void;
  /** Opcional. Si no se pasa, no aparece "Renombrar" en el menú. */
  onRename?: (folder: Folder) => void;
  /** Opcional. Si no se pasa, no aparece "Eliminar" en el menú. */
  onDelete?: (folder: Folder) => void;
}) {
  const reduce = useReducedMotionPref();
  const [menuPos, setMenuPos] = useState<LongPressPosition | null>(null);
  const hasActions = !!onRename || !!onDelete;

  const longPress = useLongPress((pos) => {
    if (!hasActions) return;
    setMenuPos(pos);
  });

  return (
    <Tooltip label={folder.name} side="top" block>
      <motion.button
        initial={reduce ? { opacity: 0 } : { opacity: 0, y: 6 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{
          duration: reduce ? 0.12 : 0.22,
          delay: reduce ? 0 : Math.min(index * 0.025, 0.3),
          ease: [0.2, 0.8, 0.2, 1],
        }}
        whileHover={reduce ? undefined : { y: -2 }}
        // ORDEN IMPORTANTE: spread los handlers PRIMERO y el onClick
        // combinado DESPUÉS para que no quede sobrescrito. Si el último
        // gesto fue un long-press, consumeClick() devuelve true y
        // suprimimos onOpen para no abrir la carpeta tras elegir una
        // opción del menú contextual.
        {...longPress.handlers}
        onClick={(e) => {
          if (longPress.consumeClick()) {
            e.preventDefault();
            return;
          }
          onOpen();
        }}
        // select-none + touch-callout-none: durante el long-press el browser
        // mobile NO selecciona el texto de la card ni muestra el menú
        // nativo "copiar/seleccionar todo". Esos gestos competían con
        // nuestro menú contextual.
        style={{
          WebkitTouchCallout: "none",
          WebkitUserSelect: "none",
          userSelect: "none",
        }}
        className={`group pressable relative text-left bg-surface rounded-[18px] border border-line shadow-1 p-3.5 pl-4 flex items-center gap-3.5 hover:border-brand/30 hover:shadow-glow-soft transition-all duration-200 w-full overflow-hidden select-none ${
          longPress.pressing ? "scale-[0.985] border-brand/30" : ""
        }`}
      >
        {/* Stripe brand sutil izquierda */}
        <span
          className="absolute left-0 top-3 bottom-3 w-[3px] rounded-r-full bg-brand/40"
          aria-hidden
        />

        <div className="w-14 h-14 flex-none rounded-md bg-brand-50 border border-brand/15 grid place-items-center transition-transform duration-200 group-hover:scale-[1.04]">
          <FolderIcon size={26} className="text-brand" strokeWidth={1.8} />
        </div>
        <div className="min-w-0 flex-1">
          <div className="text-[14px] font-bold text-fg-1 truncate leading-tight">
            {folder.name}
          </div>
          <div className="text-[11px] text-fg-3 mt-1 flex items-center gap-1.5">
            <span>Carpeta</span>
            {childCount > 0 && (
              <>
                <span className="text-line-2">·</span>
                <span className="inline-flex items-center font-mono tabular font-bold text-fg-2">
                  {childCount}{" "}
                  {childCount === 1 ? "subcarpeta" : "subcarpetas"}
                </span>
              </>
            )}
          </div>
        </div>
      </motion.button>
      <CardContextMenu
        open={menuPos !== null}
        position={menuPos}
        onClose={() => setMenuPos(null)}
        items={[
          ...(onRename
            ? [
                {
                  key: "rename",
                  label: "Renombrar",
                  icon: <Pencil size={13} strokeWidth={2.4} />,
                  onSelect: () => onRename(folder),
                },
              ]
            : []),
          ...(onDelete
            ? [
                {
                  key: "delete",
                  label: "Eliminar",
                  icon: <Trash2 size={13} strokeWidth={2.4} />,
                  onSelect: () => onDelete(folder),
                  danger: true,
                },
              ]
            : []),
        ]}
      />
    </Tooltip>
  );
}
