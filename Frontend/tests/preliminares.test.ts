/**
 * Pruebas de la lógica pura de la pantalla "Facturación"
 * (`src/lib/preliminares.ts`) y de las llamadas nuevas de `src/lib/api.ts`:
 *
 * - semanas ISO (también las que cruzan el año), semanas seguidas y textos;
 * - formato de montos SOBRE EL TEXTO que manda el backend (sin coma flotante)
 *   y montos escritos a mano (comas de miles, textos ambiguos);
 * - RUC (11 dígitos y dígito verificador como aviso) y cuenta de detracciones;
 * - armado de la solicitud desde el formulario (calendario y a mano,
 *   vencimiento, detracción, contado, exclusiones de ingresos) y sus errores
 *   (los de un campo vacío esperan a que el usuario pase por él);
 * - lectura de la descripción del calendario y resumen del historial;
 * - "Usar como base" (formulario desde una preliminar guardada);
 * - errores de la API (texto del backend, errores de pydantic por campo, red);
 * - `api.*` de preliminares con `fetch` simulado: rutas, CSRF, `solo_calculo`
 *   y la vista previa como archivo.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";
import { setCsrfToken, setOnUnauthorized } from "@/lib/authState";
import type { Bus, ClienteFacturacion, PreliminarDetalle } from "@/lib/types";
import {
  type FormPreliminar,
  armarSolicitud,
  campoTocado,
  digitoVerificadorRuc,
  domingoDeSemana,
  erroresVisibles,
  esFechaIso,
  exclusionesVigentes,
  fijosDentroDeSemanas,
  formularioDesdePreliminar,
  formularioInicial,
  leerDescripcionCalendario,
  leerErrorApi,
  lineasEmisor,
  lunesDeSemana,
  montoTexto,
  normalizarMonto,
  porcentajeTexto,
  resumenPreliminar,
  semanaAnterior,
  semanaDeFecha,
  semanasDelAnio,
  semanasRecientes,
  semanasTocadas,
  soles,
  sonSeguidas,
  textoFaltantes,
  textoListaNumeros,
  textoPlazo,
  textoSemanas,
  avisoLargo,
  largoTexto,
  validarCuentaDetracciones,
  validarMonto,
  validarRuc,
  ventanaCalendario,
} from "@/lib/preliminares";

const NBSP = String.fromCharCode(0xa0);
const HOY = "2026-10-07"; // miércoles de la semana 41 de 2026

const DESCRIPCION_PRINCIPALES =
  "POR LA PRESTACIÓN DEL SERVICIO DE TRANSPORTE DE TRABAJADORES EN LA SEMANA 29 Y 30 " +
  "(DESDE EL 13/07/2026 HASTA EL 25/07/2026), EN LAS UNIDADES ABC-123/DEF-456/GHI-789 " +
  "CORRESPONDIENTE AL SERVICIO PRINCIPAL POR S/16,380.00";
const DESCRIPCION_INTERNOS =
  "POR LA PRESTACIÓN DEL SERVICIO DE TRANSPORTE DE TRABAJADORES EN LA SEMANA 30 " +
  "(DESDE EL 20/07/2026 HASTA EL 25/07/2026), EN LA UNIDAD GHI-789 " +
  "CORRESPONDIENTE AL SERVICIO DE VIAJES INTERNOS POR S/660.00";

function bus(id: number, placa: string, alias: string): Bus {
  return { id, placa, alias, modelo: null, color: null, sueldo_diario: null, monto_por_viaje: null };
}
const BUSES = [bus(1, "ABC-123", "abc"), bus(2, "DEF-456", "def"), bus(3, "GHI-789", "ghi")];

function cliente(id: number, ruc = "20888888882", extra: Partial<ClienteFacturacion> = {}): ClienteFacturacion {
  return {
    id,
    ruc,
    razon_social: "AGRICOLA DE PRUEBA S.A.C.",
    direccion: "CAR. PANAMERICANA NORTE KM. 500",
    dias_credito: null,
    dias_credito_internos: null,
    detraccion: "auto",
    created_at: "2026-10-01T00:00:00Z",
    updated_at: "2026-10-01T00:00:00Z",
    ...extra,
  };
}

/** Formulario válido mínimo: cliente 7, semana 40 de 2026, viajes principales. */
function formBase(cambios: Partial<FormPreliminar> = {}): FormPreliminar {
  return { ...formularioInicial(HOY), clienteId: 7, ...cambios };
}

function solicitudDe(form: FormPreliminar, ctx = {}) {
  const r = armarSolicitud(form, ctx);
  if (!r.ok) throw new Error(`errores: ${JSON.stringify(r.errores)}`);
  return r.solicitud;
}

function erroresDe(form: FormPreliminar): Record<string, string> {
  const r = armarSolicitud(form);
  if (r.ok) throw new Error("se esperaban errores");
  return r.errores;
}

// ───────────────────────────── semanas ISO ─────────────────────────────

