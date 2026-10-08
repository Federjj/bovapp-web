/** Origen "Desde el calendario" del formulario de una preliminar.
 *
 * Tipo de viaje (principales o internos), rango (semanas ISO o fechas),
 * buses (todos por defecto), en internos los ingresos extra que se suman
 * (con casillas para quitar los que no son del cliente), monto corregido
 * opcional y la descripción (la arma el backend; se puede escribir a mano).
 * Los montos los calcula el backend: aquí solo se muestran.
 */
import { useId, useMemo, useState } from "react";
import { CalendarRange, Plus, RotateCcw, X } from "lucide-react";
import type { Bus, CalculoPreliminarRespuesta, IngresoIncluido } from "@/lib/types";
import {
  type FormPreliminar,
  type ModoRango,
  type SemanaIso,
  claveSemana,
  domingoDeSemana,
  fechaCorta,
  fechaSinAnio,
  fijosDentroDeSemanas,
  lunesDeSemana,
  ordenarSemanas,
  semanaDeFecha,
  semanasDelAnio,
  semanasRecientes,
  soles,
  textoSemanas,
} from "@/lib/preliminares";
import { Aviso, Campo, LABEL_CLS, Segmentado, ayudaId, inputCls } from "./shared";

export default function FormCalendario({
  form,
  cambiar,
  errores,
  buses,
  calculo,
  ingresosConocidos,
  hoy,
  base,
  alDia,
  conError,
}: {
  form: FormPreliminar;
  cambiar: (parche: Partial<FormPreliminar>) => void;
  errores: Record<string, string>;
  buses: Bus[];
  /** Último cálculo del backend (si corresponde al calendario). */
  calculo: CalculoPreliminarRespuesta | undefined;
  ingresosConocidos: Record<number, IngresoIncluido>;
  hoy: string;
  /** Preliminar usada como base: su número y su valor de venta. */
  base: { numero: string; valorVenta: string } | null;
  /** El cálculo corresponde a lo que hay ahora en el formulario. */
  alDia: boolean;
  /** El último cálculo falló (el resumen muestra el error). */
  conError: boolean;
}) {
  const id = useId();
  const calendario = calculo?.calendario ?? null;

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-1.5">
        <span id={`${id}-tipo`} className={LABEL_CLS}>
          Tipo de viaje
        </span>
        <Segmentado
          etiquetaId={`${id}-tipo`}
          valor={form.tipo}
          onChange={(tipo) => cambiar({ tipo })}
          opciones={[
            { valor: "principales", etiqueta: "Viajes principales" },
            { valor: "internos", etiqueta: "Viajes internos" },
          ]}
        />
        <p className="m-0 text-[12.5px] text-fg-3 leading-snug">
          {form.tipo === "principales"
            ? "Suma la tarifa de cada día trabajado, igual que el calendario."
            : "Suma los ingresos extra del rango; puedes quitar los que no son de este cliente."}
        </p>
      </div>

      <div className="flex flex-col gap-2">
        <span id={`${id}-rango`} className={LABEL_CLS}>
          Rango
        </span>
        <Segmentado<ModoRango>
          etiquetaId={`${id}-rango`}
          valor={form.modoRango}
          onChange={(modoRango) => cambiar({ modoRango })}
          opciones={[
            { valor: "semanas", etiqueta: "Por semanas" },
            { valor: "fechas", etiqueta: "Por fechas" },
          ]}
        />
        {form.modoRango === "semanas" ? (
          <SelectorSemanas form={form} cambiar={cambiar} errores={errores} hoy={hoy} />
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mt-1">
            <Campo id={`${id}-desde`} label="Desde" error={errores.desde}>
              <input
                id={`${id}-desde`}
                type="date"
                value={form.desde}
                onChange={(e) => cambiar({ desde: e.target.value })}
                data-campo="desde"
                aria-invalid={!!errores.desde}
                aria-describedby={ayudaId(`${id}-desde`)}
                className={inputCls(errores.desde)}
              />
            </Campo>
            <Campo id={`${id}-hasta`} label="Hasta" error={errores.hasta}>
              <input
                id={`${id}-hasta`}
                type="date"
                value={form.hasta}
                onChange={(e) => cambiar({ hasta: e.target.value })}
                data-campo="hasta"
                aria-invalid={!!errores.hasta}
                aria-describedby={ayudaId(`${id}-hasta`)}
                className={inputCls(errores.hasta)}
              />
            </Campo>
            <p className="m-0 sm:col-span-2 text-[12.5px] text-fg-3 leading-snug">
              Por fechas, el rango que se imprime es exactamente este.
            </p>
          </div>
        )}
      </div>

      <SelectorBuses form={form} cambiar={cambiar} errores={errores} buses={buses} />

      {form.tipo === "internos" && (
        <ListaIngresos
          form={form}
          cambiar={cambiar}
          incluidos={calendario?.ingresos_incluidos ?? null}
          conocidos={ingresosConocidos}
        />
      )}

      <Campo
        id={`${id}-monto`}
        label="Monto corregido"
        opcional
        error={errores.monto}
        hint={
          calendario
            ? `Valor de venta sin IGV. Déjalo vacío para usar el del calendario (${soles(calendario.monto_calendario)}).`
            : "Valor de venta sin IGV. Déjalo vacío para usar el del calendario."
        }
      >
        <div className="relative max-w-[260px]">
          <span className="absolute left-3 top-1/2 -translate-y-1/2 text-fg-3 text-[13px] font-mono pointer-events-none" aria-hidden>
            S/
          </span>
          <input
            id={`${id}-monto`}
            value={form.monto}
            onChange={(e) => cambiar({ monto: e.target.value })}
            inputMode="decimal"
            autoComplete="off"
            placeholder={calendario ? calendario.monto_calendario : "0.00"}
            aria-invalid={!!errores.monto}
            aria-describedby={ayudaId(`${id}-monto`)}
            className={inputCls(errores.monto, "pl-9 font-mono tabular")}
          />
        </div>
      </Campo>
      {base && calendario && !form.monto && calendario.monto_calendario !== base.valorVenta && (
        <Aviso
          tipo="info"
          accion={
            <button
              type="button"
              onClick={() => cambiar({ monto: base.valorVenta })}
              className="text-[13px] font-semibold text-brand dark:text-brand-200 hover:underline"
            >
              Usar {soles(base.valorVenta)}
            </button>
          }
        >
          La {base.numero} cobró {soles(base.valorVenta)} sin IGV; con el rango y los buses elegidos ahora, el
          calendario da {soles(calendario.monto_calendario)}.
        </Aviso>
      )}

      <Descripcion
        form={form}
        cambiar={cambiar}
        errores={errores}
        automatica={calculo && form.descripcion === null ? calculo.entrada.items[0]?.descripcion ?? null : null}
        alDia={alDia}
        conError={conError}
      />
    </div>
  );
}

