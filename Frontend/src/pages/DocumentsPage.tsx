/** Página principal del módulo Documentos (Fase 10.2).
 *
 * Layout split:
 *  - Sidebar izquierdo (240 px): árbol de carpetas.
 *  - Main: TopBar + barra de filtros + grid de tarjetas.
 *
 * Drag&drop global → abre `UploadDocumentModal` con el archivo precargado.
 */
import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import {
  AlertCircle,
  ArrowLeft,
  ChevronDown,
  ChevronRight,
  FileText,
  FolderPlus,
  FolderTree as FolderTreeIcon,
  Loader2,
  Search,
  SlidersHorizontal,
  Trash2,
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
import { useIsMobile } from "@/lib/useMediaQuery";
import TopBar from "@/components/TopBar";
import Tooltip from "@/components/Tooltip";
import { Button, ModalShell } from "@/components/ui";
import FolderTree from "@/components/documents/FolderTree";
import FolderCard from "@/components/documents/FolderCard";
import DocumentCard from "@/components/documents/DocumentCard";
import UploadDocumentModal from "@/components/documents/UploadDocumentModal";
import DocumentDetailModal from "@/components/documents/DocumentDetailModal";
import DeleteFolderDialog from "@/components/documents/DeleteFolderDialog";
import RenameDialog from "@/components/documents/RenameDialog";

type VencFilter = "todos" | "vencidos" | "proximos_45";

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
  // Mobile-only: drawer del FolderTree. En desktop el aside vive siempre.
  const [folderDrawerOpen, setFolderDrawerOpen] = useState(false);
  // Mobile-only: filtros avanzados (extensión + alcances + vencimiento +
  // chips de buses) ocultos por default. Liberamos ~200px verticales para
  // que las cards de carpetas/documentos tengan más espacio en pantalla.
  // En sm+ los filtros viven inline como siempre.
  const [mobileFiltersOpen, setMobileFiltersOpen] = useState(false);
  const isMobile = useIsMobile();
  const queryClient = useQueryClient();

  // Long-press → menu contextual: estado para los modales que se abren al
  // elegir Renombrar / Eliminar en una FolderCard o DocumentCard.
  const [renameFolder, setRenameFolder] = useState<Folder | null>(null);
  const [deleteFolder, setDeleteFolder] = useState<Folder | null>(null);
  const [renameDoc, setRenameDoc] = useState<LibraryDocument | null>(null);
  const [deleteDoc, setDeleteDoc] = useState<LibraryDocument | null>(null);
  // Crear nueva carpeta desde mobile (botón sobre la lista).
  const [creatingFolder, setCreatingFolder] = useState(false);
  const [renameError, setRenameError] = useState<string | null>(null);

  const renameFolderMutation = useMutation({
    mutationFn: (vars: { id: number; name: string }) =>
      api.updateFolder(vars.id, { name: vars.name }),
    onSuccess: () => {
      setRenameFolder(null);
      setRenameError(null);
      queryClient.invalidateQueries({ queryKey: ["library", "folders"] });
    },
    onError: (e: Error) => setRenameError(e.message),
  });

  const renameDocMutation = useMutation({
    mutationFn: (vars: { id: number; name: string }) =>
      api.updateDocument(vars.id, { name: vars.name }),
    onSuccess: () => {
      setRenameDoc(null);
      setRenameError(null);
      queryClient.invalidateQueries({ queryKey: ["library", "documents"] });
    },
    onError: (e: Error) => setRenameError(e.message),
  });

  const deleteDocMutation = useMutation({
    mutationFn: (id: number) => api.deleteDocument(id),
    onSuccess: () => {
      setDeleteDoc(null);
      queryClient.invalidateQueries({ queryKey: ["library", "documents"] });
    },
  });

  const createFolderMutation = useMutation({
    mutationFn: (name: string) =>
      api.createFolder({
        name,
        parent_folder_id: selectedFolderId,
      }),
    onSuccess: (folder) => {
      setCreatingFolder(false);
      setRenameError(null);
      queryClient.invalidateQueries({ queryKey: ["library", "folders"] });
      // Saltar a la nueva carpeta para que el usuario vea que se creó.
      setSelectedFolderId(folder.id);
    },
    onError: (e: Error) => setRenameError(e.message),
  });

  const deleteFolderMutation = useMutation({
    mutationFn: (vars: { id: number; cascade: boolean }) =>
      api.deleteFolder(vars.id, vars.cascade),
    onSuccess: (_void, vars) => {
      // Si estabas dentro de la carpeta borrada, te subimos al padre.
      const wasSelected = selectedFolderId === vars.id;
      const parent =
        foldersQuery.data?.find((f) => f.id === vars.id)?.parent_folder_id ??
        null;
      setDeleteFolder(null);
      queryClient.invalidateQueries({ queryKey: ["library", "folders"] });
      queryClient.invalidateQueries({ queryKey: ["library", "documents"] });
      if (wasSelected) setSelectedFolderId(parent);
    },
  });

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
    else if (vencFilter === "proximos_45") {
      // 45 días = la ventana de los avisos. Fecha LOCAL (toISOString es UTC:
      // en Lima después de las 7 p. m. ya daba "mañana").
      const today = new Date();
      const in45 = new Date(today);
      in45.setDate(in45.getDate() + 45);
      const toIso = (d: Date) =>
        `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
      f.vence_antes = toIso(in45);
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
      {/* Drag overlay con motion + halo pulse (consistente con chat/invoices) */}
      <AnimatePresence>
        {dragOver && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.18 }}
            className="absolute inset-3 z-40 rounded-[18px] border-2 border-dashed border-brand bg-brand-50/90 backdrop-blur-sm flex flex-col items-center justify-center pointer-events-none"
          >
            <div className="w-14 h-14 rounded-full bg-brand text-white grid place-items-center mb-3 shadow-glow-brand animate-brand-pulse">
              <Upload size={22} strokeWidth={2.4} />
            </div>
            <span className="text-base font-bold text-brand">
              Suelta para subir el documento
            </span>
            <span className="text-sm text-fg-3 mt-1">
              Sia podrá leerlo después para responder preguntas sobre él
            </span>
          </motion.div>
        )}
      </AnimatePresence>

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
        {/* Sidebar carpetas — drawer en mobile, embebido en md+. */}
        {/* Backdrop solo en mobile cuando el drawer está abierto. */}
        <AnimatePresence>
          {isMobile && folderDrawerOpen && (
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.18 }}
              onClick={() => setFolderDrawerOpen(false)}
              className="fixed inset-0 z-40 bg-ink/40 backdrop-blur-sm md:hidden"
              aria-hidden
            />
          )}
        </AnimatePresence>
        <AnimatePresence>
          {(!isMobile || folderDrawerOpen) && (
            <motion.aside
              key="folder-aside"
              initial={isMobile ? { x: -280 } : false}
              animate={{ x: 0 }}
              exit={isMobile ? { x: -280 } : { x: 0 }}
              transition={{ duration: 0.24, ease: [0.2, 0.8, 0.2, 1] }}
              className={
                isMobile
                  ? "fixed inset-y-0 left-0 z-50 w-72 max-w-[85vw] border-r border-line bg-surface backdrop-blur-sm flex flex-col md:hidden"
                  : "w-64 flex-none border-r border-line/40 bg-bg-deep/40 backdrop-blur-sm hidden md:block"
              }
            >
              <FolderTree
                folders={folders}
                selectedFolderId={selectedFolderId}
                onSelect={(id) => {
                  setSelectedFolderId(id);
                  setGlobalSearch(false);
                  // Cerrar el drawer en mobile al elegir una carpeta para
                  // que el usuario vea inmediatamente el contenido.
                  if (isMobile) setFolderDrawerOpen(false);
                }}
              />
            </motion.aside>
          )}
        </AnimatePresence>

        {/* Main */}
        <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
          {/* Breadcrumbs + búsqueda global */}
          <div className="flex items-center justify-between gap-2 px-4 sm:px-6 py-3 border-b border-line/40 flex-wrap">
            <div className="flex items-center gap-2 text-[13px] min-w-0 flex-1">
              {/* Botón "Carpetas" — solo en mobile, abre el drawer del tree.
                  En md+ el aside ya está visible permanentemente. */}
              <Tooltip label="Ver árbol de carpetas" side="bottom">
                <button
                  type="button"
                  onClick={() => setFolderDrawerOpen(true)}
                  className="pressable md:hidden flex-none w-7 h-7 grid place-items-center rounded-md text-fg-3 hover:bg-bg-deep hover:text-fg-1 transition-colors"
                  aria-label="Abrir carpetas"
                >
                  <FolderTreeIcon size={14} strokeWidth={2.2} />
                </button>
              </Tooltip>
              {(() => {
                const canGoBack = !globalSearch && selectedFolderId !== null;
                const parentId = selectedFolder?.parent_folder_id ?? null;
                return (
                  <Tooltip
                    label={
                      canGoBack
                        ? "Volver a la carpeta anterior"
                        : "Ya estás en la raíz"
                    }
                    side="bottom"
                  >
                    <button
                      type="button"
                      onClick={() => setSelectedFolderId(parentId)}
                      disabled={!canGoBack}
                      className="pressable flex-none w-7 h-7 grid place-items-center rounded-md text-fg-3 hover:bg-bg-deep hover:text-fg-1 disabled:opacity-30 disabled:hover:bg-transparent disabled:hover:text-fg-3 disabled:cursor-default transition-colors"
                      aria-label="Volver"
                    >
                      <ArrowLeft size={14} strokeWidth={2.2} />
                    </button>
                  </Tooltip>
                );
              })()}

              {globalSearch ? (
                <span className="text-fg-1 font-bold">Búsqueda global</span>
              ) : breadcrumbs.length === 0 ? (
                <span className="text-fg-1 font-bold">Raíz</span>
              ) : (
                <div className="flex items-center gap-1.5 min-w-0 flex-1">
                  <button
                    type="button"
                    onClick={() => setSelectedFolderId(null)}
                    className="text-fg-3 hover:text-fg-1 truncate transition-colors"
                  >
                    Raíz
                  </button>
                  {breadcrumbs.map((f, idx) => (
                    <span key={f.id} className="flex items-center gap-1.5 min-w-0">
                      <ChevronRight size={11} className="text-fg-3 flex-none" />
                      <button
                        type="button"
                        onClick={() => setSelectedFolderId(f.id)}
                        className={`truncate transition-colors ${
                          idx === breadcrumbs.length - 1
                            ? "text-fg-1 font-bold"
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
            {/* En mobile el checkbox baja a su propia fila (basis-full)
                para que no se solape con el breadcrumb. En sm+ vive
                al lado derecho del breadcrumb como antes. */}
            <label className="basis-full sm:basis-auto inline-flex items-center gap-2 text-[11px] text-fg-3 cursor-pointer">
              <input
                type="checkbox"
                checked={globalSearch}
                onChange={(e) => setGlobalSearch(e.target.checked)}
                className="accent-brand cursor-pointer"
              />
              <span className="font-medium">Buscar en todas las carpetas</span>
            </label>
          </div>

          {/* Filtros.
              Mobile: search siempre visible + toggle "Filtros" para los
              avanzados (extensión, alcances, vencimiento). Liberamos
              ~200px verticales para las cards.
              Desktop: todos visibles inline como antes. */}
          <div className="flex flex-col gap-2 px-4 sm:px-6 py-3 border-b border-line/40">
            {/* Fila principal: search + toggle "Filtros" (mobile) + limpiar */}
            <div className="flex items-center gap-2 flex-wrap">
              <div className="relative flex-1 min-w-[160px] sm:min-w-[200px]">
                <Search
                  size={13}
                  strokeWidth={2.2}
                  className="absolute left-3 top-1/2 -translate-y-1/2 text-fg-3 pointer-events-none"
                />
                <input
                  value={q}
                  onChange={(e) => setQ(e.target.value)}
                  placeholder="Buscar por nombre o descripción…"
                  className="w-full pl-9 pr-3 h-9 text-[13px] rounded-md border border-line-2 bg-bg-deep text-fg-1 placeholder:text-fg-3 transition-shadow focus:outline-none focus:border-brand focus-visible:ring-2 focus-visible:ring-brand/25"
                />
              </div>
              {/* Toggle mobile-only "Filtros". Muestra punto brand cuando hay
                  algún filtro avanzado activo para que se note que estamos
                  filtrando aunque la sección esté colapsada. */}
              <button
                type="button"
                onClick={() => setMobileFiltersOpen((v) => !v)}
                aria-expanded={mobileFiltersOpen}
                className="pressable md:hidden relative inline-flex items-center gap-1.5 px-2.5 h-9 rounded-md text-[12px] font-semibold text-fg-2 bg-bg-deep border border-line-2 hover:text-fg-1 transition-colors flex-none"
              >
                <SlidersHorizontal size={13} strokeWidth={2.2} />
                Filtros
                <ChevronDown
                  size={13}
                  strokeWidth={2.4}
                  className={`transition-transform duration-200 ${
                    mobileFiltersOpen ? "rotate-180" : ""
                  }`}
                />
                {(extension || scopeFilter || vencFilter !== "todos") && (
                  <span
                    className="absolute top-1 right-1 w-1.5 h-1.5 rounded-full bg-brand"
                    aria-hidden
                  />
                )}
              </button>
              {/* Filtros avanzados — desktop SIEMPRE, mobile solo si abierto. */}
              <div
                className={`${
                  mobileFiltersOpen
                    ? "flex w-full flex-col gap-2"
                    : "hidden"
                } md:!flex md:!w-auto md:!flex-row md:!gap-2 md:items-center md:flex-wrap`}
              >
                <input
                  value={extension}
                  onChange={(e) => setExtension(e.target.value)}
                  placeholder="Extensión (pdf, jpg…)"
                  className="w-full md:w-36 px-3 h-9 text-[13px] font-mono rounded-md border border-line-2 bg-bg-deep text-fg-1 placeholder:text-fg-3 transition-shadow focus:outline-none focus:border-brand focus-visible:ring-2 focus-visible:ring-brand/25"
                />
                <select
                  value={scopeFilter}
                  onChange={(e) => setScopeFilter(e.target.value as DocumentScope | "")}
                  className="w-full md:w-40 px-2 h-9 text-[13px] rounded-md border border-line-2 bg-bg-deep text-fg-1 transition-shadow focus:outline-none focus:border-brand focus-visible:ring-2 focus-visible:ring-brand/25 cursor-pointer"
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
                  className="w-full md:w-44 px-2 h-9 text-[13px] rounded-md border border-line-2 bg-bg-deep text-fg-1 transition-shadow focus:outline-none focus:border-brand focus-visible:ring-2 focus-visible:ring-brand/25 cursor-pointer"
                >
                  <option value="todos">Vencimiento: todos</option>
                  <option value="vencidos">Vencidos</option>
                  <option value="proximos_45">Vencen en ≤45 días</option>
                </select>
                <AnimatePresence>
                  {hasActiveFilters && (
                    <motion.button
                      initial={{ opacity: 0, scale: 0.92 }}
                      animate={{ opacity: 1, scale: 1 }}
                      exit={{ opacity: 0, scale: 0.92 }}
                      transition={{ duration: 0.18 }}
                      type="button"
                      onClick={clearFilters}
                      className="pressable inline-flex items-center justify-center gap-1.5 px-3 h-9 rounded-pill text-[12px] font-semibold text-not-worked-strong bg-not-worked-bg/40 hover:bg-not-worked-bg/70 transition-colors"
                    >
                      <X size={12} />
                      Limpiar
                    </motion.button>
                  )}
                </AnimatePresence>
              </div>
            </div>
          </div>

          {/* Chips de buses — chipClass consistente */}
          {buses.length > 0 && (
            <div className="flex items-center gap-2 px-4 sm:px-6 py-2.5 border-b border-line/40 bg-bg-deep/40 overflow-x-auto">
              <span className="inline-flex items-center gap-1.5 text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em] flex-none">
                Buses:
              </span>
              {buses.map((b) => {
                const active = busFilter.includes(b.id);
                return (
                  <button
                    key={b.id}
                    type="button"
                    onClick={() => toggleBusFilter(b.id)}
                    className={`pressable px-2.5 py-1 text-[11px] font-mono font-bold lowercase rounded-pill transition-all duration-150 flex-none ${
                      active
                        ? "bg-brand text-white shadow-glow-brand"
                        : "bg-bg-deep text-fg-2 border border-line-2 hover:text-fg-1 hover:bg-surface-2"
                    }`}
                  >
                    {b.alias}
                  </button>
                );
              })}
            </div>
          )}

          {/* Lista */}
          <div className="flex-1 overflow-auto p-4 sm:p-5 lg:p-6">
            {/* Action bar mobile — SOLO se ve en mobile.
                Reúne 2 acciones que en desktop viven en el FolderTree
                sidebar (que en mobile vive en el drawer y queda lejos):
                  · Volver a la carpeta padre (cuando estás dentro de una)
                  · Crear nueva carpeta acá (al lado de los documentos)
                Layout: ambos botones en una fila, "Volver" a la izquierda,
                "Nueva carpeta" a la derecha. Si NO estás dentro de una
                carpeta (raíz), solo aparece "Nueva carpeta" alineado a la
                izquierda. */}
            <div className="md:hidden mb-4 flex items-center gap-2 flex-wrap">
              {!globalSearch && selectedFolderId !== null && (
                <button
                  type="button"
                  onClick={() =>
                    setSelectedFolderId(
                      selectedFolder?.parent_folder_id ?? null
                    )
                  }
                  className="pressable inline-flex items-center gap-2 px-3 py-2 rounded-md bg-bg-deep border border-line-2 text-[13px] font-semibold text-fg-2 hover:text-fg-1 hover:border-brand/30 transition-colors min-w-0"
                >
                  <ArrowLeft size={14} strokeWidth={2.4} className="text-brand flex-none" />
                  <span className="truncate">
                    Volver a{" "}
                    {selectedFolder?.parent_folder_id == null
                      ? "Raíz"
                      : breadcrumbs[breadcrumbs.length - 2]?.name ?? "Raíz"}
                  </span>
                </button>
              )}
              {!globalSearch && (
                <button
                  type="button"
                  onClick={() => {
                    setRenameError(null);
                    setCreatingFolder(true);
                  }}
                  className="pressable ml-auto inline-flex items-center gap-1.5 px-3 py-2 rounded-md bg-brand-50 border border-brand/20 text-[13px] font-semibold text-brand hover:bg-brand-50/80 transition-colors flex-none"
                >
                  <FolderPlus size={14} strokeWidth={2.4} />
                  Nueva carpeta
                </button>
              )}
            </div>
            <AnimatePresence>
              {documentsQuery.error && (
                <motion.div
                  initial={{ opacity: 0, y: -4 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -4 }}
                  transition={{ duration: 0.2 }}
                  className="flex items-start gap-2.5 px-4 py-3 rounded-md bg-not-worked-bg/60 border border-not-worked/30 text-[13px] text-not-worked-strong mb-4"
                >
                  <AlertCircle size={16} className="shrink-0 mt-0.5" />
                  <span className="flex-1 leading-snug">
                    Error cargando los documentos:{" "}
                    {(documentsQuery.error as Error).message}
                  </span>
                </motion.div>
              )}
            </AnimatePresence>

            {(() => {
              if (documentsQuery.isLoading) {
                return (
                  <div className="bg-surface rounded-[18px] border border-line p-10 text-center text-fg-3 italic">
                    Cargando documentos…
                  </div>
                );
              }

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
                      <SectionLabel
                        label="Carpetas"
                        count={subFolders.length}
                      />
                      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
                        {subFolders.map((f, i) => (
                          <FolderCard
                            key={f.id}
                            folder={f}
                            childCount={childCountByFolderId.get(f.id) ?? 0}
                            index={i}
                            onOpen={() => setSelectedFolderId(f.id)}
                            onRename={(folder) => {
                              setRenameError(null);
                              setRenameFolder(folder);
                            }}
                            onDelete={(folder) => setDeleteFolder(folder)}
                          />
                        ))}
                      </div>
                    </section>
                  )}

                  <section>
                    <SectionLabel
                      label={
                        documents.length === 0
                          ? "Sin documentos en esta carpeta"
                          : "Documentos"
                      }
                      count={documents.length > 0 ? documents.length : undefined}
                    />
                    {documents.length === 0 ? (
                      <div className="bg-surface rounded-[18px] border border-line p-6 text-center text-[13px] text-fg-3 italic">
                        Entra a una subcarpeta o sube un archivo aquí.
                      </div>
                    ) : (
                      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
                        {documents.map((d, i) => (
                          <DocumentCard
                            key={d.id}
                            document={d}
                            busesById={busesById}
                            index={i}
                            onClick={() => setSelected(d)}
                            onRename={(doc) => {
                              setRenameError(null);
                              setRenameDoc(doc);
                            }}
                            onDelete={(doc) => setDeleteDoc(doc)}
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

      {/* Long-press / right-click → menú contextual → modales */}
      <RenameDialog
        open={renameFolder !== null}
        title="Renombrar carpeta"
        initialName={renameFolder?.name ?? ""}
        submitting={renameFolderMutation.isPending}
        error={renameError}
        onClose={() => {
          setRenameFolder(null);
          setRenameError(null);
        }}
        onSubmit={(name) =>
          renameFolder &&
          renameFolderMutation.mutate({ id: renameFolder.id, name })
        }
      />

      <RenameDialog
        open={renameDoc !== null}
        title="Renombrar documento"
        initialName={renameDoc?.name ?? ""}
        submitting={renameDocMutation.isPending}
        error={renameError}
        onClose={() => {
          setRenameDoc(null);
          setRenameError(null);
        }}
        onSubmit={(name) =>
          renameDoc && renameDocMutation.mutate({ id: renameDoc.id, name })
        }
      />

      <RenameDialog
        open={creatingFolder}
        title={
          selectedFolderId == null
            ? "Nueva carpeta en raíz"
            : `Nueva carpeta en "${selectedFolder?.name ?? ""}"`
        }
        initialName=""
        submitting={createFolderMutation.isPending}
        error={renameError}
        onClose={() => {
          setCreatingFolder(false);
          setRenameError(null);
        }}
        onSubmit={(name) => createFolderMutation.mutate(name)}
      />

      {/* Eliminar carpeta — reusa el diálogo existente con summary.
          DeleteFolderDialog maneja internamente si está vacía o tiene
          contenido y muestra el resumen apropiado. cascade=true siempre
          (si está vacía da igual; si tiene contenido el dialog ya advirtió). */}
      {deleteFolder && (
        <DeleteFolderDialog
          folder={deleteFolder}
          pending={deleteFolderMutation.isPending}
          onCancel={() => setDeleteFolder(null)}
          onConfirm={() =>
            deleteFolderMutation.mutate({ id: deleteFolder.id, cascade: true })
          }
        />
      )}

      {/* Eliminar documento — confirmación simple (no necesita summary). */}
      {deleteDoc && (
        <DeleteDocConfirm
          documentName={deleteDoc.name}
          pending={deleteDocMutation.isPending}
          onCancel={() => setDeleteDoc(null)}
          onConfirm={() => deleteDocMutation.mutate(deleteDoc.id)}
        />
      )}
    </div>
  );
}

/** Mini confirm dialog para eliminar un documento. Más simple que
 *  DeleteFolderDialog porque no hay contenido anidado de qué advertir. */
function DeleteDocConfirm({
  documentName,
  pending,
  onCancel,
  onConfirm,
}: {
  documentName: string;
  pending: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  return (
    <ModalShell open={true} onClose={onCancel} zIndex={50}>
      <div className="w-[440px] max-w-[95vw] bg-surface rounded-[18px] border border-line shadow-2 overflow-hidden">
        <div className="px-6 pt-5 pb-4 border-b border-line/40 flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-md bg-not-worked-bg/70 grid place-items-center text-not-worked-strong">
            <Trash2 size={15} strokeWidth={2.2} />
          </div>
          <h3 className="m-0 text-[17px] font-bold text-ink tracking-tightest">
            Eliminar documento
          </h3>
        </div>
        <div className="px-6 py-5">
          <p className="text-[13.5px] text-fg-2 leading-relaxed mb-1">
            Vas a eliminar{" "}
            <strong className="font-bold text-fg-1">"{documentName}"</strong>.
          </p>
          <p className="text-[12.5px] text-fg-3 leading-snug">
            El archivo se borra de la biblioteca y de cualquier referencia.
            Esta acción no se puede deshacer.
          </p>
        </div>
        <div className="px-6 pb-5 flex gap-2 justify-end">
          <Button
            variant="secondary"
            onClick={onCancel}
            disabled={pending}
          >
            Cancelar
          </Button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={pending}
            className="pressable inline-flex items-center justify-center gap-2 px-4 h-10 rounded-md font-semibold text-sm text-white bg-not-worked-strong hover:opacity-90 disabled:opacity-40 transition-all"
          >
            {pending ? (
              <Loader2 size={14} className="animate-spin" />
            ) : (
              <Trash2 size={14} />
            )}
            Eliminar
          </button>
        </div>
      </div>
    </ModalShell>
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

/** Label de sección con count opcional (consistente con DayDetail/Calendar) */
function SectionLabel({
  label,
  count,
}: {
  label: string;
  count?: number;
}) {
  return (
    <div className="flex items-center gap-2 mb-3 px-1">
      <span className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em]">
        {label}
      </span>
      {count !== undefined && count > 0 && (
        <motion.span
          key={count}
          initial={{ opacity: 0, scale: 0.85 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.18 }}
          className="inline-flex items-center font-mono tabular text-[11px] font-bold text-brand bg-brand-50 border border-brand/15 rounded-pill px-2 py-0.5"
        >
          {count}
        </motion.span>
      )}
    </div>
  );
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
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.32, ease: [0.2, 0.8, 0.2, 1] }}
      className="bg-surface rounded-[18px] border border-line shadow-1 p-8 sm:p-12 flex flex-col items-center gap-4 text-center"
    >
      <div className="relative w-16 h-16">
        <span
          className="absolute inset-0 rounded-full animate-brand-pulse"
          style={{
            background:
              "radial-gradient(circle, rgb(20 82 94 / 0.18) 0%, transparent 70%)",
          }}
          aria-hidden
        />
        <div className="relative w-full h-full rounded-full bg-brand-50 border border-brand/15 grid place-items-center text-brand">
          <FileText size={28} strokeWidth={2.2} />
        </div>
      </div>
      <div>
        <div className="text-[18px] font-bold text-ink tracking-tightest">
          {hasActiveFilters
            ? "No hay documentos con esos filtros"
            : folderName
            ? `"${folderName}" está vacía`
            : "Todavía no subiste ningún documento"}
        </div>
        <div className="text-[13.5px] text-fg-3 mt-1.5 max-w-md leading-snug">
          Sube cualquier archivo (PDF, foto, Word, Excel…). Sia podrá leerlo
          después para responder preguntas sobre vencimientos, datos del bus, etc.
        </div>
      </div>
      {!hasActiveFilters && (
        <Button variant="primary" icon={<Upload size={16} />} onClick={onUpload}>
          Subir documento
        </Button>
      )}
    </motion.div>
  );
}
