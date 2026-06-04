/** Notes panels (Fase 13.5.F — rediseño).
 *
 * MonthNotesPanel: textarea para nota mensual del bus.
 * DailyNotesList: lista de los días del mes que tienen nota.
 *
 * Audit findings aplicados:
 *  - Cards rounded-[16px] → rounded-[18px] (consistencia dashboard rediseñado)
 *  - Eyebrows text-[11px] tracking-[0.06em] → text-[10px] tracking-[0.07em]
 *    (consistencia con DayDetail/SectionLabel)
 *  - Textarea bg-bg → bg-bg-deep (mejor contraste en dark)
 *  - Focus ring en textarea (accesibilidad)
 *  - Botón "Guardar" conditional con AnimatePresence (sólo si hay cambios)
 *  - Error con AlertCircle + tinted box
 *  - DailyNotes items con stripe brand sutil + motion entrance staggered
 *  - DailyNotes count como pill chip tinted (consistente con SectionHeader del DayDetail)
 *  - Empty state con mini-icono StickyNote
 *  - Day-of-week label adicional para más contexto temporal
 */
import { useEffect, useMemo, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { AlertCircle, Check, StickyNote } from "lucide-react";
import { api } from "@/lib/api";
import type { CalendarMonth } from "@/lib/types";
import { Button } from "@/components/ui";

const ITEM_VARIANTS = {
  hidden: { opacity: 0, y: -4 },
  visible: (i: number) => ({
    opacity: 1,
    y: 0,
    transition: {
      duration: 0.22,
      delay: i * 0.025, // stagger sutil
      ease: [0.2, 0.8, 0.2, 1] as [number, number, number, number],
    },
  }),
};

const DOW_ES = ["dom", "lun", "mar", "mié", "jue", "vie", "sáb"];

/* ============================================================
 * MonthNotesPanel
 * ============================================================ */

export function MonthNotesPanel({ data }: { data: CalendarMonth }) {
  const queryClient = useQueryClient();
  const initial = data.monthly_note ?? "";
  const [draft, setDraft] = useState(initial);

  useEffect(() => {
    setDraft(data.monthly_note ?? "");
  }, [data.monthly_note, data.bus_id, data.year, data.month]);

  const dirty = draft !== initial;

  const upsert = useMutation({
    mutationFn: () =>
      api.upsertMonthlyNote({
        bus_id: data.bus_id,
        year: data.year,
        month: data.month,
        contenido: draft,
      }),
    onSuccess: () =>
      queryClient.invalidateQueries({
        queryKey: ["calendar", data.bus_id, data.year, data.month],
      }),
  });

  return (
    <div className="bg-surface rounded-[18px] border border-line shadow-1 p-5 flex flex-col">
      <SectionLabel>Notas del mes</SectionLabel>
      <textarea
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        placeholder="Notas generales del mes para este bus (ej: revisión técnica pendiente, vacaciones del operador, etc.)"
        rows={5}
        className="mt-2.5 w-full px-3.5 py-2.5 rounded-md border border-line-2 bg-bg-deep text-[13.5px] text-fg-1 placeholder:text-fg-3 resize-none transition-shadow focus:outline-none focus:border-brand focus-visible:ring-2 focus-visible:ring-brand/25"
      />

      {/* Save button only when dirty — menos noise visual */}
      <AnimatePresence>
        {dirty && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            transition={{ duration: 0.2 }}
            className="overflow-hidden"
          >
            <Button
              type="button"
              variant="primary"
              icon={<Check size={14} />}
              disabled={upsert.isPending}
              onClick={() => upsert.mutate()}
              className="self-end mt-3 !h-9 !text-[13px] !px-4 float-right"
            >
              {upsert.isPending ? "Guardando…" : "Guardar"}
            </Button>
          </motion.div>
        )}
      </AnimatePresence>

      {upsert.isError && (
        <div className="mt-2 flex items-center gap-2 text-[12.5px] text-not-worked-strong">
          <AlertCircle size={13} />
          No se pudo guardar.
        </div>
      )}
    </div>
  );
}

/* ============================================================
 * DailyNotesList
 * ============================================================ */

export function DailyNotesList({ data }: { data: CalendarMonth }) {
  const notes = useMemo(
    () =>
      data.days
        .filter((d) => d.notas && d.notas.trim().length > 0)
        .map((d) => {
          const day = Number(d.fecha.slice(-2));
          const [y, m, dd] = d.fecha.split("-").map(Number);
          const dow = new Date(y, m - 1, dd).getDay();
          return {
            day,
            fecha: d.fecha,
            texto: d.notas as string,
            dow: DOW_ES[dow],
          };
        }),
    [data.days]
  );

  return (
    <div className="bg-surface rounded-[18px] border border-line shadow-1 p-5 flex flex-col">
      <div className="flex items-center justify-between mb-3">
        <SectionLabel>Notas de los días</SectionLabel>
        {notes.length > 0 && (
          <motion.span
            key={notes.length}
            initial={{ opacity: 0, scale: 0.85 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.18 }}
            className="inline-flex items-center font-mono tabular text-[11px] font-bold text-brand bg-brand-50 border border-brand/15 rounded-pill px-2 py-0.5"
          >
            {notes.length}
          </motion.span>
        )}
      </div>

      {notes.length === 0 ? (
        <div className="flex items-center gap-2 text-[13px] text-fg-3 italic">
          <StickyNote size={13} className="opacity-60" />
          Ningún día de este mes tiene nota.
        </div>
      ) : (
        <ul className="flex flex-col gap-2">
          <AnimatePresence initial={true}>
            {notes.map((n, i) => (
              <motion.li
                key={n.fecha}
                custom={i}
                variants={ITEM_VARIANTS}
                initial="hidden"
                animate="visible"
                exit={{ opacity: 0, x: 8 }}
                className="group relative flex items-baseline gap-3 px-3.5 py-2.5 bg-bg-deep rounded-md border border-line-2 hover:border-brand-200 transition-colors"
              >
                {/* Stripe brand sutil izquierda — consistencia con DayCell */}
                <span
                  className="absolute left-0 top-2 bottom-2 w-[3px] rounded-r-full bg-brand/40"
                  aria-hidden
                />
                <div className="flex flex-col items-end flex-none w-9 leading-tight pt-0.5">
                  <span className="font-mono font-extrabold text-[16px] text-ink tabular leading-none">
                    {n.day}
                  </span>
                  <span className="text-[10px] text-fg-3 font-semibold uppercase tracking-[0.04em] mt-0.5">
                    {n.dow}
                  </span>
                </div>
                <span className="text-[13.5px] text-fg-1 leading-snug">{n.texto}</span>
              </motion.li>
            ))}
          </AnimatePresence>
        </ul>
      )}
    </div>
  );
}

/* ============================================================
 * Helper
 * ============================================================ */

function SectionLabel({ children }: { children: React.ReactNode }) {
  return (
    <div className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em]">
      {children}
    </div>
  );
}