describe("semanas ISO", () => {
  it.each([
    ["2026-07-13", 2026, 29], // lunes
    ["2026-07-19", 2026, 29], // domingo de la misma semana
    ["2025-12-21", 2025, 51], // domingo antes de la semana 52
    ["2026-12-31", 2026, 53], // 2026 tiene 53 semanas
    ["2027-01-01", 2026, 53], // el 1 de enero de 2027 aún es de la 53 de 2026
    ["2027-01-04", 2027, 1],
    ["2021-01-01", 2020, 53],
    ["2024-12-30", 2025, 1], // el lunes 30/12/2024 ya es la 1 de 2025
  ])("%s es la semana %i-%i", (fecha, anio, semana) => {
    expect(semanaDeFecha(fecha)).toEqual({ anio, semana });
  });

  it("lunes y domingo de una semana, también al cruzar el año", () => {
    expect(lunesDeSemana({ anio: 2026, semana: 29 })).toBe("2026-07-13");
    expect(domingoDeSemana({ anio: 2026, semana: 29 })).toBe("2026-07-19");
    expect(lunesDeSemana({ anio: 2026, semana: 53 })).toBe("2026-12-28");
    expect(domingoDeSemana({ anio: 2026, semana: 53 })).toBe("2027-01-03");
    expect(lunesDeSemana({ anio: 2025, semana: 1 })).toBe("2024-12-30");
  });

  it("cuántas semanas tiene cada año", () => {
    expect(semanasDelAnio(2026)).toBe(53);
    expect(semanasDelAnio(2025)).toBe(52);
    expect(semanasDelAnio(2020)).toBe(53);
  });

  it("semanas seguidas, también entre años", () => {
    expect(sonSeguidas([{ anio: 2026, semana: 30 }, { anio: 2026, semana: 29 }])).toBe(true);
    expect(sonSeguidas([{ anio: 2026, semana: 28 }, { anio: 2026, semana: 30 }])).toBe(false);
    expect(sonSeguidas([{ anio: 2026, semana: 53 }, { anio: 2027, semana: 1 }])).toBe(true);
    expect(sonSeguidas([{ anio: 2026, semana: 52 }, { anio: 2027, semana: 1 }])).toBe(false);
    expect(sonSeguidas([])).toBe(true);
  });

  it("semanas recientes hasta la actual y la semana anterior", () => {
    const recientes = semanasRecientes(HOY, 8);
    expect(recientes).toHaveLength(8);
    expect(recientes[0]).toEqual({ anio: 2026, semana: 34 });
    expect(recientes[7]).toEqual({ anio: 2026, semana: 41 });
    expect(semanaAnterior(HOY)).toEqual({ anio: 2026, semana: 40 });
    expect(semanasRecientes("2027-01-05", 3).map((s) => `${s.anio}-${s.semana}`)).toEqual([
      "2026-52", "2026-53", "2027-1",
    ]);
  });

  it("textos de semanas", () => {
    expect(textoListaNumeros([30])).toBe("30");
    expect(textoListaNumeros([29, 30])).toBe("29 y 30");
    expect(textoListaNumeros([28, 29, 30])).toBe("28, 29 y 30");
    expect(textoSemanas([{ anio: 2026, semana: 30 }])).toBe("semana 30 de 2026");
    expect(textoSemanas([{ anio: 2026, semana: 30 }, { anio: 2026, semana: 29 }])).toBe(
      "semanas 29 y 30 de 2026",
    );
    expect(textoSemanas([{ anio: 2027, semana: 1 }, { anio: 2026, semana: 53 }])).toBe(
      "semanas 53 de 2026 y 1 de 2027",
    );
  });

  it("reconoce fechas ISO válidas", () => {
    expect(esFechaIso("2026-02-28")).toBe(true);
    expect(esFechaIso("2026-02-30")).toBe(false);
    expect(esFechaIso("28/02/2026")).toBe(false);
    expect(esFechaIso("")).toBe(false);
  });
});

// ───────────────────────────── montos ─────────────────────────────

describe("formato de montos (solo texto, sin cuentas)", () => {
  it.each([
    ["16380", "16,380.00"],
    ["16380.00", "16,380.00"],
    ["1234.5", "1,234.50"],
    ["19328.40", "19,328.40"],
    ["1000000", "1,000,000.00"],
    ["0.1", "0.10"],
    ["490.125", "490.125"], // no redondea: lo que manda el backend se muestra tal cual
    ["-5", "-5.00"],
    ["", "0.00"],
  ])("%s -> %s", (entrada, esperado) => {
    expect(montoTexto(entrada)).toBe(esperado);
  });

  it("no pasa por coma flotante (montos con muchos dígitos)", () => {
    expect(montoTexto("9999999999.99")).toBe("9,999,999,999.99");
    expect(montoTexto("0.30")).toBe("0.30");
  });

  it("soles con espacio duro y porcentajes", () => {
    expect(soles("17395.56")).toBe(`S/${NBSP}17,395.56`);
    expect(porcentajeTexto("18.00")).toBe(`18${NBSP}%`);
    expect(porcentajeTexto("10")).toBe(`10${NBSP}%`);
    expect(porcentajeTexto("18.50")).toBe(`18.5${NBSP}%`);
  });

  it("normaliza montos escritos a mano y rechaza los ambiguos", () => {
    expect(normalizarMonto("16,380.50")).toBe("16380.50");
    expect(normalizarMonto("S/ 8640")).toBe("8640");
    expect(normalizarMonto(" 600 ")).toBe("600");
    expect(normalizarMonto("8.640,00")).toBeNull();
    expect(normalizarMonto("8,64")).toBeNull();
    expect(normalizarMonto("12,34,567")).toBeNull();
    expect(normalizarMonto("abc")).toBeNull();
  });

  it("valida montos: obligatorio, mayor que 0 y decimales", () => {
    expect(validarMonto("", { obligatorio: false })).toBeNull();
    expect(validarMonto("")).toMatch(/Escribe/);
    expect(validarMonto("0.00")).toMatch(/mayor que 0/);
    expect(validarMonto("1.234")).toMatch(/2 decimales/);
    expect(validarMonto("1.123456", { maxDecimales: 6 })).toBeNull();
    expect(validarMonto("8.640,00")).toMatch(/punto para los decimales/);
    expect(validarMonto("16,380.00")).toBeNull();
    expect(validarMonto("123456789012")).toMatch(/demasiado grande/);
  });
});

// ───────────────────────────── RUC y cuenta ─────────────────────────────

