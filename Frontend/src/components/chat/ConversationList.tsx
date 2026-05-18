import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MessageSquare, Plus, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import type { Conversation } from "@/lib/types";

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
    <aside className="w-[260px] flex-none border-r border-line bg-bg-deep flex flex-col">
      <div className="p-3 border-b border-line">
        <button
          onClick={onNew}
          className="w-full flex items-center justify-center gap-2 px-3 py-2.5 rounded-md bg-brand text-white font-semibold text-sm hover:bg-brand-500 transition-colors"
        >
          <Plus size={16} strokeWidth={2.5} />
          Nueva conversación
        </button>
      </div>

      <div className="flex-1 overflow-auto py-1">
        {query.isLoading && (
          <div className="text-sm text-fg-3 px-3 py-2">Cargando…</div>
        )}
        {query.data?.length === 0 && (
          <div className="text-sm text-fg-3 px-3 py-4 text-center">
            Aún no hay conversaciones.
          </div>
        )}
        {query.data?.map((conv) => (
          <button
            key={conv.id}
            onClick={() => onSelect(conv.id)}
            className={`group w-full text-left px-3 py-2.5 flex items-start gap-2 transition-colors ${
              activeId === conv.id
                ? "bg-surface border-l-2 border-brand"
                : "hover:bg-surface/60 border-l-2 border-transparent"
            }`}
          >
            <MessageSquare
              size={14}
              className={`flex-none mt-1 ${
                activeId === conv.id ? "text-brand" : "text-fg-3"
              }`}
            />
            <div className="flex-1 min-w-0">
              <div
                className={`text-sm leading-snug truncate ${
                  activeId === conv.id ? "font-semibold text-ink" : "text-fg-1"
                }`}
              >
                {conv.title || "Sin título"}
              </div>
              {conv.last_message_at && (
                <div className="text-[11px] text-fg-3 mt-0.5">
                  {formatRelative(conv.last_message_at)}
                </div>
              )}
            </div>
            <button
              onClick={(e) => handleDelete(e, conv)}
              className="opacity-0 group-hover:opacity-100 transition-opacity flex-none w-6 h-6 grid place-items-center rounded hover:bg-not-worked-bg text-fg-3 hover:text-not-worked-strong"
              aria-label="Borrar conversación"
            >
              <Trash2 size={12} />
            </button>
          </button>
        ))}
      </div>
    </aside>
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