// ───────────────────────────── semanas ─────────────────────────────

function SelectorSemanas({
  form,
  cambiar,
  errores,
  hoy,
}: {
  form: FormPreliminar;
  cambiar: (parche: Partial<FormPreliminar>) => void;
  errores: Record<string, string>;
  hoy: string;
}) {
  const id = useId();
  const actual = semanaDeFecha(hoy);
  const [otraSemana, setOtraSemana] = useState("");
  const [otroAnio, setOtroAnio] = useState(String(actual.anio));
  const [errorOtra, setErrorOtra] = useState<string | null>(null);

  const elegidas = useMemo(() => new Set(form.semanas.map(claveSemana)), [form.semanas]);
  const chips = useMemo(
    () => ordenarSemanas([...semanasRecientes(hoy, 8), ...form.semanas]),
    [hoy, form.semanas],
  );
  const orden = ordenarSemanas(form.semanas);

  /** Cambia las semanas y quita los extremos fijados que quedan fuera de ellas. */
  const elegirSemanas = (semanas: SemanaIso[]) =>
    cambiar({ semanas, ...fijosDentroDeSemanas(semanas, form.desdeFijo, form.hastaFijo) });

  const alternar = (s: SemanaIso) => {
    const clave = claveSemana(s);
    elegirSemanas(
      elegidas.has(clave) ? form.semanas.filter((x) => claveSemana(x) !== clave) : ordenarSemanas([...form.semanas, s]),
    );
  };

  const agregarOtra = () => {
    const semana = Number(otraSemana);
    const anio = Number(otroAnio);
    if (!/^\d{4}$/.test(otroAnio) || anio < 2000 || anio > 2100) {
      setErrorOtra("Escribe un año válido.");
      return;
    }
    const maximo = semanasDelAnio(anio);
    if (!/^\d+$/.test(otraSemana) || semana < 1 || semana > maximo) {
      setErrorOtra(`El ${anio} tiene semanas de la 1 a la ${maximo}.`);
      return;
    }
    setErrorOtra(null);
    setOtraSemana("");
    elegirSemanas(ordenarSemanas([...form.semanas, { anio, semana }]));
  };

  return (
    <div className="flex flex-col gap-3 mt-1">
      <div
        role="group"
        aria-label="Semanas a cobrar"
        aria-describedby={ayudaId(`${id}-semanas`)}
        className="grid grid-cols-2 sm:grid-cols-4 gap-2"
      >
        {chips.map((s) => {
          const activa = elegidas.has(claveSemana(s));
          const esActual = s.anio === actual.anio && s.semana === actual.semana;
          return (
            <button
              key={claveSemana(s)}
              type="button"
              aria-pressed={activa}
              onClick={() => alternar(s)}
              className={`pressable text-left rounded-[10px] border px-3 py-2 transition-colors outline-none focus-visible:shadow-ring-focus min-w-0 ${
                activa
                  ? "bg-brand border-brand text-white shadow-1"
                  : "bg-surface-2 border-line-2 text-fg-1 hover:border-brand"
              }`}
            >
              <span className="flex items-center justify-between gap-1">
                <span className="text-[13px] font-bold">Semana {s.semana}</span>
                {esActual && (
                  <span className={`text-[10px] font-semibold ${activa ? "text-white/80" : "text-fg-3"}`}>actual</span>
                )}
              </span>
              <span className={`block text-[11.5px] font-mono tabular mt-0.5 ${activa ? "text-white/85" : "text-fg-3"}`}>
                {fechaSinAnio(lunesDeSemana(s))} al {fechaSinAnio(domingoDeSemana(s))}
                {s.anio !== actual.anio ? ` · ${s.anio}` : ""}
              </span>
            </button>
          );
        })}
      </div>

      <div id={ayudaId(`${id}-semanas`)} aria-live="polite">
        {errores.semanas ? (
          <Aviso tipo="error">{errores.semanas}</Aviso>
        ) : orden.length > 0 ? (
          <p className="m-0 text-[12.5px] text-fg-2 leading-snug flex items-start gap-1.5">
            <CalendarRange size={14} className="text-fg-3 shrink-0 mt-[1px]" aria-hidden />
            <span>
              <span className="font-semibold text-fg-1">{textoSemanas(orden).replace(/^./, (c) => c.toUpperCase())}</span>
              : del lunes {fechaCorta(lunesDeSemana(orden[0]))} al domingo{" "}
              {fechaCorta(domingoDeSemana(orden[orden.length - 1]))}. En la preliminar, el rango va del
              primer al último día trabajado.
            </span>
          </p>
        ) : null}
      </div>

      <div className="flex flex-wrap items-end gap-2">
        <div className="flex flex-col gap-1.5">
          <label htmlFor={`${id}-otra`} className={LABEL_CLS}>
            Otra semana
          </label>
          <div className="w-[84px]">
          <input
            id={`${id}-otra`}
            value={otraSemana}
            onChange={(e) => setOtraSemana(e.target.value.replace(/\D/g, ""))}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                agregarOtra();
              }
            }}
            inputMode="numeric"
            maxLength={2}
            placeholder="N.º"
            aria-describedby={`${id}-otra-error`}
            className={inputCls(errorOtra, "font-mono tabular")}
          />
          </div>
        </div>
        <div className="flex flex-col gap-1.5">
          <label htmlFor={`${id}-anio`} className={LABEL_CLS}>
            Año
          </label>
          <div className="w-[92px]">
          <input
            id={`${id}-anio`}
            value={otroAnio}
            onChange={(e) => setOtroAnio(e.target.value.replace(/\D/g, ""))}
            inputMode="numeric"
            maxLength={4}
            className={inputCls(null, "font-mono tabular")}
          />
          </div>
        </div>
        <button
          type="button"
          onClick={agregarOtra}
          className="pressable inline-flex items-center gap-1.5 h-[38px] px-3 rounded-md border border-line-2 bg-surface text-[13px] font-semibold text-fg-1 hover:bg-surface-2 outline-none focus-visible:shadow-ring-focus"
        >
          <Plus size={15} aria-hidden /> Agregar
        </button>
      </div>
      <p id={`${id}-otra-error`} className="m-0 text-[12.5px] text-not-worked-strong" aria-live="polite">
        {errorOtra}
      </p>

      <details className="group rounded-md border border-line bg-surface-2 px-3 py-2" open={!!(form.desdeFijo || form.hastaFijo)}>
        <summary className="cursor-pointer text-[13px] font-semibold text-fg-2 select-none outline-none focus-visible:shadow-ring-focus rounded">
          Fijar el inicio o el fin a mano
        </summary>
        <p className="m-0 mt-2 text-[12.5px] text-fg-3 leading-snug">
          Opcional. Por ejemplo, el domingo que el cliente paga con la semana siguiente. Si lo dejas
          vacío, se usa el primer o el último día trabajado.
        </p>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mt-3 mb-1">
          <Campo id={`${id}-desdeFijo`} label="Desde" error={errores.desdeFijo}>
            <div className="flex items-center gap-1.5">
              <input
                id={`${id}-desdeFijo`}
                type="date"
                value={form.desdeFijo}
                onChange={(e) => cambiar({ desdeFijo: e.target.value })}
                aria-describedby={ayudaId(`${id}-desdeFijo`)}
                className={inputCls(errores.desdeFijo)}
              />
              {form.desdeFijo && (
                <button
                  type="button"
                  onClick={() => cambiar({ desdeFijo: "" })}
                  aria-label="Quitar la fecha de inicio fijada"
                  className="w-9 h-9 grid place-items-center rounded-md text-fg-3 hover:text-fg-1 hover:bg-surface shrink-0"
                >
                  <X size={15} aria-hidden />
                </button>
              )}
            </div>
          </Campo>
          <Campo id={`${id}-hastaFijo`} label="Hasta" error={errores.hastaFijo}>
            <div className="flex items-center gap-1.5">
              <input
                id={`${id}-hastaFijo`}
                type="date"
                value={form.hastaFijo}
                onChange={(e) => cambiar({ hastaFijo: e.target.value })}
                aria-describedby={ayudaId(`${id}-hastaFijo`)}
                className={inputCls(errores.hastaFijo)}
              />
              {form.hastaFijo && (
                <button
                  type="button"
                  onClick={() => cambiar({ hastaFijo: "" })}
                  aria-label="Quitar la fecha final fijada"
                  className="w-9 h-9 grid place-items-center rounded-md text-fg-3 hover:text-fg-1 hover:bg-surface shrink-0"
                >
                  <X size={15} aria-hidden />
                </button>
              )}
            </div>
          </Campo>
        </div>
      </details>
    </div>
  );
}

