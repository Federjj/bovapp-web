/** FacturacionPage: módulo "Facturación" (`/facturacion`).
 *
 * Por ahora reúne las PRELIMINARES de factura: la pre-factura que el cliente
 * aprueba antes de emitir la factura electrónica en SUNAT (la factura real no
 * se emite en BovApp). Más adelante, cuando la emisión pase a otro sistema,
 * aquí irán también las facturas emitidas. No confundir con "Facturas"
 * (`/invoices`), que son los comprobantes de gastos e ingresos leídos con OCR.
 *
 * Pestañas (en la URL, `?tab=`): "Preliminares" (historial, por defecto),
 * "Clientes" y "Mis datos de facturación". El formulario para generar una
 * preliminar vive en `/facturacion/nueva`.
 */
import { useRef, type KeyboardEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Plus } from "lucide-react";
import TopBar from "@/components/TopBar";
import { Button } from "@/components/ui";
import ClientesTab from "@/components/facturacion/ClientesTab";
import EmisorTab from "@/components/facturacion/EmisorTab";
import HistorialTab from "@/components/facturacion/HistorialTab";
import { Aviso } from "@/components/facturacion/shared";
import { api } from "@/lib/api";
import { textoFaltantes } from "@/lib/preliminares";

type Pestana = "preliminares" | "clientes" | "emisor";

const PESTANAS: { id: Pestana; etiqueta: string; corta: string }[] = [
  { id: "preliminares", etiqueta: "Preliminares", corta: "Preliminares" },
  { id: "clientes", etiqueta: "Clientes", corta: "Clientes" },
  { id: "emisor", etiqueta: "Mis datos de facturación", corta: "Mis datos" },
];

function esPestana(v: string | null): v is Pestana {
  return v === "preliminares" || v === "clientes" || v === "emisor";
}

export default function FacturacionPage() {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const pestana: Pestana = esPestana(params.get("tab")) ? (params.get("tab") as Pestana) : "preliminares";
  const nuevaTexto = params.get("nueva");
  const nuevaId = nuevaTexto && /^\d+$/.test(nuevaTexto) ? Number(nuevaTexto) : null;
  const refs = useRef<Array<HTMLButtonElement | null>>([]);

  const emisorQuery = useQuery({
    queryKey: ["preliminares", "emisor"],
    queryFn: api.getEmisorFacturacion,
  });
  const faltantes = emisorQuery.data?.faltantes ?? [];

  const irA = (p: Pestana) => {
    const siguiente = new URLSearchParams(params);
    if (p === "preliminares") siguiente.delete("tab");
    else siguiente.set("tab", p);
    siguiente.delete("nueva");
    setParams(siguiente, { replace: true });
  };

  const onTecla = (e: KeyboardEvent<HTMLButtonElement>, i: number) => {
    let j = -1;
    if (e.key === "ArrowRight") j = (i + 1) % PESTANAS.length;
    else if (e.key === "ArrowLeft") j = (i - 1 + PESTANAS.length) % PESTANAS.length;
    else if (e.key === "Home") j = 0;
    else if (e.key === "End") j = PESTANAS.length - 1;
    if (j < 0) return;
    e.preventDefault();
    irA(PESTANAS[j].id);
    refs.current[j]?.focus();
  };

  return (
    <>
      <TopBar
        eyebrow="Facturación"
        title="Preliminares de factura"
        action={
          <Button variant="primary" icon={<Plus size={16} />} onClick={() => navigate("/facturacion/nueva")}>
            Nueva preliminar
          </Button>
        }
      />

      <div className="flex-1 overflow-auto">
        <div className="px-4 sm:px-6 lg:px-7 pt-4 sm:pt-5 pb-28 max-w-[1200px] mx-auto flex flex-col gap-4 sm:gap-5">
          <div
            role="tablist"
            aria-label="Secciones de facturación"
            className="flex items-stretch gap-1 bg-surface border border-line rounded-[12px] p-1 self-start max-w-full"
          >
            {PESTANAS.map((p, i) => {
              const activa = p.id === pestana;
              return (
                <button
                  key={p.id}
                  ref={(el) => {
                    refs.current[i] = el;
                  }}
                  id={`tab-${p.id}`}
                  type="button"
                  role="tab"
                  aria-selected={activa}
                  // Solo se dibuja el panel activo: las demás no apuntan a nada.
                  aria-controls={activa ? `panel-${p.id}` : undefined}
                  tabIndex={activa ? 0 : -1}
                  onClick={() => irA(p.id)}
                  onKeyDown={(e) => onTecla(e, i)}
                  className={`pressable relative px-3 sm:px-4 h-9 rounded-[9px] text-[13px] font-semibold whitespace-nowrap transition-colors outline-none focus-visible:shadow-ring-focus ${
                    activa ? "bg-brand text-white shadow-1" : "text-fg-2 hover:text-fg-1 hover:bg-bg-deep"
                  }`}
                >
                  <span className="sm:hidden">{p.corta}</span>
                  <span className="hidden sm:inline">{p.etiqueta}</span>
                  {p.id === "emisor" && faltantes.length > 0 && (
                    <span
                      className={`absolute top-1.5 right-1.5 w-2 h-2 rounded-full ${activa ? "bg-white" : "bg-warn"}`}
                      aria-label="faltan datos"
                    />
                  )}
                </button>
              );
            })}
          </div>

          {pestana !== "emisor" && faltantes.length > 0 && (
            <Aviso
              tipo="aviso"
              accion={
                <Button variant="secondary" onClick={() => irA("emisor")} className="!h-9">
                  Completar mis datos
                </Button>
              }
            >
              Antes de generar tu primera preliminar, completa tus datos de facturación (faltan:{" "}
              {textoFaltantes(faltantes)}).
            </Aviso>
          )}

          <div role="tabpanel" id={`panel-${pestana}`} aria-labelledby={`tab-${pestana}`} className="min-w-0">
            {pestana === "preliminares" && (
              <HistorialTab
                nuevaId={nuevaId}
                onCerrarNueva={() => {
                  const siguiente = new URLSearchParams(params);
                  siguiente.delete("nueva");
                  setParams(siguiente, { replace: true });
                }}
              />
            )}
            {pestana === "clientes" && <ClientesTab />}
            {pestana === "emisor" && <EmisorTab />}
          </div>
        </div>
      </div>
    </>
  );
}
