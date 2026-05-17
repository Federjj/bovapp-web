// DashboardView.jsx — web dashboard

function DashboardView() {
  const buses = [
    { alias: "k1r", income: 6160, expense: 1340, profit: 4820, days: 22 },
    { alias: "p2r", income: 6720, expense: 1820, profit: 4900, days: 24 },
    { alias: "m3p", income: 5400, expense: 1100, profit: 4300, days: 20 },
  ];
  const totalProfit = buses.reduce((a, b) => a + b.profit, 0);
  const totalIncome = buses.reduce((a, b) => a + b.income, 0);
  const totalExpense = buses.reduce((a, b) => a + b.expense, 0);

  // Trend data (rough)
  const monthly = [3200, 3800, 3400, 4100, 4500, 4900, 4700, 5200, 5600, 5800, 6100, totalProfit / 3];
  const max = Math.max(...monthly);

  // Expense breakdown
  const cats = [
    { name: "Combustible", value: 1400, color: "var(--amber-400)" },
    { name: "Sueldo", value: 1800, color: "var(--ink)" },
    { name: "Llantas", value: 600, color: "var(--worked)" },
    { name: "Mantenimiento", value: 460, color: "var(--info)" },
  ];
  const catTotal = cats.reduce((a, b) => a + b.value, 0);

  return (
    <>
      <TopBar
        eyebrow="Octubre 2025"
        title="Resumen"
        action={
          <div style={{ display: "flex", gap: 8 }}>
            <WebButton variant="secondary" icon="calendar">Octubre 2025</WebButton>
            <WebButton variant="primary" icon="download">Descargar informe</WebButton>
          </div>
        }
      />

      <div style={{ padding: 32, display: "flex", flexDirection: "column", gap: 24, flex: 1, overflow: "auto" }}>

        {/* Top KPI row */}
        <div style={{ display: "grid", gridTemplateColumns: "2fr 1fr 1fr", gap: 16 }}>
          <WebCard padding={24}>
            <div style={{ fontSize: 12, fontWeight: 700, color: "var(--fg-3)", textTransform: "uppercase", letterSpacing: "0.06em", marginBottom: 10 }}>Ganancia neta del mes</div>
            <WebAmount value={totalProfit} size="hero" />
            <div style={{ marginTop: 14, display: "flex", alignItems: "center", gap: 12 }}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 4, fontSize: 13, fontWeight: 600, color: "var(--worked-strong)", background: "var(--worked-bg)", padding: "4px 10px", borderRadius: 999 }}>
                <WebIcon name="trending-up" size={14} color="var(--worked-strong)" stroke={2.4} />
                +12% vs septiembre
              </span>
              <span style={{ fontSize: 13, color: "var(--fg-3)" }}>Proyectado a fin de mes: <strong style={{ color: "var(--ink)" }}>S/ 14,200</strong></span>
            </div>
          </WebCard>
          <WebCard padding={24}>
            <div style={{ fontSize: 12, fontWeight: 700, color: "var(--fg-3)", textTransform: "uppercase", letterSpacing: "0.06em", marginBottom: 10 }}>Ingresos</div>
            <WebAmount value={totalIncome} size="xl" />
            <div style={{ fontSize: 12, color: "var(--fg-3)", marginTop: 4 }}>66 días trabajados</div>
          </WebCard>
          <WebCard padding={24}>
            <div style={{ fontSize: 12, fontWeight: 700, color: "var(--fg-3)", textTransform: "uppercase", letterSpacing: "0.06em", marginBottom: 10 }}>Gastos</div>
            <WebAmount value={totalExpense} size="xl" color="var(--not-worked-strong)" />
            <div style={{ fontSize: 12, color: "var(--fg-3)", marginTop: 4 }}>4 categorías</div>
          </WebCard>
        </div>

        {/* Chart + breakdown */}
        <div style={{ display: "grid", gridTemplateColumns: "2fr 1fr", gap: 16 }}>
          <WebCard padding={24}>
            <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", marginBottom: 20 }}>
              <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>Ganancia mensual · últimos 12 meses</h3>
              <span style={{ fontSize: 12, color: "var(--fg-3)" }}>S/</span>
            </div>
            <div style={{ display: "flex", alignItems: "flex-end", gap: 8, height: 200, padding: "0 4px" }}>
              {monthly.map((v, i) => {
                const h = (v / max) * 170;
                const last = i === monthly.length - 1;
                return (
                  <div key={i} style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "flex-end", gap: 6, height: "100%" }}>
                    <div style={{
                      width: "100%", height: h, borderRadius: 6,
                      background: last ? "var(--teal-400)" : "var(--teal-100)",
                    }} />
                    <span style={{ fontSize: 10, color: "var(--fg-3)", fontFamily: "var(--font-mono)" }}>
                      {["N", "D", "E", "F", "M", "A", "M", "J", "J", "A", "S", "O"][i]}
                    </span>
                  </div>
                );
              })}
            </div>
          </WebCard>

          <WebCard padding={24}>
            <h3 style={{ margin: "0 0 16px", fontSize: 16, fontWeight: 700 }}>Gastos por categoría</h3>
            <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              {cats.map(c => (
                <div key={c.name}>
                  <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 5, fontSize: 13 }}>
                    <span style={{ fontWeight: 600 }}>{c.name}</span>
                    <span style={{ fontFamily: "var(--font-mono)", color: "var(--fg-2)" }}>S/ {c.value.toLocaleString()}</span>
                  </div>
                  <div style={{ height: 6, background: "var(--surface-2)", borderRadius: 999, overflow: "hidden" }}>
                    <div style={{ width: `${(c.value / catTotal) * 100}%`, height: "100%", background: c.color, borderRadius: 999 }} />
                  </div>
                </div>
              ))}
            </div>
          </WebCard>
        </div>

        {/* Per-bus table */}
        <WebCard padding={0}>
          <div style={{ padding: "18px 24px", borderBottom: "1px solid var(--line)" }}>
            <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>Detalle por bus</h3>
          </div>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 14 }}>
            <thead>
              <tr style={{ background: "var(--bg-deep)" }}>
                {["Bus", "Días", "Ingresos", "Gastos", "Pérdida", "Ganancia", "Margen"].map((h, i) => (
                  <th key={i} style={{ textAlign: i === 0 ? "left" : "right", padding: "12px 24px", fontSize: 11, fontWeight: 700, color: "var(--fg-3)", textTransform: "uppercase", letterSpacing: "0.04em" }}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {buses.map((b, i) => {
                const margin = ((b.profit / b.income) * 100).toFixed(0);
                return (
                  <tr key={b.alias} style={{ borderTop: i > 0 ? "1px solid var(--line)" : "none" }}>
                    <td style={{ padding: "16px 24px", fontFamily: "var(--font-mono)", fontWeight: 700 }}>{b.alias}</td>
                    <td style={{ padding: "16px 24px", textAlign: "right", color: "var(--fg-2)" }}>{b.days}</td>
                    <td style={{ padding: "16px 24px", textAlign: "right", fontFamily: "var(--font-mono)" }}>{b.income.toLocaleString()}</td>
                    <td style={{ padding: "16px 24px", textAlign: "right", fontFamily: "var(--font-mono)", color: "var(--not-worked-strong)" }}>{b.expense.toLocaleString()}</td>
                    <td style={{ padding: "16px 24px", textAlign: "right", fontFamily: "var(--font-mono)", color: "var(--fg-3)" }}>{(b.income / b.days * (31 - b.days) * 0.4).toFixed(0)}</td>
                    <td style={{ padding: "16px 24px", textAlign: "right", fontFamily: "var(--font-mono)", fontWeight: 700 }}>{b.profit.toLocaleString()}</td>
                    <td style={{ padding: "16px 24px", textAlign: "right" }}>
                      <span style={{ display: "inline-block", padding: "2px 8px", borderRadius: 999, background: "var(--worked-bg)", color: "var(--worked-strong)", fontSize: 12, fontWeight: 600 }}>{margin}%</span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </WebCard>
      </div>
    </>
  );
}

Object.assign(window, { DashboardView });
