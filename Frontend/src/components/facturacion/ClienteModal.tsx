/** Alta y edición de un cliente de facturación.
 *
 * RUC (11 dígitos; el dígito verificador solo avisa), razón social, dirección,
 * plazo de crédito (el mismo día del mes siguiente o N días; los viajes
 * internos pueden tener otro plazo) y detracción (automática, siempre o
 * nunca). Al guardar devuelve el cliente para que quien lo abrió lo elija.
 */
import { useId, useMemo, useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Loader2, Save, UserPlus, X } from "lucide-react";
import { api } from "@/lib/api";
import type { ClienteFacturacion, ClienteFacturacionCreate, ModoDetraccion } from "@/lib/types";
import { leerErrorApi, validarRuc } from "@/lib/preliminares";
import { Button, IconButton, ModalShell } from "@/components/ui";
import { Aviso, Campo, Segmentado, ayudaId, inputCls } from "./shared";

type Plazo = "mes_siguiente" | "dias";
type PlazoInternos = "igual" | "dias";

interface Estado {
  ruc: string;
  razon_social: string;
  direccion: string;
  plazo: Plazo;
  dias: string;
  plazoInternos: PlazoInternos;
  diasInternos: string;
  detraccion: ModoDetraccion;
}

function estadoInicial(
  cliente: ClienteFacturacion | null,
  inicial?: Partial<ClienteFacturacionCreate> | null,
): Estado {
  const c = cliente ?? inicial ?? {};
  return {
    ruc: c.ruc ?? "",
    razon_social: c.razon_social ?? "",
    direccion: c.direccion ?? "",
    plazo: c.dias_credito ? "dias" : "mes_siguiente",
    dias: c.dias_credito ? String(c.dias_credito) : "",
    plazoInternos: c.dias_credito_internos ? "dias" : "igual",
    diasInternos: c.dias_credito_internos ? String(c.dias_credito_internos) : "",
    detraccion: c.detraccion ?? "auto",
  };
}

function diasValidos(texto: string): boolean {
  const n = Number(texto);
  return /^\d+$/.test(texto.trim()) && n >= 1 && n <= 365;
}

