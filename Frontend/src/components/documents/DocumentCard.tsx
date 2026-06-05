/** DocumentCard (Fase 13.9.A — rediseño + Fase 13.4.J long-press).
 *
 * Aplica el mismo patrón que InvoiceCard: rounded-[18px], stripe izquierda
 * (color por extensión), motion entrance, hover refinado, chip de buses
 * con bg-bg-deep.
 *
 * Fase 13.4.J: long-press / right-click → menú contextual con Editar,
 * Renombrar y Eliminar. "Editar" abre el detalle igual que el tap normal
 * pero lo incluimos para que el menú sea consistente con FolderCard y para
 * que en mobile aparezca como acción explícita.
 */
import { useState } from "react";
import { motion } from "framer-motion";
import { Eye, Pencil, Trash2 } from "lucide-react";
import type { LibraryDocument } from "@/lib/types";
import {
  expiryBadge,
  formatDate,
  formatFileSize,
  iconForExtension,
  isImageExtension,
  stripeForExtension,
} from "./shared";
import { api } from "@/lib/api";
import { useLongPress, type LongPressPosition } from "@/lib/useLongPress";
import { useReducedMotionPref } from "@/lib/useMediaQuery";
import Tooltip from "@/components/Tooltip";
import CardContextMenu from "./CardContextMenu";

interface BusesById {
  get(id: number): string | undefined;
}

export default function DocumentCard({
  document,
  busesById,
  index = 0,
  onClick,
  onRename,
  onDelete,
}: {
  document: LibraryDocument;
  busesById: BusesById;
  index?: number;
  onClick: () => void;
  /** Opcional. Si no se pasa, no aparece "Renombrar" en el menú. */
  onRename?: (doc: LibraryDocument) => void;
  /** Opcional. Si no se pasa, no aparece "Eliminar" en el menú. */
  onDelete?: (doc: LibraryDocument) => void;
}) {
  const reduce = useReducedMotionPref();
  const [menuPos, setMenuPos] = useState<LongPressPosition | null>(null);
  const hasActions = !!onRename || !!onDelete;
  const longPress = useLongPress((pos) => {
    if (!hasActions) return;
    setMenuPos(pos);
  });
  const { Icon, color } = iconForExtension(document.file_extension);
  const showThumb = isImageExtension(document.file_extension);
  const badge = expiryBadge(document.fecha_vencimiento);
  const stripe = stripeForExtension(document.file_extension);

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
    <Tooltip label={document.name} side="top" block>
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
        // suprimimos onClick para no abrir el detalle tras elegir una
        // opción del menú contextual.
        {...longPress.handlers}
        onClick={(e) => {
          if (longPress.consumeClick()) {
            e.preventDefault();
            return;
          }
          onClick();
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
        className={`group pressable relative text-left bg-surface rounded-[18px] border border-line shadow-1 p-3.5 pl-4 flex gap-3.5 hover:border-brand/30 hover:shadow-glow-soft transition-all duration-200 w-full overflow-hidden select-none ${
          longPress.pressing ? "scale-[0.985] border-brand/30" : ""
        }`}
      >
      {/* Stripe izquierda con color del tipo de archivo */}
      <span
        className={`absolute left-0 top-3 bottom-3 w-[3px] rounded-r-full ${stripe}`}
        aria-hidden
      />

      {/* Thumbnail / icono */}
      <div className="w-16 h-16 flex-none rounded-md overflow-hidden bg-bg-deep border border-line-2 grid place-items-center transition-transform duration-200 group-hover:scale-[1.03]">
        {showThumb ? (
          <img
            src={api.documentFileUrl(document.id)}
            alt={document.name}
            loading="lazy"
            className="w-full h-full object-cover"
          />
        ) : (
          <Icon size={24} className={color} strokeWidth={2.2} />
        )}
      </div>

      {/* Contenido */}
      <div className="min-w-0 flex-1 flex flex-col gap-1.5">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0 flex-1">
            <div className="text-[13.5px] font-bold text-fg-1 truncate leading-tight">
              {document.name}
            </div>
            <div className="text-[11px] text-fg-3 mt-0.5 flex items-center gap-1.5 flex-wrap">
              <span className="font-mono tabular uppercase">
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
              className={`px-2 py-0.5 rounded-pill text-[10.5px] font-bold flex-none whitespace-nowrap ${badge.tone}`}
            >
              {badge.label}
            </span>
          )}
        </div>

        {document.description && (
          <div className="text-[12px] text-fg-2 line-clamp-2 leading-snug">
            {document.description}
          </div>
        )}

        {busesLabel && (
          <div className="mt-auto flex items-center gap-1.5 flex-wrap">
            <span className="inline-flex items-center px-2 py-0.5 rounded-pill bg-bg-deep text-fg-2 text-[10.5px] font-mono font-bold lowercase border border-line-2 truncate max-w-full">
              {busesLabel}
            </span>
          </div>
        )}
      </div>
      </motion.button>
      <CardContextMenu
        open={menuPos !== null}
        position={menuPos}
        onClose={() => setMenuPos(null)}
        items={[
          {
            key: "edit",
            label: "Ver / editar",
            icon: <Eye size={13} strokeWidth={2.4} />,
            onSelect: onClick,
          },
          ...(onRename
            ? [
                {
                  key: "rename",
                  label: "Renombrar",
                  icon: <Pencil size={13} strokeWidth={2.4} />,
                  onSelect: () => onRename(document),
                },
              ]
            : []),
          ...(onDelete
            ? [
                {
                  key: "delete",
                  label: "Eliminar",
                  icon: <Trash2 size={13} strokeWidth={2.4} />,
                  onSelect: () => onDelete(document),
                  danger: true,
                },
              ]
            : []),
        ]}
      />
    </Tooltip>
  );
}
