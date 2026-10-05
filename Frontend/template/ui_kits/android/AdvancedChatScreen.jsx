// AdvancedChatScreen.jsx — call-style voice+text chat with conversation history.

const CONVERSATIONS = [
  {
    id: 1, title: "Gastos y consultas", date: "Hoy 14:32", active: true,
    messages: [
      { role: "user", text: "¿Cuánto gané hasta hoy?", via: "voice" },
      { role: "ai", text: "Llevas S/ 14,020 de ganancia neta en lo que va de octubre. El bus p2r es el que más aporta con S/ 4,900.", thinking: false },
      { role: "user", text: "Hazme un presupuesto de caja chica para 3 meses", via: "voice" },
      { role: "ai", text: "Listo. Basado en los últimos 6 meses, necesitas mantener S/ 8,400 de caja chica. Generé el documento.", thinking: false, file: { name: "Presupuesto caja chica · 3 meses.pdf", size: "PDF · 2 pág" } },
      { role: "user", text: "Cuatrocientos soles en llantas para el k1r", via: "voice" },
      { role: "ai", text: "Registré S/ 400 en llantas para el k1r. ¿Algo más?", thinking: false },
    ],
  },
  { id: 2, title: "Rutas extra", date: "Ayer 18:15", active: false, messages: [] },
  { id: 3, title: "Presupuesto noviembre", date: "12 Oct", active: false, messages: [] },
];

