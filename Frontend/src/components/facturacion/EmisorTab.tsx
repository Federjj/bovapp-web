/** Pestaña "Mis datos de facturación": los datos del emisor que salen en la
 *  preliminar. La razón social, el RUC, la dirección, la provincia y el
 *  distrito son los mismos de "Mi empresa"; el resto es propio de la
 *  facturación (urbanización, departamento, establecimiento y la cuenta de
 *  detracciones del Banco de la Nación). */
import { useEffect, useId, useMemo, useRef, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { CheckCircle2, Loader2, Save } from "lucide-react";
import { api } from "@/lib/api";
import type { EmisorFacturacion, EmisorFacturacionUpdate } from "@/lib/types";
import {
  LARGOS_EMISOR,
  avisoLargo,
  leerErrorApi,
  lineasEmisor,
  textoFaltantes,
  validarCuentaDetracciones,
  validarRuc,
} from "@/lib/preliminares";
import { Button } from "@/components/ui";
import { Aviso, Campo, Seccion, ayudaId, inputCls } from "./shared";

const CAMPOS = [
  "razon_social",
  "ruc",
  "direccion",
  "urbanizacion",
  "distrito",
  "provincia",
  "departamento",
  "establecimiento",
  "cuenta_detracciones",
] as const;
type CampoEmisor = (typeof CAMPOS)[number];
type Estado = Record<CampoEmisor, string>;

function aEstado(e: EmisorFacturacion | undefined): Estado {
  return Object.fromEntries(CAMPOS.map((c) => [c, e?.[c] ?? ""])) as Estado;
}

/** Valor tal como se manda: sin espacios en los extremos (la cuenta, sin ninguno). */
function normalizar(c: CampoEmisor, v: string): string {
  return c === "cuenta_detracciones" ? v.replace(/\s+/g, "") : v.trim();
}

export default function EmisorTab() {
  const id = useId();
  const queryClient = useQueryClient();
  const emisorQuery = useQuery({
    queryKey: ["preliminares", "emisor"],
    queryFn: api.getEmisorFacturacion,
    // Parte de estos datos se edita en "Mi empresa": al abrir la pestaña se
    // leen de nuevo para no mostrar (ni guardar) datos viejos.
    refetchOnMount: "always",
  });
  const [form, setForm] = useState<Estado>(() => aEstado(undefined));
  const [intentado, setIntentado] = useState(false);
  const [guardado, setGuardado] = useState(false);
  /** Lo último que llegó del servidor: para saber qué cambió el usuario. */
  const servidor = useRef<Estado | null>(null);

  useEffect(() => {
    if (!emisorQuery.data) return;
    const nuevo = aEstado(emisorQuery.data);
    const previo = servidor.current;
    // Lo que el usuario ya cambió se respeta; lo demás toma el valor nuevo.
    setForm((f) =>
      previo === null ? nuevo : (Object.fromEntries(CAMPOS.map((c) => [c, f[c] === previo[c] ? nuevo[c] : f[c]])) as Estado),
    );
    servidor.current = nuevo;
  }, [emisorQuery.data]);

  const ruc = validarRuc(form.ruc);
  const errores = useMemo(() => {
    const e: Partial<Record<CampoEmisor, string>> = {};
    if (form.ruc.trim() && ruc.error) e.ruc = ruc.error;
    const cuenta = validarCuentaDetracciones(form.cuenta_detracciones);
    if (cuenta) e.cuenta_detracciones = cuenta;
    return e;
  }, [form, ruc.error]);

  const guardar = useMutation({
    mutationFn: () => {
      // PUT /emisor es un parche: solo se manda lo que el usuario cambió, así
      // no se pisa lo que se guardó en "Mi empresa" mientras tanto.
      const payload: EmisorFacturacionUpdate = {};
      for (const c of CAMPOS) {
        const v = normalizar(c, form[c]);
        if (v !== (servidor.current?.[c] ?? "")) payload[c] = v || null;
      }
      return api.updateEmisorFacturacion(payload);
    },
    onSuccess: (data) => {
      servidor.current = aEstado(data);
      queryClient.setQueryData(["preliminares", "emisor"], data);
      // Parte de estos datos vive en "Mi empresa".
      queryClient.invalidateQueries({ queryKey: ["business-profile"] });
      // La cuenta de detracciones cambia el resumen de "Nueva preliminar".
      queryClient.invalidateQueries({ queryKey: ["preliminares", "calculo"] });
      setForm(aEstado(data));
      setGuardado(true);
      window.setTimeout(() => setGuardado(false), 2500);
    },
  });

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    setIntentado(true);
    if (Object.keys(errores).length > 0) {
      document.getElementById(`${id}-${Object.keys(errores)[0]}`)?.focus();
      return;
    }
    guardar.mutate();
  };

  const errApi = guardar.error ? leerErrorApi(guardar.error) : null;
  const err = (c: CampoEmisor) => (intentado ? errores[c] : null) ?? errApi?.campos[c] ?? null;
  const faltantes = emisorQuery.data?.faltantes ?? [];
  const vista = lineasEmisor(form);
  // Un dato guardado antes en "Mi empresa" puede pasar lo que entra en el PDF
  // (antes admitía más): se avisa en el campo en vez de decir "completos".
  const largos = Object.fromEntries(
    CAMPOS.map((c) => [c, c in LARGOS_EMISOR ? avisoLargo(form[c], LARGOS_EMISOR[c as keyof typeof LARGOS_EMISOR]) : null]),
  ) as Record<CampoEmisor, string | null>;
  const hayLargos = CAMPOS.some((c) => largos[c]);

  const campo = (c: CampoEmisor, label: string, extra: { hint?: string; placeholder?: string; mono?: boolean; max?: number; opcional?: boolean; aviso?: string | null; className?: string } = {}) => (
    <Campo
      id={`${id}-${c}`}
      label={label}
      hint={extra.hint}
      error={err(c)}
      aviso={extra.aviso ?? largos[c]}
      opcional={extra.opcional}
      className={extra.className}
    >
      <input
        id={`${id}-${c}`}
        value={form[c]}
        onChange={(e) => setForm((f) => ({ ...f, [c]: e.target.value }))}
        placeholder={extra.placeholder}
        maxLength={extra.max}
        inputMode={extra.mono ? "numeric" : undefined}
        aria-invalid={!!err(c)}
        aria-describedby={ayudaId(`${id}-${c}`)}
        className={inputCls(err(c), extra.mono ? "font-mono tabular" : "")}
      />
    </Campo>
  );

  if (emisorQuery.isLoading) {
    return (
      <div className="bg-surface rounded-[18px] border border-line p-8 text-center text-fg-3">
        <Loader2 size={18} className="animate-spin inline mr-2" aria-hidden />
        Cargando tus datos…
      </div>
    );
  }

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4 max-w-[920px]">
      {emisorQuery.error && (
        <Aviso tipo="error">No se pudieron cargar tus datos: {leerErrorApi(emisorQuery.error).mensaje}</Aviso>
      )}
      {faltantes.length > 0 ? (
        <Aviso tipo="aviso">
          Para generar preliminares faltan: <strong>{textoFaltantes(faltantes)}</strong>.
        </Aviso>
      ) : hayLargos ? (
        <Aviso tipo="aviso">
          Hay datos que no entran en la preliminar (están marcados abajo): acórtalos y guarda.
        </Aviso>
      ) : (
        emisorQuery.data && (
          <Aviso tipo="info">
            Tus datos están completos. La razón social, el RUC, la dirección, la provincia y el
            distrito son los mismos de "Mi empresa": si los cambias aquí, también cambian allí.
          </Aviso>
        )
      )}

      <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_300px] gap-4 items-start">
        <div className="flex flex-col gap-4 min-w-0">
          <Seccion titulo="Empresa">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-3.5">
              {campo("razon_social", "Razón social", { placeholder: "Por ejemplo: TRANSPORTES EJEMPLO E.I.R.L.", max: LARGOS_EMISOR.razon_social, className: "sm:col-span-2" })}
              {campo("ruc", "RUC", { hint: "11 dígitos", mono: true, max: 11, aviso: form.ruc.trim() ? ruc.aviso : null })}
            </div>
          </Seccion>

          <Seccion titulo="Dirección fiscal">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-3.5">
              {campo("direccion", "Dirección", { placeholder: "Por ejemplo: AV. LOS PINOS 123", max: LARGOS_EMISOR.direccion, className: "sm:col-span-2" })}
              {campo("urbanizacion", "Urbanización o sector", { max: LARGOS_EMISOR.urbanizacion, opcional: true, className: "sm:col-span-2" })}
              {campo("departamento", "Departamento", { max: LARGOS_EMISOR.departamento, opcional: true })}
              {campo("provincia", "Provincia", { max: LARGOS_EMISOR.provincia, opcional: true })}
              {campo("distrito", "Distrito", { max: LARGOS_EMISOR.distrito, opcional: true })}
            </div>
          </Seccion>

          <Seccion
            titulo="Establecimiento y detracciones"
            descripcion="El establecimiento es opcional: si lo dejas vacío, se arma con la dirección fiscal."
          >
            <div className="grid grid-cols-1 gap-y-3.5">
              <Campo id={`${id}-establecimiento`} label="Establecimiento del emisor" opcional error={err("establecimiento")}>
                <textarea
                  id={`${id}-establecimiento`}
                  value={form.establecimiento}
                  onChange={(e) => setForm((f) => ({ ...f, establecimiento: e.target.value }))}
                  maxLength={LARGOS_EMISOR.establecimiento}
                  rows={2}
                  aria-describedby={ayudaId(`${id}-establecimiento`)}
                  className={inputCls(err("establecimiento"), "resize-y")}
                />
              </Campo>
              {campo("cuenta_detracciones", "Cuenta de detracciones (Banco de la Nación)", {
                hint: "11 dígitos, con o sin guiones. Hace falta cuando la preliminar lleva detracción.",
                placeholder: "Por ejemplo: 00-123-456789",
                mono: true,
                max: LARGOS_EMISOR.cuenta_detracciones,
              })}
            </div>
          </Seccion>
        </div>

        <aside className="bg-surface rounded-[18px] border border-line shadow-1 p-4 sm:p-5 min-w-0 lg:sticky lg:top-4">
          <h2 className="m-0 text-[10.5px] font-bold text-fg-3 uppercase tracking-[0.07em] mb-3">
            Así sale en la preliminar
          </h2>
          <div className="rounded-md border border-line-2 bg-surface-2 p-3 text-[12.5px] leading-snug text-fg-1 break-words">
            <div className="font-bold">{form.razon_social.trim() || "Razón social"}</div>
            <div className="text-fg-2">{vista.direccion || "Dirección"}</div>
            {vista.ubicacion && <div className="text-fg-2">{vista.ubicacion}</div>}
            <div className="mt-2 font-mono tabular text-[12px]">RUC: {form.ruc.trim() || "-----------"}</div>
            <div className="mt-2 text-[11.5px] text-fg-3">
              Establecimiento: <span className="text-fg-2">{vista.establecimiento || "-"}</span>
            </div>
          </div>
        </aside>
      </div>

      {errApi && !Object.keys(errApi.campos).length && <Aviso tipo="error">{errApi.mensaje}</Aviso>}

      <div className="flex items-center justify-end gap-3 flex-wrap">
        <AnimatePresence>
          {guardado && (
            <motion.span
              initial={{ opacity: 0, scale: 0.9 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.94 }}
              transition={{ duration: 0.2 }}
              role="status"
              className="inline-flex items-center gap-1.5 px-2.5 h-8 rounded-pill bg-info-bg text-brand text-[12.5px] font-semibold dark:text-brand-100"
            >
              <CheckCircle2 size={14} strokeWidth={2.4} aria-hidden /> Guardado
            </motion.span>
          )}
        </AnimatePresence>
        <Button
          type="submit"
          variant="primary"
          disabled={guardar.isPending || !!emisorQuery.error}
          icon={guardar.isPending ? <Loader2 size={16} className="animate-spin" /> : <Save size={16} />}
        >
          {guardar.isPending ? "Guardando…" : "Guardar mis datos"}
        </Button>
      </div>
    </form>
  );
}
