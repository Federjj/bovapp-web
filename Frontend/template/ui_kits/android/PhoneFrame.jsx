// PhoneFrame.jsx — minimal Android-style bezel for bovApp screens.
// 412x892 viewport. Status bar + nav bar (gesture). bg is themable.

function StatusBar({ dark = false, time = "9:30" }) {
  const c = dark ? "#fff" : "var(--ink)";
  return (
    <div style={{
      height: 36, display: "flex", alignItems: "center",
      justifyContent: "space-between", padding: "0 20px",
      fontFamily: "var(--font-sans)", fontSize: 13, fontWeight: 600,
      color: c, flex: "none",
    }}>
      <span>{time}</span>
      <div style={{ display: "flex", gap: 6, alignItems: "center", opacity: 0.9 }}>
        <svg width="14" height="14" viewBox="0 0 16 16"><path d="M2 6.5l1.5-1.5a8 8 0 0 1 11 0L16 6.5l-8 8z" fill={c}/></svg>
        <svg width="14" height="14" viewBox="0 0 16 16"><path d="M1 12h2v2H1zm4-3h2v5H5zm4-3h2v8H9zm4-3h2v11h-2z" fill={c}/></svg>
        <svg width="20" height="14" viewBox="0 0 22 14">
          <rect x="0.5" y="2" width="18" height="10" rx="2" fill="none" stroke={c} strokeWidth="1"/>
          <rect x="2" y="3.5" width="14" height="7" rx="1" fill={c}/>
          <rect x="19" y="5" width="2" height="4" rx="0.5" fill={c}/>
        </svg>
      </div>
    </div>
  );
}

function GestureBar({ dark = false }) {
  const c = dark ? "#fff" : "var(--ink)";
  return (
    <div style={{
      height: 24, display: "flex", alignItems: "center", justifyContent: "center",
      flex: "none",
    }}>
      <div style={{ width: 124, height: 4, borderRadius: 2, background: c, opacity: 0.55 }} />
    </div>
  );
}

function PhoneFrame({ children, dark = false, bg, label }) {
  const surface = bg || (dark ? "var(--ink)" : "var(--bg)");
  return (
    <div data-screen-label={label} style={{
      width: 412, height: 892, borderRadius: 44, overflow: "hidden",
      background: surface,
      border: "10px solid #1A1815",
      boxShadow: "0 30px 80px rgba(26,24,21,0.25), 0 8px 16px rgba(26,24,21,0.10)",
      display: "flex", flexDirection: "column", boxSizing: "border-box",
      position: "relative",
    }}>
      <StatusBar dark={dark} />
      <div style={{ flex: 1, overflow: "hidden", display: "flex", flexDirection: "column", position: "relative" }}>
        {children}
      </div>
      <GestureBar dark={dark} />
    </div>
  );
}

Object.assign(window, { PhoneFrame, StatusBar, GestureBar });
