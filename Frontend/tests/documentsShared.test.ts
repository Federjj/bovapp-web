/**
 * Pruebas de los helpers del módulo Documentos
 * (`src/components/documents/shared.tsx`): días hasta el vencimiento,
 * etiqueta de vencimiento (umbrales de 0, 30 y 45 días, singular/plural),
 * formato de fecha y tamaño de archivo, e icono/color/franja por extensión.
 *
 * El reloj se congela con vi.useFakeTimers + setSystemTime; la zona horaria
 * la fija vitest.config.ts (America/Lima).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { File as FileIcon, FileImage, FileSpreadsheet, FileText } from "lucide-react";
import {
  daysUntil,
  expiryBadge,
  formatDate,
  formatFileSize,
  iconForExtension,
  isImageExtension,
  isPdfExtension,
  stripeForExtension,
} from "@/components/documents/shared";

const sinPuntos = (s: string) => s.replace(/\./g, "");

/** Congela "hoy" en una hora local cualquiera del día indicado. */
function congelarHoy(y: number, m: number, d: number, h = 15, min = 30) {
  vi.setSystemTime(new Date(y, m - 1, d, h, min, 0));
}

beforeEach(() => {
  vi.useFakeTimers();
  congelarHoy(2026, 9, 28);
});

afterEach(() => {
  vi.useRealTimers();
});

describe("daysUntil", () => {
  it("devuelve null sin fecha o con una fecha inválida", () => {
    expect(daysUntil(null)).toBeNull();
    expect(daysUntil(undefined)).toBeNull();
    expect(daysUntil("")).toBeNull();
    expect(daysUntil("no-es-fecha")).toBeNull();
  });

  it("cuenta días calendario: hoy 0, mañana 1, ayer -1", () => {
    expect(daysUntil("2026-09-28")).toBe(0);
    expect(daysUntil("2026-09-29")).toBe(1);
    expect(daysUntil("2026-09-27")).toBe(-1);
  });

  it("ignora la hora actual (a las 23:59 mañana sigue a 1 día)", () => {
    congelarHoy(2026, 9, 28, 23, 59);
    expect(daysUntil("2026-09-29")).toBe(1);
    congelarHoy(2026, 9, 28, 0, 0);
    expect(daysUntil("2026-09-29")).toBe(1);
  });

  it("cruza meses y años correctamente", () => {
    expect(daysUntil("2026-11-12")).toBe(45);
    congelarHoy(2026, 12, 31);
    expect(daysUntil("2027-01-01")).toBe(1);
    congelarHoy(2024, 2, 28);
    expect(daysUntil("2024-03-01")).toBe(2); // 2024 es bisiesto
  });

  it("acepta un ISO con hora y compara solo el día", () => {
    expect(daysUntil("2026-09-30T08:00:00")).toBe(2);
  });
});

describe("expiryBadge", () => {
  it("sin fecha o con fecha inválida no hay etiqueta", () => {
    expect(expiryBadge(null)).toBeNull();
    expect(expiryBadge(undefined)).toBeNull();
    expect(expiryBadge("xx")).toBeNull();
  });

  it("vence hoy", () => {
    const b = expiryBadge("2026-09-28");
    expect(b?.label).toBe("Vence hoy");
    expect(b?.fullLabel).toBe("Vence hoy");
    expect(b?.tone).toContain("warn");
  });

  it("vence mañana usa singular en la versión larga", () => {
    const b = expiryBadge("2026-09-29");
    expect(b?.label).toBe("Vence en 1d");
    expect(b?.fullLabel).toBe("Vence en 1 día");
    expect(b?.tone).toContain("warn");
  });

  it("dentro de 45 días (ventana de avisos) muestra la cuenta regresiva", () => {
    const b = expiryBadge("2026-11-12");
    expect(b?.label).toBe("Vence en 45d");
    expect(b?.fullLabel).toBe("Vence en 45 días");
    expect(b?.tone).toContain("warn");
  });

  it("a 46 días o más muestra la fecha con tono neutro", () => {
    const b = expiryBadge("2026-11-13");
    expect(b).not.toBeNull();
    expect(sinPuntos(b!.label)).toBe("13 nov 2026");
    expect(sinPuntos(b!.fullLabel)).toBe("Vence 13 nov 2026");
    expect(b!.tone).not.toContain("warn");
    expect(b!.tone).not.toContain("not-worked");
  });

  it("vencido ayer usa singular y tono de alerta", () => {
    const b = expiryBadge("2026-09-27");
    expect(b?.label).toBe("Vencido hace 1d");
    expect(b?.fullLabel).toBe("Vencido hace 1 día");
    expect(b?.tone).toContain("not-worked");
  });

  it("hasta 30 días vencido muestra los días; desde 31 solo 'Vencido'", () => {
    const b30 = expiryBadge("2026-08-29");
    expect(b30?.label).toBe("Vencido hace 30d");
    expect(b30?.fullLabel).toBe("Vencido hace 30 días");

    const b31 = expiryBadge("2026-08-28");
    expect(b31?.label).toBe("Vencido");
    expect(b31?.fullLabel).toBe("Vencido hace 31 días");
    expect(b31?.tone).toContain("not-worked");
  });

  it("el mismo documento cambia de etiqueta según avanza el reloj", () => {
    const vence = "2026-10-01";
    expect(expiryBadge(vence)?.label).toBe("Vence en 3d");
    congelarHoy(2026, 10, 1, 9, 0);
    expect(expiryBadge(vence)?.label).toBe("Vence hoy");
    congelarHoy(2026, 10, 2, 9, 0);
    expect(expiryBadge(vence)?.label).toBe("Vencido hace 1d");
  });
});

