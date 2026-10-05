/**
 * Pruebas de catálogos y etiquetas de la web y de su sincronía con el backend:
 *
 * - Categorías de gasto (`CATEGORIES`/`CATEGORY_LABELS`) y alcances de gasto
 *   (`SCOPE_META`/`SCOPE_FILTER_OPTIONS`) contra los enums de
 *   `Backend/src/bovapp/models/expense.py`.
 * - Paleta de colores de bus (`src/lib/busColors.ts`) contra
 *   `Backend/src/bovapp/api/buses.py::BUS_COLOR_PALETTE` (mismo orden, porque
 *   el backend asigna por índice) y los helpers `busColorOr`/`busColorAlpha`.
 * - Etiquetas del gráfico "Gastos por categoría" del dashboard: se invoca el
 *   componente como función (no tiene hooks) y se inspecciona el árbol de
 *   elementos devuelto, sin renderizar React.
 *
 * Los archivos del backend solo se leen; si no existen (checkout parcial) las
 * pruebas de sincronía se omiten.
 */
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { isValidElement, type ReactNode } from "react";
import { describe, expect, it } from "vitest";
import { CATEGORIES, CATEGORY_LABELS } from "@/components/invoices/shared";
import { SCOPE_FILTER_OPTIONS, SCOPE_META } from "@/components/gastos/shared";
import {
  BUS_COLOR_PALETTE,
  DEFAULT_BUS_COLOR,
  busColorAlpha,
  busColorOr,
} from "@/lib/busColors";
import ExpensesBreakdown from "@/components/dashboard/ExpensesBreakdown";
import type { DashboardCategoryBreakdown, ExpenseCategory } from "@/lib/types";

const EXPENSE_MODEL = fileURLToPath(
  new URL("../../Backend/src/bovapp/models/expense.py", import.meta.url),
);
const BUSES_API = fileURLToPath(new URL("../../Backend/src/bovapp/api/buses.py", import.meta.url));
const hayBackend = existsSync(EXPENSE_MODEL) && existsSync(BUSES_API);

/** Valores de un `class X(str, enum.Enum)` de Python (líneas `NOMBRE = "valor"`). */
function valoresEnumPython(fuente: string, clase: string): string[] {
  const inicio = fuente.indexOf(`class ${clase}(`);
  if (inicio < 0) throw new Error(`No se encontró la clase ${clase}`);
  const resto = fuente.slice(inicio + 1);
  const fin = resto.search(/^class /m);
  const cuerpo = fin >= 0 ? resto.slice(0, fin) : resto;
  return [...cuerpo.matchAll(/^\s+[A-Z_]+\s*=\s*"([a-z_]+)"/gm)].map((m) => m[1]);
}

describe.skipIf(!hayBackend)("sincronía con los enums del backend", () => {
  const modelo = hayBackend ? readFileSync(EXPENSE_MODEL, "utf-8") : "";

  it("las categorías de gasto de la web son exactamente las del backend", () => {
    const backend = valoresEnumPython(modelo, "ExpenseCategory");
    expect(backend.length).toBeGreaterThan(0);
    expect([...CATEGORIES].sort()).toEqual([...backend].sort());
    expect(Object.keys(CATEGORY_LABELS).sort()).toEqual([...backend].sort());
  });

  it("los alcances de gasto de la web son exactamente los del backend", () => {
    const backend = valoresEnumPython(modelo, "ExpenseScope");
    expect(backend.length).toBeGreaterThan(0);
    expect(Object.keys(SCOPE_META).sort()).toEqual([...backend].sort());
    const opciones = SCOPE_FILTER_OPTIONS.map((o) => o.id).filter((id) => id !== "all");
    expect([...opciones].sort()).toEqual([...backend].sort());
  });

  it("la paleta de colores de bus coincide con la del backend y en el mismo orden", () => {
    const fuente = readFileSync(BUSES_API, "utf-8");
    const bloque = fuente.slice(fuente.indexOf("BUS_COLOR_PALETTE = ["));
    const lista = bloque.slice(0, bloque.indexOf("]"));
    const backend = [...lista.matchAll(/"(#[0-9A-Fa-f]{6})"/g)].map((m) => m[1].toUpperCase());
    expect(BUS_COLOR_PALETTE.map((c) => c.hex.toUpperCase())).toEqual(backend);
  });
});

describe("filtros y etiquetas de alcance de gasto", () => {
  it("el filtro empieza con 'Todos' y usa las mismas etiquetas que las insignias", () => {
    expect(SCOPE_FILTER_OPTIONS[0]).toEqual({ id: "all", label: "Todos" });
    for (const opt of SCOPE_FILTER_OPTIONS.slice(1)) {
      expect(opt.id).not.toBe("all");
      expect(opt.label).toBe(SCOPE_META[opt.id as keyof typeof SCOPE_META].label);
    }
  });

  it("no hay ids repetidos en el filtro", () => {
    const ids = SCOPE_FILTER_OPTIONS.map((o) => o.id);
    expect(new Set(ids).size).toBe(ids.length);
  });
});