describe("RUC y cuenta de detracciones", () => {
  it("dígito verificador de SUNAT (RUC reales públicos)", () => {
    expect(digitoVerificadorRuc("2013131295")).toBe(5); // SUNAT
    expect(digitoVerificadorRuc("2010004721")).toBe(8); // BCP
  });

  it("11 dígitos es obligatorio; el verificador solo avisa", () => {
    expect(validarRuc("20131312955")).toEqual({ error: null, aviso: null });
    expect(validarRuc("").error).toMatch(/Escribe el RUC/);
    expect(validarRuc("2013131295").error).toMatch(/11 dígitos/);
    expect(validarRuc("2013131295a").error).toMatch(/11 dígitos/);
    const ficticio = validarRuc("20999999991");
    expect(ficticio.error).toBeNull();
    expect(ficticio.aviso).toMatch(/verificador/);
    expect(validarRuc("30131312955").aviso).toMatch(/empiezan con/);
  });

  it("el error del RUC es el mismo texto que en 'Mi empresa' (dice cuántos tiene)", () => {
    expect(validarRuc("2013131295").error).toBe("El RUC debe tener 11 dígitos (tiene 10).");
    expect(validarRuc(" 2013131295a ").error).toBe("El RUC solo lleva números (11 dígitos).");
  });

  it("avisa de un dato del emisor más largo de lo que entra en la preliminar", () => {
    expect(avisoLargo("R".repeat(230), 200)).toBe(
      "Tiene 230 caracteres y en la preliminar caben 200: acórtalo.",
    );
    expect(avisoLargo("R".repeat(200), 200)).toBeNull();
    expect(avisoLargo(`  ${"R".repeat(200)}  `, 200)).toBeNull();
    // Cuenta caracteres como el backend, no unidades UTF-16.
    expect(largoTexto("Ñandú 🚌")).toBe(7);
  });

  it("cuenta del Banco de la Nación: 11 dígitos con o sin guiones", () => {
    expect(validarCuentaDetracciones("")).toBeNull();
    expect(validarCuentaDetracciones("00000000000")).toBeNull();
    expect(validarCuentaDetracciones("00-123-456789")).toBeNull();
    expect(validarCuentaDetracciones("002-123-000000000001-99")).toMatch(/CCI/);
    expect(validarCuentaDetracciones("abc")).toMatch(/11 dígitos/);
  });
});

// ───────────────────────────── solicitud ─────────────────────────────

describe("armarSolicitud: desde el calendario", () => {
  it("por defecto: semana anterior, viajes principales, todos los buses, crédito según el cliente", () => {
    const s = solicitudDe(formBase());
    expect(s).toEqual({
      tipo: "calendario",
      payload: {
        cliente_id: 7,
        formato: "preliminar_sunat",
        fecha_emision: HOY,
        forma_pago: "credito",
        tipo: "principales",
        semanas: [40],
        anio: 2026,
      },
    });
  });

  it("semanas ordenadas que cruzan el año: el año es el de la primera", () => {
    const s = solicitudDe(
      formBase({ semanas: [{ anio: 2027, semana: 1 }, { anio: 2026, semana: 53 }] }),
    );
    expect(s.payload).toMatchObject({ semanas: [53, 1], anio: 2026 });
  });

  it("semanas con el inicio fijado a mano y rango por fechas", () => {
    const fijado = solicitudDe(formBase({ semanas: [{ anio: 2025, semana: 52 }], desdeFijo: "2025-12-21" }));
    expect(fijado.payload).toMatchObject({ semanas: [52], anio: 2025, desde: "2025-12-21" });
    expect(fijado.payload).not.toHaveProperty("hasta");

    const fechas = solicitudDe(formBase({ modoRango: "fechas", desde: "2026-09-01", hasta: "2026-09-15" }));
    expect(fechas.payload).toMatchObject({ desde: "2026-09-01", hasta: "2026-09-15" });
    expect(fechas.payload).not.toHaveProperty("semanas");
  });

  it("buses elegidos, monto corregido y descripción escrita a mano", () => {
    const s = solicitudDe(
      formBase({
        todosLosBuses: false,
        busIds: [3, 1, 3],
        monto: "8,640.00",
        descripcion: "  SERVICIO DE JULIO  ",
      }),
    );
    expect(s.payload).toMatchObject({ bus_ids: [1, 3], monto: "8640.00", descripcion: "SERVICIO DE JULIO" });
  });

  it("vencimiento: según el cliente, mes siguiente (null), N días y fecha fija", () => {
    expect(solicitudDe(formBase()).payload).not.toHaveProperty("dias_credito");
    expect(solicitudDe(formBase({ vencimiento: "mes_siguiente" })).payload).toMatchObject({ dias_credito: null });
    expect(solicitudDe(formBase({ vencimiento: "dias", diasCredito: "10" })).payload).toMatchObject({
      dias_credito: 10,
    });
    const fecha = solicitudDe(formBase({ vencimiento: "fecha", fechaVencimiento: "2026-11-20" })).payload;
    expect(fecha).toMatchObject({ fecha_vencimiento: "2026-11-20" });
    expect(fecha).not.toHaveProperty("dias_credito");
  });

  it("contado no manda vencimiento; la detracción y la observación solo si se eligen", () => {
    const s = solicitudDe(
      formBase({
        formaPago: "contado",
        vencimiento: "fecha",
        fechaVencimiento: "2026-11-20",
        detraccion: "si",
        observacion: "  ORDEN 123  ",
        formato: "factura_sunat",
      }),
    ).payload;
    expect(s).toMatchObject({
      forma_pago: "contado",
      detraccion: { aplica: "si" },
      observacion: "ORDEN 123",
      formato: "factura_sunat",
    });
    expect(s).not.toHaveProperty("fecha_vencimiento");
    expect(solicitudDe(formBase()).payload).not.toHaveProperty("detraccion");
    expect(solicitudDe(formBase()).payload).not.toHaveProperty("observacion");
  });

  it("internos: solo excluye los ingresos que siguen en el rango y en los buses elegidos", () => {
    const conocidos = {
      10: { id: 10, fecha: "2026-09-29", bus: "abc", placa: "ABC-123", descripcion: "Viaje privado", monto: "200.00" },
      11: { id: 11, fecha: "2026-09-15", bus: "abc", placa: "ABC-123", descripcion: "Otro", monto: "100.00" },
      12: { id: 12, fecha: "2026-09-30", bus: "ghi", placa: "GHI-789", descripcion: "Viaje", monto: "175.00" },
    };
    const form = formBase({ tipo: "internos", excluirIngresos: [12, 10, 11, 10] });
    // Semana 40: del 28/09 al 04/10. El 11 (15/09) ya no está en el rango.
    expect(exclusionesVigentes(form, { ingresosConocidos: conocidos })).toEqual([10, 12]);
    // Solo el bus abc: el 12 (ghi) tampoco.
    const soloAbc = { ...form, todosLosBuses: false, busIds: [1] };
    expect(exclusionesVigentes(soloAbc, { ingresosConocidos: conocidos, buses: BUSES })).toEqual([10]);
    expect(solicitudDe(soloAbc, { ingresosConocidos: conocidos, buses: BUSES }).payload).toMatchObject({
      excluir_ingresos: [10],
    });
    // En viajes principales nunca se manda (el backend lo rechaza).
    const principales = solicitudDe({ ...form, tipo: "principales" }, { ingresosConocidos: conocidos });
    expect(principales.payload).not.toHaveProperty("excluir_ingresos");
  });

  it("internos: un ingreso del que no se sabe nada no se manda (no se puede mostrar ni ubicar en el rango)", () => {
    const conocidos = {
      10: { id: 10, fecha: "2026-09-29", bus: "abc", placa: "ABC-123", descripcion: "Viaje privado", monto: "200.00" },
    };
    const form = formBase({ tipo: "internos", excluirIngresos: [10, 99] });
    expect(exclusionesVigentes(form, { ingresosConocidos: conocidos })).toEqual([10]);
    // Otro rango (semana 39): el 10 ya no está y no queda nada que excluir.
    const semana39 = { ...form, semanas: [{ anio: 2026, semana: 39 }] };
    expect(solicitudDe(semana39, { ingresosConocidos: conocidos }).payload).not.toHaveProperty("excluir_ingresos");
  });

  it("extremos fijados: el inicio va con la primera semana y el fin con la última", () => {
    const s38y39 = [{ anio: 2026, semana: 38 }, { anio: 2026, semana: 39 }];
    // Del domingo 13/09 (antes de la 38) al domingo 27/09 (fin de la 39): siguen.
    expect(fijosDentroDeSemanas(s38y39, "2026-09-13", "2026-09-27")).toEqual({
      desdeFijo: "2026-09-13",
      hastaFijo: "2026-09-27",
    });
    // Solo la 40: el 15/09 y el 23/09 quedan fuera.
    expect(fijosDentroDeSemanas([{ anio: 2026, semana: 40 }], "2026-09-15", "2026-09-23")).toEqual({
      desdeFijo: "",
      hastaFijo: "",
    });
    // De la 38-39 a la 39-40: el 15/09 ya no es de la primera ni el 23/09 de la última.
    expect(
      fijosDentroDeSemanas([{ anio: 2026, semana: 39 }, { anio: 2026, semana: 40 }], "2026-09-15", "2026-09-23"),
    ).toEqual({ desdeFijo: "", hastaFijo: "" });
    // Se quita la 38: el fin (23/09, de la 39) sigue.
    expect(fijosDentroDeSemanas([{ anio: 2026, semana: 39 }], "2026-09-15", "2026-09-23")).toEqual({
      desdeFijo: "",
      hastaFijo: "2026-09-23",
    });
    // Sin semanas o sin fechas fijadas, no cambia nada.
    expect(fijosDentroDeSemanas([], "2026-09-15", "")).toEqual({ desdeFijo: "2026-09-15", hastaFijo: "" });
  });

  it("semanas que toca un rango (el domingo inicial cuenta también para la semana siguiente)", () => {
    expect([...semanasTocadas("2026-09-15", "2026-09-23")]).toEqual(["2026-38", "2026-39"]);
    expect([...semanasTocadas("2026-09-27", "2026-10-03")]).toEqual(["2026-39", "2026-40"]);
    expect(semanasTocadas("2026-09-23", "2026-09-15").size).toBe(0);
  });

  it("ventana del calendario: lunes a domingo de las semanas, o los extremos fijados", () => {
    expect(ventanaCalendario(formBase())).toEqual({ desde: "2026-09-28", hasta: "2026-10-04" });
    expect(ventanaCalendario(formBase({ desdeFijo: "2026-09-27" }))).toEqual({
      desde: "2026-09-27",
      hasta: "2026-10-04",
    });
    expect(ventanaCalendario(formBase({ semanas: [] }))).toBeNull();
  });
});

