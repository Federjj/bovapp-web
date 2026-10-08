/** Pestaña "Clientes": los clientes a los que se les factura, con su plazo
 *  de crédito y su detracción por defecto. Alta, edición y borrado. */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Building, Loader2, Pencil, Plus, Trash2, X } from "lucide-react";
import { api } from "@/lib/api";
import type { ClienteFacturacion } from "@/lib/types";
import { ETIQUETA_DETRACCION, leerErrorApi, textoPlazo } from "@/lib/preliminares";
import { Button, IconButton, ModalShell } from "@/components/ui";
import ClienteModal from "./ClienteModal";
import { Aviso } from "./shared";

export default function ClientesTab() {
  const queryClient = useQueryClient();
  const [editando, setEditando] = useState<ClienteFacturacion | "nuevo" | null>(null);
  const [borrando, setBorrando] = useState<ClienteFacturacion | null>(null);

  const clientesQuery = useQuery({
    queryKey: ["preliminares", "clientes"],
    queryFn: api.listClientesFacturacion,
  });
  const clientes = clientesQuery.data ?? [];

  const borrar = useMutation({
    mutationFn: (id: number) => api.deleteClienteFacturacion(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["preliminares", "clientes"] });
      // El resumen de "Nueva preliminar" usa los datos del cliente.
      queryClient.invalidateQueries({ queryKey: ["preliminares", "calculo"] });
      setBorrando(null);
    },
  });
  // El error de un intento anterior no debe aparecer en el diálogo de otro cliente.
  const abrirBorrar = (c: ClienteFacturacion) => {
    borrar.reset();
    setBorrando(c);
  };
  const cerrarBorrar = () => {
    if (borrar.isPending) return;
    borrar.reset();
    setBorrando(null);
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <p className="m-0 text-[13.5px] text-fg-2 leading-snug max-w-[620px]">
          Cada cliente guarda su plazo de crédito y su detracción; la preliminar los usa salvo que
          elijas otra cosa al generarla.
        </p>
        <Button variant="secondary" icon={<Plus size={16} />} onClick={() => setEditando("nuevo")} className="self-start sm:self-auto">
          Nuevo cliente
        </Button>
      </div>

      {clientesQuery.error && (
        <Aviso tipo="error">No se pudieron cargar los clientes: {leerErrorApi(clientesQuery.error).mensaje}</Aviso>
      )}

      {clientesQuery.isLoading ? (
        <div className="bg-surface rounded-[18px] border border-line p-8 text-center text-fg-3">
          <Loader2 size={18} className="animate-spin inline mr-2" aria-hidden />
          Cargando clientes…
        </div>
      ) : clientes.length === 0 && !clientesQuery.error ? (
        <div className="bg-surface rounded-[18px] border border-line shadow-1 p-8 sm:p-10 flex flex-col items-center gap-3 text-center">
          <div className="w-14 h-14 rounded-full bg-info-bg border border-[rgba(20,82,94,0.18)] grid place-items-center text-brand dark:text-brand-100">
            <Building size={24} strokeWidth={2.2} aria-hidden />
          </div>
          <div className="text-[17px] font-bold text-ink tracking-tightest">Todavía no tienes clientes</div>
          <p className="m-0 text-[13.5px] text-fg-3 max-w-md leading-snug">
            Agrega a la empresa a la que le facturas el transporte: su RUC, razón social y dirección.
          </p>
          <Button variant="primary" icon={<Plus size={16} />} onClick={() => setEditando("nuevo")}>
            Agregar cliente
          </Button>
        </div>
      ) : (
        <ul className="m-0 p-0 list-none grid grid-cols-1 lg:grid-cols-2 gap-3">
          {clientes.map((c) => (
            <li
              key={c.id}
              className="bg-surface rounded-[18px] border border-line shadow-1 p-4 flex flex-col gap-3 min-w-0"
            >
              <div className="flex items-start justify-between gap-3 min-w-0">
                <div className="min-w-0">
                  <div className="text-[15px] font-bold text-ink leading-snug break-words">{c.razon_social}</div>
                  <div className="text-[12.5px] text-fg-3 font-mono tabular mt-0.5">RUC {c.ruc}</div>
                </div>
                <div className="flex items-center gap-1 shrink-0">
                  <IconButton
                    icon={<Pencil size={15} />}
                    onClick={() => setEditando(c)}
                    ariaLabel={`Editar ${c.razon_social}`}
                    className="!w-9 !h-9"
                  />
                  <IconButton
                    icon={<Trash2 size={15} />}
                    onClick={() => abrirBorrar(c)}
                    ariaLabel={`Borrar ${c.razon_social}`}
                    className="!w-9 !h-9 hover:!text-not-worked-strong"
                  />
                </div>
              </div>
              <p className="m-0 text-[13px] text-fg-2 leading-snug break-words">{c.direccion}</p>
              <dl className="m-0 grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-2 text-[12.5px]">
                <div className="min-w-0">
                  <dt className="text-[10.5px] font-bold text-fg-3 uppercase tracking-[0.07em]">Plazo</dt>
                  <dd className="m-0 text-fg-1 mt-0.5">
                    {textoPlazo(c.dias_credito)}
                    {c.dias_credito_internos ? (
                      <span className="text-fg-3"> · internos: {textoPlazo(c.dias_credito_internos).toLowerCase()}</span>
                    ) : null}
                  </dd>
                </div>
                <div className="min-w-0">
                  <dt className="text-[10.5px] font-bold text-fg-3 uppercase tracking-[0.07em]">Detracción</dt>
                  <dd className="m-0 text-fg-1 mt-0.5">{ETIQUETA_DETRACCION[c.detraccion] ?? c.detraccion}</dd>
                </div>
              </dl>
            </li>
          ))}
        </ul>
      )}

      {editando && (
        <ClienteModal
          open
          cliente={editando === "nuevo" ? null : editando}
          onClose={() => setEditando(null)}
        />
      )}

      {borrando && (
        <ModalShell open onClose={cerrarBorrar} zIndex={60}>
          <div
            aria-labelledby="borrar-cliente-titulo"
            aria-describedby="borrar-cliente-texto"
            className="relative w-[440px] max-w-full bg-surface rounded-[18px] border border-line shadow-3 p-5 sm:p-6"
          >
            <div className="flex items-start justify-between gap-3 mb-3">
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-md bg-not-worked-bg grid place-items-center shrink-0">
                  <AlertTriangle size={16} className="text-not-worked-strong" strokeWidth={2.4} aria-hidden />
                </div>
                <h2 id="borrar-cliente-titulo" className="m-0 text-[18px] font-bold text-ink tracking-tightest">
                  Borrar cliente
                </h2>
              </div>
              <IconButton icon={<X size={16} />} onClick={cerrarBorrar} ariaLabel="Cerrar" className="!w-8 !h-8" />
            </div>
            <p id="borrar-cliente-texto" className="m-0 text-[13.5px] text-fg-2 leading-relaxed mb-5">
              Vas a borrar a <strong className="text-fg-1">{borrando.razon_social}</strong>. Las preliminares
              que ya generaste conservan sus datos.
            </p>
            {borrar.error && <Aviso tipo="error" className="mb-4">{leerErrorApi(borrar.error).mensaje}</Aviso>}
            <div className="flex flex-col-reverse sm:flex-row gap-2">
              <Button variant="secondary" className="flex-1" onClick={cerrarBorrar} disabled={borrar.isPending}>
                Cancelar
              </Button>
              <Button
                variant="primary"
                className="flex-1 !bg-not-worked-strong hover:!opacity-90"
                onClick={() => borrar.mutate(borrando.id)}
                disabled={borrar.isPending}
                icon={borrar.isPending ? <Loader2 size={16} className="animate-spin" /> : <Trash2 size={16} />}
              >
                Borrar
              </Button>
            </div>
          </div>
        </ModalShell>
      )}
    </div>
  );
}