describe("paleta y helpers de color de bus", () => {
  it("la paleta tiene colores hex #RRGGBB únicos con etiqueta", () => {
    const hexes = BUS_COLOR_PALETTE.map((c) => c.hex);
    expect(new Set(hexes).size).toBe(hexes.length);
    for (const c of BUS_COLOR_PALETTE) {
      expect(c.hex).toMatch(/^#[0-9A-F]{6}$/);
      expect(c.label.length).toBeGreaterThan(0);
    }
    expect(hexes).not.toContain(DEFAULT_BUS_COLOR);
  });

  it("busColorOr usa el color por defecto solo con null o undefined", () => {
    expect(busColorOr(null)).toBe(DEFAULT_BUS_COLOR);
    expect(busColorOr(undefined)).toBe(DEFAULT_BUS_COLOR);
    expect(busColorOr(null, "#000000")).toBe("#000000");
    expect(busColorOr("#EF4444")).toBe("#EF4444");
  });

  it("busColorAlpha convierte #RRGGBB a rgba con la opacidad pedida", () => {
    expect(busColorAlpha("#EF4444", 0.15)).toBe("rgba(239, 68, 68, 0.15)");
    expect(busColorAlpha("3B82F6", 1)).toBe("rgba(59, 130, 246, 1)");
    expect(busColorAlpha("#0ea5e9", 0)).toBe("rgba(14, 165, 233, 0)");
  });

  it("busColorAlpha devuelve el color sin tocar si no es #RRGGBB", () => {
    expect(busColorAlpha("#FFF", 0.5)).toBe("#FFF");
    expect(busColorAlpha("red", 0.5)).toBe("red");
  });
});

// ─── Gráfico "Gastos por categoría" del dashboard ───

interface FilaGrafico {
  name: string;
  value: number;
  color: string;
  key: ExpenseCategory;
}

/** Busca en el árbol de elementos el primer prop `data` que sea un arreglo
 * (el que recibe el <Pie> de recharts). */
function buscarDatosDelGrafico(nodo: ReactNode): FilaGrafico[] | null {
  if (Array.isArray(nodo)) {
    for (const hijo of nodo) {
      const r = buscarDatosDelGrafico(hijo);
      if (r) return r;
    }
    return null;
  }
  if (!isValidElement(nodo)) return null;
  const props = nodo.props as { data?: unknown; children?: ReactNode };
  if (Array.isArray(props.data)) return props.data as FilaGrafico[];
  return buscarDatosDelGrafico(props.children);
}

function datosDelGrafico(breakdown: DashboardCategoryBreakdown[]): FilaGrafico[] {
  const arbol = ExpensesBreakdown({ breakdown });
  const datos = buscarDatosDelGrafico(arbol);
  if (!datos) throw new Error("No se encontró el prop data del gráfico");
  return datos;
}

describe("ExpensesBreakdown: etiquetas por categoría", () => {
  it("traduce las categorías conocidas y convierte los montos a número", () => {
    const datos = datosDelGrafico([
      { categoria: "combustible", total: "1200.50", count: 4 },
      { categoria: "soat_seguro", total: "300", count: 1 },
    ]);
    expect(datos.map((d) => d.name)).toEqual(["Combustible", "SOAT / Seguro"]);
    expect(datos.map((d) => d.value)).toEqual([1200.5, 300]);
    expect(datos.map((d) => d.key)).toEqual(["combustible", "soat_seguro"]);
  });

  it("todas las categorías que maneja la web tienen etiqueta en español en el gráfico", () => {
    const esperadas = CATEGORIES.filter((c) => c !== "adelanto_sueldo");
    const datos = datosDelGrafico(
      esperadas.map((c) => ({
        categoria: c,
        total: "10",
        count: 1,
      })),
    );
    // Sin esta comprobación el bucle pasaría en vacío si el gráfico no
    // recibiera filas.
    expect(datos.map((d) => d.key)).toEqual(esperadas);
    for (const d of datos) {
      expect(d.name).toBe(CATEGORY_LABELS[d.key]);
    }
    // Cada categoría conocida tiene su propio color, distinto del de relleno.
    const colores = datos.map((d) => d.color);
    expect(colores).not.toContain("var(--fg-3)");
    expect(new Set(colores).size).toBe(colores.length);
  });

  it("el adelanto de sueldo llega al gráfico con su monto y su clave para el drill-down", () => {
    // Asegura que la prueba marcada como BUG de abajo falla solo por la
    // etiqueta y el color, no porque la fila falte o el monto se pierda.
    const datos = datosDelGrafico([
      { categoria: "sueldo", total: "480", count: 4 },
      { categoria: "adelanto_sueldo", total: "240", count: 2 },
    ]);
    expect(datos).toHaveLength(2);
    expect(datos[1].key).toBe("adelanto_sueldo");
    expect(datos[1].value).toBe(240);
    expect(datos[0].name).toBe("Sueldo");
  });

  it.fails(
    "BUG: 'adelanto_sueldo' se muestra con su clave cruda y color de relleno en vez de 'Adelanto de sueldo'",
    () => {
      const [fila] = datosDelGrafico([
        { categoria: "adelanto_sueldo", total: "240", count: 2 },
      ]);
      expect(fila.name).toBe("Adelanto de sueldo");
      expect(fila.color).not.toBe("var(--fg-3)");
    },
  );
});
