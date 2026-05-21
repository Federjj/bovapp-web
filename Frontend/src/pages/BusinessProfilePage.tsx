import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Building2,
  CheckCircle2,
  FileText,
  ImagePlus,
  Save,
  Trash2,
  Upload,
} from "lucide-react";
import { api } from "@/lib/api";
import type { BusinessProfile, BusinessProfileUpdate, RegimenTributario } from "@/lib/types";
import TopBar from "@/components/TopBar";
import { Button, Card } from "@/components/ui";

// Form state: igual al BusinessProfile pero con strings vacíos en vez de null para
// que los inputs sean controlados sin warnings.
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
  // Convertir strings vacíos a null para que el backend los borre del registro.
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

  // Cuando llegan los datos del server, llenamos el form
  useEffect(() => {
    if (profileQuery.data) {
      setForm(profileToForm(profileQuery.data));
    }
  }, [profileQuery.data]);

  const saveMutation = useMutation({
    mutationFn: (payload: BusinessProfileUpdate) => api.updateBusinessProfile(payload),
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
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["business-profile"] }),
  });

  const uploadLetterheadMutation = useMutation({
    mutationFn: (file: File) => api.uploadBusinessLetterhead(file),
    onSuccess: (data) => queryClient.setQueryData(["business-profile"], data),
    onError: (err: Error) => setErrorMsg(err.message),
  });

  const deleteLetterheadMutation = useMutation({
    mutationFn: () => api.deleteBusinessLetterhead(),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["business-profile"] }),
  });

  const onField = (k: keyof FormState) => (e: ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    setForm((prev) => ({ ...prev, [k]: e.target.value }));
  };

  const onSave = () => {
    setErrorMsg(null);
    // Validaciones livianas client-side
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
    e.target.value = ""; // permitir re-pick del mismo archivo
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
            {savedFlash && (
              <span className="inline-flex items-center gap-1.5 text-sm text-worked-strong font-semibold">
                <CheckCircle2 size={16} /> Guardado
              </span>
            )}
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

      <div className="flex-1 overflow-auto px-7 py-6">
        <div className="max-w-[920px] mx-auto flex flex-col gap-5">
          {/* Header con resumen y % de completitud */}
          <Card>
            <div className="flex items-center gap-4">
              <div className="w-14 h-14 rounded-full bg-brand-50 grid place-items-center text-brand">
                <Building2 size={26} />
              </div>
              <div className="flex-1 min-w-0">
                <div className="text-lg font-bold text-ink truncate">
                  {form.razon_social || "Tu empresa"}
                </div>
                <div className="text-[13px] text-fg-3">
                  Estos datos los usa el asistente cuando le pidas generar contratos,
                  facturas o cotizaciones con tu nombre y RUC.
                </div>
              </div>
              <CompletenessRing pct={completeness} />
            </div>
          </Card>

          {errorMsg && (
            <div className="bg-not-worked-bg border border-not-worked/30 text-not-worked-strong text-sm px-4 py-2.5 rounded-md flex items-center gap-2">
              {errorMsg}
              <button
                onClick={() => setErrorMsg(null)}
                className="ml-auto text-xs font-semibold hover:underline"
              >
                cerrar
              </button>
            </div>
          )}

          {/* ─── Identidad comercial ─── */}
          <Section title="Identidad comercial">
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
                className={inputCls}
              />
            </Field>
            <Field label="Régimen tributario">
              <select
                value={form.regimen_tributario}
                onChange={onField("regimen_tributario")}
                className={inputCls}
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

          {/* ─── Dirección ─── */}
          <Section title="Dirección fiscal">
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

          {/* ─── Contacto ─── */}
          <Section title="Contacto">
            <Field label="Teléfono">
              <input
                value={form.telefono}
                onChange={onField("telefono")}
                placeholder="+51 944 555 666"
                className={inputCls}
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

          {/* ─── Representante legal ─── */}
          <Section title="Representante legal">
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
                className={inputCls}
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

          {/* ─── Bancario ─── */}
          <Section title="Cuenta bancaria">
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
                className={inputCls}
              />
            </Field>
          </Section>

          {/* ─── Assets ─── */}
          <Section title="Assets visuales">
            {/* Logo */}
            <div className="col-span-2">
              <div className="text-[13px] font-semibold text-fg-2 mb-1.5">Logo</div>
              <div className="flex items-center gap-4">
                {profile?.has_logo ? (
                  <img
                    src={`${api.businessLogoUrl()}?cb=${profile ? "1" : "0"}`}
                    alt="Logo"
                    className="w-24 h-24 object-contain bg-bg-deep rounded-md border border-line"
                  />
                ) : (
                  <div className="w-24 h-24 grid place-items-center rounded-md border border-dashed border-line-2 text-fg-3">
                    <ImagePlus size={28} />
                  </div>
                )}
                <div className="flex flex-col gap-2">
                  <input
                    ref={logoInputRef}
                    type="file"
                    accept="image/png,image/jpeg,image/svg+xml,image/webp"
                    onChange={onLogoPick}
                    className="hidden"
                  />
                  <Button
                    variant="secondary"
                    icon={<Upload size={14} />}
                    onClick={() => logoInputRef.current?.click()}
                    disabled={uploadLogoMutation.isPending}
                  >
                    {profile?.has_logo ? "Cambiar logo" : "Subir logo"}
                  </Button>
                  {profile?.has_logo && (
                    <button
                      onClick={() => deleteLogoMutation.mutate()}
                      className="inline-flex items-center gap-1 text-xs text-not-worked-strong hover:underline"
                    >
                      <Trash2 size={12} /> Eliminar
                    </button>
                  )}
                  <span className="text-[11px] text-fg-3">PNG, JPG, SVG o WEBP · máx. 2 MB</span>
                </div>
              </div>
            </div>

            {/* Hoja membretada */}
            <div className="col-span-2 mt-4">
              <div className="text-[13px] font-semibold text-fg-2 mb-1.5">
                Hoja membretada
              </div>
              <div className="flex items-center gap-4">
                <div
                  className={`w-24 h-24 grid place-items-center rounded-md border ${
                    profile?.has_letterhead
                      ? "bg-brand-50 border-brand-200 text-brand"
                      : "border-dashed border-line-2 text-fg-3"
                  }`}
                >
                  <FileText size={28} />
                </div>
                <div className="flex flex-col gap-2">
                  <input
                    ref={letterheadInputRef}
                    type="file"
                    accept="application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                    onChange={onLetterheadPick}
                    className="hidden"
                  />
                  <Button
                    variant="secondary"
                    icon={<Upload size={14} />}
                    onClick={() => letterheadInputRef.current?.click()}
                    disabled={uploadLetterheadMutation.isPending}
                  >
                    {profile?.has_letterhead ? "Cambiar hoja" : "Subir hoja membretada"}
                  </Button>
                  {profile?.has_letterhead && (
                    <div className="flex items-center gap-2">
                      <a
                        href={api.businessLetterheadUrl()}
                        target="_blank"
                        rel="noreferrer"
                        className="text-xs text-brand hover:underline"
                      >
                        ver / descargar
                      </a>
                      <span className="text-fg-3">·</span>
                      <button
                        onClick={() => deleteLetterheadMutation.mutate()}
                        className="inline-flex items-center gap-1 text-xs text-not-worked-strong hover:underline"
                      >
                        <Trash2 size={12} /> Eliminar
                      </button>
                    </div>
                  )}
                  <span className="text-[11px] text-fg-3">PDF o DOCX · máx. 5 MB</span>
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
  "w-full px-3 py-2 text-sm bg-surface border border-line-2 rounded-md " +
  "text-fg-1 placeholder:text-fg-3 outline-none focus:border-brand " +
  "transition-colors";

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <Card>
      <div className="text-sm font-bold uppercase tracking-wider text-fg-3 mb-3">
        {title}
      </div>
      <div className="grid grid-cols-2 gap-x-4 gap-y-3">{children}</div>
    </Card>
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
    <div className={full ? "col-span-2" : ""}>
      <div className="flex items-baseline justify-between mb-1">
        <label className="text-[12px] font-semibold text-fg-2">{label}</label>
        {hint && <span className="text-[10px] text-fg-3">{hint}</span>}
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
  // Críticos pesan doble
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
  const dash = (pct / 100) * C;
  const color = pct >= 80 ? "stroke-worked" : pct >= 50 ? "stroke-brand" : "stroke-not-worked";
  return (
    <div className="relative w-16 h-16 flex-none">
      <svg width="64" height="64" viewBox="0 0 64 64" className="-rotate-90">
        <circle cx="32" cy="32" r={R} className="fill-none stroke-line-2" strokeWidth="6" />
        <circle
          cx="32"
          cy="32"
          r={R}
          className={`fill-none ${color} transition-all`}
          strokeWidth="6"
          strokeLinecap="round"
          strokeDasharray={`${dash} ${C}`}
        />
      </svg>
      <div className="absolute inset-0 grid place-items-center text-[12px] font-bold text-ink">
        {pct}%
      </div>
    </div>
  );
}
