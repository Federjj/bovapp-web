/** NotificationsPage (Fase 10.4 + rediseño Fase 13.10).
 *
 * Lista de notificaciones del usuario, agrupadas por severidad. Las vencidas
 * (ERROR) aparecen primero, después las próximas a vencer (WARN). Cada ítem
 * permite ir al documento relacionado, marcar como leída, o descartar.
 *
 * Lenguaje del rediseño aplicado:
 *  - Cards rounded-[18px] con stripe izquierda del color de severity
 *  - Motion entrance staggered + AnimatePresence para dismiss suave
 *  - SectionLabel con eyebrow + pill chip count
 *  - Mini-orbs tinted en lugar de bg saturado
 *  - Tooltip en botón dismiss
 *  - Empty state hero con orb pulsando
 */
import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import {
  AlertTriangle,
  Bell,
  Check,
  CheckCheck,
  ChevronDown,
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
import Tooltip from "@/components/Tooltip";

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

interface SeverityStyle {
  /** stripe vertical izquierda (3px en card) */
  stripe: string;
  /** mini-orb del icono — bg + border + text */
  orbBg: string;
  orbBorder: string;
  orbText: string;
  /** label visible en SectionLabel */
  label: string;
  /** Color del pill chip count en SectionLabel */
  chipBg: string;
  chipText: string;
}

const SEVERITY_STYLES: Record<NotificationSeverity, SeverityStyle> = {
  error: {
    stripe: "bg-not-worked",
    orbBg: "bg-not-worked-bg/70",
    orbBorder: "border-not-worked/20",
    orbText: "text-not-worked-strong",
    label: "Crítico",
    chipBg: "bg-not-worked-bg/70",
    chipText: "text-not-worked-strong",
  },
  warn: {
    stripe: "bg-warn",
    orbBg: "bg-warn-bg/70",
    orbBorder: "border-warn/20",
    orbText: "text-warn",
    label: "Atención",
    chipBg: "bg-warn-bg/70",
    chipText: "text-warn",
  },
  info: {
    stripe: "bg-brand/40",
    orbBg: "bg-brand-50",
    orbBorder: "border-brand/15",
    orbText: "text-brand",
    label: "Info",
    chipBg: "bg-brand-50",
    chipText: "text-brand",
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

  // Auto-mark al entrar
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

      <div className="flex-1 overflow-auto p-4 sm:p-5 lg:p-7 flex flex-col gap-4 sm:gap-5">
        {notifsQuery.isLoading ? (
          <div className="bg-surface rounded-[18px] border border-line p-10 text-center text-fg-3 italic">
            Cargando notificaciones…
          </div>
        ) : active.length === 0 ? (
          <EmptyState />
        ) : (
          <div className="flex flex-col gap-6">
            {severityOrder.map((sev) => {
              const items = grouped.get(sev) ?? [];
              if (items.length === 0) return null;
              const styles = SEVERITY_STYLES[sev];
              return (
                <section key={sev}>
                  <div className="flex items-center gap-2 mb-3 px-1">
                    <span className="inline-flex items-center gap-1.5 text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em]">
                      <span className={styles.orbText}>
                        <SeverityIconInline severity={sev} />
                      </span>
                      {styles.label}
                    </span>
                    <motion.span
                      key={items.length}
                      initial={{ opacity: 0, scale: 0.85 }}
                      animate={{ opacity: 1, scale: 1 }}
                      transition={{ duration: 0.18 }}
                      className={`inline-flex items-center font-mono tabular text-[11px] font-bold rounded-pill px-2 py-0.5 ${styles.chipBg} ${styles.chipText}`}
                    >
                      {items.length}
                    </motion.span>
                  </div>
                  <div className="flex flex-col gap-3">
                    <AnimatePresence initial={true}>
                      {items.map((n, i) => (
                        <NotificationCard
                          key={n.id}
                          notification={n}
                          index={i}
                          onDismiss={() => dismissMutation.mutate(n.id)}
                          onOpenDocument={() => navigate(`/documents`)}
                          dismissing={
                            dismissMutation.isPending &&
                            dismissMutation.variables === n.id
                          }
                        />
                      ))}
                    </AnimatePresence>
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
              className="pressable inline-flex items-center gap-2 px-2.5 h-8 rounded-pill bg-bg-deep/60 border border-line-2 text-[11.5px] font-semibold text-fg-3 hover:text-fg-1 hover:bg-bg-deep transition-colors"
            >
              <motion.span
                animate={{ rotate: showDismissed ? 180 : 0 }}
                transition={{ duration: 0.2, ease: [0.2, 0.8, 0.2, 1] }}
                className="inline-flex"
              >
                <ChevronDown size={12} strokeWidth={2.4} />
              </motion.span>
              {showDismissed ? "Ocultar" : "Ver"} archivadas
              <span className="font-mono tabular font-bold">
                {dismissed.length}
              </span>
            </button>
            <AnimatePresence initial={false}>
              {showDismissed && (
                <motion.div
                  initial={{ opacity: 0, height: 0 }}
                  animate={{ opacity: 1, height: "auto" }}
                  exit={{ opacity: 0, height: 0 }}
                  transition={{ duration: 0.24, ease: [0.2, 0.8, 0.2, 1] }}
                  className="overflow-hidden"
                >
                  <div className="mt-3 flex flex-col gap-2 opacity-70">
                    {dismissed.map((n) => (
                      <div
                        key={n.id}
                        className="bg-surface rounded-md border border-line-2 p-3 flex items-start gap-3"
                      >
                        <SeverityIconOrb severity={n.severity} />
                        <div className="min-w-0 flex-1">
                          <div className="text-[13px] font-bold text-fg-2 truncate">
                            {n.title}
                          </div>
                          <div className="text-[11px] text-fg-3 mt-0.5">
                            Archivada {formatRelative(n.dismissed_at!)}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
          </section>
        )}

        {!showDismissed && active.length === 0 && dismissed.length === 0 && (
          <div className="text-center text-[11.5px] text-fg-3 mt-4 italic">
            El sistema revisa los vencimientos automáticamente cada 6 horas.
            Usa "Actualizar" para forzar una revisión.
          </div>
        )}
      </div>
    </div>
  );
}

/* ============================================================
 * Sub-componentes
 * ============================================================ */

function SeverityIconInline({ severity }: { severity: NotificationSeverity }) {
  const Icon =
    severity === "error" ? AlertTriangle : severity === "warn" ? Clock : Bell;
  return <Icon size={12} strokeWidth={2.4} />;
}

function SeverityIconOrb({ severity }: { severity: NotificationSeverity }) {
  const styles = SEVERITY_STYLES[severity];
  const Icon =
    severity === "error" ? AlertTriangle : severity === "warn" ? Clock : Bell;
  return (
    <div
      className={`w-9 h-9 flex-none rounded-md grid place-items-center border ${styles.orbBg} ${styles.orbBorder} ${styles.orbText}`}
    >
      <Icon size={16} strokeWidth={2.2} />
    </div>
  );
}

function NotificationCard({
  notification,
  index = 0,
  onDismiss,
  onOpenDocument,
  dismissing,
}: {
  notification: Notification;
  index?: number;
  onDismiss: () => void;
  onOpenDocument: (docId: number) => void;
  dismissing: boolean;
}) {
  const styles = SEVERITY_STYLES[notification.severity];
  const isUnseen = notification.seen_at == null;

  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, x: 12, transition: { duration: 0.18 } }}
      transition={{
        duration: 0.22,
        delay: Math.min(index * 0.025, 0.3),
        ease: [0.2, 0.8, 0.2, 1],
      }}
      className={`relative bg-surface rounded-[18px] border border-line shadow-1 p-4 pl-5 flex gap-3 hover:border-brand/20 hover:shadow-glow-soft transition-all duration-200 ${
        isUnseen ? "ring-1 ring-brand/20" : ""
      }`}
    >
      {/* Stripe izquierda con color del severity */}
      <span
        className={`absolute left-0 top-3 bottom-3 w-[3px] rounded-r-full ${styles.stripe}`}
        aria-hidden
      />

      <SeverityIconOrb severity={notification.severity} />

      <div className="min-w-0 flex-1">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="text-[14px] font-bold text-fg-1 leading-tight flex items-center gap-2">
              {notification.title}
              {isUnseen && (
                <span
                  className="inline-block w-2 h-2 rounded-full bg-brand shadow-glow-brand shrink-0"
                  aria-label="No leída"
                />
              )}
            </div>
            <div className="text-[11px] text-fg-3 mt-0.5 font-medium">
              {formatRelative(notification.triggered_at)}
            </div>
          </div>
          <Tooltip label="Archivar" side="left">
            <button
              type="button"
              onClick={onDismiss}
              disabled={dismissing}
              className="pressable w-7 h-7 grid place-items-center rounded-md text-fg-3 hover:text-not-worked-strong hover:bg-not-worked-bg/40 disabled:opacity-40 transition-all"
              aria-label="Descartar"
            >
              {dismissing ? (
                <Loader2 size={13} className="animate-spin" />
              ) : (
                <X size={13} strokeWidth={2.4} />
              )}
            </button>
          </Tooltip>
        </div>

        {notification.body && (
          <div className="text-[13px] text-fg-2 mt-2 leading-relaxed">
            {notification.body}
          </div>
        )}

        {notification.related_document_id != null && (
          <button
            type="button"
            onClick={() => onOpenDocument(notification.related_document_id!)}
            className="pressable mt-3 inline-flex items-center gap-1.5 px-2.5 h-7 rounded-pill bg-brand-50/60 text-brand text-[12px] font-semibold hover:bg-brand-50 transition-colors"
          >
            <FileText size={12} strokeWidth={2.4} />
            Ver{" "}
            {notification.related_document_name ?? "documento"} en la biblioteca
          </button>
        )}
      </div>
    </motion.div>
  );
}

function EmptyState() {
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
              "radial-gradient(circle, rgb(30 134 65 / 0.20) 0%, transparent 70%)",
          }}
          aria-hidden
        />
        <div className="relative w-full h-full rounded-full bg-worked-bg/70 border border-worked/20 grid place-items-center text-worked-strong">
          <CheckCheck size={28} strokeWidth={2.2} />
        </div>
      </div>
      <div>
        <div className="text-[18px] font-bold text-ink tracking-tightest inline-flex items-center gap-2">
          Todo al día <Check className="text-worked-strong" size={18} strokeWidth={2.6} />
        </div>
        <div className="text-[13.5px] text-fg-3 mt-1.5 max-w-md leading-snug">
          Por ahora no hay vencimientos cercanos ni documentos atrasados. El
          sistema revisa automáticamente cada 6 horas — si subes un nuevo
          documento con fecha, va a aparecer aquí si está cerca de vencer.
        </div>
      </div>
    </motion.div>
  );
}
