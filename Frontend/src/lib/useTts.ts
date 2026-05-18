/**
 * Hook para reproducir audio TTS de Sia.
 *
 * - Mantiene un solo audio reproduciendo a la vez (cancela el anterior si llega uno nuevo).
 * - Respeta el flag `muted` (no hace fetch si está muteado, ahorra créditos).
 * - Maneja errores silenciosamente (la app sigue funcionando aunque falle TTS).
 */
import { useCallback, useEffect, useRef, useState } from "react";

export interface UseTtsReturn {
  /** Hablá el texto. Si muted, no hace nada. */
  speak: (text: string) => Promise<void>;
  /** Cortá lo que se esté reproduciendo. */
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
  // Token para descartar respuestas obsoletas si llega uno nuevo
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
    requestIdRef.current += 1; // invalida cualquier fetch en curso
    cleanup();
    setIsPlaying(false);
  }, [cleanup]);

  // Si el usuario muteó mientras reproducía, cortamos
  useEffect(() => {
    if (muted) stop();
  }, [muted, stop]);

  // Cleanup al desmontar
  useEffect(() => () => cleanup(), [cleanup]);

  const speak = useCallback(
    async (text: string) => {
      if (muted) return;
      const trimmed = text.trim();
      if (!trimmed) return;

      // Cancelar audio previo y reservar un id para este request
      stop();
      const myId = ++requestIdRef.current;
      setIsPlaying(true);
      setLastError(null);

      try {
        const res = await fetch("/api/tts", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: trimmed }),
        });
        if (!res.ok) {
          const detail = await res.text().catch(() => res.statusText);
          throw new Error(`TTS ${res.status}: ${detail.slice(0, 200)}`);
        }
        // Si llegó uno más nuevo mientras esperábamos, descartar
        if (myId !== requestIdRef.current) return;

        const blob = await res.blob();
        if (myId !== requestIdRef.current) return;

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

        await audio.play();
      } catch (e) {
        if (myId !== requestIdRef.current) return;
        setLastError(e instanceof Error ? e.message : "Error TTS");
        setIsPlaying(false);
        cleanup();
      }
    },
    [muted, stop, cleanup]
  );

  return { speak, stop, isPlaying, lastError };
}