describe("armarSolicitud: errores antes de pedir el cálculo", () => {
  it("sin cliente, sin semanas o con semanas que no son seguidas", () => {
    expect(erroresDe(formBase({ clienteId: null })).cliente).toMatch(/cliente/);
    expect(erroresDe(formBase({ semanas: [] })).semanas).toMatch(/al menos una semana/);
    expect(
      erroresDe(formBase({ semanas: [{ anio: 2026, semana: 28 }, { anio: 2026, semana: 30 }] })).semanas,
    ).toMatch(/seguidas/);
    const siete = Array.from({ length: 7 }, (_, i) => ({ anio: 2026, semana: 30 + i }));
    expect(erroresDe(formBase({ semanas: siete })).semanas).toMatch(/Como máximo 6/);
  });

  it("fechas, buses, monto y descripción", () => {
    expect(erroresDe(formBase({ modoRango: "fechas" }))).toMatchObject({
      desde: expect.any(String),
      hasta: expect.any(String),
    });
    expect(erroresDe(formBase({ modoRango: "fechas", desde: "2026-09-10", hasta: "2026-09-01" })).hasta).toMatch(
      /anterior/,
    );
    expect(erroresDe(formBase({ modoRango: "fechas", desde: "2025-01-01", hasta: "2026-09-01" })).hasta).toMatch(
      /400 días/,
    );
    expect(erroresDe(formBase({ todosLosBuses: false, busIds: [] })).buses).toMatch(/bus/);
    expect(erroresDe(formBase({ monto: "0" })).monto).toMatch(/mayor que 0/);
    expect(erroresDe(formBase({ descripcion: "   " })).descripcion).toMatch(/automática/);
  });

  it("vencimiento y observación", () => {
    expect(erroresDe(formBase({ vencimiento: "dias", diasCredito: "0" })).diasCredito).toMatch(/1 a 365/);
    expect(erroresDe(formBase({ vencimiento: "dias", diasCredito: "400" })).diasCredito).toMatch(/1 a 365/);
    expect(erroresDe(formBase({ vencimiento: "fecha", fechaVencimiento: HOY })).fechaVencimiento).toMatch(
      /posterior/,
    );
    expect(erroresDe(formBase({ observacion: "x".repeat(501) })).observacion).toMatch(/500/);
    // Al contado el vencimiento no se revisa.
    expect(armarSolicitud(formBase({ formaPago: "contado", vencimiento: "fecha" })).ok).toBe(true);
  });

  it("un campo obligatorio vacío no se marca hasta que el usuario pasa por él", () => {
    const item = { clave: "x1", descripcion: "", cantidad: "1", unidad: "UNIDAD", valor_unitario: "" };
    const manual = formBase({ origen: "manual", items: [item], vencimiento: "dias" });
    const errores = erroresDe(manual);
    expect(Object.keys(errores).sort()).toEqual(["diasCredito", "items.0.descripcion", "items.0.valor_unitario"]);
    // Recién elegido "Escribir a mano" y "A un número de días": nada en rojo.
    expect(erroresVisibles(errores, manual, new Set())).toEqual({});
    // Tras pasar por la descripción (por la clave del ítem, no la posición) y los días.
    expect(campoTocado("items.0.descripcion", manual)).toBe("items.x1.descripcion");
    const tocados = new Set(["items.x1.descripcion", "diasCredito"]);
    expect(Object.keys(erroresVisibles(errores, manual, tocados)).sort()).toEqual([
      "diasCredito",
      "items.0.descripcion",
    ]);
    // Un valor escrito y mal formado se marca enseguida.
    const malo = formBase({ origen: "manual", items: [{ ...item, descripcion: "OK", valor_unitario: "abc" }] });
    expect(erroresVisibles(erroresDe(malo), malo, new Set())).toHaveProperty("items.0.valor_unitario");
    // Por fechas: "Desde" y "Hasta" vacíos esperan; "Hasta" anterior a "Desde" se marca enseguida.
    const fechas = formBase({ modoRango: "fechas" });
    expect(erroresVisibles(erroresDe(fechas), fechas, new Set())).toEqual({});
    const alReves = formBase({ modoRango: "fechas", desde: "2026-09-10", hasta: "2026-09-01" });
    expect(erroresVisibles(erroresDe(alReves), alReves, new Set())).toHaveProperty("hasta");
  });
});

