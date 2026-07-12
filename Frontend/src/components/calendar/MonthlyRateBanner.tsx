/** MonthlyRateBanner — muestra la "tarifa oficial del mes" fijada por
 *  el user + botón editar. Se renderiza en el header del CalendarPage,
 *  justo debajo del anchor visual del mes.
 *
 *  Semántica: la tarifa del mes es un VALOR EXPLÍCITO del user (no un
 *  cálculo derivado). El botón "Tarifa" del TopBar hace cambios por
 *  rango/día individual (overrides); este banner es la referencia
 *  central que N7 del Excel usa como "Precio de día de trabajo".
 */
import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { AlertCircle, Check, Coins, Pencil, X } from "lucide-react";
import { api } from "@/lib/api";
import { formatSoles } from "@/lib/format";
import { Button, IconButton, ModalShell } from "@/components/ui";

const MONTH_NAMES_ES = [
  "enero", "febrero", "marzo", "abril", "mayo", "junio",
  "julio", "agosto", "setiembre", "octubre", "noviembre", "diciembre",
];

export default function MonthlyRateBanner({
  busId,
  busAlias,
  busColor,
  year,
  month,
  monthlyRate,
}: {
  busId: number;
  busAlias: string;
  busColor: string;
  year: number;
  month: number;
  monthlyRate: string | null;
}) {
  const [editing, setEditing] = useState(false);
  const monthName = MONTH_NAMES_ES[month - 1];

  return (
    <>
      <div
        className="flex items-center gap-3 px-4 sm:px-5 py-2.5 rounded-md border"
        style={{
          backgroundColor: `${busColor}14`, // ~8% alpha
          borderColor: `${busColor}33`,     // ~20% alpha
        }}
      >
        <span
          className="w-7 h-7 rounded-md grid place-items-center flex-none"
          style={{ backgroundColor: `${busColor}26`, color: busColor }}
        >
          <Coins size={14} strokeWidth={2.4} />
        </span>
        <div className="flex-1 min-w-0">
          <div className="text-[10px] font-bold uppercase tracking-[0.08em] text-fg-2">
            Tarifa del mes · {monthName}
          </div>
          <div className="mt-0.5 flex items-baseline gap-2 flex-wrap">
            {monthlyRate ? (
              <span
                className="font-mono font-extrabold text-[20px] tabular tracking-tight"
                style={{ color: busColor }}
              >
                {formatSoles(monthlyRate)}
              </span>
            ) : (
              <span className="text-[14px] italic text-fg-3">
                Sin fijar — click en editar para configurar
              </span>
            )}
          </div>
        </div>
        <button
          onClick={() => setEditing(true)}
          aria-label="Editar tarifa del mes"
          className="pressable inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md bg-surface border border-line text-[12px] font-semibold text-fg-1 hover:border-brand-200 transition-colors"
        >
          <Pencil size={12} strokeWidth={2.4} />
          Editar
        </button>
      </div>

      <AnimatePresence>
        {editing && (
          <MonthlyRateModal
            busId={busId}
            busAlias={busAlias}
            busColor={busColor}
            year={year}
            month={month}
            currentValor={monthlyRate}
            onClose={() => setEditing(false)}
          />
        )}
      </AnimatePresence>
    </>
  );
}

/* ============================================================
 * Modal — un solo input + guardar/borrar
 * ============================================================ */

