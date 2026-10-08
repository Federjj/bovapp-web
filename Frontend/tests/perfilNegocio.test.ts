/**
 * Pruebas de "Mi empresa" (`src/lib/perfilNegocio.ts`):
 *
 * - CCI: acepta espacios y guiones, exige 20 DÍGITOS (no caracteres), guarda
 *   solo los dígitos y cuenta "18/20 dígitos"; mismos mensajes que el backend.
 *   "---" es un error, no un borrado.
 * - RUC (11 dígitos) y DNI (8) con el mismo texto que el 422 del backend.
 * - Guardado: solo se manda lo que cambió, así un RUC, DNI o CCI viejo que ya
 *   no pasa la validación (el CCI "099-100-000123456789" del reporte, 18
 *   dígitos) no impide guardar la cuenta bancaria; se avisa junto al campo.
 * - Largos máximos (`LARGOS_PERFIL`) sincronizados con las columnas de
 *   `Backend/src/bovapp/models/business_profile.py` y, en lo que sale en la
 *   preliminar, con el PDF: iguales a "Mis datos de facturación"
 *   (`LARGOS_EMISOR`, que son los de `EmisorActualizar` en
 *   `Backend/src/bovapp/schemas/preliminar.py`).
 * - `apiErrorMessage` muestra el texto en español que manda el backend en un
 *   422 de esta pantalla.
 *
 * Los archivos del backend solo se leen; si no existen (checkout parcial) las
 * pruebas de sincronía se omiten.
 */
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { apiErrorMessage } from "@/lib/api";
import { LARGOS_EMISOR } from "@/lib/preliminares";
import {
  CAMPOS_DEL_EMISOR,
  DIGITOS_CCI,
  FORM_PERFIL_VACIO,
  LARGOS_PERFIL,
  MAX_CARACTERES_CCI,
  avisoDatoGuardado,
  avisosPerfil,
  cambiosPerfil,
  camposCambiados,
  contadorCci,
  errorCampo,
  erroresPerfil,
  limpiarCci,
  mezclarConServidor,
  perfilAForm,
  validarCci,
  validarDigitosExactos,
  type FormPerfil,
} from "@/lib/perfilNegocio";
import type { BusinessProfile } from "@/lib/types";

const MODELO = fileURLToPath(
  new URL("../../Backend/src/bovapp/models/business_profile.py", import.meta.url),
);
const API_PERFIL = fileURLToPath(new URL("../../Backend/src/bovapp/api/business.py", import.meta.url));
const ESQUEMA_PRELIMINAR = fileURLToPath(
  new URL("../../Backend/src/bovapp/schemas/preliminar.py", import.meta.url),
);
const hayBackend = existsSync(MODELO) && existsSync(API_PERFIL) && existsSync(ESQUEMA_PRELIMINAR);

/** Perfil como lo devuelve GET /api/business/profile (datos ficticios). */
function perfil(cambios: Partial<BusinessProfile> = {}): BusinessProfile {
  return {
    razon_social: "TRANSPORTES EJEMPLO E.I.R.L.",
    ruc: "20512345678",
    giro_negocio: null,
    regimen_tributario: "MYPE",
    direccion: "AV. LOS PINOS 123",
    ciudad: "Trujillo",
    provincia: "Trujillo",
    telefono: null,
    email: null,
    rep_primer_nombre: null,
    rep_segundo_nombre: null,
    rep_tercer_nombre: null,
    rep_apellido_paterno: null,
    rep_apellido_materno: null,
    rep_dni: "12345678",
    rep_cargo: null,
    cuenta_bancaria: null,
    cci: null,
    has_logo: false,
    has_letterhead: false,
    letterhead_mime: null,
    nombre_completo_representante: null,
    ...cambios,
  };
}

const CUENTA_LARGA = "BANCO DE EJEMPLO DEL NORTE DEL PERU 0191-12345678-0-89";

