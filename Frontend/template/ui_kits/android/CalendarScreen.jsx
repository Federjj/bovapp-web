// CalendarScreen.jsx — per-bus monthly calendar with day-detail sheet, notes/gastos, tarifa modal.

// Synthetic data store
const TARIFA_DEFAULT = 225;
const MONTH_LABEL = "Octubre 2025";
const PAD_START = 2; // Oct 2025 starts Wed (L=0, M=1, M=2)

function makeDayData() {
  // status: 0=worked, 1=not-worked, 2=no-record, 3=future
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
    },
    p2r: {
      5: [{ desc: "Ruta extra a Zona Norte", monto: 90 }],
      8: [{ desc: "Pago operador", monto: 1200 }],
    },
    m3p: {
      3: [{ desc: "Falla mecánica", monto: 0 }],
      7: [{ desc: "Combustible", monto: 200 }],
    },
  };
  return { statuses, notes };
}

function CalendarScreen({ onBack, onMic, onTab, active, bus = "k1r" }) {
  const [selectedBus, setSelectedBus] = React.useState(bus);
  const [selectedDay, setSelectedDay] = React.useState(null);
  const [showTarifaModal, setShowTarifaModal] = React.useState(false);

  const { statuses: initStatuses, notes: initNotes } = React.useMemo(makeDayData, []);
  const [allStatuses, setAllStatuses] = React.useState(initStatuses);
  const [allNotes, setAllNotes] = React.useState(initNotes);
  const [tarifa, setTarifa] = React.useState(TARIFA_DEFAULT);

  const days = allStatuses[selectedBus];
  const dayLabels = ["L","M","M","J","V","S","D"];

  // Summary calc
  const worked = days.filter(d => d === 0).length;
  const notWorked = days.filter(d => d === 1).length;
  const totalNotes = Object.values(allNotes[selectedBus] || {});
  const totalExpense = totalNotes.flat().reduce((a, n) => a + (n.monto || 0), 0);
  const income = worked * tarifa;
  const profit = income - totalExpense;

  const setDayStatus = (day, st) => {
    setAllStatuses(prev => {
      const copy = { ...prev, [selectedBus]: [...prev[selectedBus]] };
      copy[selectedBus][day - 1] = st;
      return copy;
    });
  };

  const getDayNotes = (day) => (allNotes[selectedBus] || {})[day] || [];
  const setDayNotes = (day, notes) => {
    setAllNotes(prev => {
      const busCopy = { ...(prev[selectedBus] || {}), [day]: notes };
      return { ...prev, [selectedBus]: busCopy };
    });
  };

  return (
    <>
      <ScreenHeader eyebrow={MONTH_LABEL} title="Calendario" onBack={onBack}
        action={
          <button onClick={() => setShowTarifaModal(true)} style={{
            display: "flex", alignItems: "center", gap: 6, padding: "8px 12px",
            borderRadius: 999, border: "1px solid var(--line)", background: "var(--surface)",
            cursor: "pointer", fontFamily: "var(--font-mono)", fontWeight: 600, fontSize: 14,
          }}>
            <Icon name="receipt" size={16} color="var(--teal-400)" />
            S/ {tarifa}
          </button>
        }
      />

      <div style={{ flex: 1, overflowY: "auto", padding: "0 20px 140px" }}>
        {/* Bus selector */}
        <div style={{ display: "flex", gap: 8, marginBottom: 16, overflowX: "auto", paddingBottom: 4 }}>
          {["k1r", "p2r", "m3p"].map(a => (
            <BusChip key={a} alias={a} active={a === selectedBus} onClick={() => { setSelectedBus(a); setSelectedDay(null); }} />
          ))}
        </div>

        {/* Summary row */}
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 8, marginBottom: 16 }}>
          {[
            { label: "Ganancia", val: profit, color: "var(--ink)" },
            { label: "Ingresos", val: income, color: "var(--worked-strong)" },
            { label: "Gastos", val: totalExpense, color: "var(--not-worked-strong)" },
          ].map(s => (
            <Card key={s.label} style={{ padding: 12, textAlign: "center" }}>
              <div style={{ fontSize: 10, fontWeight: 700, color: "var(--fg-3)", textTransform: "uppercase", letterSpacing: "0.04em", marginBottom: 4 }}>{s.label}</div>
              <Amount value={s.val} size="md" color={s.color} />
            </Card>
          ))}
        </div>

        {/* Calendar grid */}
        <Card style={{ padding: 14, marginBottom: 16 }}>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(7, 1fr)", gap: 4, marginBottom: 6 }}>
            {dayLabels.map((d, i) => (
              <div key={i} style={{ textAlign: "center", fontSize: 11, fontWeight: 700, color: "var(--fg-3)", padding: "4px 0" }}>{d}</div>
            ))}
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(7, 1fr)", gap: 4 }}>
            {Array.from({ length: PAD_START }).map((_, i) => <div key={"p"+i} />)}
            {days.map((st, i) => {
              const dayNum = i + 1;
              const isToday = dayNum === 9;
              const isSel = selectedDay === dayNum;
              const hasNotes = getDayNotes(dayNum).length > 0;
              const palette = {
                0: { bg: "var(--worked-bg)", fg: "var(--worked-strong)", dot: "var(--worked)" },
                1: { bg: "var(--not-worked-bg)", fg: "var(--not-worked-strong)", dot: "var(--not-worked)" },
                2: { bg: "var(--surface)", fg: "var(--fg-3)", dot: "var(--no-record)", border: "1px solid var(--line)" },
                3: { bg: "transparent", fg: "var(--fg-4)", dot: null },
              };
              const p = palette[st];
              return (
                <button key={i} onClick={() => st < 3 && setSelectedDay(dayNum)} style={{
                  aspectRatio: "1 / 1", borderRadius: 10, border: p.border || "none",
                  background: isSel ? "var(--ink)" : p.bg, color: isSel ? "#fff" : p.fg,
                  cursor: st < 3 ? "pointer" : "default",
                  fontFamily: "var(--font-mono)", fontWeight: 600, fontSize: 14,
                  display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center",
                  outline: isToday && !isSel ? "2px solid var(--teal-400)" : "none",
                  outlineOffset: 1, padding: 0, position: "relative",
                }}>
                  <span style={{ lineHeight: 1 }}>{dayNum}</span>
                  {p.dot && <span style={{ width: 5, height: 5, borderRadius: 999, background: isSel ? "#fff" : p.dot, marginTop: 3, opacity: isSel ? 0.7 : 1 }} />}
                  {hasNotes && <span style={{ position: "absolute", top: 3, right: 3, width: 5, height: 5, borderRadius: 999, background: "var(--teal-400)" }} />}
                </button>
              );
            })}
          </div>
          <div style={{ display: "flex", gap: 14, marginTop: 12, paddingTop: 12, borderTop: "1px solid var(--line)", fontSize: 11, color: "var(--fg-3)" }}>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}><span style={{ width: 8, height: 8, borderRadius: 999, background: "var(--worked)" }} />Trabajó</span>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}><span style={{ width: 8, height: 8, borderRadius: 999, background: "var(--not-worked)" }} />No trabajó</span>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}><span style={{ width: 8, height: 8, borderRadius: 999, background: "var(--no-record)" }} />Sin registro</span>
          </div>
        </Card>

        {/* Day detail sheet (if day selected) */}
        {selectedDay && (
          <DayDetail
            day={selectedDay}
            bus={selectedBus}
            status={days[selectedDay - 1]}
            notes={getDayNotes(selectedDay)}
            tarifa={tarifa}
            onSetStatus={(st) => setDayStatus(selectedDay, st)}
            onSetNotes={(n) => setDayNotes(selectedDay, n)}
            onClose={() => setSelectedDay(null)}
          />
        )}
      </div>

      {/* Tarifa modal */}
      {showTarifaModal && (
        <TarifaModal tarifa={tarifa} onClose={() => setShowTarifaModal(false)} onSave={(v) => { setTarifa(v); setShowTarifaModal(false); }} />
      )}

      <TabBar active={active} onChange={onTab} onMic={onMic} />
    </>
  );
}