// ───────────────────────────── buses ─────────────────────────────

function SelectorBuses({
  form,
  cambiar,
  errores,
  buses,
}: {
  form: FormPreliminar;
  cambiar: (parche: Partial<FormPreliminar>) => void;
  errores: Record<string, string>;
  buses: Bus[];
}) {
  const id = useId();
  const elegidos = new Set(form.busIds);
  return (
    <fieldset className="flex flex-col gap-2 border-0 p-0 m-0 min-w-0" aria-describedby={ayudaId(`${id}-buses`)}>
      <legend className={`${LABEL_CLS} mb-1.5`}>Buses</legend>
      <label className="inline-flex items-center gap-2.5 text-[13.5px] text-fg-1 cursor-pointer self-start">
        <input
          type="checkbox"
          checked={form.todosLosBuses}
          onChange={(e) =>
            cambiar({
              todosLosBuses: e.target.checked,
              busIds: e.target.checked ? [] : buses.map((b) => b.id),
            })
          }
          className="w-[18px] h-[18px] accent-[var(--teal-400)]"
        />
        Todos los buses con movimientos
      </label>
      {!form.todosLosBuses && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
          {buses.map((b) => (
            <label
              key={b.id}
              className={`flex items-center gap-2.5 rounded-[10px] border px-3 py-2 cursor-pointer transition-colors min-w-0 ${
                elegidos.has(b.id) ? "border-brand bg-info-bg" : "border-line-2 bg-surface-2"
              }`}
            >
              <input
                type="checkbox"
                checked={elegidos.has(b.id)}
                onChange={(e) =>
                  cambiar({
                    busIds: e.target.checked ? [...form.busIds, b.id] : form.busIds.filter((x) => x !== b.id),
                  })
                }
                className="w-[18px] h-[18px] accent-[var(--teal-400)] shrink-0"
              />
              <span className="font-mono font-bold lowercase text-[13px] text-fg-1">{b.alias}</span>
              <span className="font-mono text-[12px] text-fg-3 truncate">{b.placa}</span>
            </label>
          ))}
        </div>
      )}
      <div id={ayudaId(`${id}-buses`)} aria-live="polite">
        {errores.buses && <p className="m-0 text-[12.5px] text-not-worked-strong">{errores.buses}</p>}
      </div>
    </fieldset>
  );
}

