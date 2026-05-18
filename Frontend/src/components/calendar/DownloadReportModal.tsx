import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Bus as BusIcon,
  Check,
  Download,
  FileArchive,
  FileSpreadsheet,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import { Button, IconButton } from "@/components/ui";

export default function DownloadReportModal({
  defaultBusId,
  year,
  onClose,
}: {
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

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div onClick={onClose} className="absolute inset-0 bg-ink/45" />
      <div className="relative w-[440px] max-w-[95vw] bg-surface rounded-lg p-6 shadow-3">
        <div className="flex items-center justify-between mb-5">
          <h3 className="m-0 text-[22px] font-bold">Descargar informe</h3>
          <IconButton icon={<X size={18} />} onClick={onClose} ariaLabel="Cerrar" />
        </div>

        <div className="text-sm text-fg-2 mb-5">
          Año: <strong className="font-mono text-ink">{year}</strong>. Cada bus
          genera un <code className="text-[11px] bg-bg px-1 py-0.5 rounded">.xlsm</code>{" "}
          con 12 hojas (una por mes).
        </div>

        <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-2 flex items-center justify-between">
          Buses a incluir
          <span className="flex gap-2 normal-case font-semibold tracking-normal">
            <button
              onClick={all}
              className="text-[11px] text-brand hover:underline"
            >
              todos
            </button>
            <span className="text-fg-4">·</span>
            <button
              onClick={none}
              className="text-[11px] text-fg-3 hover:underline"
            >
              ninguno
            </button>
          </span>
        </div>

        {busesQuery.isLoading ? (
          <div className="text-sm text-fg-3">Cargando buses…</div>
        ) : (
          <div className="flex flex-col gap-2 mb-5">
            {allBuses.map((bus) => {
              const selected = selectedBusIds.includes(bus.id);
              return (
                <button
                  key={bus.id}
                  type="button"
                  onClick={() => toggle(bus.id)}
                  className={`flex items-center gap-3 p-3 rounded-md border text-left transition-colors ${
                    selected
                      ? "border-2 border-brand bg-brand-50"
                      : "border border-line bg-bg hover:bg-surface-2"
                  }`}
                >
                  <div
                    className={`w-5 h-5 rounded grid place-items-center flex-none ${
                      selected ? "bg-brand text-white" : "bg-surface border border-line-2"
                    }`}
                  >
                    {selected && <Check size={14} strokeWidth={3} />}
                  </div>
                  <BusIcon size={16} className="text-brand flex-none" />
                  <div className="flex-1 min-w-0">
                    <div className="font-mono font-bold text-sm lowercase text-ink">
                      {bus.alias}
                    </div>
                    <div className="text-[11px] text-fg-3 font-mono">{bus.placa}</div>
                  </div>
                </button>
              );
            })}
          </div>
        )}

        <div className="mb-5 p-3 bg-bg rounded-md border border-line text-sm flex items-center gap-2">
          {isZip ? (
            <>
              <FileArchive size={16} className="text-brand flex-none" />
              <span>
                Se descargará <strong>1 archivo .zip</strong> con {selectedBusIds.length}{" "}
                informes adentro.
              </span>
            </>
          ) : selectedBusIds.length === 1 ? (
            <>
              <FileSpreadsheet size={16} className="text-brand flex-none" />
              <span>
                Se descargará <strong>1 archivo .xlsm</strong> del bus seleccionado.
              </span>
            </>
          ) : (
            <span className="text-fg-3">Selecciona al menos un bus.</span>
          )}
        </div>

        <div className="flex gap-3">
          <Button variant="secondary" onClick={onClose} className="flex-1 justify-center">
            Cancelar
          </Button>
          <Button
            variant="primary"
            icon={<Download size={16} />}
            disabled={selectedBusIds.length === 0}
            onClick={handleDownload}
            className="flex-1 justify-center"
          >
            Descargar
          </Button>
        </div>
      </div>
    </div>
  );
}
