import { motion } from "framer-motion";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Bus as BusIcon, Trophy, TrendingDown, Wallet } from "lucide-react";
import type { DashboardBus, DashboardRanking } from "@/lib/types";
import { formatSoles } from "@/lib/format";
import { useReducedMotionPref } from "@/lib/useMediaQuery";

const COLORS = ["var(--teal-400)", "var(--teal-300)", "var(--teal-200)", "var(--teal-500)"];

/** Tooltip glass-strong — coherente con TrendChart/YearOverYear/ExpensesBreakdown. */
const TOOLTIP_STYLE: React.CSSProperties = {
  background: "var(--glass-bg-strong)",
  backdropFilter: "var(--glass-blur)",
  WebkitBackdropFilter: "var(--glass-blur)",
  border: "1px solid var(--glass-border)",
  borderRadius: 10,
  fontSize: 12,
  boxShadow: "var(--shadow-2)",
};

export default function BusRanking({
  buses,
  ranking,
}: {
  buses: DashboardBus[];
  ranking: DashboardRanking;
}) {
  const reduce = useReducedMotionPref();
  if (buses.length === 0) {
    return (
      <div className="bg-surface rounded-[16px] border border-line shadow-1 p-8 text-center text-fg-3">
        No hay buses para mostrar.
      </div>
    );
  }

  const chartData = buses.map((b) => ({
    alias: b.alias,
    bus_id: b.bus_id,
    ingresos: Number(b.ganancia_bruta),
    gastos: Number(b.total_gastos),
    ganancia: Number(b.ganancia_liquida),
  }));

  return (
    <div className="grid grid-cols-1 xl:grid-cols-[1fr_1.2fr] gap-5">
      {/* Cards por bus */}
      <div className="flex flex-col gap-3">
        {buses.map((bus, i) => {
          const isMostWorked = bus.bus_id === ranking.most_worked_bus_id;
          const isLeastWorked = bus.bus_id === ranking.least_worked_bus_id;
          const isMostProfitable = bus.bus_id === ranking.most_profitable_bus_id;
          const liquidaNum = Number(bus.ganancia_liquida);
          const positive = liquidaNum >= 0;

          return (
            <motion.div
              key={bus.bus_id}
              initial={reduce ? { opacity: 0 } : { opacity: 0, x: -8 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{
                duration: reduce ? 0.15 : 0.32,
                delay: reduce ? 0 : 0.05 * i,
                ease: [0.2, 0.8, 0.2, 1],
              }}
              whileHover={reduce ? undefined : { y: -1, transition: { duration: 0.18 } }}
              className="bg-surface rounded-[18px] border border-line shadow-1 p-3.5 sm:p-4 flex items-center gap-3 sm:gap-4"
            >
              <div
                className="w-12 h-12 rounded-md grid place-items-center flex-none transition-transform duration-280 ease-out-soft group-hover:scale-105"
                style={{
                  background: "rgb(20 82 94 / 0.10)",
                  color: "var(--teal-400)",
                }}
              >
                <BusIcon size={22} strokeWidth={2.2} />
              </div>

              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 mb-1 flex-wrap">
                  <span className="font-mono font-bold text-lg lowercase text-ink">
                    {bus.alias}
                  </span>
                  <span className="text-[11px] font-mono text-fg-3">{bus.placa}</span>
                  {isMostProfitable && buses.length > 1 && (
                    <Badge tone="worked" icon={<Trophy size={11} />}>
                      Más rentable
                    </Badge>
                  )}
                  {isMostWorked && !isLeastWorked && (
                    <Badge tone="brand" icon={<Wallet size={11} />}>
                      Más trabajado
                    </Badge>
                  )}
                  {isLeastWorked && !isMostWorked && (
                    <Badge tone="not-worked" icon={<TrendingDown size={11} />}>
                      Menos trabajado
                    </Badge>
                  )}
                </div>
                <div className="flex flex-wrap gap-x-3 sm:gap-x-4 gap-y-0.5 text-[11px] text-fg-3 font-medium">
                  <span>
                    <span className="text-fg-1 font-bold">{bus.dias_trabajados}</span>{" "}
                    trabajados
                  </span>
                  <span>
                    <span className="text-fg-1 font-bold">{bus.dias_no_trabajados}</span> no
                  </span>
                  <span>
                    <span className="text-fg-1 font-bold">{bus.dias_sin_registro}</span> sin reg.
                  </span>
                </div>
              </div>

              <div className="text-right flex-none">
                <div className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.04em]">
                  Líquida
                </div>
                <div
                  className={`font-mono font-bold text-lg tabular ${
                    positive ? "text-ink" : "text-not-worked-strong"
                  }`}
                >
                  {formatSoles(bus.ganancia_liquida)}
                </div>
                <div className="text-[11px] text-fg-3 font-mono">
                  bruta {formatSoles(bus.ganancia_bruta)}
                </div>
              </div>
            </motion.div>
          );
        })}
      </div>

      {/* Bar chart comparativo */}
      <motion.div
        initial={reduce ? { opacity: 0 } : { opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{
          duration: reduce ? 0.15 : 0.32,
          delay: reduce ? 0 : 0.12,
          ease: [0.2, 0.8, 0.2, 1],
        }}
        className="bg-surface rounded-[18px] border border-line shadow-1 p-5 flex flex-col"
      >
        <div className="text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em] mb-3">
          Ingresos vs gastos por bus
        </div>
        <div className="flex-1 min-h-[260px]">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={chartData}
              layout="vertical"
              margin={{ top: 4, right: 16, left: 4, bottom: 4 }}
              barGap={2}
            >
              <CartesianGrid
                horizontal={false}
                stroke="var(--line)"
                strokeDasharray="2 4"
                strokeOpacity={0.6}
              />
              <XAxis
                type="number"
                tick={{ fill: "var(--fg-3)", fontSize: 11 }}
                axisLine={{ stroke: "var(--line-2)" }}
                tickLine={false}
                tickFormatter={(v) => (v >= 1000 ? `${Math.round(v / 1000)}k` : String(v))}
              />
              <YAxis
                type="category"
                dataKey="alias"
                tick={{
                  fill: "var(--ink)",
                  fontSize: 13,
                  fontFamily: "var(--font-mono, JetBrains Mono)",
                  fontWeight: 700,
                }}
                axisLine={false}
                tickLine={false}
                width={50}
              />
              <Tooltip
                cursor={{ fill: "var(--bg-deep)", opacity: 0.5 }}
                contentStyle={TOOLTIP_STYLE}
                formatter={((v: unknown, name: unknown) => [
                  formatSoles(Number(v)),
                  labelFor(String(name)),
                ]) as never}
                labelFormatter={(l) => `Bus ${l}`}
              />
              <Bar
                dataKey="ingresos"
                fill="var(--worked)"
                radius={[0, 6, 6, 0]}
                animationDuration={520}
                animationEasing="ease-out"
              >
                {chartData.map((_, i) => (
                  <Cell key={i} fill={COLORS[i % COLORS.length]} />
                ))}
              </Bar>
              <Bar
                dataKey="gastos"
                fill="var(--not-worked)"
                radius={[0, 6, 6, 0]}
                animationDuration={520}
                animationBegin={80}
                animationEasing="ease-out"
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="flex gap-4 text-[11px] text-fg-3 mt-2 justify-center">
          <span className="inline-flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-sm bg-brand" />
            Ingresos
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-sm bg-not-worked" />
            Gastos
          </span>
        </div>
      </motion.div>
    </div>
  );
}

function labelFor(key: string): string {
  if (key === "ingresos") return "Ingresos";
  if (key === "gastos") return "Gastos";
  if (key === "ganancia") return "Ganancia";
  return key;
}

function Badge({
  children,
  icon,
  tone,
}: {
  children: React.ReactNode;
  icon?: React.ReactNode;
  tone: "worked" | "not-worked" | "brand";
}) {
  // Border tinted del mismo color para consistencia con KpiCard DeltaBadge
  const tones = {
    worked: "bg-worked-bg text-worked-strong border border-worked/20",
    "not-worked":
      "bg-not-worked-bg text-not-worked-strong border border-not-worked/20",
    brand: "bg-brand-50 text-brand border border-brand/20",
  };
  return (
    <span
      className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded-pill text-[10px] font-bold ${tones[tone]}`}
    >
      {icon}
      {children}
    </span>
  );
}
