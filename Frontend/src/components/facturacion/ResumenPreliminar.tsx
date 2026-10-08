/** Resumen en vivo de la preliminar (lo que devuelve el backend al calcular).
 *
 * Muestra el rango y las semanas del calendario, las unidades, el valor de
 * venta, el IGV, el importe total, la detracción, el neto pendiente, las
 * cuotas con su fecha, el total en letras y los avisos. No calcula nada: todo
 * viene de `/calcular` o de `/desde-calendario` con `solo_calculo`.
 */
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { CheckCircle2, Eye, FileCheck2, Loader2, WifiOff } from "lucide-react";
import type { CalculoPreliminarRespuesta } from "@/lib/types";
import {
  ETIQUETA_TIPO,
  fechaCorta,
  porcentajeTexto,
  soles,
  textoFaltantes,
  textoListaNumeros,
} from "@/lib/preliminares";
import { Button } from "@/components/ui";
import { Aviso, FilaMonto } from "./shared";

export default function ResumenPreliminar({
  datos,
  pendiente,
  calculando,
  sinConexion,
  alDia,
  error,
  faltantesEmisor,
  onVistaPrevia,
  onGenerar,
  generando,
  previsualizando,
  siguienteNumero,
  enlace,
}: {
  datos: CalculoPreliminarRespuesta | undefined;
  /** Qué falta en el formulario para poder calcular (null = nada). */
  pendiente: string | null;
  calculando: boolean;
  /** El cálculo espera a que vuelva la conexión (React Query lo pausó). */
  sinConexion: boolean;
  /** El resumen corresponde a lo que hay ahora en el formulario. */
  alDia: boolean;
  error: string | null;
  /** Datos del emisor que faltan (razón social, RUC, dirección). */
  faltantesEmisor: string[];
  onVistaPrevia: () => void;
  onGenerar: () => void;
  generando: boolean;
  previsualizando: boolean;
  siguienteNumero: string | null;
  /** Enlace de respaldo si el navegador bloqueó la pestaña nueva. */
  enlace: { href: string; texto: string } | null;
}) {
  const calc = datos?.calculo;
  const cal = datos?.calendario ?? null;
  const faltaCuenta = !!datos?.faltantes.includes("cuenta_detracciones");
  // Sin la cuenta, el aviso propio (con el enlace para agregarla) reemplaza
  // al del backend, que dice lo mismo.
  const avisos = [...(cal?.avisos ?? []), ...(calc?.avisos ?? [])].filter(
    (a) => !(faltaCuenta && /cuenta de detracciones/i.test(a)),
  );
  const mostrarDatos = !!calc && !pendiente && !error && !sinConexion && faltantesEmisor.length === 0;
  const listo = mostrarDatos && alDia && !faltaCuenta;
  const ocupado = generando || previsualizando;

  return (
    <section
      aria-labelledby="resumen-titulo"
      className="bg-surface rounded-[18px] border border-line shadow-1 p-4 sm:p-5 flex flex-col gap-4 min-w-0"
    >
      <div className="flex items-center justify-between gap-3">
        <h2 id="resumen-titulo" className="m-0 text-[16px] font-bold text-ink tracking-tight">
          Resumen
        </h2>
        <span role="status" aria-live="polite" className="text-[12px] font-semibold text-fg-3 inline-flex items-center gap-1.5">
          {sinConexion ? (
            <>
              <WifiOff size={13} aria-hidden /> Sin conexión
            </>
          ) : calculando ? (
            <>
              <Loader2 size={13} className="animate-spin" aria-hidden /> Calculando…
            </>
          ) : listo ? (
            <>
              <CheckCircle2 size={13} className="text-brand dark:text-brand-200" aria-hidden /> Al día
            </>
          ) : null}
        </span>
      </div>

      {faltantesEmisor.length > 0 ? (
        <Aviso
          tipo="aviso"
          accion={
            <Link to="/facturacion?tab=emisor" className="text-[13px] font-semibold text-brand dark:text-brand-200 hover:underline whitespace-nowrap">
              Completar mis datos
            </Link>
          }
        >
          Faltan tus datos de facturación: {textoFaltantes(faltantesEmisor)}.
        </Aviso>
      ) : pendiente ? (
        <p className="m-0 text-[13px] text-fg-3 leading-snug">{pendiente}</p>
      ) : sinConexion ? (
        <Aviso tipo="aviso">Sin conexión: el resumen se actualizará cuando vuelva la conexión.</Aviso>
      ) : error ? (
        <Aviso tipo="error">{error}</Aviso>
      ) : !calc ? (
        <p className="m-0 text-[13px] text-fg-3 inline-flex items-center gap-2">
          <Loader2 size={14} className="animate-spin" aria-hidden /> Calculando el resumen…
        </p>
      ) : null}

      {mostrarDatos && calc && (
        <motion.div
          initial={false}
          animate={{ opacity: alDia ? 1 : 0.55 }}
          transition={{ duration: 0.15 }}
          className="flex flex-col gap-4"
        >
          {cal && (
            <div className="rounded-[12px] border border-line bg-surface-2 p-3 flex flex-col gap-2 text-[12.5px]">
              <div className="font-semibold text-fg-1">
                {ETIQUETA_TIPO[cal.tipo]}
                {cal.semanas && cal.semanas.length > 0 && (
                  <>
                    {" "}
                    · {cal.semanas.length === 1 ? "semana" : "semanas"} {textoListaNumeros(cal.semanas)}
                  </>
                )}
              </div>
              <div className="text-fg-2">
                Del <span className="font-mono tabular">{fechaCorta(cal.desde)}</span> al{" "}
                <span className="font-mono tabular">{fechaCorta(cal.hasta)}</span>
              </div>
              {cal.detalle_por_bus.length > 0 && (
                <ul className="m-0 p-0 list-none flex flex-col gap-1 border-t border-line pt-2">
                  {cal.detalle_por_bus.map((d) => (
                    <li key={d.bus_id} className="flex items-baseline justify-between gap-2 min-w-0">
                      <span className="min-w-0 truncate">
                        <span className="font-mono font-bold lowercase text-fg-1">{d.alias}</span>{" "}
                        <span className="font-mono text-fg-3">{d.placa}</span>
                        <span className="text-fg-3">
                          {" "}
                          · {d.dias_trabajados ?? d.ingresos_extra ?? 0}{" "}
                          {cal.tipo === "principales"
                            ? (d.dias_trabajados ?? 0) === 1 ? "día" : "días"
                            : (d.ingresos_extra ?? 0) === 1 ? "ingreso" : "ingresos"}
                        </span>
                      </span>
                      <span className="font-mono tabular text-fg-1 whitespace-nowrap">{soles(d.monto)}</span>
                    </li>
                  ))}
                </ul>
              )}
              {cal.monto !== cal.monto_calendario && (
                <div className="text-fg-3">
                  Del calendario: <span className="font-mono tabular">{soles(cal.monto_calendario)}</span> · se usa el monto
                  corregido.
                </div>
              )}
            </div>
          )}

          <dl className="m-0 flex flex-col gap-2">
            <FilaMonto etiqueta="Valor de venta" valor={soles(calc.valor_venta)} />
            <FilaMonto etiqueta={`IGV (${porcentajeTexto(calc.igv_porcentaje)})`} valor={soles(calc.igv)} />
            <div className="border-t border-line pt-2.5 mt-0.5 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
              <dt className="text-[13.5px] font-bold text-fg-1 whitespace-nowrap">Importe total</dt>
              <dd className="m-0 font-mono tabular font-bold text-[22px] sm:text-[26px] leading-none tracking-tight text-ink whitespace-nowrap">
                {soles(calc.importe_total)}
              </dd>
            </div>
            {calc.detraccion ? (
              <FilaMonto
                etiqueta={`Detracción (${porcentajeTexto(calc.detraccion.porcentaje)})`}
                valor={soles(calc.detraccion.monto)}
              />
            ) : (
              <FilaMonto etiqueta="Detracción" valor="No aplica" sutil />
            )}
            <FilaMonto etiqueta="Neto pendiente de pago" valor={soles(calc.monto_neto_pendiente)} fuerte />
          </dl>

          <div className="flex flex-col gap-1.5">
            <div className="text-[10.5px] font-bold text-fg-3 uppercase tracking-[0.07em]">Pago</div>
            {calc.forma_pago === "contado" ? (
              <div className="text-[13px] text-fg-1">Al contado</div>
            ) : (
              <ul className="m-0 p-0 list-none flex flex-col gap-1">
                {calc.cuotas.map((c) => (
                  <li key={c.numero} className="flex items-baseline justify-between gap-2 text-[13px]">
                    <span className="text-fg-2">
                      Cuota {c.numero} · vence el <span className="font-mono tabular text-fg-1">{fechaCorta(c.fecha_vencimiento)}</span>
                    </span>
                    <span className="font-mono tabular text-fg-1 whitespace-nowrap">{soles(c.monto)}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <p className="m-0 text-[11.5px] text-fg-3 leading-snug break-words">
            <span className="font-semibold">Son:</span> {calc.total_en_letras}
          </p>

          {avisos.length > 0 && (
            <div className="flex flex-col gap-2">
              {avisos.map((a, i) => (
                <Aviso key={i} tipo="aviso">
                  {a}
                </Aviso>
              ))}
            </div>
          )}

          {faltaCuenta && (
            <Aviso
              tipo="aviso"
              accion={
                <Link to="/facturacion?tab=emisor" className="text-[13px] font-semibold text-brand dark:text-brand-200 hover:underline whitespace-nowrap">
                  Agregar la cuenta
                </Link>
              }
            >
              Esta preliminar lleva detracción y falta tu cuenta de detracciones del Banco de la Nación.
            </Aviso>
          )}
        </motion.div>
      )}

      <Acciones>
        <Button
          variant="secondary"
          icon={previsualizando ? <Loader2 size={16} className="animate-spin" /> : <Eye size={16} />}
          onClick={onVistaPrevia}
          disabled={!listo || ocupado}
          className="w-full order-2 sm:order-1 lg:order-2"
        >
          {previsualizando ? "Abriendo…" : "Vista previa"}
        </Button>
        <Button
          variant="primary"
          icon={generando ? <Loader2 size={16} className="animate-spin" /> : <FileCheck2 size={16} />}
          onClick={onGenerar}
          disabled={!listo || ocupado}
          className="w-full order-1 sm:order-2 lg:order-1"
        >
          {generando ? "Generando…" : "Generar preliminar"}
        </Button>
      </Acciones>
      <p className="m-0 -mt-2 text-[12px] text-fg-3 leading-snug">
        La vista previa no gasta número.
        {siguienteNumero ? ` Generar asigna la ${siguienteNumero}.` : " Generar asigna el siguiente número."}
      </p>
      {enlace && (
        <Aviso tipo="info">
          Tu navegador no dejó abrir otra pestaña.{" "}
          <a href={enlace.href} target="_blank" rel="noreferrer" className="font-semibold text-brand dark:text-brand-200 underline">
            {enlace.texto}
          </a>
        </Aviso>
      )}
    </section>
  );
}

function Acciones({ children }: { children: ReactNode }) {
  // En una columna (celular y panel lateral), "Generar" (la acción principal)
  // queda arriba; en dos columnas, a la derecha.
  return <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-1 gap-2">{children}</div>;
}
