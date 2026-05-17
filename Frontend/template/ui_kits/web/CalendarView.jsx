// CalendarView.jsx — Full-size web calendar with day detail sidebar, tarifa modal.

const WEB_TARIFA = 225;
const WEB_PAD = 2; // Oct 2025 → Wed

function makeWebDayData() {
  const statuses = {
    k1r: [0,1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,0,1,0,0,0,0,0,1,0,0,0,3,3,3,3],
    p2r: [0,0,0,0,1,0,0,0,0,0,1,0,0,0,0,0,0,0,1,0,0,0,0,0,0,0,0,3,3,3,3],
    m3p: [0,0,1,0,0,0,1,0,0,1,0,0,0,0,1,0,0,0,1,0,1,0,0,0,1,0,0,3,3,3,3],
  };
  const notes = {
    k1r: {
      2: [{ desc: "Día libre del operador", monto: 0 }],
      5: [{ desc: "Combustible", monto: 180 }],
      9: [{ desc: "Llantas delanteras", monto: 400 }, { desc: "Revisión técnica OK", monto: 0 }],
      3: [{ desc: "Pago operador", monto: 600 }],
    },
    p2r: {
      5: [{ desc: "Ruta extra a Zona Norte", monto: 90 }],
      8: [{ desc: "Pago operador", monto: 1200 }],
      4: [{ desc: "Combustible", monto: 220 }],
    },
    m3p: {
      3: [{ desc: "Falla mecánica", monto: 0 }],
      7: [{ desc: "Combustible", monto: 200 }],
      2: [{ desc: "Pago operador", monto: 900 }],
    },
  };
  return { statuses, notes };
}

