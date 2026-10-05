/**
 * Pruebas de `src/lib/authState.ts`: lectura del token CSRF (la cookie viva
 * `bov_csrf` tiene prioridad sobre el valor en memoria y lo resincroniza),
 * coincidencia exacta del nombre de la cookie y el aviso de sesión caída
 * (`triggerUnauthorized`).
 *
 * `document` no existe en el entorno "node": se simula con vi.stubGlobal solo
 * en las pruebas que necesitan cookies.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  getCsrfToken,
  setCsrfToken,
  setOnUnauthorized,
  triggerUnauthorized,
} from "@/lib/authState";

function simularCookies(cookie: string) {
  vi.stubGlobal("document", { cookie });
}

beforeEach(() => {
  setCsrfToken(null);
  setOnUnauthorized(null);
});

describe("getCsrfToken", () => {
  it("sin cookie ni token en memoria devuelve null", () => {
    expect(getCsrfToken()).toBeNull();
  });

  it("sin cookie usa el token guardado en memoria", () => {
    setCsrfToken("tok-memoria");
    expect(getCsrfToken()).toBe("tok-memoria");
  });

  it("la cookie bov_csrf tiene prioridad sobre el token en memoria", () => {
    setCsrfToken("tok-viejo");
    simularCookies("tema=oscuro; bov_csrf=tok-cookie; otra=1");
    expect(getCsrfToken()).toBe("tok-cookie");
  });

  it("decodifica el valor de la cookie", () => {
    simularCookies("bov_csrf=a%2Bb%3Dc");
    expect(getCsrfToken()).toBe("a+b=c");
  });

  it("tras leer la cookie deja el token en memoria sincronizado", () => {
    setCsrfToken("tok-viejo");
    simularCookies("bov_csrf=tok-nuevo");
    getCsrfToken();
    vi.unstubAllGlobals();
    expect(getCsrfToken()).toBe("tok-nuevo");
  });

  it("no confunde cookies cuyo nombre solo termina en bov_csrf", () => {
    setCsrfToken("tok-memoria");
    simularCookies("xbov_csrf=falso; bov_csrf_old=viejo");
    expect(getCsrfToken()).toBe("tok-memoria");
  });

  it("una cookie bov_csrf sin valor no reemplaza al token en memoria", () => {
    setCsrfToken("tok-memoria");
    simularCookies("bov_csrf=; tema=oscuro");
    expect(getCsrfToken()).toBe("tok-memoria");
  });

  it("una cadena de cookies vacía cae al token en memoria", () => {
    setCsrfToken("tok-memoria");
    simularCookies("");
    expect(getCsrfToken()).toBe("tok-memoria");
  });
});

describe("triggerUnauthorized", () => {
  it("sin manejador registrado no falla", () => {
    expect(() => triggerUnauthorized()).not.toThrow();
  });

  it("llama al manejador registrado una vez por aviso", () => {
    const manejador = vi.fn();
    setOnUnauthorized(manejador);
    triggerUnauthorized();
    expect(manejador).toHaveBeenCalledTimes(1);
  });

  it("al quitar el manejador deja de avisar", () => {
    const manejador = vi.fn();
    setOnUnauthorized(manejador);
    setOnUnauthorized(null);
    triggerUnauthorized();
    expect(manejador).not.toHaveBeenCalled();
  });
});
