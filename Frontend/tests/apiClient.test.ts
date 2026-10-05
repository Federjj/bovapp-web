/**
 * Pruebas del cliente HTTP de `src/lib/api.ts` con `fetch` simulado
 * (vi.stubGlobal), sin red:
 *
 * - `http()`: prefijo /api, cookies (`credentials: include`), cabecera CSRF
 *   solo en mutaciones, 401 (avisa al AuthProvider y corta), 409 con detalle,
 *   500, 204 y respuestas HTTP/2 sin `statusText`.
 * - `httpForm()` (subidas multipart): sin Content-Type propio y con CSRF.
 * - Manejo de 409 de `uploadDocument` y `moveInvoiceToDocuments`
 *   (conflicto reconocido → `{ kind: "conflict" }`; otra forma → error).
 * - Construcción de query strings de listados y del dashboard.
 * - `apiErrorMessage`: extracción del `detail` legible del error.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api, apiErrorMessage } from "@/lib/api";
import { setCsrfToken, setOnUnauthorized } from "@/lib/authState";

type FetchSimulado = (input: string, init?: RequestInit) => Promise<Response>;

let fetchMock: ReturnType<typeof vi.fn<FetchSimulado>>;
let alPerderSesion: ReturnType<typeof vi.fn<() => void>>;

function json(status: number, body: unknown, statusText = ""): Response {
  return new Response(JSON.stringify(body), {
    status,
    statusText,
    headers: { "Content-Type": "application/json" },
  });
}

function texto(status: number, body: string, statusText = ""): Response {
  return new Response(body, { status, statusText });
}

/** Devuelve la URL y las opciones de la llamada N a fetch. */
function llamada(n = 0): { url: string; init: RequestInit; headers: Record<string, string> } {
  const [url, init] = fetchMock.mock.calls[n];
  const opciones = init ?? {};
  return { url, init: opciones, headers: (opciones.headers ?? {}) as Record<string, string> };
}

/** Captura el error de una promesa que debe fallar. */
async function errorDe(p: Promise<unknown>): Promise<Error> {
  try {
    await p;
  } catch (e) {
    return e as Error;
  }
  throw new Error("Se esperaba que la promesa fallara");
}

function parametros(url: string): URLSearchParams {
  return new URL(url, "http://bovapp.test").searchParams;
}

beforeEach(() => {
  fetchMock = vi.fn<FetchSimulado>();
  vi.stubGlobal("fetch", fetchMock);
  setCsrfToken(null);
  alPerderSesion = vi.fn<() => void>();
  setOnUnauthorized(alPerderSesion);
});

describe("http(): cabeceras, cookies y CSRF", () => {
  it("un GET va a /api, manda cookies y JSON, y devuelve el cuerpo parseado", async () => {
    setCsrfToken("tok-123");
    fetchMock.mockResolvedValue(json(200, [{ id: 1, alias: "Bus 1" }]));

    const buses = await api.listBuses();

    expect(buses).toEqual([{ id: 1, alias: "Bus 1" }]);
    const { url, init, headers } = llamada();
    expect(url).toBe("/api/buses");
    expect(init.credentials).toBe("include");
    expect(headers["Content-Type"]).toBe("application/json");
    // Las lecturas no llevan token CSRF.
    expect(headers).not.toHaveProperty("X-CSRF-Token");
  });

  it("POST, PATCH, PUT y DELETE llevan la cabecera X-CSRF-Token", async () => {
    setCsrfToken("tok-123");
    fetchMock.mockImplementation(async () => json(200, {}));

    await api.createBus({ placa: "ABC-123", alias: "Bus 1" });
    await api.updateBus(1, { alias: "Bus uno" } as never);
    await api.upsertMonthlyNote({ bus_id: 1, year: 2026, month: 9, contenido: "x" } as never);
    await api.deleteMonthlyRate(1, 2026, 9);

    const metodos = fetchMock.mock.calls.map((_, i) => llamada(i).init.method);
    expect(metodos).toEqual(["POST", "PATCH", "PUT", "DELETE"]);
    for (let i = 0; i < 4; i++) {
      expect(llamada(i).headers["X-CSRF-Token"]).toBe("tok-123");
      expect(llamada(i).init.credentials).toBe("include");
    }
  });

  it("el cuerpo de una mutación se envía como JSON", async () => {
    fetchMock.mockResolvedValue(json(201, { id: 9 }));
    await api.createBus({ placa: "XYZ-987", alias: "Bus 9" });
    expect(JSON.parse(String(llamada().init.body))).toEqual({
      placa: "XYZ-987",
      alias: "Bus 9",
    });
  });

  it("sin token no se inventa la cabecera CSRF", async () => {
    fetchMock.mockResolvedValue(json(201, { id: 1 }));
    await api.createBus({ placa: "ABC-123", alias: "Bus 1" });
    expect(llamada().headers).not.toHaveProperty("X-CSRF-Token");
  });

  it("usa el token de la cookie bov_csrf aunque el de memoria esté desfasado", async () => {
    setCsrfToken("tok-viejo");
    vi.stubGlobal("document", { cookie: "bov_csrf=tok-vivo" });
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));
    await api.deleteBus(3);
    expect(llamada().headers["X-CSRF-Token"]).toBe("tok-vivo");
  });
});

