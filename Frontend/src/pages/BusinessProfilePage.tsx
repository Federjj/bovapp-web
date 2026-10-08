/** BusinessProfilePage (Fase 13.12 — rediseño).
 *
 * Formulario empresarial. Aplicado el lenguaje del rediseño:
 *  - Sections con rounded-[18px] + eyebrows consistentes [10px] tracking-[0.07em]
 *  - Inputs bg-bg-deep + focus-visible:ring-brand/25
 *  - Header hero con orb + CompletenessRing animado
 *  - Error con AlertCircle + AnimatePresence
 *  - Saved flash como toast pill animado
 *  - Assets section refinada (logo + letterhead) con hover states
 *  - Motion entrance staggered por section
 *  - Tooltips en acciones (delete logo / letterhead)
 *
 * Guardar manda solo lo que cambió (el PUT es un parche): un RUC, DNI o CCI
 * guardado que ya no pasa la validación (la anterior aceptaba, por ejemplo,
 * "099-100-000123456789", que tiene 18 dígitos) no impide guardar lo demás;
 * se avisa junto al campo. Los errores se muestran debajo de cada campo y,
 * al intentar guardar, el foco va al primero con error (el aviso de arriba
 * queda para los errores del servidor y se trae a la vista).
 */
import { useEffect, useMemo, useRef, useState, type ChangeEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import {
  AlertCircle,
  AlertTriangle,
  Building2,
  CheckCircle2,
  FileText,
  ImagePlus,
  Save,
  Trash2,
  Upload,
} from "lucide-react";
import { api, apiErrorMessage } from "@/lib/api";
import {
  CAMPOS_CON_DIGITOS,
  DIGITOS_CCI,
  DIGITOS_DNI,
  DIGITOS_RUC,
  FORM_PERFIL_VACIO,
  LARGOS_PERFIL,
  MAX_CARACTERES_CCI,
  avisosPerfil,
  cambiosPerfil,
  contadorCci,
  erroresPerfil,
  mezclarConServidor,
  perfilAForm,
  validarCci,
  type CampoConDigitos,
  type FormPerfil,
} from "@/lib/perfilNegocio";
import type { BusinessProfile, BusinessProfileUpdate } from "@/lib/types";
import TopBar from "@/components/TopBar";
import { Button } from "@/components/ui";
import Tooltip from "@/components/Tooltip";

/** id del input de RUC, DNI o CCI (para llevar el foco al primero con error). */
function idCampo(campo: CampoConDigitos): string {
  return `perfil-${campo}`;
}

/** id del aviso de error de arriba (errores del servidor o al subir archivos). */
const ID_AVISO_ERROR = "perfil-aviso-error";

/** id del error o aviso que va debajo de un campo (para `aria-describedby`). */
function mensajeId(id: string): string {
  return `${id}-mensaje`;
}

export default function BusinessProfilePage() {
  const queryClient = useQueryClient();
  const [form, setForm] = useState<FormPerfil>(FORM_PERFIL_VACIO);
  const [savedFlash, setSavedFlash] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  /** Ya intentó guardar: desde ahí los errores se muestran junto a cada campo. */
  const [intentado, setIntentado] = useState(false);
  const logoInputRef = useRef<HTMLInputElement>(null);
  const letterheadInputRef = useRef<HTMLInputElement>(null);
  /** Lo último que llegó del servidor, para mezclar una recarga con lo editado. */
  const previo = useRef<FormPerfil | null>(null);

  const profileQuery = useQuery({
    queryKey: ["business-profile"],
    queryFn: api.getBusinessProfile,
  });
  const regimenesQuery = useQuery({
    queryKey: ["regimenes"],
    queryFn: api.listRegimenes,
  });

  /** El perfil tal como está guardado: se compara con el formulario para
   *  mandar solo lo que cambió. */
  const original = useMemo(
    () => (profileQuery.data ? perfilAForm(profileQuery.data) : FORM_PERFIL_VACIO),
    [profileQuery.data],
  );

  useEffect(() => {
    if (!profileQuery.data) return;
    const nuevo = perfilAForm(profileQuery.data);
    const antes = previo.current;
    // Una recarga (al volver a la pestaña, al subir el logo) no pisa lo que el
    // usuario ya cambió y aún no guardó.
    setForm((f) => (antes === null ? nuevo : mezclarConServidor(f, antes, nuevo)));
    previo.current = nuevo;
  }, [profileQuery.data]);

  // Un error del servidor sale en el aviso de arriba: se trae a la vista,
  // porque quien guarda suele estar abajo (en "Datos bancarios").
  useEffect(() => {
    // Por id y no con `ref`: el aviso es hijo directo de AnimatePresence, que
    // con un `ref` ahí avisa en consola ("`ref` is not a prop").
    if (errorMsg) {
      document.getElementById(ID_AVISO_ERROR)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }
  }, [errorMsg]);

  const saveMutation = useMutation({
    mutationFn: (payload: BusinessProfileUpdate) =>
      api.updateBusinessProfile(payload),
    onSuccess: (data: BusinessProfile) => {
      queryClient.setQueryData(["business-profile"], data);
      // La razón social, el RUC y la dirección son también los datos del
      // emisor de las preliminares (Facturación > Mis datos).
      queryClient.invalidateQueries({ queryKey: ["preliminares", "emisor"] });
      queryClient.invalidateQueries({ queryKey: ["preliminares", "calculo"] });
      setForm(perfilAForm(data));
      setIntentado(false);
      setSavedFlash(true);
      setErrorMsg(null);
      setTimeout(() => setSavedFlash(false), 2500);
    },
    // Un 422 trae en `detail` el texto en español del backend (qué campo y
    // cuál es el máximo, o "Uno de los datos es demasiado largo...").
    onError: (err: Error) => {
      setErrorMsg(apiErrorMessage(err));
    },
  });

  const uploadLogoMutation = useMutation({
    mutationFn: (file: File) => api.uploadBusinessLogo(file),
    onSuccess: (data) => queryClient.setQueryData(["business-profile"], data),
    onError: (err: Error) => setErrorMsg(apiErrorMessage(err)),
  });

  const deleteLogoMutation = useMutation({
    mutationFn: () => api.deleteBusinessLogo(),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ["business-profile"] }),
  });

  const uploadLetterheadMutation = useMutation({
    mutationFn: (file: File) => api.uploadBusinessLetterhead(file),
    onSuccess: (data) => queryClient.setQueryData(["business-profile"], data),
    onError: (err: Error) => setErrorMsg(apiErrorMessage(err)),
  });

  const deleteLetterheadMutation = useMutation({
    mutationFn: () => api.deleteBusinessLetterhead(),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ["business-profile"] }),
  });

  const onField =
    (k: keyof FormPerfil) =>
    (e: ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
      setForm((prev) => ({ ...prev, [k]: e.target.value }));
    };

  // Mismas reglas y mensajes que el backend (RUC 11 dígitos, DNI 8, CCI 20),
  // solo en lo que el usuario cambió: lo demás no se manda.
  const errores = erroresPerfil(form, original);
  const avisos = avisosPerfil(form, original);
  const errorDe = (c: CampoConDigitos): string | null => (intentado ? errores[c] ?? null : null);

  const onSave = () => {
    setErrorMsg(null);
    setIntentado(true);
    const primero = CAMPOS_CON_DIGITOS.find((c) => errores[c]);
    if (primero) {
      const input = document.getElementById(idCampo(primero));
      input?.focus({ preventScroll: true });
      input?.scrollIntoView({ block: "center", behavior: "smooth" });
      return;
    }
    saveMutation.mutate(cambiosPerfil(form, original));
  };

  const cci = validarCci(form.cci);
  // El contador se pone en rojo cuando ya no puede ser válido (más de 20
  // dígitos o algo que no es número) o, tras intentar guardar, si no tiene 20.
  const cciMal =
    (!!cci.error && (cci.digitos > DIGITOS_CCI || /[^0-9\s-]/.test(form.cci))) || !!errorDe("cci");

  const onLogoPick = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) uploadLogoMutation.mutate(file);
    e.target.value = "";
  };
  const onLetterheadPick = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) uploadLetterheadMutation.mutate(file);
    e.target.value = "";
  };

  const profile = profileQuery.data;
  const completeness = profile ? computeCompleteness(profile) : 0;

  return (
    <>
      <TopBar
        eyebrow="Sección"
        title="Mi empresa"
        action={
          <div className="flex items-center gap-3">
            {/* Saved flash como toast pill animado */}
            <AnimatePresence>
              {savedFlash && (
                <motion.span
                  initial={{ opacity: 0, scale: 0.85, x: 8 }}
                  animate={{ opacity: 1, scale: 1, x: 0 }}
                  exit={{ opacity: 0, scale: 0.92, x: 8 }}
                  transition={{ duration: 0.22, ease: [0.2, 0.8, 0.2, 1] }}
                  className="inline-flex items-center gap-1.5 px-2.5 h-8 rounded-pill bg-worked-bg/70 text-worked-strong text-[12.5px] font-semibold shadow-glow-soft"
                >
                  <CheckCircle2 size={14} strokeWidth={2.4} /> Guardado
                </motion.span>
              )}
            </AnimatePresence>
            <Button
              variant="primary"
              icon={<Save size={16} />}
              onClick={onSave}
              disabled={saveMutation.isPending}
            >
              {saveMutation.isPending ? "Guardando…" : "Guardar cambios"}
            </Button>
          </div>
        }
      />

      <div className="flex-1 overflow-auto px-4 sm:px-6 lg:px-7 py-4 sm:py-6">
        <div className="max-w-[920px] mx-auto flex flex-col gap-4 sm:gap-5">
          {/* Header hero con summary y % de completitud */}
          <motion.div
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.32, ease: [0.2, 0.8, 0.2, 1] }}
            className="bg-surface rounded-[18px] border border-line shadow-1 p-5"
          >
            <div className="flex items-center gap-4">
              <div className="w-14 h-14 rounded-full bg-brand-50 border border-brand/15 grid place-items-center text-brand shrink-0">
                <Building2 size={26} strokeWidth={2.2} />
              </div>
              <div className="flex-1 min-w-0">
                <div className="text-[18px] font-bold text-ink tracking-tightest truncate">
                  {form.razon_social || "Tu empresa"}
                </div>
                <div className="text-[13px] text-fg-3 mt-1 leading-snug">
                  Estos datos los usa Sia cuando le pidas generar contratos,
                  facturas o cotizaciones con tu nombre y RUC.
                </div>
              </div>
              <CompletenessRing pct={completeness} />
            </div>
          </motion.div>

          {/* Error banner con AlertCircle */}
          <AnimatePresence>
            {errorMsg && (
              <motion.div
                id={ID_AVISO_ERROR}
                role="alert"
                initial={{ opacity: 0, y: -4 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -4 }}
                transition={{ duration: 0.2 }}
                className="flex items-start gap-2.5 px-4 py-3 rounded-md bg-not-worked-bg/60 border border-not-worked/30 text-[13px] text-not-worked-strong"
              >
                <AlertCircle size={16} className="shrink-0 mt-0.5" />
                <span className="flex-1 leading-snug">{errorMsg}</span>
                <button
                  onClick={() => setErrorMsg(null)}
                  className="pressable text-[12px] font-semibold hover:underline shrink-0"
                >
                  cerrar
                </button>
              </motion.div>
            )}
          </AnimatePresence>

          {/* ─── Sections ─── con stagger entrance */}
          <Section title="Identidad comercial" index={0}>
            <Field label="Razón social" full>
              <input
                value={form.razon_social}
                onChange={onField("razon_social")}
                maxLength={LARGOS_PERFIL.razon_social}
                placeholder="Transportes Ramiro E.I.R.L."
                className={inputCls}
              />
            </Field>
            <Field
              label="RUC"
              hint="11 dígitos"
              id={idCampo("ruc")}
              error={errorDe("ruc")}
              aviso={avisos.ruc}
            >
              <input
                id={idCampo("ruc")}
                value={form.ruc}
                onChange={onField("ruc")}
                placeholder="20512345678"
                maxLength={DIGITOS_RUC}
                inputMode="numeric"
                aria-invalid={!!errorDe("ruc")}
                aria-describedby={mensajeId(idCampo("ruc"))}
                className={`${inputCls} font-mono tabular ${errorDe("ruc") ? inputErrorCls : ""}`}
              />
            </Field>
            <Field label="Régimen tributario">
              <select
                value={form.regimen_tributario}
                onChange={onField("regimen_tributario")}
                className={`${inputCls} cursor-pointer`}
              >
                <option value="">— Elige uno —</option>
                {(regimenesQuery.data?.options ?? []).map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Giro del negocio" full>
              <input
                value={form.giro_negocio}
                onChange={onField("giro_negocio")}
                maxLength={LARGOS_PERFIL.giro_negocio}
                placeholder="Transporte interprovincial de pasajeros"
                className={inputCls}
              />
            </Field>
          </Section>

          <Section title="Dirección fiscal" index={1}>
            <Field label="Dirección" full>
              <input
                value={form.direccion}
                onChange={onField("direccion")}
                maxLength={LARGOS_PERFIL.direccion}
                placeholder="Av. España 1234"
                className={inputCls}
              />
            </Field>
            <Field label="Ciudad">
              <input
                value={form.ciudad}
                onChange={onField("ciudad")}
                maxLength={LARGOS_PERFIL.ciudad}
                placeholder="Trujillo"
                className={inputCls}
              />
            </Field>
            <Field label="Provincia">
              <input
                value={form.provincia}
                onChange={onField("provincia")}
                maxLength={LARGOS_PERFIL.provincia}
                placeholder="Trujillo"
                className={inputCls}
              />
            </Field>
          </Section>

          <Section title="Contacto" index={2}>
            <Field label="Teléfono">
              <input
                value={form.telefono}
                onChange={onField("telefono")}
                maxLength={LARGOS_PERFIL.telefono}
                placeholder="+51 944 555 666"
                className={`${inputCls} font-mono tabular`}
              />
            </Field>
            <Field label="Email">
              <input
                type="email"
                value={form.email}
                onChange={onField("email")}
                maxLength={LARGOS_PERFIL.email}
                placeholder="empresa@ejemplo.com"
                className={inputCls}
              />
            </Field>
          </Section>

          <Section title="Representante legal" index={3}>
            <Field label="Primer nombre">
              <input
                value={form.rep_primer_nombre}
                onChange={onField("rep_primer_nombre")}
                maxLength={LARGOS_PERFIL.rep_primer_nombre}
                className={inputCls}
              />
            </Field>
            <Field label="Segundo nombre">
              <input
                value={form.rep_segundo_nombre}
                onChange={onField("rep_segundo_nombre")}
                maxLength={LARGOS_PERFIL.rep_segundo_nombre}
                className={inputCls}
              />
            </Field>
            <Field label="Tercer nombre" hint="opcional">
              <input
                value={form.rep_tercer_nombre}
                onChange={onField("rep_tercer_nombre")}
                maxLength={LARGOS_PERFIL.rep_tercer_nombre}
                className={inputCls}
              />
            </Field>
            <Field label="Apellido paterno">
              <input
                value={form.rep_apellido_paterno}
                onChange={onField("rep_apellido_paterno")}
                maxLength={LARGOS_PERFIL.rep_apellido_paterno}
                className={inputCls}
              />
            </Field>
            <Field label="Apellido materno">
              <input
                value={form.rep_apellido_materno}
                onChange={onField("rep_apellido_materno")}
                maxLength={LARGOS_PERFIL.rep_apellido_materno}
                className={inputCls}
              />
            </Field>
            <Field
              label="DNI"
              hint="8 dígitos"
              id={idCampo("rep_dni")}
              error={errorDe("rep_dni")}
              aviso={avisos.rep_dni}
            >
              <input
                id={idCampo("rep_dni")}
                value={form.rep_dni}
                onChange={onField("rep_dni")}
                maxLength={DIGITOS_DNI}
                inputMode="numeric"
                aria-invalid={!!errorDe("rep_dni")}
                aria-describedby={mensajeId(idCampo("rep_dni"))}
                className={`${inputCls} font-mono tabular ${errorDe("rep_dni") ? inputErrorCls : ""}`}
              />
            </Field>
            <Field label="Cargo" full>
              <input
                value={form.rep_cargo}
                onChange={onField("rep_cargo")}
                maxLength={LARGOS_PERFIL.rep_cargo}
                placeholder="Titular Gerente"
                className={inputCls}
              />
            </Field>
          </Section>

          <Section title="Datos bancarios" index={4}>
            <Field
              label="Cuenta bancaria"
              full
              ayuda="Banco y número de cuenta, hasta 120 caracteres."
              ayudaId="perfil-cuenta-bancaria-ayuda"
            >
              <input
                value={form.cuenta_bancaria}
                onChange={onField("cuenta_bancaria")}
                maxLength={LARGOS_PERFIL.cuenta_bancaria}
                placeholder="BCP 191-12345678-0-90"
                aria-describedby="perfil-cuenta-bancaria-ayuda"
                className={inputCls}
              />
            </Field>
            <Field
              label="CCI"
              id={idCampo("cci")}
              error={errorDe("cci")}
              aviso={avisos.cci}
              hint={
                <span
                  id="perfil-cci-contador"
                  className={`font-mono tabular not-italic ${cciMal ? "text-not-worked-strong font-semibold" : ""}`}
                >
                  {form.cci.trim() ? contadorCci(form.cci) : `${DIGITOS_CCI} dígitos`}
                </span>
              }
              ayuda="Con o sin guiones o espacios: se guardan solo los 20 dígitos."
              ayudaId="perfil-cci-ayuda"
            >
              <input
                id={idCampo("cci")}
                value={form.cci}
                onChange={onField("cci")}
                maxLength={MAX_CARACTERES_CCI}
                inputMode="numeric"
                placeholder="002-191-123456789012-34"
                aria-invalid={cciMal}
                aria-describedby={`perfil-cci-contador ${mensajeId(idCampo("cci"))} perfil-cci-ayuda`}
                className={`${inputCls} font-mono tabular ${cciMal ? inputErrorCls : ""}`}
              />
            </Field>
          </Section>

          <Section title="Assets visuales" index={5}>
            {/* Logo */}
            <div className="sm:col-span-2">
              <div className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em] mb-2.5">
                Logo
              </div>
              <div className="flex flex-col items-start sm:flex-row sm:items-center gap-3 sm:gap-4">
                {profile?.has_logo ? (
                  <img
                    src={`${api.businessLogoUrl()}?cb=${profile ? "1" : "0"}`}
                    alt="Logo"
                    className="w-24 h-24 object-contain bg-bg-deep rounded-md border border-line-2"
                  />
                ) : (
                  <div className="w-24 h-24 grid place-items-center rounded-md border border-dashed border-line-2 text-fg-3 bg-bg-deep/40">
                    <ImagePlus size={26} strokeWidth={2.2} />
                  </div>
                )}
                <div className="flex flex-col gap-2 min-w-0 flex-1">
                  <input
                    ref={logoInputRef}
                    type="file"
                    accept="image/png,image/jpeg,image/svg+xml,image/webp"
                    onChange={onLogoPick}
                    className="hidden"
                  />
                  <div className="flex items-center gap-2">
                    <Button
                      variant="secondary"
                      icon={<Upload size={14} />}
                      onClick={() => logoInputRef.current?.click()}
                      disabled={uploadLogoMutation.isPending}
                    >
                      {profile?.has_logo ? "Cambiar logo" : "Subir logo"}
                    </Button>
                    {profile?.has_logo && (
                      <Tooltip label="Eliminar logo" side="top">
                        <button
                          onClick={() => deleteLogoMutation.mutate()}
                          className="pressable w-9 h-9 grid place-items-center rounded-md text-fg-3 hover:text-not-worked-strong hover:bg-not-worked-bg/40 transition-colors"
                          aria-label="Eliminar logo"
                        >
                          <Trash2 size={14} strokeWidth={2.2} />
                        </button>
                      </Tooltip>
                    )}
                  </div>
                  <span className="text-[11px] text-fg-3 leading-snug">
                    PNG, JPG, SVG o WEBP · máx. 2 MB
                  </span>
                </div>
              </div>
            </div>

            {/* Hoja membretada */}
            <div className="col-span-2 mt-2">
              <div className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em] mb-2.5">
                Hoja membretada
              </div>
              <div className="flex flex-col items-start sm:flex-row sm:items-center gap-3 sm:gap-4">
                <div
                  className={`w-24 h-24 grid place-items-center rounded-md border transition-colors ${
                    profile?.has_letterhead
                      ? "bg-brand-50 border-brand/15 text-brand"
                      : "bg-bg-deep/40 border-dashed border-line-2 text-fg-3"
                  }`}
                >
                  <FileText size={26} strokeWidth={2.2} />
                </div>
                <div className="flex flex-col gap-2 min-w-0 flex-1">
                  <input
                    ref={letterheadInputRef}
                    type="file"
                    accept="application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                    onChange={onLetterheadPick}
                    className="hidden"
                  />
                  <div className="flex items-center gap-2">
                    <Button
                      variant="secondary"
                      icon={<Upload size={14} />}
                      onClick={() => letterheadInputRef.current?.click()}
                      disabled={uploadLetterheadMutation.isPending}
                    >
                      {profile?.has_letterhead
                        ? "Cambiar hoja"
                        : "Subir hoja membretada"}
                    </Button>
                    {profile?.has_letterhead && (
                      <Tooltip label="Eliminar hoja" side="top">
                        <button
                          onClick={() => deleteLetterheadMutation.mutate()}
                          className="pressable w-9 h-9 grid place-items-center rounded-md text-fg-3 hover:text-not-worked-strong hover:bg-not-worked-bg/40 transition-colors"
                          aria-label="Eliminar hoja membretada"
                        >
                          <Trash2 size={14} strokeWidth={2.2} />
                        </button>
                      </Tooltip>
                    )}
                  </div>
                  {profile?.has_letterhead && (
                    <a
                      href={api.businessLetterheadUrl()}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1.5 px-2 py-1 -ml-2 rounded-md text-[12px] text-brand hover:bg-brand-50/60 transition-colors self-start font-semibold"
                    >
                      ver / descargar
                    </a>
                  )}
                  <span className="text-[11px] text-fg-3 leading-snug">
                    PDF o DOCX · máx. 5 MB
                  </span>
                </div>
              </div>
            </div>
          </Section>

          {/* Footer con botón guardar duplicado por comodidad */}
          <div className="flex justify-end mb-6">
            <Button
              variant="primary"
              icon={<Save size={16} />}
              onClick={onSave}
              disabled={saveMutation.isPending}
            >
              {saveMutation.isPending ? "Guardando…" : "Guardar cambios"}
            </Button>
          </div>
        </div>
      </div>
    </>
  );
}

