/**
 * Hook para reproducir audio TTS de Sia.
 *
 * Soporta dos modos:
 * 1. **WebSocket (`speakBlob`):** recibe un Blob de audio MP3 directamente desde
 *    el frame binario del WS (modo principal).
 * 2. ~~**REST (`speak`):**~~ obsoleto — se mantiene por compatibilidad pero ya
 *    no se usa. El audio viaja por el WebSocket del chat.
 *
 * - Mantiene un solo audio reproduciendo a la vez (cancela el anterior).
 * - Respeta el flag `muted` (no reproduce si está muteado).
 * - Maneja errores silenciosamente.
 */
import { useCallback, useEffect, useRef, useState } from "react";

export interface UseTtsReturn {
  /** (Obsoleto) Habla texto vía REST. Prefiere `speakBlob`. */
  speak: (text: string) => Promise<void>;
  /** Reproduce un Blob MP3 recibido desde el WebSocket. */
  speakBlob: (blob: Blob) => void;
  /** Corta lo que se esté reproduciendo. */
  stop: () => void;
  /** True mientras hay audio reproduciéndose o cargando. */
  isPlaying: boolean;
  /** Último error legible para mostrar en UI si quieres. */
  lastError: string | null;
}

export function useTts(muted: boolean): UseTtsReturn {
  const [isPlaying, setIsPlaying] = useState(false);
  const [lastError, setLastError] = useState<string | null>(null);

  // Audio actual + URL del blob actual (para revocar al cambiar)
  const currentAudioRef = useRef<HTMLAudioElement | null>(null);
  const currentUrlRef = useRef<string | null>(null);
  // Token para descartar audios obsoletos
  const requestIdRef = useRef(0);

  const cleanup = useCallback(() => {
    if (currentAudioRef.current) {
      currentAudioRef.current.pause();
      currentAudioRef.current.src = "";
      currentAudioRef.current = null;
    }
    if (currentUrlRef.current) {
      URL.revokeObjectURL(currentUrlRef.current);
      currentUrlRef.current = null;
    }
  }, []);

  const stop = useCallback(() => {
    requestIdRef.current += 1; // invalida cualquier audio en curso
    cleanup();
    setIsPlaying(false);
  }, [cleanup]);

  // Si el usuario muteó mientras reproducía, cortamos
  useEffect(() => {
    if (muted) stop();
  }, [muted, stop]);

  // Cleanup al desmontar
  useEffect(() => () => cleanup(), [cleanup]);

  /** Reproducir un Blob MP3 (recibido desde el WS binario). */
  const speakBlob = useCallback(
    (blob: Blob) => {
      if (muted) return;
      if (!blob || blob.size === 0) return;

      stop();
      const myId = ++requestIdRef.current;
      setIsPlaying(true);
      setLastError(null);

      try {
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        currentAudioRef.current = audio;
        currentUrlRef.current = url;

        audio.onended = () => {
          if (myId === requestIdRef.current) {
            setIsPlaying(false);
            cleanup();
          }
        };
        audio.onerror = () => {
          if (myId === requestIdRef.current) {
            setIsPlaying(false);
            setLastError("Error reproduciendo audio");
            cleanup();
          }
        };

        audio.play().catch((e) => {
          if (myId === requestIdRef.current) {
            setLastError(`Error al reproducir: ${e.message}`);
            setIsPlaying(false);
            cleanup();
          }
        });
      } catch (e) {
        if (myId !== requestIdRef.current) return;
        setLastError(e instanceof Error ? e.message : "Error TTS");
        setIsPlaying(false);
        cleanup();
      }
    },
    [muted, stop, cleanup]
  );

  /** (Obsoleto) Hablar texto vía REST — mantenido por compatibilidad. */
  const speak = useCallback(
    async (text: string) => {
      if (muted) return;
      const trimmed = text.trim();
      if (!trimmed) return;

      stop();
      const myId = ++requestIdRef.current;
      setIsPlaying(true);
      setLastError(null);

      try {
        // Importamos acá para evitar dependency cycle (authState es importado por api.ts)
        const { getCsrfToken, triggerUnauthorized } = await import("./authState");
        const csrf = getCsrfToken();
        const res = await fetch("/api/tts", {
          method: "POST",
          credentials: "include",
          headers: {
            "Content-Type": "application/json",
            ...(csrf ? { "X-CSRF-Token": csrf } : {}),
          },
          body: JSON.stringify({ text: trimmed }),
        });
        if (res.status === 401) {
          triggerUnauthorized();
          throw new Error("Sin sesión");
        }
        if (!res.ok) {
          const detail = await res.text().catch(() => res.statusText);
          throw new Error(`TTS ${res.status}: ${detail.slice(0, 200)}`);
        }
        if (myId !== requestIdRef.current) return;

        const blob = await res.blob();
        if (myId !== requestIdRef.current) return;
        speakBlob(blob);
      } catch (e) {
        if (myId !== requestIdRef.current) return;
        setLastError(e instanceof Error ? e.message : "Error TTS");
        setIsPlaying(false);
        cleanup();
      }
    },
    [muted, stop, cleanup, speakBlob]
  );

  return { speak, speakBlob, stop, isPlaying, lastError };
}
