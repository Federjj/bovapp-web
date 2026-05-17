// components.jsx — shared bovApp building blocks (Android)

// ─────────── Icon (Lucide via global `lucide` object) ───────────
function Icon({ name, size = 22, color = "currentColor", stroke = 2, style }) {
  const ref = React.useRef(null);
  React.useEffect(() => {
    if (ref.current && window.lucide) {
      ref.current.innerHTML = "";
      const el = document.createElement("i");
      el.setAttribute("data-lucide", name);
      ref.current.appendChild(el);
      window.lucide.createIcons({ attrs: { width: size, height: size, "stroke-width": stroke, stroke: color } });
    }
  }, [name, size, color, stroke]);
  return <span ref={ref} style={{ display: "inline-flex", width: size, height: size, color, ...style }} />;
}

// ─────────── BusChip ───────────
function BusChip({ alias, active = false, onClick }) {
  return (
    <button onClick={onClick} style={{
      display: "inline-flex", alignItems: "center", gap: 8,
      padding: "8px 14px 8px 8px", borderRadius: 999,
      background: active ? "var(--ink)" : "var(--surface)",
      color: active ? "#fff" : "var(--fg-1)",
      border: `1px solid ${active ? "var(--ink)" : "var(--line)"}`,
      fontFamily: "var(--font-mono)", fontWeight: 600, fontSize: 14,
      cursor: "pointer", flex: "none",
    }}>
      <span style={{
        width: 24, height: 24, borderRadius: 999,
        background: active ? "var(--amber-400)" : "var(--amber-100)",
        color: active ? "#fff" : "var(--amber-600)",
        display: "flex", alignItems: "center", justifyContent: "center",
      }}>
        <Icon name="bus" size={14} stroke={2} />
      </span>
      {alias}
    </button>
  );
}

// ─────────── StatusPill ───────────
function StatusPill({ kind = "worked", label, size = "md" }) {
  const map = {
    worked: { bg: "var(--worked-bg)", color: "var(--worked-strong)", dot: "var(--worked)", label: label || "Trabajó" },
    "not-worked": { bg: "var(--not-worked-bg)", color: "var(--not-worked-strong)", dot: "var(--not-worked)", label: label || "No trabajó" },
    "no-record": { bg: "var(--no-record-bg)", color: "var(--fg-2)", dot: "var(--no-record)", label: label || "Sin registro" },
  };
  const s = map[kind];
  const sm = size === "sm";
  return (
    <span style={{
      display: "inline-flex", alignItems: "center", gap: 6,
      padding: sm ? "2px 8px 2px 6px" : "4px 10px 4px 8px",
      borderRadius: 999, fontSize: sm ? 11 : 12, fontWeight: 600,
      background: s.bg, color: s.color,
    }}>
      <span style={{ width: sm ? 5 : 6, height: sm ? 5 : 6, borderRadius: 999, background: s.dot }} />
      {s.label}
    </span>
  );
}

// ─────────── Button ───────────
function Button({ children, variant = "primary", size = "md", icon, onClick, style, disabled, full }) {
  const base = {
    display: "inline-flex", alignItems: "center", justifyContent: "center", gap: 8,
    fontFamily: "var(--font-sans)", fontWeight: 600, fontSize: size === "lg" ? 18 : 16,
    borderRadius: 12, border: "none", cursor: disabled ? "not-allowed" : "pointer",
    minHeight: size === "lg" ? 56 : 48,
    padding: size === "lg" ? "0 24px" : "0 20px",
    width: full ? "100%" : undefined,
    opacity: disabled ? 0.4 : 1,
    transition: "background var(--dur-1) var(--ease-out)",
  };
  const variants = {
    primary: { background: "var(--amber-400)", color: "#fff" },
    secondary: { background: "var(--surface)", color: "var(--fg-1)", border: "1px solid var(--line-2)" },
    ghost: { background: "transparent", color: "var(--fg-1)" },
    ink: { background: "var(--ink)", color: "#fff" },
  };
  return (
    <button onClick={disabled ? undefined : onClick} style={{ ...base, ...variants[variant], ...style }}>
      {icon && <Icon name={icon} size={20} />}
      {children}
    </button>
  );
}

