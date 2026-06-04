/** DownloadReportModal (Fase 13.5.E — rediseño).
 *
 * Audit findings aplicados:
 *  - Manual backdrop + fixed div → `ModalShell` (entry/exit anim, ESC, scroll lock)
 *  - Bus button active: heavy `border-2 + bg-brand-50` → sutil `bg-brand-50/60`
 *    + ring-brand/15 + border-brand/30
 *  - Checkbox custom: cleaner — bg-brand cuando checked con scale-in del Check
 *  - Header: "Año:" en prose corrida → eyebrow chip con año mono prominente
 *  - "todos / ninguno" links sin treatment → pills mini con hover
 *  - Preview "Se descargará..." plain → tinted card con icon prominente
 *    según output type (zip / xlsx / empty)
 *  - `.pressable` en todos los interactivos
 *  - Animated count badge para feedback de selección
 */
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  Bus as BusIcon,
  Check,
  Download,
  FileArchive,
  FileSpreadsheet,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import { Button, IconButton, ModalShell } from "@/components/ui";

export default function DownloadReportModal({
  open,
  defaultBusId,
  year,
  onClose,
}: {
  open: boolean;
  defaultBusId: number | null;
  year: number;
  onClose: () => void;
}) {
  const busesQuery = useQuery({ queryKey: ["buses"], queryFn: api.listBuses });
  const [selectedBusIds, setSelectedBusIds] = useState<number[]>(() =>
    defaultBusId !== null ? [defaultBusId] : []
  );

  const toggle = (id: number) =>
    setSelectedBusIds((curr) =>
      curr.includes(id) ? curr.filter((x) => x !== id) : [...curr, id]
    );
  const all = () => setSelectedBusIds((busesQuery.data ?? []).map((b) => b.id));
  const none = () => setSelectedBusIds([]);

  const handleDownload = () => {
    if (selectedBusIds.length === 0) return;
    const url =
      selectedBusIds.length === 1
        ? api.yearlyReportUrl(selectedBusIds[0], year)
        : api.yearlyReportZipUrl(selectedBusIds, year);
    window.open(url, "_blank");
    onClose();
  };

  const isZip = selectedBusIds.length > 1;
  const allBuses = busesQuery.data ?? [];
  const selectedCount = selectedBusIds.length;
  const totalCount = allBuses.length;

  return (
    <ModalShell open={open} onClose={onClose}>
      <div className="relative w-[460px] max-w-[95vw] max-h-[92vh] bg-surface rounded-[18px] border border-line shadow-2 flex flex-col overflow-hidden">
        {/* HEADER */}
        <header className="px-6 pt-5 pb-4 border-b border-line/80 flex items-start justify-between gap-3 shrink-0">
          <div>
            <h3 className="m-0 text-[22px] font-bold leading-tight text-ink tracking-tightest">
              Descargar informe
            </h3>
            <div className="flex items-center gap-2 mt-1.5">
              <span className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em]">
                Año
              </span>
              <span className="font-mono font-extrabold text-base text-brand tabular leading-none">
                {year}
              </span>
            </div>
          </div>
          <IconButton
            icon={<X size={16} />}
            onClick={onClose}
            ariaLabel="Cerrar"
            className="!w-8 !h-8 shrink-0"
          />
        </header>

        {/* BODY scrollable */}
        <div className="flex-1 overflow-y-auto px-6 py-5">
          {/* Info card sobre formato */}
          <div className="mb-5 p-3.5 rounded-md bg-bg-deep border border-line-2 text-[13px] text-fg-2 leading-relaxed">
            Cada bus genera un{" "}
            <code className="text-[11.5px] font-mono bg-surface px-1.5 py-0.5 rounded border border-line-2 text-fg-1">
              .xlsm
            </code>{" "}
            con 12 hojas (una por mes).
          </div>

          {/* Header lista de buses con quick-actions */}
          <div className="flex items-center justify-between mb-2.5">
            <div className="inline-flex items-center gap-2">
              <span className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em]">
                Buses a incluir
              </span>
              {selectedCount > 0 && (
                <motion.span
                  key={selectedCount}
                  initial={{ opacity: 0, scale: 0.8 }}
                  animate={{ opacity: 1, scale: 1 }}
                  transition={{ duration: 0.18 }}
                  className="inline-flex items-center font-mono tabular text-[11px] font-bold text-brand bg-brand-50 border border-brand/20 rounded-pill px-2 py-0.5"
                >
                  {selectedCount}/{totalCount}
                </motion.span>
              )}
            </div>
            <div className="flex items-center gap-1">
              <QuickAction
                onClick={all}
                label="todos"
                disabled={selectedCount === totalCount || totalCount === 0}
              />
              <span className="text-fg-3/40 text-[10px]">·</span>
              <QuickAction
                onClick={none}
                label="ninguno"
                disabled={selectedCount === 0}
              />
            </div>
          </div>

          {busesQuery.isLoading ? (
            <div className="text-sm text-fg-3 italic">Cargando buses…</div>
          ) : allBuses.length === 0 ? (
            <div className="text-sm text-fg-3 italic">No hay buses registrados.</div>
          ) : (
            <ul className="flex flex-col gap-2 mb-5">
              {allBuses.map((bus) => {
                const selected = selectedBusIds.includes(bus.id);
                return (
                  <li key={bus.id}>
                    <button
                      type="button"
                      onClick={() => toggle(bus.id)}
                      className={`pressable w-full flex items-center gap-3 p-3 rounded-md text-left transition-all duration-150 ${
                        selected
                          ? "bg-brand-50/60 border border-brand/30 ring-1 ring-brand/15"
                          : "bg-bg-deep border border-line-2 hover:bg-surface-2 hover:border-brand-200"
                      }`}
                      aria-pressed={selected}
                    >
                      {/* Checkbox con scale-in del check */}
                      <span
                        className={`relative w-5 h-5 rounded grid place-items-center flex-none transition-all duration-150 ${
                          selected
                            ? "bg-brand"
                            : "bg-surface border border-line-2"
                        }`}
                      >
                        <motion.span
                          initial={false}
                          animate={{
                            scale: selected ? 1 : 0,
                            opacity: selected ? 1 : 0,
                          }}
                          transition={{ duration: 0.16, ease: [0.2, 0.8, 0.2, 1] }}
                          className="text-white inline-flex"
                        >
                          <Check size={13} strokeWidth={3} />
                        </motion.span>
                      </span>
                      <BusIcon
                        size={15}
                        className={selected ? "text-brand" : "text-fg-3"}
                        strokeWidth={2.2}
                      />
                      <div className="flex-1 min-w-0">
                        <div
                          className={`font-mono font-bold text-[13.5px] lowercase ${
                            selected ? "text-brand-500" : "text-ink"
                          }`}
                        >
                          {bus.alias}
                        </div>
                        <div className="text-[11px] text-fg-3 font-mono tabular">
                          {bus.placa}
                        </div>
                      </div>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}

          {/* Preview tinted dinámico */}
          <PreviewCard
            count={selectedCount}
            isZip={isZip}
          />
        </div>

        {/* FOOTER sticky */}
        <footer className="px-6 py-4 border-t border-line/80 bg-surface/85 backdrop-blur-md flex gap-3 shrink-0">
          <Button variant="secondary" onClick={onClose} className="flex-1 justify-center">
            Cancelar
          </Button>
          <Button
            variant="primary"
            icon={<Download size={16} />}
            disabled={selectedCount === 0}
            onClick={handleDownload}
            className="flex-1 justify-center"
          >
            Descargar
          </Button>
        </footer>
      </div>
    </ModalShell>
  );
}

/* ============================================================
 * QuickAction — "todos / ninguno" links refinados
 * ============================================================ */

function QuickAction({
  onClick,
  label,
  disabled,
}: {
  onClick: () => void;
  label: string;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className="pressable text-[11px] font-semibold text-fg-3 hover:text-brand transition-colors px-1.5 py-0.5 rounded disabled:opacity-30 disabled:cursor-not-allowed disabled:hover:text-fg-3"
    >
      {label}
    </button>
  );
}

/* ============================================================
 * PreviewCard — tinted dinámico según output (empty / xlsx / zip)
 * ============================================================ */

function PreviewCard({ count, isZip }: { count: number; isZip: boolean }) {
  if (count === 0) {
    return (
      <div className="p-3.5 rounded-md bg-bg-deep border border-line-2 text-[13px] text-fg-3 italic">
        Selecciona al menos un bus para descargar.
      </div>
    );
  }

  const Icon = isZip ? FileArchive : FileSpreadsheet;
  const fileName = isZip ? "1 archivo .zip" : "1 archivo .xlsm";
  const detail = isZip ? `con ${count} informes adentro` : "del bus seleccionado";

  return (
    <motion.div
      key={isZip ? "zip" : "xlsx"}
      initial={{ opacity: 0, y: 4 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.18 }}
      className="relative p-3.5 rounded-md border border-brand/15 overflow-hidden flex items-center gap-3"
      style={{
        background:
          "linear-gradient(135deg, rgb(20 82 94 / 0.07) 0%, rgb(20 82 94 / 0.02) 60%, transparent 100%)",
      }}
    >
      <div
        className="absolute inset-0 pointer-events-none"
        style={{
          background:
            "radial-gradient(circle at 92% 0%, rgb(20 82 94 / 0.08), transparent 55%)",
        }}
        aria-hidden
      />
      <div className="relative w-9 h-9 rounded-md bg-brand-50 border border-brand/15 grid place-items-center shrink-0">
        <Icon size={16} className="text-brand" />
      </div>
      <div className="relative text-[13px] text-fg-1 leading-snug">
        Se descargará <strong className="font-semibold">{fileName}</strong>{" "}
        <span className="text-fg-3">{detail}</span>.
      </div>
    </motion.div>
  );
}
