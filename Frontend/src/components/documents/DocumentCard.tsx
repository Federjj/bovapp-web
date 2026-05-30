/** Tarjeta de documento en la lista (Fase 10.2). */
import type { LibraryDocument } from "@/lib/types";
import {
  expiryBadge,
  formatDate,
  formatFileSize,
  iconForExtension,
  isImageExtension,
} from "./shared";
import { api } from "@/lib/api";

interface BusesById {
  get(id: number): string | undefined;
}

export default function DocumentCard({
  document,
  busesById,
  onClick,
}: {
  document: LibraryDocument;
  busesById: BusesById;
  onClick: () => void;
}) {
  const { Icon, color } = iconForExtension(document.file_extension);
  const showThumb = isImageExtension(document.file_extension);
  const badge = expiryBadge(document.fecha_vencimiento);

  // Buses asociados: 1, varios o "todos"
  let busesLabel: string | null = null;
  if (document.scope === "todos_los_buses") {
    busesLabel = "todos los buses";
  } else if (document.scope === "un_bus" && document.bus_id != null) {
    busesLabel = busesById.get(document.bus_id) ?? `bus #${document.bus_id}`;
  } else if (document.scope === "varios_buses" && document.buses.length > 0) {
    busesLabel = document.buses
      .map((b) => b.alias ?? `bus #${b.bus_id}`)
      .join(", ");
  }

  return (
    <button
      onClick={onClick}
      className="text-left bg-surface rounded-[16px] border border-line shadow-1 p-3.5 flex gap-3.5 hover:border-brand-200 hover:shadow-2 transition-all duration-150 w-full"
    >
      {/* Thumbnail / icono */}
      <div className="w-16 h-16 flex-none rounded-md overflow-hidden bg-bg-deep border border-line grid place-items-center">
        {showThumb ? (
          <img
            src={api.documentFileUrl(document.id)}
            alt={document.name}
            loading="lazy"
            className="w-full h-full object-cover"
          />
        ) : (
          <Icon size={26} className={color} />
        )}
      </div>

      {/* Contenido */}
      <div className="min-w-0 flex-1">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0 flex-1">
            <div className="text-sm font-bold text-fg-1 truncate">
              {document.name}
            </div>
            <div className="text-xs text-fg-3 mt-0.5 flex items-center gap-1.5 flex-wrap">
              <span className="font-mono uppercase">
                {document.file_extension}
              </span>
              <span className="text-line-2">·</span>
              <span>{formatFileSize(document.file_size_bytes)}</span>
              <span className="text-line-2">·</span>
              <span>Subido {formatDate(document.fecha_subida)}</span>
            </div>
          </div>
          {badge && (
            <span
              title={badge.fullLabel}
              className={`px-2 py-0.5 rounded-pill text-[11px] font-bold flex-none whitespace-nowrap ${badge.tone}`}
            >
              {badge.label}
            </span>
          )}
        </div>

        {document.description && (
          <div className="text-xs text-fg-2 mt-1.5 line-clamp-2">
            {document.description}
          </div>
        )}

        {busesLabel && (
          <div className="mt-2 flex items-center gap-1.5 flex-wrap">
            <span className="px-2 py-0.5 rounded-pill bg-bg text-fg-2 border border-line text-[11px] font-mono font-bold lowercase truncate max-w-full">
              {busesLabel}
            </span>
          </div>
        )}
      </div>
    </button>
  );
}
