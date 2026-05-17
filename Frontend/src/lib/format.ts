const numberFmt = new Intl.NumberFormat("en-US", {
  minimumFractionDigits: 0,
  maximumFractionDigits: 2,
});

export function formatSoles(value: string | number, opts?: { prefix?: boolean }): string {
  const n = typeof value === "string" ? Number(value) : value;
  if (Number.isNaN(n)) return opts?.prefix === false ? "0" : "S/ 0";
  const formatted = numberFmt.format(n);
  return opts?.prefix === false ? formatted : `S/ ${formatted}`;
}

export function monthLabel(year: number, month: number): string {
  const d = new Date(year, month - 1, 1);
  const label = d.toLocaleDateString("es-PE", { month: "long", year: "numeric" });
  return label.charAt(0).toUpperCase() + label.slice(1);
}

/** Day-of-week of the 1st of the month, 0=Mon ... 6=Sun (to pad calendar grid). */
export function padStart(year: number, month: number): number {
  const jsDay = new Date(year, month - 1, 1).getDay(); // 0=Sun .. 6=Sat
  return (jsDay + 6) % 7;
}
