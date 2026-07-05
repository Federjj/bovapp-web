/**
 * Paleta oficial de colores por bus — sincronizada con el backend
 * (`Backend/src/bovapp/api/buses.py::BUS_COLOR_PALETTE` y la migration
 * `c3d5e7f9a2b4_add_bus_color.py`). Si se agrega o cambia un color acá,
 * actualizar también los otros dos lados.
 *
 * Valores Tailwind 500 — vibrantes, distinguibles unos de otros,
 * accesibles con contraste alto sobre fondo blanco.
 */
export const BUS_COLOR_PALETTE = [
  { hex: "#EF4444", label: "Rojo" },
  { hex: "#F97316", label: "Naranja" },
  { hex: "#EAB308", label: "Amarillo" },
  { hex: "#22C55E", label: "Verde" },
  { hex: "#06B6D4", label: "Cyan" },
  { hex: "#3B82F6", label: "Azul" },
  { hex: "#A855F7", label: "Morado" },
  { hex: "#EC4899", label: "Rosa" },
] as const;

export type BusColorHex = (typeof BUS_COLOR_PALETTE)[number]["hex"];

/** Fallback si un bus viene sin color (backend siempre auto-asigna,
 *  pero por si acaso durante migración/transición). */
export const DEFAULT_BUS_COLOR = "#0EA5E9"; // brand cyan

/** Normaliza un color null/undefined a hex válido. */
export function busColorOr(
  color: string | null | undefined,
  fallback: string = DEFAULT_BUS_COLOR,
): string {
  return color ?? fallback;
}

/** Ajusta un hex color con alpha 0-1 para overlays y backgrounds sutiles.
 *  ej: `busColorAlpha("#EF4444", 0.15)` → `"rgba(239, 68, 68, 0.15)"` */
export function busColorAlpha(hex: string, alpha: number): string {
  const clean = hex.replace("#", "");
  if (clean.length !== 6) return hex;
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}