// ─────────── TabBar (bottom nav) ───────────
function TabBar({ active, onChange, onMic }) {
  const tabs = [
    { id: "home", label: "Inicio", icon: "home" },
    { id: "calendar", label: "Calendario", icon: "calendar-days" },
    { id: "mic", label: "Hablar", icon: "mic", cta: true },
    { id: "summary", label: "Resumen", icon: "bar-chart-3" },
  ];
  return (
    <div style={{
      position: "absolute", left: 0, right: 0, bottom: 0,
      padding: "8px 12px 14px",
      pointerEvents: "none",
    }}>
      <div style={{
        background: "var(--glass-bg)",
        backdropFilter: "var(--glass-blur)",
        WebkitBackdropFilter: "var(--glass-blur)",
        borderRadius: 28,
        boxShadow: "var(--shadow-2)", padding: "8px",
        display: "grid", gridTemplateColumns: "repeat(4, 1fr)",
        alignItems: "center", pointerEvents: "auto",
        border: "1px solid rgba(255,255,255,0.6)",
      }}>
        {tabs.map(t => {
          if (t.cta) {
            return (
              <button key={t.id} onClick={onMic} style={{
                display: "flex", flexDirection: "column", alignItems: "center", gap: 6,
                background: "transparent", border: "none", cursor: "pointer",
                transform: "translateY(-20px)", padding: 0,
              }}>
                <div style={{
                  width: 64, height: 64, borderRadius: 999,
                  background: "var(--amber-400)", color: "#fff",
                  display: "flex", alignItems: "center", justifyContent: "center",
                  boxShadow: "var(--shadow-mic)",
                }}>
                  <Icon name="mic" size={30} stroke={2.2} color="#fff" />
                </div>
                <span style={{ fontSize: 11, fontWeight: 700, color: "var(--ink)" }}>{t.label}</span>
              </button>
            );
          }
          const isActive = active === t.id;
          return (
            <button key={t.id} onClick={() => onChange(t.id)} style={{
              display: "flex", flexDirection: "column", alignItems: "center", gap: 4,
              background: "transparent", border: "none", cursor: "pointer",
              padding: "6px 0",
              color: isActive ? "var(--ink)" : "var(--fg-3)",
            }}>
              <Icon name={t.icon} size={22} stroke={isActive ? 2.4 : 2} color={isActive ? "var(--ink)" : "var(--fg-3)"} />
              <span style={{ fontSize: 11, fontWeight: 600 }}>{t.label}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

// ─────────── ScreenHeader ───────────
function ScreenHeader({ title, eyebrow, action, onBack }) {
  return (
    <div style={{ padding: "8px 20px 16px", flex: "none" }}>
      {onBack && (
        <button onClick={onBack} style={{
          width: 40, height: 40, borderRadius: 999, border: "none",
          background: "transparent", display: "flex", alignItems: "center",
          justifyContent: "center", marginLeft: -8, marginBottom: 6, cursor: "pointer",
        }}>
          <Icon name="chevron-left" size={24} color="var(--ink)" />
        </button>
      )}
      <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between", gap: 12 }}>
        <div>
          {eyebrow && <div style={{
            fontSize: 12, fontWeight: 600, color: "var(--fg-3)",
            textTransform: "uppercase", letterSpacing: "0.06em", marginBottom: 4,
          }}>{eyebrow}</div>}
          <h1 style={{ margin: 0, fontSize: 28, fontWeight: 700, color: "var(--ink)", letterSpacing: "-0.015em" }}>{title}</h1>
        </div>
        {action}
      </div>
    </div>
  );
}

// ─────────── Card ───────────
function Card({ children, style, onClick }) {
  return (
    <div onClick={onClick} style={{
      background: "var(--surface)", borderRadius: 16,
      border: "1px solid var(--line)", padding: 16,
      boxShadow: "var(--shadow-1)",
      cursor: onClick ? "pointer" : undefined,
      ...style,
    }}>{children}</div>
  );
}

// ─────────── Amount ───────────
function Amount({ value, size = "md", color = "var(--ink)", prefix = "S/" }) {
  const fontSize = { sm: 14, md: 16, lg: 22, xl: 38, hero: 56 }[size];
  const lh = size === "xl" || size === "hero" ? 1.05 : 1.2;
  const formatted = typeof value === "number" ? value.toLocaleString("en-US") : value;
  return (
    <span style={{
      fontFamily: "var(--font-mono)", fontVariantNumeric: "tabular-nums",
      fontWeight: 600, fontSize, lineHeight: lh, letterSpacing: "-0.02em",
      color, whiteSpace: "nowrap",
    }}>
      {prefix && <span style={{ color: "var(--fg-3)", fontWeight: 500, marginRight: 4 }}>{prefix}</span>}
      {formatted}
    </span>
  );
}

Object.assign(window, {
  Icon, BusChip, StatusPill, Button, TabBar, ScreenHeader, Card, Amount,
});