describe("CCI", () => {
  it("acepta espacios y guiones y guarda solo los 20 dígitos", () => {
    for (const texto of [
      "00219112345678901234",
      "002-191-123456789012-34",
      "002 191 123456789012 34",
      "  002 - 191 - 123456789012 - 34 ",
    ]) {
      expect(validarCci(texto)).toEqual({ digitos: 20, error: null, valor: "00219112345678901234" });
    }
    expect(limpiarCci("002-191 1234")).toBe("0021911234");
  });

  it("cuenta dígitos, no caracteres: 20 caracteres con dos guiones son 18 dígitos", () => {
    const estado = validarCci("099-100-000123456789");
    expect(estado.digitos).toBe(18);
    expect(estado.valor).toBeNull();
    expect(estado.error).toBe("El CCI debe tener 20 dígitos (tiene 18).");
    expect(contadorCci("099-100-000123456789")).toBe("18/20 dígitos");
  });

  it("con más de 20 dígitos o con letras da el mismo error que el backend", () => {
    expect(validarCci("1".repeat(21)).error).toBe("El CCI debe tener 20 dígitos (tiene 21).");
    expect(validarCci("0021911234567890123A").error).toBe(
      "El CCI solo lleva números (20 dígitos), con o sin espacios o guiones.",
    );
    expect(validarCci("002.191.123456789012.34").error).toMatch(/solo lleva números/);
  });

  it("vacío es válido y borra el valor; solo separadores es un error", () => {
    expect(validarCci("")).toEqual({ digitos: 0, error: null, valor: null });
    expect(validarCci("   ")).toEqual({ digitos: 0, error: null, valor: null });
    for (const texto of ["---", " - "]) {
      expect(validarCci(texto)).toEqual({
        digitos: 0,
        error: "El CCI solo lleva números (20 dígitos), con o sin espacios o guiones.",
        valor: null,
      });
    }
  });

  it("el contador va de 0 a 20 mientras se escribe", () => {
    expect(contadorCci("")).toBe("0/20 dígitos");
    expect(contadorCci("002-191")).toBe("6/20 dígitos");
    expect(contadorCci("00219112345678901234")).toBe("20/20 dígitos");
  });

  it("el campo admite 20 dígitos con todos sus separadores", () => {
    const conGuiones = "0-0-2-1-9-1-1-2-3-4-5-6-7-8-9-0-1-2-3-4";
    expect(conGuiones.length).toBeLessThanOrEqual(MAX_CARACTERES_CCI);
    expect(validarCci(conGuiones).valor).toBe("00219112345678901234");
    expect(DIGITOS_CCI).toBe(20);
  });
});

describe("RUC y DNI", () => {
  it("exigen la cantidad exacta de dígitos con el texto del backend", () => {
    expect(validarDigitosExactos("2051234567", "El RUC", 11)).toBe("El RUC debe tener 11 dígitos (tiene 10).");
    expect(validarDigitosExactos("2051234567A", "El RUC", 11)).toBe("El RUC solo lleva números (11 dígitos).");
    expect(validarDigitosExactos(" 20512345678 ", "El RUC", 11)).toBeNull();
    expect(validarDigitosExactos("", "El DNI", 8)).toBeNull();
  });

  it("errorCampo usa la regla de cada campo", () => {
    expect(errorCampo("ruc", "2051234567")).toBe("El RUC debe tener 11 dígitos (tiene 10).");
    expect(errorCampo("rep_dni", "1234567")).toBe("El DNI debe tener 8 dígitos (tiene 7).");
    expect(errorCampo("cci", "099-100-000123456789")).toBe("El CCI debe tener 20 dígitos (tiene 18).");
    expect(errorCampo("cci", "002-191-123456789012-34")).toBeNull();
  });
});

