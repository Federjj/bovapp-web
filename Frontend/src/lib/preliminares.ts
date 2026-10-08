/**
 * Lógica pura de la pantalla "Facturación" (preliminares de factura).
 *
 * Sin React ni red: arma la solicitud para el backend desde el formulario,
 * valida lo que se puede revisar antes de enviar (RUC, montos, fechas,
 * semanas seguidas), da formato a lo que devuelve el backend y reconstruye el
 * formulario desde una preliminar guardada ("Usar como base").
 *
 * Regla: la web NUNCA calcula montos (IGV, total, detracción, neto, cuotas ni
 * monto en letras). Solo muestra los textos decimales que devuelve el backend;
 * por eso los formatos trabajan sobre el texto y no con números de coma
 * flotante. Las fechas sí se calculan aquí (semanas ISO), solo para elegir
 * y mostrar el rango que se pide.
 */
import type {
  Bus,
  ClienteFacturacion,
  ClienteFacturacionCreate,
  DesdeCalendarioSolicitud,
  EmisorFacturacion,
  FormaPago,
  FormatoPreliminar,
  IngresoIncluido,
  ModoDetraccion,
  PreliminarDetalle,
  PreliminarSolicitud,
  TipoServicio,
} from "./types";
import { DIGITOS_RUC, validarDigitosExactos } from "./perfilNegocio";

const DIA_MS = 86_400_000;
const NBSP = " ";

// ───────────────────────────── fechas y semanas ISO ─────────────────────────────

/** Semana ISO 8601 (lunes a domingo). `anio` es el año ISO, no el del calendario. */
export interface SemanaIso {
  anio: number;
  semana: number;
}

/** Semanas seguidas que acepta el backend como máximo en un pedido por semanas. */
export const MAX_SEMANAS = 6;
/** Días que puede abarcar un rango como máximo (igual que el backend). */
export const MAX_DIAS_RANGO = 400;

function pad2(n: number): string {
  return String(n).padStart(2, "0");
}

/** "AAAA-MM-DD" -> milisegundos UTC de ese día (sin zona horaria de por medio). */
function aUtc(iso: string): number {
  const [a, m, d] = iso.split("-").map(Number);
  return Date.UTC(a, m - 1, d);
}

function deUtc(ms: number): string {
  const d = new Date(ms);
  return `${d.getUTCFullYear()}-${pad2(d.getUTCMonth() + 1)}-${pad2(d.getUTCDate())}`;
}

/** ¿Es una fecha "AAAA-MM-DD" válida? */
export function esFechaIso(texto: string | null | undefined): texto is string {
  if (!texto || !/^\d{4}-\d{2}-\d{2}$/.test(texto)) return false;
  return deUtc(aUtc(texto)) === texto;
}

/** Fecha local de hoy como "AAAA-MM-DD" (los usuarios están en Lima). */
export function hoyIso(ahora: Date = new Date()): string {
  return `${ahora.getFullYear()}-${pad2(ahora.getMonth() + 1)}-${pad2(ahora.getDate())}`;
}

export function sumarDias(iso: string, dias: number): string {
  return deUtc(aUtc(iso) + dias * DIA_MS);
}

/** Días entre dos fechas (b - a). */
export function diasEntre(a: string, b: string): number {
  return Math.round((aUtc(b) - aUtc(a)) / DIA_MS);
}

/** Día de la semana: 0 = lunes ... 6 = domingo. */
export function diaSemana(iso: string): number {
  return (new Date(aUtc(iso)).getUTCDay() + 6) % 7;
}

/** Semana ISO de una fecha (regla del jueves). */
export function semanaDeFecha(iso: string): SemanaIso {
  const ms = aUtc(iso);
  const jueves = ms + (3 - diaSemana(iso)) * DIA_MS;
  const anio = new Date(jueves).getUTCFullYear();
  const semana = Math.floor((jueves - Date.UTC(anio, 0, 1)) / DIA_MS / 7) + 1;
  return { anio, semana };
}

/** Lunes de una semana ISO. */
export function lunesDeSemana(s: SemanaIso): string {
  const cuatroEnero = Date.UTC(s.anio, 0, 4);
  const diaCuatro = (new Date(cuatroEnero).getUTCDay() + 6) % 7;
  return deUtc(cuatroEnero - diaCuatro * DIA_MS + (s.semana - 1) * 7 * DIA_MS);
}

export function domingoDeSemana(s: SemanaIso): string {
  return sumarDias(lunesDeSemana(s), 6);
}

/** Semanas que tiene un año ISO (52 o 53). */
export function semanasDelAnio(anio: number): number {
  return semanaDeFecha(`${anio}-12-28`).semana;
}

export function claveSemana(s: SemanaIso): string {
  return `${s.anio}-${pad2(s.semana)}`;
}

/** Ordena por fecha y quita repetidas. */
export function ordenarSemanas(lista: SemanaIso[]): SemanaIso[] {
  const unicas = new Map<string, SemanaIso>();
  for (const s of lista) unicas.set(claveSemana(s), s);
  return [...unicas.values()].sort((a, b) => aUtc(lunesDeSemana(a)) - aUtc(lunesDeSemana(b)));
}

/** ¿Son semanas seguidas? (pueden cruzar el año: 53 de 2026 y 1 de 2027). */
export function sonSeguidas(lista: SemanaIso[]): boolean {
  const orden = ordenarSemanas(lista);
  for (let i = 1; i < orden.length; i++) {
    if (diasEntre(lunesDeSemana(orden[i - 1]), lunesDeSemana(orden[i])) !== 7) return false;
  }
  return true;
}

/** Las últimas `cantidad` semanas hasta la de `hoy` (de la más antigua a la actual). */
export function semanasRecientes(hoy: string, cantidad = 8): SemanaIso[] {
  const lunes = lunesDeSemana(semanaDeFecha(hoy));
  const lista: SemanaIso[] = [];
  for (let i = cantidad - 1; i >= 0; i--) lista.push(semanaDeFecha(sumarDias(lunes, -7 * i)));
  return lista;
}

