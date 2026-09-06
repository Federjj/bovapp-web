/** BusModal (Fase 13.11.A — rediseño).
 *
 * Modal de crear/editar bus. Cambios:
 *  - Migrado a ModalShell (entry/exit anim, ESC, scroll lock, portal)
 *  - rounded-[18px] + border + shadow-2 consistente
 *  - Inputs con focus-visible:ring-brand/25 + bg-bg-deep
 *  - Field labels con [10px] tracking-[0.07em] consistente
 *  - Error banner con AlertCircle
 */
import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, Check, X } from "lucide-react";
import { api } from "@/lib/api";
import type { Bus } from "@/lib/types";
import { BUS_COLOR_PALETTE, busColorOr } from "@/lib/busColors";
import { Button, IconButton, ModalShell } from "@/components/ui";

export default function BusModal({
  bus,
  onClose,
}: {
  bus: Bus | null;
  onClose: () => void;
}) {
  const isEdit = bus !== null;
  const [placa, setPlaca] = useState(bus?.placa ?? "");
  const [alias, setAlias] = useState(bus?.alias ?? "");
  const [modelo, setModelo] = useState(bus?.modelo ?? "");
  // En "crear" arranca vacío (`null`) para que el backend auto-asigne
  // según orden. En "editar" precargamos el color actual del bus.
  const [color, setColor] = useState<string | null>(bus?.color ?? null);
  // Sueldo del chofer (liquidación semanal). Vacío = usar default (90/15).
  const [sueldoDiario, setSueldoDiario] = useState(bus?.sueldo_diario ?? "");
  const [montoPorViaje, setMontoPorViaje] = useState(bus?.monto_por_viaje ?? "");

  useEffect(() => {
    setPlaca(bus?.placa ?? "");
    setAlias(bus?.alias ?? "");
    setModelo(bus?.modelo ?? "");
    setColor(bus?.color ?? null);
    setSueldoDiario(bus?.sueldo_diario ?? "");
    setMontoPorViaje(bus?.monto_por_viaje ?? "");
  }, [bus]);

  const queryClient = useQueryClient();

  const create = useMutation({
    mutationFn: () =>
      api.createBus({
        placa: placa.trim(),
        alias: alias.trim(),
        modelo: modelo.trim() || null,
        color: color ?? null,
        sueldo_diario: sueldoDiario.trim() || null,
        monto_por_viaje: montoPorViaje.trim() || null,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["buses"] });
      onClose();
    },
  });

  const update = useMutation({
    mutationFn: () =>
      api.updateBus(bus!.id, {
        placa: placa.trim(),
        alias: alias.trim(),
        modelo: modelo.trim() || null,
        color: color ?? null,
        sueldo_diario: sueldoDiario.trim() || null,
        monto_por_viaje: montoPorViaje.trim() || null,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["buses"] });
      queryClient.invalidateQueries({ queryKey: ["calendar"] });
      onClose();
    },
  });

  const mutation = isEdit ? update : create;
  const canSubmit = placa.trim().length > 0 && alias.trim().length > 0;

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;
    mutation.mutate();
  };

  const inputCls =
    "w-full px-3.5 py-2.5 rounded-md border border-line-2 bg-bg-deep text-[13.5px] text-fg-1 placeholder:text-fg-3 transition-shadow focus:outline-none focus:border-brand focus-visible:ring-2 focus-visible:ring-brand/25";

  const labelCls =
    "text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em]";

  const errorMessage = mutation.error?.message ?? null;

  return (
    <ModalShell open={true} onClose={onClose} zIndex={50}>
      <form
        onSubmit={submit}
        className="relative w-[440px] max-w-[95vw] bg-surface rounded-[18px] border border-line shadow-2 overflow-hidden"
      >
        {/* Header */}
        <div className="px-6 pt-5 pb-4 border-b border-line/40 flex items-center justify-between">
          <h3 className="m-0 text-[18px] font-bold text-ink tracking-tightest">
            {isEdit ? "Editar bus" : "Agregar bus"}
          </h3>
          <IconButton
            icon={<X size={16} />}
            onClick={onClose}
            ariaLabel="Cerrar"
            className="!w-8 !h-8 shrink-0"
          />
        </div>

        {/* Body */}
        <div className="px-6 py-5 flex flex-col gap-4">
          <label className="block">
            <span className={labelCls}>Placa</span>
            <input
              className={`${inputCls} mt-1.5 font-mono uppercase tabular`}
              value={placa}
              onChange={(e) => setPlaca(e.target.value.toUpperCase())}
              placeholder="K1R-417"
              maxLength={20}
              autoFocus
            />
          </label>

          <label className="block">
            <span className={labelCls}>Alias</span>
            <input
              className={`${inputCls} mt-1.5 font-mono lowercase`}
              value={alias}
              onChange={(e) => setAlias(e.target.value.toLowerCase())}
              placeholder="k1r"
              maxLength={20}
            />
            <span className="text-[11px] text-fg-3 mt-1.5 block leading-snug">
              Cómo te refieres al bus al hablar (ej: "k1r").
            </span>
          </label>

          <label className="block">
            <span className={labelCls}>Modelo (opcional)</span>
            <input
              className={`${inputCls} mt-1.5`}
              value={modelo}
              onChange={(e) => setModelo(e.target.value)}
              placeholder="Mercedes Sprinter"
              maxLength={100}
            />
          </label>

          {/* Color picker — 8 swatches de la paleta. Si el user no
              selecciona ninguno en modo crear, el backend auto-asigna. */}
          <div className="block">
            <span className={labelCls}>Color</span>
            <div className="mt-1.5 flex flex-wrap items-center gap-2">
              {BUS_COLOR_PALETTE.map((c) => {
                const selected = color?.toUpperCase() === c.hex.toUpperCase();
                return (
                  <button
                    key={c.hex}
                    type="button"
                    onClick={() => setColor(c.hex)}
                    title={c.label}
                    aria-label={c.label}
                    aria-pressed={selected}
                    className={`w-8 h-8 rounded-full pressable transition-all duration-150 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand/40 ${
                      selected
                        ? "ring-2 ring-offset-2 ring-offset-surface ring-ink scale-110"
                        : "ring-1 ring-line hover:scale-105"
                    }`}
                    style={{ backgroundColor: c.hex }}
                  />
                );
              })}
            </div>
            {!isEdit && !color && (
              <span className="text-[11px] text-fg-3 mt-1.5 block leading-snug">
                Si no eliges, se asigna el siguiente color libre de la paleta.
              </span>
            )}
            {isEdit && color && (
              <div className="mt-2 flex items-center gap-2 text-[11px] text-fg-3">
                <span
                  className="w-3 h-3 rounded-full"
                  style={{ backgroundColor: busColorOr(color) }}
                />
                <span className="font-mono uppercase tabular tracking-tight">
                  {color}
                </span>
              </div>
            )}
          </div>

          {/* Sueldo del chofer — usado en la liquidación semanal (detalle
              del día). Vacío = default S/90 diario · S/15 por viaje. */}
          <div className="block">
            <span className={labelCls}>Sueldo del chofer (opcional)</span>
            <div className="mt-1.5 grid grid-cols-2 gap-2">
              <div className="relative">
                <span className="absolute left-3 top-1/2 -translate-y-1/2 font-mono text-fg-3 text-[12px] pointer-events-none">
                  S/
                </span>
                <input
                  type="number"
                  inputMode="decimal"
                  step="0.01"
                  min="0"
                  className={`${inputCls} pl-8 font-mono tabular`}
                  value={sueldoDiario}
                  onChange={(e) => setSueldoDiario(e.target.value)}
                  placeholder="90"
                />
                <span className="text-[10px] text-fg-3 mt-1 block">por día</span>
              </div>
              <div className="relative">
                <span className="absolute left-3 top-1/2 -translate-y-1/2 font-mono text-fg-3 text-[12px] pointer-events-none">
                  S/
                </span>
                <input
                  type="number"
                  inputMode="decimal"
                  step="0.01"
                  min="0"
                  className={`${inputCls} pl-8 font-mono tabular`}
                  value={montoPorViaje}
                  onChange={(e) => setMontoPorViaje(e.target.value)}
                  placeholder="15"
                />
                <span className="text-[10px] text-fg-3 mt-1 block">por viaje interno</span>
              </div>
            </div>
            <span className="text-[11px] text-fg-3 mt-1.5 block leading-snug">
              Si lo dejas vacío se usa S/90 diario y S/15 por viaje.
            </span>
          </div>

          {errorMessage && (
            <div className="flex items-start gap-2 px-3 py-2.5 rounded-md bg-not-worked-bg/60 border border-not-worked/30 text-[13px] text-not-worked-strong">
              <AlertCircle size={14} className="shrink-0 mt-0.5" />
              <span className="flex-1 leading-snug">{errorMessage}</span>
            </div>
          )}

          {/* Botones */}
          <div className="flex gap-2 mt-2">
            <Button
              variant="secondary"
              onClick={onClose}
              className="flex-1 justify-center"
            >
              Cancelar
            </Button>
            <Button
              variant="primary"
              type="submit"
              icon={<Check size={16} />}
              disabled={!canSubmit || mutation.isPending}
              className="flex-1 justify-center"
            >
              {mutation.isPending ? "Guardando…" : isEdit ? "Guardar" : "Crear"}
            </Button>
          </div>
        </div>
      </form>
    </ModalShell>
  );
}
