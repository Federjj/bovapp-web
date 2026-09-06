/** Sidebar con árbol recursivo de carpetas (Fase 10.2). */
import { useEffect, useMemo, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import {
  ChevronDown,
  ChevronRight,
  Folder as FolderIcon,
  FolderOpen,
  Home,
  MoreVertical,
  Pencil,
  Plus,
  Trash2,
} from "lucide-react";
import { api } from "@/lib/api";
import type { Folder } from "@/lib/types";
import Tooltip from "@/components/Tooltip";
import DeleteFolderDialog from "./DeleteFolderDialog";

interface TreeNode {
  folder: Folder;
  children: TreeNode[];
}

function buildTree(folders: Folder[]): TreeNode[] {
  const byParent = new Map<number | null, Folder[]>();
  for (const f of folders) {
    const key = f.parent_folder_id ?? null;
    const arr = byParent.get(key) ?? [];
    arr.push(f);
    byParent.set(key, arr);
  }
  for (const arr of byParent.values()) {
    arr.sort((a, b) => a.name.localeCompare(b.name, "es"));
  }
  const make = (parentId: number | null): TreeNode[] =>
    (byParent.get(parentId) ?? []).map((folder) => ({
      folder,
      children: make(folder.id),
    }));
  return make(null);
}

export interface FolderTreeProps {
  folders: Folder[];
  selectedFolderId: number | null;
  /** null = raíz, undefined = no se ha tocado (default = raíz). */
  onSelect: (folderId: number | null) => void;
}

export default function FolderTree({
  folders,
  selectedFolderId,
  onSelect,
}: FolderTreeProps) {
  const queryClient = useQueryClient();
  const tree = useMemo(() => buildTree(folders), [folders]);

  const [expanded, setExpanded] = useState<Set<number>>(new Set());
  const [creatingUnder, setCreatingUnder] = useState<number | "root" | null>(null);
  const [renaming, setRenaming] = useState<number | null>(null);
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<Folder | null>(null);

  // Cuando seleccionas una carpeta, auto-expandimos su rama.
  useEffect(() => {
    if (selectedFolderId == null) return;
    const ancestors = new Set<number>();
    const byId = new Map(folders.map((f) => [f.id, f] as const));
    let cur = byId.get(selectedFolderId);
    while (cur && cur.parent_folder_id != null) {
      ancestors.add(cur.parent_folder_id);
      cur = byId.get(cur.parent_folder_id);
    }
    if (ancestors.size > 0) {
      setExpanded((prev) => {
        const next = new Set(prev);
        ancestors.forEach((id) => next.add(id));
        return next;
      });
    }
  }, [selectedFolderId, folders]);

  const createMutation = useMutation({
    mutationFn: (vars: { name: string; parent_folder_id: number | null }) =>
      api.createFolder(vars),
    onSuccess: (folder) => {
      setCreatingUnder(null);
      setName("");
      setError(null);
      if (folder.parent_folder_id != null) {
        setExpanded((prev) => {
          const next = new Set(prev);
          next.add(folder.parent_folder_id!);
          return next;
        });
      }
      onSelect(folder.id);
      queryClient.invalidateQueries({ queryKey: ["library", "folders"] });
    },
    onError: (e: Error) => setError(e.message),
  });

  const renameMutation = useMutation({
    mutationFn: (vars: { id: number; name: string }) =>
      api.updateFolder(vars.id, { name: vars.name }),
    onSuccess: () => {
      setRenaming(null);
      setName("");
      setError(null);
      queryClient.invalidateQueries({ queryKey: ["library", "folders"] });
    },
    onError: (e: Error) => setError(e.message),
  });

  /** ¿La carpeta `targetId` es `ancestorId` mismo o uno de sus descendientes?
   * Lo usamos al borrar: si estabas adentro de la carpeta borrada (o de
   * cualquier sub-carpeta de ella), te subimos al padre — no puedes quedarte
   * "dentro de la nada". */
  const isInsideSubtree = (
    targetId: number | null,
    ancestorId: number,
  ): boolean => {
    if (targetId == null) return false;
    const byId = new Map(folders.map((f) => [f.id, f] as const));
    let cur = byId.get(targetId);
    for (let guard = 0; cur && guard < 100; guard++) {
      if (cur.id === ancestorId) return true;
      if (cur.parent_folder_id == null) return false;
      cur = byId.get(cur.parent_folder_id);
    }
    return false;
  };

  const deleteMutation = useMutation({
    mutationFn: (vars: { id: number; parentId: number | null; cascade: boolean }) =>
      api.deleteFolder(vars.id, vars.cascade),
    onSuccess: (_void, vars) => {
      // Si estabas dentro de la carpeta borrada (o en una descendiente),
      // subimos al padre. Si estabas en otra rama, no tocamos la selección.
      if (isInsideSubtree(selectedFolderId, vars.id)) {
        onSelect(vars.parentId);
      }
      setPendingDelete(null);
      queryClient.invalidateQueries({ queryKey: ["library", "folders"] });
      queryClient.invalidateQueries({ queryKey: ["library", "documents"] });
    },
    onError: (e: Error) => setError(e.message),
  });

  const toggleExpand = (id: number) => {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const startCreate = (under: number | "root") => {
    setCreatingUnder(under);
    setRenaming(null);
    setName("");
    setError(null);
    if (typeof under === "number") {
      setExpanded((prev) => {
        const next = new Set(prev);
        next.add(under);
        return next;
      });
    }
  };

  const startRename = (folder: Folder) => {
    setRenaming(folder.id);
    setCreatingUnder(null);
    setName(folder.name);
    setError(null);
  };

  const handleConfirmCreate = () => {
    const trimmed = name.trim();
    if (!trimmed) return;
    const parent = creatingUnder === "root" ? null : (creatingUnder as number | null);
    createMutation.mutate({ name: trimmed, parent_folder_id: parent });
  };

  const handleConfirmRename = (id: number) => {
    const trimmed = name.trim();
    if (!trimmed) return;
    renameMutation.mutate({ id, name: trimmed });
  };

  const handleDelete = (folder: Folder) => {
    // Abrimos el diálogo de confirmación — el modal fetcha el summary del
    // backend y advierte si la carpeta tiene contenido.
    setPendingDelete(folder);
  };

  return (
    <div className="flex flex-col h-full">
      {/* Header con eyebrow consistente */}
      <div className="flex items-center justify-between px-3 py-3 border-b border-line/40">
        <span className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em]">
          Carpetas
        </span>
        <Tooltip
          label={
            selectedFolderId == null
              ? "Nueva carpeta en raíz"
              : "Nueva carpeta dentro de la actual"
          }
          side="bottom"
        >
          <button
            type="button"
            onClick={() => startCreate(selectedFolderId ?? "root")}
            className="pressable w-7 h-7 grid place-items-center rounded-md text-fg-3 hover:bg-bg-deep hover:text-brand transition-colors"
            aria-label={
              selectedFolderId == null
                ? "Nueva carpeta en raíz"
                : "Nueva carpeta dentro de la actual"
            }
          >
            <Plus size={14} strokeWidth={2.2} />
          </button>
        </Tooltip>
      </div>

      <div className="flex-1 overflow-auto py-1">
        {/* Raíz — con stripe brand cuando activo */}
        <button
          type="button"
          onClick={() => onSelect(null)}
          className={`pressable relative w-full flex items-center gap-2 px-3 py-2 text-[13px] font-semibold transition-colors ${
            selectedFolderId === null
              ? "bg-brand-50/40 text-fg-1"
              : "text-fg-1 hover:bg-bg-deep/60"
          }`}
        >
          {selectedFolderId === null && (
            <span
              className="absolute left-0 top-1.5 bottom-1.5 w-[3px] rounded-r-full bg-brand"
              aria-hidden
            />
          )}
          <Home size={14} className={selectedFolderId === null ? "text-brand" : "text-fg-3"} strokeWidth={2.2} />
          Todos los documentos
        </button>

        <AnimatePresence initial={false}>
          {creatingUnder === "root" && (
            <NameEditor
              key="root-editor"
              placeholder="Nombre de la carpeta"
              value={name}
              onChange={setName}
              onConfirm={handleConfirmCreate}
              onCancel={() => {
                setCreatingUnder(null);
                setName("");
                setError(null);
              }}
              pending={createMutation.isPending}
              depth={0}
            />
          )}
        </AnimatePresence>

        {tree.map((node) => (
          <TreeRow
            key={node.folder.id}
            node={node}
            depth={0}
            expanded={expanded}
            onToggleExpand={toggleExpand}
            selectedFolderId={selectedFolderId}
            onSelect={onSelect}
            renaming={renaming}
            creatingUnder={creatingUnder}
            name={name}
            setName={setName}
            createPending={createMutation.isPending}
            renamePending={renameMutation.isPending}
            onStartCreate={startCreate}
            onStartRename={startRename}
            onConfirmCreate={handleConfirmCreate}
            onConfirmRename={handleConfirmRename}
            onCancelEdit={() => {
              setCreatingUnder(null);
              setRenaming(null);
              setName("");
              setError(null);
            }}
            onDelete={handleDelete}
          />
        ))}

        {tree.length === 0 && creatingUnder !== "root" && (
          <div className="px-3 py-6 text-center text-xs text-fg-3">
            Sin carpetas. Usa <span className="inline-flex items-center"><Plus size={11} className="inline" /></span> para crear una.
          </div>
        )}

        {error && (
          <div className="mx-3 my-2 text-xs text-not-worked-strong">{error}</div>
        )}
      </div>

      {pendingDelete && (
        <DeleteFolderDialog
          folder={pendingDelete}
          pending={deleteMutation.isPending}
          onCancel={() => setPendingDelete(null)}
          onConfirm={() =>
            deleteMutation.mutate({
              id: pendingDelete.id,
              parentId: pendingDelete.parent_folder_id,
              cascade: true,
            })
          }
        />
      )}
    </div>
  );
}

interface TreeRowProps {
  node: TreeNode;
  depth: number;
  expanded: Set<number>;
  onToggleExpand: (id: number) => void;
  selectedFolderId: number | null;
  onSelect: (id: number | null) => void;
  renaming: number | null;
  creatingUnder: number | "root" | null;
  name: string;
  setName: (v: string) => void;
  createPending: boolean;
  renamePending: boolean;
  onStartCreate: (under: number | "root") => void;
  onStartRename: (f: Folder) => void;
  onConfirmCreate: () => void;
  onConfirmRename: (id: number) => void;
  onCancelEdit: () => void;
  onDelete: (f: Folder) => void;
}

function TreeRow(props: TreeRowProps) {
  const {
    node,
    depth,
    expanded,
    onToggleExpand,
    selectedFolderId,
    onSelect,
    renaming,
    creatingUnder,
    name,
    setName,
    createPending,
    renamePending,
    onStartCreate,
    onStartRename,
    onConfirmCreate,
    onConfirmRename,
    onCancelEdit,
    onDelete,
  } = props;

  const [menuOpen, setMenuOpen] = useState(false);
  const isExpanded = expanded.has(node.folder.id);
  const isSelected = selectedFolderId === node.folder.id;
  const hasChildren = node.children.length > 0;
  const isRenaming = renaming === node.folder.id;
  const indent = depth * 14 + 8;

  return (
    <div>
      <div
        className={`group relative flex items-center gap-1.5 pr-2 py-1.5 text-[13px] transition-colors ${
          isSelected
            ? "bg-brand-50/40 text-fg-1"
            : "text-fg-1 hover:bg-bg-deep/60"
        }`}
        style={{ paddingLeft: indent }}
      >
        {/* Stripe brand para item activo */}
        {isSelected && (
          <span
            className="absolute left-0 top-1.5 bottom-1.5 w-[3px] rounded-r-full bg-brand"
            aria-hidden
          />
        )}
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            if (hasChildren) onToggleExpand(node.folder.id);
          }}
          className={`flex-none w-4 h-4 grid place-items-center text-fg-3 ${
            hasChildren ? "hover:text-fg-1" : "opacity-0 cursor-default"
          }`}
          aria-label={isExpanded ? "Contraer" : "Expandir"}
          tabIndex={hasChildren ? 0 : -1}
        >
          {isExpanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        </button>

        {isRenaming ? (
          <NameEditor
            inline
            value={name}
            onChange={setName}
            onConfirm={() => onConfirmRename(node.folder.id)}
            onCancel={onCancelEdit}
            pending={renamePending}
            depth={depth}
          />
        ) : (
          <>
            <button
              type="button"
              onClick={() => onSelect(node.folder.id)}
              className="flex items-center gap-1.5 flex-1 min-w-0 text-left font-semibold"
            >
              {isExpanded && hasChildren ? (
                <FolderOpen size={14} className="text-brand flex-none" />
              ) : (
                <FolderIcon size={14} className="text-fg-3 flex-none" />
              )}
              <span className="truncate">{node.folder.name}</span>
            </button>

            {/* Menu — botón con tooltip + dropdown con AnimatePresence */}
            <div className="relative flex-none">
              <Tooltip label="Acciones" side="left">
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    setMenuOpen((v) => !v);
                  }}
                  className={`pressable w-6 h-6 grid place-items-center rounded text-fg-3 hover:text-fg-1 hover:bg-bg-deep transition-all ${
                    menuOpen
                      ? "opacity-100 bg-bg-deep text-fg-1"
                      : "opacity-0 group-hover:opacity-100"
                  }`}
                  aria-label="Acciones de carpeta"
                  aria-expanded={menuOpen}
                >
                  <MoreVertical size={13} strokeWidth={2.2} />
                </button>
              </Tooltip>
              <AnimatePresence>
                {menuOpen && (
                  <>
                    <button
                      type="button"
                      onClick={() => setMenuOpen(false)}
                      className="fixed inset-0 z-10 cursor-default"
                      aria-label="Cerrar menú"
                    />
                    <motion.div
                      initial={{ opacity: 0, scale: 0.94, y: -4 }}
                      animate={{ opacity: 1, scale: 1, y: 0 }}
                      exit={{ opacity: 0, scale: 0.96, y: -4 }}
                      transition={{ duration: 0.16, ease: [0.2, 0.8, 0.2, 1] }}
                      style={{ transformOrigin: "top right" }}
                      className="absolute z-20 right-0 mt-1 w-44 bg-surface rounded-md border border-line shadow-2 py-1 text-fg-1"
                      role="menu"
                    >
                      <MenuItem
                        icon={<Plus size={12} strokeWidth={2.4} />}
                        label="Nueva subcarpeta"
                        onClick={() => {
                          setMenuOpen(false);
                          onStartCreate(node.folder.id);
                        }}
                      />
                      <MenuItem
                        icon={<Pencil size={12} strokeWidth={2.4} />}
                        label="Renombrar"
                        onClick={() => {
                          setMenuOpen(false);
                          onStartRename(node.folder);
                        }}
                      />
                      <MenuItem
                        icon={<Trash2 size={12} strokeWidth={2.4} />}
                        label="Eliminar"
                        tone="danger"
                        onClick={() => {
                          setMenuOpen(false);
                          onDelete(node.folder);
                        }}
                      />
                    </motion.div>
                  </>
                )}
              </AnimatePresence>
            </div>
          </>
        )}
      </div>

      {/* Hijos */}
      {isExpanded && (
        <>
          <AnimatePresence initial={false}>
            {creatingUnder === node.folder.id && (
              <NameEditor
                key="sub-editor"
                placeholder="Nombre de la subcarpeta"
                value={name}
                onChange={setName}
                onConfirm={onConfirmCreate}
                onCancel={onCancelEdit}
                pending={createPending}
                depth={depth + 1}
              />
            )}
          </AnimatePresence>
          {node.children.map((child) => (
            <TreeRow
              key={child.folder.id}
              {...props}
              node={child}
              depth={depth + 1}
            />
          ))}
        </>
      )}
    </div>
  );
}

