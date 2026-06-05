/**
 * ConversationList (Fase 13.5 — rediseño + Fase 13.6 polish).
 *
 * Sidebar de conversaciones. Cambios principales:
 *  - Background glass (bg-bg-deep/85 + backdrop-blur)
 *  - Botón "Nueva conversación" con shadow-glow-brand
 *  - Active item: stripe brand + layoutId que desliza entre items
 *  - **Colapsable**: toggle button para reducir a 56px strip y enfocarse en
 *    el chat. Estado persistido en localStorage (bov_chat_sidebar_collapsed).
 */
import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import {
  MessageSquarePlus,
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  Sparkles,
  Trash2,
} from "lucide-react";
import { api } from "@/lib/api";
import type { Conversation } from "@/lib/types";
import { useIsMobile } from "@/lib/useMediaQuery";
import Tooltip from "@/components/Tooltip";

const STORAGE_KEY = "bov_chat_sidebar_collapsed";

export default function ConversationList({
  activeId,
  onSelect,
  onNew,
}: {
  activeId: number | null;
  onSelect: (id: number) => void;
  onNew: () => void;
}) {
  const queryClient = useQueryClient();
  const isMobile = useIsMobile();

  // Estado de colapso persistido en localStorage. Default = expanded.
  // EXCEPCIÓN mobile: el componente vive dentro de un drawer overlay
  // controlado por ChatPage. El drawer ES la solución de colapsado en
  // mobile — colapsarlo DENTRO del drawer no tiene sentido (perderías
  // espacio y no podrías ver los chats). Forzamos `collapsed=false`
  // cuando isMobile=true sin tocar el valor persistido (para que el
  // desktop preserve la preferencia del usuario).
  const [collapsedPref, setCollapsedPref] = useState<boolean>(() => {
    if (typeof localStorage === "undefined") return false;
    return localStorage.getItem(STORAGE_KEY) === "1";
  });
  useEffect(() => {
    if (typeof localStorage !== "undefined") {
      localStorage.setItem(STORAGE_KEY, collapsedPref ? "1" : "0");
    }
  }, [collapsedPref]);
  const collapsed = isMobile ? false : collapsedPref;
  const setCollapsed = setCollapsedPref;

  const query = useQuery({
    queryKey: ["conversations"],
    queryFn: api.listConversations,
    refetchInterval: 5_000,
  });

  const del = useMutation({
    mutationFn: api.deleteConversation,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["conversations"] }),
  });

  const handleDelete = (e: React.MouseEvent, conv: Conversation) => {
    e.stopPropagation();
    if (!window.confirm(`¿Borrar esta conversación?\n"${conv.title ?? "Sin título"}"`)) {
      return;
    }
    del.mutate(conv.id);
    if (activeId === conv.id) onNew();
  };

  return (
    <motion.aside
      // En mobile el width queda controlado por el drawer wrapper (que
      // ya define max-w-[85vw]) — usamos width:auto + w-full. En desktop
      // animamos entre 56 (collapsed) y 260 (expanded).
      animate={isMobile ? undefined : { width: collapsed ? 56 : 260 }}
      transition={{ duration: 0.32, ease: [0.2, 0.8, 0.2, 1] }}
      // Cuando colapsada: sin bg → los iconos flotan sobre el page bg
      // (continuidad visual Gemini-like). Cuando expandida: tint sutil
      // bg-bg-deep/50 para diferenciar suavemente de la zona de mensajes.
      // En mobile el drawer ya tiene bg-surface propio, así que somos
      // transparentes para no apilar capas.
      className={`flex-none flex flex-col overflow-hidden transition-colors duration-200 ${
        isMobile
          ? "w-full bg-transparent"
          : collapsed
            ? "bg-transparent"
            : "bg-bg-deep/50 backdrop-blur-md"
      }`}
      aria-label="Lista de conversaciones"
    >
      {collapsed ? (
        <CollapsedStrip onExpand={() => setCollapsed(false)} onNew={onNew} />
      ) : (
        <ExpandedContent
          onCollapse={() => setCollapsed(true)}
          onNew={onNew}
          activeId={activeId}
          onSelect={onSelect}
          onDelete={handleDelete}
          loading={query.isLoading}
          data={query.data}
        />
      )}
    </motion.aside>
  );
}

/* ============================================================
 * Strip colapsado — 56px con solo iconos esenciales
 * ============================================================ */

function CollapsedStrip({
  onExpand,
  onNew,
}: {
  onExpand: () => void;
  onNew: () => void;
}) {
  return (
    <div className="w-14 h-full flex flex-col items-center pt-3 gap-1">
      <Tooltip label="Expandir" side="right">
        <button
          onClick={onExpand}
          className="pressable w-10 h-10 grid place-items-center rounded-md text-fg-3 hover:text-fg-1 hover:bg-surface/60 transition-colors"
          aria-label="Expandir conversaciones"
        >
          <PanelLeftOpen size={17} strokeWidth={2.2} />
        </button>
      </Tooltip>
      <Tooltip label="Nueva conversación" side="right">
        <button
          onClick={onNew}
          className="pressable w-10 h-10 grid place-items-center rounded-md bg-brand text-white hover:bg-brand-500 shadow-glow-brand transition-all"
          aria-label="Nueva conversación"
        >
          <Plus size={17} strokeWidth={2.4} />
        </button>
      </Tooltip>
    </div>
  );
}

