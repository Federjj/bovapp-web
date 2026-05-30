/** Tarjeta de carpeta en la lista del módulo Documentos (Fase 10.2).
 *
 * Aparece en el grid principal cuando estás navegando — al estilo File
 * Explorer / Finder. Click = entrá a la carpeta. */
import { Folder as FolderIcon } from "lucide-react";
import type { Folder } from "@/lib/types";

export default function FolderCard({
  folder,
  childCount,
  onOpen,
}: {
  folder: Folder;
  /** Subcarpetas directas (no hijos de hijos). */
  childCount: number;
  onOpen: () => void;
}) {
  return (
    <button
      onClick={onOpen}
      className="text-left bg-surface rounded-[16px] border border-line shadow-1 p-3.5 flex gap-3.5 hover:border-brand-200 hover:shadow-2 transition-all duration-150 w-full"
    >
      <div className="w-16 h-16 flex-none rounded-md bg-brand-50 border border-brand-100 grid place-items-center">
        <FolderIcon size={28} className="text-brand" strokeWidth={1.8} />
      </div>
      <div className="min-w-0 flex-1 flex flex-col justify-center">
        <div className="text-sm font-bold text-fg-1 truncate">
          {folder.name}
        </div>
        <div className="text-xs text-fg-3 mt-0.5">
          {childCount === 0
            ? "Carpeta"
            : `Carpeta · ${childCount} subcarpeta${childCount === 1 ? "" : "s"}`}
        </div>
      </div>
    </button>
  );
}