describe("armarSolicitud: ítems escritos a mano", () => {
  it("las claves de los ítems no se repiten entre cargas de la página (borrador recuperado)", async () => {
    vi.resetModules();
    const antes = await import("@/lib/preliminares");
    const borrador = [antes.itemVacio().clave, antes.itemVacio().clave];
    vi.resetModules();
    const despues = await import("@/lib/preliminares"); // como al recargar: el contador vuelve a empezar
    const nuevas = [despues.itemVacio().clave, despues.itemVacio().clave, despues.itemVacio().clave];
    expect(new Set([...borrador, ...nuevas]).size).toBe(5);
  });

  it("normaliza cantidades y valores y quita espacios", () => {
    const form = formBase({
      origen: "manual",
      items: [
        { clave: "a", descripcion: "  SERVICIO  ", cantidad: "2", unidad: " UNIDAD ", valor_unitario: "1,250.50" },
        { clave: "b", descripcion: "OTRO", cantidad: "1.5", unidad: "VIAJE", valor_unitario: "330" },
      ],
    });
    const s = solicitudDe(form);
    expect(s.tipo).toBe("manual");
    expect(s.payload).toMatchObject({
      items: [
        { descripcion: "SERVICIO", cantidad: "2", unidad: "UNIDAD", valor_unitario: "1250.50" },
        { descripcion: "OTRO", cantidad: "1.5", unidad: "VIAJE", valor_unitario: "330" },
      ],
    });
    expect(s.payload).not.toHaveProperty("semanas");
    expect(s.payload).not.toHaveProperty("tipo");
  });

  it("marca cada campo con error con la clave del ítem", () => {
    const errores = erroresDe(
      formBase({
        origen: "manual",
        items: [
          { clave: "a", descripcion: "", cantidad: "0", unidad: "", valor_unitario: "abc" },
          { clave: "b", descripcion: "OK", cantidad: "1", unidad: "UNIDAD", valor_unitario: "1.1234567" },
        ],
      }),
    );
    expect(Object.keys(errores).sort()).toEqual([
      "items.0.cantidad",
      "items.0.descripcion",
      "items.0.unidad",
      "items.0.valor_unitario",
      "items.1.valor_unitario",
    ]);
    expect(errores["items.1.valor_unitario"]).toMatch(/6 decimales/);
  });
});

// ───────────────────────────── descripción e historial ─────────────────────────────

describe("descripción del calendario y resumen del historial", () => {
  it("lee la plantilla de viajes principales y de internos", () => {
    expect(leerDescripcionCalendario(DESCRIPCION_PRINCIPALES)).toEqual({
      tipo: "principales",
      semanas: [29, 30],
      desde: "2026-07-13",
      hasta: "2026-07-25",
      placas: ["ABC-123", "DEF-456", "GHI-789"],
      monto: "16380.00",
    });
    expect(leerDescripcionCalendario(DESCRIPCION_INTERNOS)).toMatchObject({
      tipo: "internos",
      semanas: [30],
      placas: ["GHI-789"],
      monto: "660.00",
    });
    const tres = DESCRIPCION_PRINCIPALES.replace("EN LA SEMANA 29 Y 30", "EN LAS SEMANAS 28, 29 Y 30");
    expect(leerDescripcionCalendario(tres)?.semanas).toEqual([28, 29, 30]);
    expect(leerDescripcionCalendario("SERVICIO DE TRANSPORTE JULIO")).toBeNull();
  });

  it("resumen corto: tipo y semanas, o el inicio de la descripción", () => {
    expect(resumenPreliminar(DESCRIPCION_PRINCIPALES)).toBe("Viajes principales · semanas 29 y 30");
    expect(resumenPreliminar(DESCRIPCION_INTERNOS)).toBe("Viajes internos · semana 30");
    expect(resumenPreliminar("SERVICIO   DE\nTRANSPORTE")).toBe("SERVICIO DE TRANSPORTE");
    const largo = resumenPreliminar("A".repeat(200), 20);
    expect(largo).toHaveLength(20);
    expect(largo.endsWith("…")).toBe(true);
  });

  it("textos de catálogo", () => {
    expect(textoPlazo(null)).toBe("El mismo día del mes siguiente");
    expect(textoPlazo(1)).toBe("A 1 día");
    expect(textoPlazo(14)).toBe("A 14 días");
    expect(textoFaltantes(["razon_social", "ruc", "direccion"])).toBe("razón social, RUC y dirección fiscal");
  });

  it("líneas del emisor como en el PDF", () => {
    expect(
      lineasEmisor({
        direccion: "AV. LOS PINOS 123",
        urbanizacion: "SECTOR CENTRAL",
        departamento: "LA LIBERTAD",
        provincia: "TRUJILLO",
        distrito: "TRUJILLO",
      }),
    ).toEqual({
      direccion: "AV. LOS PINOS 123 SECTOR CENTRAL",
      ubicacion: "LA LIBERTAD - TRUJILLO - TRUJILLO",
      establecimiento: "AV. LOS PINOS 123-SECTOR CENTRAL LA LIBERTAD-TRUJILLO-TRUJILLO",
    });
    expect(lineasEmisor({ direccion: "CALLE 1", establecimiento: "LOCAL 2" }).establecimiento).toBe("LOCAL 2");
  });
});