/** La semana anterior a la de `hoy` (la que se suele facturar). */
export function semanaAnterior(hoy: string): SemanaIso {
  return semanaDeFecha(sumarDias(hoy, -7));
}

/** [29, 30] -> "29 y 30"; [28, 29, 30] -> "28, 29 y 30". */
export function textoListaNumeros(numeros: Array<number | string>): string {
  const partes = numeros.map(String);
  if (partes.length <= 1) return partes[0] ?? "";
  return `${partes.slice(0, -1).join(", ")} y ${partes[partes.length - 1]}`;
}

/** "semana 30 de 2026", "semanas 29 y 30 de 2026", "semanas 53 de 2026 y 1 de 2027". */
export function textoSemanas(lista: SemanaIso[]): string {
  const orden = ordenarSemanas(lista);
  if (orden.length === 0) return "";
  const anios = new Set(orden.map((s) => s.anio));
  const palabra = orden.length === 1 ? "semana" : "semanas";
  if (anios.size === 1) {
    return `${palabra} ${textoListaNumeros(orden.map((s) => s.semana))} de ${orden[0].anio}`;
  }
  return `${palabra} ${textoListaNumeros(orden.map((s) => `${s.semana} de ${s.anio}`))}`;
}

/** "2026-07-13" -> "13/07/2026". */
export function fechaCorta(iso: string | null | undefined): string {
  if (!iso) return "";
  const [a, m, d] = iso.slice(0, 10).split("-");
  return `${d}/${m}/${a}`;
}

/** "2026-07-13" -> "13/07". */
export function fechaSinAnio(iso: string): string {
  const [, m, d] = iso.split("-");
  return `${d}/${m}`;
}

// ───────────────────────────── montos (solo formato) ─────────────────────────────

/**
 * Da formato a un monto que viene del backend como texto decimal, sin pasarlo
 * por números de coma flotante: "16380" -> "16,380.00", "1234.5" -> "1,234.50".
 * No redondea: los decimales que sobran se conservan ("490.125" -> "490.125").
 */
export function montoTexto(valor: string | number | null | undefined): string {
  if (valor === null || valor === undefined || valor === "") return "0.00";
  const texto = String(valor).trim();
  const m = /^(-?)(\d*)(?:\.(\d*))?$/.exec(texto);
  if (!m) return texto;
  const [, signo, entero, fraccion = ""] = m;
  const miles = (entero.replace(/^0+(?=\d)/, "") || "0").replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const decimales = fraccion.length >= 2 ? fraccion : fraccion.padEnd(2, "0");
  return `${signo}${miles}.${decimales}`;
}

/** "16380.00" -> "S/ 16,380.00" (con espacio duro, como en el resto de la app). */
export function soles(valor: string | number | null | undefined): string {
  return `S/${NBSP}${montoTexto(valor)}`;
}

/** "18.00" -> "18 %"; "10" -> "10 %"; "18.50" -> "18.5 %". */
export function porcentajeTexto(valor: string | number): string {
  let texto = String(valor).trim();
  if (texto.includes(".")) texto = texto.replace(/0+$/, "").replace(/\.$/, "");
  return `${texto}${NBSP}%`;
}

/**
 * Normaliza un monto escrito por el usuario a texto decimal ("16380.50").
 * Acepta comas de miles bien puestas ("16,380.50") y el prefijo "S/". Un
 * texto con coma decimal o punto de miles ("8.640,00", "8,64") es ambiguo y
 * devuelve null, igual que el backend con Sia.
 */
export function normalizarMonto(texto: string | null | undefined): string | null {
  if (!texto) return null;
  const limpio = texto.replace(/^\s*S\/\s*/i, "").replace(/\s+/g, "");
  if (/^\d+(\.\d+)?$/.test(limpio)) return limpio;
  if (/^\d{1,3}(,\d{3})+(\.\d+)?$/.test(limpio)) return limpio.replace(/,/g, "");
  return null;
}

function decimalesDe(normalizado: string): number {
  return normalizado.includes(".") ? normalizado.split(".")[1].length : 0;
}

function esCero(normalizado: string): boolean {
  return /^0*(\.0*)?$/.test(normalizado);
}

/** Error de un monto escrito a mano (o null si está bien). */
export function validarMonto(
  texto: string,
  opciones: { maxDecimales?: number; obligatorio?: boolean; nombre?: string } = {},
): string | null {
  const { maxDecimales = 2, obligatorio = true, nombre = "el monto" } = opciones;
  if (!texto.trim()) return obligatorio ? `Escribe ${nombre}.` : null;
  const normalizado = normalizarMonto(texto);
  if (normalizado === null) {
    return "Escribe solo números, con punto para los decimales (por ejemplo 8640.50).";
  }
  if (esCero(normalizado)) return "Debe ser mayor que 0.";
  if (decimalesDe(normalizado) > maxDecimales) {
    return maxDecimales === 2 ? "Como máximo 2 decimales (céntimos)." : `Como máximo ${maxDecimales} decimales.`;
  }
  if (normalizado.split(".")[0].replace(/^0+/, "").length > 10) return "Es un monto demasiado grande.";
  return null;
}

// ───────────────────────────── RUC y cuenta ─────────────────────────────

/** Largos máximos de "Mis datos de facturación": los de `EmisorActualizar` del
 *  backend (que son los que entran en el PDF). La razón social, la dirección,
 *  la provincia y el distrito se guardan en "Mi empresa", que admite lo mismo
 *  en esos campos (`LARGOS_PERFIL`; lo comprueba `tests/perfilNegocio.test.ts`). */
export const LARGOS_EMISOR = {
  razon_social: 200,
  direccion: 250,
  urbanizacion: 120,
  departamento: 80,
  provincia: 80,
  distrito: 80,
  establecimiento: 300,
  cuenta_detracciones: 30,
} as const;

const PESOS_RUC = [5, 4, 3, 2, 7, 6, 5, 4, 3, 2];

