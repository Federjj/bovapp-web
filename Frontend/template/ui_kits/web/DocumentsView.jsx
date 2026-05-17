// DocumentsView.jsx — generated documents list

function DocumentsView() {
  const docs = [
    { title: "Presupuesto caja chica · 3 meses", type: "Presupuesto", date: "Hoy 14:20", size: "PDF · 2 pág", icon: "file-text" },
    { title: "Calendario octubre · 3 buses", type: "Excel", date: "Hoy 09:15", size: "XLSX · 3 hojas", icon: "file-spreadsheet", color: "worked" },
    { title: "Proyección noviembre", type: "Proyección", date: "Ayer 18:00", size: "PDF · 4 pág", icon: "file-text" },
    { title: "Calendario septiembre · k1r", type: "Excel", date: "Oct 02", size: "XLSX · 1 hoja", icon: "file-spreadsheet", color: "worked" },
    { title: "Informe trimestral Q3", type: "Informe", date: "Oct 01", size: "PDF · 8 pág", icon: "file-text" },
    { title: "Presupuesto octubre", type: "Presupuesto", date: "Sep 28", size: "PDF · 2 pág", icon: "file-text" },
  ];

  return (
    <>
      <TopBar
        eyebrow="Generados por IA y manualmente"
        title="Documentos"
        action={
          <div style={{ display: "flex", gap: 8 }}>
            <WebButton variant="secondary" icon="search" />
            <WebButton variant="primary" icon="sparkles">Generar nuevo</WebButton>
          </div>
        }
      />
      <div style={{ padding: 32, flex: 1, overflow: "auto" }}>
        <div style={{ display: "flex", gap: 8, marginBottom: 20, flexWrap: "wrap" }}>
          {["Todos", "Presupuesto", "Excel", "Proyección", "Informe"].map((f, i) => (
            <button key={f} style={{ padding: "8px 14px", borderRadius: 999, border: i === 0 ? "none" : "1px solid var(--line)", background: i === 0 ? "var(--ink)" : "var(--surface)", color: i === 0 ? "#fff" : "var(--fg-2)", fontSize: 13, fontWeight: 600, cursor: "pointer", fontFamily: "var(--font-sans)" }}>{f}</button>
          ))}
        </div>
        <WebCard padding={0}>
          {docs.map((d, i) => (
            <div key={i} style={{
              display: "grid", gridTemplateColumns: "auto 1fr auto auto auto", alignItems: "center", gap: 16,
              padding: "16px 20px", borderTop: i > 0 ? "1px solid var(--line)" : "none",
            }}>
              <div style={{ width: 44, height: 44, borderRadius: 10, background: d.color === "worked" ? "var(--worked-bg)" : "var(--amber-50)", color: d.color === "worked" ? "var(--worked-strong)" : "var(--amber-600)", display: "flex", alignItems: "center", justifyContent: "center", flex: "none" }}>
                <WebIcon name={d.icon} size={22} color={d.color === "worked" ? "var(--worked-strong)" : "var(--amber-600)"} />
              </div>
              <div style={{ minWidth: 0 }}>
                <div style={{ fontWeight: 600, fontSize: 15, marginBottom: 4 }}>{d.title}</div>
                <div style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 12, color: "var(--fg-3)" }}>
                  <span style={{ background: "var(--surface-2)", padding: "2px 8px", borderRadius: 999, fontWeight: 600 }}>{d.type}</span>
                  <span>·</span>
                  <span>{d.size}</span>
                </div>
              </div>
              <div style={{ fontSize: 13, color: "var(--fg-3)", fontFamily: "var(--font-mono)" }}>{d.date}</div>
              <WebButton variant="secondary" icon="download" style={{ height: 36, padding: "0 14px" }}>Descargar</WebButton>
              <button style={{ width: 36, height: 36, border: "1px solid var(--line)", borderRadius: 10, background: "var(--surface)", color: "var(--fg-2)", cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center" }}>
                <WebIcon name="more-horizontal" size={18} color="var(--fg-2)" />
              </button>
            </div>
          ))}
        </WebCard>
      </div>
    </>
  );
}

Object.assign(window, { DocumentsView });