describe("formatDate (documentos)", () => {
  it("sin fecha devuelve una raya", () => {
    expect(formatDate(null)).toBe("—");
    expect(formatDate(undefined)).toBe("—");
    expect(formatDate("")).toBe("—");
  });

  it("una fecha yyyy-mm-dd se muestra como día, mes corto y año sin correrse de día", () => {
    expect(sinPuntos(formatDate("2026-05-21"))).toBe("21 may 2026");
    expect(sinPuntos(formatDate("2026-01-01"))).toBe("1 ene 2026");
  });

  it("una fecha-hora UTC se muestra en el día local (Lima, UTC-5)", () => {
    // Subido el 31 ago a las 21:00 hora de Lima.
    expect(sinPuntos(formatDate("2026-09-01T02:00:00Z"))).toBe("31 ago 2026");
  });

  it("un texto que no es fecha se devuelve tal cual", () => {
    expect(formatDate("pendiente")).toBe("pendiente");
  });
});

describe("formatFileSize", () => {
  it("bytes, KB sin decimales y MB con un decimal", () => {
    expect(formatFileSize(0)).toBe("0 B");
    expect(formatFileSize(1023)).toBe("1023 B");
    expect(formatFileSize(1024)).toBe("1 KB");
    expect(formatFileSize(250 * 1024)).toBe("250 KB");
    expect(formatFileSize(1024 * 1024)).toBe("1.0 MB");
    expect(formatFileSize(1.5 * 1024 * 1024)).toBe("1.5 MB");
  });
});

describe("iconos, tipos y franjas por extensión", () => {
  it("la extensión no distingue mayúsculas", () => {
    expect(iconForExtension("PDF")).toEqual({ Icon: FileText, color: "text-red-500" });
    expect(iconForExtension("Xlsx").Icon).toBe(FileSpreadsheet);
    expect(iconForExtension("JPEG").Icon).toBe(FileImage);
  });

  it("una extensión desconocida usa el icono genérico", () => {
    expect(iconForExtension("exe")).toEqual({ Icon: FileIcon, color: "text-fg-3" });
    expect(iconForExtension("")).toEqual({ Icon: FileIcon, color: "text-fg-3" });
  });

  it("isImageExtension reconoce formatos de foto de celular (HEIC/HEIF)", () => {
    expect(isImageExtension("HEIC")).toBe(true);
    expect(isImageExtension("heif")).toBe(true);
    expect(isImageExtension("png")).toBe(true);
    expect(isImageExtension("pdf")).toBe(false);
    expect(isImageExtension("svg")).toBe(false);
  });

  it("isPdfExtension solo acepta pdf", () => {
    expect(isPdfExtension("PDF")).toBe(true);
    expect(isPdfExtension("pdfx")).toBe(false);
    expect(isPdfExtension("docx")).toBe(false);
  });

  it("stripeForExtension agrupa por familia de archivo", () => {
    expect(stripeForExtension("pdf")).toBe("bg-red-500/50");
    expect(stripeForExtension("DOC")).toBe("bg-blue-500/50");
    expect(stripeForExtension("xlsm")).toBe("bg-emerald-500/50");
    expect(stripeForExtension("csv")).toBe("bg-emerald-500/50");
    expect(stripeForExtension("ppt")).toBe("bg-orange-500/50");
    expect(stripeForExtension("webp")).toBe("bg-violet-500/50");
    expect(stripeForExtension("json")).toBe("bg-amber-500/50");
    expect(stripeForExtension("zip")).toBe("bg-line-2");
  });
});
