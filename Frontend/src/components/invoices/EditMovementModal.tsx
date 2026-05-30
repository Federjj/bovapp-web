import { useQuery } from "@tanstack/react-query";
import { X } from "lucide-react";
import { api } from "@/lib/api";
import { IconButton } from "@/components/ui";
import RegisteredMovementCard from "./RegisteredMovementCard";

/** Modal para modificar un gasto/ingreso registrado. Envuelve el editor
 * `RegisteredMovementCard` en un modal apilado. Con `showFactura` muestra la
 * factura vinculada (ver / subir / reemplazar). */
export default function EditMovementModal({
  kind,
  movementId,
  onClose,
  onUnlinked,
  showFactura = false,
}: {
  kind: "gasto" | "ingreso";
  movementId: number;
  onClose: () => void;
  /** Tras quitar el movimiento del calendario. */
  onUnlinked: () => void;
  showFactura?: boolean;
}) {
  const busesQuery = useQuery({ queryKey: ["buses"], queryFn: api.listBuses });
  return (
    <div className="fixed inset-0 z-[65] flex items-center justify-center p-4">
      <div onClick={onClose} className="absolute inset-0 bg-ink/55" />
      <div className="relative w-[560px] max-w-[95vw] max-h-[90vh] bg-surface rounded-lg shadow-3 flex flex-col overflow-hidden">
        <div className="flex items-center justify-between px-6 py-4 border-b border-line flex-none">
          <h3 className="m-0 text-lg font-bold">
            Modificar {kind} registrado
          </h3>
          <IconButton icon={<X size={18} />} onClick={onClose} ariaLabel="Cerrar" />
        </div>
        <div className="p-5 overflow-auto">
          <RegisteredMovementCard
            kind={kind}
            movementId={movementId}
            buses={busesQuery.data ?? []}
            showFactura={showFactura}
            onUnlinked={() => {
              onUnlinked();
              onClose();
            }}
          />
        </div>
      </div>
    </div>
  );
}
