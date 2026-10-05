/**
 * Pruebas de `src/lib/apiBase.ts` (`buildWsUrl`): en producción el WebSocket
 * va directo al backend indicado en `VITE_API_URL` (http→ws, https→wss, sin
 * barra final ni espacios); en desarrollo usa el origen de la página.
 *
 * `VITE_API_URL` se lee al cargar el módulo, así que cada prueba fija el
 * entorno con vi.stubEnv y vuelve a importar el módulo tras vi.resetModules.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";

async function cargarBuildWsUrl(apiUrl: string) {
  vi.stubEnv("VITE_API_URL", apiUrl);
  const mod = await import("@/lib/apiBase");
  return mod.buildWsUrl;
}

beforeEach(() => {
  vi.resetModules();
});

describe("buildWsUrl con VITE_API_URL (producción)", () => {
  it("https se convierte en wss y se quita la barra final", async () => {
    const buildWsUrl = await cargarBuildWsUrl("https://bovapp-api.example.test/");
    expect(buildWsUrl("/api/chat/ws")).toBe("wss://bovapp-api.example.test/api/chat/ws");
  });

  it("http se convierte en ws y se respeta el puerto", async () => {
    const buildWsUrl = await cargarBuildWsUrl("http://localhost:8000");
    expect(buildWsUrl("/api/stt/ws")).toBe("ws://localhost:8000/api/stt/ws");
  });

  it("ignora espacios alrededor de la URL configurada", async () => {
    const buildWsUrl = await cargarBuildWsUrl("  https://api.example.test  ");
    expect(buildWsUrl("/api/chat/ws")).toBe("wss://api.example.test/api/chat/ws");
  });

  it("agrega la barra inicial al path si falta", async () => {
    const buildWsUrl = await cargarBuildWsUrl("https://api.example.test");
    expect(buildWsUrl("api/chat/ws")).toBe("wss://api.example.test/api/chat/ws");
  });

  it("no consulta window.location cuando hay URL configurada", async () => {
    vi.stubGlobal("window", {
      get location(): never {
        throw new Error("no debería leerse window.location");
      },
    });
    const buildWsUrl = await cargarBuildWsUrl("https://api.example.test");
    expect(buildWsUrl("/api/chat/ws")).toBe("wss://api.example.test/api/chat/ws");
  });
});

describe("buildWsUrl sin VITE_API_URL (desarrollo)", () => {
  it("usa el origen de la página (proxy de Vite)", async () => {
    vi.stubGlobal("window", { location: { origin: "http://localhost:5173" } });
    const buildWsUrl = await cargarBuildWsUrl("");
    expect(buildWsUrl("/api/chat/ws")).toBe("ws://localhost:5173/api/chat/ws");
  });

  it("una página servida por https usa wss", async () => {
    vi.stubGlobal("window", { location: { origin: "https://bovapp.example.test" } });
    const buildWsUrl = await cargarBuildWsUrl("   ");
    expect(buildWsUrl("/api/stt/ws")).toBe("wss://bovapp.example.test/api/stt/ws");
  });
});