export default function ClienteModal({
  open,
  cliente = null,
  inicial = null,
  onClose,
  onGuardado,
}: {
  open: boolean;
  /** Cliente a editar; sin él, es un alta. */
  cliente?: ClienteFacturacion | null;
  /** Datos para precargar un alta (p. ej. el cliente de una preliminar anterior). */
  inicial?: Partial<ClienteFacturacionCreate> | null;
  onClose: () => void;
  onGuardado?: (cliente: ClienteFacturacion) => void;
}) {
  const id = useId();
  const queryClient = useQueryClient();
  const [form, setForm] = useState<Estado>(() => estadoInicial(cliente, inicial));
  const [intentado, setIntentado] = useState(false);
  const [errorApi, setErrorApi] = useState<{ mensaje: string; campos: Record<string, string> } | null>(null);

  const ruc = validarRuc(form.ruc);
  const errores = useMemo(() => {
    const e: Record<string, string> = {};
    if (ruc.error) e.ruc = ruc.error;
    if (!form.razon_social.trim()) e.razon_social = "Escribe la razón social.";
    if (!form.direccion.trim()) e.direccion = "Escribe la dirección.";
    if (form.plazo === "dias" && !diasValidos(form.dias)) e.dias = "De 1 a 365 días.";
    if (form.plazoInternos === "dias" && !diasValidos(form.diasInternos)) e.diasInternos = "De 1 a 365 días.";
    return e;
  }, [form, ruc.error]);

  const guardar = useMutation({
    mutationFn: () => {
      const payload: ClienteFacturacionCreate = {
        ruc: form.ruc.trim(),
        razon_social: form.razon_social.trim(),
        direccion: form.direccion.trim(),
        dias_credito: form.plazo === "dias" ? Number(form.dias) : null,
        dias_credito_internos: form.plazoInternos === "dias" ? Number(form.diasInternos) : null,
        detraccion: form.detraccion,
      };
      return cliente
        ? api.updateClienteFacturacion(cliente.id, payload)
        : api.createClienteFacturacion(payload);
    },
    onSuccess: (guardado) => {
      queryClient.invalidateQueries({ queryKey: ["preliminares", "clientes"] });
      // El plazo y la detracción del cliente cambian el resumen de "Nueva preliminar".
      queryClient.invalidateQueries({ queryKey: ["preliminares", "calculo"] });
      onGuardado?.(guardado);
      onClose();
    },
    onError: (e) => {
      const err = leerErrorApi(e);
      if (err.estado === 409) {
        setErrorApi({ mensaje: "Ya tienes un cliente con ese RUC.", campos: { ruc: "Ya tienes un cliente con ese RUC." } });
      } else {
        setErrorApi({ mensaje: err.mensaje, campos: err.campos });
      }
    },
  });

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    setIntentado(true);
    setErrorApi(null);
    if (Object.keys(errores).length > 0) {
      const primero = Object.keys(errores)[0];
      document.getElementById(`${id}-${primero}`)?.focus();
      return;
    }
    // RUC repetido: se avisa sin ir al servidor (igual el backend lo rechaza con 409).
    const guardados = queryClient.getQueryData<ClienteFacturacion[]>(["preliminares", "clientes"]) ?? [];
    if (guardados.some((c) => c.ruc === form.ruc.trim() && c.id !== cliente?.id)) {
      setErrorApi({ mensaje: "Ya tienes un cliente con ese RUC.", campos: { ruc: "Ya tienes un cliente con ese RUC." } });
      document.getElementById(`${id}-ruc`)?.focus();
      return;
    }
    guardar.mutate();
  };

  const err = (campo: string) => (intentado ? errores[campo] : null) ?? errorApi?.campos[campo] ?? null;
  const set = <K extends keyof Estado>(k: K, v: Estado[K]) => {
    setForm((f) => ({ ...f, [k]: v }));
    setErrorApi(null);
  };

  return (
    <ModalShell open={open} onClose={onClose} zIndex={60} closeOnBackdrop={!guardar.isPending}>
      <form
        onSubmit={onSubmit}
        aria-labelledby={`${id}-titulo`}
        className="relative w-[560px] max-w-full max-h-[calc(100dvh-2rem)] flex flex-col bg-surface rounded-[18px] border border-line shadow-3 overflow-hidden"
        noValidate
      >
        <div className="px-5 sm:px-6 pt-5 pb-4 border-b border-line flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-8 h-8 rounded-md bg-info-bg text-brand grid place-items-center shrink-0 dark:text-brand-100">
              <UserPlus size={16} strokeWidth={2.3} aria-hidden />
            </div>
            <h2 id={`${id}-titulo`} className="m-0 text-[18px] font-bold text-ink tracking-tightest leading-tight">
              {cliente ? "Editar cliente" : "Nuevo cliente"}
            </h2>
          </div>
          <IconButton icon={<X size={16} />} onClick={onClose} ariaLabel="Cerrar" className="!w-8 !h-8 shrink-0" />
        </div>

        <div className="px-5 sm:px-6 py-5 overflow-y-auto flex flex-col gap-4">
          {errorApi && !errorApi.campos.ruc && <Aviso tipo="error">{errorApi.mensaje}</Aviso>}

          <Campo id={`${id}-ruc`} label="RUC" error={err("ruc")} aviso={ruc.aviso} hint="11 dígitos">
            <input
              id={`${id}-ruc`}
              value={form.ruc}
              onChange={(e) => set("ruc", e.target.value.replace(/\s+/g, ""))}
              inputMode="numeric"
              maxLength={11}
              autoComplete="off"
              autoFocus
              aria-invalid={!!err("ruc")}
              aria-describedby={ayudaId(`${id}-ruc`)}
              className={inputCls(err("ruc"), "font-mono tabular")}
            />
          </Campo>
          <Campo id={`${id}-razon_social`} label="Razón social" error={err("razon_social")}>
            <input
              id={`${id}-razon_social`}
              value={form.razon_social}
              onChange={(e) => set("razon_social", e.target.value)}
              maxLength={200}
              aria-invalid={!!err("razon_social")}
              aria-describedby={ayudaId(`${id}-razon_social`)}
              className={inputCls(err("razon_social"))}
              placeholder="Por ejemplo: AGRÍCOLA EJEMPLO S.A.C."
            />
          </Campo>
          <Campo
            id={`${id}-direccion`}
            label="Dirección"
            error={err("direccion")}
            hint="Como debe salir en la preliminar (con distrito y provincia si los quieres mostrar)."
          >
            <textarea
              id={`${id}-direccion`}
              value={form.direccion}
              onChange={(e) => set("direccion", e.target.value)}
              maxLength={300}
              rows={2}
              aria-invalid={!!err("direccion")}
              aria-describedby={ayudaId(`${id}-direccion`)}
              className={inputCls(err("direccion"), "resize-y")}
            />
          </Campo>

          <fieldset className="flex flex-col gap-2 min-w-0 border-0 p-0 m-0">
            <legend id={`${id}-plazo-titulo`} className="text-[10.5px] font-bold text-fg-3 uppercase tracking-[0.07em] mb-1.5">
              Plazo de crédito
            </legend>
            <Segmentado<Plazo>
              etiquetaId={`${id}-plazo-titulo`}
              valor={form.plazo}
              onChange={(v) => set("plazo", v)}
              opciones={[
                { valor: "mes_siguiente", etiqueta: "Mismo día del mes siguiente" },
                { valor: "dias", etiqueta: "Un número de días" },
              ]}
            />
            {form.plazo === "dias" ? (
              <Campo id={`${id}-dias`} label="Días de crédito" error={err("dias")} hint="Por ejemplo, 10 o 30.">
                <input
                  id={`${id}-dias`}
                  value={form.dias}
                  onChange={(e) => set("dias", e.target.value.replace(/\D/g, ""))}
                  inputMode="numeric"
                  maxLength={3}
                  aria-invalid={!!err("dias")}
                  aria-describedby={ayudaId(`${id}-dias`)}
                  className={inputCls(err("dias"), "font-mono tabular max-w-[140px]")}
                />
              </Campo>
            ) : (
              <p className="m-0 text-[12.5px] text-fg-3">Una preliminar del 31/08 vence el 30/09; una del 05/10, el 05/11.</p>
            )}
          </fieldset>

          <fieldset className="flex flex-col gap-2 min-w-0 border-0 p-0 m-0">
            <legend id={`${id}-internos-titulo`} className="text-[10.5px] font-bold text-fg-3 uppercase tracking-[0.07em] mb-1.5">
              Plazo de los viajes internos
            </legend>
            <Segmentado<PlazoInternos>
              etiquetaId={`${id}-internos-titulo`}
              valor={form.plazoInternos}
              onChange={(v) => set("plazoInternos", v)}
              opciones={[
                { valor: "igual", etiqueta: "El mismo plazo" },
                { valor: "dias", etiqueta: "Otro número de días" },
              ]}
            />
            {form.plazoInternos === "dias" && (
              <Campo id={`${id}-diasInternos`} label="Días de crédito (internos)" error={err("diasInternos")}>
                <input
                  id={`${id}-diasInternos`}
                  value={form.diasInternos}
                  onChange={(e) => set("diasInternos", e.target.value.replace(/\D/g, ""))}
                  inputMode="numeric"
                  maxLength={3}
                  aria-invalid={!!err("diasInternos")}
                  aria-describedby={ayudaId(`${id}-diasInternos`)}
                  className={inputCls(err("diasInternos"), "font-mono tabular max-w-[140px]")}
                />
              </Campo>
            )}
          </fieldset>

          <fieldset className="flex flex-col gap-2 min-w-0 border-0 p-0 m-0">
            <legend id={`${id}-det-titulo`} className="text-[10.5px] font-bold text-fg-3 uppercase tracking-[0.07em] mb-1.5">
              Detracción
            </legend>
            <Segmentado<ModoDetraccion>
              etiquetaId={`${id}-det-titulo`}
              valor={form.detraccion}
              onChange={(v) => set("detraccion", v)}
              opciones={[
                { valor: "auto", etiqueta: "Automática" },
                { valor: "si", etiqueta: "Siempre" },
                { valor: "no", etiqueta: "Nunca" },
              ]}
            />
            <p className="m-0 text-[12.5px] text-fg-3 leading-snug">
              Automática: solo si el total pasa de S/ 700. Usa "Siempre" para clientes que piden la
              detracción aunque el total sea menor.
            </p>
          </fieldset>
        </div>

        <div className="px-5 sm:px-6 py-4 border-t border-line flex flex-col-reverse sm:flex-row sm:justify-end gap-2">
          <Button variant="secondary" onClick={onClose} disabled={guardar.isPending}>
            Cancelar
          </Button>
          <Button
            type="submit"
            variant="primary"
            disabled={guardar.isPending}
            icon={guardar.isPending ? <Loader2 size={16} className="animate-spin" /> : <Save size={16} />}
          >
            {guardar.isPending ? "Guardando…" : cliente ? "Guardar cambios" : "Guardar cliente"}
          </Button>
        </div>
      </form>
    </ModalShell>
  );
}
