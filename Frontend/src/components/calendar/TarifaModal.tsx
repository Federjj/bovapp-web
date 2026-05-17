import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, X } from "lucide-react";
import { api } from "@/lib/api";
import { Button, IconButton } from "@/components/ui";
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
  busId,
  busAlias,
  currentTarifa,
  year,
  month,
  onClose,
}: {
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
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["calendar"] });
      onClose();
    },
  });

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div onClick={onClose} className="absolute inset-0 bg-ink/45" />
      <div className="relative w-[520px] max-w-[95vw] max-h-[95vh] overflow-auto bg-surface rounded-lg p-6 shadow-3">
        <div className="flex items-center justify-between mb-5">
          <div>
            <h3 className="m-0 text-[22px] font-bold leading-tight">Cambiar tarifa</h3>
            <span className="font-mono text-sm font-semibold text-brand lowercase">
              {busAlias}
            </span>
          </div>
          <IconButton icon={<X size={18} />} onClick={onClose} ariaLabel="Cerrar" />
        </div>

        {currentTarifa && (
          <p className="text-sm text-fg-2 mb-5">
            Tarifa actual:{" "}
            <strong className="font-mono">{formatSoles(currentTarifa)}</strong>
          </p>
        )}

        {/* Nueva tarifa */}
        <label className="block text-xs font-semibold text-fg-2 mb-1.5">
          Nueva tarifa
        </label>
        <div className="relative mb-5">
          <span className="absolute left-3.5 top-1/2 -translate-y-1/2 font-mono font-medium text-fg-3 pointer-events-none">
            S/
          </span>
          <input
            type="number"
            inputMode="decimal"
            step="0.01"
            min="0"
            value={valor}
            onChange={(e) => setValor(e.target.value)}
            placeholder="0"
            className="w-full px-3.5 py-3.5 pl-11 rounded-md border-2 border-brand bg-bg text-2xl font-mono font-semibold text-ink focus:outline-none"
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
              className="ml-auto px-2 py-1 rounded border border-line-2 bg-surface text-sm font-mono"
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
              className="ml-auto px-2 py-1 rounded border border-line-2 bg-surface text-sm font-mono"
            />
          </RadioRow>
          <RadioRow
            checked={hastaMode === "indefinite"}
            onClick={() => setHastaMode("indefinite")}
            label="Indefinidamente"
            hint="Sobreescribe tarifas posteriores"
          />
        </Section>

        {/* Preview */}
        <div className="mt-5 mb-5 p-4 bg-bg rounded-md border border-line text-sm">
          {!rangeValid ? (
            <span className="text-not-worked-strong font-semibold">
              El rango es inválido: la fecha "hasta" debe ser posterior o igual a "desde".
            </span>
          ) : !valorValid ? (
            <span className="text-fg-3">Ingresa la nueva tarifa.</span>
          ) : (
            <>
              Esta tarifa de <strong className="font-mono">{formatSoles(valor)}</strong>{" "}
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
              <span className="text-fg-2">
                Los días ya marcados como trabajados en el rango se reasignarán a la nueva tarifa y sus ingresos se recalcularán.
              </span>
            </>
          )}
        </div>

        {change.isError && (
          <div className="text-sm text-not-worked-strong mb-3">
            No se pudo aplicar la tarifa.
          </div>
        )}

        <div className="flex gap-3">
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
        </div>
      </div>
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="mb-4">
      <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-2">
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
      className={`flex items-center gap-3 px-3.5 py-2.5 rounded-md border text-left transition-colors ${
        checked
          ? "border-2 border-brand bg-brand-50"
          : "border border-line bg-surface hover:bg-surface-2"
      }`}
    >
      <span
        className={`w-4 h-4 rounded-full flex-none ${
          checked ? "border-[5px] border-brand" : "border-2 border-line-2"
        }`}
      />
      <span className="text-sm font-semibold text-ink">{label}</span>
      {hint && <span className="text-xs text-fg-3 ml-1">{hint}</span>}
      {children}
    </button>
  );
}