/** Dígito verificador del RUC (módulo 11 de SUNAT) a partir de los 10 primeros dígitos. */
export function digitoVerificadorRuc(diez: string): number {
  const suma = PESOS_RUC.reduce((acc, peso, i) => acc + peso * Number(diez[i]), 0);
  const resto = 11 - (suma % 11);
  return resto === 10 ? 0 : resto === 11 ? 1 : resto;
}

/**
 * Revisa un RUC. `error` bloquea (no tiene 11 dígitos); `aviso` solo advierte
 * (prefijo raro o dígito verificador que no coincide: casi siempre un error
 * de tipeo, pero el backend lo acepta).
 */
export function validarRuc(ruc: string): { error: string | null; aviso: string | null } {
  const limpio = ruc.trim();
  if (!limpio) return { error: "Escribe el RUC.", aviso: null };
  // Mismo texto que "Mi empresa" y que el backend ("... (tiene 10).").
  const error = validarDigitosExactos(limpio, "El RUC", DIGITOS_RUC);
  if (error) return { error, aviso: null };
  if (!["10", "15", "16", "17", "20"].includes(limpio.slice(0, 2))) {
    return { error: null, aviso: "Los RUC empiezan con 10, 15, 16, 17 o 20: revisa que esté bien escrito." };
  }
  if (digitoVerificadorRuc(limpio.slice(0, 10)) !== Number(limpio[10])) {
    return {
      error: null,
      aviso: "El último dígito no coincide con el verificador de SUNAT: revisa que esté bien escrito.",
    };
  }
  return { error: null, aviso: null };
}

/** Cantidad de caracteres como la cuenta el backend (puntos de código, sin
 *  los espacios de los extremos), no unidades UTF-16. */
export function largoTexto(texto: string): number {
  return [...texto.trim()].length;
}

/** Aviso para un dato del emisor más largo de lo que entra en la preliminar
 *  (guardado desde "Mi empresa" antes de que los topes coincidieran). */
export function avisoLargo(texto: string, maximo: number): string | null {
  const largo = largoTexto(texto);
  return largo > maximo
    ? `Tiene ${largo} caracteres y en la preliminar caben ${maximo}: acórtalo.`
    : null;
}

/** Cuenta de detracciones del Banco de la Nación: 11 dígitos, con o sin guiones. Vacía = sin error. */
export function validarCuentaDetracciones(cuenta: string): string | null {
  const limpia = cuenta.replace(/\s+/g, "");
  if (!limpia) return null;
  if (!/^\d+(-\d+)*$/.test(limpia) || limpia.replace(/-/g, "").length !== 11) {
    return "La cuenta de detracciones del Banco de la Nación tiene 11 dígitos (por ejemplo 00-123-456789). No es el CCI de 20 dígitos.";
  }
  return null;
}

// ───────────────────────────── textos de catálogo ─────────────────────────────

export const ETIQUETA_DETRACCION: Record<ModoDetraccion, string> = {
  auto: "Automática (si el total pasa de S/ 700)",
  si: "Siempre",
  no: "Nunca",
};

/** Para usar dentro de una frase ("Este cliente: siempre."). */
export const FRASE_DETRACCION: Record<ModoDetraccion, string> = {
  auto: "automática (si el total pasa de S/ 700)",
  si: "siempre",
  no: "nunca",
};

export const ETIQUETA_ORIGEN: Record<string, string> = {
  manual: "A mano",
  calendario: "Calendario",
  sia: "Sia",
};

export const ETIQUETA_FORMATO: Record<FormatoPreliminar, string> = {
  preliminar_sunat: "Preliminar SUNAT",
  factura_sunat: "Como la factura",
};

export const ETIQUETA_TIPO: Record<TipoServicio, string> = {
  principales: "Viajes principales",
  internos: "Viajes internos",
};

/** Plazo de crédito: null = el mismo día del mes siguiente. */
export function textoPlazo(dias: number | null | undefined): string {
  if (dias === null || dias === undefined) return "El mismo día del mes siguiente";
  return dias === 1 ? "A 1 día" : `A ${dias} días`;
}

const NOMBRE_FALTANTE: Record<string, string> = {
  razon_social: "razón social",
  ruc: "RUC",
  direccion: "dirección fiscal",
  cuenta_detracciones: "cuenta de detracciones del Banco de la Nación",
};

/** ["razon_social", "ruc"] -> "razón social y RUC". */
export function textoFaltantes(faltantes: string[]): string {
  return textoListaNumeros(faltantes.map((f) => NOMBRE_FALTANTE[f] ?? f));
}

/** Cómo se imprime el emisor en la preliminar (mismo armado que el backend). */
export function lineasEmisor(e: Partial<EmisorFacturacion>): {
  direccion: string;
  ubicacion: string;
  establecimiento: string;
} {
  const limpio = (v: string | null | undefined) => (v ?? "").trim();
  const direccion = [limpio(e.direccion), limpio(e.urbanizacion)].filter(Boolean).join(" ");
  const partes = [limpio(e.departamento), limpio(e.provincia), limpio(e.distrito)].filter(Boolean);
  const base = [limpio(e.direccion), limpio(e.urbanizacion)].filter(Boolean).join("-");
  const establecimiento =
    limpio(e.establecimiento) || [base, partes.join("-")].filter(Boolean).join(" ");
  return { direccion, ubicacion: partes.join(" - "), establecimiento };
}

// ───────────────────────────── descripción del calendario ─────────────────────────────

export interface DescripcionCalendario {
  tipo: TipoServicio;
  semanas: number[];
  desde: string;
  hasta: string;
  placas: string[];
  monto: string;
}

const RE_DESCRIPCION =
  /^POR LA PRESTACI[OÓ]N DEL SERVICIO DE TRANSPORTE DE TRABAJADORES EN LAS? SEMANAS? ([\d, Y]+) \(DESDE EL (\d{2})\/(\d{2})\/(\d{4}) HASTA EL (\d{2})\/(\d{2})\/(\d{4})\), EN LAS? UNIDAD(?:ES)? (\S+) CORRESPONDIENTE AL (SERVICIO PRINCIPAL|SERVICIO DE VIAJES INTERNOS) POR S\/([\d,]+\.\d{2})$/;

