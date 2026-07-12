/** TarifaModal (Fase 13.5.E — rediseño).
 *
 * Audit findings aplicados:
 *  - Manual backdrop + fixed div → migrado a `ModalShell` (entry/exit anim,
 *    ESC handler, body scroll lock)
 *  - Input tarifa: `border-2 border-brand` permanente (visualmente pre-seleccionado
 *    sin razón) → `border-line-2 + focus:border-brand + ring`
 *  - RadioRow active: heavy `border-2 + bg-brand-50` → sutil
 *    `border-brand/40 + bg-brand-50/60 + ring-brand/15` (Apple-like restraint)
 *  - Radio dot: `border-[5px]` voluminoso → custom mini-dot con scale-in
 *  - Preview card: plain → tinted dinámico según estado (válido / error / vacío)
 *  - Bus alias como pill brand (consistencia DayDetail / dashboard)
 *  - `.pressable` en todos los interactivos
 *  - Footer sticky con backdrop sutil para que las acciones siempre sean visibles
 */
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, Check, X } from "lucide-react";
import { api } from "@/lib/api";
import { Button, IconButton, ModalShell } from "@/components/ui";
import { formatSoles } from "@/lib/format";

type DesdeMode = "today" | "first" | "custom";
type HastaMode = "today" | "last" | "custom" | "indefinite";

function todayLocal(): string {
  const d = new Date();
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}
function pad(n: number): string {
  return String(n).padStart(2, "0");
}
function lastDayOf(year: number, month: number): number {
  return new Date(year, month, 0).getDate();
}
function fmt(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  const date = new Date(y, m - 1, d);
  return date.toLocaleDateString("es-PE", { day: "numeric", month: "long", year: "numeric" });
}

