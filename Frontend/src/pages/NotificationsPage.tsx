/** Página de Notificaciones (Fase 10.4).
 *
 * Lista de notificaciones del usuario, agrupadas por severidad. Las vencidas
 * (ERROR) aparecen primero, después las próximas a vencer (WARN). Cada ítem
 * permite ir al documento relacionado, marcar como leída, o descartar.
 *
 * Al entrar a la página, marcamos todas las visibles como vistas
 * automáticamente (el usuario ya las "vio") para que el badge del sidebar
 * baje a 0 cuando vuelve. Las descartadas (dismissed) las archivamos en una
 * sección colapsable al final.
 */
import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  Bell,
  Check,
  CheckCheck,
  Clock,
  FileText,
  Loader2,
  RefreshCw,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import type { Notification, NotificationSeverity } from "@/lib/types";
import TopBar from "@/components/TopBar";
import { Button } from "@/components/ui";

function formatRelative(iso: string): string {
  const date = new Date(iso);
  const diffMs = Date.now() - date.getTime();
  const seconds = Math.floor(diffMs / 1000);
  if (seconds < 60) return "hace unos segundos";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `hace ${minutes} min`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `hace ${hours} h`;
  const days = Math.floor(hours / 24);
  if (days < 7) return `hace ${days} día${days === 1 ? "" : "s"}`;
  return date.toLocaleDateString("es-PE", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

const SEVERITY_STYLES: Record<
  NotificationSeverity,
  { bg: string; border: string; iconBg: string; iconColor: string; label: string }
> = {
  error: {
    bg: "bg-not-worked-bg/40",
    border: "border-not-worked/40",
    iconBg: "bg-not-worked-bg",
    iconColor: "text-not-worked-strong",
    label: "Crítico",
  },
  warn: {
    bg: "bg-warn-bg/40",
    border: "border-warn/40",
    iconBg: "bg-warn-bg",
    iconColor: "text-warn",
    label: "Atención",
  },
  info: {
    bg: "bg-bg-deep",
    border: "border-line",
    iconBg: "bg-brand-50",
    iconColor: "text-brand",
    label: "Info",
  },
};

export default function NotificationsPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [showDismissed, setShowDismissed] = useState(false);

  const notifsQuery = useQuery({
    queryKey: ["notifications", { include_dismissed: showDismissed }],
    queryFn: () =>
      api.listNotifications({ include_dismissed: showDismissed, limit: 200 }),
    staleTime: 15_000,
  });

  const notifs = notifsQuery.data ?? [];

  // Al cargar la lista, marcamos todas las no leídas como vistas. El backend
  // bumpea seen_at; el badge del sidebar baja a 0 en la próxima query.
  const markAllSeenMutation = useMutation({
    mutationFn: () => api.markAllNotificationsSeen(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["notification-counts"] });
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
  });

  const dismissMutation = useMutation({
    mutationFn: (id: number) => api.dismissNotification(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["notification-counts"] });
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
  });

  const reconcileMutation = useMutation({
    mutationFn: () => api.reconcileNotifications(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["notification-counts"] });
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
  });

  // Auto-mark al entrar a la página (una sola vez por mount)
  useEffect(() => {
    const t = setTimeout(() => {
      if (notifs.some((n) => n.seen_at == null && n.dismissed_at == null)) {
        markAllSeenMutation.mutate();
      }
    }, 800);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [notifs.length]);

  const { active, dismissed } = useMemo(() => {
    const a: Notification[] = [];
    const d: Notification[] = [];
    for (const n of notifs) {
      if (n.dismissed_at != null) d.push(n);
      else a.push(n);
    }
    return { active: a, dismissed: d };
  }, [notifs]);

  const grouped = useMemo(() => {
    const map = new Map<NotificationSeverity, Notification[]>();
    for (const n of active) {
      const arr = map.get(n.severity) ?? [];
      arr.push(n);
      map.set(n.severity, arr);
    }
    return map;
  }, [active]);

  const severityOrder: NotificationSeverity[] = ["error", "warn", "info"];

  return (
    <div className="h-full flex flex-col">
      <TopBar
        title="Notificaciones"
        eyebrow="Alertas del sistema"
        action={
          <Button
            variant="secondary"
            icon={
              reconcileMutation.isPending ? (
                <Loader2 size={16} className="animate-spin" />
              ) : (
                <RefreshCw size={16} />
              )
            }
            onClick={() => reconcileMutation.mutate()}
            disabled={reconcileMutation.isPending}
          >
            Actualizar
          </Button>
        }
      />

      <div className="flex-1 overflow-auto p-7 flex flex-col gap-5">
        {notifsQuery.isLoading ? (
          <div className="bg-surface rounded-[16px] border border-line p-10 text-center text-fg-3">
            Cargando notificaciones…
          </div>
        ) : active.length === 0 ? (
          <EmptyState />
        ) : (
          <div className="flex flex-col gap-6">
            {severityOrder.map((sev) => {
              const items = grouped.get(sev) ?? [];
              if (items.length === 0) return null;
              return (
                <section key={sev}>
                  <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-3 px-1 flex items-center gap-2">
                    <SeverityIcon severity={sev} />
                    {SEVERITY_STYLES[sev].label} · {items.length}
                  </div>
                  <div className="flex flex-col gap-3">
                    {items.map((n) => (
                      <NotificationCard
                        key={n.id}
                        notification={n}
                        onDismiss={() => dismissMutation.mutate(n.id)}
                        onOpenDocument={(docId) => navigate(`/documents`)}
                        dismissing={
                          dismissMutation.isPending &&
                          dismissMutation.variables === n.id
                        }
                      />
                    ))}
                  </div>
                </section>
              );
            })}
          </div>
        )}

        {/* Archivadas (descartadas) */}
        {dismissed.length > 0 && (
          <section>
            <button
              type="button"
              onClick={() => setShowDismissed((v) => !v)}
              className="text-xs font-semibold text-fg-3 hover:text-fg-1 inline-flex items-center gap-1.5"
            >
              {showDismissed ? "Ocultar" : "Ver"} archivadas ({dismissed.length})
            </button>
            {showDismissed && (
              <div className="mt-3 flex flex-col gap-2 opacity-60">
                {dismissed.map((n) => (
                  <div
                    key={n.id}
                    className="bg-surface rounded-md border border-line p-3 flex items-start gap-3"
                  >
                    <SeverityIcon severity={n.severity} />
                    <div className="min-w-0 flex-1">
                      <div className="text-sm font-bold text-fg-2 truncate">
                        {n.title}
                      </div>
                      <div className="text-[11px] text-fg-3 mt-0.5">
                        Archivada {formatRelative(n.dismissed_at!)}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {!showDismissed && active.length === 0 && dismissed.length === 0 && (
          <div className="text-center text-xs text-fg-3 mt-4">
            El sistema revisa los vencimientos automáticamente cada 6 horas.
            Usá "Actualizar" para forzar una revisión.
          </div>
        )}
      </div>
    </div>
  );
}

function SeverityIcon({ severity }: { severity: NotificationSeverity }) {
  const styles = SEVERITY_STYLES[severity];
  const Icon =
    severity === "error" ? AlertTriangle : severity === "warn" ? Clock : Bell;
  return (
    <div
      className={`w-8 h-8 flex-none rounded-md grid place-items-center ${styles.iconBg} ${styles.iconColor}`}
    >
      <Icon size={16} />
    </div>
  );
}

function NotificationCard({
  notification,
  onDismiss,
  onOpenDocument,
  dismissing,
}: {
  notification: Notification;
  onDismiss: () => void;
  onOpenDocument: (docId: number) => void;
  dismissing: boolean;
}) {
  const styles = SEVERITY_STYLES[notification.severity];
  const isUnseen = notification.seen_at == null;

  return (
    <div
      className={`bg-surface rounded-[16px] border ${styles.border} shadow-1 p-4 flex gap-3 transition-colors ${
        isUnseen ? "ring-1 ring-brand/20" : ""
      }`}
    >
      <SeverityIcon severity={notification.severity} />
      <div className="min-w-0 flex-1">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="text-sm font-bold text-fg-1">
              {notification.title}
              {isUnseen && (
                <span className="ml-2 inline-block w-2 h-2 rounded-full bg-brand" />
              )}
            </div>
            <div className="text-[11px] text-fg-3 mt-0.5">
              {formatRelative(notification.triggered_at)}
            </div>
          </div>
          <button
            type="button"
            onClick={onDismiss}
            disabled={dismissing}
            className="text-fg-3 hover:text-not-worked-strong disabled:opacity-40 transition-colors p-1 -mr-1 -mt-1"
            aria-label="Descartar"
            title="Descartar (archivar)"
          >
            {dismissing ? (
              <Loader2 size={14} className="animate-spin" />
            ) : (
              <X size={14} />
            )}
          </button>
        </div>

        {notification.body && (
          <div className="text-sm text-fg-2 mt-1.5 leading-relaxed">
            {notification.body}
          </div>
        )}

        {notification.related_document_id != null && (
          <button
            type="button"
            onClick={() => onOpenDocument(notification.related_document_id!)}
            className="mt-3 inline-flex items-center gap-1.5 text-xs font-bold text-brand hover:underline"
          >
            <FileText size={12} />
            Ver{" "}
            {notification.related_document_name ?? "documento"} en la biblioteca
          </button>
        )}
      </div>
    </div>
  );
}

function EmptyState() {
  return (
    <div className="bg-surface rounded-[16px] border border-line shadow-1 p-12 flex flex-col items-center gap-4 text-center">
      <div className="w-16 h-16 rounded-full bg-worked-bg grid place-items-center text-worked-strong">
        <CheckCheck size={30} />
      </div>
      <div>
        <div className="text-lg font-bold text-fg-1">
          Todo al día <Check className="inline" size={18} />
        </div>
        <div className="text-sm text-fg-3 mt-1 max-w-md">
          Por ahora no hay vencimientos cercanos ni documentos atrasados. El
          sistema revisa automáticamente cada 6 horas — si subís un nuevo
          documento con fecha, va a aparecer acá si está cerca de vencer.
        </div>
      </div>
    </div>
  );
}