/** Lee la descripción que arma el backend desde el calendario (o null si es otra). */
export function leerDescripcionCalendario(texto: string): DescripcionCalendario | null {
  const m = RE_DESCRIPCION.exec((texto ?? "").trim());
  if (!m) return null;
  const semanas = (m[1].match(/\d+/g) ?? []).map(Number);
  if (semanas.length === 0) return null;
  return {
    tipo: m[9] === "SERVICIO PRINCIPAL" ? "principales" : "internos",
    semanas,
    desde: `${m[4]}-${m[3]}-${m[2]}`,
    hasta: `${m[7]}-${m[6]}-${m[5]}`,
    placas: m[8].split("/").filter(Boolean),
    monto: m[10].replace(/,/g, ""),
  };
}

/** Resumen corto para el historial: tipo y semanas, o el inicio de la descripción. */
export function resumenPreliminar(descripcion: string, largo = 90): string {
  const leida = leerDescripcionCalendario(descripcion);
  if (leida) {
    const palabra = leida.semanas.length === 1 ? "semana" : "semanas";
    return `${ETIQUETA_TIPO[leida.tipo]} · ${palabra} ${textoListaNumeros(leida.semanas)}`;
  }
  const texto = (descripcion ?? "").replace(/\s+/g, " ").trim();
  return texto.length > largo ? `${texto.slice(0, largo - 1).trimEnd()}…` : texto;
}

// ───────────────────────────── formulario ─────────────────────────────

export type OrigenForm = "calendario" | "manual";
export type ModoRango = "semanas" | "fechas";
/** cliente = el plazo guardado del cliente; mes_siguiente = el mismo día del mes siguiente. */
export type ModoVencimiento = "cliente" | "mes_siguiente" | "dias" | "fecha";
export type DetraccionForm = "cliente" | "si" | "no";

export interface ItemForm {
  /** Clave estable para React (no se envía). */
  clave: string;
  descripcion: string;
  cantidad: string;
  unidad: string;
  valor_unitario: string;
}

export interface FormPreliminar {
  clienteId: number | null;
  origen: OrigenForm;
  // Desde el calendario
  tipo: TipoServicio;
  modoRango: ModoRango;
  semanas: SemanaIso[];
  /** Con semanas: extremos fijados a mano ("" = sin fijar). */
  desdeFijo: string;
  hastaFijo: string;
  /** Por fechas. */
  desde: string;
  hasta: string;
  todosLosBuses: boolean;
  busIds: number[];
  /** Ingresos extra que no son de este cliente (solo viajes internos). */
  excluirIngresos: number[];
  /** Valor de venta sin IGV escrito a mano ("" = el del calendario). */
  monto: string;
  /** null = la descripción automática del backend. */
  descripcion: string | null;
  // Escribir a mano
  items: ItemForm[];
  // Condiciones
  fechaEmision: string;
  formaPago: FormaPago;
  vencimiento: ModoVencimiento;
  diasCredito: string;
  fechaVencimiento: string;
  detraccion: DetraccionForm;
  observacion: string;
  formato: FormatoPreliminar;
}

/** Prefijo distinto en cada carga de la página: un borrador recuperado de la
 *  sesión trae las claves de la carga anterior y las nuevas no deben repetirlas. */
const PREFIJO_ITEMS = Math.random().toString(36).slice(2, 8);
let contadorItems = 0;

export function itemVacio(): ItemForm {
  contadorItems += 1;
  return {
    clave: `item-${PREFIJO_ITEMS}-${contadorItems}`,
    descripcion: "",
    cantidad: "1",
    unidad: "UNIDAD",
    valor_unitario: "",
  };
}

export function formularioInicial(hoy: string): FormPreliminar {
  return {
    clienteId: null,
    origen: "calendario",
    tipo: "principales",
    modoRango: "semanas",
    semanas: [semanaAnterior(hoy)],
    desdeFijo: "",
    hastaFijo: "",
    desde: "",
    hasta: "",
    todosLosBuses: true,
    busIds: [],
    excluirIngresos: [],
    monto: "",
    descripcion: null,
    items: [itemVacio()],
    fechaEmision: hoy,
    formaPago: "credito",
    vencimiento: "cliente",
    diasCredito: "",
    fechaVencimiento: "",
    detraccion: "cliente",
    observacion: "",
    formato: "preliminar_sunat",
  };
}

/** Errores del formulario por campo ("cliente", "semanas", "items.0.valor_unitario", ...). */
export type ErroresForm = Record<string, string>;

export type Solicitud =
  | { tipo: "calendario"; payload: DesdeCalendarioSolicitud }
  | { tipo: "manual"; payload: PreliminarSolicitud };

export interface ContextoSolicitud {
  buses?: Bus[];
  /** Ingresos extra ya vistos (por id), para saber si una exclusión sigue en el rango. */
  ingresosConocidos?: Record<number, IngresoIncluido>;
}

const MAX_OBSERVACION = 500;
const MAX_DESCRIPCION = 2000;

/** Ventana de fechas donde el backend busca los movimientos (para las exclusiones). */
export function ventanaCalendario(form: FormPreliminar): { desde: string; hasta: string } | null {
  if (form.modoRango === "fechas") {
    return esFechaIso(form.desde) && esFechaIso(form.hasta) ? { desde: form.desde, hasta: form.hasta } : null;
  }
  const orden = ordenarSemanas(form.semanas);
  if (orden.length === 0) return null;
  return {
    desde: esFechaIso(form.desdeFijo) ? form.desdeFijo : lunesDeSemana(orden[0]),
    hasta: esFechaIso(form.hastaFijo) ? form.hastaFijo : domingoDeSemana(orden[orden.length - 1]),
  };
}

/**
 * Extremos fijados a mano que siguen valiendo con estas semanas. El inicio
 * fijado ajusta la primera semana (puede ser el domingo anterior) y el fin,
 * la última: si las semanas cambian y ya no caen ahí, se quitan (el backend
 * los rechazaría o cobraría un rango que no es el de las semanas elegidas).
 */
