/** BusesPage (Fase 13.11.A — rediseño).
 *
 * Cambios aplicados:
 *  - Reemplazado window.confirm() por DeleteBusDialog (modal real con animación)
 *  - Table rediseñada: rounded-[18px], headers consistentes con eyebrows,
 *    row hover refinado, action buttons con tooltips + .pressable
 *  - Motion entrance staggered por row
 *  - Error banner con AlertCircle + AnimatePresence
 *  - Empty state hero con orb pulsando
 */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import {
  AlertCircle,
  Bus as BusIcon,
  Pencil,
  Plus,
  Trash2,
} from "lucide-react";
import { api } from "@/lib/api";
import type { Bus } from "@/lib/types";
import { busColorAlpha, busColorOr } from "@/lib/busColors";
import TopBar from "@/components/TopBar";
import { Button } from "@/components/ui";
import Tooltip from "@/components/Tooltip";
import BusModal from "@/components/buses/BusModal";
import DeleteBusDialog from "@/components/buses/DeleteBusDialog";

export default function BusesPage() {
  const queryClient = useQueryClient();
  const [modalOpen, setModalOpen] = useState(false);
  const [editingBus, setEditingBus] = useState<Bus | null>(null);
  // Bus pendiente de confirmar borrado (null = no hay diálogo abierto)
  const [busToDelete, setBusToDelete] = useState<Bus | null>(null);

  const busesQuery = useQuery({ queryKey: ["buses"], queryFn: api.listBuses });

  const deleteBus = useMutation({
    mutationFn: api.deleteBus,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["buses"] });
      queryClient.invalidateQueries({ queryKey: ["calendar"] });
      setBusToDelete(null);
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

  const buses = busesQuery.data ?? [];

  return (
    <>
      <TopBar
        title="Buses"
        eyebrow={`${buses.length} en la flota`}
        action={
          <Button variant="primary" icon={<Plus size={16} />} onClick={onAdd}>
            Agregar bus
          </Button>
        }
      />

      <div className="flex-1 p-4 sm:p-5 lg:p-7 overflow-auto flex flex-col gap-4 sm:gap-5">
        {/* Error banner del delete */}
        <AnimatePresence>
          {deleteBus.isError && (
            <motion.div
              initial={{ opacity: 0, y: -4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.2 }}
              className="flex items-start gap-2.5 px-4 py-3 rounded-md bg-not-worked-bg/60 border border-not-worked/30 text-[13px] text-not-worked-strong"
            >
              <AlertCircle size={16} className="shrink-0 mt-0.5" />
              <span className="flex-1 leading-snug">
                No se pudo borrar el bus. Reintenta en un momento.
              </span>
            </motion.div>
          )}
        </AnimatePresence>

        {busesQuery.isLoading && (
          <div className="bg-surface rounded-[18px] border border-line p-10 text-center text-fg-3 italic">
            Cargando…
          </div>
        )}
        {busesQuery.isError && (
          <div className="flex items-start gap-2.5 px-4 py-3 rounded-md bg-not-worked-bg/60 border border-not-worked/30 text-[13px] text-not-worked-strong">
            <AlertCircle size={16} className="shrink-0 mt-0.5" />
            <span className="flex-1 leading-snug">Error cargando buses.</span>
          </div>
        )}

        {!busesQuery.isLoading && buses.length === 0 && <EmptyState onAdd={onAdd} />}

        {buses.length > 0 && (
          <>
            {/* Desktop (md+): tabla tradicional.
                Mobile (<md): stack de cards. Una tabla de 4 cols con padding
                px-5 no entra en 380px de viewport — las cards leen mucho
                mejor en celular y dan más espacio al alias + placa. */}
            <motion.div
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.32, ease: [0.2, 0.8, 0.2, 1] }}
              className="hidden md:block bg-surface rounded-[18px] border border-line shadow-1 overflow-hidden"
            >
              <table className="w-full">
                <thead>
                  <tr className="border-b border-line/60 bg-bg-deep/40">
                    <th className="text-left text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em] py-3 px-5 w-[140px]">
                      Alias
                    </th>
                    <th className="text-left text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em] py-3 px-5">
                      Placa
                    </th>
                    <th className="text-left text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em] py-3 px-5">
                      Modelo
                    </th>
                    <th className="w-[100px]" />
                  </tr>
                </thead>
                <tbody>
                  <AnimatePresence initial={true}>
                    {buses.map((bus, i) => (
                      <motion.tr
                        key={bus.id}
                        layout
                        initial={{ opacity: 0, y: 4 }}
                        animate={{ opacity: 1, y: 0 }}
                        exit={{ opacity: 0, x: 8 }}
                        transition={{
                          duration: 0.2,
                          delay: Math.min(i * 0.03, 0.3),
                          ease: [0.2, 0.8, 0.2, 1],
                        }}
                        className="border-b border-line/40 last:border-b-0 group hover:bg-bg-deep/40 transition-colors"
                      >
                        <td className="py-3 px-5">
                          <span className="inline-flex items-center gap-2.5 font-mono font-bold text-[15px] text-ink lowercase">
                            <span
                              className="w-6 h-6 rounded-md grid place-items-center flex-none"
                              style={{
                                backgroundColor: busColorAlpha(
                                  busColorOr(bus.color),
                                  0.15,
                                ),
                                color: busColorOr(bus.color),
                              }}
                            >
                              <BusIcon size={13} strokeWidth={2.4} />
                            </span>
                            {bus.alias}
                          </span>
                        </td>
                        <td className="py-3 px-5 font-mono tabular text-[13.5px] text-fg-1">
                          {bus.placa}
                        </td>
                        <td className="py-3 px-5 text-[13.5px] text-fg-2">
                          {bus.modelo || (
                            <span className="text-fg-4 italic">—</span>
                          )}
                        </td>
                        <td className="py-3 px-5">
                          <div className="flex items-center gap-1 justify-end">
                            <Tooltip label="Editar" side="top">
                              <button
                                onClick={() => onEdit(bus)}
                                aria-label="Editar"
                                className="pressable w-8 h-8 grid place-items-center rounded-md text-fg-3 hover:text-brand hover:bg-bg-deep transition-colors"
                              >
                                <Pencil size={13} strokeWidth={2.2} />
                              </button>
                            </Tooltip>
                            <Tooltip label="Eliminar" side="top">
                              <button
                                onClick={() => setBusToDelete(bus)}
                                disabled={deleteBus.isPending}
                                aria-label="Borrar"
                                className="pressable w-8 h-8 grid place-items-center rounded-md text-fg-3 hover:text-not-worked-strong hover:bg-not-worked-bg/40 disabled:opacity-40 transition-colors"
                              >
                                <Trash2 size={13} strokeWidth={2.2} />
                              </button>
                            </Tooltip>
                          </div>
                        </td>
                      </motion.tr>
                    ))}
                  </AnimatePresence>
                </tbody>
              </table>
            </motion.div>

            {/* Mobile: cards */}
            <div className="md:hidden flex flex-col gap-2.5">
              <AnimatePresence initial={true}>
                {buses.map((bus, i) => (
                  <BusCardMobile
                    key={bus.id}
                    bus={bus}
                    index={i}
                    onEdit={onEdit}
                    onDelete={setBusToDelete}
                    deletePending={deleteBus.isPending}
                  />
                ))}
              </AnimatePresence>
            </div>
          </>
        )}
      </div>

      {modalOpen && (
        <BusModal bus={editingBus} onClose={() => setModalOpen(false)} />
      )}

      {/* Diálogo de confirmación destructiva — reemplaza al window.confirm() */}
      {busToDelete && (
        <DeleteBusDialog
          bus={busToDelete}
          pending={deleteBus.isPending}
          onCancel={() => setBusToDelete(null)}
          onConfirm={() => deleteBus.mutate(busToDelete.id)}
        />
      )}
    </>
  );
}