export default function TarifaModal({
  open,
  busId,
  busAlias,
  currentTarifa,
  year,
  month,
  onClose,
}: {
  open: boolean;
  busId: number;
  busAlias: string;
  currentTarifa: string | null;
  year: number;
  month: number;
  onClose: () => void;
}) {
  const today = todayLocal();
  const firstOfMonth = `${year}-${pad(month)}-01`;
  const lastOfMonth = `${year}-${pad(month)}-${pad(lastDayOf(year, month))}`;

  const [valor, setValor] = useState("");
  const [desdeMode, setDesdeMode] = useState<DesdeMode>("today");
  const [desdeCustom, setDesdeCustom] = useState(today);
  const [hastaMode, setHastaMode] = useState<HastaMode>("today");
  const [hastaCustom, setHastaCustom] = useState(today);
  // Preservar por default: si el user ya editó la tarifa de algún día
  // específico desde el DayDetail, no se pisa al aplicar este cambio.
  const [preserveOverrides, setPreserveOverrides] = useState(true);

  const desde =
    desdeMode === "today" ? today : desdeMode === "first" ? firstOfMonth : desdeCustom;
  const hasta =
    hastaMode === "indefinite"
      ? null
      : hastaMode === "today"
        ? today
        : hastaMode === "last"
          ? lastOfMonth
          : hastaCustom;

  const rangeValid = hasta === null || hasta >= desde;
  const valorValid = Number(valor) > 0;
  const canSubmit = rangeValid && valorValid;

  const queryClient = useQueryClient();
  const change = useMutation({
    mutationFn: () =>
      api.changeTarifa({
        bus_id: busId,
        fecha_inicio: desde,
        fecha_fin: hasta,
        nuevo_valor: valor,
        preserve_day_overrides: preserveOverrides,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["calendar"] });
      onClose();
    },
  });

  return (
    <ModalShell open={open} onClose={onClose}>
      <div className="relative w-[540px] max-w-[95vw] max-h-[92vh] bg-surface rounded-[18px] border border-line shadow-2 flex flex-col overflow-hidden">
        {/* HEADER */}
        <header className="px-6 pt-5 pb-4 border-b border-line/80 flex items-start justify-between gap-3 shrink-0">
          <div>
            <h3 className="m-0 text-[22px] font-bold leading-tight text-ink tracking-tightest">
              Cambiar tarifa
            </h3>
            <div className="flex items-center gap-2 mt-1.5">
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-pill bg-brand-50 border border-brand/15 font-mono text-[11px] font-bold text-brand lowercase">
                {busAlias}
              </span>
              {currentTarifa && (
                <span className="text-[12px] text-fg-3">
                  actual:{" "}
                  <strong className="font-mono tabular text-fg-1">
                    {formatSoles(currentTarifa)}
                  </strong>
                </span>
              )}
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
          {/* Nueva tarifa */}
          <label
            htmlFor="tarifa-input"
            className="block text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em] mb-2"
          >
            Nueva tarifa
          </label>
          <div className="relative mb-6">
            <span className="absolute left-4 top-1/2 -translate-y-1/2 font-mono font-medium text-fg-3 text-base pointer-events-none">
              S/
            </span>
            <input
              id="tarifa-input"
              type="number"
              inputMode="decimal"
              step="0.01"
              min="0"
              value={valor}
              onChange={(e) => setValor(e.target.value)}
              placeholder="0"
              className="w-full px-4 py-3.5 pl-12 rounded-md border border-line-2 bg-bg-deep text-[26px] font-mono font-extrabold text-ink tabular tracking-tight transition-all focus:outline-none focus:border-brand focus-visible:ring-2 focus-visible:ring-brand/25"
              autoFocus
            />
          </div>

          {/* Desde */}
          <Section title="Desde">
            <RadioRow
              checked={desdeMode === "today"}
              onClick={() => setDesdeMode("today")}
              label="Hoy"
              hint={fmt(today)}
            />
            <RadioRow
              checked={desdeMode === "first"}
              onClick={() => setDesdeMode("first")}
              label="Primer día del mes visible"
              hint={fmt(firstOfMonth)}
            />
            <RadioRow
              checked={desdeMode === "custom"}
              onClick={() => setDesdeMode("custom")}
              label="Elegir día"
            >
              <input
                type="date"
                value={desdeCustom}
                onChange={(e) => {
                  setDesdeCustom(e.target.value);
                  setDesdeMode("custom");
                }}
                onClick={(e) => e.stopPropagation()}
                className="ml-auto px-2.5 py-1 rounded border border-line-2 bg-surface text-[13px] font-mono tabular focus:outline-none focus:border-brand"
              />
            </RadioRow>
          </Section>

          {/* Hasta */}
          <Section title="Hasta">
            <RadioRow
              checked={hastaMode === "today"}
              onClick={() => setHastaMode("today")}
              label="Hoy"
              hint={fmt(today)}
            />
            <RadioRow
              checked={hastaMode === "last"}
              onClick={() => setHastaMode("last")}
              label="Último día del mes visible"
              hint={fmt(lastOfMonth)}
            />
            <RadioRow
              checked={hastaMode === "custom"}
              onClick={() => setHastaMode("custom")}
              label="Elegir día"
            >
              <input
                type="date"
                value={hastaCustom}
                onChange={(e) => {
                  setHastaCustom(e.target.value);
                  setHastaMode("custom");
                }}
                onClick={(e) => e.stopPropagation()}
                className="ml-auto px-2.5 py-1 rounded border border-line-2 bg-surface text-[13px] font-mono tabular focus:outline-none focus:border-brand"
              />
            </RadioRow>
            <RadioRow
              checked={hastaMode === "indefinite"}
              onClick={() => setHastaMode("indefinite")}
              label="Indefinidamente"
              hint="sobreescribe tarifas posteriores"
            />
          </Section>

          {/* Info: si el rango cubre un mes completo, la "tarifa del mes"
              se sincroniza automáticamente. Esto evita que el user tenga
              que abrir el banner arriba y editar a mano por cada mes. */}
          <div className="mb-4 px-3.5 py-2.5 rounded-md bg-brand-50/60 border border-brand/20 text-[12px] text-fg-1 leading-snug">
            <strong className="text-brand">Nota:</strong> si el rango cubre un
            mes completo (o varios), la <strong>Tarifa del mes</strong> de esos
            meses se actualiza automáticamente al nuevo valor.
          </div>

          {/* Preservar overrides de día individual. Default: activado.
              El <label> con el <input> como hijo hace linking implícito
              del click: cualquier zona del label toggle el checkbox. No
              agregamos onClick manual porque duplicaría el toggle y se
              cancela solo. */}
          <label className="mb-4 flex items-start gap-3 px-3.5 py-2.5 rounded-md bg-bg-deep border border-line-2 cursor-pointer hover:border-brand-200 transition-colors pressable">
            <input
              type="checkbox"
              checked={preserveOverrides}
              onChange={(e) => setPreserveOverrides(e.target.checked)}
              className="mt-0.5 w-4 h-4 flex-none accent-brand cursor-pointer"
            />
            <div className="flex-1 min-w-0">
              <div className="text-[13.5px] font-semibold text-fg-1">
                Preservar días con tarifa editada individualmente
              </div>
              <div className="text-[12px] text-fg-3 mt-0.5 leading-snug">
                Si un día tuvo tarifa distinta (ej. media jornada S/ 225), se
                mantiene ese valor aunque cambies la tarifa del rango.
              </div>
            </div>
          </label>

          {/* PREVIEW — tinted dinámico según estado */}
          <PreviewBox
            rangeValid={rangeValid}
            valorValid={valorValid}
            valor={valor}
            desde={desde}
            hasta={hasta}
          />

          {change.isError && (
            <div className="mt-3 flex items-center gap-2 text-[13px] text-not-worked-strong">
              <AlertCircle size={14} />
              No se pudo aplicar la tarifa. Reintenta.
            </div>
          )}
        </div>

        {/* FOOTER sticky */}
        <footer className="px-6 py-4 border-t border-line/80 bg-surface/85 backdrop-blur-md flex gap-3 shrink-0">
          <Button
            variant="secondary"
            onClick={onClose}
            className="flex-1 justify-center"
          >
            Cancelar
          </Button>
          <Button
            variant="primary"
            icon={<Check size={16} />}
            disabled={!canSubmit || change.isPending}
            onClick={() => change.mutate()}
            className="flex-1 justify-center"
          >
            {change.isPending ? "Aplicando…" : "Aplicar tarifa"}
          </Button>
        </footer>
      </div>
    </ModalShell>
  );
}

