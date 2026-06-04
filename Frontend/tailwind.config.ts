import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  // class-based dark mode — togglearemos `.dark` en <html> desde useTheme.
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        brand: {
          DEFAULT: "var(--teal-400)",
          50: "var(--teal-50)",
          100: "var(--teal-100)",
          200: "var(--teal-200)",
          300: "var(--teal-300)",
          400: "var(--teal-400)",
          500: "var(--teal-500)",
          600: "var(--teal-600)",
          700: "var(--teal-700)",
          // Hi: variante con luminosidad mayor para hover en modo claro
          hi: "var(--teal-hi)",
        },
        ink: {
          DEFAULT: "var(--ink)",
          2: "var(--ink-2)",
          3: "var(--ink-3)",
        },
        fg: {
          1: "var(--fg-1)",
          2: "var(--fg-2)",
          3: "var(--fg-3)",
          4: "var(--fg-4)",
        },
        surface: {
          DEFAULT: "var(--surface)",
          2: "var(--surface-2)",
        },
        bg: {
          DEFAULT: "var(--bg)",
          deep: "var(--bg-deep)",
        },
        line: {
          DEFAULT: "var(--line)",
          2: "var(--line-2)",
        },
        worked: {
          DEFAULT: "var(--worked)",
          bg: "var(--worked-bg)",
          strong: "var(--worked-strong)",
        },
        "not-worked": {
          DEFAULT: "var(--not-worked)",
          bg: "var(--not-worked-bg)",
          strong: "var(--not-worked-strong)",
        },
        "no-record": {
          DEFAULT: "var(--no-record)",
          bg: "var(--no-record-bg)",
        },
        warn: {
          DEFAULT: "var(--warn)",
          bg: "var(--warn-bg)",
        },
        info: {
          DEFAULT: "var(--info)",
          bg: "var(--info-bg)",
        },
        glass: {
          DEFAULT: "var(--glass-bg)",
          strong: "var(--glass-bg-strong)",
          thin: "var(--glass-bg-thin)",
          tinted: "var(--glass-bg-tinted)",
        },
      },
      fontFamily: {
        // Inter — estilo Apple/SF Pro free. SF stack como fallback para
        // que en Mac/Safari se vea idéntico aún si Inter no carga.
        sans: [
          '"Inter"',
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          "BlinkMacSystemFont",
          '"Segoe UI"',
          "sans-serif",
        ],
        mono: ['"JetBrains Mono"', "ui-monospace", "Menlo", "monospace"],
      },
      fontSize: {
        // Escala "respiraría": hi-density UI necesita 13-14px, pero el
        // user quiere algo más generoso (similar Apple). Manteniendo 1rem
        // = 15.5px (set en index.css), las escalas funcionan naturalmente.
      },
      letterSpacing: {
        tightest: "-0.02em",
        tighter: "-0.015em",
        tight: "-0.011em",
      },
      borderRadius: {
        sm: "6px",
        md: "12px",
        lg: "20px",
        xl: "28px",
        pill: "999px",
      },
      boxShadow: {
        1: "var(--shadow-1)",
        2: "var(--shadow-2)",
        3: "var(--shadow-3)",
        mic: "var(--shadow-mic)",
        // Glows ambient — para realzar elementos brand
        "glow-brand": "var(--shadow-glow-brand)",
        "glow-soft": "var(--shadow-glow-soft)",
        // Focus ring accesible
        "ring-focus": "var(--ring-focus)",
      },
      backgroundImage: {
        // Gradient meshes para fondos ambient
        "mesh-1": "var(--gradient-mesh-1)",
        "mesh-sia": "var(--gradient-mesh-sia)",
      },
      spacing: {
        mic: "96px",
        tap: "48px",
        "tab-bar": "72px",
        // Sidebar widths
        "sidebar-collapsed": "64px",
        "sidebar-expanded": "240px",
      },
      transitionTimingFunction: {
        "out-soft": "cubic-bezier(0.2, 0.8, 0.2, 1)",
        // Springy elegante para layout cambios
        "out-spring": "cubic-bezier(0.34, 1.56, 0.64, 1)",
      },
      transitionDuration: {
        "120": "120ms",
        "280": "280ms",
        "420": "420ms",
      },
    },
  },
  plugins: [],
} satisfies Config;