function CalendarView() {
  const [bus, setBus] = React.useState("k1r");
  const [selDay, setSelDay] = React.useState(null);
  const [showTarifa, setShowTarifa] = React.useState(false);
  const [tarifa, setTarifa] = React.useState(WEB_TARIFA);

  const { statuses: initSt, notes: initN } = React.useMemo(makeWebDayData, []);
  const [allSt, setAllSt] = React.useState(initSt);
  const [allNotes, setAllNotes] = React.useState(initN);

  const days = allSt[bus];
  const dayLabels = ["Lun","Mar","Mié","Jue","Vie","Sáb","Dom"];

  const worked = days.filter(d => d === 0).length;
  const notWorked = days.filter(d => d === 1).length;
  const totalExp = Object.values(allNotes[bus] || {}).flat().reduce((a, n) => a + (n.monto || 0), 0);
  const income = worked * tarifa;
  const profit = income - totalExp;

  const setDaySt = (d, st) => setAllSt(p => ({ ...p, [bus]: p[bus].map((s, i) => i === d - 1 ? st : s) }));
  const getDN = (d) => (allNotes[bus] || {})[d] || [];
  const setDN = (d, n) => setAllNotes(p => ({ ...p, [bus]: { ...p[bus], [d]: n } }));

  return (
    <>
      <TopBar eyebrow="Octubre 2025" title="Calendario" action={
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <WebButton variant="secondary" icon="chevron-left" />
          <span style={{ fontWeight: 700, fontSize: 18, minWidth: 160, textAlign: "center" }}>Octubre 2025</span>
          <WebButton variant="secondary" icon="chevron-right" />
          <div style={{ width: 1, height: 28, background: "var(--line)", margin: "0 8px" }} />
          <WebButton variant="secondary" icon="receipt" onClick={() => setShowTarifa(true)}>
            Tarifa: S/ {tarifa}
          </WebButton>
          <WebButton variant="primary" icon="file-spreadsheet">Descargar Excel</WebButton>
        </div>
      } />

      <div style={{ flex: 1, display: "flex", overflow: "hidden" }}>
        {/* Main calendar area */}
        <div style={{ flex: 1, padding: 28, overflow: "auto", display: "flex", flexDirection: "column", gap: 20 }}>

          {/* Bus selector tabs */}
          <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
            {["k1r", "p2r", "m3p"].map(a => (
              <button key={a} onClick={() => { setBus(a); setSelDay(null); }} style={{
                display: "flex", alignItems: "center", gap: 8,
                padding: "10px 20px", borderRadius: 12, border: "none", cursor: "pointer",
                background: a === bus ? "var(--ink)" : "var(--surface)",
                color: a === bus ? "#fff" : "var(--fg-1)",
                fontFamily: "var(--font-mono)", fontWeight: 700, fontSize: 16,
                boxShadow: a === bus ? "var(--shadow-2)" : "var(--shadow-1)",
              }}>
                <WebIcon name="bus" size={18} color={a === bus ? "var(--teal-200)" : "var(--teal-400)"} />
                {a}
              </button>
            ))}
            <div style={{ marginLeft: "auto", display: "flex", gap: 16, fontSize: 13, fontWeight: 600, color: "var(--fg-2)" }}>
              <span><span style={{ fontWeight: 800, color: "var(--ink)", fontSize: 18, fontFamily: "var(--font-mono)" }}>{worked}</span> trabajados</span>
              <span><span style={{ fontWeight: 800, color: "var(--not-worked-strong)", fontSize: 18, fontFamily: "var(--font-mono)" }}>{notWorked}</span> libres</span>
            </div>
          </div>

          {/* Big calendar grid */}
          <WebCard padding={0} style={{ flex: 1 }}>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(7, 1fr)", borderBottom: "1px solid var(--line)" }}>
              {dayLabels.map((d, i) => (
                <div key={i} style={{ padding: "14px 0", textAlign: "center", fontSize: 13, fontWeight: 700, color: "var(--fg-3)", textTransform: "uppercase", letterSpacing: "0.04em" }}>{d}</div>
              ))}
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(7, 1fr)" }}>
              {Array.from({ length: WEB_PAD }).map((_, i) => <div key={"p"+i} style={{ borderRight: "1px solid var(--line)", borderBottom: "1px solid var(--line)", minHeight: 90 }} />)}
              {days.map((st, i) => {
                const d = i + 1;
                const isToday = d === 9;
                const isSel = selDay === d;
                const dn = getDN(d);
                const hasNotes = dn.length > 0;
                const hasMonto = dn.some(n => n.monto > 0);
                const palette = {
                  0: { bg: "var(--worked-bg)", fg: "var(--worked-strong)", label: "Trabajó" },
                  1: { bg: "var(--not-worked-bg)", fg: "var(--not-worked-strong)", label: "No trabajó" },
                  2: { bg: "var(--surface)", fg: "var(--fg-3)", label: "" },
                  3: { bg: "var(--bg-deep)", fg: "var(--fg-4)", label: "" },
                };
                const p = palette[st];
                return (
                  <button key={i} onClick={() => st < 3 && setSelDay(d)} style={{
                    minHeight: 90, padding: 10, borderRight: "1px solid var(--line)", borderBottom: "1px solid var(--line)",
                    background: isSel ? "var(--teal-50)" : "var(--surface)",
                    cursor: st < 3 ? "pointer" : "default", border: "none",
                    borderRight: "1px solid var(--line)", borderBottom: "1px solid var(--line)",
                    outline: isSel ? "2px solid var(--teal-400)" : isToday ? "2px solid var(--teal-300)" : "none",
                    outlineOffset: -2,
                    display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 6,
                    fontFamily: "var(--font-sans)", textAlign: "left",
                  }}>
                    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", width: "100%" }}>
                      <span style={{ fontFamily: "var(--font-mono)", fontWeight: 700, fontSize: 18, color: isSel ? "var(--teal-500)" : "var(--ink)" }}>{d}</span>
                      {st < 2 && <span style={{ width: 10, height: 10, borderRadius: 999, background: p.fg }} />}
                    </div>
                    {st < 2 && <span style={{ fontSize: 11, fontWeight: 600, color: p.fg }}>{p.label}</span>}
                    {hasNotes && (
                      <div style={{ fontSize: 11, color: "var(--fg-2)", display: "flex", flexDirection: "column", gap: 2, width: "100%" }}>
                        {dn.slice(0, 2).map((n, j) => (
                          <span key={j} style={{ display: "flex", justifyContent: "space-between", gap: 4 }}>
                            <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{n.desc}</span>
                            {n.monto > 0 && <span style={{ fontFamily: "var(--font-mono)", fontWeight: 600, flex: "none", color: "var(--not-worked-strong)" }}>-{n.monto}</span>}
                          </span>
                        ))}
                        {dn.length > 2 && <span style={{ fontSize: 10, color: "var(--fg-3)" }}>+{dn.length - 2} más</span>}
                      </div>
                    )}
                  </button>
                );
              })}
              {/* Pad end to fill row */}
              {Array.from({ length: (7 - (WEB_PAD + 31) % 7) % 7 }).map((_, i) => <div key={"e"+i} style={{ borderRight: "1px solid var(--line)", borderBottom: "1px solid var(--line)", minHeight: 90, background: "var(--bg-deep)" }} />)}
            </div>
            <div style={{ padding: "12px 20px", display: "flex", gap: 20, fontSize: 12, color: "var(--fg-3)" }}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}><span style={{ width: 10, height: 10, borderRadius: 999, background: "var(--worked)" }} />Trabajó</span>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}><span style={{ width: 10, height: 10, borderRadius: 999, background: "var(--not-worked)" }} />No trabajó</span>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}><span style={{ width: 10, height: 10, borderRadius: 999, background: "var(--no-record)" }} />Sin registro</span>
              <span style={{ marginLeft: "auto", fontSize: 13 }}>
                Ganancia: <strong style={{ fontFamily: "var(--font-mono)", color: "var(--ink)" }}>S/ {profit.toLocaleString()}</strong>
                <span style={{ margin: "0 8px", color: "var(--line-2)" }}>|</span>
                Ingresos: <strong style={{ fontFamily: "var(--font-mono)" }}>S/ {income.toLocaleString()}</strong>
                <span style={{ margin: "0 8px", color: "var(--line-2)" }}>|</span>
                Gastos: <strong style={{ fontFamily: "var(--font-mono)", color: "var(--not-worked-strong)" }}>S/ {totalExp.toLocaleString()}</strong>
              </span>
            </div>
          </WebCard>
        </div>

        {/* Day detail sidebar */}
        {selDay && (
          <div style={{
            width: 380, borderLeft: "1px solid var(--line)", background: "var(--surface)",
            display: "flex", flexDirection: "column", overflow: "auto", flex: "none",
          }}>
            <WebDayDetail
              day={selDay} bus={bus} status={days[selDay - 1]}
              notes={getDN(selDay)} tarifa={tarifa}
              onSetStatus={(st) => setDaySt(selDay, st)}
              onSetNotes={(n) => setDN(selDay, n)}
              onClose={() => setSelDay(null)}
            />
          </div>
        )}
      </div>

      {/* Tarifa modal */}
      {showTarifa && <WebTarifaModal tarifa={tarifa} onClose={() => setShowTarifa(false)} onSave={(v) => { setTarifa(v); setShowTarifa(false); }} />}
    </>
  );
}