describe("http(): manejo de respuestas", () => {
  it("204 resuelve sin cuerpo", async () => {
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));
    await expect(api.deleteBus(3)).resolves.toBeUndefined();
    expect(llamada().url).toBe("/api/buses/3");
    expect(llamada().init.method).toBe("DELETE");
  });

  it("401 avisa una vez al AuthProvider y corta con 'Sin sesión'", async () => {
    fetchMock.mockResolvedValue(json(401, { detail: "Token expirado" }, "Unauthorized"));
    const err = await errorDe(api.authMe());
    expect(err.message).toBe("401 Sin sesión");
    expect(alPerderSesion).toHaveBeenCalledTimes(1);
  });

  it("409 con detalle: el error conserva estado y detalle legible", async () => {
    fetchMock.mockResolvedValue(
      json(
        409,
        { detail: "La carpeta no está vacía. Usa `cascade=true` para borrar el contenido." },
        "Conflict",
      ),
    );
    const err = await errorDe(api.deleteFolder(12));
    expect(llamada().url).toBe("/api/library/folders/12");
    expect(err.message.startsWith("409 Conflict: ")).toBe(true);
    expect(apiErrorMessage(err)).toBe(
      "La carpeta no está vacía. Usa `cascade=true` para borrar el contenido.",
    );
    expect(alPerderSesion).not.toHaveBeenCalled();
  });

  it("borrar carpeta en cascada agrega el parámetro", async () => {
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));
    await api.deleteFolder(12, true);
    expect(llamada().url).toBe("/api/library/folders/12?cascade=true");
  });

  it("500 con cuerpo de texto: el error incluye estado, texto y cuerpo", async () => {
    fetchMock.mockResolvedValue(texto(500, "boom", "Internal Server Error"));
    const err = await errorDe(api.listBuses());
    expect(err.message).toBe("500 Internal Server Error: boom");
    expect(apiErrorMessage(err)).toBe("500 Internal Server Error: boom");
    expect(alPerderSesion).not.toHaveBeenCalled();
  });

  it("403 por CSRF no cierra la sesión", async () => {
    fetchMock.mockResolvedValue(json(403, { detail: "CSRF token inválido" }, "Forbidden"));
    const err = await errorDe(api.createBus({ placa: "A", alias: "B" }));
    expect(apiErrorMessage(err)).toBe("CSRF token inválido");
    expect(alPerderSesion).not.toHaveBeenCalled();
  });

  it("respuesta HTTP/2 sin statusText: el detalle se sigue extrayendo", async () => {
    fetchMock.mockResolvedValue(json(422, { detail: "El monto debe ser mayor a 0" }));
    const err = await errorDe(api.createExpense({} as never));
    // Sin statusText queda "422 : {...}" (un espacio antes de los dos puntos).
    expect(err.message).toBe('422 : {"detail":"El monto debe ser mayor a 0"}');
    expect(apiErrorMessage(err)).toBe("El monto debe ser mayor a 0");
  });

  it("un fallo de red se propaga tal cual y no cierra la sesión", async () => {
    fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
    const err = await errorDe(api.createBus({ placa: "ABC-123", alias: "Bus 1" }));
    expect(err).toBeInstanceOf(TypeError);
    expect(err.message).toBe("Failed to fetch");
    expect(alPerderSesion).not.toHaveBeenCalled();
  });

  it("si no se puede leer el cuerpo del error usa el statusText", async () => {
    const rota = {
      ok: false,
      status: 502,
      statusText: "Bad Gateway",
      text: () => Promise.reject(new Error("stream roto")),
      json: () => Promise.reject(new Error("stream roto")),
    } as unknown as Response;
    fetchMock.mockResolvedValue(rota);
    const err = await errorDe(api.listBuses());
    expect(err.message).toBe("502 Bad Gateway: Bad Gateway");
  });
});