// ───────────────────────────── usar como base ─────────────────────────────

function detalle(cambios: Partial<PreliminarDetalle["entrada"]> = {}, extra: Partial<PreliminarDetalle> = {}): PreliminarDetalle {
  return {
    id: 3,
    numero: 3,
    numero_texto: "P-0003",
    formato: "preliminar_sunat",
    cliente_id: 7,
    cliente_ruc: "20888888882",
    cliente_razon_social: "AGRICOLA DE PRUEBA S.A.C.",
    fecha_emision: "2026-09-12",
    descripcion: DESCRIPCION_PRINCIPALES,
    valor_venta: "16380.00",
    igv: "2948.40",
    importe_total: "19328.40",
    detraccion_monto: "1932.84",
    neto_pendiente: "17395.56",
    origen: "calendario",
    created_at: "2026-09-12T10:00:00Z",
    pdf_url: "/api/preliminares/3/pdf",
    calculo: {} as PreliminarDetalle["calculo"],
    entrada: {
      numero_preliminar: 3,
      formato: "preliminar_sunat",
      cliente: { ruc: "20888888882", razon_social: "AGRICOLA DE PRUEBA S.A.C.", direccion: "CAR. 500" },
      fecha_emision: "2026-09-12",
      items: [{ cantidad: "1", unidad: "UNIDAD", descripcion: DESCRIPCION_PRINCIPALES, valor_unitario: "16380.00" }],
      detraccion: { aplica: "auto" },
      forma_pago: "credito",
      dias_credito: null,
      fecha_vencimiento: null,
      cuotas: null,
      observacion: null,
      ...cambios,
    },
    ...extra,
  };
}