/* ============================================================
 * Contenido expandido — header con CTA + lista
 * ============================================================ */

function ExpandedContent({
  onCollapse,
  onNew,
  activeId,
  onSelect,
  onDelete,
  loading,
  data,
}: {
  onCollapse: () => void;
  onNew: () => void;
  activeId: number | null;
  onSelect: (id: number) => void;
  onDelete: (e: React.MouseEvent, conv: Conversation) => void;
  loading: boolean;
  data: Conversation[] | undefined;
}) {
  return (
    <div className="w-[260px] h-full flex flex-col overflow-hidden">
      {/* Header con CTA + toggle */}
      <div className="p-3 flex items-center gap-2">
        <button
          onClick={onNew}
          className="pressable flex-1 flex items-center justify-center gap-2 px-3 py-2.5 rounded-md bg-brand text-white font-semibold text-sm hover:bg-brand-500 shadow-glow-brand transition-all"
        >
          <MessageSquarePlus size={15} strokeWidth={2.4} />
          Nueva conversación
        </button>
        <Tooltip label="Colapsar" side="bottom">
          <button
            onClick={onCollapse}
            className="pressable w-9 h-9 grid place-items-center rounded-md text-fg-3 hover:text-fg-1 hover:bg-surface/60 transition-colors shrink-0"
            aria-label="Colapsar conversaciones"
          >
            <PanelLeftClose size={16} strokeWidth={2.2} />
          </button>
        </Tooltip>
      </div>

      <div className="flex-1 overflow-auto py-1">
        {loading && (
          <div className="text-[12.5px] text-fg-3 px-3 py-3 italic">Cargando…</div>
        )}
        {data?.length === 0 && (
          <div className="text-center px-4 py-8 text-fg-3">
            <Sparkles
              size={20}
              className="mx-auto mb-2 text-brand opacity-50"
              strokeWidth={2.2}
            />
            <div className="text-[12.5px] leading-snug italic">
              Aún no hay conversaciones. <br />
              Empieza una arriba.
            </div>
          </div>
        )}
        <AnimatePresence initial={false}>
          {data?.map((conv) => {
            const isActive = activeId === conv.id;
            const fullTitle = conv.title || "Sin título";
            return (
              // Tooltip envuelve el item con `block` → wrapper toma `flex w-full`
              // en vez del `inline-flex` default, para que el botón conserve
              // su ancho total dentro del sidebar.
              // side="right" porque el sidebar está a la izquierda → el tooltip
              // aparece flotando a la derecha mostrando el título completo.
              // delay 450ms para no spammear si el user pasa rápido scrolleando.
              <Tooltip
                key={conv.id}
                label={fullTitle}
                side="right"
                delay={450}
                block
              >
                <motion.button
                  layout
                  initial={{ opacity: 0, y: -4 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, x: -10 }}
                  transition={{ duration: 0.18 }}
                  onClick={() => onSelect(conv.id)}
                  className={`pressable group relative w-full text-left px-3 py-2.5 flex items-start gap-2.5 transition-colors ${
                    isActive
                      ? "bg-brand-50/50 text-fg-1"
                      : "hover:bg-surface/60 text-fg-1"
                  }`}
                >
                  {isActive && (
                    <motion.span
                      layoutId="conversation-active-stripe"
                      className="absolute left-0 top-1.5 bottom-1.5 w-[3px] rounded-r-full bg-brand shadow-glow-brand"
                      transition={{ type: "spring", stiffness: 360, damping: 32 }}
                      aria-hidden
                    />
                  )}
                  <Sparkles
                    size={13}
                    strokeWidth={2.2}
                    className={`flex-none mt-[3px] ${isActive ? "text-brand" : "text-fg-3 group-hover:text-fg-2"}`}
                  />
                  <div className="flex-1 min-w-0">
                    <div
                      className={`text-[13px] leading-snug truncate ${
                        isActive ? "font-bold text-ink" : "font-medium text-fg-1"
                      }`}
                    >
                      {fullTitle}
                    </div>
                    {conv.last_message_at && (
                      <div className="text-[10.5px] text-fg-3 mt-0.5 font-medium">
                        {formatRelative(conv.last_message_at)}
                      </div>
                    )}
                  </div>
                  <button
                    onClick={(e) => onDelete(e, conv)}
                    className="opacity-0 group-hover:opacity-100 transition-opacity flex-none w-6 h-6 grid place-items-center rounded hover:bg-not-worked-bg/60 text-fg-3 hover:text-not-worked-strong pressable"
                    aria-label="Borrar conversación"
                    tabIndex={isActive ? 0 : -1}
                  >
                    <Trash2 size={11} />
                  </button>
                </motion.button>
              </Tooltip>
            );
          })}
        </AnimatePresence>
      </div>
    </div>
  );
}

function formatRelative(iso: string): string {
  const date = new Date(iso);
  const diffMs = Date.now() - date.getTime();
  const diffMin = Math.floor(diffMs / 60_000);
  if (diffMin < 1) return "ahora";
  if (diffMin < 60) return `hace ${diffMin} min`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `hace ${diffHr} h`;
  return date.toLocaleDateString("es-PE", { day: "numeric", month: "short" });
}
