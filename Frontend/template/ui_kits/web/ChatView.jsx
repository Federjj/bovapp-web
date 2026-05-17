// ChatView.jsx — full-height AI chat with tool-call cards.

function ChatView() {
  const messages = [
    { role: "user", text: "¿Cuánto gané hasta hoy?" },
    {
      role: "ai",
      text: "Llevas **S/ 14,020** de ganancia neta en lo que va de octubre. A este ritmo terminás el mes con S/ 14,200.",
      tools: [
        { name: "consultar_bd", desc: "buses=all, periodo=2025-10-01 a 2025-10-09" },
      ],
    },
    { role: "user", text: "Hazme un presupuesto para mantener caja chica 3 meses sin inyectar capital" },
    {
      role: "ai",
      text: "Listo. Basado en los últimos 6 meses (gastos promedio S/ 4,200/mes) y tu margen actual, te recomiendo mantener **S/ 8,400** de caja chica. Generé el documento.",
      tools: [
        { name: "consultar_bd", desc: "gastos histórico, ventana=6 meses" },
        { name: "generar_presupuesto", desc: "tipo=caja_chica, meses=3" },
      ],
      doc: { title: "Presupuesto caja chica · 3 meses", size: "PDF · 2 pág" },
    },
  ];
  const suggestions = [
    "¿Cuánto estamos gastando en combustible?",
    "Proyectar ganancia próximos 2 meses",
    "Comparar octubre vs septiembre",
    "Presupuesto noviembre",
  ];

  return (
    <>
      <TopBar
        eyebrow="Conversación · hoy"
        title="Asistente"
        action={<WebButton variant="secondary" icon="message-circle-plus">Nueva conversación</WebButton>}
      />
      <div style={{ flex: 1, display: "flex", flexDirection: "column", overflow: "hidden" }}>
        <div style={{ flex: 1, overflow: "auto", padding: "24px 32px 12px", display: "flex", flexDirection: "column", gap: 16, maxWidth: 900, width: "100%", margin: "0 auto", boxSizing: "border-box" }}>
          {messages.map((m, i) => (
            m.role === "user" ? (
              <div key={i} style={{ alignSelf: "flex-end", maxWidth: "70%", background: "var(--ink)", color: "#fff", padding: "12px 18px", borderRadius: 18, borderBottomRightRadius: 6, fontSize: 15 }}>
                {m.text}
              </div>
            ) : (
              <div key={i} style={{ display: "flex", gap: 12, alignItems: "flex-start", maxWidth: "85%" }}>
                <div style={{ width: 32, height: 32, borderRadius: 999, background: "var(--amber-400)", color: "#fff", display: "flex", alignItems: "center", justifyContent: "center", flex: "none" }}>
                  <WebIcon name="sparkles" size={16} color="#fff" />
                </div>
                <div style={{ flex: 1, minWidth: 0 }}>
                  {/* tool calls */}
                  {m.tools && m.tools.map((t, j) => (
                    <div key={j} style={{ display: "flex", alignItems: "center", gap: 8, background: "var(--surface-2)", border: "1px solid var(--line)", borderRadius: 10, padding: "8px 12px", marginBottom: 8, fontSize: 12, fontFamily: "var(--font-mono)" }}>
                      <WebIcon name="terminal" size={14} color="var(--fg-3)" />
                      <span style={{ fontWeight: 700, color: "var(--ink)" }}>{t.name}</span>
                      <span style={{ color: "var(--fg-3)" }}>· {t.desc}</span>
                      <WebIcon name="check" size={14} color="var(--worked-strong)" stroke={2.4} style={{ marginLeft: "auto" }} />
                    </div>
                  ))}
                  {/* reply */}
                  <div style={{ background: "var(--surface)", border: "1px solid var(--line)", padding: "14px 18px", borderRadius: 18, borderBottomLeftRadius: 6, fontSize: 15, lineHeight: 1.5, boxShadow: "var(--shadow-1)" }}
                       dangerouslySetInnerHTML={{ __html: m.text.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>') }} />
                  {m.doc && (
                    <div style={{ marginTop: 10, display: "inline-flex", alignItems: "center", gap: 12, padding: "10px 14px", background: "var(--surface)", border: "1px solid var(--line)", borderRadius: 12, boxShadow: "var(--shadow-1)" }}>
                      <div style={{ width: 36, height: 36, borderRadius: 8, background: "var(--amber-50)", color: "var(--amber-600)", display: "flex", alignItems: "center", justifyContent: "center" }}>
                        <WebIcon name="file-text" size={18} color="var(--amber-600)" />
                      </div>
                      <div>
                        <div style={{ fontWeight: 600, fontSize: 14 }}>{m.doc.title}</div>
                        <div style={{ fontSize: 12, color: "var(--fg-3)" }}>{m.doc.size}</div>
                      </div>
                      <WebButton variant="secondary" icon="download" style={{ marginLeft: 12, height: 32, padding: "0 12px", fontSize: 13 }}>Descargar</WebButton>
                    </div>
                  )}
                </div>
              </div>
            )
          ))}
        </div>

        {/* Composer */}
        <div style={{ borderTop: "1px solid var(--line)", padding: "16px 32px 24px", background: "var(--bg)" }}>
          <div style={{ maxWidth: 900, margin: "0 auto" }}>
            <div style={{ display: "flex", gap: 8, marginBottom: 10, flexWrap: "wrap" }}>
              {suggestions.map(s => (
                <button key={s} style={{ padding: "6px 12px", borderRadius: 999, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 12, fontWeight: 600, color: "var(--fg-2)", cursor: "pointer", fontFamily: "var(--font-sans)" }}>{s}</button>
              ))}
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 10, background: "var(--surface)", border: "1px solid var(--line-2)", borderRadius: 14, padding: "8px 8px 8px 16px", boxShadow: "var(--shadow-1)" }}>
              <input placeholder="Pregúntale algo…" style={{ flex: 1, border: "none", outline: "none", background: "transparent", fontSize: 15, color: "var(--fg-1)", fontFamily: "var(--font-sans)", height: 40 }} />
              <button style={{ width: 40, height: 40, borderRadius: 10, border: "none", background: "transparent", color: "var(--fg-2)", cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center" }}>
                <WebIcon name="mic" size={20} color="var(--fg-2)" />
              </button>
              <button style={{ width: 40, height: 40, borderRadius: 10, border: "none", background: "var(--amber-400)", color: "#fff", cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center" }}>
                <WebIcon name="arrow-up" size={20} color="#fff" stroke={2.4} />
              </button>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}

Object.assign(window, { ChatView });