function MenuItem({
  icon,
  label,
  onClick,
  tone = "default",
}: {
  icon: React.ReactNode;
  label: string;
  onClick: () => void;
  tone?: "default" | "danger";
}) {
  const toneClass =
    tone === "danger"
      ? "text-not-worked-strong hover:bg-not-worked-bg/60"
      : "text-fg-1 hover:bg-bg-deep";
  return (
    <button
      type="button"
      onClick={onClick}
      className={`pressable w-full flex items-center gap-2.5 px-3 py-2 text-[12.5px] font-semibold transition-colors ${toneClass}`}
    >
      {icon}
      {label}
    </button>
  );
}

function NameEditor({
  value,
  onChange,
  onConfirm,
  onCancel,
  pending,
  depth,
  placeholder,
  inline = false,
}: {
  value: string;
  onChange: (v: string) => void;
  onConfirm: () => void;
  onCancel: () => void;
  pending: boolean;
  depth: number;
  placeholder?: string;
  inline?: boolean;
}) {
  const indent = inline ? 0 : depth * 14 + 30;
  // Animación de altura + opacity: entrada/salida suave.
  // Para `inline` (renaming) no animamos height porque ya está en lugar.
  return (
    <motion.div
      initial={inline ? { opacity: 0 } : { opacity: 0, height: 0 }}
      animate={inline ? { opacity: 1 } : { opacity: 1, height: "auto" }}
      exit={inline ? { opacity: 0 } : { opacity: 0, height: 0 }}
      transition={{ duration: 0.18, ease: [0.2, 0.8, 0.2, 1] }}
      className={inline ? "flex-1 flex items-center gap-1" : "overflow-hidden"}
    >
      <div
        className={inline ? "flex-1 flex items-center gap-1" : "py-1.5 pr-2 flex items-center gap-1"}
        style={inline ? undefined : { paddingLeft: indent }}
      >
        <input
          autoFocus
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              onConfirm();
            } else if (e.key === "Escape") {
              e.preventDefault();
              onCancel();
            }
          }}
          placeholder={placeholder}
          disabled={pending}
          className="flex-1 min-w-0 px-2.5 py-1 text-[12px] border border-brand/40 rounded-md bg-bg-deep text-fg-1 placeholder:text-fg-3 transition-shadow focus:outline-none focus:border-brand focus-visible:ring-2 focus-visible:ring-brand/25"
        />
        <button
          type="button"
          onClick={onConfirm}
          disabled={pending || !value.trim()}
          className="pressable text-[11px] font-bold text-brand hover:text-brand-500 disabled:opacity-40 px-1.5 py-1 rounded transition-colors"
        >
          OK
        </button>
        <button
          type="button"
          onClick={onCancel}
          disabled={pending}
          className="pressable w-5 h-5 grid place-items-center text-fg-3 hover:text-fg-1 disabled:opacity-40 rounded transition-colors"
          aria-label="Cancelar"
        >
          ✕
        </button>
      </div>
    </motion.div>
  );
}