/** Card de bus para mobile (en md+ se usa la tabla).
 *  Layout: orb icono brand a la izquierda, info en columna a la derecha
 *  (alias mono lowercase grande + placa mono + modelo si existe), acciones
 *  Editar/Eliminar como íconos a la derecha del todo. Mismo lenguaje
 *  visual que las cards del resto del rediseño (stripe ya viene del border). */
function BusCardMobile({
  bus,
  index,
  onEdit,
  onDelete,
  deletePending,
}: {
  bus: Bus;
  index: number;
  onEdit: (bus: Bus) => void;
  onDelete: (bus: Bus) => void;
  deletePending: boolean;
}) {
  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 4 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, x: 8 }}
      transition={{
        duration: 0.2,
        delay: Math.min(index * 0.03, 0.3),
        ease: [0.2, 0.8, 0.2, 1],
      }}
      className="bg-surface rounded-[18px] border border-line shadow-1 p-3.5 flex items-center gap-3"
    >
      <div
        className="w-12 h-12 flex-none rounded-md grid place-items-center"
        style={{
          backgroundColor: busColorAlpha(busColorOr(bus.color), 0.15),
          color: busColorOr(bus.color),
          border: `1px solid ${busColorAlpha(busColorOr(bus.color), 0.25)}`,
        }}
      >
        <BusIcon size={20} strokeWidth={2.2} />
      </div>
      <div className="min-w-0 flex-1">
        <div className="font-mono font-bold text-[16px] text-ink lowercase truncate">
          {bus.alias}
        </div>
        <div className="text-[12px] text-fg-3 mt-0.5 flex items-center gap-1.5 flex-wrap">
          <span className="font-mono tabular text-fg-2 font-semibold">
            {bus.placa}
          </span>
          {bus.modelo && (
            <>
              <span className="text-line-2">·</span>
              <span className="truncate">{bus.modelo}</span>
            </>
          )}
        </div>
      </div>
      <div className="flex items-center gap-1 flex-none">
        <Tooltip label="Editar" side="top">
          <button
            onClick={() => onEdit(bus)}
            aria-label="Editar"
            className="pressable w-9 h-9 grid place-items-center rounded-md text-fg-3 hover:text-brand hover:bg-bg-deep transition-colors"
          >
            <Pencil size={14} strokeWidth={2.2} />
          </button>
        </Tooltip>
        <Tooltip label="Eliminar" side="top">
          <button
            onClick={() => onDelete(bus)}
            disabled={deletePending}
            aria-label="Borrar"
            className="pressable w-9 h-9 grid place-items-center rounded-md text-fg-3 hover:text-not-worked-strong hover:bg-not-worked-bg/40 disabled:opacity-40 transition-colors"
          >
            <Trash2 size={14} strokeWidth={2.2} />
          </button>
        </Tooltip>
      </div>
    </motion.div>
  );
}

function EmptyState({ onAdd }: { onAdd: () => void }) {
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
              "radial-gradient(circle, rgb(20 82 94 / 0.18) 0%, transparent 70%)",
          }}
          aria-hidden
        />
        <div className="relative w-full h-full rounded-full bg-brand-50 border border-brand/15 grid place-items-center text-brand">
          <BusIcon size={28} strokeWidth={2.2} />
        </div>
      </div>
      <div>
        <div className="text-[18px] font-bold text-ink tracking-tightest">
          Todavía no tienes ningún bus
        </div>
        <div className="text-[13.5px] text-fg-3 mt-1.5 max-w-md leading-snug">
          Agrega tu primer bus para empezar a registrar días trabajados, tarifas
          y gastos. Vas a poder hablar con Sia usando su alias (ej: "k1r").
        </div>
      </div>
      <Button variant="primary" icon={<Plus size={16} />} onClick={onAdd}>
        Agregar el primero
      </Button>
    </motion.div>
  );
}