// ─────────── Web Day Detail Sidebar ───────────
function WebDayDetail({ day, bus, status, notes, tarifa, onSetStatus, onSetNotes, onClose }) {
  const [localNotes, setLocalNotes] = React.useState(notes.length ? notes : [{ desc: "", monto: 0 }]);
  const [editing, setEditing] = React.useState(false);

  React.useEffect(() => { setLocalNotes(notes.length ? notes : [{ desc: "", monto: 0 }]); setEditing(false); }, [day, bus]);

  const statusLabel = status === 0 ? "Trabajó" : status === 1 ? "No trabajó" : "Sin registro";
  const statusColor = status === 0 ? "var(--worked)" : status === 1 ? "var(--not-worked)" : "var(--fg-3)";
  const statusBg = status === 0 ? "var(--worked-bg)" : status === 1 ? "var(--not-worked-bg)" : "var(--no-record-bg)";

  const addNote = () => setLocalNotes(p => [...p, { desc: "", monto: 0 }]);
  const upd = (i, f, v) => setLocalNotes(p => p.map((n, j) => j === i ? { ...n, [f]: f === "monto" ? Number(v) || 0 : v } : n));
  const rem = (i) => setLocalNotes(p => p.filter((_, j) => j !== i));
  const save = () => onSetNotes(localNotes.filter(n => n.desc.trim()));

  const inputStyle = {
    width: "100%", padding: "10px 14px", borderRadius: 10,
    border: "1px solid var(--line-2)", background: "var(--bg)",
    fontSize: 14, fontFamily: "var(--font-sans)", color: "var(--fg-1)",
  };

  return (
    <>
      {/* Header */}
      <div style={{ padding: "20px 20px 16px", borderBottom: "1px solid var(--line)", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span style={{ fontFamily: "var(--font-mono)", fontWeight: 800, fontSize: 32, color: "var(--ink)" }}>{day}</span>
          <div>
            <div style={{ fontSize: 14, fontWeight: 600 }}>Oct {day}, 2025</div>
            <span style={{ fontFamily: "var(--font-mono)", fontSize: 13, fontWeight: 600, color: "var(--teal-400)" }}>{bus}</span>
          </div>
        </div>
        <button onClick={onClose} style={{ width: 36, height: 36, borderRadius: 10, border: "1px solid var(--line)", background: "var(--bg)", cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center" }}>
          <WebIcon name="x" size={18} color="var(--fg-2)" />
        </button>
      </div>

      {/* Status */}
      <div style={{ padding: "16px 20px", borderBottom: "1px solid var(--line)" }}>
        <div style={{ fontSize: 11, fontWeight: 700, color: "var(--fg-3)", textTransform: "uppercase", letterSpacing: "0.06em", marginBottom: 10 }}>Estado</div>
        {!editing && status < 2 ? (
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <div style={{
              flex: 1, display: "flex", alignItems: "center", justifyContent: "center", gap: 8,
              padding: "12px 0", borderRadius: 12, background: statusBg, color: statusColor,
              fontWeight: 700, fontSize: 15, border: `2px solid ${statusColor}`,
            }}>
              <WebIcon name={status === 0 ? "check-circle-2" : "x-circle"} size={18} color={statusColor} stroke={2.4} />
              {statusLabel}
            </div>
            <button onClick={() => setEditing(true)} style={{
              width: 44, height: 44, borderRadius: 10, border: "1px solid var(--line)",
              background: "var(--bg)", cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center",
            }}>
              <WebIcon name="pencil" size={16} color="var(--fg-2)" />
            </button>
          </div>
        ) : (
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
            {[0, 1].map(st => {
              const active = status === st;
              const c = st === 0 ? { bg: "var(--worked-bg)", fg: "var(--worked-strong)", bdr: "var(--worked)", icon: "check-circle-2", label: "Trabajó" } : { bg: "var(--not-worked-bg)", fg: "var(--not-worked-strong)", bdr: "var(--not-worked)", icon: "x-circle", label: "No trabajó" };
              return (
                <button key={st} onClick={() => { onSetStatus(st); setEditing(false); }} style={{
                  display: "flex", alignItems: "center", justifyContent: "center", gap: 8,
                  padding: "14px 0", borderRadius: 12, cursor: "pointer", fontWeight: 700, fontSize: 15,
                  fontFamily: "var(--font-sans)",
                  background: active ? c.bg : "var(--bg)", color: active ? c.fg : "var(--fg-2)",
                  border: active ? `2px solid ${c.bdr}` : "1px solid var(--line)",
                }}>
                  <WebIcon name={c.icon} size={18} color={active ? c.fg : "var(--fg-3)"} />
                  {c.label}
                </button>
              );
            })}
          </div>
        )}
      </div>

      {/* Tarifa */}
      <div style={{ padding: "12px 20px", borderBottom: "1px solid var(--line)", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <div>
          <div style={{ fontSize: 11, fontWeight: 700, color: "var(--fg-3)", textTransform: "uppercase", letterSpacing: "0.04em" }}>Tarifa</div>
          <WebAmount value={tarifa} size="md" />
        </div>
        {status === 0 && <span style={{ fontSize: 13, color: "var(--worked-strong)", fontWeight: 600 }}>= S/ {tarifa}</span>}
      </div>

      {/* Notes / expenses */}
      <div style={{ padding: "16px 20px", flex: 1 }}>
        <div style={{ fontSize: 11, fontWeight: 700, color: "var(--fg-3)", textTransform: "uppercase", letterSpacing: "0.06em", marginBottom: 12 }}>Notas y gastos</div>
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {localNotes.map((n, i) => (
            <div key={i} style={{ display: "flex", gap: 8, alignItems: "flex-start" }}>
              <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 6 }}>
                <input value={n.desc} placeholder="Descripción / nota" onChange={e => upd(i, "desc", e.target.value)} style={inputStyle} />
                <div style={{ position: "relative" }}>
                  <span style={{ position: "absolute", left: 14, top: "50%", transform: "translateY(-50%)", fontFamily: "var(--font-mono)", fontWeight: 500, color: "var(--fg-3)", fontSize: 13, pointerEvents: "none" }}>S/</span>
                  <input type="number" value={n.monto || ""} placeholder="0" onChange={e => upd(i, "monto", e.target.value)} style={{ ...inputStyle, paddingLeft: 40, fontFamily: "var(--font-mono)", fontWeight: 500 }} />
                </div>
              </div>
              {localNotes.length > 1 && (
                <button onClick={() => rem(i)} style={{ width: 36, height: 36, borderRadius: 8, border: "1px solid var(--line)", background: "var(--bg)", cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center", marginTop: 6 }}>
                  <WebIcon name="trash-2" size={14} color="var(--not-worked)" />
                </button>
              )}
            </div>
          ))}
        </div>
        <button onClick={addNote} style={{
          display: "flex", alignItems: "center", gap: 6, marginTop: 12,
          padding: "10px 14px", borderRadius: 10, border: "1px dashed var(--line-2)",
          background: "transparent", cursor: "pointer", width: "100%", justifyContent: "center",
          fontSize: 13, fontWeight: 600, color: "var(--fg-2)", fontFamily: "var(--font-sans)",
        }}>
          <WebIcon name="plus" size={16} color="var(--fg-2)" /> Agregar nota
        </button>
        <div style={{ fontSize: 11, color: "var(--fg-3)", marginTop: 8 }}>Notas sin monto o con S/ 0 son solo notas.</div>
        <WebButton variant="primary" icon="check" onClick={save} style={{ width: "100%", marginTop: 16, height: 44, justifyContent: "center" }}>Guardar</WebButton>
      </div>
    </>
  );
}

// ─────────── Web Tarifa Modal ───────────
function WebTarifaModal({ tarifa, onClose, onSave }) {
  const [val, setVal] = React.useState(tarifa);
  const [scope, setScope] = React.useState(null);

  const scopes = [
    { id: "month", label: "Cambiar para este mes", desc: "Todos los días de octubre" },
    { id: "day", label: "Cambiar para este día", desc: "Solo el día seleccionado" },
    { id: "from-today", label: "Cambiar a partir de hoy", desc: "Días anteriores sin cambio" },
  ];

  return (
    <div style={{ position: "fixed", inset: 0, zIndex: 100, display: "flex", alignItems: "center", justifyContent: "center" }}>
      <div onClick={onClose} style={{ position: "absolute", inset: 0, background: "rgba(15,26,29,0.45)" }} />
      <div style={{ position: "relative", width: 440, background: "var(--surface)", borderRadius: 20, padding: 28, boxShadow: "var(--shadow-3)" }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 20 }}>
          <h3 style={{ margin: 0, fontSize: 22, fontWeight: 700 }}>Cambiar tarifa</h3>
          <button onClick={onClose} style={{ width: 36, height: 36, borderRadius: 10, border: "1px solid var(--line)", background: "var(--bg)", cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center" }}>
            <WebIcon name="x" size={18} color="var(--fg-2)" />
          </button>
        </div>
        <p style={{ margin: "0 0 20px", fontSize: 14, color: "var(--fg-2)" }}>Actual: <strong style={{ fontFamily: "var(--font-mono)" }}>S/ {tarifa}</strong></p>
        <label style={{ fontSize: 12, fontWeight: 600, color: "var(--fg-2)", display: "block", marginBottom: 6 }}>Nueva tarifa</label>
        <div style={{ position: "relative", marginBottom: 20 }}>
          <span style={{ position: "absolute", left: 14, top: "50%", transform: "translateY(-50%)", fontFamily: "var(--font-mono)", fontWeight: 500, color: "var(--fg-3)", pointerEvents: "none" }}>S/</span>
          <input type="number" value={val} onChange={e => setVal(Number(e.target.value) || 0)} style={{
            width: "100%", padding: "14px 14px 14px 42px", borderRadius: 12,
            border: "2px solid var(--teal-400)", background: "var(--bg)",
            fontSize: 28, fontFamily: "var(--font-mono)", fontWeight: 600, color: "var(--ink)",
          }} />
        </div>
        <div style={{ fontSize: 12, fontWeight: 700, color: "var(--fg-3)", textTransform: "uppercase", letterSpacing: "0.04em", marginBottom: 10 }}>¿Cómo aplicar?</div>
        <div style={{ display: "flex", flexDirection: "column", gap: 8, marginBottom: 24 }}>
          {scopes.map(s => (
            <button key={s.id} onClick={() => setScope(s.id)} style={{
              display: "flex", alignItems: "center", gap: 14, padding: "14px 16px",
              borderRadius: 14, cursor: "pointer", textAlign: "left",
              border: scope === s.id ? "2px solid var(--teal-400)" : "1px solid var(--line)",
              background: scope === s.id ? "var(--teal-50)" : "var(--bg)",
            }}>
              <span style={{ width: 20, height: 20, borderRadius: 999, border: scope === s.id ? "6px solid var(--teal-400)" : "2px solid var(--line-2)", flex: "none" }} />
              <div>
                <div style={{ fontWeight: 600, fontSize: 14, color: "var(--ink)", fontFamily: "var(--font-sans)" }}>{s.label}</div>
                <div style={{ fontSize: 12, color: "var(--fg-3)", marginTop: 2 }}>{s.desc}</div>
              </div>
            </button>
          ))}
        </div>
        <div style={{ display: "flex", gap: 10 }}>
          <WebButton variant="secondary" onClick={onClose} style={{ flex: 1, justifyContent: "center" }}>Cancelar</WebButton>
          <WebButton variant="primary" icon="check" onClick={() => scope && onSave(val)} style={{ flex: 1, justifyContent: "center", opacity: scope ? 1 : 0.4 }}>Guardar</WebButton>
        </div>
      </div>
    </div>
  );
}

Object.assign(window, { CalendarView, WebDayDetail, WebTarifaModal });