export function fijosDentroDeSemanas(
  semanas: SemanaIso[],
  desdeFijo: string,
  hastaFijo: string,
): { desdeFijo: string; hastaFijo: string } {
  const orden = ordenarSemanas(semanas);
  if (orden.length === 0) return { desdeFijo, hastaFijo };
  const primera = orden[0];
  const ultima = orden[orden.length - 1];
  const desdeVale =
    !esFechaIso(desdeFijo) ||
    (desdeFijo >= sumarDias(lunesDeSemana(primera), -1) && desdeFijo <= domingoDeSemana(primera));
  const hastaVale =
    !esFechaIso(hastaFijo) || (hastaFijo >= lunesDeSemana(ultima) && hastaFijo <= domingoDeSemana(ultima));
  return { desdeFijo: desdeVale ? desdeFijo : "", hastaFijo: hastaVale ? hastaFijo : "" };
}

/**
 * Semanas que toca el rango `desde`..`hasta` (misma regla que el backend: el
 * domingo con que empieza el rango cuenta para su semana y para la siguiente).
 */
export function semanasTocadas(desde: string, hasta: string): Set<string> {
  const tocadas = new Set<string>();
  if (!esFechaIso(desde) || !esFechaIso(hasta) || hasta < desde || diasEntre(desde, hasta) > MAX_DIAS_RANGO) {
    return tocadas;
  }
  for (let dia = desde; dia <= hasta; dia = sumarDias(dia, 1)) {
    tocadas.add(claveSemana(semanaDeFecha(dia)));
    if (dia === desde && diaSemana(dia) === 6) tocadas.add(claveSemana(semanaDeFecha(sumarDias(dia, 1))));
  }
  return tocadas;
}

/**
 * Exclusiones que siguen valiendo con el rango y los buses actuales. El
 * backend rechaza excluir un ingreso que no está en el rango; el formulario
 * conserva las demás por si el usuario vuelve al rango anterior. Un ingreso
 * del que no se sabe nada (ni fecha ni bus) no se manda: no se puede mostrar
 * en la lista ni saber si sigue en el rango.
 */
export function exclusionesVigentes(form: FormPreliminar, ctx: ContextoSolicitud = {}): number[] {
  if (form.tipo !== "internos") return [];
  const ventana = ventanaCalendario(form);
  const conocidos = ctx.ingresosConocidos ?? {};
  let placas: Set<string> | null = null;
  if (!form.todosLosBuses && ctx.buses) {
    const elegidos = new Set(form.busIds);
    placas = new Set(ctx.buses.filter((b) => elegidos.has(b.id)).map((b) => b.placa));
  }
  return [...new Set(form.excluirIngresos)]
    .filter((id) => {
      const ingreso = conocidos[id];
      if (!ingreso) return false;
      if (ventana && (ingreso.fecha < ventana.desde || ingreso.fecha > ventana.hasta)) return false;
      return !placas || placas.has(ingreso.placa);
    })
    .sort((a, b) => a - b);
}

/** Revisa el formulario antes de pedir el cálculo. Vacío = se puede enviar. */
export function validarFormulario(form: FormPreliminar): ErroresForm {
  const e: ErroresForm = {};
  if (form.clienteId === null) e.cliente = "Elige el cliente.";

  if (form.origen === "calendario") {
    if (form.modoRango === "semanas") {
      if (form.semanas.length === 0) e.semanas = "Elige al menos una semana.";
      else if (!sonSeguidas(form.semanas)) e.semanas = "Elige semanas seguidas (por ejemplo, la 39 y la 40).";
      else if (ordenarSemanas(form.semanas).length > MAX_SEMANAS) {
        e.semanas = `Como máximo ${MAX_SEMANAS} semanas; para más, usa un rango de fechas.`;
      }
      if (form.desdeFijo && !esFechaIso(form.desdeFijo)) e.desdeFijo = "Fecha no válida.";
      if (form.hastaFijo && !esFechaIso(form.hastaFijo)) e.hastaFijo = "Fecha no válida.";
      if (esFechaIso(form.desdeFijo) && esFechaIso(form.hastaFijo) && form.hastaFijo < form.desdeFijo) {
        e.hastaFijo = "Es anterior a la fecha de inicio.";
      }
    } else {
      if (!esFechaIso(form.desde)) e.desde = "Elige la fecha de inicio.";
      if (!esFechaIso(form.hasta)) e.hasta = "Elige la fecha final.";
      if (esFechaIso(form.desde) && esFechaIso(form.hasta)) {
        if (form.hasta < form.desde) e.hasta = "Es anterior a la fecha de inicio.";
        else if (diasEntre(form.desde, form.hasta) > MAX_DIAS_RANGO) {
          e.hasta = `El rango no puede pasar de ${MAX_DIAS_RANGO} días.`;
        }
      }
    }
    if (!form.todosLosBuses && form.busIds.length === 0) e.buses = "Elige al menos un bus.";
    const monto = validarMonto(form.monto, { obligatorio: false });
    if (monto) e.monto = monto;
    if (form.descripcion !== null) {
      if (!form.descripcion.trim()) e.descripcion = "Escribe la descripción o vuelve a la automática.";
      else if (form.descripcion.length > MAX_DESCRIPCION) e.descripcion = `Como máximo ${MAX_DESCRIPCION} caracteres.`;
    }
  } else {
    if (form.items.length === 0) e.items = "Agrega al menos un ítem.";
    form.items.forEach((item, i) => {
      if (!item.descripcion.trim()) e[`items.${i}.descripcion`] = "Escribe la descripción.";
      else if (item.descripcion.length > MAX_DESCRIPCION) {
        e[`items.${i}.descripcion`] = `Como máximo ${MAX_DESCRIPCION} caracteres.`;
      }
      const cantidad = validarMonto(item.cantidad, { maxDecimales: 6, nombre: "la cantidad" });
      if (cantidad) e[`items.${i}.cantidad`] = cantidad;
      if (!item.unidad.trim()) e[`items.${i}.unidad`] = "Escribe la unidad (por ejemplo, UNIDAD).";
      else if (item.unidad.trim().length > 20) e[`items.${i}.unidad`] = "Como máximo 20 caracteres.";
      const valor = validarMonto(item.valor_unitario, { maxDecimales: 6, nombre: "el valor unitario sin IGV" });
      if (valor) e[`items.${i}.valor_unitario`] = valor;
    });
  }

  if (!esFechaIso(form.fechaEmision)) e.fechaEmision = "Elige la fecha de emisión.";
  if (form.formaPago === "credito") {
    if (form.vencimiento === "dias") {
      const n = Number(form.diasCredito);
      if (!/^\d+$/.test(form.diasCredito.trim()) || n < 1 || n > 365) {
        e.diasCredito = "Escribe los días de crédito (de 1 a 365).";
      }
    } else if (form.vencimiento === "fecha") {
      if (!esFechaIso(form.fechaVencimiento)) e.fechaVencimiento = "Elige la fecha de vencimiento.";
      else if (esFechaIso(form.fechaEmision) && form.fechaVencimiento <= form.fechaEmision) {
        e.fechaVencimiento = "Debe ser posterior a la fecha de emisión.";
      }
    }
  }
  if (form.observacion.length > MAX_OBSERVACION) e.observacion = `Como máximo ${MAX_OBSERVACION} caracteres.`;
  return e;
}

