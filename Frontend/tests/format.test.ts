/**
 * Pruebas de `src/lib/format.ts`: formato de montos en soles, etiquetas de
 * mes (locale es-PE), utilidades del calendario (relleno de la grilla, último
 * día del mes, fecha ISO local) y cálculo de períodos del dashboard
 * (presets y período anterior del mismo tamaño).
 *
 * Todas las fechas son fijas; la zona horaria la fija vitest.config.ts.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  formatPeriod,
  formatSoles,
  lastDayOfMonth,
  monthLabel,
  monthShortLabel,
  padStart,
  presetRange,
  previousPeriod,
  toISODate,
} from "@/lib/format";

/** Las abreviaturas de mes llevan punto según la versión de ICU ("ene." o
 * "ene"); se comparan sin puntos para no depender de ese detalle. */
const sinPuntos = (s: string) => s.replace(/\./g, "");

/** El prefijo "S/" va seguido de un espacio de no separación (U+00A0) para
 * que el monto nunca se parta en dos líneas. */
const NBSP = String.fromCharCode(0xa0);

describe("formatSoles", () => {
  it("antepone S/ con espacio de no separación y usa coma de miles", () => {
    expect(formatSoles(1234.5)).toBe(`S/${NBSP}1,234.5`);
    expect(formatSoles(1_000_000)).toBe(`S/${NBSP}1,000,000`);
  });

  it("acepta montos como texto (formato Decimal del backend)", () => {
    expect(formatSoles("1500.00")).toBe(`S/${NBSP}1,500`);
    expect(formatSoles("120.50")).toBe(`S/${NBSP}120.5`);
  });

  it("redondea a dos decimales como máximo", () => {
    expect(formatSoles(0.456)).toBe(`S/${NBSP}0.46`);
    expect(formatSoles("99.999")).toBe(`S/${NBSP}100`);
  });

  it("sin prefijo devuelve solo el número", () => {
    expect(formatSoles(99.9, { prefix: false })).toBe("99.9");
    expect(formatSoles("2500", { prefix: false })).toBe("2,500");
  });

  it("un texto no numérico se muestra como cero, con o sin prefijo", () => {
    expect(formatSoles("abc")).toBe(`S/${NBSP}0`);
    expect(formatSoles("abc", { prefix: false })).toBe("0");
  });

  it("conserva el signo de los montos negativos", () => {
    expect(formatSoles(-250)).toBe(`S/${NBSP}-250`);
  });
});

describe("monthLabel y monthShortLabel", () => {
  it("el mes es 1-indexado y la etiqueta empieza en mayúscula", () => {
    expect(monthLabel(2026, 1)).toBe("Enero de 2026");
    expect(monthLabel(2026, 12)).toBe("Diciembre de 2026");
    // es-PE usa "setiembre"; se admite "septiembre" por versiones de ICU.
    expect(monthLabel(2026, 9)).toMatch(/^Se(p)?tiembre de 2026$/);
  });

  it("la etiqueta corta es el mes abreviado con mayúscula inicial", () => {
    expect(sinPuntos(monthShortLabel(2026, 1))).toBe("Ene");
    expect(sinPuntos(monthShortLabel(2026, 12))).toBe("Dic");
  });
});

describe("utilidades del calendario", () => {
  it("padStart devuelve el día de la semana del 1.º con lunes = 0", () => {
    expect(padStart(2026, 6)).toBe(0); // 1 jun 2026: lunes
    expect(padStart(2026, 9)).toBe(1); // 1 set 2026: martes
    expect(padStart(2026, 2)).toBe(6); // 1 feb 2026: domingo
    expect(padStart(2026, 11)).toBe(6); // 1 nov 2026: domingo
  });

  it("lastDayOfMonth considera años bisiestos y meses de 30/31 días", () => {
    expect(lastDayOfMonth(2024, 2)).toBe(29);
    expect(lastDayOfMonth(2026, 2)).toBe(28);
    expect(lastDayOfMonth(2026, 4)).toBe(30);
    expect(lastDayOfMonth(2026, 12)).toBe(31);
  });

  it("las pruebas de fechas corren en la zona horaria de Lima (UTC-5)", () => {
    // Si vitest.config.ts dejara de fijar la zona, las pruebas de "no saltar
    // de día" de abajo y de documentsShared perderían sentido en silencio.
    expect(new Date(2026, 8, 28, 12).getTimezoneOffset()).toBe(300);
  });

  it("toISODate usa la fecha local con ceros a la izquierda", () => {
    expect(toISODate(new Date(2026, 0, 5))).toBe("2026-01-05");
    // Casi medianoche local: no debe saltar al día siguiente (UTC).
    expect(toISODate(new Date(2026, 8, 28, 23, 59, 59))).toBe("2026-09-28");
  });
});

