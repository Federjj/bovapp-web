// DashboardScreen.jsx — three-bus rollup, AI insight, quick actions.

function DashboardScreen({ onMic, onTab, active }) {
  const buses = [
    { alias: "k1r", income: 6160, expense: 1340, profit: 4820, days: 22 },
    { alias: "p2r", income: 6720, expense: 1820, profit: 4900, days: 24 },
    { alias: "m3p", income: 5400, expense: 1100, profit: 4300, days: 20 },
  ];
  const totalProfit = buses.reduce((a, b) => a + b.profit, 0);
  const totalIncome = buses.reduce((a, b) => a + b.income, 0);
  const totalExpense = buses.reduce((a, b) => a + b.expense, 0);
  const maxProfit = Math.max(...buses.map(b => b.profit));

  return (
    <>
      <ScreenHeader eyebrow="Octubre 2025" title="Resumen" />

      <div style={{ flex: 1, overflowY: "auto", padding: "0 20px 140px" }}>

        {/* Hero: total profit */}
        <div style={{ marginBottom: 22 }}>
          <div style={{ fontSize: 12, fontWeight: 700, color: "var(--fg-3)", textTransform: "uppercase", letterSpacing: "0.06em", marginBottom: 8 }}>Ganancia neta del mes</div>
          <Amount value={totalProfit} size="hero" />
          <div style={{ display: "flex", gap: 10, marginTop: 10 }}>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 4, fontSize: 13, fontWeight: 600, color: "var(--worked-strong)", background: "var(--worked-bg)", padding: "4px 10px", borderRadius: 999 }}>
              <Icon name="trending-up" size={14} color="var(--worked-strong)" stroke={2.4} />
              +12% vs septiembre
            </span>
          </div>
        </div>

        {/* Income / expense compact */}
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10, marginBottom: 22 }}>
          <Card style={{ padding: 14 }}>
            <div style={{ fontSize: 11, fontWeight: 700, color: "var(--fg-3)", textTransform: "uppercase", letterSpacing: "0.04em", marginBottom: 6 }}>Ingresos</div>
            <Amount value={totalIncome} size="lg" />
          </Card>
          <Card style={{ padding: 14 }}>
            <div style={{ fontSize: 11, fontWeight: 700, color: "var(--fg-3)", textTransform: "uppercase", letterSpacing: "0.04em", marginBottom: 6 }}>Gastos</div>
            <Amount value={totalExpense} size="lg" color="var(--not-worked-strong)" />
          </Card>
        </div>

        {/* Per-bus comparison bars */}
        <div style={{ fontSize: 12, fontWeight: 700, color: "var(--fg-3)", textTransform: "uppercase", letterSpacing: "0.06em", marginBottom: 10 }}>Por bus</div>
        <Card style={{ marginBottom: 22, padding: "18px 16px" }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            {buses.map(b => (
              <div key={b.alias}>
                <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", marginBottom: 6 }}>
                  <div style={{ display: "flex", alignItems: "baseline", gap: 8 }}>
                    <span style={{ fontFamily: "var(--font-mono)", fontWeight: 700, fontSize: 16 }}>{b.alias}</span>
                    <span style={{ fontSize: 12, color: "var(--fg-3)" }}>· {b.days} días</span>
                  </div>
                  <Amount value={b.profit} size="md" />
                </div>
                <div style={{ position: "relative", height: 10, background: "var(--surface-2)", borderRadius: 999, overflow: "hidden" }}>
                  <div style={{ position: "absolute", inset: 0, width: `${(b.profit / maxProfit) * 100}%`, background: "var(--amber-400)", borderRadius: 999 }} />
                </div>
              </div>
            ))}
          </div>
        </Card>

        {/* AI insight */}
        <div style={{ fontSize: 12, fontWeight: 700, color: "var(--fg-3)", textTransform: "uppercase", letterSpacing: "0.06em", marginBottom: 10 }}>Pregúntale a la IA</div>
        <Card style={{ padding: 18, marginBottom: 14 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 10, color: "var(--amber-500)" }}>
            <Icon name="sparkles" size={16} color="var(--amber-500)" />
            <span style={{ fontSize: 12, fontWeight: 700, letterSpacing: "0.04em", textTransform: "uppercase" }}>Insight</span>
          </div>
          <div style={{ fontSize: 16, lineHeight: 1.45, color: "var(--ink)", marginBottom: 14 }}>
            En combustible vas gastando <strong>S/ 600</strong> este mes, un <strong>22% menos</strong> que el promedio. A este ritmo, terminás octubre con <strong>S/ 14,200</strong> de ganancia.
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button style={pillBtn}>¿Cuánto gané hasta hoy?</button>
            <button style={pillBtn}>Proyectar 2 meses</button>
            <button style={pillBtn}>Presupuesto caja chica</button>
          </div>
        </Card>

        {/* Documents */}
        <div style={{ fontSize: 12, fontWeight: 700, color: "var(--fg-3)", textTransform: "uppercase", letterSpacing: "0.06em", marginBottom: 10, marginTop: 10 }}>Documentos</div>
        <div style={{ background: "var(--surface)", borderRadius: 16, border: "1px solid var(--line)", overflow: "hidden" }}>
          {[
            { title: "Presupuesto noviembre", time: "hace 2 días", icon: "file-text" },
            { title: "Proyección caja chica · 3 meses", time: "hace 1 semana", icon: "file-text" },
            { title: "Calendario octubre · 3 buses", time: "hoy", icon: "file-spreadsheet" },
          ].map((d, i, arr) => (
            <div key={i} style={{ display: "flex", alignItems: "center", gap: 12, padding: "14px 16px", borderBottom: i < arr.length - 1 ? "1px solid var(--line)" : "none" }}>
              <span style={{ width: 36, height: 36, borderRadius: 10, background: d.icon === "file-spreadsheet" ? "var(--worked-bg)" : "var(--amber-50)", color: d.icon === "file-spreadsheet" ? "var(--worked-strong)" : "var(--amber-600)", display: "flex", alignItems: "center", justifyContent: "center", flex: "none" }}>
                <Icon name={d.icon} size={18} />
              </span>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontWeight: 600, fontSize: 14, marginBottom: 2 }}>{d.title}</div>
                <div style={{ fontSize: 12, color: "var(--fg-3)" }}>{d.time}</div>
              </div>
              <Icon name="download" size={18} color="var(--fg-3)" />
            </div>
          ))}
        </div>
      </div>

      <TabBar active={active} onChange={onTab} onMic={onMic} />
    </>
  );
}

const pillBtn = {
  padding: "8px 12px", borderRadius: 999,
  background: "var(--surface-2)", border: "none",
  fontSize: 13, fontWeight: 600, color: "var(--fg-1)",
  cursor: "pointer",
  fontFamily: "var(--font-sans)",
};

Object.assign(window, { DashboardScreen });
