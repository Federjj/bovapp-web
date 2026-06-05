/** KpiCard (Fase 13.3.B — rediseño).
 *
 * Cards principales del dashboard. Audit + fixes:
 *  - Mini-orb 36px con bg del accent (antes icon 16px perdido)
 *  - Radial gradient sutil del accent en esquina superior derecha → presencia
 *    sin agregar peso visual (Apple-style soft accent)
 *  - Hover: border más visible + glow sutil del accent → feedback de "esto
 *    importa" sin convertir en botón
 *  - Sparkline con animación de entrada (600ms ease-out, stagger por index)
 *  - DeltaBadge ahora con bg-bg-deep + border (visible en ambos modos)
 *  - Active scale sutil al click (.pressable) — micro-feedback aunque no nav
 */
import { motion } from "framer-motion";
import { Area, AreaChart, ResponsiveContainer } from "recharts";
import { TrendingDown, TrendingUp, Minus } from "lucide-react";
import type { ReactNode } from "react";
import { Amount } from "@/components/ui";
import { useReducedMotionPref } from "@/lib/useMediaQuery";

export interface KpiSpark {
  value: number;
}

type Accent = "ink" | "worked" | "not-worked" | "brand";

interface AccentPalette {
  value: string;        // color del valor principal
  spark: string;        // color de la sparkline
  orb: string;          // background del orb del icono
  orbText: string;      // color del icono en el orb
  glow: string;         // shadow al hover
  decor: string;        // radial gradient decorativo en esquina
}

const PALETTES: Record<Accent, AccentPalette> = {
  ink: {
    value: "var(--ink)",
    spark: "var(--ink-3)",
    orb: "var(--bg-deep)",
    orbText: "var(--fg-2)",
    glow: "0 0 0 1px rgb(15 26 29 / 0.06), 0 8px 24px rgb(15 26 29 / 0.08)",
    decor:
      "radial-gradient(circle at 92% 0%, rgb(15 26 29 / 0.04), transparent 50%)",
  },
  brand: {
    value: "var(--teal-400)",
    spark: "var(--teal-400)",
    orb: "rgb(20 82 94 / 0.10)",
    orbText: "var(--teal-400)",
    glow: "0 0 0 1px rgb(20 82 94 / 0.18), 0 8px 32px rgb(20 82 94 / 0.18)",
    decor:
      "radial-gradient(circle at 92% 0%, rgb(20 82 94 / 0.08), transparent 55%)",
  },
  worked: {
    value: "var(--worked-strong)",
    spark: "var(--worked)",
    orb: "rgb(47 143 102 / 0.12)",
    orbText: "var(--worked-strong)",
    glow: "0 0 0 1px rgb(47 143 102 / 0.18), 0 8px 32px rgb(47 143 102 / 0.16)",
    decor:
      "radial-gradient(circle at 92% 0%, rgb(47 143 102 / 0.08), transparent 55%)",
  },
  "not-worked": {
    value: "var(--not-worked-strong)",
    spark: "var(--not-worked)",
    orb: "rgb(201 74 74 / 0.10)",
    orbText: "var(--not-worked-strong)",
    glow: "0 0 0 1px rgb(201 74 74 / 0.20), 0 8px 32px rgb(201 74 74 / 0.16)",
    decor:
      "radial-gradient(circle at 92% 0%, rgb(201 74 74 / 0.07), transparent 55%)",
  },
};

