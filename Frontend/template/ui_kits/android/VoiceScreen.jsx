// VoiceScreen.jsx — dark, full-bleed voice capture + AI parsed result.

function VoiceScreen({ onClose, onConfirm, onAdvancedChat }) {
  const [phase, setPhase] = React.useState("listening"); // listening → parsed → saved

  // Auto-advance to parsed after 2.4s, saved after confirm
  React.useEffect(() => {
    if (phase === "listening") {
      const t = setTimeout(() => setPhase("parsed"), 2400);
      return () => clearTimeout(t);
    }
  }, [phase]);

  return (
    <div style={{
      position: "absolute", inset: 0, background: "var(--ink)",
      display: "flex", flexDirection: "column",
      color: "#fff",
    }}>
      {/* Top: close + chat avanzado */}
      <div style={{ display: "flex", justifyContent: "space-between", padding: "12px 16px", flex: "none" }}>
        <button onClick={onClose} style={{
          width: 40, height: 40, borderRadius: 999, border: "none",
          background: "rgba(255,255,255,0.08)", color: "#fff", cursor: "pointer",
          display: "flex", alignItems: "center", justifyContent: "center",
        }}>
          <Icon name="x" size={22} color="#fff" />
        </button>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 6, padding: "0 14px", borderRadius: 999, background: "rgba(255,255,255,0.08)", height: 34 }}>
            <span style={{ width: 6, height: 6, borderRadius: 999, background: phase === "listening" ? "var(--not-worked)" : "var(--worked)" }} />
            <span style={{ fontSize: 12, fontWeight: 600, letterSpacing: "0.04em", textTransform: "uppercase" }}>
              {phase === "listening" ? "Escuchando" : "Listo"}
            </span>
          </div>
          <button onClick={onAdvancedChat} style={{
            display: "flex", alignItems: "center", gap: 6, padding: "0 14px", height: 34,
            borderRadius: 999, border: "none", background: "var(--teal-400)",
            color: "#fff", cursor: "pointer", fontSize: 12, fontWeight: 600,
            fontFamily: "var(--font-sans)",
          }}>
            <Icon name="message-circle" size={14} color="#fff" />
            Chat
          </button>
        </div>
      </div>

      {/* Transcript area */}
      <div style={{ flex: 1, padding: "32px 24px", display: "flex", flexDirection: "column", justifyContent: "flex-end", overflow: "hidden" }}>
        {phase === "parsed" || phase === "saved" ? (
          <>
            <div style={{
              fontSize: 13, fontWeight: 600, color: "var(--teal-200)",
              letterSpacing: "0.06em", textTransform: "uppercase", marginBottom: 12,
            }}>Te entendí</div>
            <div style={{
              fontFamily: "var(--font-sans)", fontSize: 24, fontWeight: 500,
              color: "rgba(255,255,255,0.5)", lineHeight: 1.3, marginBottom: 28,
            }}>
              “cuatrocientos soles llantas para el k1r”
            </div>

            {/* Parsed card */}
            <div style={{
              background: "rgba(255,255,255,0.06)", borderRadius: 20,
              border: "1px solid rgba(255,255,255,0.10)", padding: 20,
            }}>
              <div style={{ fontSize: 11, fontWeight: 700, color: "rgba(255,255,255,0.5)", letterSpacing: "0.08em", textTransform: "uppercase", marginBottom: 12 }}>Gasto nuevo</div>
              <div style={{ display: "flex", alignItems: "baseline", gap: 10, marginBottom: 16 }}>
                <span style={{ fontFamily: "var(--font-mono)", fontWeight: 600, fontSize: 48, color: "#fff", letterSpacing: "-0.03em" }}>
                  <span style={{ color: "rgba(255,255,255,0.5)", fontWeight: 500, marginRight: 4 }}>S/</span>400
                </span>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                <div>
                  <div style={{ fontSize: 11, color: "rgba(255,255,255,0.5)", marginBottom: 4 }}>Categoría</div>
                  <div style={{ display: "inline-flex", alignItems: "center", gap: 6, padding: "4px 10px", background: "var(--teal-200)", color: "var(--teal-700)", borderRadius: 999, fontSize: 13, fontWeight: 700 }}>
                    <Icon name="sparkles" size={12} color="var(--teal-700)" />Llantas
                  </div>
                </div>
                <div>
                  <div style={{ fontSize: 11, color: "rgba(255,255,255,0.5)", marginBottom: 4 }}>Bus</div>
                  <div style={{ fontFamily: "var(--font-mono)", fontWeight: 700, fontSize: 18 }}>k1r</div>
                </div>
              </div>
            </div>
          </>
        ) : (
          <div style={{
            fontFamily: "var(--font-sans)", fontSize: 26, fontWeight: 500,
            color: "rgba(255,255,255,0.55)", lineHeight: 1.3,
          }}>
            <span style={{ color: "#fff" }}>cuatrocientos soles…</span>
          </div>
        )}
      </div>

      {/* Mic / actions */}
      <div style={{ padding: "20px 24px 40px", flex: "none", display: "flex", flexDirection: "column", alignItems: "center", gap: 16 }}>
        {phase === "listening" && (
          <>
            <div style={{ display: "flex", alignItems: "flex-end", gap: 4, height: 36, marginBottom: 8 }}>
              {[12, 24, 18, 32, 20, 28, 14, 22, 10, 26, 18].map((h, i) => (
                <span key={i} style={{
                  width: 4, height: h, borderRadius: 2, background: "var(--teal-300)",
                  animation: `bovwave 1.2s ease-in-out ${i * 0.08}s infinite alternate`,
                }} />
              ))}
            </div>
            <div style={{ position: "relative" }}>
              <button style={{
                width: 96, height: 96, borderRadius: 999, border: "none",
                background: "var(--amber-400)", color: "#fff", cursor: "pointer",
                display: "flex", alignItems: "center", justifyContent: "center",
                boxShadow: "var(--shadow-mic)",
              }}>
                <Icon name="mic" size={40} stroke={2.4} color="#fff" />
              </button>
              {[0, 0.8].map((d, i) => (
                <span key={i} style={{
                  position: "absolute", inset: -6, borderRadius: 999,
                  border: "3px solid var(--teal-300)", opacity: 0,
                  animation: `bovpulse 1.6s var(--ease-out) ${d}s infinite`,
                  pointerEvents: "none",
                }} />
              ))}
            </div>
            <div style={{ fontSize: 14, color: "rgba(255,255,255,0.55)", textAlign: "center" }}>
              Toca para detener
            </div>
          </>
        )}
        {phase === "parsed" && (
          <div style={{ display: "flex", gap: 10, width: "100%" }}>
            <Button variant="ghost" style={{ background: "rgba(255,255,255,0.08)", color: "#fff", flex: 1 }}>
              Editar
            </Button>
            <Button variant="primary" full style={{ flex: 2 }} icon="check" onClick={() => { setPhase("saved"); setTimeout(onConfirm, 700); }}>
              Guardar
            </Button>
          </div>
        )}
        {phase === "saved" && (
          <div style={{ display: "flex", alignItems: "center", gap: 10, fontSize: 18, color: "var(--worked)", fontWeight: 600 }}>
            <Icon name="check-circle-2" size={28} color="var(--worked)" /> Guardado
          </div>
        )}
      </div>

      <style>{`
        @keyframes bovpulse { 0% { transform: scale(1); opacity: 0.55; } 100% { transform: scale(1.6); opacity: 0; } }
        @keyframes bovwave  { from { transform: scaleY(0.4); } to { transform: scaleY(1); } }
      `}</style>
    </div>
  );
}

Object.assign(window, { VoiceScreen });
