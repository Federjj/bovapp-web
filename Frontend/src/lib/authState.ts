/**
 * Singleton mutable que mantiene el CSRF token y el handler de auth failures.
 *
 * No usamos React state directo porque `api.ts` no tiene contexto de React,
 * pero igual necesita leer el CSRF y avisar cuando se cae la sesión.
 *
 * El AuthProvider escribe estos valores al login/logout/refresh.
 * El http() de api.ts los lee.
 *
 * IMPORTANTE: `getCsrfToken()` lee con fallback a la cookie `bov_csrf` (no-httpOnly)
 * que setea el backend al login/refresh. Esto cubre casos donde el singleton se
 * resetea (HMR de Vite, re-mount del AuthProvider, etc.) pero la cookie sigue
 * vigente — el header sale igualmente y el double-submit CSRF funciona.
 */

const CSRF_COOKIE_NAME = "bov_csrf";

let csrfToken: string | null = null;
let onUnauthorized: (() => void) | null = null;


function readCookie(name: string): string | null {
  if (typeof document === "undefined" || !document.cookie) return null;
  const pattern = new RegExp(
    "(?:^|;\\s*)" + name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "=([^;]+)",
  );
  const match = document.cookie.match(pattern);
  return match ? decodeURIComponent(match[1]) : null;
}

export function setCsrfToken(token: string | null): void {
  csrfToken = token;
}

export function getCsrfToken(): string | null {
  // 1) Si el singleton tiene el token, devolverlo
  if (csrfToken) return csrfToken;
  // 2) Fallback: leer la cookie bov_csrf directamente. Si existe, hidratar el
  //    singleton para próximos calls y devolverlo.
  const fromCookie = readCookie(CSRF_COOKIE_NAME);
  if (fromCookie) {
    csrfToken = fromCookie;
    return fromCookie;
  }
  return null;
}

export function setOnUnauthorized(handler: (() => void) | null): void {
  onUnauthorized = handler;
}

/** Notifica al AuthProvider que el server devolvió 401. Lo usa api.ts. */
export function triggerUnauthorized(): void {
  if (onUnauthorized) {
    onUnauthorized();
  }
}
