import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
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
      },
      fontFamily: {
        sans: ['"Manrope"', "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono"', "ui-monospace", "Menlo", "monospace"],
      },
      borderRadius: {
        sm: "4px",
        md: "12px",
        lg: "20px",
        pill: "999px",
      },
      boxShadow: {
        1: "var(--shadow-1)",
        2: "var(--shadow-2)",
        3: "var(--shadow-3)",
        mic: "var(--shadow-mic)",
      },
      spacing: {
        mic: "96px",
        tap: "48px",
        "tab-bar": "72px",
      },
      transitionTimingFunction: {
        "out-soft": "cubic-bezier(0.2, 0.8, 0.2, 1)",
      },
    },
  },
  plugins: [],
} satisfies Config;
