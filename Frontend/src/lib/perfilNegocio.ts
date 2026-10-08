/** Límites, validaciones y armado del guardado de "Mi empresa"
 * (`PUT /api/business/profile`).
 *
 * Los largos son los mismos que valida el backend (`largo_maximo` en
 * `api/business.py`): el de cada columna de `business_profiles` y, en lo que
 * también sale en las preliminares de factura (razón social, dirección,
 * ciudad y provincia), lo que entra en el PDF, que es lo mismo que admite
 * "Mis datos de facturación" (`LARGOS_EMISOR`). Si cambia una columna o el
 * PDF, hay que cambiar el número en los dos lados (lo comprueba
 * `tests/perfilNegocio.test.ts`).
 *
 * Los mensajes de RUC, DNI y CCI son los mismos que devuelve el backend en
 * el 422, así el usuario ve el mismo texto se valide donde se valide.
 *
 * El guardado manda solo lo que cambió respecto de lo último que llegó del
 * servidor (el PUT es un parche): un dato viejo que ya no pasa la validación
 * (por ejemplo, un CCI de 18 dígitos que aceptaba la validación anterior) no
 * impide guardar lo demás; se avisa junto al campo para que se corrija. */
import type { BusinessProfile, BusinessProfileUpdate } from "@/lib/types";

export const LARGOS_PERFIL = {
  razon_social: 200,
  giro_negocio: 255,
  direccion: 250,
  ciudad: 80,
  provincia: 80,
  telefono: 40,
  email: 255,
  rep_primer_nombre: 80,
  rep_segundo_nombre: 80,
  rep_tercer_nombre: 80,
  rep_apellido_paterno: 80,
  rep_apellido_materno: 80,
  rep_cargo: 120,
  cuenta_bancaria: 120,
} as const;

export type CampoConLargo = keyof typeof LARGOS_PERFIL;

/** Campos de "Mi empresa" que también se imprimen como emisor en las
 *  preliminares (campo del perfil -> campo del emisor; la ciudad es el distrito). */
export const CAMPOS_DEL_EMISOR = {
  razon_social: "razon_social",
  direccion: "direccion",
  ciudad: "distrito",
  provincia: "provincia",
} as const;

export const DIGITOS_RUC = 11;
export const DIGITOS_DNI = 8;
export const DIGITOS_CCI = 20;
/** Tope del campo CCI en la web: 20 dígitos con espacios o guiones de sobra. */
export const MAX_CARACTERES_CCI = 40;

// ───────────────────────────── formulario ─────────────────────────────

export const CAMPOS_PERFIL = [
  "razon_social",
  "ruc",
  "giro_negocio",
  "regimen_tributario",
  "direccion",
  "ciudad",
  "provincia",
  "telefono",
  "email",
  "rep_primer_nombre",
  "rep_segundo_nombre",
  "rep_tercer_nombre",
  "rep_apellido_paterno",
  "rep_apellido_materno",
  "rep_dni",
  "rep_cargo",
  "cuenta_bancaria",
  "cci",
] as const;

export type CampoPerfil = (typeof CAMPOS_PERFIL)[number];
/** Lo que hay escrito en cada campo del formulario. */
export type FormPerfil = Record<CampoPerfil, string>;

export const FORM_PERFIL_VACIO: FormPerfil = Object.fromEntries(
  CAMPOS_PERFIL.map((c) => [c, ""]),
) as FormPerfil;

export function perfilAForm(p: BusinessProfile): FormPerfil {
  return Object.fromEntries(CAMPOS_PERFIL.map((c) => [c, p[c] ?? ""])) as FormPerfil;
}

/** Lo que se manda de un campo: sin espacios en los extremos, vacío = null y
 *  el CCI válido solo con sus dígitos (el backend hace lo mismo). */
export function valorAEnviar(campo: CampoPerfil, texto: string): string | null {
  if (campo === "cci") {
    const cci = validarCci(texto);
    if (cci.valor) return cci.valor;
  }
  const limpio = texto.trim();
  return limpio === "" ? null : limpio;
}

/** Campos cuyo valor a enviar es distinto del que llegó del servidor. */
export function camposCambiados(form: FormPerfil, original: FormPerfil): CampoPerfil[] {
  return CAMPOS_PERFIL.filter((c) => valorAEnviar(c, form[c]) !== valorAEnviar(c, original[c]));
}

/** Cuerpo del PUT: solo lo que cambió (lo demás queda como está en el servidor). */
export function cambiosPerfil(form: FormPerfil, original: FormPerfil): BusinessProfileUpdate {
  // El régimen solo puede tener los valores del <select> (o vacío = null).
  return Object.fromEntries(
    camposCambiados(form, original).map((c) => [c, valorAEnviar(c, form[c])]),
  ) as BusinessProfileUpdate;
}

/** Nuevos datos del servidor (una recarga): lo que el usuario ya cambió se
 *  respeta; lo demás toma el valor nuevo. */
export function mezclarConServidor(form: FormPerfil, antes: FormPerfil, nuevo: FormPerfil): FormPerfil {
  return Object.fromEntries(
    CAMPOS_PERFIL.map((c) => [c, form[c] === antes[c] ? nuevo[c] : form[c]]),
  ) as FormPerfil;
}

// ───────────────────────────── CCI, RUC y DNI ─────────────────────────────

