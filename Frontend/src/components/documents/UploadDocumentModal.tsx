/** Modal para subir un documento (Fase 10.2). */
import { useEffect, useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  File as FileIcon,
  Loader2,
  Upload,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import type {
  Bus,
  Folder,
  UploadNameConflict,
  UploadOnConflict,
} from "@/lib/types";
import { Button, IconButton, ModalShell } from "@/components/ui";
import DocumentScopeFields, {
  type ScopeFieldsValue,
} from "./DocumentScopeFields";
import { formatDate, formatFileSize } from "./shared";

const ACCEPT =
  "application/pdf,.pdf," +
  "image/*,.jpg,.jpeg,.png,.webp,.heic,.heif,.gif,.bmp," +
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document,.docx," +
  ".doc," +
  "application/vnd.openxmlformats-officedocument.presentationml.presentation,.pptx," +
  ".ppt," +
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,.xlsx,.xlsm,.xls,.csv," +
  "application/xml,text/xml,.xml," +
  ".txt,.zip,.rar";

export default function UploadDocumentModal({
  initialFolderId,
  folders,
  buses,
  initialFile,
  onClose,
  onUploaded,
}: {
  initialFolderId: number | null;
  folders: Folder[];
  buses: Bus[];
  /** Si se abre por drag&drop, viene precargado. */
  initialFile?: File | null;
  onClose: () => void;
  onUploaded?: () => void;
}) {
  const queryClient = useQueryClient();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [file, setFile] = useState<File | null>(initialFile ?? null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [folderId, setFolderId] = useState<number | null>(initialFolderId);
  const [fechaVenc, setFechaVenc] = useState<string>("");
  const [scopeValue, setScopeValue] = useState<ScopeFieldsValue>({
    scope: "general",
    bus_id: null,
    bus_ids: [],
  });
  const [error, setError] = useState<string | null>(null);
  const [conflict, setConflict] = useState<UploadNameConflict | null>(null);

  useEffect(() => {
    if (initialFile && !name) {
      // Sugerir nombre = filename sin extensión
      const base = initialFile.name.replace(/\.[^.]+$/, "");
      setName(base);
    }
  }, [initialFile, name]);

  const uploadMutation = useMutation({
    mutationFn: (onConflict?: UploadOnConflict) => {
      if (!file) throw new Error("Falta el archivo");
      return api.uploadDocument(
        file,
        {
          name: name.trim(),
          description: description.trim() || null,
          folder_id: folderId,
          fecha_vencimiento: fechaVenc || null,
          scope: scopeValue.scope,
          bus_id: scopeValue.scope === "un_bus" ? scopeValue.bus_id : null,
          bus_ids:
            scopeValue.scope === "varios_buses" ? scopeValue.bus_ids : null,
        },
        onConflict,
      );
    },
    onSuccess: (result) => {
      if (result.kind === "conflict") {
        // Mostrar diálogo de conflict — el usuario elige qué hacer.
        setConflict(result.conflict);
        setError(null);
        return;
      }
      queryClient.invalidateQueries({ queryKey: ["library", "documents"] });
      onUploaded?.();
      onClose();
    },
    onError: (e: Error) => setError(e.message),
  });

  const handlePickFile = (f: File | null) => {
    setFile(f);
    setError(null);
    if (f && !name) {
      setName(f.name.replace(/\.[^.]+$/, ""));
    }
  };

  const canSubmit =
    !!file &&
    name.trim().length > 0 &&
    !uploadMutation.isPending &&
    (scopeValue.scope !== "un_bus" || scopeValue.bus_id != null) &&
    (scopeValue.scope !== "varios_buses" || scopeValue.bus_ids.length >= 2);

  const submitError =
    scopeValue.scope === "varios_buses" && scopeValue.bus_ids.length < 2
      ? "Para 'Varios buses' elige al menos 2."
      : null;

  return (
    <ModalShell open={true} onClose={onClose} zIndex={50}>
      <div className="relative w-[640px] max-w-[95vw] max-h-[92vh] overflow-auto bg-surface rounded-[18px] border border-line shadow-2 p-6 flex flex-col gap-5">
        <div className="flex items-center justify-between">
          <h3 className="m-0 text-[18px] font-bold text-ink tracking-tightest">
            Subir documento
          </h3>
          <IconButton
            icon={<X size={16} />}
            onClick={onClose}
            ariaLabel="Cerrar"
            className="!w-8 !h-8 shrink-0"
          />
        </div>

        {/* Selector de archivo */}
        <input
          ref={fileInputRef}
          type="file"
          accept={ACCEPT}
          onChange={(e) => handlePickFile(e.target.files?.[0] ?? null)}
          className="hidden"
        />
        {file ? (
          <div className="flex items-center gap-3 p-3 rounded-md bg-bg-deep border border-line">
            <FileIcon size={22} className="text-fg-3 flex-none" />
            <div className="min-w-0 flex-1">
              <div className="text-sm font-bold text-fg-1 truncate">
                {file.name}
              </div>
              <div className="text-xs text-fg-3">{formatFileSize(file.size)}</div>
            </div>
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="text-xs font-semibold text-brand hover:text-brand-700"
            >
              Cambiar
            </button>
          </div>
        ) : (
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="flex flex-col items-center justify-center gap-2 p-6 rounded-md border-2 border-dashed border-line hover:border-brand-200 hover:bg-bg-deep transition-colors text-fg-3"
          >
            <Upload size={26} />
            <span className="text-sm font-semibold">Elige un archivo</span>
            <span className="text-[11px]">PDF, imagen, Word, Excel, etc. (máx 15 MB)</span>
          </button>
        )}

        {/* Metadatos */}
        <div className="grid grid-cols-1 gap-4">
          <div className="flex flex-col gap-1">
            <label className="text-xs font-bold text-fg-2 uppercase tracking-[0.06em]">
              Nombre <span className="text-not-worked-strong">*</span>
            </label>
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Ej. SOAT K1R 2026"
              className="px-3 h-10 text-sm rounded-md border border-line bg-surface text-fg-1 focus:outline-none focus:border-brand"
            />
          </div>

          <div className="flex flex-col gap-1">
            <label className="text-xs font-bold text-fg-2 uppercase tracking-[0.06em]">
              Descripción (opcional)
            </label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={2}
              placeholder="Datos extra que ayuden a Sia a identificarlo (póliza N°, etc.)"
              className="px-3 py-2 text-sm rounded-md border border-line bg-surface text-fg-1 focus:outline-none focus:border-brand resize-none"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="flex flex-col gap-1">
              <label className="text-xs font-bold text-fg-2 uppercase tracking-[0.06em]">
                Carpeta
              </label>
              <select
                value={folderId ?? ""}
                onChange={(e) =>
                  setFolderId(e.target.value === "" ? null : Number(e.target.value))
                }
                className="px-3 h-10 text-sm rounded-md border border-line bg-surface text-fg-1 focus:outline-none focus:border-brand"
              >
                <option value="">— Raíz —</option>
                {folders.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex flex-col gap-1">
              <label className="text-xs font-bold text-fg-2 uppercase tracking-[0.06em]">
                Vencimiento (opcional)
              </label>
              <input
                type="date"
                value={fechaVenc}
                onChange={(e) => setFechaVenc(e.target.value)}
                className="px-3 h-10 text-sm rounded-md border border-line bg-surface text-fg-1 focus:outline-none focus:border-brand"
              />
            </div>
          </div>
        </div>

        {/* Scope + buses */}
        <DocumentScopeFields
          value={scopeValue}
          onChange={setScopeValue}
          buses={buses}
        />

        {(error || submitError) && (
          <div className="bg-not-worked-bg border border-not-worked text-not-worked-strong rounded-md p-3 text-sm">
            {submitError ?? error}
          </div>
        )}

        <div className="flex justify-end gap-2 mt-2">
          <Button variant="secondary" onClick={onClose}>
            Cancelar
          </Button>
          <Button
            variant="primary"
            disabled={!canSubmit}
            icon={
              uploadMutation.isPending ? (
                <Loader2 size={16} className="animate-spin" />
              ) : (
                <Upload size={16} />
              )
            }
            onClick={() => uploadMutation.mutate(undefined)}
          >
            {uploadMutation.isPending ? "Subiendo…" : "Subir"}
          </Button>
        </div>
      </div>

      {/* Diálogo de conflicto de nombre — apilado encima del modal. */}
      {conflict && (
        <NameConflictDialog
          conflict={conflict}
          newName={name.trim()}
          pending={uploadMutation.isPending}
          onCancel={() => setConflict(null)}
          onReplace={() => {
            setConflict(null);
            uploadMutation.mutate("replace");
          }}
          onKeepBoth={() => {
            setConflict(null);
            uploadMutation.mutate("auto_rename");
          }}
        />
      )}
    </ModalShell>
  );
}

function NameConflictDialog({
  conflict,
  newName,
  pending,
  onCancel,
  onReplace,
  onKeepBoth,
}: {
  conflict: UploadNameConflict;
  newName: string;
  pending: boolean;
  onCancel: () => void;
  onReplace: () => void;
  onKeepBoth: () => void;
}) {
  return (
    <ModalShell open={true} onClose={onCancel} zIndex={60}>
      <div className="relative w-[520px] max-w-[95vw] bg-surface rounded-[18px] border border-line shadow-2 p-6 flex flex-col gap-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-md bg-warn-bg/70 grid place-items-center shrink-0">
              <AlertTriangle size={16} className="text-warn" strokeWidth={2.4} />
            </div>
            <h3 className="m-0 text-[18px] font-bold text-ink tracking-tightest">
              Ya existe un documento con ese nombre
            </h3>
          </div>
        </div>

        <div className="text-sm text-fg-2">
          En esta carpeta ya hay un documento llamado{" "}
          <span className="font-bold text-fg-1">"{conflict.existing_name}"</span>
          {conflict.existing_original_filename && (
            <>
              {" "}
              (archivo original{" "}
              <span className="font-mono text-xs text-fg-3">
                {conflict.existing_original_filename}
              </span>
              , subido el {formatDate(conflict.existing_fecha_subida)})
            </>
          )}
          . ¿Qué quieres hacer con{" "}
          <span className="font-bold text-fg-1">"{newName}"</span>?
        </div>

        <div className="flex flex-col gap-2 mt-1">
          <button
            type="button"
            onClick={onKeepBoth}
            disabled={pending}
            className="w-full text-left p-3 rounded-md border border-line bg-surface hover:border-brand-200 hover:bg-bg-deep disabled:opacity-40 transition-colors"
          >
            <div className="text-sm font-bold text-fg-1">
              Mantener ambos
            </div>
            <div className="text-xs text-fg-3 mt-0.5">
              Se guardará como{" "}
              <span className="font-mono text-fg-2">
                "{conflict.suggested_name}"
              </span>
              . El documento existente no se toca.
            </div>
          </button>

          <button
            type="button"
            onClick={onReplace}
            disabled={pending}
            className="w-full text-left p-3 rounded-md border border-line bg-surface hover:border-not-worked hover:bg-not-worked-bg disabled:opacity-40 transition-colors"
          >
            <div className="text-sm font-bold text-fg-1">
              Reemplazar el existente
            </div>
            <div className="text-xs text-fg-3 mt-0.5">
              El documento existente se sobrescribe con este. No se puede
              deshacer.
            </div>
          </button>
        </div>

        <div className="flex justify-end gap-2 mt-1">
          <Button variant="secondary" onClick={onCancel} disabled={pending}>
            Cancelar
          </Button>
        </div>

        {pending && (
          <div className="text-xs text-fg-3 flex items-center gap-1.5 justify-center">
            <Loader2 size={12} className="animate-spin" />
            Procesando…
          </div>
        )}
      </div>
    </ModalShell>
  );
}