const RE_ERROR_ITEM = /^items\.(\d+)\.(descripcion|cantidad|unidad|valor_unitario)$/;

/** Nombre con que se marca un campo como visitado (`data-campo` del control).
 *  Los ítems van por su clave estable, no por la posición. */
export function campoTocado(clave: string, form: FormPreliminar): string {
  const m = RE_ERROR_ITEM.exec(clave);
  const item = m ? form.items[Number(m[1])] : undefined;
  return m && item ? `items.${item.clave}.${m[2]}` : clave;
}

/** ¿El error es de un campo obligatorio que sigue vacío? */
function esCampoVacio(clave: string, form: FormPreliminar): boolean {
  const m = RE_ERROR_ITEM.exec(clave);
  if (m) {
    const item = form.items[Number(m[1])];
    return !!item && !item[m[2] as keyof ItemForm].trim();
  }
  if (clave === "desde") return !form.desde;
  if (clave === "hasta") return !form.hasta;
  if (clave === "diasCredito") return !form.diasCredito.trim();
  if (clave === "fechaVencimiento") return !form.fechaVencimiento;
  return false;
}

/**
 * Errores que se muestran junto a cada campo. El de un campo obligatorio que
 * sigue vacío espera a que el usuario pase por él (que lo deje con el foco):
 * mientras tanto, el resumen dice qué falta. Los demás se muestran enseguida.
 */
export function erroresVisibles(errores: ErroresForm, form: FormPreliminar, tocados: ReadonlySet<string>): ErroresForm {
  const visibles: ErroresForm = {};
  for (const [clave, mensaje] of Object.entries(errores)) {
    if (esCampoVacio(clave, form) && !tocados.has(campoTocado(clave, form))) continue;
    visibles[clave] = mensaje;
  }
  return visibles;
}

/** Condiciones comunes a los dos orígenes (solo con los campos que aplican). */
function condiciones(form: FormPreliminar): Omit<PreliminarSolicitud, "items"> {
  const c: Omit<PreliminarSolicitud, "items"> = {
    cliente_id: form.clienteId ?? undefined,
    formato: form.formato,
    fecha_emision: form.fechaEmision,
    forma_pago: form.formaPago,
  };
  if (form.formaPago === "credito") {
    if (form.vencimiento === "mes_siguiente") c.dias_credito = null;
    else if (form.vencimiento === "dias") c.dias_credito = Number(form.diasCredito);
    else if (form.vencimiento === "fecha") c.fecha_vencimiento = form.fechaVencimiento;
  }
  if (form.detraccion !== "cliente") c.detraccion = { aplica: form.detraccion };
  const observacion = form.observacion.trim();
  if (observacion) c.observacion = observacion;
  return c;
}

/**
 * Arma la solicitud para el backend. Con errores, no arma nada: así la web
 * nunca pide el cálculo de un formulario incompleto.
 */
export function armarSolicitud(
  form: FormPreliminar,
  ctx: ContextoSolicitud = {},
): { ok: true; solicitud: Solicitud } | { ok: false; errores: ErroresForm } {
  const errores = validarFormulario(form);
  if (Object.keys(errores).length > 0) return { ok: false, errores };
  const base = condiciones(form);

  if (form.origen === "manual") {
    const items = form.items.map((item) => ({
      descripcion: item.descripcion.trim(),
      cantidad: normalizarMonto(item.cantidad) ?? item.cantidad.trim(),
      unidad: item.unidad.trim(),
      valor_unitario: normalizarMonto(item.valor_unitario) ?? item.valor_unitario.trim(),
    }));
    return { ok: true, solicitud: { tipo: "manual", payload: { ...base, items } } };
  }

  const payload: DesdeCalendarioSolicitud = { ...base, tipo: form.tipo };
  if (form.modoRango === "semanas") {
    const orden = ordenarSemanas(form.semanas);
    payload.semanas = orden.map((s) => s.semana);
    payload.anio = orden[0].anio;
    if (form.desdeFijo) payload.desde = form.desdeFijo;
    if (form.hastaFijo) payload.hasta = form.hastaFijo;
  } else {
    payload.desde = form.desde;
    payload.hasta = form.hasta;
  }
  if (!form.todosLosBuses) payload.bus_ids = [...new Set(form.busIds)].sort((a, b) => a - b);
  const monto = normalizarMonto(form.monto);
  if (monto) payload.monto = monto;
  const excluir = exclusionesVigentes(form, ctx);
  if (excluir.length > 0) payload.excluir_ingresos = excluir;
  if (form.descripcion !== null) payload.descripcion = form.descripcion.trim();
  return { ok: true, solicitud: { tipo: "calendario", payload } };
}

// ───────────────────────────── usar como base ─────────────────────────────

