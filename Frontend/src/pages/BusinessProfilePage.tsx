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
 */
import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import {
  AlertCircle,
  Building2,
  CheckCircle2,
  FileText,
  ImagePlus,
  Save,
  Trash2,
  Upload,
} from "lucide-react";
import { api } from "@/lib/api";
import type {
  BusinessProfile,
  BusinessProfileUpdate,
  RegimenTributario,
} from "@/lib/types";
import TopBar from "@/components/TopBar";
import { Button } from "@/components/ui";
import Tooltip from "@/components/Tooltip";

type FormState = {
  razon_social: string;
  ruc: string;
  giro_negocio: string;
  regimen_tributario: string;
  direccion: string;
  ciudad: string;
  provincia: string;
  telefono: string;
  email: string;
  rep_primer_nombre: string;
  rep_segundo_nombre: string;
  rep_tercer_nombre: string;
  rep_apellido_paterno: string;
  rep_apellido_materno: string;
  rep_dni: string;
  rep_cargo: string;
  cuenta_bancaria: string;
  cci: string;
};

const EMPTY: FormState = {
  razon_social: "",
  ruc: "",
  giro_negocio: "",
  regimen_tributario: "",
  direccion: "",
  ciudad: "",
  provincia: "",
  telefono: "",
  email: "",
  rep_primer_nombre: "",
  rep_segundo_nombre: "",
  rep_tercer_nombre: "",
  rep_apellido_paterno: "",
  rep_apellido_materno: "",
  rep_dni: "",
  rep_cargo: "",
  cuenta_bancaria: "",
  cci: "",
};

function profileToForm(p: BusinessProfile): FormState {
  return {
    razon_social: p.razon_social ?? "",
    ruc: p.ruc ?? "",
    giro_negocio: p.giro_negocio ?? "",
    regimen_tributario: p.regimen_tributario ?? "",
    direccion: p.direccion ?? "",
    ciudad: p.ciudad ?? "",
    provincia: p.provincia ?? "",
    telefono: p.telefono ?? "",
    email: p.email ?? "",
    rep_primer_nombre: p.rep_primer_nombre ?? "",
    rep_segundo_nombre: p.rep_segundo_nombre ?? "",
    rep_tercer_nombre: p.rep_tercer_nombre ?? "",
    rep_apellido_paterno: p.rep_apellido_paterno ?? "",
    rep_apellido_materno: p.rep_apellido_materno ?? "",
    rep_dni: p.rep_dni ?? "",
    rep_cargo: p.rep_cargo ?? "",
    cuenta_bancaria: p.cuenta_bancaria ?? "",
    cci: p.cci ?? "",
  };
}

function formToPayload(f: FormState): BusinessProfileUpdate {
  const normalize = (s: string): string | null => (s.trim() === "" ? null : s.trim());
  return {
    razon_social: normalize(f.razon_social),
    ruc: normalize(f.ruc),
    giro_negocio: normalize(f.giro_negocio),
    regimen_tributario: (normalize(f.regimen_tributario) as RegimenTributario) ?? null,
    direccion: normalize(f.direccion),
    ciudad: normalize(f.ciudad),
    provincia: normalize(f.provincia),
    telefono: normalize(f.telefono),
    email: normalize(f.email),
    rep_primer_nombre: normalize(f.rep_primer_nombre),
    rep_segundo_nombre: normalize(f.rep_segundo_nombre),
    rep_tercer_nombre: normalize(f.rep_tercer_nombre),
    rep_apellido_paterno: normalize(f.rep_apellido_paterno),
    rep_apellido_materno: normalize(f.rep_apellido_materno),
    rep_dni: normalize(f.rep_dni),
    rep_cargo: normalize(f.rep_cargo),
    cuenta_bancaria: normalize(f.cuenta_bancaria),
    cci: normalize(f.cci),
  };
}