describe("guardado: solo lo que cambió", () => {
  it("sin cambios no se manda nada", () => {
    const original = perfilAForm(perfil());
    expect(camposCambiados(original, original)).toEqual([]);
    expect(cambiosPerfil(original, original)).toEqual({});
  });

  it("manda solo los campos cambiados, sin espacios y con vacío = null", () => {
    const original = perfilAForm(perfil());
    const form: FormPerfil = {
      ...original,
      cuenta_bancaria: `  ${CUENTA_LARGA} `,
      ciudad: "",
      // Solo espacios de más: no es un cambio.
      razon_social: " TRANSPORTES EJEMPLO E.I.R.L. ",
      cci: "002-191-123456789012-34",
      regimen_tributario: "",
    };
    expect(cambiosPerfil(form, original)).toEqual({
      cuenta_bancaria: CUENTA_LARGA,
      ciudad: null,
      cci: "00219112345678901234",
      regimen_tributario: null,
    });
  });

  it("un CCI viejo inválido guardado no impide guardar la cuenta bancaria (flujo del reporte)", () => {
    const original = perfilAForm(perfil({ cci: "099-100-000123456789" }));
    const form = { ...original, cuenta_bancaria: CUENTA_LARGA };
    expect(erroresPerfil(form, original)).toEqual({});
    expect(cambiosPerfil(form, original)).toEqual({ cuenta_bancaria: CUENTA_LARGA });
    // Se avisa junto al campo, sin bloquear.
    expect(avisosPerfil(form, original)).toEqual({
      cci: "El CCI guardado tiene 18 dígitos y debe tener 20: corrígelo o bórralo.",
    });
  });

  it("si el usuario toca el dato viejo, se valida y el aviso pasa a error", () => {
    const original = perfilAForm(perfil({ cci: "099-100-000123456789" }));
    const mal = { ...original, cci: "099-100-0001234567891" };
    expect(erroresPerfil(mal, original)).toEqual({ cci: "El CCI debe tener 20 dígitos (tiene 19)." });
    expect(avisosPerfil(mal, original)).toEqual({});
    const bien = { ...original, cci: "099-100-00012345678912" };
    expect(erroresPerfil(bien, original)).toEqual({});
    expect(cambiosPerfil(bien, original)).toEqual({ cci: "09910000012345678912" });
    // Borrarlo también vale.
    expect(cambiosPerfil({ ...original, cci: "" }, original)).toEqual({ cci: null });
  });

  it("los errores siguen el orden de la pantalla (RUC, DNI, CCI) y solo de lo cambiado", () => {
    const original = perfilAForm(perfil());
    const form = { ...original, ruc: "2051234567", rep_dni: "1234-567", cci: "---" };
    expect(Object.entries(erroresPerfil(form, original))).toEqual([
      ["ruc", "El RUC debe tener 11 dígitos (tiene 10)."],
      ["rep_dni", "El DNI solo lleva números (8 dígitos)."],
      ["cci", "El CCI solo lleva números (20 dígitos), con o sin espacios o guiones."],
    ]);
  });

  it("avisa de RUC y DNI guardados que no son válidos", () => {
    expect(avisoDatoGuardado("ruc", "2051234567X")).toBe(
      "El RUC guardado tiene caracteres que no son números: corrígelo o bórralo.",
    );
    expect(avisoDatoGuardado("rep_dni", "1234567")).toBe(
      "El DNI guardado tiene 7 dígitos y debe tener 8: corrígelo o bórralo.",
    );
    expect(avisoDatoGuardado("ruc", "20512345678")).toBeNull();
    expect(avisoDatoGuardado("cci", "")).toBeNull();
  });

  it("una recarga del servidor no pisa lo que el usuario cambió", () => {
    const antes = perfilAForm(perfil());
    const form = { ...antes, cuenta_bancaria: CUENTA_LARGA };
    const nuevo = perfilAForm(perfil({ telefono: "944 555 666", cuenta_bancaria: "OTRA" }));
    const mezcla = mezclarConServidor(form, antes, nuevo);
    expect(mezcla.cuenta_bancaria).toBe(CUENTA_LARGA);
    expect(mezcla.telefono).toBe("944 555 666");
    expect(mezclarConServidor(FORM_PERFIL_VACIO, FORM_PERFIL_VACIO, nuevo)).toEqual(nuevo);
  });
});