describe("formularioDesdePreliminar (usar como base)", () => {
  const ctx = { hoy: HOY, buses: BUSES, clientes: [cliente(7)] };

  it("una preliminar del calendario vuelve al calendario con el tipo, las semanas y los buses", () => {
    const { form, avisos, clienteFaltante } = formularioDesdePreliminar(detalle(), ctx);
    expect(form.origen).toBe("calendario");
    expect(form.tipo).toBe("principales");
    expect(form.semanas).toEqual([{ anio: 2026, semana: 29 }, { anio: 2026, semana: 30 }]);
    expect(form.todosLosBuses).toBe(true); // las tres placas son toda la flota
    // El mismo rango impreso, con el inicio y el fin fijados.
    expect(form.desdeFijo).toBe("2026-07-13");
    expect(form.hastaFijo).toBe("2026-07-25");
    expect(form.descripcion).toBeNull(); // la automática
    expect(form.clienteId).toBe(7);
    expect(form.fechaEmision).toBe(HOY); // nueva preliminar: fecha de hoy
    expect(form.vencimiento).toBe("mes_siguiente");
    expect(form.detraccion).toBe("cliente");
    // Los ítems quedan listos por si el usuario prefiere escribir a mano.
    expect(form.items[0]).toMatchObject({ valor_unitario: "16380.00", cantidad: "1", unidad: "UNIDAD" });
    expect(avisos).toHaveLength(1);
    expect(avisos[0]).toMatch(/mismo rango de la P-0003 \(del 13\/07\/2026 al 25\/07\/2026\)/);
    expect(clienteFaltante).toBeNull();
  });

  it("una pedida por fechas con semanas incompletas repite el mismo rango (no las semanas enteras)", () => {
    const desc = DESCRIPCION_PRINCIPALES.replace("EN LA SEMANA 29 Y 30", "EN LA SEMANA 38 Y 39")
      .replace("DESDE EL 13/07/2026", "DESDE EL 15/09/2026")
      .replace("HASTA EL 25/07/2026", "HASTA EL 23/09/2026");
    const { form } = formularioDesdePreliminar(
      detalle({ items: [{ cantidad: "1", unidad: "UNIDAD", descripcion: desc, valor_unitario: "8190.00" }] }),
      ctx,
    );
    expect(form.modoRango).toBe("semanas");
    expect(form.semanas).toEqual([{ anio: 2026, semana: 38 }, { anio: 2026, semana: 39 }]);
    expect(solicitudDe(form).payload).toMatchObject({
      semanas: [38, 39],
      anio: 2026,
      desde: "2026-09-15",
      hasta: "2026-09-23",
    });
  });

  it("una semana pedida que el rango no toca (no tuvo trabajo) se deja fuera", () => {
    const desc = DESCRIPCION_PRINCIPALES.replace("EN LA SEMANA 29 Y 30", "EN LA SEMANA 38 Y 39")
      .replace("DESDE EL 13/07/2026", "DESDE EL 22/09/2026")
      .replace("HASTA EL 25/07/2026", "HASTA EL 26/09/2026");
    const { form } = formularioDesdePreliminar(
      detalle({ items: [{ cantidad: "1", unidad: "UNIDAD", descripcion: desc, valor_unitario: "100.00" }] }),
      ctx,
    );
    expect(form.semanas).toEqual([{ anio: 2026, semana: 39 }]);
    expect(solicitudDe(form).payload).toMatchObject({ semanas: [39], desde: "2026-09-22", hasta: "2026-09-26" });
  });

  it("buses elegidos por placa y domingo inicial fijado a mano", () => {
    const desc = DESCRIPCION_INTERNOS.replace("DESDE EL 20/07/2026", "DESDE EL 19/07/2026");
    const { form } = formularioDesdePreliminar(
      detalle({ items: [{ cantidad: "1", unidad: "UNIDAD", descripcion: desc, valor_unitario: "660.00" }] }),
      ctx,
    );
    expect(form.tipo).toBe("internos");
    expect(form.todosLosBuses).toBe(false);
    expect(form.busIds).toEqual([3]);
    expect(form.semanas).toEqual([{ anio: 2026, semana: 30 }]);
    expect(form.desdeFijo).toBe("2026-07-19");
    expect(form.hastaFijo).toBe("2026-07-25");
  });

  it("si la original no llevaba todos los buses, lo avisa", () => {
    const desc = DESCRIPCION_INTERNOS;
    const { avisos } = formularioDesdePreliminar(
      detalle({ items: [{ cantidad: "1", unidad: "UNIDAD", descripcion: desc, valor_unitario: "660.00" }] }),
      ctx,
    );
    expect(avisos).toContainEqual(expect.stringMatching(/buses de la P-0003 \(GHI-789\)/));
  });

  it("semanas que cruzan el año", () => {
    const desc = DESCRIPCION_PRINCIPALES.replace("EN LA SEMANA 29 Y 30", "EN LA SEMANA 53 Y 1")
      .replace("DESDE EL 13/07/2026", "DESDE EL 28/12/2026")
      .replace("HASTA EL 25/07/2026", "HASTA EL 09/01/2027");
    const { form } = formularioDesdePreliminar(
      detalle({ items: [{ cantidad: "1", unidad: "UNIDAD", descripcion: desc, valor_unitario: "16380.00" }] }),
      ctx,
    );
    expect(form.semanas).toEqual([{ anio: 2026, semana: 53 }, { anio: 2027, semana: 1 }]);
  });

  it("otra descripción: ítems a mano con las condiciones de la original", () => {
    const { form, avisos } = formularioDesdePreliminar(
      detalle(
        {
          items: [
            { cantidad: "2", unidad: "VIAJE", descripcion: "VIAJE A ZONA NORTE", valor_unitario: "175.00" },
            { cantidad: "1", unidad: "UNIDAD", descripcion: "PEAJES", valor_unitario: "30.00" },
          ],
          forma_pago: "credito",
          dias_credito: 10,
          detraccion: { aplica: "si" },
          observacion: "ORDEN 55",
          formato: "factura_sunat",
        },
        { origen: "manual" },
      ),
      ctx,
    );
    expect(form.origen).toBe("manual");
    expect(form.items.map((i) => i.descripcion)).toEqual(["VIAJE A ZONA NORTE", "PEAJES"]);
    expect(form.vencimiento).toBe("dias");
    expect(form.diasCredito).toBe("10");
    expect(form.detraccion).toBe("si");
    expect(form.observacion).toBe("ORDEN 55");
    expect(form.formato).toBe("factura_sunat");
    expect(avisos).toEqual([]);
  });

  it("fecha de vencimiento fija (avisa si ya pasó), contado y cuotas a mano", () => {
    const pasada = formularioDesdePreliminar(detalle({ fecha_vencimiento: "2026-10-01" }), ctx);
    expect(pasada.form.vencimiento).toBe("fecha");
    expect(pasada.form.fechaVencimiento).toBe("2026-10-01");
    expect(pasada.avisos[0]).toMatch(/ya pasó/);

    const contado = formularioDesdePreliminar(detalle({ forma_pago: "contado" }), ctx);
    expect(contado.form.formaPago).toBe("contado");

    const cuotas = formularioDesdePreliminar(
      detalle({ cuotas: [{ fecha_vencimiento: "2026-10-12", monto: "100.00" }, { fecha_vencimiento: "2026-11-12", monto: "100.00" }] }),
      ctx,
    );
    expect(cuotas.form.vencimiento).toBe("cliente");
    expect(cuotas.avisos[0]).toMatch(/2 cuotas/);
  });

  it("cliente borrado: se busca por RUC y, si no está, se ofrece guardarlo", () => {
    const porRuc = formularioDesdePreliminar(detalle({}, { cliente_id: null }), {
      ...ctx,
      clientes: [cliente(9)],
    });
    expect(porRuc.form.clienteId).toBe(9);

    const sinCliente = formularioDesdePreliminar(detalle({}, { cliente_id: null }), { ...ctx, clientes: [] });
    expect(sinCliente.form.clienteId).toBeNull();
    expect(sinCliente.clienteFaltante).toEqual({
      ruc: "20888888882",
      razon_social: "AGRICOLA DE PRUEBA S.A.C.",
      direccion: "CAR. 500",
    });
  });

  it("un bus que ya no está en la flota: todos los buses y un aviso", () => {
    const { form, avisos } = formularioDesdePreliminar(detalle(), { ...ctx, buses: BUSES.slice(0, 2) });
    expect(form.todosLosBuses).toBe(true);
    expect(avisos).toContainEqual(expect.stringMatching(/ya no está en tu flota/));
  });
});

// ───────────────────────────── errores de la API ─────────────────────────────