describe("formatPeriod", () => {
  it("mismo mes: el inicio muestra solo el día", () => {
    expect(sinPuntos(formatPeriod("2026-01-01", "2026-01-15"))).toBe("1 – 15 ene 2026");
  });

  it("meses distintos del mismo año: el inicio muestra día y mes", () => {
    expect(sinPuntos(formatPeriod("2026-01-05", "2026-02-10"))).toBe(
      "5 ene – 10 feb 2026",
    );
  });

  it("años distintos: ambos extremos muestran el año", () => {
    expect(sinPuntos(formatPeriod("2025-12-05", "2026-01-10"))).toBe(
      "5 dic 2025 – 10 ene 2026",
    );
  });
});

describe("presetRange", () => {
  const hoy = new Date(2026, 8, 28); // 28 set 2026

  it("this_month cubre del 1 al último día del mes actual", () => {
    expect(presetRange("this_month", hoy)).toEqual({
      desde: "2026-09-01",
      hasta: "2026-09-30",
    });
  });

  it("last_month en enero retrocede a diciembre del año anterior", () => {
    expect(presetRange("last_month", new Date(2026, 0, 15))).toEqual({
      desde: "2025-12-01",
      hasta: "2025-12-31",
    });
  });

  it("last_month en marzo termina el 28 de febrero (año no bisiesto)", () => {
    expect(presetRange("last_month", new Date(2026, 2, 31))).toEqual({
      desde: "2026-02-01",
      hasta: "2026-02-28",
    });
  });

  it("last_3_months incluye el mes actual y los dos anteriores", () => {
    expect(presetRange("last_3_months", hoy)).toEqual({
      desde: "2026-07-01",
      hasta: "2026-09-30",
    });
    expect(presetRange("last_3_months", new Date(2026, 0, 10))).toEqual({
      desde: "2025-11-01",
      hasta: "2026-01-31",
    });
  });

  it("last_6_months cruza el año cuando corresponde", () => {
    expect(presetRange("last_6_months", new Date(2026, 1, 10))).toEqual({
      desde: "2025-09-01",
      hasta: "2026-02-28",
    });
  });

  it("this_year y last_year cubren años calendario completos", () => {
    expect(presetRange("this_year", hoy)).toEqual({
      desde: "2026-01-01",
      hasta: "2026-12-31",
    });
    expect(presetRange("last_year", hoy)).toEqual({
      desde: "2025-01-01",
      hasta: "2025-12-31",
    });
  });

  describe("sin fecha explícita usa la fecha actual del sistema", () => {
    afterEach(() => {
      vi.useRealTimers();
    });

    it("this_month con el reloj congelado en febrero de 2024", () => {
      vi.useFakeTimers();
      vi.setSystemTime(new Date(2024, 1, 10, 12, 0, 0));
      expect(presetRange("this_month")).toEqual({
        desde: "2024-02-01",
        hasta: "2024-02-29",
      });
    });
  });
});

describe("previousPeriod", () => {
  it("un mes de 31 días devuelve los 31 días inmediatamente anteriores", () => {
    expect(previousPeriod("2026-03-01", "2026-03-31")).toEqual({
      desde: "2026-01-29",
      hasta: "2026-02-28",
    });
  });

  it("respeta el 29 de febrero en años bisiestos", () => {
    expect(previousPeriod("2024-03-01", "2024-03-31")).toEqual({
      desde: "2024-01-30",
      hasta: "2024-02-29",
    });
  });

  it("un solo día devuelve el día anterior", () => {
    expect(previousPeriod("2026-09-28", "2026-09-28")).toEqual({
      desde: "2026-09-27",
      hasta: "2026-09-27",
    });
  });

  it("una semana a inicio de año retrocede al año anterior", () => {
    expect(previousPeriod("2026-01-01", "2026-01-07")).toEqual({
      desde: "2025-12-25",
      hasta: "2025-12-31",
    });
  });

  it("un año completo devuelve el año anterior del mismo largo en días", () => {
    // 2025 tiene 365 días; los 365 días previos a 2025-01-01 empiezan el
    // 2024-01-02 porque 2024 es bisiesto.
    expect(previousPeriod("2025-01-01", "2025-12-31")).toEqual({
      desde: "2024-01-02",
      hasta: "2024-12-31",
    });
  });
});
