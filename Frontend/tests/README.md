# Pruebas de la web

**Proyecto:** BovApp, sistema de gestión de flota de buses con asistente de voz
**Autor:** Fabricio Obando Gamboa
**Versión del documento:** 1.0, septiembre de 2026

---

Pruebas unitarias de la aplicación web con Vitest: 243 pruebas sobre funciones puras y el cliente HTTP, sin red, sin DOM y sin renderizar React. El detalle, el último resultado y los defectos detectados están en [Pruebas y aseguramiento de la calidad](../../documentacion/13-pruebas-y-calidad.md).

## Estructura

```text
Frontend/
├── vitest.config.ts               Entorno node, alias @ -> src, zona horaria America/Lima
└── tests/
    ├── tsconfig.json              Solo para revisar los tipos de las pruebas
    ├── format.test.ts             Montos, meses, calendario y períodos del dashboard (src/lib/format.ts)
    ├── documentsShared.test.ts    Vencimientos, fechas, tamaños e iconos de Documentos
    ├── invoicesShared.test.ts     Reparto entre buses, etiquetas y fechas de Facturas
    ├── catalogs.test.ts           Categorías, alcances y colores de bus frente al backend; gráfico por categoría
    ├── authState.test.ts          Token CSRF (cookie bov_csrf) y aviso de sesión caída
    ├── apiClient.test.ts          Cliente HTTP con fetch simulado: CSRF, 401, 409, 500, subidas y query strings
    ├── apiBase.test.ts            URL del WebSocket según VITE_API_URL
    ├── chatAttachments.test.ts    Tipo de adjunto sugerido en el chat de Sia
    ├── preliminares.test.ts       Facturación: semanas ISO, montos como texto, RUC, armado de la solicitud, errores visibles, usar como base y API
    └── perfilNegocio.test.ts      Mi empresa: CCI de 20 dígitos con guiones, RUC y DNI, guardado de solo lo cambiado, 422 en español y largos frente al backend
```

Las pruebas viven fuera de `src/`, así que el build de producción (`tsc -b && vite build`) no las compila.

## Cómo ejecutar

Desde la carpeta `Frontend` (los comandos son iguales en Git Bash y en PowerShell):

```bash
npm install                                # una sola vez
npm test                                   # vitest run: toda la suite
npx vitest                                 # modo observación
npx vitest run tests/format.test.ts        # un archivo
npx tsc --noEmit -p tests/tsconfig.json    # revisar los tipos de las pruebas
```

Resultado esperado: todas las pruebas en verde. Las marcadas con `it.fails` reproducen defectos conocidos y pasan mientras el defecto exista.

## Reglas para agregar pruebas

- **Deterministas.** Fechas fijas o reloj congelado con `vi.useFakeTimers()` y `vi.setSystemTime()`. La zona horaria la fija `vitest.config.ts`.
- **Sin red.** `fetch`, `document` y las variables de entorno se simulan con `vi.stubGlobal` y `vi.stubEnv`; la configuración los restaura después de cada prueba.
- **Sincronía con el backend.** Las pruebas de catálogos leen, sin modificarlos, archivos de `Backend/src`; si no existen, se omiten.
- **Defectos.** Si una prueba revela un defecto, no se debilita: se escribe con `it.fails(...)` y la aserción correcta, y se documenta en [Pruebas y aseguramiento de la calidad](../../documentacion/13-pruebas-y-calidad.md). Al corregir el defecto, la prueba falla y hay que convertirla en `it(...)`.
- **Idioma.** Nombres de pruebas y comentarios en español neutro; cada archivo empieza con un comentario que explica qué cubre.
