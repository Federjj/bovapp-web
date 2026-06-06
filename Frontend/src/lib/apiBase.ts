/**
 * Resolución de URL base del backend.
 *
 * Diseño:
 *  - HTTP: el frontend hace `fetch("/api/...")` relativo. En dev el proxy
 *    de Vite manda al backend local. En prod, Vercel hace rewrite a Railway
 *    (ver `vercel.json`). Para HTTP NO hace falta tocar nada.
 *
 *  - WebSocket: Vercel NO hace proxy de WS (es serverless-first), así que
 *    cuando estamos en prod tenemos que ir DIRECTO al backend con la URL
 *    completa de Railway. En dev usamos `window.location.host` (que con
 *    el proxy de Vite se traduce al backend local).
 *
 * La env var `VITE_API_URL` (configurada en Vercel) tiene la URL completa
 * del backend, ej: `https://nombre-del-servicio.up.railway.app`.
 * Si no está definida (dev local), caemos a `window.location` para no
 * romper hot reload.
 */

const RAW_API_URL = (import.meta.env.VITE_API_URL || "").trim();

/** Base HTTP del backend SIN el `/api` final. Para WS solo lo usamos para
 *  derivar el host. */
function getApiOrigin(): string {
  if (RAW_API_URL) {
    // Quitar trailing slash por si el usuario lo pegó con barra.
    return RAW_API_URL.replace(/\/$/, "");
  }
  // Dev local: mismo origen que el frontend (el proxy de Vite resuelve).
  return window.location.origin;
}

/** Devuelve la URL completa de un WebSocket `path` (ej. "/api/chat/ws").
 *  Reemplaza http(s) por ws(s) automáticamente. */
export function buildWsUrl(path: string): string {
  const origin = getApiOrigin();
  // origin viene como http://... o https://...; lo convertimos a ws/wss.
  const wsOrigin = origin.replace(/^http/i, "ws");
  // Aseguramos que `path` empieza con `/`.
  const cleanPath = path.startsWith("/") ? path : `/${path}`;
  return `${wsOrigin}${cleanPath}`;
}
