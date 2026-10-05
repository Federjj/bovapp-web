/**
 * Pruebas de los helpers del módulo Facturas
 * (`src/components/invoices/shared.tsx`): reparto equitativo de un gasto
 * compartido entre buses (en centavos, la suma siempre da el total),
 * rebalanceo al editar la parte de un bus, etiquetas de factura y de
 * movimiento, formato de fecha y de tamaño, y el catálogo de categorías.
 */
import { describe, expect, it } from "vitest";
import {
  CATEGORIES,
  CATEGORY_LABELS,
  KIND_META,
  equalSplit,
  formatBytes,
  formatDate,
  invoiceLabel,
  movementLabel,
  rebalanceShares,
} from "@/components/invoices/shared";

const sinPuntos = (s: string) => s.replace(/\./g, "");
const NBSP = String.fromCharCode(0xa0);

/** Suma en centavos enteros los valores de un reparto. */
function sumaCentavos(partes: Record<number, string>): number {
  return Object.values(partes).reduce((acc, v) => acc + Math.round(Number(v) * 100), 0);
}

describe("equalSplit", () => {
  it("reparte 100 entre 3 buses y el centavo sobrante va al primero", () => {
    expect(equalSplit(100, [1, 2, 3])).toEqual({ 1: "33.34", 2: "33.33", 3: "33.33" });
  });

  it("reparte en partes exactas cuando la división es entera", () => {
    expect(equalSplit(90, [7, 8, 9])).toEqual({ 7: "30.00", 8: "30.00", 9: "30.00" });
  });

  it("evita errores de coma flotante (4.35 entre 2)", () => {
    expect(equalSplit(4.35, [1, 2])).toEqual({ 1: "2.18", 2: "2.17" });
  });

  it("con menos centavos que buses, algunos buses reciben 0.00", () => {
    expect(equalSplit(0.05, [1, 2, 3, 4, 5, 6])).toEqual({
      1: "0.01",
      2: "0.01",
      3: "0.01",
      4: "0.01",
      5: "0.01",
      6: "0.00",
    });
  });

  it("la suma de las partes es exactamente el total para montos variados", () => {
    const totales = [0.01, 1, 10.1, 33.33, 99.99, 100, 250.75, 1234.56, 9999.99];
    const grupos = [[1], [1, 2], [1, 2, 3], [1, 2, 3, 4, 5, 6, 7]];
    for (const total of totales) {
      for (const ids of grupos) {
        const partes = equalSplit(total, ids);
        expect(Object.keys(partes).map(Number)).toEqual(ids);
        expect(sumaCentavos(partes)).toBe(Math.round(total * 100));
        // Ninguna parte difiere de otra en más de un centavo.
        const centavos = Object.values(partes).map((v) => Math.round(Number(v) * 100));
        expect(Math.max(...centavos) - Math.min(...centavos)).toBeLessThanOrEqual(1);
      }
    }
  });

  it("total cero, negativo o no finito deja todas las partes en 0", () => {
    expect(equalSplit(0, [1, 2])).toEqual({ 1: "0", 2: "0" });
    expect(equalSplit(-10, [1, 2])).toEqual({ 1: "0", 2: "0" });
    expect(equalSplit(Number.NaN, [1, 2])).toEqual({ 1: "0", 2: "0" });
    expect(equalSplit(Number.POSITIVE_INFINITY, [1])).toEqual({ 1: "0" });
  });

  it("sin buses devuelve un reparto vacío", () => {
    expect(equalSplit(100, [])).toEqual({});
  });
});

describe("rebalanceShares", () => {
  it("al editar un bus, el resto del total se reparte entre los demás", () => {
    const prev = { 1: "33.34", 2: "33.33", 3: "33.33" };
    expect(rebalanceShares(prev, 1, "40", 100, [1, 2, 3])).toEqual({
      1: "40",
      2: "30.00",
      3: "30.00",
    });
  });

  it("el bus editado conserva el texto tal cual se escribió", () => {
    const r = rebalanceShares({ 1: "5", 2: "5" }, 2, "0.5", 10, [1, 2]);
    expect(r[2]).toBe("0.5");
    expect(r[1]).toBe("9.50");
  });

  it("si el bus editado supera el total, los demás quedan en 0", () => {
    const r = rebalanceShares({ 1: "50", 2: "50" }, 1, "150", 100, [1, 2]);
    expect(r).toEqual({ 1: "150", 2: "0" });
  });

  it("un valor vacío o no numérico cuenta como 0 y los demás cubren el total", () => {
    expect(rebalanceShares({ 1: "10", 2: "90" }, 1, "", 100, [1, 2, 3])).toEqual({
      1: "",
      2: "50.00",
      3: "50.00",
    });
    expect(rebalanceShares({ 1: "10", 2: "90" }, 1, "abc", 100, [1, 2, 3])).toEqual({
      1: "abc",
      2: "50.00",
      3: "50.00",
    });
  });

  it("un valor negativo cuenta como 0: los demás no reciben más que el total", () => {
    expect(rebalanceShares({ 1: "50", 2: "50" }, 1, "-20", 100, [1, 2])).toEqual({
      1: "-20",
      2: "100.00",
    });
  });

  it("con un solo bus solo cambia su valor", () => {
    expect(rebalanceShares({ 4: "100" }, 4, "80", 100, [4])).toEqual({ 4: "80" });
  });

  it("la parte editada más las redistribuidas suman el total", () => {
    const ids = [1, 2, 3, 4];
    const r = rebalanceShares(equalSplit(1000, ids), 3, "123.45", 1000, ids);
    expect(sumaCentavos(r)).toBe(100_000);
  });

  it("no modifica el objeto recibido", () => {
    const prev = Object.freeze({ 1: "50", 2: "50" });
    const r = rebalanceShares(prev, 1, "20", 100, [1, 2]);
    expect(prev).toEqual({ 1: "50", 2: "50" });
    expect(r).not.toBe(prev);
  });
});

