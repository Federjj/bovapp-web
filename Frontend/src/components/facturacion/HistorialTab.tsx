/** Pestaña "Preliminares": el historial, de la más reciente a la más antigua.
 *
 * Cada fila: número interno (P-0001), fecha de emisión, cliente, resumen
 * (tipo y semanas, o el inicio de la descripción) e importe total. Acciones:
 * abrir el PDF en otra pestaña, descargarlo y "Usar como base" (abre el
 * formulario precargado para generar una nueva corregida).
 */
import { useEffect, useRef } from "react";
import { useInfiniteQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { CopyPlus, Download, ExternalLink, FileText, Loader2, Plus, ScrollText } from "lucide-react";
import { api } from "@/lib/api";
import type { PreliminarResumen } from "@/lib/types";
import {
  ETIQUETA_FORMATO,
  ETIQUETA_ORIGEN,
  fechaCorta,
  leerErrorApi,
  resumenPreliminar,
  soles,
} from "@/lib/preliminares";
import { Button } from "@/components/ui";
import { Aviso, ENLACE_BOTON_CLS } from "./shared";

const POR_PAGINA = 50;

export default function HistorialTab({
  nuevaId,
  onCerrarNueva,
}: {
  /** Preliminar recién generada (se resalta arriba). */
  nuevaId: number | null;
  onCerrarNueva: () => void;
}) {
  const navigate = useNavigate();
  const resaltada = useRef<HTMLLIElement | null>(null);

  const lista = useInfiniteQuery({
    queryKey: ["preliminares", "lista"],
    queryFn: ({ pageParam }) => api.listPreliminares(POR_PAGINA, pageParam),
    initialPageParam: 0,
    getNextPageParam: (ultima, todas) =>
      ultima.length === POR_PAGINA ? todas.reduce((n, p) => n + p.length, 0) : undefined,
  });
  const preliminares: PreliminarResumen[] = lista.data?.pages.flat() ?? [];
  const nueva = nuevaId !== null ? preliminares.find((p) => p.id === nuevaId) ?? null : null;

  useEffect(() => {
    if (nueva) resaltada.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [nueva]);

  if (lista.isLoading) {
    return (
      <div className="bg-surface rounded-[18px] border border-line p-8 text-center text-fg-3">
        <Loader2 size={18} className="animate-spin inline mr-2" aria-hidden />
        Cargando preliminares…
      </div>
    );
  }
  if (lista.error) {
    return <Aviso tipo="error">No se pudo cargar el historial: {leerErrorApi(lista.error).mensaje}</Aviso>;
  }
  if (preliminares.length === 0) {
    return (
      <div className="bg-surface rounded-[18px] border border-line shadow-1 p-8 sm:p-12 flex flex-col items-center gap-4 text-center">
        <div className="w-16 h-16 rounded-full bg-info-bg border border-[rgba(20,82,94,0.18)] grid place-items-center text-brand dark:text-brand-100">
          <ScrollText size={28} strokeWidth={2.2} aria-hidden />
        </div>
        <div>
          <div className="text-[18px] font-bold text-ink tracking-tightest">Aún no has generado preliminares</div>
          <p className="m-0 text-[13.5px] text-fg-3 mt-1.5 max-w-md leading-snug">
            Arma la preliminar desde el calendario (las semanas que trabajaron tus buses) o escribe los
            ítems a mano. Antes de generarla ves el resumen y una vista previa del PDF.
          </p>
        </div>
        <Button variant="primary" icon={<Plus size={16} />} onClick={() => navigate("/facturacion/nueva")}>
          Nueva preliminar
        </Button>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      {nueva && (
        <Aviso
          tipo="info"
          accion={
            <div className="flex items-center gap-2">
              <a href={api.preliminarPdfUrl(nueva.id, true)} target="_blank" rel="noreferrer" className={`${ENLACE_BOTON_CLS} !h-9`}>
                <ExternalLink size={15} aria-hidden /> Abrir PDF
              </a>
              <button type="button" onClick={onCerrarNueva} className="text-[12.5px] font-semibold text-fg-2 hover:underline px-1">
                Cerrar
              </button>
            </div>
          }
        >
          Listo: generaste la <strong className="font-mono">{nueva.numero_texto}</strong> para{" "}
          {nueva.cliente_razon_social}
          {/* "S.A.C." ya termina en punto: no se agrega otro. */}
          {nueva.cliente_razon_social.trim().endsWith(".") ? "" : "."}
        </Aviso>
      )}

      <ul className="m-0 p-0 list-none flex flex-col gap-2.5" aria-label="Preliminares generadas">
        {preliminares.map((p) => {
          const esNueva = p.id === nuevaId;
          return (
            <li
              key={p.id}
              ref={esNueva ? resaltada : undefined}
              className={`bg-surface rounded-[18px] border shadow-1 p-4 flex flex-col md:flex-row md:items-center gap-3 md:gap-5 min-w-0 transition-colors ${
                esNueva ? "border-brand shadow-ring-focus" : "border-line"
              }`}
            >
              <div className="flex items-start gap-3 min-w-0 flex-1">
                <div className="w-10 h-10 rounded-md bg-bg-deep border border-line-2 grid place-items-center text-fg-3 shrink-0">
                  <FileText size={18} strokeWidth={2.1} aria-hidden />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-x-2 gap-y-1 flex-wrap">
                    <span className="font-mono tabular font-bold text-[14px] text-ink">{p.numero_texto}</span>
                    <span className="text-[12.5px] text-fg-3 font-mono tabular">{fechaCorta(p.fecha_emision)}</span>
                    <span className="text-[11px] font-semibold px-1.5 py-0.5 rounded bg-bg-deep text-fg-2 border border-line">
                      {ETIQUETA_ORIGEN[p.origen] ?? p.origen}
                    </span>
                    {p.formato === "factura_sunat" && (
                      <span className="text-[11px] font-semibold px-1.5 py-0.5 rounded bg-bg-deep text-fg-2 border border-line">
                        {ETIQUETA_FORMATO.factura_sunat}
                      </span>
                    )}
                  </div>
                  <div className="text-[14px] font-semibold text-fg-1 mt-1 break-words">{p.cliente_razon_social}</div>
                  <div className="text-[13px] text-fg-3 mt-0.5 break-words" title={p.descripcion}>
                    {resumenPreliminar(p.descripcion)}
                  </div>
                </div>
              </div>

              <div className="flex md:flex-col items-baseline md:items-end justify-between gap-x-3 shrink-0 md:min-w-[150px] pl-[52px] md:pl-0">
                <span className="text-[10.5px] font-bold text-fg-3 uppercase tracking-[0.07em] whitespace-nowrap">Importe total</span>
                <span className="font-mono tabular font-bold text-[16px] text-ink whitespace-nowrap">{soles(p.importe_total)}</span>
              </div>

              <div className="flex items-center gap-2 flex-wrap pl-[52px] md:pl-0 shrink-0">
                <a
                  href={api.preliminarPdfUrl(p.id, true)}
                  target="_blank"
                  rel="noreferrer"
                  className={`${ENLACE_BOTON_CLS} !h-9 !px-3`}
                  aria-label={`Abrir el PDF de la ${p.numero_texto} en otra pestaña`}
                >
                  <ExternalLink size={15} aria-hidden /> Abrir
                </a>
                <a
                  href={api.preliminarPdfUrl(p.id)}
                  download
                  className={`${ENLACE_BOTON_CLS} !h-9 !px-3`}
                  aria-label={`Descargar el PDF de la ${p.numero_texto}`}
                >
                  <Download size={15} aria-hidden /> Descargar
                </a>
                <button
                  type="button"
                  onClick={() => navigate(`/facturacion/nueva?base=${p.id}`)}
                  className={`${ENLACE_BOTON_CLS} !h-9 !px-3`}
                  aria-label={`Usar como base la ${p.numero_texto}`}
                >
                  <CopyPlus size={15} aria-hidden /> Usar como base
                </button>
              </div>
            </li>
          );
        })}
      </ul>

      {lista.hasNextPage && (
        <div className="flex justify-center">
          <Button
            variant="secondary"
            onClick={() => lista.fetchNextPage()}
            disabled={lista.isFetchingNextPage}
            icon={lista.isFetchingNextPage ? <Loader2 size={16} className="animate-spin" /> : undefined}
          >
            {lista.isFetchingNextPage ? "Cargando…" : "Ver más"}
          </Button>
        </div>
      )}
    </div>
  );
}
