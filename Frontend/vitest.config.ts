/**
 * Configuración de Vitest para las pruebas unitarias de la web.
 *
 * - Las pruebas viven en `tests/` (fuera de `src/`), así el build de
 *   producción (`tsc -b && vite build`) no las compila.
 * - Entorno "node": solo se prueban funciones puras y el cliente HTTP con
 *   `fetch` simulado; no se renderiza React ni se usa DOM.
 * - Zona horaria fija (America/Lima, la de los usuarios de BovApp) para que
 *   las fechas locales sean deterministas en cualquier máquina.
 */
import { defineConfig } from "vitest/config";
import { fileURLToPath, URL } from "node:url";

process.env.TZ = "America/Lima";

export default defineConfig({
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  test: {
    environment: "node",
    include: ["tests/**/*.test.{ts,tsx}"],
    restoreMocks: true,
    unstubEnvs: true,
    unstubGlobals: true,
  },
});
