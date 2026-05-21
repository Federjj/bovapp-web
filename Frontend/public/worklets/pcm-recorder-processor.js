/**
 * AudioWorklet que captura audio del mic, lo downsamplea a 16 kHz y lo emite
 * como PCM 16-bit (Int16) por el MessagePort.
 *
 * El AudioContext del browser corre típicamente a 48000 Hz (a veces 44100). ElevenLabs
 * Scribe Realtime espera 16000 Hz. Hacemos downsample por **decimación con average**:
 * promediamos los N samples que caen en cada bucket de salida. Es un anti-alias simple
 * y suficientemente bueno para voz (la voz humana está casi toda <8 kHz, que es el
 * Nyquist de 16 kHz).
 *
 * Bufferemos hasta ~50 ms (800 samples a 16 kHz) antes de emitir cada chunk para
 * mandar pocos mensajes grandes en vez de muchos chiquitos.
 */
const TARGET_SAMPLE_RATE = 16000;
// 50 ms a 16 kHz = 800 samples. ElevenLabs maneja bien chunks pequeños.
const CHUNK_SAMPLES = 800;

class PcmRecorderProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    // Buffer de salida (PCM int16) que vamos llenando antes de postMessage
    this._outBuf = new Int16Array(CHUNK_SAMPLES);
    this._outIdx = 0;

    // Acumulador para el promedio del downsample. Como el ratio inSampleRate/16000
    // no siempre es entero, llevamos un acumulador float con posición fraccional.
    this._inAcc = 0;
    this._inAccCount = 0;
    // Step: cuántos samples de entrada equivalen a 1 sample de salida
    this._step = sampleRate / TARGET_SAMPLE_RATE; // `sampleRate` es global en AudioWorklet
    this._pos = 0; // posición fraccional acumulada
  }

  /**
   * `inputs[0][0]` es Float32Array con samples del primer canal del primer input.
   * Cada `process()` típicamente trae 128 samples.
   */
  process(inputs) {
    const input = inputs[0];
    if (!input || input.length === 0) return true;
    const ch = input[0];
    if (!ch) return true;

    for (let i = 0; i < ch.length; i++) {
      // Acumulamos para el promedio del bucket actual
      this._inAcc += ch[i];
      this._inAccCount += 1;
      this._pos += 1;

      // Cuando pasamos el siguiente "step", cerramos un sample de salida
      while (this._pos >= this._step) {
        const avg = this._inAccCount > 0 ? this._inAcc / this._inAccCount : 0;
        // Clamp + cuantización a int16
        const clamped = Math.max(-1, Math.min(1, avg));
        this._outBuf[this._outIdx++] = (clamped * 0x7fff) | 0;

        this._inAcc = 0;
        this._inAccCount = 0;
        this._pos -= this._step;

        if (this._outIdx >= CHUNK_SAMPLES) {
          // Mandamos el chunk al hilo principal. Transferimos el ArrayBuffer (zero-copy).
          const buf = this._outBuf.buffer.slice(0);
          this.port.postMessage(buf, [buf]);
          this._outIdx = 0;
        }
      }
    }
    // true = seguir procesando
    return true;
  }
}

registerProcessor("pcm-recorder", PcmRecorderProcessor);
