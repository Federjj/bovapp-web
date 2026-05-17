// components.jsx — bovApp web primitives.

function WebIcon({ name, size = 18, color = "currentColor", stroke = 2 }) {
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
  return <span ref={ref} style={{ display: "inline-flex", width: size, height: size, color }} />;
}

function Sidebar({ active, onChange }) {
  const items = [
    { id: "dashboard", label: "Resumen", icon: "bar-chart-3" },
    { id: "calendar", label: "Calendario", icon: "calendar-days" },
    { id: "chat", label: "Asistente", icon: "sparkles" },
    { id: "documents", label: "Documentos", icon: "file-text" },
    { id: "buses", label: "Buses", icon: "bus" },
  ];
  return (
    <aside style={{
      width: 240, background: "var(--bg-deep)", borderRight: "1px solid var(--line)",
      display: "flex", flexDirection: "column", padding: "20px 12px", flex: "none",
    }}>
      <div style={{ padding: "0 8px 24px", display: "flex", alignItems: "center", gap: 10 }}>
        <img src="../../assets/logo-mark.svg" width="32" height="32" alt="" />
        <span style={{ fontSize: 20, fontWeight: 800, letterSpacing: "-0.02em", color: "var(--ink)" }}>
          bov<span style={{ color: "var(--amber-400)" }}>App</span>
        </span>
      </div>
      <nav style={{ display: "flex", flexDirection: "column", gap: 2 }}>
        {items.map(it => {
          const on = active === it.id;
          return (
            <button key={it.id} onClick={() => onChange(it.id)} style={{
              display: "flex", alignItems: "center", gap: 10, padding: "10px 12px",
              borderRadius: 10, border: "none", background: on ? "var(--surface)" : "transparent",
              color: on ? "var(--ink)" : "var(--fg-2)", cursor: "pointer", textAlign: "left",
              fontFamily: "var(--font-sans)", fontWeight: 600, fontSize: 14,
              boxShadow: on ? "var(--shadow-1)" : "none",
            }}>
              <WebIcon name={it.icon} size={18} color={on ? "var(--amber-500)" : "var(--fg-3)"} stroke={on ? 2.2 : 2} />
              {it.label}
            </button>
          );
        })}
      </nav>
      <div style={{ marginTop: "auto", padding: "12px", background: "var(--surface)", borderRadius: 12, border: "1px solid var(--line)" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <div style={{ width: 32, height: 32, borderRadius: 999, background: "var(--teal-200)", color: "var(--teal-700)", display: "flex", alignItems: "center", justifyContent: "center", fontWeight: 700, fontSize: 14 }}>E</div>
          <div style={{ minWidth: 0 }}>
            <div style={{ fontSize: 13, fontWeight: 700 }}>Ramiro</div>
            <div style={{ fontSize: 11, color: "var(--fg-3)" }}>3 buses · Trujillo</div>
          </div>
        </div>
      </div>
    </aside>
  );
}

function TopBar({ title, eyebrow, action }) {
  return (
    <div style={{
      display: "flex", alignItems: "flex-end", justifyContent: "space-between",
      padding: "20px 32px", borderBottom: "1px solid var(--line)", background: "var(--bg)",
    }}>
      <div>
        {eyebrow && <div style={{ fontSize: 12, fontWeight: 600, color: "var(--fg-3)", textTransform: "uppercase", letterSpacing: "0.06em", marginBottom: 4 }}>{eyebrow}</div>}
        <h1 style={{ margin: 0, fontSize: 28, fontWeight: 700, letterSpacing: "-0.015em" }}>{title}</h1>
      </div>
      {action}
    </div>
  );
}

function WebCard({ children, style, padding = 20 }) {
  return (
    <div style={{
      background: "var(--surface)", borderRadius: 16, border: "1px solid var(--line)",
      padding, boxShadow: "var(--shadow-1)", ...style,
    }}>{children}</div>
  );
}

function WebButton({ children, variant = "primary", icon, onClick, style }) {
  const variants = {
    primary: { background: "var(--amber-400)", color: "#fff" },
    secondary: { background: "var(--surface)", color: "var(--fg-1)", border: "1px solid var(--line-2)" },
    ink: { background: "var(--ink)", color: "#fff" },
  };
  return (
    <button onClick={onClick} style={{
      display: "inline-flex", alignItems: "center", gap: 8, padding: "0 16px", height: 40,
      borderRadius: 10, border: "none", cursor: "pointer", fontWeight: 600, fontSize: 14,
      fontFamily: "var(--font-sans)",
      ...variants[variant], ...style,
    }}>
      {icon && <WebIcon name={icon} size={16} />}
      {children}
    </button>
  );
}

function WebAmount({ value, size = "md", color = "var(--ink)", prefix = "S/" }) {
  const fontSize = { sm: 14, md: 18, lg: 24, xl: 38, hero: 48 }[size];
  const formatted = typeof value === "number" ? value.toLocaleString("en-US") : value;
  return (
    <span style={{
      fontFamily: "var(--font-mono)", fontVariantNumeric: "tabular-nums",
      fontWeight: 600, fontSize, lineHeight: 1.1, letterSpacing: "-0.02em", color,
    }}>
      <span style={{ color: "var(--fg-3)", fontWeight: 500, marginRight: 4 }}>{prefix}</span>{formatted}
    </span>
  );
}

Object.assign(window, { WebIcon, Sidebar, TopBar, WebCard, WebButton, WebAmount });