export default function BusinessProfilePage() {
  const queryClient = useQueryClient();
  const [form, setForm] = useState<FormState>(EMPTY);
  const [savedFlash, setSavedFlash] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const logoInputRef = useRef<HTMLInputElement>(null);
  const letterheadInputRef = useRef<HTMLInputElement>(null);

  const profileQuery = useQuery({
    queryKey: ["business-profile"],
    queryFn: api.getBusinessProfile,
  });
  const regimenesQuery = useQuery({
    queryKey: ["regimenes"],
    queryFn: api.listRegimenes,
  });

  useEffect(() => {
    if (profileQuery.data) {
      setForm(profileToForm(profileQuery.data));
    }
  }, [profileQuery.data]);

  const saveMutation = useMutation({
    mutationFn: (payload: BusinessProfileUpdate) =>
      api.updateBusinessProfile(payload),
    onSuccess: (data) => {
      queryClient.setQueryData(["business-profile"], data);
      setForm(profileToForm(data));
      setSavedFlash(true);
      setErrorMsg(null);
      setTimeout(() => setSavedFlash(false), 2500);
    },
    onError: (err: Error) => {
      setErrorMsg(err.message);
    },
  });

  const uploadLogoMutation = useMutation({
    mutationFn: (file: File) => api.uploadBusinessLogo(file),
    onSuccess: (data) => queryClient.setQueryData(["business-profile"], data),
    onError: (err: Error) => setErrorMsg(err.message),
  });

  const deleteLogoMutation = useMutation({
    mutationFn: () => api.deleteBusinessLogo(),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ["business-profile"] }),
  });

  const uploadLetterheadMutation = useMutation({
    mutationFn: (file: File) => api.uploadBusinessLetterhead(file),
    onSuccess: (data) => queryClient.setQueryData(["business-profile"], data),
    onError: (err: Error) => setErrorMsg(err.message),
  });

  const deleteLetterheadMutation = useMutation({
    mutationFn: () => api.deleteBusinessLetterhead(),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ["business-profile"] }),
  });

  const onField =
    (k: keyof FormState) =>
    (e: ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
      setForm((prev) => ({ ...prev, [k]: e.target.value }));
    };

  const onSave = () => {
    setErrorMsg(null);
    if (form.ruc && form.ruc.length !== 11) {
      setErrorMsg("El RUC debe tener exactamente 11 dígitos.");
      return;
    }
    if (form.rep_dni && form.rep_dni.length !== 8) {
      setErrorMsg("El DNI debe tener exactamente 8 dígitos.");
      return;
    }
    if (form.cci && form.cci.length !== 20) {
      setErrorMsg("El CCI debe tener exactamente 20 dígitos.");
      return;
    }
    saveMutation.mutate(formToPayload(form));
  };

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
                placeholder="Transportes Ramiro E.I.R.L."
                className={inputCls}
              />
            </Field>
            <Field label="RUC" hint="11 dígitos">
              <input
                value={form.ruc}
                onChange={onField("ruc")}
                placeholder="20512345678"
                maxLength={11}
                inputMode="numeric"
                className={`${inputCls} font-mono tabular`}
              />
            </Field>
            <Field label="Régimen tributario">
              <select
                value={form.regimen_tributario}
                onChange={onField("regimen_tributario")}
                className={`${inputCls} cursor-pointer`}
              >
                <option value="">— Elegí uno —</option>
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
                placeholder="Av. España 1234"
                className={inputCls}
              />
            </Field>
            <Field label="Ciudad">
              <input
                value={form.ciudad}
                onChange={onField("ciudad")}
                placeholder="Trujillo"
                className={inputCls}
              />
            </Field>
            <Field label="Provincia">
              <input
                value={form.provincia}
                onChange={onField("provincia")}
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
                placeholder="+51 944 555 666"
                className={`${inputCls} font-mono tabular`}
              />
            </Field>
            <Field label="Email">
              <input
                type="email"
                value={form.email}
                onChange={onField("email")}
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
                className={inputCls}
              />
            </Field>
            <Field label="Segundo nombre">
              <input
                value={form.rep_segundo_nombre}
                onChange={onField("rep_segundo_nombre")}
                className={inputCls}
              />
            </Field>
            <Field label="Tercer nombre" hint="opcional">
              <input
                value={form.rep_tercer_nombre}
                onChange={onField("rep_tercer_nombre")}
                className={inputCls}
              />
            </Field>
            <Field label="Apellido paterno">
              <input
                value={form.rep_apellido_paterno}
                onChange={onField("rep_apellido_paterno")}
                className={inputCls}
              />
            </Field>
            <Field label="Apellido materno">
              <input
                value={form.rep_apellido_materno}
                onChange={onField("rep_apellido_materno")}
                className={inputCls}
              />
            </Field>
            <Field label="DNI" hint="8 dígitos">
              <input
                value={form.rep_dni}
                onChange={onField("rep_dni")}
                maxLength={8}
                inputMode="numeric"
                className={`${inputCls} font-mono tabular`}
              />
            </Field>
            <Field label="Cargo" full>
              <input
                value={form.rep_cargo}
                onChange={onField("rep_cargo")}
                placeholder="Titular Gerente"
                className={inputCls}
              />
            </Field>
          </Section>

          <Section title="Cuenta bancaria" index={4}>
            <Field label="Banco + número de cuenta" full>
              <input
                value={form.cuenta_bancaria}
                onChange={onField("cuenta_bancaria")}
                placeholder="BCP 191-12345678-0-90"
                className={inputCls}
              />
            </Field>
            <Field label="CCI" hint="20 dígitos">
              <input
                value={form.cci}
                onChange={onField("cci")}
                maxLength={20}
                inputMode="numeric"
                className={`${inputCls} font-mono tabular`}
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
  full,
  children,
}: {
  label: string;
  hint?: string;
  full?: boolean;
  children: React.ReactNode;
}) {
  return (
    <div className={full ? "sm:col-span-2" : ""}>
      <div className="flex items-baseline justify-between mb-1.5">
        <label className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.07em]">
          {label}
        </label>
        {hint && <span className="text-[10px] text-fg-3 italic">{hint}</span>}
      </div>
      {children}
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