export interface BaseDePreliminar {
  form: FormPreliminar;
  /** Lo que no se pudo copiar tal cual (se muestra al usuario). */
  avisos: string[];
  /** El cliente ya no está guardado: sus datos, para volver a guardarlo. */
  clienteFaltante: ClienteFacturacionCreate | null;
}

/**
 * Formulario precargado con una preliminar guardada, para generar una nueva
 * corregida. Copia el cliente, los ítems, la forma de pago, el vencimiento,
 * la detracción, la observación y el formato; la fecha de emisión es la de
 * hoy. Si la descripción es la que arma el calendario, también deja listo el
 * origen "Desde el calendario" con el tipo, las semanas, el mismo rango
 * (con el inicio y el fin fijados) y los buses.
 */
export function formularioDesdePreliminar(
  p: PreliminarDetalle,
  ctx: { hoy: string; buses: Bus[]; clientes: ClienteFacturacion[] },
): BaseDePreliminar {
  const e = p.entrada;
  const form = formularioInicial(ctx.hoy);
  const avisos: string[] = [];

  // Cliente: el mismo guardado, o uno guardado con ese RUC.
  const cliente =
    ctx.clientes.find((c) => c.id === p.cliente_id) ??
    ctx.clientes.find((c) => c.ruc === e.cliente.ruc) ??
    null;
  form.clienteId = cliente?.id ?? null;
  const clienteFaltante = cliente
    ? null
    : { ruc: e.cliente.ruc, razon_social: e.cliente.razon_social, direccion: e.cliente.direccion };

  form.items = e.items.map((item) => ({
    ...itemVacio(),
    descripcion: item.descripcion,
    cantidad: String(item.cantidad),
    unidad: item.unidad,
    valor_unitario: String(item.valor_unitario),
  }));
  form.formato = e.formato ?? p.formato ?? "preliminar_sunat";
  form.formaPago = e.forma_pago ?? "credito";
  form.observacion = e.observacion ?? "";
  form.detraccion = e.detraccion?.aplica === "si" || e.detraccion?.aplica === "no" ? e.detraccion.aplica : "cliente";
  if (form.formaPago === "credito") {
    if (e.cuotas && e.cuotas.length > 0) {
      form.vencimiento = "cliente";
      avisos.push(
        `La ${p.numero_texto} tenía ${e.cuotas.length === 1 ? "una cuota escrita" : `${e.cuotas.length} cuotas escritas`} a mano; aquí se usa una sola cuota con el plazo del cliente.`,
      );
    } else if (e.fecha_vencimiento) {
      form.vencimiento = "fecha";
      form.fechaVencimiento = e.fecha_vencimiento;
      if (e.fecha_vencimiento <= ctx.hoy) {
        avisos.push(`El vencimiento de la ${p.numero_texto} (${fechaCorta(e.fecha_vencimiento)}) ya pasó: elige otra fecha.`);
      }
    } else if (e.dias_credito !== null && e.dias_credito !== undefined) {
      form.vencimiento = "dias";
      form.diasCredito = String(e.dias_credito);
    } else {
      form.vencimiento = "mes_siguiente";
    }
  }

  const leida = e.items.length === 1 ? leerDescripcionCalendario(e.items[0].descripcion) : null;
  if (leida) {
    form.origen = "calendario";
    form.tipo = leida.tipo;
    form.modoRango = "semanas";
    const desdeEfectivo = diaSemana(leida.desde) === 6 ? sumarDias(leida.desde, 1) : leida.desde;
    const inicio = semanaDeFecha(desdeEfectivo);
    let anio = inicio.semana === leida.semanas[0] ? inicio.anio : semanaDeFecha(leida.hasta).anio;
    const semanas: SemanaIso[] = [];
    for (const numero of leida.semanas) {
      if (semanas.length > 0 && numero < semanas[semanas.length - 1].semana) anio += 1;
      semanas.push({ anio, semana: numero });
    }
    // El mismo rango impreso: la original pudo pedirse por fechas o con un
    // extremo fijado, y el historial no guarda cómo. Con los dos extremos
    // fijados se repiten el rango, el monto y el texto de las semanas; una
    // semana pedida que el rango no toca (no tuvo trabajo) se deja fuera,
    // porque con las dos fechas fijadas el backend la rechaza.
    const tocadas = semanasTocadas(leida.desde, leida.hasta);
    const enRango = semanas.filter((s) => tocadas.has(claveSemana(s)));
    form.semanas = enRango.length > 0 ? enRango : semanas;
    form.desdeFijo = leida.desde;
    form.hastaFijo = leida.hasta;
    form.desde = leida.desde;
    form.hasta = leida.hasta;
    avisos.push(
      `Se usa el mismo rango de la ${p.numero_texto} (del ${fechaCorta(leida.desde)} al ${fechaCorta(leida.hasta)}). ` +
        'Para cobrar las semanas completas, quita esas fechas en "Fijar el inicio o el fin a mano".',
    );
    const porPlaca = new Map(ctx.buses.map((b) => [b.placa.toUpperCase(), b.id]));
    const ids = leida.placas.map((placa) => porPlaca.get(placa.toUpperCase()));
    if (ids.every((id): id is number => id !== undefined)) {
      form.todosLosBuses = ids.length >= ctx.buses.length;
      form.busIds = form.todosLosBuses ? [] : ids;
      if (!form.todosLosBuses) {
        avisos.push(
          `Se eligieron los buses de la ${p.numero_texto} (${leida.placas.join(", ")}). ` +
            'Para incluir a todos, marca "Todos los buses con movimientos".',
        );
      }
    } else {
      avisos.push("Algún bus de esa preliminar ya no está en tu flota: se eligieron todos los buses.");
    }
  } else {
    form.origen = "manual";
  }
  return { form, avisos, clienteFaltante };
}

// ───────────────────────────── errores de la API ─────────────────────────────

export interface ErrorApi {
  /** Mensaje para mostrar arriba (ya en español). */
  mensaje: string;
  /** Errores por campo, con la misma clave que el formulario cuando se puede. */
  campos: Record<string, string>;
  estado: number | null;
}