describe("invoiceLabel", () => {
  it("usa serie-número cuando ambos existen", () => {
    expect(invoiceLabel({ id: 7, serie: "F001", numero: "00012345" })).toBe("F001-00012345");
  });

  it("sin serie o sin número cae a #id", () => {
    expect(invoiceLabel({ id: 7, serie: "F001", numero: null })).toBe("#7");
    expect(invoiceLabel({ id: 8, serie: null, numero: "123" })).toBe("#8");
    expect(invoiceLabel({ id: 9 })).toBe("#9");
    expect(invoiceLabel({ id: 10, serie: "", numero: "" })).toBe("#10");
  });
});

describe("movementLabel", () => {
  it("gasto con monto", () => {
    expect(sinPuntos(movementLabel("gasto", "2026-04-25", "304"))).toBe(
      `Gasto del 25 abr 2026 (S/${NBSP}304)`,
    );
  });

  it("ingreso sin monto no muestra paréntesis", () => {
    expect(sinPuntos(movementLabel("ingreso", "2026-04-25"))).toBe("Ingreso del 25 abr 2026");
    expect(sinPuntos(movementLabel("ingreso", "2026-04-25", null))).toBe(
      "Ingreso del 25 abr 2026",
    );
    expect(sinPuntos(movementLabel("ingreso", "2026-04-25", ""))).toBe("Ingreso del 25 abr 2026");
  });

  it("un monto 0 sí se muestra", () => {
    expect(movementLabel("gasto", "2026-04-25", 0)).toContain(`(S/${NBSP}0)`);
  });
});

describe("formatDate (facturas)", () => {
  it("sin fecha o con fecha incompleta devuelve una raya", () => {
    expect(formatDate(null)).toBe("—");
    expect(formatDate("")).toBe("—");
    expect(formatDate("2026-05")).toBe("—");
    expect(formatDate("basura")).toBe("—");
  });

  it("una fecha yyyy-mm-dd no se corre de día", () => {
    expect(sinPuntos(formatDate("2026-05-21"))).toBe("21 may 2026");
    expect(sinPuntos(formatDate("2026-05-21T10:15:00"))).toBe("21 may 2026");
  });

  // `fecha_subida` es un timestamptz que el backend serializa en UTC. Una
  // factura subida el 31 de agosto a las 21:00 en Lima llega como
  // "2026-09-01T02:00:00Z"; al usuario se le debe mostrar su día local, igual
  // que hace `formatDate` del módulo Documentos con el mismo dato.
  it.fails(
    "BUG: una fecha-hora UTC (fecha_subida) debe mostrarse en el día local del usuario",
    () => {
      expect(sinPuntos(formatDate("2026-09-01T02:00:00Z"))).toBe("31 ago 2026");
    },
  );
});

describe("formatBytes", () => {
  it("bytes, KB redondeados y MB con un decimal", () => {
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(1536)).toBe("2 KB");
    expect(formatBytes(15 * 1024 * 1024)).toBe("15.0 MB");
  });
});

describe("catálogos de facturas", () => {
  it("cada categoría seleccionable tiene etiqueta y no hay repetidas", () => {
    expect(new Set(CATEGORIES).size).toBe(CATEGORIES.length);
    for (const c of CATEGORIES) {
      expect(CATEGORY_LABELS[c]).toBeTruthy();
    }
    expect(Object.keys(CATEGORY_LABELS).sort()).toEqual([...CATEGORIES].sort());
  });

  it("el adelanto de sueldo se distingue del sueldo", () => {
    expect(CATEGORY_LABELS.adelanto_sueldo).toBe("Adelanto de sueldo");
    expect(CATEGORY_LABELS.sueldo).toBe("Sueldo");
  });

  it("los tipos de comprobante tienen etiqueta visible", () => {
    expect(KIND_META.gasto.label).toBe("Gasto");
    expect(KIND_META.ingreso.label).toBe("Ingreso");
    expect(KIND_META.indeterminado.label).toBe("Sin clasificar");
  });
});