export default function KpiCard({
  label,
  value,
  prefix = "S/",
  deltaPct,
  spark,
  accent = "ink",
  icon,
  index = 0,
  hint,
}: {
  label: string;
  value: string | number;
  prefix?: string | null;
  deltaPct?: number | null;
  spark?: KpiSpark[];
  accent?: Accent;
  icon?: ReactNode;
  index?: number;
  hint?: string;
}) {
  const palette = PALETTES[accent];
  const hasSpark = spark && spark.length > 1;
  const gradId = `spark-grad-${accent}-${index}`;
  const reduce = useReducedMotionPref();

  return (
    <motion.div
      initial={
        reduce
          ? { opacity: 0 }
          : { opacity: 0, y: 8, boxShadow: "var(--shadow-1)" }
      }
      animate={{ opacity: 1, y: 0 }}
      transition={{
        duration: reduce ? 0.15 : 0.32,
        delay: reduce ? 0 : index * 0.06,
        ease: [0.2, 0.8, 0.2, 1],
      }}
      whileHover={
        reduce
          ? undefined
          : {
              y: -2,
              boxShadow: palette.glow,
              transition: { duration: 0.2, ease: [0.2, 0.8, 0.2, 1] },
            }
      }
      // pb aumentado (pb-10 = 40px) para reservar espacio para la sparkline
      // sin que el texto se pise. Antes era pb-7 (28px) y el chart h-12 (48px)
      // extendía 20px arriba del límite del contenido → overlap.
      className="group relative bg-surface rounded-[18px] border border-line shadow-1 p-5 pb-10 flex flex-col gap-3 overflow-hidden"
    >
      {/* Decoración: radial sutil del accent en esquina superior derecha */}
      <div
        className="absolute inset-0 pointer-events-none"
        style={{ background: palette.decor }}
        aria-hidden
      />

      {/* Todo el contenido tiene z-10 explícito para garantizar que esté
          arriba de la sparkline en el stacking order (la sparkline es el
          último child del DOM y sino se pintaría encima). */}
      <div className="flex items-start justify-between gap-2 relative z-10">
        <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] pt-1.5">
          {label}
        </div>
        {icon && (
          <div
            className="w-9 h-9 rounded-md grid place-items-center flex-none transition-transform duration-280 ease-out-soft group-hover:scale-105"
            style={{ background: palette.orb, color: palette.orbText }}
          >
            {icon}
          </div>
        )}
      </div>

      <div className="flex items-baseline gap-2 relative z-10">
        <Amount
          value={value}
          size="xl"
          prefix={prefix === null ? null : prefix}
          color={palette.value}
        />
      </div>

      <div className="flex items-center justify-between gap-2 relative z-10">
        <DeltaBadge pct={deltaPct} />
        {hint && (
          <span className="text-[11px] text-fg-2 font-medium">{hint}</span>
        )}
      </div>

      {hasSpark && (
        // Sparkline al bottom de la card con:
        //  - h-10 (más baja que antes 48px) → menor invasión vertical
        //  - opacity reducida (mantenida)
        //  - mask-image que hace fade-out en el TOP del chart → la línea
        //    nunca llega al área del texto. La parte de abajo queda full visible.
        <div
          className="absolute bottom-0 left-0 right-0 h-10 opacity-70 dark:opacity-50 pointer-events-none z-0"
          style={{
            maskImage:
              "linear-gradient(to top, black 0%, black 55%, transparent 100%)",
            WebkitMaskImage:
              "linear-gradient(to top, black 0%, black 55%, transparent 100%)",
          }}
        >
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={spark}>
              <defs>
                <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={palette.spark} stopOpacity={0.40} />
                  <stop offset="100%" stopColor={palette.spark} stopOpacity={0} />
                </linearGradient>
              </defs>
              <Area
                type="monotone"
                dataKey="value"
                stroke={palette.spark}
                strokeWidth={2}
                fill={`url(#${gradId})`}
                isAnimationActive
                animationDuration={600}
                animationBegin={index * 60 + 320}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </motion.div>
  );
}

function DeltaBadge({ pct }: { pct: number | null | undefined }) {
  if (pct === null || pct === undefined || !isFinite(pct)) {
    return (
      <span className="text-[11px] text-fg-4 font-medium">
        vs período previo: —
      </span>
    );
  }
  const isZero = Math.abs(pct) < 0.5;
  const positive = pct > 0;
  const Icon = isZero ? Minus : positive ? TrendingUp : TrendingDown;
  // bg-bg-deep + border line-2 → contraste claro y oscuro consistente
  const colorClass = isZero
    ? "text-fg-3 bg-bg-deep border border-line-2"
    : positive
      ? "text-worked-strong bg-worked-bg border border-worked/20"
      : "text-not-worked-strong bg-not-worked-bg border border-not-worked/20";
  const sign = isZero ? "" : positive ? "+" : "";
  return (
    <span
      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-pill text-[11px] font-bold ${colorClass}`}
    >
      <Icon size={12} strokeWidth={2.5} />
      {sign}
      {pct.toFixed(1)}%
    </span>
  );
}