function MonthlyRateModal({
  busId,
  busAlias,
  busColor,
  year,
  month,
  currentValor,
  onClose,
}: {
  busId: number;
  busAlias: string;
  busColor: string;
  year: number;
  month: number;
  currentValor: string | null;
  onClose: () => void;
}) {
  const [valor, setValor] = useState(currentValor ?? "");
  const queryClient = useQueryClient();
  const monthName = MONTH_NAMES_ES[month - 1];

  useEffect(() => {
    setValor(currentValor ?? "");
  }, [currentValor]);

  const upsert = useMutation({
    mutationFn: () =>
      api.upsertMonthlyRate({
        bus_id: busId,
        year,
        month,
        valor: valor.trim(),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["calendar"] });
      onClose();
    },
  });

  const remove = useMutation({
    mutationFn: () => api.deleteMonthlyRate(busId, year, month),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["calendar"] });
      onClose();
    },
  });

  const parsedValor = Number(valor);
  const canSubmit = valor.trim().length > 0 && parsedValor > 0;
  const errorMsg =
    upsert.error?.message ?? remove.error?.message ?? null;

  return (
    <ModalShell open={true} onClose={onClose}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (canSubmit) upsert.mutate();
        }}
        className="relative w-[440px] max-w-[95vw] bg-surface rounded-[18px] border border-line shadow-2 overflow-hidden"
      >
        <div className="px-6 pt-5 pb-4 border-b border-line/40 flex items-center justify-between gap-3">
          <div className="min-w-0">
            <h3 className="m-0 text-[18px] font-bold text-ink tracking-tightest">
              Tarifa del mes
            </h3>
            <div className="mt-1 flex items-center gap-2 text-[12px] text-fg-3">
              <span
                className="inline-flex items-center gap-1 px-2 py-0.5 rounded-pill font-mono text-[11px] font-bold lowercase"
                style={{
                  backgroundColor: `${busColor}26`,
                  color: busColor,
                  border: `1px solid ${busColor}40`,
                }}
              >
                {busAlias}
              </span>
              <span>{monthName} {year}</span>
            </div>
          </div>
          <IconButton
            icon={<X size={16} />}
            onClick={onClose}
            ariaLabel="Cerrar"
            className="!w-8 !h-8 shrink-0"
          />
        </div>

        <div className="px-6 py-5 flex flex-col gap-4">
          <label className="block">
            <span className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em]">
              Valor
            </span>
            <div className="relative mt-1.5">
              <span className="absolute left-4 top-1/2 -translate-y-1/2 font-mono font-medium text-fg-3 text-base pointer-events-none">
                S/
              </span>
              <input
                type="number"
                inputMode="decimal"
                step="0.01"
                min="0"
                value={valor}
                onChange={(e) => setValor(e.target.value)}
                placeholder="500"
                className="w-full px-4 py-3.5 pl-12 rounded-md border border-line-2 bg-bg-deep text-[24px] font-mono font-extrabold text-ink tabular tracking-tight transition-shadow focus:outline-none focus:border-brand focus-visible:ring-2 focus-visible:ring-brand/25"
                autoFocus
              />
            </div>
            <span className="mt-2 block text-[12px] text-fg-3 leading-snug">
              Esta es la tarifa que se toma como base para el Excel del mes y para
              lo que responde Sia. Los días con tarifa distinta (editados desde
              el detalle del día) aparecen como ajustes.
            </span>
          </label>

          {errorMsg && (
            <div className="flex items-start gap-2 px-3 py-2.5 rounded-md bg-not-worked-bg/60 border border-not-worked/30 text-[13px] text-not-worked-strong">
              <AlertCircle size={14} className="shrink-0 mt-0.5" />
              <span className="flex-1 leading-snug">{errorMsg}</span>
            </div>
          )}

          <div className="flex gap-2 mt-1">
            {currentValor && (
              <Button
                type="button"
                variant="secondary"
                onClick={() => remove.mutate()}
                disabled={remove.isPending || upsert.isPending}
                className="justify-center"
              >
                {remove.isPending ? "Borrando…" : "Quitar"}
              </Button>
            )}
            <Button
              type="button"
              variant="secondary"
              onClick={onClose}
              className="flex-1 justify-center"
            >
              Cancelar
            </Button>
            <Button
              type="submit"
              variant="primary"
              icon={<Check size={16} />}
              disabled={!canSubmit || upsert.isPending}
              className="flex-1 justify-center"
            >
              {upsert.isPending ? "Guardando…" : "Guardar"}
            </Button>
          </div>
        </div>
      </form>
    </ModalShell>
  );
}