/** Dígitos 0-9 del CCI, sin espacios ni guiones ("002-191-..." -> "002191..."). */
export function limpiarCci(texto: string): string {
  return texto.replace(/[\s-]+/g, "");
}

export interface EstadoCci {
  /** Cantidad de dígitos escritos (sin contar espacios ni guiones). */
  digitos: number;
  /** Error para mostrar, o null si está vacío o es válido. */
  error: string | null;
  /** Lo que se guarda: los 20 dígitos, o null si está vacío. Solo es válido sin `error`. */
  valor: string | null;
}

const ERROR_CCI_SOLO_NUMEROS = "El CCI solo lleva números (20 dígitos), con o sin espacios o guiones.";

/** CCI: 20 dígitos, con o sin espacios y guiones. Vacío es válido (borra el
 *  valor); algo escrito sin ningún dígito ("---") es un error, no un borrado. */
export function validarCci(texto: string): EstadoCci {
  const limpio = limpiarCci(texto);
  const digitos = (limpio.match(/[0-9]/g) ?? []).length;
  if (!texto.trim()) return { digitos: 0, error: null, valor: null };
  if (!/^[0-9]+$/.test(limpio)) {
    return { digitos, error: ERROR_CCI_SOLO_NUMEROS, valor: null };
  }
  if (limpio.length !== DIGITOS_CCI) {
    return {
      digitos,
      error: `El CCI debe tener ${DIGITOS_CCI} dígitos (tiene ${limpio.length}).`,
      valor: null,
    };
  }
  return { digitos, error: null, valor: limpio };
}

/** Contador del CCI: "18/20 dígitos". */
export function contadorCci(texto: string): string {
  return `${validarCci(texto).digitos}/${DIGITOS_CCI} dígitos`;
}

/** RUC o DNI: exactamente `cantidad` dígitos (sin espacios en los extremos). Vacío es válido. */
export function validarDigitosExactos(texto: string, nombre: string, cantidad: number): string | null {
  const valor = texto.trim();
  if (!valor) return null;
  if (!/^[0-9]+$/.test(valor)) return `${nombre} solo lleva números (${cantidad} dígitos).`;
  if (valor.length !== cantidad) return `${nombre} debe tener ${cantidad} dígitos (tiene ${valor.length}).`;
  return null;
}

/** Campos con reglas propias, en el orden en que aparecen en la pantalla. */
export const CAMPOS_CON_DIGITOS = ["ruc", "rep_dni", "cci"] as const;
export type CampoConDigitos = (typeof CAMPOS_CON_DIGITOS)[number];

const REGLAS_DIGITOS: Record<CampoConDigitos, { nombre: string; cantidad: number }> = {
  ruc: { nombre: "El RUC", cantidad: DIGITOS_RUC },
  rep_dni: { nombre: "El DNI", cantidad: DIGITOS_DNI },
  cci: { nombre: "El CCI", cantidad: DIGITOS_CCI },
};

/** Error de RUC, DNI o CCI (mismo texto que el 422 del backend), o null. */
export function errorCampo(campo: CampoConDigitos, texto: string): string | null {
  if (campo === "cci") return validarCci(texto).error;
  const { nombre, cantidad } = REGLAS_DIGITOS[campo];
  return validarDigitosExactos(texto, nombre, cantidad);
}

/** Errores que impiden guardar: solo de lo que el usuario cambió (lo que no
 *  cambió no se manda). */
export function erroresPerfil(
  form: FormPerfil,
  original: FormPerfil,
): Partial<Record<CampoConDigitos, string>> {
  const cambiados = new Set(camposCambiados(form, original));
  const errores: Partial<Record<CampoConDigitos, string>> = {};
  for (const c of CAMPOS_CON_DIGITOS) {
    const error = cambiados.has(c) ? errorCampo(c, form[c]) : null;
    if (error) errores[c] = error;
  }
  return errores;
}

/** Aviso para un RUC, DNI o CCI que ya estaba guardado y no es válido (lo
 *  aceptaba la validación anterior). No impide guardar lo demás. */
export function avisoDatoGuardado(campo: CampoConDigitos, guardado: string): string | null {
  if (!guardado.trim() || !errorCampo(campo, guardado)) return null;
  const { nombre, cantidad } = REGLAS_DIGITOS[campo];
  const limpio = campo === "cci" ? limpiarCci(guardado) : guardado.trim();
  if (!/^[0-9]+$/.test(limpio)) {
    return `${nombre} guardado tiene caracteres que no son números: corrígelo o bórralo.`;
  }
  return `${nombre} guardado tiene ${limpio.length} dígitos y debe tener ${cantidad}: corrígelo o bórralo.`;
}

/** Avisos de los datos guardados que no son válidos y que el usuario aún no cambió. */
export function avisosPerfil(
  form: FormPerfil,
  original: FormPerfil,
): Partial<Record<CampoConDigitos, string>> {
  const cambiados = new Set(camposCambiados(form, original));
  const avisos: Partial<Record<CampoConDigitos, string>> = {};
  for (const c of CAMPOS_CON_DIGITOS) {
    const aviso = cambiados.has(c) ? null : avisoDatoGuardado(c, original[c]);
    if (aviso) avisos[c] = aviso;
  }
  return avisos;
}