const NOMBRE_CAMPO_API: Record<string, string> = {
  ruc: "RUC",
  razon_social: "Razón social",
  direccion: "Dirección",
  urbanizacion: "Urbanización",
  distrito: "Distrito",
  provincia: "Provincia",
  departamento: "Departamento",
  establecimiento: "Establecimiento",
  cuenta_detracciones: "Cuenta de detracciones",
  dias_credito: "Días de crédito",
  dias_credito_internos: "Días de crédito de viajes internos",
  detraccion: "Detracción",
  descripcion: "Descripción",
  cantidad: "Cantidad",
  unidad: "Unidad",
  valor_unitario: "Valor unitario",
  monto: "Monto",
  fecha_emision: "Fecha de emisión",
  fecha_vencimiento: "Fecha de vencimiento",
  observacion: "Observación",
  semanas: "Semanas",
  desde: "Desde",
  hasta: "Hasta",
};

/** Clave del formulario para la ruta de un error de pydantic (["body","items",0,"valor_unitario"]). */
const CAMPO_FORM: Record<string, string> = {
  fecha_emision: "fechaEmision",
  fecha_vencimiento: "fechaVencimiento",
  dias_credito: "diasCredito",
  cliente_id: "cliente",
};

function mensajePydantic(
  tipo: string,
  msg: string,
  ctx: Record<string, unknown> | undefined,
  entrada?: unknown,
): string {
  switch (tipo) {
    case "missing":
      return "es obligatorio";
    case "greater_than":
      return `debe ser mayor que ${ctx?.gt ?? 0}`;
    case "greater_than_equal":
      return `debe ser como mínimo ${ctx?.ge ?? 0}`;
    case "less_than_equal":
      return `debe ser como máximo ${ctx?.le ?? ""}`.trim();
    case "string_too_long": {
      // Como en "Mi empresa": "máximo 200 caracteres (tiene 201)".
      const tiene = typeof entrada === "string" ? ` (tiene ${largoTexto(entrada)})` : "";
      return `máximo ${ctx?.max_length ?? ""} caracteres${tiene}`;
    }
    case "string_too_short":
      return "no puede quedar vacío";
    case "too_short":
      return "no puede quedar vacío";
    case "too_long":
      return "tiene demasiados elementos";
    case "string_pattern_mismatch":
      return "no tiene el formato correcto";
    case "decimal_max_places":
      return `como máximo ${ctx?.decimal_places ?? 2} decimales`;
    case "decimal_max_digits":
      return "tiene demasiados dígitos";
    case "decimal_parsing":
    case "float_parsing":
      return "debe ser un número";
    case "int_parsing":
    case "int_type":
      return "debe ser un número entero";
    case "date_parsing":
    case "date_from_datetime_parsing":
    case "date_type":
      return "no es una fecha válida";
    case "literal_error":
      return "no es una opción válida";
    case "extra_forbidden":
      return "no se reconoce";
    case "value_error":
      return msg.replace(/^Value error,\s*/i, "");
    default:
      return msg;
  }
}

/** Convierte el error de `api.*` ("422 ...: {detail}") en un mensaje claro y errores por campo. */
export function leerErrorApi(e: unknown): ErrorApi {
  const texto = e instanceof Error ? e.message : String(e ?? "");
  if (e instanceof TypeError || /Failed to fetch|NetworkError|Load failed/i.test(texto)) {
    return { mensaje: "No se pudo conectar con el servidor. Revisa tu conexión e inténtalo de nuevo.", campos: {}, estado: null };
  }
  const estadoTexto = /^(\d{3})\b/.exec(texto);
  const estado = estadoTexto ? Number(estadoTexto[1]) : null;
  let detalle: unknown = null;
  const inicio = texto.indexOf("{");
  if (inicio >= 0) {
    try {
      detalle = JSON.parse(texto.slice(inicio))?.detail ?? null;
    } catch {
      detalle = null;
    }
  }
  if (typeof detalle === "string" && detalle.trim()) {
    return { mensaje: detalle, campos: {}, estado };
  }
  if (Array.isArray(detalle)) {
    const campos: Record<string, string> = {};
    const partes: string[] = [];
    for (const err of detalle as Array<{
      loc?: unknown[];
      msg?: string;
      type?: string;
      ctx?: Record<string, unknown>;
      input?: unknown;
    }>) {
      const ruta = (err.loc ?? []).filter((p) => p !== "body").map(String);
      const explicacion = mensajePydantic(err.type ?? "", err.msg ?? "", err.ctx, err.input);
      const ultimo = ruta[ruta.length - 1] ?? "";
      const nombreBase = NOMBRE_CAMPO_API[ultimo] ?? (ultimo || "Datos");
      const indiceItem = ruta[0] === "items" && /^\d+$/.test(ruta[1] ?? "") ? Number(ruta[1]) : null;
      const nombre = indiceItem !== null ? `${nombreBase} (ítem ${indiceItem + 1})` : nombreBase;
      partes.push(`${nombre}: ${explicacion}`);
      const clave = ruta.length === 0 ? "" : CAMPO_FORM[ruta.join(".")] ?? ruta.join(".");
      if (clave && !campos[clave]) campos[clave] = explicacion.charAt(0).toUpperCase() + explicacion.slice(1) + ".";
    }
    return { mensaje: `Revisa estos datos: ${partes.join("; ")}.`, campos, estado };
  }
  if (estado === 404) return { mensaje: "No se encontró lo que buscabas: puede que se haya borrado.", campos: {}, estado };
  if (estado === 409) return { mensaje: "Ya existe un registro con esos datos.", campos: {}, estado };
  if (estado !== null && estado >= 500) {
    return { mensaje: "Algo falló en el servidor. Inténtalo de nuevo en un momento.", campos: {}, estado };
  }
  if (estado === 401) return { mensaje: "Tu sesión terminó. Vuelve a iniciar sesión.", campos: {}, estado };
  return { mensaje: texto || "No se pudo completar la acción.", campos: {}, estado };
}