// ───────────────────────────── ingresos (internos) ─────────────────────────────

function ListaIngresos({
  form,
  cambiar,
  incluidos,
  conocidos,
}: {
  form: FormPreliminar;
  cambiar: (parche: Partial<FormPreliminar>) => void;
  incluidos: IngresoIncluido[] | null;
  conocidos: Record<number, IngresoIncluido>;
}) {
  const excluidos = new Set(form.excluirIngresos);
  const lista = useMemo(() => {
    const porId = new Map<number, IngresoIncluido>();
    for (const i of incluidos ?? []) porId.set(i.id, i);
    for (const idx of form.excluirIngresos) if (conocidos[idx] && !porId.has(idx)) porId.set(idx, conocidos[idx]);
    return [...porId.values()].sort((a, b) => (a.fecha === b.fecha ? a.id - b.id : a.fecha < b.fecha ? -1 : 1));
  }, [incluidos, conocidos, form.excluirIngresos]);

  return (
    <fieldset className="flex flex-col gap-2 border-0 p-0 m-0 min-w-0">
      <legend className={`${LABEL_CLS} mb-1.5`}>Ingresos extra que se cobran</legend>
      {incluidos === null && lista.length === 0 ? (
        <p className="m-0 text-[12.5px] text-fg-3">Los ingresos aparecen cuando se calcula el resumen.</p>
      ) : lista.length === 0 ? (
        <p className="m-0 text-[12.5px] text-fg-3">No hay ingresos extra en este rango para los buses elegidos.</p>
      ) : (
        <>
          <p className="m-0 text-[12.5px] text-fg-3 leading-snug">
            Desmarca los que no son de este cliente (por ejemplo, un viaje privado).
          </p>
          <ul className="m-0 p-0 list-none flex flex-col gap-1.5">
            {lista.map((ing) => {
              const marcado = !excluidos.has(ing.id);
              return (
                <li key={ing.id}>
                  <label
                    className={`flex items-start gap-2.5 rounded-[10px] border px-3 py-2 cursor-pointer transition-colors min-w-0 ${
                      marcado ? "border-line-2 bg-surface-2" : "border-dashed border-line-2 bg-transparent opacity-70"
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={marcado}
                      onChange={(e) =>
                        cambiar({
                          excluirIngresos: e.target.checked
                            ? form.excluirIngresos.filter((x) => x !== ing.id)
                            : [...form.excluirIngresos, ing.id],
                        })
                      }
                      className="w-[18px] h-[18px] accent-[var(--teal-400)] shrink-0 mt-0.5"
                    />
                    <span className="flex-1 min-w-0">
                      <span className="flex items-center gap-2 flex-wrap text-[12.5px]">
                        <span className="font-mono tabular text-fg-3">{fechaCorta(ing.fecha)}</span>
                        <span className="font-mono font-bold lowercase text-fg-1">{ing.bus}</span>
                        <span className="font-mono text-fg-3">{ing.placa}</span>
                      </span>
                      <span className={`block text-[13px] text-fg-1 break-words ${marcado ? "" : "line-through"}`}>
                        {ing.descripcion}
                      </span>
                    </span>
                    <span className={`font-mono tabular text-[13px] font-semibold whitespace-nowrap ${marcado ? "text-fg-1" : "text-fg-3 line-through"}`}>
                      {soles(ing.monto)}
                    </span>
                  </label>
                </li>
              );
            })}
          </ul>
        </>
      )}
    </fieldset>
  );
}

// ───────────────────────────── descripción ─────────────────────────────

function Descripcion({
  form,
  cambiar,
  errores,
  automatica,
  alDia,
  conError,
}: {
  form: FormPreliminar;
  cambiar: (parche: Partial<FormPreliminar>) => void;
  errores: Record<string, string>;
  /** La que arma el backend (null si aún no hay cálculo). */
  automatica: string | null;
  alDia: boolean;
  conError: boolean;
}) {
  const id = useId();
  const [ultimaAutomatica, setUltimaAutomatica] = useState<string | null>(null);
  if (automatica !== null && automatica !== ultimaAutomatica) setUltimaAutomatica(automatica);
  const aMano = form.descripcion !== null;
  // Con el cálculo en error, la automática anterior ya no corresponde: se
  // vacía. Mientras se recalcula, se atenúa hasta que llegue la nueva.
  const valor = form.descripcion ?? (conError ? "" : ultimaAutomatica ?? "");
  const vieja = !aMano && !conError && !alDia && !!valor;

  return (
    <Campo
      id={`${id}-descripcion`}
      label="Descripción"
      error={errores.descripcion}
      hint={
        aMano
          ? "La escribiste a mano: no cambia si cambias las semanas, los buses o el monto."
          : vieja
            ? "Se actualiza cuando se calcula el resumen."
            : "Se arma sola con las semanas, las placas y el monto. Puedes editarla."
      }
    >
      <div className="flex items-center justify-between gap-2 -mt-0.5 mb-0.5">
        <span
          className={`text-[11px] font-semibold px-1.5 py-0.5 rounded border ${
            aMano ? "bg-warn-bg text-fg-1 border-[rgba(204,138,31,0.4)]" : "bg-bg-deep text-fg-2 border-line"
          }`}
        >
          {aMano ? "Escrita a mano" : "Automática"}
        </span>
        {aMano && (
          <button
            type="button"
            onClick={() => cambiar({ descripcion: null })}
            className="inline-flex items-center gap-1 text-[12.5px] font-semibold text-brand dark:text-brand-200 hover:underline"
          >
            <RotateCcw size={13} aria-hidden /> Usar la automática
          </button>
        )}
      </div>
      <textarea
        id={`${id}-descripcion`}
        value={valor}
        onChange={(e) => cambiar({ descripcion: e.target.value })}
        rows={4}
        maxLength={2000}
        placeholder="Se arma sola cuando se calcula el resumen."
        aria-invalid={!!errores.descripcion}
        aria-describedby={ayudaId(`${id}-descripcion`)}
        className={inputCls(
          errores.descripcion,
          `resize-y font-mono text-[12.5px] leading-relaxed transition-opacity ${vieja ? "opacity-50" : ""}`,
        )}
      />
    </Campo>
  );
}