/* ============================================================
 * PreviewBox — tinted dinámico
 * ============================================================ */

function PreviewBox({
  rangeValid,
  valorValid,
  valor,
  desde,
  hasta,
}: {
  rangeValid: boolean;
  valorValid: boolean;
  valor: string;
  desde: string;
  hasta: string | null;
}) {
  if (!rangeValid) {
    return (
      <div className="p-4 rounded-md bg-not-worked-bg/50 border border-not-worked/30 flex items-start gap-2.5 text-[13.5px]">
        <AlertCircle size={16} className="text-not-worked-strong shrink-0 mt-0.5" />
        <span className="text-not-worked-strong font-semibold leading-snug">
          El rango es inválido: la fecha "hasta" debe ser posterior o igual a "desde".
        </span>
      </div>
    );
  }

  if (!valorValid) {
    return (
      <div className="p-4 rounded-md bg-bg-deep border border-line-2 text-[13.5px] text-fg-3 italic">
        Ingresa la nueva tarifa para ver el preview.
      </div>
    );
  }

  return (
    <div
      className="relative p-4 rounded-md border border-brand/15 overflow-hidden"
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
      <div className="relative text-[13.5px] leading-relaxed text-fg-1">
        Esta tarifa de{" "}
        <strong className="font-mono tabular text-brand">
          {formatSoles(valor)}
        </strong>{" "}
        aplicará desde <strong>{fmt(desde)}</strong>{" "}
        {hasta === null ? (
          <>
            <strong>de manera indefinida</strong>.
          </>
        ) : (
          <>
            hasta <strong>{fmt(hasta)}</strong>.
          </>
        )}{" "}
        <span className="text-fg-3 text-[12.5px]">
          Los días ya marcados como trabajados en el rango se reasignarán a la nueva
          tarifa y sus ingresos se recalcularán.
        </span>
      </div>
    </div>
  );
}

/* ============================================================
 * Section + RadioRow refinados
 * ============================================================ */

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="mb-5">
      <div className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em] mb-2">
        {title}
      </div>
      <div className="flex flex-col gap-1.5">{children}</div>
    </div>
  );
}

function RadioRow({
  checked,
  onClick,
  label,
  hint,
  children,
}: {
  checked: boolean;
  onClick: () => void;
  label: string;
  hint?: string;
  children?: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`pressable flex items-center gap-3 px-3.5 py-2.5 rounded-md text-left transition-all duration-150 ${
        checked
          ? "bg-brand-50/60 border border-brand/40 ring-1 ring-brand/15"
          : "bg-bg-deep border border-line-2 hover:bg-surface-2 hover:border-brand-200"
      }`}
    >
      {/* Radio dot — outer ring + filled inner cuando checked */}
      <span
        className={`relative w-4 h-4 rounded-full flex-none border-2 transition-colors ${
          checked ? "border-brand" : "border-line-2"
        }`}
      >
        <span
          className={`absolute inset-1 rounded-full bg-brand transition-all duration-150 ${
            checked ? "scale-100 opacity-100" : "scale-0 opacity-0"
          }`}
        />
      </span>
      <span
        className={`text-[13.5px] font-semibold transition-colors ${
          checked ? "text-brand-500" : "text-fg-1"
        }`}
      >
        {label}
      </span>
      {hint && <span className="text-[12px] text-fg-3 ml-1">{hint}</span>}
      {children}
    </button>
  );
}