describe("leerErrorApi", () => {
  it("usa el mensaje del backend tal cual", () => {
    const e = new Error('422 Unprocessable Entity: {"detail":"Faltan datos del emisor para la preliminar: RUC."}');
    expect(leerErrorApi(e)).toEqual({
      mensaje: "Faltan datos del emisor para la preliminar: RUC.",
      campos: {},
      estado: 422,
    });
  });

  it("traduce los errores de validación y los asocia al campo del formulario", () => {
    const detalleErr = [
      { loc: ["body", "items", 0, "valor_unitario"], msg: "Input should be greater than 0", type: "greater_than", ctx: { gt: 0 } },
      { loc: ["body", "fecha_emision"], msg: "Input should be a valid date", type: "date_from_datetime_parsing" },
      { loc: ["body"], msg: "Value error, indica `cliente_id` o `cliente` (uno de los dos)", type: "value_error" },
    ];
    const e = new Error(`422 Unprocessable Entity: ${JSON.stringify({ detail: detalleErr })}`);
    const r = leerErrorApi(e);
    expect(r.estado).toBe(422);
    expect(r.campos).toEqual({
      "items.0.valor_unitario": "Debe ser mayor que 0.",
      fechaEmision: "No es una fecha válida.",
    });
    expect(r.mensaje).toContain("Valor unitario (ítem 1): debe ser mayor que 0");
    expect(r.mensaje).toContain("indica `cliente_id` o `cliente`");
    expect(r.mensaje).not.toMatch(/Input should/);
  });

  it("un texto demasiado largo dice el máximo y cuántos tiene, como en 'Mi empresa'", () => {
    const detalleErr = [
      {
        loc: ["body", "razon_social"],
        msg: "String should have at most 200 characters",
        type: "string_too_long",
        input: "X".repeat(201),
        ctx: { max_length: 200 },
      },
    ];
    const r = leerErrorApi(new Error(`422 Unprocessable Entity: ${JSON.stringify({ detail: detalleErr })}`));
    expect(r.campos).toEqual({ razon_social: "Máximo 200 caracteres (tiene 201)." });
    expect(r.mensaje).toBe("Revisa estos datos: Razón social: máximo 200 caracteres (tiene 201).");
  });

  it("red caída, servidor caído, conflicto y 404", () => {
    expect(leerErrorApi(new TypeError("Failed to fetch")).mensaje).toMatch(/conectar/);
    expect(leerErrorApi(new Error("500 Internal Server Error: Internal Server Error")).mensaje).toMatch(
      /servidor/,
    );
    expect(leerErrorApi(new Error("409 Conflict: algo")).estado).toBe(409);
    expect(leerErrorApi(new Error("404 Not Found: x")).mensaje).toMatch(/No se encontró/);
  });
});

// ───────────────────────────── api.* con fetch simulado ─────────────────────────────

type FetchSimulado = (input: string, init?: RequestInit) => Promise<Response>;
let fetchMock: ReturnType<typeof vi.fn<FetchSimulado>>;

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("api de preliminares", () => {
  beforeEach(() => {
    fetchMock = vi.fn<FetchSimulado>();
    vi.stubGlobal("fetch", fetchMock);
    setCsrfToken("tok-1");
    setOnUnauthorized(vi.fn());
  });

  function llamada(n = 0) {
    const [url, init] = fetchMock.mock.calls[n];
    return { url, init: init ?? {}, headers: (init?.headers ?? {}) as Record<string, string> };
  }

  it("calcular desde el calendario manda solo_calculo=true y generar, false", async () => {
    fetchMock.mockImplementation(async () => json(200, {}));
    await api.calcularDesdeCalendario({ cliente_id: 1, tipo: "principales", semanas: [40] });
    await api.generarDesdeCalendario({ cliente_id: 1, tipo: "principales", semanas: [40] });
    expect(llamada(0).url).toBe("/api/preliminares/desde-calendario");
    expect(JSON.parse(String(llamada(0).init.body))).toMatchObject({ solo_calculo: true, semanas: [40] });
    expect(JSON.parse(String(llamada(1).init.body))).toMatchObject({ solo_calculo: false });
    expect(llamada(1).headers["X-CSRF-Token"]).toBe("tok-1");
  });

  it("rutas de cálculo, generación, clientes, emisor e historial", async () => {
    fetchMock.mockImplementation(async () => json(200, []));
    await api.calcularPreliminar({ cliente_id: 1, items: [] });
    await api.generarPreliminar({ cliente_id: 1, items: [] });
    await api.listPreliminares(50, 100);
    await api.updateEmisorFacturacion({ ruc: "20999999991" });
    await api.updateClienteFacturacion(4, { dias_credito: null });
    expect(fetchMock.mock.calls.map(([url, init]) => `${init?.method ?? "GET"} ${url}`)).toEqual([
      "POST /api/preliminares/calcular",
      "POST /api/preliminares",
      "GET /api/preliminares?limite=50&desplazamiento=100",
      "PUT /api/preliminares/emisor",
      "PATCH /api/preliminares/clientes/4",
    ]);
    expect(api.preliminarPdfUrl(5)).toBe("/api/preliminares/5/pdf");
    expect(api.preliminarPdfUrl(5, true)).toBe("/api/preliminares/5/pdf?inline=true");
  });

  it("la vista previa devuelve el PDF como archivo, con CSRF", async () => {
    fetchMock.mockResolvedValue(new Response(new Blob(["%PDF-1.7"], { type: "application/pdf" }), { status: 200 }));
    const pdf = await api.vistaPreviaDesdeCalendario({ cliente_id: 1, tipo: "internos", semanas: [30] });
    expect(await pdf.text()).toBe("%PDF-1.7");
    const { url, init, headers } = llamada();
    expect(url).toBe("/api/preliminares/desde-calendario/vista-previa");
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("include");
    expect(headers["X-CSRF-Token"]).toBe("tok-1");

    fetchMock.mockResolvedValue(json(200, {}));
    await api.vistaPreviaPreliminar({ cliente_id: 1, items: [] });
    expect(llamada(1).url).toBe("/api/preliminares/vista-previa");
  });

  it("un error de la vista previa llega con el detalle del backend", async () => {
    fetchMock.mockResolvedValue(json(422, { detail: "Faltan datos del emisor para la preliminar: RUC." }));
    let error: unknown = null;
    try {
      await api.vistaPreviaPreliminar({ cliente_id: 1, items: [] });
    } catch (e) {
      error = e;
    }
    expect(leerErrorApi(error).mensaje).toBe("Faltan datos del emisor para la preliminar: RUC.");
  });
});