describe("construcción de URLs con filtros", () => {
  beforeEach(() => {
    fetchMock.mockImplementation(async () => json(200, []));
  });

  it("listExpenses sin filtros no agrega '?'", async () => {
    await api.listExpenses();
    expect(llamada().url).toBe("/api/expenses");
  });

  it("listExpenses: 'categorias' tiene prioridad sobre 'categoria' y las listas van separadas por coma", async () => {
    await api.listExpenses({
      categorias: ["combustible", "peaje"],
      categoria: "otro",
      bus_ids: [1, 2],
      con_factura: false,
      q: "llanta norte",
    });
    const { url } = llamada();
    expect(url.startsWith("/api/expenses?")).toBe(true);
    const p = parametros(url);
    expect(p.get("categorias")).toBe("combustible,peaje");
    expect(p.has("categoria")).toBe(false);
    expect(p.get("bus_ids")).toBe("1,2");
    // `false` es un filtro válido ("sin factura"), no se descarta.
    expect(p.get("con_factura")).toBe("false");
    expect(p.get("q")).toBe("llanta norte");
  });

  it("listExpenses: categoría única y listas vacías se omiten", async () => {
    await api.listExpenses({ categoria: "otro", bus_ids: [], categorias: [], con_factura: null });
    const p = parametros(llamada().url);
    expect(p.get("categoria")).toBe("otro");
    expect(p.has("bus_ids")).toBe(false);
    expect(p.has("categorias")).toBe(false);
    expect(p.has("con_factura")).toBe(false);
  });

  it("getDashboard envía el rango y solo agrega bus_ids si hay buses", async () => {
    fetchMock.mockImplementation(async () => json(200, {}));
    await api.getDashboard("2026-09-01", "2026-09-30", [3, 5]);
    await api.getDashboard("2026-09-01", "2026-09-30", null);
    const p1 = parametros(llamada(0).url);
    expect(p1.get("desde")).toBe("2026-09-01");
    expect(p1.get("hasta")).toBe("2026-09-30");
    expect(p1.get("bus_ids")).toBe("3,5");
    expect(parametros(llamada(1).url).has("bus_ids")).toBe(false);
  });

  it("deleteInvoice pide borrar el movimiento vinculado solo si se indica", async () => {
    fetchMock.mockImplementation(async () => new Response(null, { status: 204 }));
    await api.deleteInvoice(5);
    await api.deleteInvoice(5, true);
    expect(llamada(0).url).toBe("/api/invoices/5");
    expect(llamada(1).url).toBe("/api/invoices/5?delete_linked=true");
  });
});

describe("httpForm(): subidas multipart", () => {
  it("uploadInvoice manda FormData con CSRF y sin Content-Type propio", async () => {
    setCsrfToken("tok-form");
    fetchMock.mockResolvedValue(json(201, { invoice: { id: 1 } }));
    const archivo = new File(["%PDF-1.4"], "factura.pdf", { type: "application/pdf" });

    await api.uploadInvoice(archivo, true);

    const { url, init, headers } = llamada();
    expect(url).toBe("/api/invoices?force=true");
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("include");
    expect(headers["X-CSRF-Token"]).toBe("tok-form");
    // El navegador arma el boundary: no hay que fijar Content-Type.
    expect(headers).not.toHaveProperty("Content-Type");
    expect(init.body).toBeInstanceOf(FormData);
    const enviado = (init.body as FormData).get("file") as File;
    expect(enviado.name).toBe("factura.pdf");
  });

  it("una subida con 401 también avisa al AuthProvider", async () => {
    fetchMock.mockResolvedValue(json(401, { detail: "no" }));
    const err = await errorDe(api.uploadInvoice(new File(["x"], "f.jpg")));
    expect(err.message).toBe("401 Sin sesión");
    expect(alPerderSesion).toHaveBeenCalledTimes(1);
  });

  it("attachInvoiceToExpense combina force y replace en la query", async () => {
    fetchMock.mockResolvedValue(json(200, {}));
    await api.attachInvoiceToExpense(44, new File(["x"], "f.png"), { force: true, replace: true });
    const { url } = llamada();
    expect(url.startsWith("/api/invoices/attach-to-expense/44?")).toBe(true);
    const p = parametros(url);
    expect(p.get("force")).toBe("true");
    expect(p.get("replace")).toBe("true");
  });
});

