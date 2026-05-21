/**
 * Hook para grabar audio del mic, mandarlo a `/api/stt/ws` (que proxy-ea a
 * ElevenLabs Scribe Realtime v2) y recibir transcripciones parciales y finales.
 *
 * Flujo:
 *   1. start()  → getUserMedia → AudioContext + AudioWorklet (downsample a 16 kHz Int16)
 *   2. Cada ~50 ms el worklet emite un chunk de PCM int16 → lo mandamos por el WS
 *      como frame binario.
 *   3. El backend lo envuelve en `input_audio_chunk` JSON con base64.
 *   4. ElevenLabs nos devuelve `partial`/`final` y los exponemos como estado.
 *   5. stop() → cierra mic, worklet, AudioContext y WS.
 *
 * Notas:
 *   - El partial es texto interim que cambia mientras hablás.
 *   - El final se ACUMULA: cada nueva frase commiteada se concatena al final acumulado.
 *     Así si el usuario habla dos oraciones, las dos quedan en `finalText`.
 *   - Solo una sesión activa a la vez.
 */
import { useCallback, useEffect, useRef, useState } from "react";

const WORKLET_URL = "/worklets/pcm-recorder-processor.js";
const STT_WS_URL = () => {
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}/api/stt/ws?lang=es&sample_rate=16000`;
};

export type SttStatus = "idle" | "connecting" | "listening" | "finalizing" | "error";

// Tiempo de gracia tras el stop para que llegue el último `committed_transcript`
// que ElevenLabs emite después del commit final que mandamos. Si en este tiempo
// no llega, cerramos igual.
const FINALIZING_TIMEOUT_MS = 2500;

export interface UseSttReturn {
  status: SttStatus;
  /** Texto parcial (interim) que cambia mientras hablás. */
  partialText: string;
  /** Texto final acumulado (todas las oraciones commiteadas en esta sesión). */
  finalText: string;
  /** Último error legible. */
  lastError: string | null;
  start: () => Promise<void>;
  stop: () => void;
  /** Limpia los textos parciales/finales (útil después de pasar el final al input). */
  reset: () => void;
}

interface StreamRefs {
  ws: WebSocket | null;
  ctx: AudioContext | null;
  node: AudioWorkletNode | null;
  source: MediaStreamAudioSourceNode | null;
  stream: MediaStream | null;
  finalizeTimer: number | null;
}

export function useStt(): UseSttReturn {
  const [status, setStatus] = useState<SttStatus>("idle");
  const [partialText, setPartialText] = useState("");
  const [finalText, setFinalText] = useState("");
  const [lastError, setLastError] = useState<string | null>(null);

  const refs = useRef<StreamRefs>({
    ws: null,
    ctx: null,
    node: null,
    source: null,
    stream: null,
    finalizeTimer: null,
  });

  /** Corta solo el mic (audio capture), dejando el WS abierto para recibir finales. */
  const stopCapture = useCallback(() => {
    const r = refs.current;
    try {
      r.source?.disconnect();
    } catch {
      /* ignore */
    }
    try {
      r.node?.disconnect();
      if (r.node) r.node.port.onmessage = null;
    } catch {
      /* ignore */
    }
    try {
      r.ctx?.close();
    } catch {
      /* ignore */
    }
    try {
      r.stream?.getTracks().forEach((t) => t.stop());
    } catch {
      /* ignore */
    }
    r.source = null;
    r.node = null;
    r.ctx = null;
    r.stream = null;
  }, []);

  /** Cierra todo, incluyendo el WS. */
  const teardown = useCallback(() => {
    stopCapture();
    const r = refs.current;
    if (r.finalizeTimer !== null) {
      window.clearTimeout(r.finalizeTimer);
      r.finalizeTimer = null;
    }
    try {
      r.ws?.close();
    } catch {
      /* ignore */
    }
    r.ws = null;
  }, [stopCapture]);

  /** Stop "graceful": corta el mic, manda commit final al server, espera el último
   *  `final` durante FINALIZING_TIMEOUT_MS y después cierra el WS. */
  const stop = useCallback(() => {
    const r = refs.current;
    if (!r.ws) {
      // Nada activo
      setStatus("idle");
      setPartialText("");
      return;
    }
    // 1) Cortar mic ya, así no se sigue capturando
    stopCapture();
    setPartialText("");

    // 2) Avisar al server para que mande el commit a ElevenLabs
    if (r.ws.readyState === WebSocket.OPEN) {
      try {
        r.ws.send(JSON.stringify({ type: "stop" }));
      } catch {
        /* ignore */
      }
      setStatus("finalizing");
      // 3) Timeout de safety por si nunca llega el último final
      if (r.finalizeTimer !== null) window.clearTimeout(r.finalizeTimer);
      r.finalizeTimer = window.setTimeout(() => {
        teardown();
        setStatus("idle");
      }, FINALIZING_TIMEOUT_MS);
    } else {
      // WS ya estaba cerrado o cerrando
      teardown();
      setStatus("idle");
    }
  }, [stopCapture, teardown]);

  const reset = useCallback(() => {
    setPartialText("");
    setFinalText("");
    setLastError(null);
  }, []);

  const start = useCallback(async () => {
    if (status === "listening" || status === "connecting") return;
    setStatus("connecting");
    setLastError(null);
    setPartialText("");
    setFinalText("");

    try {
      // 1) Pedir mic
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      refs.current.stream = stream;

      // 2) AudioContext + worklet. Forzamos NO un sampleRate específico para evitar
      //    incompatibilidades con el hardware; el worklet maneja el downsample a 16 kHz.
      const ctx = new AudioContext();
      refs.current.ctx = ctx;
      await ctx.audioWorklet.addModule(WORKLET_URL);

      const source = ctx.createMediaStreamSource(stream);
      const node = new AudioWorkletNode(ctx, "pcm-recorder", {
        numberOfInputs: 1,
        numberOfOutputs: 0,
        channelCount: 1,
      });
      refs.current.source = source;
      refs.current.node = node;
      source.connect(node);

      // 3) Abrir WS al backend ANTES de empezar a recibir chunks, así no perdemos audio.
      const ws = new WebSocket(STT_WS_URL());
      ws.binaryType = "arraybuffer";
      refs.current.ws = ws;

      // Cola de chunks que llegan antes de que el WS termine de abrir
      const pending: ArrayBuffer[] = [];
      node.port.onmessage = (e: MessageEvent<ArrayBuffer>) => {
        const buf = e.data;
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(buf);
        } else if (ws.readyState === WebSocket.CONNECTING) {
          pending.push(buf);
        }
        // Si está cerrado/cerrando, descartamos
      };

      ws.onopen = () => {
        // Vaciar la cola de chunks que llegaron mientras conectaba
        while (pending.length) {
          const buf = pending.shift();
          if (buf) ws.send(buf);
        }
      };

      ws.onmessage = (event) => {
        if (typeof event.data !== "string") return;
        try {
          const msg = JSON.parse(event.data) as
            | { type: "ready" }
            | { type: "partial"; text: string }
            | { type: "final"; text: string }
            | { type: "error"; message: string }
            | { type: "closed" };

          switch (msg.type) {
            case "ready":
              setStatus("listening");
              break;
            case "partial":
              setPartialText(msg.text);
              break;
            case "final":
              // Acumulamos finales con espacio entre frases
              setFinalText((prev) => (prev ? `${prev} ${msg.text}` : msg.text).trim());
              setPartialText("");
              break;
            case "error":
              setLastError(msg.message);
              setStatus("error");
              teardown();
              break;
            case "closed":
              // Upstream cerró — terminamos
              teardown();
              setStatus("idle");
              break;
          }
        } catch {
          /* ignore parse errors */
        }
      };

      ws.onerror = () => {
        setLastError("Error de conexión con el servidor de transcripción");
        setStatus("error");
        teardown();
      };

      ws.onclose = () => {
        // Si todavía estábamos escuchando, fue un cierre inesperado
        setStatus((prev) => (prev === "listening" || prev === "connecting" ? "idle" : prev));
      };
    } catch (e) {
      const msg = e instanceof Error ? e.message : "No se pudo acceder al micrófono";
      setLastError(msg);
      setStatus("error");
      teardown();
    }
  }, [status, teardown]);

  // Cleanup al desmontar
  useEffect(() => () => teardown(), [teardown]);

  return { status, partialText, finalText, lastError, start, stop, reset };
}
