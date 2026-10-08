/** NuevaPreliminarPage: formulario para generar una preliminar de factura
 *  (`/facturacion/nueva`, y `?base=<id>` para "Usar como base").
 *
 * Tres pasos (cliente, qué se cobra, condiciones) y un resumen en vivo: con
 * cada cambio (con una pausa de medio segundo) se pide el cálculo al backend
 * (`/calcular` o `/desde-calendario` con `solo_calculo`), que no guarda nada
 * ni usa número. La web NUNCA calcula montos.
 *
 * "Vista previa" abre el PDF sin gastar número; "Generar preliminar" lo
 * consume, abre el PDF y vuelve al historial con la nueva arriba. El
 * borrador se guarda en la sesión del navegador para no perderlo si el
 * usuario sale a completar sus datos.
 */
import { useCallback, useEffect, useId, useMemo, useState, type FocusEvent } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeft, CalendarDays, Loader2, PenLine, Plus, RotateCcw } from "lucide-react";
import TopBar from "@/components/TopBar";
import { Button } from "@/components/ui";
import ClienteModal from "@/components/facturacion/ClienteModal";
import FormCalendario from "@/components/facturacion/FormCalendario";
import FormItems from "@/components/facturacion/FormItems";
import ResumenPreliminar from "@/components/facturacion/ResumenPreliminar";
import { Aviso, Campo, LABEL_CLS, Seccion, Segmentado, ayudaId, inputCls } from "@/components/facturacion/shared";
import { api } from "@/lib/api";
import type {
  CalculoPreliminarRespuesta,
  ClienteFacturacion,
  ClienteFacturacionCreate,
  FormaPago,
  FormatoPreliminar,
  IngresoIncluido,
} from "@/lib/types";
import {
  type FormPreliminar,
  type ModoVencimiento,
  type OrigenForm,
  type Solicitud,
  ETIQUETA_DETRACCION,
  FRASE_DETRACCION,
  armarSolicitud,
  erroresVisibles,
  fechaCorta,
  formularioDesdePreliminar,
  formularioInicial,
  hoyIso,
  leerErrorApi,
  soles,
  textoFaltantes,
  textoPlazo,
} from "@/lib/preliminares";
import { useDebounced } from "@/lib/useDebounced";

const CLAVE_BORRADOR = "bov_preliminar_borrador";

/** Qué falta para poder calcular, en una frase. `visibles`: los errores que
 *  ya se ven junto a su campo (los de un campo vacío esperan a que se toque). */
function textoPendiente(errores: Record<string, string>, visibles: Record<string, string>): string {
  if (errores.cliente) return "Elige el cliente para ver el resumen.";
  if (errores.semanas) return errores.semanas;
  if (errores.desde || errores.hasta) return "Elige el rango de fechas para ver el resumen.";
  if (errores.buses) return "Elige al menos un bus para ver el resumen.";
  if (Object.keys(visibles).length > 0) return "Revisa los campos marcados para ver el resumen.";
  if (Object.keys(errores).some((k) => k.startsWith("items."))) {
    return "Escribe la descripción y el valor unitario sin IGV de cada ítem para ver el resumen.";
  }
  if (errores.diasCredito) return "Escribe los días de crédito para ver el resumen.";
  if (errores.fechaVencimiento) return "Elige la fecha de vencimiento para ver el resumen.";
  return "Completa los datos que faltan para ver el resumen.";
}

type Ingresos = Record<number, IngresoIncluido>;

/** Borrador guardado en la sesión del navegador. `reciente`: se guardó hace
 *  un instante (la animación de la ruta monta la página dos veces al entrar;
 *  ese no es un borrador "recuperado" que haya que anunciar). `ingresos`: los
 *  ingresos extra excluidos (el cálculo ya no los devuelve; sin sus datos no
 *  se podrían mostrar ni volver a marcar). */
