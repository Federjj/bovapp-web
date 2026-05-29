/**
 * Auth provider + hook. Maneja:
 * - El user actual (cargado al mount via /api/auth/me)
 * - El CSRF token (recibido en login/refresh, sincronizado al authState singleton
 *   para que `api.ts` lo agregue a las mutations)
 * - Login / logout / refresh
 * - Listener de 401: cuando un request del api.ts devuelve 401, se hace logout
 *   local y se setea `user = null` para que ProtectedRoute redirija a /login.
 */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { api } from "@/lib/api";
import { setCsrfToken, setOnUnauthorized } from "@/lib/authState";
import type { AuthUser, LoginRequest, LoginResponse } from "@/lib/types";

// Dedup del /auth/refresh inicial: React StrictMode invoca el effect de mount DOS
// veces en dev, lo que disparaba dos /refresh concurrentes que rotaban el CSRF y
// dejaban cookie/singleton desincronizados. Compartimos UNA sola promesa por carga.
let _initialRefresh: Promise<LoginResponse> | null = null;
function initialRefreshOnce(): Promise<LoginResponse> {
  if (!_initialRefresh) _initialRefresh = api.authRefresh();
  return _initialRefresh;
}

interface AuthContextValue {
  user: AuthUser | null;
  /** True mientras se está validando la sesión inicial al cargar la app. */
  isLoading: boolean;
  /** True mientras se está procesando un login submit. */
  isAuthenticating: boolean;
  /** Último error legible para mostrar en login. */
  lastError: string | null;
  login: (payload: LoginRequest) => Promise<boolean>;
  logout: () => Promise<void>;
  clearError: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isAuthenticating, setIsAuthenticating] = useState(false);
  const [lastError, setLastError] = useState<string | null>(null);

  // Para evitar que un 401 dispare múltiples redirects/cleanups encadenados
  const cleanupRunningRef = useRef(false);

  const clearLocalSession = useCallback(() => {
    if (cleanupRunningRef.current) return;
    cleanupRunningRef.current = true;
    setCsrfToken(null);
    setUser(null);
    // Reset del flag con un microtask para permitir el próximo cleanup si vuelve a fallar
    queueMicrotask(() => {
      cleanupRunningRef.current = false;
    });
  }, []);

  // Registrar el callback global de 401. Cuando api.ts detecta 401, llama esto.
  useEffect(() => {
    setOnUnauthorized(() => {
      clearLocalSession();
    });
    return () => setOnUnauthorized(null);
  }, [clearLocalSession]);

  // Al mount: intentar restaurar la sesión llamando /auth/me + /auth/refresh
  // para regenerar el CSRF (que vive solo en memoria, se pierde al recargar).
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        // /auth/refresh nos devuelve un nuevo csrf_token + user. Si no hay
        // refresh cookie válida tira 401 y entramos al catch. Dedup vía
        // initialRefreshOnce() para que StrictMode no dispare dos refresh.
        const res = await initialRefreshOnce();
        if (cancelled) return;
        setCsrfToken(res.csrf_token);
        setUser(res.user);
      } catch {
        if (!cancelled) {
          setUser(null);
          setCsrfToken(null);
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(async (payload: LoginRequest): Promise<boolean> => {
    setIsAuthenticating(true);
    setLastError(null);
    try {
      const res = await api.authLogin(payload);
      setCsrfToken(res.csrf_token);
      setUser(res.user);
      return true;
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Error de login";
      // Mensaje amigable para 401
      if (msg.includes("401")) {
        setLastError("Email o contraseña incorrectos");
      } else {
        setLastError(msg);
      }
      return false;
    } finally {
      setIsAuthenticating(false);
    }
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.authLogout();
    } catch {
      // Da igual si falla el server — limpiamos local
    }
    clearLocalSession();
  }, [clearLocalSession]);

  const clearError = useCallback(() => setLastError(null), []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isLoading,
      isAuthenticating,
      lastError,
      login,
      logout,
      clearError,
    }),
    [user, isLoading, isAuthenticating, lastError, login, logout, clearError],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (ctx === null) {
    throw new Error("useAuth: falta envolver con <AuthProvider>");
  }
  return ctx;
}