// ─────────── Subcomponentes locales ───────────

const inputCls =
  "w-full px-3 py-2 text-[13.5px] bg-bg-deep border border-line-2 rounded-md " +
  "text-fg-1 placeholder:text-fg-3 outline-none transition-shadow " +
  "focus:border-brand focus-visible:ring-2 focus-visible:ring-brand/25";

/** Borde rojo de un campo con error (mismo tono que en "Facturación"). */
const inputErrorCls =
  "!border-not-worked focus:!border-not-worked focus-visible:!ring-[rgba(201,74,74,0.25)]";

function Section({
  title,
  children,
  index = 0,
}: {
  title: string;
  children: React.ReactNode;
  index?: number;
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{
        duration: 0.28,
        delay: Math.min(index * 0.04, 0.24),
        ease: [0.2, 0.8, 0.2, 1],
      }}
      className="bg-surface rounded-[18px] border border-line shadow-1 p-5"
    >
      <div className="text-[10px] font-bold uppercase tracking-[0.07em] text-fg-3 mb-3">
        {title}
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-3.5">{children}</div>
    </motion.div>
  );
}

function Field({
  label,
  hint,
  ayuda,
  ayudaId,
  full,
  id,
  error,
  aviso,
  children,
}: {
  label: string;
  /** Nota corta a la derecha de la etiqueta ("8 dígitos", contador del CCI). */
  hint?: React.ReactNode;
  /** Texto de ayuda debajo del campo (el input lo enlaza con `aria-describedby`). */
  ayuda?: string;
  ayudaId?: string;
  full?: boolean;
  /** id del input: la etiqueta lo nombra y el error/aviso usa `mensajeId(id)`. */
  id?: string;
  /** Error que impide guardar (en rojo, debajo del campo). */
  error?: string | null;
  /** Aviso que no impide guardar (p. ej. un dato guardado que ya no es válido). */
  aviso?: string | null;
  children: React.ReactNode;
}) {
  return (
    <div className={full ? "sm:col-span-2" : ""}>
      <div className="flex items-baseline justify-between gap-2 mb-1.5">
        <label
          htmlFor={id}
          className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em]"
        >
          {label}
        </label>
        {hint && <span className="text-[10px] text-fg-3 italic">{hint}</span>}
      </div>
      {children}
      {id && (
        <div id={mensajeId(id)} aria-live="polite">
          {error ? (
            <p className="mt-1 flex items-start gap-1.5 text-[12px] font-semibold text-not-worked-strong leading-snug">
              <AlertCircle size={13} className="shrink-0 mt-[1px]" aria-hidden />
              {error}
            </p>
          ) : aviso ? (
            <p className="mt-1 flex items-start gap-1.5 text-[12px] text-fg-2 leading-snug">
              <AlertTriangle size={13} className="shrink-0 mt-[1px] text-warn" aria-hidden />
              {aviso}
            </p>
          ) : null}
        </div>
      )}
      {ayuda && (
        <p id={ayudaId} className="mt-1 text-[11px] text-fg-3 leading-snug">
          {ayuda}
        </p>
      )}
    </div>
  );
}

