import { motion } from "framer-motion";
import { Area, AreaChart, ResponsiveContainer } from "recharts";
import { TrendingDown, TrendingUp, Minus } from "lucide-react";
import type { ReactNode } from "react";
import { Amount } from "@/components/ui";

export interface KpiSpark {
  value: number;
}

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
  accent?: "ink" | "worked" | "not-worked" | "brand";
  icon?: ReactNode;
  index?: number;
  hint?: string;
}) {
  const accentVar = {
    ink: "var(--ink)",
    worked: "var(--worked-strong)",
    "not-worked": "var(--not-worked-strong)",
    brand: "var(--teal-400)",
  }[accent];

  const sparkColor = {
    ink: "var(--ink-3)",
    worked: "var(--worked)",
    "not-worked": "var(--not-worked)",
    brand: "var(--teal-400)",
  }[accent];

  const hasSpark = spark && spark.length > 1;
  const gradId = `spark-grad-${accent}-${index}`;

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.32, delay: index * 0.06, ease: [0.2, 0.8, 0.2, 1] }}
      className="bg-surface rounded-[16px] border border-line shadow-1 p-5 flex flex-col gap-3 relative overflow-hidden"
    >
      <div className="flex items-start justify-between gap-2">
        <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em]">
          {label}
        </div>
        {icon && <div className="text-fg-3">{icon}</div>}
      </div>

      <div className="flex items-baseline gap-2">
        <Amount
          value={value}
          size="xl"
          prefix={prefix === null ? null : prefix}
          color={accentVar}
        />
      </div>

      <div className="flex items-center justify-between gap-2">
        <DeltaBadge pct={deltaPct} />
        {hint && <span className="text-[11px] text-fg-3">{hint}</span>}
      </div>

      {hasSpark && (
        <div className="absolute bottom-0 left-0 right-0 h-12 opacity-80 pointer-events-none">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={spark}>
              <defs>
                <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={sparkColor} stopOpacity={0.35} />
                  <stop offset="100%" stopColor={sparkColor} stopOpacity={0} />
                </linearGradient>
              </defs>
              <Area
                type="monotone"
                dataKey="value"
                stroke={sparkColor}
                strokeWidth={2}
                fill={`url(#${gradId})`}
                isAnimationActive={false}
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
    return <span className="text-[11px] text-fg-4 font-medium">vs período previo: —</span>;
  }
  const isZero = Math.abs(pct) < 0.5;
  const positive = pct > 0;
  const Icon = isZero ? Minus : positive ? TrendingUp : TrendingDown;
  const colorClass = isZero
    ? "text-fg-3 bg-bg"
    : positive
      ? "text-worked-strong bg-worked-bg"
      : "text-not-worked-strong bg-not-worked-bg";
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
