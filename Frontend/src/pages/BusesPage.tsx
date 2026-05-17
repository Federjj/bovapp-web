import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bus as BusIcon, Pencil, Plus, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import type { Bus } from "@/lib/types";
import TopBar from "@/components/TopBar";
import { Button, Card } from "@/components/ui";
import BusModal from "@/components/buses/BusModal";

export default function BusesPage() {
  const queryClient = useQueryClient();
  const [modalOpen, setModalOpen] = useState(false);
  const [editingBus, setEditingBus] = useState<Bus | null>(null);

  const busesQuery = useQuery({ queryKey: ["buses"], queryFn: api.listBuses });

  const deleteBus = useMutation({
    mutationFn: api.deleteBus,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["buses"] });
      queryClient.invalidateQueries({ queryKey: ["calendar"] });
    },
  });

  const onAdd = () => {
    setEditingBus(null);
    setModalOpen(true);
  };
  const onEdit = (bus: Bus) => {
    setEditingBus(bus);
    setModalOpen(true);
  };
  const onDelete = (bus: Bus) => {
    if (
      !window.confirm(
        `¿Borrar el bus ${bus.alias} (${bus.placa})? Se eliminarán sus tarifas y registros diarios. Esta acción no se puede deshacer.`
      )
    ) {
      return;
    }
    deleteBus.mutate(bus.id);
  };

  return (
    <>
      <TopBar
        title="Buses"
        eyebrow={`${busesQuery.data?.length ?? 0} en la flota`}
        action={
          <Button variant="primary" icon={<Plus size={16} />} onClick={onAdd}>
            Agregar bus
          </Button>
        }
      />

      <div className="flex-1 p-7 overflow-auto">
        {busesQuery.isLoading && <Card>Cargando…</Card>}
        {busesQuery.isError && <Card>Error cargando buses.</Card>}
        {busesQuery.data?.length === 0 && (
          <Card>
            <div className="text-center py-8">
              <div className="text-fg-3 text-sm mb-3">Todavía no tenés ningún bus.</div>
              <Button variant="primary" icon={<Plus size={16} />} onClick={onAdd}>
                Agregar el primero
              </Button>
            </div>
          </Card>
        )}

        {busesQuery.data && busesQuery.data.length > 0 && (
          <Card padding="p-0">
            <table className="w-full">
              <thead>
                <tr className="border-b border-line">
                  <th className="text-left text-xs font-bold text-fg-3 uppercase tracking-[0.04em] py-3 px-5 w-[110px]">
                    Alias
                  </th>
                  <th className="text-left text-xs font-bold text-fg-3 uppercase tracking-[0.04em] py-3 px-5">
                    Placa
                  </th>
                  <th className="text-left text-xs font-bold text-fg-3 uppercase tracking-[0.04em] py-3 px-5">
                    Modelo
                  </th>
                  <th className="w-[120px]" />
                </tr>
              </thead>
              <tbody>
                {busesQuery.data.map((bus) => (
                  <tr
                    key={bus.id}
                    className="border-b border-line last:border-b-0 hover:bg-surface-2"
                  >
                    <td className="py-3 px-5">
                      <span className="inline-flex items-center gap-2 font-mono font-bold text-base text-ink lowercase">
                        <BusIcon size={16} className="text-brand" />
                        {bus.alias}
                      </span>
                    </td>
                    <td className="py-3 px-5 font-mono text-sm text-fg-1">{bus.placa}</td>
                    <td className="py-3 px-5 text-sm text-fg-2">
                      {bus.modelo || <span className="text-fg-4">—</span>}
                    </td>
                    <td className="py-3 px-5">
                      <div className="flex items-center gap-1 justify-end">
                        <button
                          onClick={() => onEdit(bus)}
                          aria-label="Editar"
                          className="w-8 h-8 grid place-items-center rounded border border-line bg-surface hover:bg-bg text-fg-2 transition-colors"
                        >
                          <Pencil size={14} />
                        </button>
                        <button
                          onClick={() => onDelete(bus)}
                          disabled={deleteBus.isPending}
                          aria-label="Borrar"
                          className="w-8 h-8 grid place-items-center rounded border border-line bg-surface hover:bg-not-worked-bg text-fg-2 hover:text-not-worked-strong transition-colors disabled:opacity-40"
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        )}

        {deleteBus.isError && (
          <div className="text-sm text-not-worked-strong mt-3">
            No se pudo borrar el bus.
          </div>
        )}
      </div>

      {modalOpen && <BusModal bus={editingBus} onClose={() => setModalOpen(false)} />}
    </>
  );
}