// ─────────── Day Detail Card ───────────
function DayDetail({ day, bus, status, notes, tarifa, onSetStatus, onSetNotes, onClose }) {
  const [localNotes, setLocalNotes] = React.useState(notes.length ? notes : [{ desc: "", monto: 0 }]);
  const [editing, setEditing] = React.useState(false);

  React.useEffect(() => { setLocalNotes(notes.length ? notes : [{ desc: "", monto: 0 }]); setEditing(false); }, [day, bus]);

  const statusLabel = status === 0 ? "Trabajó" : status === 1 ? "No trabajó" : "Sin registro";
  const statusColor = status === 0 ? "var(--worked)" : status === 1 ? "var(--not-worked)" : "var(--fg-3)";
  const statusBg = status === 0 ? "var(--worked-bg)" : status === 1 ? "var(--not-worked-bg)" : "var(--no-record-bg)";

  const addNote = () => setLocalNotes(prev => [...prev, { desc: "", monto: 0 }]);
  const updateNote = (i, field, val) => {
    setLocalNotes(prev => prev.map((n, j) => j === i ? { ...n, [field]: field === "monto" ? Number(val) || 0 : val } : n));
  };
  const removeNote = (i) => setLocalNotes(prev => prev.filter((_, j) => j !== i));
  const save = () => {
    const cleaned = localNotes.filter(n => n.desc.trim());
    onSetNotes(cleaned);
  };

  return (
    <Card style={{ padding: 0, overflow: "hidden", marginBottom: 16 }}>
      {/* Header */}
      <div style={{ padding: "16px 16px 12px", display: "flex", alignItems: "center", justifyContent: "space-between", borderBottom: "1px solid var(--line)" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <span style={{ fontFamily: "var(--font-mono)", fontWeight: 800, fontSize: 24, color: "var(--ink)" }}>{day}</span>
          <div>
            <div style={{ fontSize: 13, fontWeight: 600, color: "var(--fg-2)" }}>Oct {day}, 2025</div>
            <span style={{ fontFamily: "var(--font-mono)", fontSize: 12, fontWeight: 600, color: "var(--teal-400)" }}>{bus}</span>
          </div>
        </div>
        <button onClick={onClose} style={{ width: 32, height: 32, borderRadius: 999, border: "1px solid var(--line)", background: "var(--surface)", cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center" }}>
          <Icon name="x" size={16} color="var(--fg-2)" />
        </button>
      </div>

      {/* Work status toggle */}
      <div style={{ padding: "12px 16px", borderBottom: "1px solid var(--line)" }}>
        <div style={{ fontSize: 11, fontWeight: 700, color: "var(--fg-3)", textTransform: "uppercase", letterSpacing: "0.04em", marginBottom: 8 }}>Estado</div>
        {!editing && status < 2 ? (
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <div style={{
              flex: 1, display: "flex", alignItems: "center", justifyContent: "center", gap: 8,
              padding: "10px 0", borderRadius: 12, background: statusBg, color: statusColor,
              fontWeight: 700, fontSize: 15, border: `2px solid ${statusColor}`,
            }}>
              <Icon name={status === 0 ? "check-circle-2" : "x-circle"} size={18} color={statusColor} stroke={2.4} />
              {statusLabel}
            </div>
            <button onClick={() => setEditing(true)} style={{
              width: 40, height: 40, borderRadius: 10, border: "1px solid var(--line)",
              background: "var(--surface)", cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center",
            }}>
              <Icon name="pencil" size={16} color="var(--fg-2)" />
            </button>
          </div>
        ) : (
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
            <button onClick={() => { onSetStatus(0); setEditing(false); }} style={{
              display: "flex", alignItems: "center", justifyContent: "center", gap: 8,
              padding: "12px 0", borderRadius: 12, cursor: "pointer", fontWeight: 700, fontSize: 15,
              fontFamily: "var(--font-sans)",
              background: status === 0 ? "var(--worked-bg)" : "var(--surface)",
              color: status === 0 ? "var(--worked-strong)" : "var(--fg-2)",
              border: status === 0 ? "2px solid var(--worked)" : "1px solid var(--line)",
            }}>
              <Icon name="check-circle-2" size={18} color={status === 0 ? "var(--worked-strong)" : "var(--fg-3)"} />
              Trabajó
            </button>
            <button onClick={() => { onSetStatus(1); setEditing(false); }} style={{
              display: "flex", alignItems: "center", justifyContent: "center", gap: 8,
              padding: "12px 0", borderRadius: 12, cursor: "pointer", fontWeight: 700, fontSize: 15,
              fontFamily: "var(--font-sans)",
              background: status === 1 ? "var(--not-worked-bg)" : "var(--surface)",
              color: status === 1 ? "var(--not-worked-strong)" : "var(--fg-2)",
              border: status === 1 ? "2px solid var(--not-worked)" : "1px solid var(--line)",
            }}>
              <Icon name="x-circle" size={18} color={status === 1 ? "var(--not-worked-strong)" : "var(--fg-3)"} />
              No trabajó
            </button>
          </div>
        )}
      </div>

      {/* Tarifa for this day */}
      <div style={{ padding: "10px 16px", borderBottom: "1px solid var(--line)", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <div>
          <div style={{ fontSize: 11, fontWeight: 700, color: "var(--fg-3)", textTransform: "uppercase", letterSpacing: "0.04em" }}>Tarifa del día</div>
          <Amount value={tarifa} size="md" />
        </div>
        {status === 0 && <span style={{ fontSize: 12, color: "var(--worked-strong)", fontWeight: 600 }}>= S/ {tarifa} ingreso</span>}
      </div>

      {/* Notes / expenses */}
      <div style={{ padding: "12px 16px" }}>
        <div style={{ fontSize: 11, fontWeight: 700, color: "var(--fg-3)", textTransform: "uppercase", letterSpacing: "0.04em", marginBottom: 10 }}>
          Notas y gastos
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {localNotes.map((n, i) => (
            <div key={i} style={{ display: "flex", gap: 8, alignItems: "flex-start" }}>
              <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 6 }}>
                <input
                  value={n.desc} placeholder="Descripción / nota"
                  onChange={e => updateNote(i, "desc", e.target.value)}
                  style={{
                    width: "100%", padding: "10px 12px", borderRadius: 10,
                    border: "1px solid var(--line-2)", background: "var(--surface)",
                    fontSize: 14, fontFamily: "var(--font-sans)", color: "var(--fg-1)",
                  }}
                />
                <div style={{ position: "relative" }}>
                  <span style={{ position: "absolute", left: 12, top: "50%", transform: "translateY(-50%)", fontFamily: "var(--font-mono)", fontWeight: 500, color: "var(--fg-3)", fontSize: 13, pointerEvents: "none" }}>S/</span>
                  <input
                    type="number" value={n.monto || ""} placeholder="0"
                    onChange={e => updateNote(i, "monto", e.target.value)}
                    style={{
                      width: "100%", padding: "10px 12px 10px 36px", borderRadius: 10,
                      border: "1px solid var(--line-2)", background: "var(--surface)",
                      fontSize: 14, fontFamily: "var(--font-mono)", fontWeight: 500, color: "var(--fg-1)",
                    }}
                  />
                </div>
              </div>
              {localNotes.length > 1 && (
                <button onClick={() => removeNote(i)} style={{ width: 32, height: 32, borderRadius: 8, border: "1px solid var(--line)", background: "var(--surface)", cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center", marginTop: 6 }}>
                  <Icon name="trash-2" size={14} color="var(--not-worked)" />
                </button>
              )}
            </div>
          ))}
        </div>
        <button onClick={addNote} style={{
          display: "flex", alignItems: "center", gap: 6, marginTop: 10,
          padding: "10px 14px", borderRadius: 10, border: "1px dashed var(--line-2)",
          background: "transparent", cursor: "pointer", width: "100%", justifyContent: "center",
          fontSize: 13, fontWeight: 600, color: "var(--fg-2)", fontFamily: "var(--font-sans)",
        }}>
          <Icon name="plus" size={16} color="var(--fg-2)" /> Agregar nota
        </button>

        {/* Hint */}
        <div style={{ fontSize: 11, color: "var(--fg-3)", marginTop: 8 }}>
          Notas sin monto o con monto 0 son solo notas.
        </div>

        {/* Save */}
        <Button full variant="primary" icon="check" onClick={save} style={{ marginTop: 14 }}>
          Guardar
        </Button>
      </div>
    </Card>
  );
}

// ─────────── Tarifa Modal ───────────
function TarifaModal({ tarifa, onClose, onSave }) {
  const [val, setVal] = React.useState(tarifa);
  const [scope, setScope] = React.useState(null); // null, "month", "day", "from-today"

  const scopes = [
    { id: "month", label: "Cambiar para este mes", desc: "Todos los días de octubre usarán esta tarifa" },
    { id: "day", label: "Cambiar para este día", desc: "Solo aplica al día seleccionado" },
    { id: "from-today", label: "Cambiar a partir de hoy", desc: "Días anteriores mantienen la tarifa actual" },
  ];

  return (
    <div style={{ position: "absolute", inset: 0, zIndex: 50, display: "flex", flexDirection: "column", justifyContent: "flex-end" }}>
      {/* Scrim */}
      <div onClick={onClose} style={{ position: "absolute", inset: 0, background: "rgba(15,26,29,0.50)" }} />
      {/* Sheet */}
      <div style={{ position: "relative", background: "var(--surface)", borderRadius: "24px 24px 0 0", padding: "24px 20px 36px", boxShadow: "var(--shadow-3)" }}>
        <div style={{ width: 36, height: 4, borderRadius: 2, background: "var(--line-2)", margin: "0 auto 20px" }} />
        <h3 style={{ margin: "0 0 6px", fontSize: 20, fontWeight: 700 }}>Cambiar tarifa</h3>
        <p style={{ margin: "0 0 20px", fontSize: 13, color: "var(--fg-2)" }}>Tarifa actual: <strong style={{ fontFamily: "var(--font-mono)" }}>S/ {tarifa}</strong></p>

        {/* New tarifa input */}
        <div style={{ marginBottom: 20 }}>
          <label style={{ fontSize: 12, fontWeight: 600, color: "var(--fg-2)", display: "block", marginBottom: 6 }}>Nueva tarifa</label>
          <div style={{ position: "relative" }}>
            <span style={{ position: "absolute", left: 14, top: "50%", transform: "translateY(-50%)", fontFamily: "var(--font-mono)", fontWeight: 500, color: "var(--fg-3)", pointerEvents: "none" }}>S/</span>
            <input type="number" value={val} onChange={e => setVal(Number(e.target.value) || 0)} style={{
              width: "100%", padding: "14px 14px 14px 40px", borderRadius: 12,
              border: "2px solid var(--teal-400)", background: "var(--surface)",
              fontSize: 24, fontFamily: "var(--font-mono)", fontWeight: 600, color: "var(--ink)",
            }} />
          </div>
        </div>

        {/* Scope selector */}
        <div style={{ fontSize: 12, fontWeight: 700, color: "var(--fg-3)", textTransform: "uppercase", letterSpacing: "0.04em", marginBottom: 10 }}>¿Cómo aplicar?</div>
        <div style={{ display: "flex", flexDirection: "column", gap: 8, marginBottom: 20 }}>
          {scopes.map(s => (
            <button key={s.id} onClick={() => setScope(s.id)} style={{
              display: "flex", alignItems: "center", gap: 12, padding: "14px 16px",
              borderRadius: 14, border: scope === s.id ? "2px solid var(--teal-400)" : "1px solid var(--line)",
              background: scope === s.id ? "var(--teal-50)" : "var(--surface)",
              cursor: "pointer", textAlign: "left",
            }}>
              <span style={{
                width: 22, height: 22, borderRadius: 999,
                border: scope === s.id ? "6px solid var(--teal-400)" : "2px solid var(--line-2)",
                flex: "none",
              }} />
              <div>
                <div style={{ fontWeight: 600, fontSize: 14, color: "var(--ink)", fontFamily: "var(--font-sans)" }}>{s.label}</div>
                <div style={{ fontSize: 12, color: "var(--fg-3)", marginTop: 2 }}>{s.desc}</div>
              </div>
            </button>
          ))}
        </div>

        <div style={{ display: "flex", gap: 10 }}>
          <Button variant="secondary" full onClick={onClose}>Cancelar</Button>
          <Button variant="primary" full icon="check" disabled={!scope} onClick={() => onSave(val)}>Guardar</Button>
        </div>
      </div>
    </div>
  );
}

Object.assign(window, { CalendarScreen, DayDetail, TarifaModal });
