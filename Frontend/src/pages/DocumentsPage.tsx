/** Página principal del módulo Documentos (Fase 10.2).
 *
 * Layout split:
 *  - Sidebar izquierdo (240 px): árbol de carpetas.
 *  - Main: TopBar + barra de filtros + grid de tarjetas.
 *
 * Drag&drop global → abre `UploadDocumentModal` con el archivo precargado.
 */
import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  ChevronRight,
  FileText,
  Search,
  Upload,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import type {
  Bus,
  DocumentListFilters,
  DocumentScope,
  Folder,
  LibraryDocument,
} from "@/lib/types";
import { useFileDrop } from "@/lib/useFileDrop";
import TopBar from "@/components/TopBar";
import { Button } from "@/components/ui";
import FolderTree from "@/components/documents/FolderTree";
import FolderCard from "@/components/documents/FolderCard";
import DocumentCard from "@/components/documents/DocumentCard";
import UploadDocumentModal from "@/components/documents/UploadDocumentModal";
import DocumentDetailModal from "@/components/documents/DocumentDetailModal";

type VencFilter = "todos" | "vencidos" | "proximos_30";

interface UploadModalState {
  open: boolean;
  initialFile?: File | null;
}

export default function DocumentsPage() {
  const [selectedFolderId, setSelectedFolderId] = useState<number | null>(null);
  const [q, setQ] = useState("");
  const [extension, setExtension] = useState("");
  const [busFilter, setBusFilter] = useState<number[]>([]);
  const [scopeFilter, setScopeFilter] = useState<DocumentScope | "">("");
  const [vencFilter, setVencFilter] = useState<VencFilter>("todos");
  const [globalSearch, setGlobalSearch] = useState(false);
  const [uploadModal, setUploadModal] = useState<UploadModalState>({
    open: false,
  });
  const [selected, setSelected] = useState<LibraryDocument | null>(null);

  const foldersQuery = useQuery({
    queryKey: ["library", "folders"],
    queryFn: () => api.listFolders(),
  });
  const busesQuery = useQuery({ queryKey: ["buses"], queryFn: api.listBuses });

  // Filtros derivados para la API
  const apiFilters: DocumentListFilters = useMemo(() => {
    const f: DocumentListFilters = {};
    // Si hay búsqueda activa o filtros, ignoramos el folder y buscamos global.
    const hasFilters =
      q.trim().length > 0 ||
      extension.trim().length > 0 ||
      busFilter.length > 0 ||
      scopeFilter !== "" ||
      vencFilter !== "todos";

    if (!hasFilters && !globalSearch) {
      if (selectedFolderId == null) f.in_root = true;
      else f.folder_id = selectedFolderId;
    } else if (!globalSearch && selectedFolderId != null) {
      // Filtros activos + carpeta seleccionada: filtramos dentro de esa carpeta.
      f.folder_id = selectedFolderId;
    }
    if (q.trim()) f.q = q.trim();
    if (extension.trim()) f.extension = extension.trim().replace(/^\./, "");
    if (busFilter.length > 0) f.bus_ids = busFilter;
    if (scopeFilter !== "") f.scope = scopeFilter;
    if (vencFilter === "vencidos") f.vencidos = true;
    else if (vencFilter === "proximos_30") {
      const today = new Date();
      const in30 = new Date(today);
      in30.setDate(in30.getDate() + 30);
      const toIso = (d: Date) => d.toISOString().slice(0, 10);
      f.vence_antes = toIso(in30);
      f.vence_despues = toIso(today);
    }
    return f;
  }, [
    q,
    extension,
    busFilter,
    scopeFilter,
    vencFilter,
    selectedFolderId,
    globalSearch,
  ]);

  const documentsQuery = useQuery({
    queryKey: ["library", "documents", apiFilters],
    queryFn: () => api.listDocuments(apiFilters),
  });

  const busesById = useMemo(() => {
    const map = new Map<number, Bus>();
    busesQuery.data?.forEach((b) => map.set(b.id, b));
    return {
      get: (id: number) => map.get(id)?.alias,
    };
  }, [busesQuery.data]);

  // Drag&drop global → abre modal con archivo
  const { over: dragOver, handlers: dropHandlers } = useFileDrop((file) => {
    setUploadModal({ open: true, initialFile: file });
  });

  const documents = documentsQuery.data ?? [];
  const folders = foldersQuery.data ?? [];
  const buses = busesQuery.data ?? [];

  const selectedFolder = useMemo(
    () => folders.find((f) => f.id === selectedFolderId) ?? null,
    [folders, selectedFolderId]
  );

  const breadcrumbs = useMemo(
    () => buildBreadcrumbs(folders, selectedFolderId),
    [folders, selectedFolderId]
  );

  // Subcarpetas directas de la carpeta actual (o de la raíz).
  const subFolders = useMemo(
    () =>
      folders
        .filter((f) => (f.parent_folder_id ?? null) === selectedFolderId)
        .sort((a, b) => a.name.localeCompare(b.name, "es")),
    [folders, selectedFolderId]
  );

  // Conteo de subcarpetas por folder_id (para mostrar en FolderCard).
  const childCountByFolderId = useMemo(() => {
    const counts = new Map<number, number>();
    for (const f of folders) {
      if (f.parent_folder_id != null) {
        counts.set(
          f.parent_folder_id,
          (counts.get(f.parent_folder_id) ?? 0) + 1
        );
      }
    }
    return counts;
  }, [folders]);

  const hasActiveFilters =
    q.trim().length > 0 ||
    extension.trim().length > 0 ||
    busFilter.length > 0 ||
    scopeFilter !== "" ||
    vencFilter !== "todos";

  const clearFilters = () => {
    setQ("");
    setExtension("");
    setBusFilter([]);
    setScopeFilter("");
    setVencFilter("todos");
  };

  const toggleBusFilter = (id: number) => {
    setBusFilter((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  return (
    <div className="relative h-full flex flex-col" {...dropHandlers}>
      {dragOver && (
        <div className="fixed inset-0 z-40 pointer-events-none flex items-center justify-center">
          <div className="bg-brand-50/95 border-2 border-dashed border-brand rounded-xl px-8 py-6 flex flex-col items-center gap-2 shadow-3">
            <Upload size={32} className="text-brand" />
            <span className="text-base font-bold text-brand">
              Soltá para subir el documento
            </span>
          </div>
        </div>
      )}

      <TopBar
        title="Documentos"
        eyebrow="Biblioteca"
        action={
          <Button
            variant="primary"
            icon={<Upload size={16} />}
            onClick={() => setUploadModal({ open: true })}
          >
            Subir documento
          </Button>
        }
      />

      <div className="flex-1 flex min-h-0">
        {/* Sidebar carpetas */}
        <aside className="w-64 flex-none border-r border-line bg-surface">
          <FolderTree
            folders={folders}
            selectedFolderId={selectedFolderId}
            onSelect={(id) => {
              setSelectedFolderId(id);
              setGlobalSearch(false);
            }}
          />
        </aside>

        {/* Main */}
        <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
          {/* Breadcrumbs + búsqueda global */}
          <div className="flex items-center justify-between px-6 py-3 border-b border-line bg-surface">
            <div className="flex items-center gap-2 text-sm min-w-0 flex-1">
              {/* Back: sube al folder padre (o a raíz). Deshabilitado si ya
                  estás en raíz o estás en búsqueda global. */}
              {(() => {
                const canGoBack = !globalSearch && selectedFolderId !== null;
                const parentId = selectedFolder?.parent_folder_id ?? null;
                return (
                  <button
                    type="button"
                    onClick={() => setSelectedFolderId(parentId)}
                    disabled={!canGoBack}
                    title={canGoBack ? "Volver a la carpeta anterior" : "Ya estás en la raíz"}
                    className="flex-none w-7 h-7 grid place-items-center rounded-md text-fg-3 hover:bg-bg-deep hover:text-fg-1 disabled:opacity-30 disabled:hover:bg-transparent disabled:hover:text-fg-3 disabled:cursor-default transition-colors"
                    aria-label="Volver"
                  >
                    <ArrowLeft size={16} />
                  </button>
                );
              })()}

              {globalSearch ? (
                <span className="text-fg-2 font-semibold">
                  Búsqueda global
                </span>
              ) : breadcrumbs.length === 0 ? (
                <span className="text-fg-2 font-semibold">Raíz</span>
              ) : (
                <div className="flex items-center gap-1.5 min-w-0 flex-1">
                  <button
                    type="button"
                    onClick={() => setSelectedFolderId(null)}
                    className="text-fg-3 hover:text-fg-1 truncate"
                  >
                    Raíz
                  </button>
                  {breadcrumbs.map((f, idx) => (
                    <span key={f.id} className="flex items-center gap-1.5 min-w-0">
                      <ChevronRight size={12} className="text-fg-3 flex-none" />
                      <button
                        type="button"
                        onClick={() => setSelectedFolderId(f.id)}
                        className={`truncate ${
                          idx === breadcrumbs.length - 1
                            ? "text-fg-1 font-semibold"
                            : "text-fg-3 hover:text-fg-1"
                        }`}
                      >
                        {f.name}
                      </button>
                    </span>
                  ))}
                </div>
              )}
            </div>
            <label className="flex items-center gap-2 text-xs text-fg-3 cursor-pointer">
              <input
                type="checkbox"
                checked={globalSearch}
                onChange={(e) => setGlobalSearch(e.target.checked)}
                className="accent-brand"
              />
              Buscar en todas las carpetas
            </label>
          </div>

          {/* Filtros */}
          <div className="flex items-center gap-2 px-6 py-3 border-b border-line bg-surface flex-wrap">
            <div className="relative flex-1 min-w-[200px]">
              <Search
                size={14}
                className="absolute left-3 top-1/2 -translate-y-1/2 text-fg-3"
              />
              <input
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Buscar por nombre o descripción…"
                className="w-full pl-9 pr-3 h-9 text-sm rounded-md border border-line bg-surface text-fg-1 focus:outline-none focus:border-brand"
              />
            </div>
            <input
              value={extension}
              onChange={(e) => setExtension(e.target.value)}
              placeholder="Extensión (pdf, jpg…)"
              className="w-36 px-3 h-9 text-sm rounded-md border border-line bg-surface text-fg-1 font-mono focus:outline-none focus:border-brand"
            />
            <select
              value={scopeFilter}
              onChange={(e) => setScopeFilter(e.target.value as DocumentScope | "")}
              className="w-40 px-2 h-9 text-sm rounded-md border border-line bg-surface text-fg-1 focus:outline-none focus:border-brand"
            >
              <option value="">Todos los alcances</option>
              <option value="general">General</option>
              <option value="un_bus">Un bus</option>
              <option value="varios_buses">Varios buses</option>
              <option value="todos_los_buses">Todos los buses</option>
            </select>
            <select
              value={vencFilter}
              onChange={(e) => setVencFilter(e.target.value as VencFilter)}
              className="w-44 px-2 h-9 text-sm rounded-md border border-line bg-surface text-fg-1 focus:outline-none focus:border-brand"
            >
              <option value="todos">Vencimiento: todos</option>
              <option value="vencidos">Vencidos</option>
              <option value="proximos_30">Vencen en ≤30 días</option>
            </select>
            {hasActiveFilters && (
              <button
                type="button"
                onClick={clearFilters}
                className="text-xs font-semibold text-fg-3 hover:text-fg-1 px-2 inline-flex items-center gap-1"
              >
                <X size={12} />
                Limpiar
              </button>
            )}
          </div>

          {/* Chips de buses */}
          {buses.length > 0 && (
            <div className="flex items-center gap-1.5 px-6 py-2 border-b border-line bg-bg-deep overflow-x-auto">
              <span className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] flex-none">
                Buses:
              </span>
              {buses.map((b) => {
                const active = busFilter.includes(b.id);
                return (
                  <button
                    key={b.id}
                    type="button"
                    onClick={() => toggleBusFilter(b.id)}
                    className={`px-2.5 py-1 text-[11px] font-mono font-bold lowercase rounded-pill border transition-colors flex-none ${
                      active
                        ? "bg-brand text-white border-brand"
                        : "bg-surface text-fg-2 border-line hover:border-brand-200"
                    }`}
                  >
                    {b.alias}
                  </button>
                );
              })}
            </div>
          )}

          {/* Lista */}
          <div className="flex-1 overflow-auto p-6">
            {documentsQuery.error && (
              <div className="bg-not-worked-bg border border-not-worked text-not-worked-strong rounded-md p-4 text-sm mb-4">
                Error cargando los documentos:{" "}
                {(documentsQuery.error as Error).message}
              </div>
            )}

            {(() => {
              if (documentsQuery.isLoading) {
                return (
                  <div className="bg-surface rounded-[16px] border border-line p-10 text-center text-fg-3">
                    Cargando documentos…
                  </div>
                );
              }

              // Mostramos carpetas solo cuando estás navegando, no cuando estás
              // filtrando o buscando global (ahí solo importan documentos).
              const showFolders =
                !hasActiveFilters && !globalSearch && subFolders.length > 0;

              const isEmpty = documents.length === 0 && !showFolders;
              if (isEmpty) {
                return (
                  <EmptyState
                    hasActiveFilters={hasActiveFilters}
                    folderName={selectedFolder?.name ?? null}
                    onUpload={() => setUploadModal({ open: true })}
                  />
                );
              }

              return (
                <div className="flex flex-col gap-6">
                  {showFolders && (
                    <section>
                      <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-3 px-1">
                        Carpetas · {subFolders.length}
                      </div>
                      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
                        {subFolders.map((f) => (
                          <FolderCard
                            key={f.id}
                            folder={f}
                            childCount={childCountByFolderId.get(f.id) ?? 0}
                            onOpen={() => setSelectedFolderId(f.id)}
                          />
                        ))}
                      </div>
                    </section>
                  )}

                  <section>
                    <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-3 px-1">
                      {documents.length === 0
                        ? "Sin documentos en esta carpeta"
                        : `Documentos · ${documents.length}`}
                    </div>
                    {documents.length === 0 ? (
                      <div className="bg-surface rounded-[16px] border border-line p-6 text-center text-sm text-fg-3">
                        Entrá a una subcarpeta o subí un archivo aquí.
                      </div>
                    ) : (
                      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
                        {documents.map((d) => (
                          <DocumentCard
                            key={d.id}
                            document={d}
                            busesById={busesById}
                            onClick={() => setSelected(d)}
                          />
                        ))}
                      </div>
                    )}
                  </section>
                </div>
              );
            })()}
          </div>
        </div>
      </div>

      {uploadModal.open && (
        <UploadDocumentModal
          initialFolderId={selectedFolderId}
          folders={folders}
          buses={buses}
          initialFile={uploadModal.initialFile}
          onClose={() => setUploadModal({ open: false })}
        />
      )}

      {selected && (
        <DocumentDetailModal
          key={selected.id}
          document={selected}
          folders={folders}
          buses={buses}
          onClose={() => setSelected(null)}
        />
      )}
    </div>
  );
}

function buildBreadcrumbs(folders: Folder[], folderId: number | null): Folder[] {
  if (folderId == null) return [];
  const byId = new Map(folders.map((f) => [f.id, f]));
  const path: Folder[] = [];
  let cur = byId.get(folderId);
  let guard = 0;
  while (cur && guard < 100) {
    path.unshift(cur);
    if (cur.parent_folder_id == null) break;
    cur = byId.get(cur.parent_folder_id);
    guard += 1;
  }
  return path;
}

function EmptyState({
  hasActiveFilters,
  folderName,
  onUpload,
}: {
  hasActiveFilters: boolean;
  folderName: string | null;
  onUpload: () => void;
}) {
  return (
    <div className="bg-surface rounded-[16px] border border-line shadow-1 p-12 flex flex-col items-center gap-4 text-center">
      <div className="w-16 h-16 rounded-full bg-brand-50 grid place-items-center text-brand">
        <FileText size={30} />
      </div>
      <div>
        <div className="text-lg font-bold text-fg-1">
          {hasActiveFilters
            ? "No hay documentos con esos filtros"
            : folderName
            ? `"${folderName}" está vacía`
            : "Todavía no subiste ningún documento"}
        </div>
        <div className="text-sm text-fg-3 mt-1 max-w-md">
          Subí cualquier archivo (PDF, foto, Word, Excel…). Sia podrá leerlo
          después para responder preguntas sobre vencimientos, datos del bus, etc.
        </div>
      </div>
      {!hasActiveFilters && (
        <Button variant="primary" icon={<Upload size={16} />} onClick={onUpload}>
          Subir documento
        </Button>
      )}
    </div>
  );
}