function leerBorrador(): { form: FormPreliminar; reciente: boolean; ingresos: Ingresos } | null {
  try {
    const crudo = window.sessionStorage.getItem(CLAVE_BORRADOR);
    if (!crudo) return null;
    const { form, t, ingresos } = JSON.parse(crudo) as { form: FormPreliminar; t: number; ingresos?: Ingresos };
    if (!form || !Array.isArray(form.items) || !Array.isArray(form.semanas)) return null;
    return {
      form,
      reciente: Date.now() - (t ?? 0) < 3000,
      ingresos: ingresos && typeof ingresos === "object" ? ingresos : {},
    };
  } catch {
    return null;
  }
}

function guardarBorrador(form: FormPreliminar | null, conocidos: Ingresos = {}): void {
  try {
    if (form) {
      const ingresos: Ingresos = {};
      for (const idIngreso of form.excluirIngresos) if (conocidos[idIngreso]) ingresos[idIngreso] = conocidos[idIngreso];
      window.sessionStorage.setItem(CLAVE_BORRADOR, JSON.stringify({ form, t: Date.now(), ingresos }));
    } else {
      window.sessionStorage.removeItem(CLAVE_BORRADOR);
    }
  } catch {
    /* sin almacenamiento: el borrador simplemente no se guarda */
  }
}

/** Lleva al resumen (en celular queda debajo del formulario). */
function irAlResumen(): void {
  document.getElementById("resumen-titulo")?.scrollIntoView({ behavior: "smooth", block: "start" });
}

/** Abre una pestaña vacía en el mismo clic (para que el navegador no la bloquee). */
function abrirPestana(texto: string): Window | null {
  const w = window.open("", "_blank");
  if (w) {
    try {
      w.document.title = "BovApp";
      w.document.body.style.cssText = "font-family:system-ui,sans-serif;color:#4B5961;padding:32px";
      w.document.body.textContent = texto;
    } catch {
      /* si no se puede escribir en ella, igual se usa */
    }
  }
  return w;
}

