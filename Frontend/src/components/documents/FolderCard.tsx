/** FolderCard (Fase 13.9.A — rediseño).
 *
 * Tarjeta de carpeta en el grid principal. Rediseño aplicado:
 *  - rounded-[18px] consistente con dashboard/calendar
 *  - Motion entrance staggered (delay por index)
 *  - Hover refinado: y:-2 + shadow-glow-soft + border-brand/30
 *  - Folder icon orb más prominente con border-brand/15
 *  - Stripe brand sutil izquierda (consistencia visual con resto del rediseño)
 *  - Mini-badge con count de subcarpetas a la derecha
 */
import { motion } from "framer-motion";
import { Folder as FolderIcon } from "lucide-react";
import type { Folder } from "@/lib/types";
import Tooltip from "@/components/Tooltip";

export default function FolderCard({
  folder,
  childCount,
  index = 0,
  onOpen,
}: {
  folder: Folder;
  childCount: number;
  index?: number;
  onOpen: () => void;
}) {
  return (
    <Tooltip label={folder.name} side="top" block>
      <motion.button
        initial={{ opacity: 0, y: 6 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{
          duration: 0.22,
          delay: Math.min(index * 0.025, 0.3),
          ease: [0.2, 0.8, 0.2, 1],
        }}
        whileHover={{ y: -2 }}
        onClick={onOpen}
        className="group pressable relative text-left bg-surface rounded-[18px] border border-line shadow-1 p-3.5 pl-4 flex items-center gap-3.5 hover:border-brand/30 hover:shadow-glow-soft transition-all duration-200 w-full overflow-hidden"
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
    </Tooltip>
  );
}