function computeCompleteness(p: BusinessProfile): number {
  const critical: Array<keyof BusinessProfile> = [
    "razon_social",
    "ruc",
    "direccion",
    "telefono",
    "rep_primer_nombre",
    "rep_apellido_paterno",
    "rep_dni",
  ];
  const optional: Array<keyof BusinessProfile> = [
    "giro_negocio",
    "regimen_tributario",
    "ciudad",
    "provincia",
    "email",
    "rep_segundo_nombre",
    "rep_apellido_materno",
    "rep_cargo",
    "cuenta_bancaria",
    "cci",
  ];
  const criticalFilled = critical.filter((k) => !!p[k]).length;
  const optionalFilled = optional.filter((k) => !!p[k]).length;
  const assetsFilled = (p.has_logo ? 1 : 0) + (p.has_letterhead ? 1 : 0);
  const total = critical.length * 2 + optional.length + 2;
  const filled = criticalFilled * 2 + optionalFilled + assetsFilled;
  return Math.round((filled / total) * 100);
}

function CompletenessRing({ pct }: { pct: number }) {
  const R = 26;
  const C = 2 * Math.PI * R;
  // Animar el dash con motion: framer interpolará suavemente del 0 al valor real
  const dash = (pct / 100) * C;
  const color =
    pct >= 80
      ? "stroke-worked"
      : pct >= 50
        ? "stroke-brand"
        : "stroke-not-worked";
  const textColor =
    pct >= 80
      ? "text-worked-strong"
      : pct >= 50
        ? "text-brand"
        : "text-not-worked-strong";
  return (
    <div className="relative w-16 h-16 flex-none">
      <svg width="64" height="64" viewBox="0 0 64 64" className="-rotate-90">
        <circle
          cx="32"
          cy="32"
          r={R}
          className="fill-none stroke-line-2"
          strokeWidth="6"
        />
        <motion.circle
          cx="32"
          cy="32"
          r={R}
          className={`fill-none ${color}`}
          strokeWidth="6"
          strokeLinecap="round"
          initial={{ strokeDasharray: `0 ${C}` }}
          animate={{ strokeDasharray: `${dash} ${C}` }}
          transition={{ duration: 0.6, ease: [0.2, 0.8, 0.2, 1], delay: 0.1 }}
        />
      </svg>
      <div
        className={`absolute inset-0 grid place-items-center text-[12px] font-mono font-extrabold tabular ${textColor}`}
      >
        {pct}%
      </div>
    </div>
  );
}