describe("uploadDocument: conflictos de nombre (409)", () => {
  const archivo = () => new File(["contenido"], "soat.pdf", { type: "application/pdf" });
  const conflicto = {
    error: "name_conflict",
    message: "Ya existe un documento con ese nombre",
    existing_id: 7,
    existing_name: "SOAT",
    existing_original_filename: "soat.pdf",
    existing_fecha_subida: "2026-09-01T10:00:00Z",
    suggested_name: "SOAT (1)",
  };

  it("409 name_conflict se devuelve como conflicto para que la UI pregunte", async () => {
    fetchMock.mockResolvedValue(json(409, { detail: conflicto }, "Conflict"));
    const r = await api.uploadDocument(archivo(), { name: "SOAT", scope: "general" });
    expect(r).toEqual({ kind: "conflict", conflict: conflicto });
    expect(llamada().url).toBe("/api/library/documents");
  });

  it("409 con otra forma se trata como error con detalle legible", async () => {
    fetchMock.mockResolvedValue(json(409, { detail: "Carpeta inexistente" }, "Conflict"));
    const err = await errorDe(api.uploadDocument(archivo(), { name: "SOAT", scope: "general" }));
    expect(err.message).toBe('409 {"detail":"Carpeta inexistente"}');
    expect(apiErrorMessage(err)).toBe("Carpeta inexistente");
    expect(alPerderSesion).not.toHaveBeenCalled();
  });

  it("al reintentar con una estrategia la URL la incluye y el éxito devuelve el documento", async () => {
    fetchMock.mockResolvedValue(json(201, { id: 99, name: "SOAT (1)" }));
    const r = await api.uploadDocument(
      archivo(),
      { name: "SOAT", scope: "general" },
      "auto_rename",
    );
    expect(llamada().url).toBe("/api/library/documents?on_conflict=auto_rename");
    expect(r).toEqual({ kind: "ok", document: { id: 99, name: "SOAT (1)" } });
  });

  it("arma el FormData solo con los campos presentes y lleva CSRF", async () => {
    setCsrfToken("tok-doc");
    fetchMock.mockResolvedValue(json(201, { id: 1 }));
    await api.uploadDocument(archivo(), {
      name: "SOAT 2026",
      scope: "varios_buses",
      bus_ids: [1, 2],
      folder_id: 4,
      description: null,
      fecha_vencimiento: "",
    });
    const { init, headers } = llamada();
    expect(headers["X-CSRF-Token"]).toBe("tok-doc");
    expect(headers).not.toHaveProperty("Content-Type");
    const fd = init.body as FormData;
    expect(fd.get("name")).toBe("SOAT 2026");
    expect(fd.get("scope")).toBe("varios_buses");
    expect(fd.get("bus_ids")).toBe("1,2");
    expect(fd.get("folder_id")).toBe("4");
    expect(fd.has("description")).toBe(false);
    expect(fd.has("fecha_vencimiento")).toBe(false);
    expect(fd.has("bus_id")).toBe(false);
    expect((fd.get("file") as File).name).toBe("soat.pdf");
  });

  it("401 avisa al AuthProvider", async () => {
    fetchMock.mockResolvedValue(json(401, {}));
    const err = await errorDe(api.uploadDocument(archivo(), { name: "x", scope: "general" }));
    expect(err.message).toBe("401 Sin sesión");
    expect(alPerderSesion).toHaveBeenCalledTimes(1);
  });

  it("otros errores conservan estado y cuerpo", async () => {
    fetchMock.mockResolvedValue(texto(413, "Archivo muy grande", "Payload Too Large"));
    const err = await errorDe(api.uploadDocument(archivo(), { name: "x", scope: "general" }));
    expect(err.message).toBe("413 Payload Too Large: Archivo muy grande");
  });
});

