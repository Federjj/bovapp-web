/** Diálogo de confirmación antes de borrar una carpeta (Fase 10.2.5).
 *
 * Fetcha el summary del backend para mostrar cuántas subcarpetas y documentos
 * se van a borrar. Si la carpeta está vacía, el mensaje es más liviano; si
 * tiene contenido, el botón rojo deja claro que es destructivo y para siempre.
 */
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Loader2, Trash2, X } from "lucide-react";
import { api } from "@/lib/api";
import type { Folder } from "@/lib/types";
import { Button, IconButton } from "@/components/ui";

export default function DeleteFolderDialog({
  folder,
  pending,
  onCancel,
  onConfirm,
}: {
  folder: Folder;
  /** Mostramos el spinner mientras el deleteMutation está corriendo. */
  pending: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  const summaryQuery = useQuery({
    queryKey: ["library", "folder", folder.id, "summary"],
    queryFn: () => api.getFolderSummary(folder.id),
    staleTime: 0, // siempre fresco — borrado es destructivo
  });

  const summary = summaryQuery.data;
  const isEmpty =
    summary != null &&
    summary.total_documents === 0 &&
    summary.total_subfolders === 0;
  const hasContent = summary != null && !isEmpty;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div onClick={onCancel} className="absolute inset-0 bg-ink/55" />
      <div className="relative w-[520px] max-w-[95vw] bg-surface rounded-lg p-6 shadow-3 flex flex-col gap-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-not-worked-strong">
            <AlertTriangle size={20} />
            <h3 className="m-0 text-lg font-bold text-fg-1">
              Eliminar carpeta
            </h3>
          </div>
          <IconButton
            icon={<X size={18} />}
            onClick={onCancel}
            ariaLabel="Cerrar"
          />
        </div>

        {summaryQuery.isLoading ? (
          <div className="text-sm text-fg-3 py-4 flex items-center gap-2 justify-center">
            <Loader2 size={14} className="animate-spin" />
            Revisando el contenido…
          </div>
        ) : summaryQuery.error ? (
          <div className="text-sm text-not-worked-strong">
            No pude leer el contenido de la carpeta:{" "}
            {(summaryQuery.error as Error).message}
          </div>
        ) : (
          <>
            <div className="text-sm text-fg-2">
              {isEmpty ? (
                <>
                  La carpeta{" "}
                  <span className="font-bold text-fg-1">"{folder.name}"</span>{" "}
                  está vacía. ¿Querés eliminarla?
                </>
              ) : (
                <>
                  La carpeta{" "}
                  <span className="font-bold text-fg-1">"{folder.name}"</span>{" "}
                  tiene contenido. Al eliminarla,{" "}
                  <span className="font-bold text-not-worked-strong">
                    todo lo de adentro se borra definitivamente
                  </span>
                  . Esta acción no se puede deshacer.
                </>
              )}
            </div>

            {hasContent && summary && (
              <div className="bg-not-worked-bg/40 border border-not-worked/40 rounded-md p-3 flex flex-col gap-1.5 text-sm text-fg-2">
                {summary.total_documents > 0 && (
                  <div className="flex items-center justify-between">
                    <span>Se eliminarán</span>
                    <span className="font-bold text-not-worked-strong">
                      {summary.total_documents} documento
                      {summary.total_documents === 1 ? "" : "s"}
                    </span>
                  </div>
                )}
                {summary.total_subfolders > 0 && (
                  <div className="flex items-center justify-between">
                    <span>Se eliminarán</span>
                    <span className="font-bold text-not-worked-strong">
                      {summary.total_subfolders} subcarpeta
                      {summary.total_subfolders === 1 ? "" : "s"}
                    </span>
                  </div>
                )}
              </div>
            )}
          </>
        )}

        <div className="flex justify-end gap-2 mt-1">
          <Button variant="secondary" onClick={onCancel} disabled={pending}>
            Cancelar
          </Button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={pending || summaryQuery.isLoading}
            className="inline-flex items-center justify-center gap-2 px-4 h-10 rounded-md font-semibold text-sm text-white bg-not-worked-strong hover:opacity-90 disabled:opacity-40 transition-opacity"
          >
            {pending ? (
              <Loader2 size={14} className="animate-spin" />
            ) : (
              <Trash2 size={14} />
            )}
            {hasContent ? "Eliminar todo" : "Eliminar"}
          </button>
        </div>
      </div>
    </div>
  );
}
