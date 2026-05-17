import { useEffect, useMemo, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { api } from "@/lib/api";
import type { CalendarMonth } from "@/lib/types";
import { Button, Card } from "@/components/ui";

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
    <Card padding="p-5" className="flex flex-col">
      <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-3">
        Notas del mes
      </div>
      <textarea
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        placeholder="Notas generales del mes para este bus (ej: revisión técnica pendiente, vacaciones del operador, etc.)"
        rows={5}
        className="w-full px-3.5 py-2.5 rounded-md border border-line-2 bg-bg text-sm text-fg-1 resize-none focus:outline-none focus:border-brand"
      />
      <Button
        type="button"
        variant="primary"
        icon={<Check size={16} />}
        disabled={!dirty || upsert.isPending}
        onClick={() => upsert.mutate()}
        className="self-end mt-3 h-10 px-5"
      >
        {upsert.isPending ? "Guardando…" : "Guardar"}
      </Button>
      {upsert.isError && (
        <div className="text-xs text-not-worked-strong mt-2 self-end">
          No se pudo guardar.
        </div>
      )}
    </Card>
  );
}

export function DailyNotesList({ data }: { data: CalendarMonth }) {
  const notes = useMemo(
    () =>
      data.days
        .filter((d) => d.notas && d.notas.trim().length > 0)
        .map((d) => ({
          day: Number(d.fecha.slice(-2)),
          fecha: d.fecha,
          texto: d.notas as string,
        })),
    [data.days]
  );

  return (
    <Card padding="p-5" className="flex flex-col">
      <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-3">
        Notas de los días ({notes.length})
      </div>
      {notes.length === 0 ? (
        <div className="text-sm text-fg-3">Ningún día de este mes tiene nota.</div>
      ) : (
        <ul className="flex flex-col gap-2">
          {notes.map((n) => (
            <li
              key={n.fecha}
              className="flex items-baseline gap-3 px-3 py-2 bg-bg rounded-md border border-line"
            >
              <span className="font-mono font-bold text-base text-ink flex-none w-7 text-right">
                {n.day}
              </span>
              <span className="text-sm text-fg-1 leading-snug">{n.texto}</span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
