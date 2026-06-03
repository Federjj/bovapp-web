import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { Filter } from "lucide-react";
import type {
  DashboardCategoryBreakdown,
  ExpenseCategory,
} from "@/lib/types";
import { formatSoles } from "@/lib/format";

// 8 categorías → 8 colores. Mantengo paleta cool/teal con un par de acentos cálidos para distinguir.
const CATEGORY_COLORS: Record<string, string> = {
  combustible: "#0E3D46", // teal 500
  llantas: "#14525E", // teal 400 (brand)
  sueldo: "#4E8590", // teal 300
  mantenimiento: "#8FB7C0", // teal 200
  repuestos: "#CC8A1F", // warn
  soat_seguro: "#1F6A47", // worked strong
  peaje: "#A03333", // not-worked strong
  otro: "#7B8A93", // fg-3
};

const CATEGORY_LABELS: Record<string, string> = {
  combustible: "Combustible",
  llantas: "Llantas",
  sueldo: "Sueldo",
  mantenimiento: "Mantenimiento",
  repuestos: "Repuestos",
  soat_seguro: "SOAT / Seguro",
  peaje: "Peaje",
  otro: "Otro",
};

export default function ExpensesBreakdown({
  breakdown,
  onDrillDown,
}: {
  breakdown: DashboardCategoryBreakdown[];
  /** Callback opcional para abrir el drill-down (Fase 11). Si se pasa, el
   * widget completo y cada fila de categoría se vuelven clickeables. */
  onDrillDown?: (categorias?: ExpenseCategory[]) => void;
}) {
  const total = breakdown.reduce((acc, b) => acc + Number(b.total), 0);

  const data = breakdown.map((b) => ({
    name: CATEGORY_LABELS[b.categoria] ?? b.categoria,
    value: Number(b.total),
    count: b.count,
    color: CATEGORY_COLORS[b.categoria] ?? "var(--fg-3)",
    // Mantenemos la clave original (snake_case) para el drill-down.
    key: b.categoria as ExpenseCategory,
  }));

  // Si onDrillDown está definido, el card es un button. Si no, un div estático.
  const containerInteractive = onDrillDown != null;
  const containerClass = `bg-surface rounded-[16px] border border-line shadow-1 p-5 w-full text-left ${
    containerInteractive
      ? "hover:border-brand-200 hover:shadow-2 cursor-pointer transition-all"
      : ""
  }`;

  const inner = (
    <>
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-1.5 text-[11px] font-bold text-fg-3 uppercase tracking-[0.06em]">
          Gastos por categoría
          {containerInteractive && (
            <Filter
              size={11}
              className="text-fg-4"
              aria-label="Ver detalle filtrable"
            />
          )}
        </div>
        <div className="text-[11px] text-fg-3 font-mono">{formatSoles(total)}</div>
      </div>

      {data.length === 0 ? (
        <div className="text-sm text-fg-3 py-8 text-center">
          Sin gastos en este período.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-[200px_1fr] gap-5 items-center">
          <div className="h-[200px] relative">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={data}
                  dataKey="value"
                  cx="50%"
                  cy="50%"
                  innerRadius={60}
                  outerRadius={90}
                  paddingAngle={2}
                  stroke="var(--surface)"
                  strokeWidth={2}
                >
                  {data.map((d, i) => (
                    <Cell key={i} fill={d.color} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{
                    background: "var(--surface)",
                    border: "1px solid var(--line)",
                    borderRadius: 8,
                    fontSize: 12,
                    fontFamily: "Manrope",
                    boxShadow: "var(--shadow-2)",
                  }}
                  formatter={((v: unknown, _n: unknown, p: { payload?: { name?: string } }) => [
                    formatSoles(Number(v)),
                    p?.payload?.name ?? "",
                  ]) as never}
                />
              </PieChart>
            </ResponsiveContainer>
            <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
              <div className="text-[10px] font-bold text-fg-3 uppercase tracking-[0.04em]">
                Total
              </div>
              <div className="font-mono font-bold text-lg text-ink tabular">
                {formatSoles(total)}
              </div>
            </div>
          </div>

          <ul className="flex flex-col gap-0.5">
            {data.map((d) => {
              const pct = total > 0 ? (d.value / total) * 100 : 0;
              const rowContent = (
                <>
                  <span
                    className="w-3 h-3 rounded-sm flex-none"
                    style={{ background: d.color }}
                  />
                  <span className="text-sm font-medium text-fg-1 flex-1 truncate">
                    {d.name}
                  </span>
                  <span className="text-[11px] text-fg-3 font-mono w-9 text-right">
                    {pct.toFixed(0)}%
                  </span>
                  <span className="font-mono text-sm font-semibold text-fg-1 tabular w-24 text-right">
                    {formatSoles(d.value)}
                  </span>
                </>
              );
              // Cuando onDrillDown está, la fila también es clickeable (filtra
              // solo esa categoría). Stop propagation para que no dispare
              // también el click del card entero.
              if (onDrillDown) {
                return (
                  <li key={d.name}>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onDrillDown([d.key]);
                      }}
                      className="w-full flex items-center gap-3 px-1.5 py-1 rounded-md hover:bg-bg-deep transition-colors text-left"
                      title={`Ver detalle de ${d.name}`}
                    >
                      {rowContent}
                    </button>
                  </li>
                );
              }
              return (
                <li key={d.name} className="flex items-center gap-3 py-1 px-1.5">
                  {rowContent}
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </>
  );

  if (containerInteractive) {
    return (
      <button
        type="button"
        onClick={() => onDrillDown!()}
        className={containerClass}
        aria-label="Ver detalle filtrable de gastos por categoría"
      >
        {inner}
      </button>
    );
  }
  return <div className={containerClass}>{inner}</div>;
}