describe("moveInvoiceToDocuments: conflictos (409)", () => {
  it("linked_movement se devuelve como conflicto", async () => {
    const detail = {
      error: "linked_movement",
      message: "La factura está registrada como gasto",
      movement_kind: "gasto",
      expense_id: 31,
      fecha: "2026-09-20",
      monto: "150.00",
    };
    fetchMock.mockResolvedValue(json(409, { detail }, "Conflict"));
    const r = await api.moveInvoiceToDocuments(8);
    expect(r).toEqual({ kind: "conflict", conflict: detail });
  });

  it("duplicate se devuelve como conflicto", async () => {
    const detail = {
      error: "duplicate",
      message: "Ya está en Documentos",
      existing_document_id: 3,
      existing_name: "Factura F001-1",
    };
    fetchMock.mockResolvedValue(json(409, { detail }, "Conflict"));
    const r = await api.moveInvoiceToDocuments(8, { force: false });
    expect(r).toEqual({ kind: "conflict", conflict: detail });
  });

  it("un 409 no reconocido es un error", async () => {
    fetchMock.mockResolvedValue(json(409, { detail: "Otra cosa" }, "Conflict"));
    const err = await errorDe(api.moveInvoiceToDocuments(8));
    expect(apiErrorMessage(err)).toBe("Otra cosa");
  });

  it("éxito: POST JSON con CSRF y resultado 'ok'", async () => {
    setCsrfToken("tok-mov");
    const result = { document: { id: 50 }, source_invoice_id: 8 };
    fetchMock.mockResolvedValue(json(200, result));
    const r = await api.moveInvoiceToDocuments(8, { linked: "keep", folder_id: 2 });
    expect(r).toEqual({ kind: "ok", result });
    const { url, init, headers } = llamada();
    expect(url).toBe("/api/library/documents/from-invoice/8");
    expect(init.method).toBe("POST");
    expect(headers["X-CSRF-Token"]).toBe("tok-mov");
    expect(headers["Content-Type"]).toBe("application/json");
    expect(JSON.parse(String(init.body))).toEqual({ linked: "keep", folder_id: 2 });
  });

  it("401 avisa al AuthProvider", async () => {
    fetchMock.mockResolvedValue(json(401, {}));
    const err = await errorDe(api.moveInvoiceToDocuments(8));
    expect(err.message).toBe("401 Sin sesión");
    expect(alPerderSesion).toHaveBeenCalledTimes(1);
  });
});

describe("apiErrorMessage", () => {
  it("devuelve el detail de texto de un error de la API", () => {
    const e = new Error('415 Unsupported Media Type: {"detail":"Formato no soportado"}');
    expect(apiErrorMessage(e)).toBe("Formato no soportado");
  });

  it("si el detail es un objeto con message, devuelve ese mensaje", () => {
    const e = new Error('409 {"detail":{"error":"name_conflict","message":"Ya existe"}}');
    expect(apiErrorMessage(e)).toBe("Ya existe");
  });

  it("un detail vacío o una lista de validación deja el mensaje original", () => {
    const vacio = new Error('400 Bad Request: {"detail":"   "}');
    expect(apiErrorMessage(vacio)).toBe(vacio.message);
    const lista = new Error(
      '422 Unprocessable Entity: {"detail":[{"loc":["body","monto"],"msg":"field required"}]}',
    );
    expect(apiErrorMessage(lista)).toBe(lista.message);
  });

  it("un cuerpo que no es JSON deja el mensaje original", () => {
    const e = new Error("500 Internal Server Error: {oops");
    expect(apiErrorMessage(e)).toBe("500 Internal Server Error: {oops");
    expect(apiErrorMessage(new Error("401 Sin sesión"))).toBe("401 Sin sesión");
  });

  it("acepta valores que no son Error", () => {
    expect(apiErrorMessage("se cayó la red")).toBe("se cayó la red");
    expect(apiErrorMessage(42)).toBe("42");
  });
});