export default function NuevaPreliminarPage() {
  const id = useId();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [params] = useSearchParams();
  const baseTexto = params.get("base");
  const baseId = baseTexto && /^\d+$/.test(baseTexto) ? Number(baseTexto) : null;
  const hoy = useMemo(() => hoyIso(), []);

  const [borrador] = useState(() => (baseId === null ? leerBorrador() : null));
  const borradorRecuperado = !!borrador && !borrador.reciente;
  const [form, setForm] = useState<FormPreliminar>(() => borrador?.form ?? formularioInicial(hoy));
  const [baseAplicada, setBaseAplicada] = useState(baseId === null);
  const [avisosBase, setAvisosBase] = useState<string[]>([]);
  const [clienteFaltante, setClienteFaltante] = useState<ClienteFacturacionCreate | null>(null);
  const [modalCliente, setModalCliente] = useState<{ inicial: ClienteFacturacionCreate | null } | null>(null);
  const [ingresosConocidos, setIngresosConocidos] = useState<Ingresos>(() => borrador?.ingresos ?? {});
  const [enlace, setEnlace] = useState<{ href: string; texto: string } | null>(null);
  const [errorAccion, setErrorAccion] = useState<string | null>(null);
  const [tocado, setTocado] = useState(false);
  /** Campos por los que el usuario ya pasó (`data-campo` del control). */
  const [tocados, setTocados] = useState<ReadonlySet<string>>(() => new Set());

  const marcarTocado = useCallback((e: FocusEvent<HTMLElement>) => {
    const campo = (e.target as HTMLElement).dataset?.campo;
    if (campo) setTocados((t) => (t.has(campo) ? t : new Set(t).add(campo)));
  }, []);

  const cambiar = useCallback((parche: Partial<FormPreliminar>) => {
    setForm((f) => ({ ...f, ...parche }));
    setTocado(true);
    setEnlace(null);
    setErrorAccion(null);
  }, []);

  // ─── datos ───
  const emisorQuery = useQuery({ queryKey: ["preliminares", "emisor"], queryFn: api.getEmisorFacturacion });
  const clientesQuery = useQuery({ queryKey: ["preliminares", "clientes"], queryFn: api.listClientesFacturacion });
  const busesQuery = useQuery({ queryKey: ["buses"], queryFn: api.listBuses });
  const ultimaQuery = useQuery({ queryKey: ["preliminares", "ultima"], queryFn: () => api.listPreliminares(1, 0) });
  const baseQuery = useQuery({
    queryKey: ["preliminares", "detalle", baseId],
    queryFn: () => api.getPreliminar(baseId as number),
    enabled: baseId !== null,
    // Una que no existe (404) no aparece por reintentar; la red, sí.
    retry: (fallos, e) => {
      const estado = leerErrorApi(e).estado;
      return fallos < 2 && (estado === null || estado >= 500);
    },
  });
  const clientes = clientesQuery.data ?? [];
  const buses = busesQuery.data ?? [];
  const faltantesEmisor = emisorQuery.data?.faltantes ?? [];
  const cliente: ClienteFacturacion | null = clientes.find((c) => c.id === form.clienteId) ?? null;

  // "Usar como base": precarga el formulario una sola vez.
  useEffect(() => {
    if (baseAplicada || !baseQuery.data || !clientesQuery.data || !busesQuery.data) return;
    const r = formularioDesdePreliminar(baseQuery.data, { hoy, buses: busesQuery.data, clientes: clientesQuery.data });
    setForm(r.form);
    setAvisosBase(r.avisos);
    setClienteFaltante(r.clienteFaltante);
    setBaseAplicada(true);
  }, [baseAplicada, baseQuery.data, clientesQuery.data, busesQuery.data, hoy]);

  // Si la base no se pudo cargar, se sigue con el formulario vacío.
  useEffect(() => {
    if (!baseAplicada && baseQuery.isError) setBaseAplicada(true);
  }, [baseAplicada, baseQuery.isError]);

  // Si el cliente elegido ya no existe (se borró), se quita.
  useEffect(() => {
    if (clientesQuery.data && form.clienteId !== null && !clientesQuery.data.some((c) => c.id === form.clienteId)) {
      setForm((f) => ({ ...f, clienteId: null }));
    }
  }, [clientesQuery.data, form.clienteId]);

  // El borrador se guarda solo cuando el usuario cambió algo: al entrar, la
  // animación de la ruta monta la página dos veces y no hay nada que recuperar.
  useEffect(() => {
    if (baseAplicada && tocado) guardarBorrador(form, ingresosConocidos);
  }, [form, baseAplicada, tocado, ingresosConocidos]);

  // ─── cálculo en vivo ───
  const armado = useMemo(
    () => armarSolicitud(form, { buses, ingresosConocidos }),
    [form, buses, ingresosConocidos],
  );
  const errores = armado.ok ? {} : armado.errores;
  const visibles = useMemo(() => erroresVisibles(errores, form, tocados), [errores, form, tocados]);
  const clave = armado.ok ? JSON.stringify(armado.solicitud) : null;
  const claveDebounced = useDebounced(clave, 450);
  const emisorCompleto = !!emisorQuery.data && faltantesEmisor.length === 0;

  const calculo = useQuery({
    queryKey: ["preliminares", "calculo", claveDebounced],
    queryFn: () => {
      const s = JSON.parse(claveDebounced as string) as Solicitud;
      return s.tipo === "calendario" ? api.calcularDesdeCalendario(s.payload) : api.calcularPreliminar(s.payload);
    },
    enabled: claveDebounced !== null && emisorCompleto && baseAplicada,
    placeholderData: keepPreviousData,
    retry: false,
    staleTime: 10_000,
  });

  const datos: CalculoPreliminarRespuesta | undefined = calculo.isError ? undefined : calculo.data;
  const alDia =
    clave !== null && clave === claveDebounced && calculo.isSuccess && !calculo.isFetching && !calculo.isPlaceholderData;
  const errorCalculo = calculo.isError && !calculo.isFetching && clave === claveDebounced ? leerErrorApi(calculo.error) : null;
  // Sin red, React Query pausa el cálculo hasta que vuelva la conexión.
  const sinConexion = calculo.fetchStatus === "paused";

  // Recuerda los ingresos vistos para poder mostrar (desmarcados) los excluidos.
  useEffect(() => {
    const incluidos = datos?.calendario?.ingresos_incluidos;
    if (!incluidos || incluidos.length === 0) return;
    setIngresosConocidos((prev) => {
      if (incluidos.every((i) => prev[i.id])) return prev;
      const sig = { ...prev };
      for (const i of incluidos) sig[i.id] = i;
      return sig;
    });
  }, [datos]);

  const datosCalendario = datos?.calendario ? datos : undefined;
  const datosManual = datos && !datos.calendario ? datos : undefined;

  // ─── acciones ───
  const solicitudActual = (): Solicitud | null => (armado.ok ? armado.solicitud : null);

  const vistaPrevia = useMutation({
    mutationFn: ({ s }: { s: Solicitud; w: Window | null }) =>
      s.tipo === "calendario" ? api.vistaPreviaDesdeCalendario(s.payload) : api.vistaPreviaPreliminar(s.payload),
    onSuccess: (blob, { w }) => {
      const url = URL.createObjectURL(blob);
      window.setTimeout(() => URL.revokeObjectURL(url), 10 * 60_000);
      if (w && !w.closed) w.location.href = url;
      else setEnlace({ href: url, texto: "Abrir la vista previa" });
    },
    onError: (e, { w }) => {
      w?.close();
      setErrorAccion(leerErrorApi(e).mensaje);
    },
  });

  const generar = useMutation({
    mutationFn: ({ s }: { s: Solicitud; w: Window | null }) =>
      s.tipo === "calendario" ? api.generarDesdeCalendario(s.payload) : api.generarPreliminar(s.payload),
    onSuccess: (p, { w }) => {
      const url = new URL(api.preliminarPdfUrl(p.id, true), window.location.href).toString();
      if (w && !w.closed) w.location.href = url;
      guardarBorrador(null);
      queryClient.invalidateQueries({ queryKey: ["preliminares", "lista"] });
      queryClient.invalidateQueries({ queryKey: ["preliminares", "ultima"] });
      queryClient.invalidateQueries({ queryKey: ["preliminares", "clientes"] });
      navigate(`/facturacion?nueva=${p.id}`);
    },
    onError: (e, { w }) => {
      w?.close();
      setErrorAccion(leerErrorApi(e).mensaje);
    },
  });

  const onVistaPrevia = () => {
    const s = solicitudActual();
    if (!s) return;
    setEnlace(null);
    setErrorAccion(null);
    vistaPrevia.mutate({ s, w: abrirPestana("Preparando la vista previa…") });
  };
  const onGenerar = () => {
    const s = solicitudActual();
    if (!s) return;
    setEnlace(null);
    setErrorAccion(null);
    generar.mutate({ s, w: abrirPestana("Generando la preliminar…") });
  };

  const empezarDeNuevo = () => {
    guardarBorrador(null);
    setTocado(false);
    setTocados(new Set());
    setForm(formularioInicial(hoy));
    setAvisosBase([]);
    setClienteFaltante(null);
    if (baseId !== null) navigate("/facturacion/nueva", { replace: true });
  };

  const ultima = ultimaQuery.data?.[0];
  const siguienteNumero = ultimaQuery.isSuccess ? `P-${String((ultima?.numero ?? 0) + 1).padStart(4, "0")}` : null;
  const plazoCliente =
    cliente && form.origen === "calendario" && form.tipo === "internos" && cliente.dias_credito_internos
      ? cliente.dias_credito_internos
      : cliente?.dias_credito ?? null;
  const cargandoBase = baseId !== null && !baseAplicada;

  return (
    <>
      <TopBar
        eyebrow="Facturación"
        title="Nueva preliminar"
        action={
          <Button variant="secondary" icon={<ArrowLeft size={16} />} onClick={() => navigate("/facturacion")}>
            Volver
          </Button>
        }
      />

      <div className="flex-1 overflow-auto">
        <div className="px-4 sm:px-6 lg:px-7 pt-4 sm:pt-5 pb-28 max-w-[1200px] mx-auto flex flex-col gap-4">
          {faltantesEmisor.length > 0 && (
            <Aviso
              tipo="aviso"
              accion={
                <Button variant="secondary" className="!h-9" onClick={() => navigate("/facturacion?tab=emisor")}>
                  Completar mis datos
                </Button>
              }
            >
              Faltan tus datos de facturación ({textoFaltantes(faltantesEmisor)}). Sin ellos no se puede calcular ni
              generar la preliminar. Lo que llenes aquí se guarda mientras tanto.
            </Aviso>
          )}

          {baseId !== null && baseQuery.error && (
            <Aviso
              tipo="error"
              accion={
                <button type="button" onClick={empezarDeNuevo} className="text-[13px] font-semibold text-brand dark:text-brand-200 hover:underline whitespace-nowrap">
                  Empezar de cero
                </button>
              }
            >
              No se pudo cargar la preliminar base: {leerErrorApi(baseQuery.error).mensaje}
            </Aviso>
          )}
          {baseQuery.data && baseAplicada && (
            <Aviso
              tipo="info"
              accion={
                <button type="button" onClick={empezarDeNuevo} className="text-[13px] font-semibold text-brand dark:text-brand-200 hover:underline whitespace-nowrap">
                  Empezar de cero
                </button>
              }
            >
              Basada en la <strong className="font-mono">{baseQuery.data.numero_texto}</strong> del{" "}
              {fechaCorta(baseQuery.data.fecha_emision)} ({soles(baseQuery.data.importe_total)}). Revisa los datos y genera
              una nueva; la {baseQuery.data.numero_texto} no cambia.
              {avisosBase.map((a) => (
                <span key={a} className="block mt-1 text-fg-2">
                  {a}
                </span>
              ))}
            </Aviso>
          )}
          {borradorRecuperado && baseId === null && (
            <Aviso
              tipo="info"
              accion={
                <button type="button" onClick={empezarDeNuevo} className="inline-flex items-center gap-1 text-[13px] font-semibold text-brand dark:text-brand-200 hover:underline whitespace-nowrap">
                  <RotateCcw size={13} aria-hidden /> Empezar de cero
                </button>
              }
            >
              Recuperamos lo que estabas llenando.
            </Aviso>
          )}

          {cargandoBase && !baseQuery.error ? (
            <div className="bg-surface rounded-[18px] border border-line p-8 text-center text-fg-3">
              <Loader2 size={18} className="animate-spin inline mr-2" aria-hidden />
              Cargando la preliminar base…
            </div>
          ) : (
            <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_380px] gap-4 sm:gap-5 items-start">
              <div className="flex flex-col gap-4 min-w-0" onBlur={marcarTocado}>
                {/* 1. Cliente */}
                <Seccion id={`${id}-sec-cliente`} paso={1} titulo="Cliente" descripcion="A quién le facturas el servicio.">
                  {clienteFaltante && (
                    <Aviso
                      tipo="aviso"
                      className="mb-3"
                      accion={
                        <Button variant="secondary" className="!h-9" onClick={() => setModalCliente({ inicial: clienteFaltante })}>
                          Guardarlo de nuevo
                        </Button>
                      }
                    >
                      El cliente de la preliminar base ({clienteFaltante.razon_social}, RUC {clienteFaltante.ruc}) ya no está
                      guardado.
                    </Aviso>
                  )}
                  {clientesQuery.isLoading ? (
                    <p className="m-0 text-[13px] text-fg-3">Cargando clientes…</p>
                  ) : clientes.length === 0 ? (
                    <div className="flex flex-col sm:flex-row sm:items-center gap-3">
                      <p className="m-0 text-[13.5px] text-fg-2 flex-1">
                        Todavía no tienes clientes guardados. Agrega el primero (RUC, razón social y dirección).
                      </p>
                      <Button variant="secondary" icon={<Plus size={16} />} onClick={() => setModalCliente({ inicial: null })}>
                        Nuevo cliente
                      </Button>
                    </div>
                  ) : (
                    <div className="flex flex-col gap-2">
                      <div className="flex flex-col sm:flex-row sm:items-end gap-2">
                        <Campo id={`${id}-cliente`} label="Cliente" className="flex-1">
                          <select
                            id={`${id}-cliente`}
                            value={form.clienteId ?? ""}
                            onChange={(e) => cambiar({ clienteId: e.target.value ? Number(e.target.value) : null })}
                            aria-describedby={ayudaId(`${id}-cliente`)}
                            className={inputCls(null, "cursor-pointer")}
                          >
                            <option value="">Elige un cliente…</option>
                            {clientes.map((c) => (
                              <option key={c.id} value={c.id}>
                                {c.razon_social} · RUC {c.ruc}
                              </option>
                            ))}
                          </select>
                        </Campo>
                        <Button
                          variant="secondary"
                          icon={<Plus size={16} />}
                          onClick={() => setModalCliente({ inicial: null })}
                          className="sm:mb-[22px]"
                        >
                          Nuevo cliente
                        </Button>
                      </div>
                      {cliente && (
                        <dl className="m-0 grid grid-cols-1 sm:grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1 text-[12.5px] rounded-[10px] bg-surface-2 border border-line px-3 py-2">
                          <dt className="text-fg-3">Dirección</dt>
                          <dd className="m-0 text-fg-1 break-words">{cliente.direccion}</dd>
                          <dt className="text-fg-3">Plazo</dt>
                          <dd className="m-0 text-fg-1">
                            {textoPlazo(cliente.dias_credito)}
                            {cliente.dias_credito_internos ? ` · internos: ${textoPlazo(cliente.dias_credito_internos).toLowerCase()}` : ""}
                          </dd>
                          <dt className="text-fg-3">Detracción</dt>
                          <dd className="m-0 text-fg-1">{ETIQUETA_DETRACCION[cliente.detraccion]}</dd>
                        </dl>
                      )}
                    </div>
                  )}
                </Seccion>

                {/* 2. Qué se cobra */}
                <Seccion id={`${id}-sec-origen`} paso={2} titulo="Qué se cobra">
                  <div className="flex flex-col gap-5">
                    <Segmentado<OrigenForm>
                      etiqueta="Origen de los montos"
                      valor={form.origen}
                      onChange={(origen) => cambiar({ origen })}
                      opciones={[
                        { valor: "calendario", etiqueta: "Desde el calendario", icono: <CalendarDays size={15} aria-hidden /> },
                        { valor: "manual", etiqueta: "Escribir a mano", icono: <PenLine size={15} aria-hidden /> },
                      ]}
                    />
                    {form.origen === "calendario" ? (
                      <FormCalendario
                        form={form}
                        cambiar={cambiar}
                        errores={visibles}
                        buses={buses}
                        calculo={datosCalendario}
                        ingresosConocidos={ingresosConocidos}
                        hoy={hoy}
                        base={
                          baseQuery.data
                            ? { numero: baseQuery.data.numero_texto, valorVenta: baseQuery.data.valor_venta }
                            : null
                        }
                        alDia={alDia}
                        conError={!!errorCalculo}
                      />
                    ) : (
                      <FormItems
                        form={form}
                        cambiar={cambiar}
                        errores={visibles}
                        calculados={alDia && datosManual ? datosManual.calculo.items : null}
                      />
                    )}
                    {/* En celular el resumen queda al final: el error del cálculo y el
                        total se repiten aquí, cerca de lo que los cambia. */}
                    {errorCalculo ? (
                      <Aviso
                        tipo="error"
                        silencioso
                        className="lg:hidden"
                        accion={
                          <button type="button" onClick={irAlResumen} className="text-[13px] font-semibold text-brand dark:text-brand-200 hover:underline whitespace-nowrap">
                            Ver el resumen
                          </button>
                        }
                      >
                        {errorCalculo.mensaje}
                      </Aviso>
                    ) : alDia && datos && faltantesEmisor.length === 0 ? (
                      <div className="lg:hidden flex items-center justify-between gap-3 rounded-[12px] border border-line bg-surface-2 px-3 py-2.5">
                        <span className="min-w-0 text-[12.5px] text-fg-2">
                          Importe total{" "}
                          <span className="font-mono tabular font-bold text-[14px] text-ink whitespace-nowrap">
                            {soles(datos.calculo.importe_total)}
                          </span>
                        </span>
                        <button type="button" onClick={irAlResumen} className="text-[13px] font-semibold text-brand dark:text-brand-200 hover:underline whitespace-nowrap">
                          Ver el resumen
                        </button>
                      </div>
                    ) : null}
                  </div>
                </Seccion>

                {/* 3. Condiciones */}
                <Seccion id={`${id}-sec-condiciones`} paso={3} titulo="Condiciones">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-4">
                    <Campo id={`${id}-emision`} label="Fecha de emisión" error={visibles.fechaEmision}>
                      <input
                        id={`${id}-emision`}
                        type="date"
                        value={form.fechaEmision}
                        onChange={(e) => cambiar({ fechaEmision: e.target.value })}
                        aria-invalid={!!visibles.fechaEmision}
                        aria-describedby={ayudaId(`${id}-emision`)}
                        className={inputCls(visibles.fechaEmision)}
                      />
                    </Campo>
                    <div className="flex flex-col gap-1.5 min-w-0">
                      <span id={`${id}-pago`} className={LABEL_CLS}>
                        Forma de pago
                      </span>
                      <Segmentado<FormaPago>
                        etiquetaId={`${id}-pago`}
                        valor={form.formaPago}
                        onChange={(formaPago) => cambiar({ formaPago })}
                        opciones={[
                          { valor: "credito", etiqueta: "Crédito" },
                          { valor: "contado", etiqueta: "Contado" },
                        ]}
                      />
                    </div>

                    {form.formaPago === "credito" && (
                      <div className="sm:col-span-2 grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-3">
                        <Campo
                          id={`${id}-vence`}
                          label="Vencimiento"
                          hint={
                            form.vencimiento === "cliente"
                              ? cliente
                                ? `Plazo del cliente: ${textoPlazo(plazoCliente).toLowerCase()}.`
                                : "Si el cliente no tiene plazo, vence el mismo día del mes siguiente."
                              : undefined
                          }
                        >
                          <select
                            id={`${id}-vence`}
                            value={form.vencimiento}
                            onChange={(e) => cambiar({ vencimiento: e.target.value as ModoVencimiento })}
                            aria-describedby={ayudaId(`${id}-vence`)}
                            className={inputCls(null, "cursor-pointer")}
                          >
                            <option value="cliente">Según el cliente</option>
                            <option value="mes_siguiente">El mismo día del mes siguiente</option>
                            <option value="dias">A un número de días</option>
                            <option value="fecha">En una fecha fija</option>
                          </select>
                        </Campo>
                        {form.vencimiento === "dias" && (
                          <Campo id={`${id}-dias`} label="Días de crédito" error={visibles.diasCredito}>
                            <input
                              id={`${id}-dias`}
                              value={form.diasCredito}
                              onChange={(e) => cambiar({ diasCredito: e.target.value.replace(/\D/g, "") })}
                              data-campo="diasCredito"
                              inputMode="numeric"
                              maxLength={3}
                              placeholder="10"
                              aria-invalid={!!visibles.diasCredito}
                              aria-describedby={ayudaId(`${id}-dias`)}
                              className={inputCls(visibles.diasCredito, "font-mono tabular")}
                            />
                          </Campo>
                        )}
                        {form.vencimiento === "fecha" && (
                          <Campo id={`${id}-fechavence`} label="Vence el" error={visibles.fechaVencimiento}>
                            <input
                              id={`${id}-fechavence`}
                              type="date"
                              value={form.fechaVencimiento}
                              min={form.fechaEmision || undefined}
                              onChange={(e) => cambiar({ fechaVencimiento: e.target.value })}
                              data-campo="fechaVencimiento"
                              aria-invalid={!!visibles.fechaVencimiento}
                              aria-describedby={ayudaId(`${id}-fechavence`)}
                              className={inputCls(visibles.fechaVencimiento)}
                            />
                          </Campo>
                        )}
                      </div>
                    )}

                    <div className="flex flex-col gap-1.5 min-w-0 sm:col-span-2">
                      <span id={`${id}-det`} className={LABEL_CLS}>
                        Detracción
                      </span>
                      <Segmentado
                        etiquetaId={`${id}-det`}
                        valor={form.detraccion}
                        onChange={(detraccion) => cambiar({ detraccion })}
                        opciones={[
                          { valor: "cliente", etiqueta: "Según el cliente" },
                          { valor: "si", etiqueta: "Sí" },
                          { valor: "no", etiqueta: "No" },
                        ]}
                      />
                      <p className="m-0 text-[12.5px] text-fg-3 leading-snug">
                        {cliente
                          ? `Este cliente: ${FRASE_DETRACCION[cliente.detraccion]}.`
                          : "Por defecto, solo si el total pasa de S/ 700."}
                      </p>
                    </div>

                    <Campo
                      id={`${id}-obs`}
                      label="Observación"
                      opcional
                      error={visibles.observacion}
                      hint={`${form.observacion.length}/500`}
                      className="sm:col-span-2"
                    >
                      <textarea
                        id={`${id}-obs`}
                        value={form.observacion}
                        onChange={(e) => cambiar({ observacion: e.target.value })}
                        rows={2}
                        maxLength={500}
                        aria-describedby={ayudaId(`${id}-obs`)}
                        className={inputCls(visibles.observacion, "resize-y")}
                      />
                    </Campo>

                    <div className="flex flex-col gap-1.5 min-w-0 sm:col-span-2">
                      <span id={`${id}-formato`} className={LABEL_CLS}>
                        Formato del PDF
                      </span>
                      <Segmentado<FormatoPreliminar>
                        etiquetaId={`${id}-formato`}
                        valor={form.formato}
                        onChange={(formato) => cambiar({ formato })}
                        opciones={[
                          { valor: "preliminar_sunat", etiqueta: "Preliminar SUNAT" },
                          { valor: "factura_sunat", etiqueta: "Como la factura" },
                        ]}
                      />
                      <p className="m-0 text-[12.5px] text-fg-3 leading-snug">
                        {form.formato === "preliminar_sunat"
                          ? "La pantalla de la preliminar del portal SUNAT, como la recibe el cliente."
                          : "Como la factura impresa, marcada como preliminar y con el número P-0001."}
                      </p>
                    </div>
                  </div>
                </Seccion>
              </div>

              <div className="lg:sticky lg:top-4 flex flex-col gap-3 min-w-0">
                {errorAccion && <Aviso tipo="error">{errorAccion}</Aviso>}
                <ResumenPreliminar
                  datos={datos}
                  pendiente={armado.ok ? null : textoPendiente(errores, visibles)}
                  calculando={calculo.isFetching || (clave !== null && clave !== claveDebounced && emisorCompleto)}
                  sinConexion={sinConexion}
                  alDia={alDia}
                  error={errorCalculo?.mensaje ?? null}
                  faltantesEmisor={faltantesEmisor}
                  onVistaPrevia={onVistaPrevia}
                  onGenerar={onGenerar}
                  generando={generar.isPending}
                  previsualizando={vistaPrevia.isPending}
                  siguienteNumero={siguienteNumero}
                  enlace={enlace}
                />
              </div>
            </div>
          )}
        </div>
      </div>

      {modalCliente && (
        <ClienteModal
          open
          inicial={modalCliente.inicial}
          onClose={() => setModalCliente(null)}
          onGuardado={(c) => {
            queryClient.setQueryData<ClienteFacturacion[]>(["preliminares", "clientes"], (prev) =>
              prev ? [...prev.filter((x) => x.id !== c.id), c] : [c],
            );
            cambiar({ clienteId: c.id });
            if (clienteFaltante && c.ruc === clienteFaltante.ruc) setClienteFaltante(null);
          }}
        />
      )}
    </>
  );
}
