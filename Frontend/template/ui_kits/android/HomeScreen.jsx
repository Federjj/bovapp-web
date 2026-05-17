// HomeScreen.jsx — voice-first home. The greeting, three bus status cards, recent activity.
// Mic is always reachable in the TabBar.

function HomeScreen({ onMic, onTab, active, onOpenBus }) {
  const today = "Hoy · jueves 9 oct";
  const buses = [
    { alias: "k1r", status: "worked", tarifa: 225, note: "Ruta normal" },
    { alias: "p2r", status: "worked", tarifa: 225, note: "Ruta + Zona Norte S/ 90" },
    { alias: "m3p", status: "not-worked", tarifa: 0, note: "Sin reportar motivo" },
  ];
  const recent = [
    { kind: "expense", desc: "Llantas delanteras", bus: "k1r", amount: 400, cat: "Llantas", time: "hace 12 min" },
    { kind: "day", desc: "m3p marcado como no trabajó", time: "hace 14 min" },
    { kind: "expense", desc: "Pago operador", bus: "p2r", amount: 1200, cat: "Sueldo", time: "ayer 18:40" },
    { kind: "ruta", desc: "Ruta extra a Zona Norte", bus: "p2r", amount: 90, time: "ayer 17:15" },
  ];

  return (
    <>
      <ScreenHeader
        eyebrow={today}
        title="Hola, Ramiro"
        action={
          <button style={{
            width: 44, height: 44, borderRadius: 999, border: "1px solid var(--line)",
            background: "var(--surface)", display: "flex", alignItems: "center", justifyContent: "center",
            cursor: "pointer",
          }}>
            <Icon name="user" size={20} color="var(--ink)" />
          </button>
        }
      />

      <div style={{ flex: 1, overflowY: "auto", padding: "0 20px 140px" }}>

        {/* Quick prompt: AI assistant entrypoint */}
        <button onClick={onMic} style={{
          width: "100%", display: "flex", alignItems: "center", gap: 12,
          background: "var(--glass-bg-strong)",
          backdropFilter: "var(--glass-blur)", WebkitBackdropFilter: "var(--glass-blur)",
          border: "1px solid rgba(255,255,255,0.6)", borderRadius: 16,
          padding: "14px 16px", marginBottom: 20, cursor: "pointer", textAlign: "left",
          boxShadow: "var(--shadow-1)",
        }}>
          <span style={{
            width: 40, height: 40, borderRadius: 999, background: "var(--amber-400)",
            display: "flex", alignItems: "center", justifyContent: "center", flex: "none",
          }}>
            <Icon name="mic" size={20} color="#fff" />
          </span>
          <span style={{ flex: 1, fontSize: 15, color: "var(--fg-2)" }}>
            Di un gasto o pregunta…
          </span>
          <Icon name="sparkles" size={18} color="var(--amber-500)" />
        </button>

        {/* Today's status */}
        <div style={{
          fontSize: 12, fontWeight: 700, color: "var(--fg-3)", textTransform: "uppercase",
          letterSpacing: "0.06em", marginBottom: 10,
        }}>Hoy</div>

        <div style={{ display: "flex", flexDirection: "column", gap: 10, marginBottom: 24 }}>
          {buses.map(b => (
            <Card key={b.alias} onClick={() => onOpenBus(b.alias)} style={{ padding: 14, display: "flex", alignItems: "center", gap: 12 }}>
              <span style={{
                width: 44, height: 44, borderRadius: 12,
                background: b.status === "worked" ? "var(--worked-bg)" : "var(--not-worked-bg)",
                display: "flex", alignItems: "center", justifyContent: "center", flex: "none",
              }}>
                <Icon name="bus" size={22} color={b.status === "worked" ? "var(--worked-strong)" : "var(--not-worked-strong)"} />
              </span>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 2 }}>
                  <span style={{ fontFamily: "var(--font-mono)", fontWeight: 700, fontSize: 16 }}>{b.alias}</span>
                  <StatusPill kind={b.status} size="sm" />
                </div>
                <div style={{ fontSize: 13, color: "var(--fg-3)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                  {b.note}
                </div>
              </div>
              {b.tarifa > 0 && <Amount value={b.tarifa} size="md" />}
            </Card>
          ))}
        </div>

        {/* Recent activity */}
        <div style={{
          fontSize: 12, fontWeight: 700, color: "var(--fg-3)", textTransform: "uppercase",
          letterSpacing: "0.06em", marginBottom: 10,
        }}>Actividad reciente</div>

        <div style={{ display: "flex", flexDirection: "column", gap: 0, background: "var(--surface)", borderRadius: 16, border: "1px solid var(--line)", overflow: "hidden" }}>
          {recent.map((r, i) => (
            <div key={i} style={{
              display: "flex", alignItems: "center", gap: 12, padding: "14px 16px",
              borderBottom: i < recent.length - 1 ? "1px solid var(--line)" : "none",
            }}>
              <span style={{
                width: 32, height: 32, borderRadius: 999, flex: "none",
                background: r.kind === "expense" ? "var(--amber-50)" :
                            r.kind === "day" ? "var(--no-record-bg)" : "var(--worked-bg)",
                color: r.kind === "expense" ? "var(--amber-600)" :
                       r.kind === "day" ? "var(--fg-2)" : "var(--worked-strong)",
                display: "flex", alignItems: "center", justifyContent: "center",
              }}>
                <Icon name={r.kind === "expense" ? "receipt" : r.kind === "day" ? "calendar-x" : "route"} size={16} />
              </span>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontWeight: 600, fontSize: 14, marginBottom: 2 }}>{r.desc}</div>
                <div style={{ fontSize: 12, color: "var(--fg-3)" }}>
                  {r.bus && <span style={{ fontFamily: "var(--font-mono)", fontWeight: 600 }}>{r.bus} · </span>}
                  {r.cat && <span>{r.cat} · </span>}
                  {r.time}
                </div>
              </div>
              {r.amount && <Amount value={r.amount} size="md" />}
            </div>
          ))}
        </div>
      </div>

      <TabBar active={active} onChange={onTab} onMic={onMic} />
    </>
  );
}

Object.assign(window, { HomeScreen });
