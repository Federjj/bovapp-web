/** Theme provider (Fase 13.1 + warmth en Fase 13.5 polish).
 *
 * Maneja DOS dimensiones de tema, persistidas independientemente:
 *
 *  1. **Mode**: `light` | `dark` | `system` (default = system)
 *  2. **Warmth**: `off` | `low` | `medium` | `high` (default = off)
 *     Tipo "True Tone" del iPhone — aplica un CSS filter sepia + hue-rotate
 *     al <html> para darle tono cálido al render entero. Útil cuando el blanco
 *     azulado de la pantalla "cansa". Componible con light/dark.
 *
 * Persistencia en localStorage. Para evitar flash, ambas se aplican
 * inline en index.html antes de que React monte.
 */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

export type ThemePreference = "light" | "dark" | "system";
export type ResolvedTheme = "light" | "dark";
export type Warmth = "off" | "low" | "medium" | "high";

const STORAGE_KEY = "bov_theme";
const WARMTH_STORAGE_KEY = "bov_warmth";
const TRANSITION_CLASS = "theme-transitioning";

const WARMTH_LEVELS: Warmth[] = ["off", "low", "medium", "high"];

interface ThemeContextValue {
  /** Preferencia del usuario (puede ser "system"). */
  theme: ThemePreference;
  /** Tema efectivo aplicado al DOM ("light" | "dark"). */
  resolvedTheme: ResolvedTheme;
  /** Cambia la preferencia. */
  setTheme: (t: ThemePreference) => void;
  /** Atajo: togglea claro ↔ oscuro (si era "system" salta a opuesto). */
  toggleTheme: () => void;

  /** Nivel de tono cálido aplicado. */
  warmth: Warmth;
  /** Setea un nivel específico. */
  setWarmth: (w: Warmth) => void;
  /** Cicla off → low → medium → high → off. Práctico para un solo botón. */
  cycleWarmth: () => void;
}

const ThemeContext = createContext<ThemeContextValue | null>(null);

function readStoredTheme(): ThemePreference {
  if (typeof window === "undefined") return "system";
  const v = localStorage.getItem(STORAGE_KEY);
  if (v === "light" || v === "dark" || v === "system") return v;
  return "system";
}

function readStoredWarmth(): Warmth {
  if (typeof window === "undefined") return "off";
  const v = localStorage.getItem(WARMTH_STORAGE_KEY);
  if (v === "low" || v === "medium" || v === "high" || v === "off") return v;
  return "off";
}

function systemPrefersDark(): boolean {
  if (typeof window === "undefined") return false;
  return window.matchMedia("(prefers-color-scheme: dark)").matches;
}

function resolve(theme: ThemePreference): ResolvedTheme {
  if (theme === "system") return systemPrefersDark() ? "dark" : "light";
  return theme;
}

function applyThemeToDocument(resolved: ResolvedTheme): void {
  const root = document.documentElement;
  // Marcar transición suave temporalmente
  root.classList.add(TRANSITION_CLASS);
  if (resolved === "dark") root.classList.add("dark");
  else root.classList.remove("dark");
  // Quitar la marca después de que termine la transición
  window.setTimeout(() => root.classList.remove(TRANSITION_CLASS), 320);
}

function applyWarmthToDocument(warmth: Warmth): void {
  const root = document.documentElement;
  // Limpiar cualquier nivel previo
  root.classList.remove("warmth-low", "warmth-medium", "warmth-high");
  if (warmth !== "off") {
    root.classList.add(`warmth-${warmth}`);
  }
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<ThemePreference>(() => readStoredTheme());
  const [resolvedTheme, setResolvedTheme] = useState<ResolvedTheme>(() =>
    resolve(theme),
  );
  const [warmth, setWarmthState] = useState<Warmth>(() => readStoredWarmth());

  // Re-resolve cuando cambia la preferencia o la del sistema
  useEffect(() => {
    const next = resolve(theme);
    setResolvedTheme(next);
    applyThemeToDocument(next);
    if (theme === "system") {
      localStorage.removeItem(STORAGE_KEY);
    } else {
      localStorage.setItem(STORAGE_KEY, theme);
    }
  }, [theme]);

  // Aplicar warmth al DOM + persistir
  useEffect(() => {
    applyWarmthToDocument(warmth);
    if (warmth === "off") {
      localStorage.removeItem(WARMTH_STORAGE_KEY);
    } else {
      localStorage.setItem(WARMTH_STORAGE_KEY, warmth);
    }
  }, [warmth]);

  // Escuchar cambios en la preferencia del sistema (solo aplica si theme="system")
  useEffect(() => {
    if (theme !== "system") return;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const handler = (e: MediaQueryListEvent) => {
      const next: ResolvedTheme = e.matches ? "dark" : "light";
      setResolvedTheme(next);
      applyThemeToDocument(next);
    };
    mq.addEventListener("change", handler);
    return () => mq.removeEventListener("change", handler);
  }, [theme]);

  const setTheme = useCallback((t: ThemePreference) => setThemeState(t), []);
  const toggleTheme = useCallback(() => {
    setThemeState((prev) => {
      const current = resolve(prev);
      return current === "dark" ? "light" : "dark";
    });
  }, []);

  const setWarmth = useCallback((w: Warmth) => setWarmthState(w), []);
  const cycleWarmth = useCallback(() => {
    setWarmthState((prev) => {
      const idx = WARMTH_LEVELS.indexOf(prev);
      return WARMTH_LEVELS[(idx + 1) % WARMTH_LEVELS.length];
    });
  }, []);

  const value = useMemo<ThemeContextValue>(
    () => ({
      theme,
      resolvedTheme,
      setTheme,
      toggleTheme,
      warmth,
      setWarmth,
      cycleWarmth,
    }),
    [theme, resolvedTheme, setTheme, toggleTheme, warmth, setWarmth, cycleWarmth],
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) {
    throw new Error(
      "useTheme debe usarse dentro de <ThemeProvider>. Envuelve tu app en App.tsx.",
    );
  }
  return ctx;
}
