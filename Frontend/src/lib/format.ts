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

export function monthShortLabel(year: number, month: number): string {
  const d = new Date(year, month - 1, 1);
  const label = d.toLocaleDateString("es-PE", { month: "short" });
  return label.charAt(0).toUpperCase() + label.slice(1);
}

function pad2(n: number): string {
  return String(n).padStart(2, "0");
}

export function toISODate(d: Date): string {
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}

export function lastDayOfMonth(year: number, month: number): number {
  return new Date(year, month, 0).getDate();
}

export function formatPeriod(desde: string, hasta: string): string {
  const [dy, dm, dd] = desde.split("-").map(Number);
  const [hy, hm, hd] = hasta.split("-").map(Number);
  const a = new Date(dy, dm - 1, dd);
  const b = new Date(hy, hm - 1, hd);
  const sameYear = dy === hy;
  const sameMonth = sameYear && dm === hm;
  const aFmt = a.toLocaleDateString("es-PE", {
    day: "numeric",
    month: sameMonth ? undefined : "short",
    year: sameYear ? undefined : "numeric",
  });
  const bFmt = b.toLocaleDateString("es-PE", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
  return `${aFmt} – ${bFmt}`;
}

export interface PeriodRange {
  desde: string;
  hasta: string;
}

export function presetRange(
  preset: "this_month" | "last_month" | "last_3_months" | "last_6_months" | "this_year" | "last_year",
  today: Date = new Date()
): PeriodRange {
  const y = today.getFullYear();
  const m = today.getMonth() + 1;
  switch (preset) {
    case "this_month":
      return {
        desde: toISODate(new Date(y, m - 1, 1)),
        hasta: toISODate(new Date(y, m - 1, lastDayOfMonth(y, m))),
      };
    case "last_month": {
      const lm = m === 1 ? 12 : m - 1;
      const ly = m === 1 ? y - 1 : y;
      return {
        desde: toISODate(new Date(ly, lm - 1, 1)),
        hasta: toISODate(new Date(ly, lm - 1, lastDayOfMonth(ly, lm))),
      };
    }
    case "last_3_months": {
      const start = new Date(y, m - 3, 1);
      return {
        desde: toISODate(start),
        hasta: toISODate(new Date(y, m - 1, lastDayOfMonth(y, m))),
      };
    }
    case "last_6_months": {
      const start = new Date(y, m - 6, 1);
      return {
        desde: toISODate(start),
        hasta: toISODate(new Date(y, m - 1, lastDayOfMonth(y, m))),
      };
    }
    case "this_year":
      return { desde: `${y}-01-01`, hasta: `${y}-12-31` };
    case "last_year":
      return { desde: `${y - 1}-01-01`, hasta: `${y - 1}-12-31` };
  }
}

/** Calcula el rango anterior del mismo tamaño en días, para deltas (vs período previo). */
export function previousPeriod(desde: string, hasta: string): PeriodRange {
  const [dy, dm, dd] = desde.split("-").map(Number);
  const [hy, hm, hd] = hasta.split("-").map(Number);
  const a = new Date(dy, dm - 1, dd);
  const b = new Date(hy, hm - 1, hd);
  const days = Math.round((b.getTime() - a.getTime()) / 86_400_000) + 1;
  const prevHasta = new Date(a);
  prevHasta.setDate(prevHasta.getDate() - 1);
  const prevDesde = new Date(prevHasta);
  prevDesde.setDate(prevDesde.getDate() - (days - 1));
  return { desde: toISODate(prevDesde), hasta: toISODate(prevHasta) };
}