function AdvancedChatScreen({ onClose }) {
  const [view, setView] = React.useState("list"); // list | chat
  const [activeConv, setActiveConv] = React.useState(CONVERSATIONS[0]);
  const [messages, setMessages] = React.useState(CONVERSATIONS[0].messages);
  const [micOn, setMicOn] = React.useState(true);
  const [speakerOn, setSpeakerOn] = React.useState(true);
  const [inputText, setInputText] = React.useState("");
  const [aiTyping, setAiTyping] = React.useState(false);
  const scrollRef = React.useRef(null);

  React.useEffect(() => {
    if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
  }, [messages, aiTyping]);

  const openConv = (conv) => {
    setActiveConv(conv);
    setMessages(conv.id === 1 ? CONVERSATIONS[0].messages : [
      { role: "ai", text: "Hola Ramiro, ¿en qué te ayudo?", thinking: false },
    ]);
    setView("chat");
  };

  const newConv = () => {
    setActiveConv({ id: Date.now(), title: "Nueva conversación", date: "Ahora" });
    setMessages([{ role: "ai", text: "Hola Ramiro, ¿en qué te ayudo?", thinking: false }]);
    setView("chat");
  };

  const sendText = () => {
    if (!inputText.trim()) return;
    const txt = inputText.trim();
    setInputText("");
    setMessages(prev => [...prev, { role: "user", text: txt, via: "text" }]);
    setAiTyping(true);
    setTimeout(() => {
      setAiTyping(false);
      setMessages(prev => [...prev, { role: "ai", text: "Entendido. Déjame revisar los datos y te respondo.", thinking: false }]);
    }, 1800);
  };

  const toggleMic = () => {
    setMicOn(prev => !prev);
  };

  // ─── Conversation List ───
  if (view === "list") {
    return (
      <div style={{ position: "absolute", inset: 0, background: "var(--ink)", display: "flex", flexDirection: "column", color: "#fff" }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "12px 16px", flex: "none" }}>
          <button onClick={onClose} style={{ width: 40, height: 40, borderRadius: 999, border: "none", background: "rgba(255,255,255,0.08)", cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center" }}>
            <Icon name="chevron-left" size={22} color="#fff" />
          </button>
          <span style={{ fontSize: 16, fontWeight: 700 }}>Chat avanzado</span>
          <button onClick={newConv} style={{ width: 40, height: 40, borderRadius: 999, border: "none", background: "var(--teal-400)", cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center" }}>
            <Icon name="plus" size={22} color="#fff" />
          </button>
        </div>

        <div style={{ flex: 1, overflow: "auto", padding: "8px 16px 24px" }}>
          <div style={{ fontSize: 11, fontWeight: 700, color: "rgba(255,255,255,0.4)", textTransform: "uppercase", letterSpacing: "0.06em", marginBottom: 12 }}>Conversaciones</div>
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {CONVERSATIONS.map(c => (
              <button key={c.id} onClick={() => openConv(c)} style={{
                display: "flex", alignItems: "center", gap: 14, padding: "16px 16px",
                borderRadius: 16, border: "none", cursor: "pointer", textAlign: "left",
                background: c.active ? "rgba(255,255,255,0.08)" : "rgba(255,255,255,0.03)",
              }}>
                <div style={{
                  width: 44, height: 44, borderRadius: 14, flex: "none",
                  background: c.active ? "var(--teal-400)" : "rgba(255,255,255,0.06)",
                  display: "flex", alignItems: "center", justifyContent: "center",
                }}>
                  <Icon name="message-circle" size={20} color={c.active ? "#fff" : "rgba(255,255,255,0.4)"} />
                </div>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontWeight: 600, fontSize: 15, color: "#fff", marginBottom: 3 }}>{c.title}</div>
                  <div style={{ fontSize: 12, color: "rgba(255,255,255,0.4)" }}>
                    {c.active && <span style={{ color: "var(--teal-200)", fontWeight: 600 }}>Activa · </span>}
                    {c.date}
                  </div>
                </div>
                <Icon name="chevron-right" size={18} color="rgba(255,255,255,0.3)" />
              </button>
            ))}
          </div>
        </div>
      </div>
    );
  }

  // ─── Active Chat View (call-style) ───
  return (
    <div style={{ position: "absolute", inset: 0, background: "var(--ink)", display: "flex", flexDirection: "column", color: "#fff" }}>

      {/* Top bar — call style */}
      <div style={{
        padding: "10px 16px", flex: "none",
        background: "rgba(255,255,255,0.04)",
        borderBottom: "1px solid rgba(255,255,255,0.06)",
        display: "flex", alignItems: "center", gap: 12,
      }}>
        <button onClick={() => setView("list")} style={{ width: 36, height: 36, borderRadius: 999, border: "none", background: "rgba(255,255,255,0.08)", cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center" }}>
          <Icon name="chevron-left" size={20} color="#fff" />
        </button>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontSize: 14, fontWeight: 700 }}>{activeConv.title}</div>
          <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 11, color: "rgba(255,255,255,0.5)" }}>
            <span style={{ width: 6, height: 6, borderRadius: 999, background: micOn ? "var(--worked)" : "var(--fg-3)" }} />
            {micOn ? "Micrófono activo" : "Micrófono silenciado"}
          </div>
        </div>
        {/* Waveform indicator when mic on */}
        {micOn && (
          <div style={{ display: "flex", alignItems: "center", gap: 2, height: 20 }}>
            {[8, 14, 10, 18, 12, 16, 8].map((h, i) => (
              <span key={i} style={{
                width: 3, height: h, borderRadius: 2, background: "var(--teal-300)",
                animation: `bovwave 1.0s ease-in-out ${i * 0.07}s infinite alternate`,
              }} />
            ))}
          </div>
        )}
      </div>

      {/* Messages */}
      <div ref={scrollRef} style={{ flex: 1, overflow: "auto", padding: "16px 16px 8px", display: "flex", flexDirection: "column", gap: 12 }}>
        {messages.map((m, i) => (
          <div key={i}>
            {m.role === "user" ? (
              <div style={{ display: "flex", justifyContent: "flex-end" }}>
                <div style={{ maxWidth: "80%" }}>
                  <div style={{
                    background: "var(--teal-400)", color: "#fff",
                    padding: "12px 16px", borderRadius: 18, borderBottomRightRadius: 6,
                    fontSize: 15, lineHeight: 1.4,
                  }}>
                    {m.text}
                  </div>
                  <div style={{ textAlign: "right", fontSize: 10, color: "rgba(255,255,255,0.3)", marginTop: 4, display: "flex", alignItems: "center", justifyContent: "flex-end", gap: 4 }}>
                    <Icon name={m.via === "voice" ? "mic" : "keyboard"} size={10} color="rgba(255,255,255,0.3)" />
                    {m.via === "voice" ? "Voz" : "Texto"}
                  </div>
                </div>
              </div>
            ) : (
              <div style={{ display: "flex", gap: 10, alignItems: "flex-start", maxWidth: "85%" }}>
                <div style={{
                  width: 28, height: 28, borderRadius: 999, flex: "none",
                  background: "rgba(255,255,255,0.08)",
                  display: "flex", alignItems: "center", justifyContent: "center",
                }}>
                  <Icon name="sparkles" size={14} color="var(--teal-200)" />
                </div>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{
                    background: "rgba(255,255,255,0.06)",
                    border: "1px solid rgba(255,255,255,0.08)",
                    padding: "12px 16px", borderRadius: 18, borderBottomLeftRadius: 6,
                    fontSize: 15, lineHeight: 1.45, color: "rgba(255,255,255,0.9)",
                  }}>
                    {m.text}
                  </div>
                  {/* File attachment */}
                  {m.file && (
                    <button style={{
                      display: "flex", alignItems: "center", gap: 10, marginTop: 8,
                      padding: "10px 14px", borderRadius: 12,
                      background: "rgba(255,255,255,0.06)", border: "1px solid rgba(255,255,255,0.08)",
                      cursor: "pointer", width: "100%", textAlign: "left",
                    }}>
                      <div style={{
                        width: 36, height: 36, borderRadius: 10,
                        background: "var(--teal-400)", display: "flex", alignItems: "center", justifyContent: "center", flex: "none",
                      }}>
                        <Icon name="file-text" size={18} color="#fff" />
                      </div>
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div style={{ fontSize: 13, fontWeight: 600, color: "#fff", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{m.file.name}</div>
                        <div style={{ fontSize: 11, color: "rgba(255,255,255,0.4)" }}>{m.file.size}</div>
                      </div>
                      <Icon name="download" size={20} color="var(--teal-200)" />
                    </button>
                  )}
                  {/* Speaker indicator */}
                  <div style={{ fontSize: 10, color: "rgba(255,255,255,0.3)", marginTop: 4, display: "flex", alignItems: "center", gap: 4 }}>
                    <Icon name={speakerOn ? "volume-2" : "volume-x"} size={10} color="rgba(255,255,255,0.3)" />
                    {speakerOn ? "Reproducido" : "Silenciado"}
                  </div>
                </div>
              </div>
            )}
          </div>
        ))}

        {/* AI typing indicator */}
        {aiTyping && (
          <div style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
            <div style={{ width: 28, height: 28, borderRadius: 999, flex: "none", background: "rgba(255,255,255,0.08)", display: "flex", alignItems: "center", justifyContent: "center" }}>
              <Icon name="sparkles" size={14} color="var(--teal-200)" />
            </div>
            <div style={{
              background: "rgba(255,255,255,0.06)", border: "1px solid rgba(255,255,255,0.08)",
              padding: "14px 18px", borderRadius: 18, borderBottomLeftRadius: 6,
              display: "flex", gap: 6, alignItems: "center",
            }}>
              {[0, 0.2, 0.4].map((d, i) => (
                <span key={i} style={{
                  width: 8, height: 8, borderRadius: 999, background: "var(--teal-300)",
                  animation: `bouncedot 1.4s ease-in-out ${d}s infinite`,
                }} />
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Bottom controls — call bar + text input */}
      <div style={{ flex: "none", borderTop: "1px solid rgba(255,255,255,0.06)" }}>

        {/* Text input (only when mic is off) */}
        {!micOn && (
          <div style={{
            padding: "10px 16px", display: "flex", gap: 8, alignItems: "center",
            background: "rgba(255,255,255,0.03)",
          }}>
            <input
              value={inputText}
              onChange={e => setInputText(e.target.value)}
              onKeyDown={e => e.key === "Enter" && sendText()}
              placeholder="Escribe un mensaje…"
              style={{
                flex: 1, padding: "12px 16px", borderRadius: 999,
                border: "1px solid rgba(255,255,255,0.10)",
                background: "rgba(255,255,255,0.06)",
                color: "#fff", fontSize: 15, fontFamily: "var(--font-sans)",
                outline: "none",
              }}
            />
            <button onClick={sendText} style={{
              width: 44, height: 44, borderRadius: 999, border: "none",
              background: inputText.trim() ? "var(--teal-400)" : "rgba(255,255,255,0.06)",
              cursor: inputText.trim() ? "pointer" : "default",
              display: "flex", alignItems: "center", justifyContent: "center",
            }}>
              <Icon name="send" size={20} color={inputText.trim() ? "#fff" : "rgba(255,255,255,0.3)"} />
            </button>
          </div>
        )}

        {/* Call controls bar */}
        <div style={{
          padding: "14px 24px 28px", display: "flex", alignItems: "center", justifyContent: "center", gap: 20,
        }}>
          {/* Speaker toggle */}
          <button onClick={() => setSpeakerOn(!speakerOn)} style={{
            width: 52, height: 52, borderRadius: 999, border: "none",
            background: speakerOn ? "rgba(255,255,255,0.08)" : "rgba(255,255,255,0.20)",
            cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center",
            flexDirection: "column", gap: 2,
          }}>
            <Icon name={speakerOn ? "volume-2" : "volume-x"} size={24} color={speakerOn ? "#fff" : "var(--not-worked)"} />
          </button>
          <span style={{ fontSize: 10, color: "rgba(255,255,255,0.35)", position: "absolute", marginTop: 60, marginLeft: -110, width: 52, textAlign: "center" }}>
            {speakerOn ? "Bocina" : "Silenciada"}
          </span>

          {/* Mic toggle (big) */}
          <div style={{ position: "relative" }}>
            <button onClick={toggleMic} style={{
              width: 72, height: 72, borderRadius: 999, border: "none",
              background: micOn ? "var(--teal-400)" : "rgba(255,255,255,0.12)",
              cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center",
              boxShadow: micOn ? "var(--shadow-mic)" : "none",
              transition: "all 0.2s var(--ease-out)",
            }}>
              <Icon name={micOn ? "mic" : "mic-off"} size={32} color="#fff" stroke={2.2} />
            </button>
            {micOn && [0, 0.8].map((d, i) => (
              <span key={i} style={{
                position: "absolute", inset: -5, borderRadius: 999,
                border: "2px solid var(--teal-300)", opacity: 0,
                animation: `bovpulse 1.6s var(--ease-out) ${d}s infinite`,
                pointerEvents: "none",
              }} />
            ))}
          </div>

          {/* Hang up */}
          <button onClick={onClose} style={{
            width: 52, height: 52, borderRadius: 999, border: "none",
            background: "var(--not-worked)", cursor: "pointer",
            display: "flex", alignItems: "center", justifyContent: "center",
          }}>
            <Icon name="phone-off" size={24} color="#fff" />
          </button>
        </div>

        {/* Labels under controls */}
        <div style={{
          display: "flex", justifyContent: "center", gap: 20, marginTop: -18, paddingBottom: 8,
        }}>
          <span style={{ width: 52, textAlign: "center", fontSize: 10, color: "rgba(255,255,255,0.35)" }}>
            {speakerOn ? "Bocina" : "Silenciada"}
          </span>
          <span style={{ width: 72, textAlign: "center", fontSize: 10, color: "rgba(255,255,255,0.35)" }}>
            {micOn ? "Hablando" : "Silenciado"}
          </span>
          <span style={{ width: 52, textAlign: "center", fontSize: 10, color: "rgba(255,255,255,0.35)" }}>
            Colgar
          </span>
        </div>
      </div>

      <style>{`
        @keyframes bovpulse { 0% { transform: scale(1); opacity: 0.55; } 100% { transform: scale(1.6); opacity: 0; } }
        @keyframes bovwave  { from { transform: scaleY(0.4); } to { transform: scaleY(1); } }
        @keyframes bouncedot {
          0%, 80%, 100% { transform: scale(0.6); opacity: 0.4; }
          40% { transform: scale(1); opacity: 1; }
        }
      `}</style>
    </div>
  );
}

Object.assign(window, { AdvancedChatScreen });
