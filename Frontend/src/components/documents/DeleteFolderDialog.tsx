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
import { Button, IconButton, ModalShell } from "@/components/ui";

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
    <ModalShell open={true} onClose={onCancel} zIndex={50}>
      <div className="relative w-[520px] max-w-[95vw] bg-surface rounded-[18px] border border-line shadow-2 overflow-hidden">
        {/* Header */}
        <div className="px-6 pt-5 pb-4 border-b border-line/40 flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-8 h-8 rounded-md bg-not-worked-bg/70 grid place-items-center shrink-0">
              <AlertTriangle size={16} className="text-not-worked-strong" strokeWidth={2.4} />
            </div>
            <h3 className="m-0 text-[18px] font-bold text-ink tracking-tightest leading-tight whitespace-nowrap">
              Eliminar carpeta
            </h3>
          </div>
          <IconButton
            icon={<X size={16} />}
            onClick={onCancel}
            ariaLabel="Cerrar"
            className="!w-8 !h-8 shrink-0"
          />
        </div>

        {/* Body */}
        <div className="px-6 py-5 flex flex-col gap-4">
          {summaryQuery.isLoading ? (
            <div className="text-[13px] text-fg-3 py-4 flex items-center gap-2 justify-center italic">
              <Loader2 size={14} className="animate-spin" />
              Revisando el contenido…
            </div>
          ) : summaryQuery.error ? (
            <div className="text-[13px] text-not-worked-strong">
              No pude leer el contenido de la carpeta:{" "}
              {(summaryQuery.error as Error).message}
            </div>
          ) : (
            <>
              <div className="text-[13.5px] text-fg-2 leading-relaxed">
                {isEmpty ? (
                  <>
                    La carpeta{" "}
                    <span className="font-bold text-fg-1">"{folder.name}"</span>{" "}
                    está vacía. ¿Quieres eliminarla?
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
                <div className="bg-not-worked-bg/40 border border-not-worked/30 rounded-md p-3 flex flex-col gap-1.5 text-[13px] text-fg-2">
                  {summary.total_documents > 0 && (
                    <div className="flex items-center justify-between gap-3">
                      <span>Se eliminarán</span>
                      <span className="font-mono tabular font-bold text-not-worked-strong whitespace-nowrap">
                        {summary.total_documents} documento
                        {summary.total_documents === 1 ? "" : "s"}
                      </span>
                    </div>
                  )}
                  {summary.total_subfolders > 0 && (
                    <div className="flex items-center justify-between gap-3">
                      <span>Se eliminarán</span>
                      <span className="font-mono tabular font-bold text-not-worked-strong whitespace-nowrap">
                        {summary.total_subfolders} subcarpeta
                        {summary.total_subfolders === 1 ? "" : "s"}
                      </span>
                    </div>
                  )}
                </div>
              )}
            </>
          )}

          {/* Botones */}
          <div className="flex gap-2 mt-1">
            <Button
              variant="secondary"
              onClick={onCancel}
              disabled={pending}
              className="flex-1 justify-center"
            >
              Cancelar
            </Button>
            <button
              type="button"
              onClick={onConfirm}
              disabled={pending || summaryQuery.isLoading}
              className="pressable flex-1 inline-flex items-center justify-center gap-2 px-4 h-10 rounded-md font-semibold text-sm text-white bg-not-worked-strong hover:opacity-90 disabled:opacity-40 transition-all"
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
    </ModalShell>
  );
}