describe("mensajes del backend", () => {
  it("apiErrorMessage muestra el texto en español del 422", () => {
    const detalle = "Cuenta bancaria: máximo 120 caracteres (tiene 154).";
    const err = new Error(`422 Unprocessable Content: ${JSON.stringify({ detail: detalle })}`);
    expect(apiErrorMessage(err)).toBe(detalle);
    const largo = new Error(
      `422 : ${JSON.stringify({
        detail: "Uno de los datos es demasiado largo para guardarse. Acórtalo e inténtalo de nuevo.",
      })}`,
    );
    expect(apiErrorMessage(largo)).toBe(
      "Uno de los datos es demasiado largo para guardarse. Acórtalo e inténtalo de nuevo.",
    );
  });
});

describe.skipIf(!hayBackend)("sincronía con el backend", () => {
  const modelo = hayBackend ? readFileSync(MODELO, "utf-8") : "";
  const apiPerfil = hayBackend ? readFileSync(API_PERFIL, "utf-8") : "";

  /** Largo de `campo: Mapped[...] = mapped_column(String(n))` en el modelo. */
  function largoColumna(campo: string): number | null {
    const m = new RegExp(`^\\s+${campo}:[^\\n]*mapped_column\\(String\\((\\d+)\\)`, "m").exec(modelo);
    return m ? Number(m[1]) : null;
  }

  it("los campos que salen en la preliminar son los mismos que en el backend", () => {
    const inicio = apiPerfil.indexOf("CAMPOS_DEL_EMISOR = {");
    expect(inicio).toBeGreaterThan(0);
    const cuerpo = apiPerfil.slice(inicio, apiPerfil.indexOf("}", inicio));
    const backend = Object.fromEntries([...cuerpo.matchAll(/"(\w+)": "(\w+)"/g)].map((m) => [m[1], m[2]]));
    expect(backend).toEqual({ ...CAMPOS_DEL_EMISOR });
  });

  it("cada largo de la web es el de su columna y, si sale en la preliminar, el del PDF", () => {
    for (const [campo, largo] of Object.entries(LARGOS_PERFIL)) {
      const columna = largoColumna(campo);
      const emisor = CAMPOS_DEL_EMISOR[campo as keyof typeof CAMPOS_DEL_EMISOR];
      const esperado = emisor
        ? Math.min(columna ?? Infinity, LARGOS_EMISOR[emisor])
        : columna;
      expect({ campo, largo: esperado }).toEqual({ campo, largo });
    }
    expect(largoColumna("cuenta_bancaria")).toBe(120);
    expect(largoColumna("cci")).toBe(DIGITOS_CCI);
    // `direccion` es TEXT: su tope es solo el del PDF.
    expect(/^\s+direccion:[^\n]*mapped_column\(Text\)/m.test(modelo)).toBe(true);
  });

  it("los topes de 'Mis datos de facturación' son los de EmisorActualizar", () => {
    const fuente = readFileSync(ESQUEMA_PRELIMINAR, "utf-8");
    const inicio = fuente.indexOf("class EmisorActualizar(");
    const cuerpo = fuente.slice(inicio, fuente.indexOf("\nclass ", inicio + 1));
    const backend = Object.fromEntries(
      [...cuerpo.matchAll(/(\w+): str \| None = Field\(\s*default=None, max_length=(\d+)/g)].map(
        (m) => [m[1], Number(m[2])],
      ),
    );
    expect(backend).toEqual({ ...LARGOS_EMISOR });
  });
});

describe("Mis datos de facturación frente a Mi empresa", () => {
  it("lo que comparten admite exactamente lo mismo en las dos pantallas", () => {
    for (const [campoPerfil, campoEmisor] of Object.entries(CAMPOS_DEL_EMISOR)) {
      expect({ campoPerfil, largo: LARGOS_PERFIL[campoPerfil as keyof typeof CAMPOS_DEL_EMISOR] }).toEqual({
        campoPerfil,
        largo: LARGOS_EMISOR[campoEmisor],
      });
    }
  });
});
