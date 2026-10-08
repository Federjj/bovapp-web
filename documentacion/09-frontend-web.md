# Documentación técnica del frontend web

**Proyecto:** BovApp, sistema de gestión de flota de buses con asistente de voz
**Autor:** Fabricio Obando Gamboa
**Versión del documento:** 1.0, septiembre de 2026

---

## 1. Propósito y alcance

Este documento describe el cliente web de BovApp, ubicado en la carpeta [Frontend/](../Frontend/). Cubre la estructura del código fuente, el enrutamiento, cada página, la capa de acceso a la API, la gestión de sesión, los tipos compartidos, el estado del servidor con React Query, los componentes por dominio, el chat del asistente Sia, el visor de presentaciones compartidas, el design system y el proceso de build y despliegue.

Consideraciones sobre la fuente de la información:

- La descripción corresponde al estado del código al 28 de septiembre de 2026 (rama `main`). El árbol de trabajo contiene cambios aún no confirmados en 15 archivos del frontend (484 líneas añadidas y 34 eliminadas). El más relevante es la reclasificación de archivos entre Facturas y Documentos (funciones `moveDocumentToInvoices` y `moveInvoiceToDocuments`, ver secciones 7 y 12.5); se documenta como funcionalidad presente porque ya está en el código.
- La pantalla "Facturación" (preliminares de factura, secciones 6.11 y 12.8), agregada el 7 de octubre de 2026, se describe con el código de esa fecha.
- Los demás temas se tratan con detalle en otros documentos, que este enlaza: [Stack tecnológico](02-stack-tecnologico.md), [Arquitectura del sistema](03-arquitectura.md), [Patrones de diseño](04-patrones-de-diseno.md), [Referencia de la API](07-referencia-api.md), [Asistente Sia](08-asistente-sia.md) y [Despliegue y operación](12-despliegue-y-operacion.md).

---

## 2. Resumen técnico

| Aspecto | Valor |
|---|---|
| Tipo de aplicación | SPA (Single Page Application) sin renderizado en servidor |
| Lenguaje | TypeScript en modo `strict` |
| Biblioteca de interfaz | React 18 con `React.StrictMode` |
| Herramienta de build | Vite 5 |
| Enrutamiento | React Router 6 (`BrowserRouter`) |
| Estado del servidor | TanStack React Query 5 |
| Estado de cliente | `useState` local y tres contextos de React; no se usa Redux, Zustand ni otro almacén global |
| Estilos | Tailwind CSS 3 sobre variables CSS propias (tokens) |
| Animación | Framer Motion 12 |
| Gráficos | Recharts 3 |
| Iconos | Lucide React |
| Markdown | `react-markdown` con `remark-gfm` (respuestas de Sia e informes de IA) |
| Comunicación | `fetch` nativo para HTTP y `WebSocket` nativo para chat y dictado |
| Tamaño | 86 archivos `.ts`/`.tsx` en `src/`, unas 26 900 líneas incluyendo CSS |
| Idioma de la interfaz | Español neutro con tratamiento de "tú" |
| Pruebas y linting | No hay framework de pruebas ni ESLint/Prettier declarados en [package.json](../Frontend/package.json) |
| Despliegue | Vercel (archivos estáticos y reescritura de `/api`) |

No se utiliza ninguna biblioteca de componentes (los componentes se construyen a mano con Tailwind), ni bibliotecas de formularios, de fechas (se usa `Date` con `toLocaleDateString("es-PE")`) o de internacionalización.

### 2.1 Dependencias

Versiones declaradas en [package.json](../Frontend/package.json) y resueltas en [package-lock.json](../Frontend/package-lock.json):

| Paquete | Declarada | Resuelta | Uso |
|---|---|---|---|
| `react`, `react-dom` | ^18.3.1 | 18.3.1 | Interfaz |
| `react-router-dom` | ^6.28.0 | 6.30.3 | Rutas, `NavLink`, `useSearchParams` |
| `@tanstack/react-query` | ^5.62.0 | 5.100.10 | Caché del estado del servidor |
| `framer-motion` | ^12.38.0 | 12.38.0 | Transiciones de página, modales, indicadores |
| `lucide-react` | ^0.460.0 | 0.460.0 | Iconografía |
| `recharts` | ^3.8.1 | 3.8.1 | Gráficos del dashboard |
| `react-markdown` | ^10.1.0 | 10.1.0 | Render de markdown |
| `remark-gfm` | ^4.0.1 | 4.0.1 | Tablas y tachado GFM |
| `vite` (dev) | ^5.4.11 | 5.4.21 | Servidor de desarrollo y build |
| `@vitejs/plugin-react` (dev) | ^4.3.4 | 4.7.0 | Soporte de JSX y Fast Refresh |
| `typescript` (dev) | ^5.6.3 | 5.9.3 | Verificación de tipos |
| `tailwindcss` (dev) | ^3.4.15 | 3.4.19 | Utilidades CSS |
| `postcss`, `autoprefixer` (dev) | ^8.4.49, ^10.4.20 | 8.5.14, 10.5.0 | Procesado CSS |

La justificación de cada elección se encuentra en [Stack tecnológico](02-stack-tecnologico.md).

---

## 3. Estructura del proyecto

```text
Frontend/
├── index.html                 Documento raíz; script anti-parpadeo de tema
├── package.json               Scripts y dependencias
├── vite.config.ts             Alias @, puerto 5173, proxy /api
├── tailwind.config.ts         Extensión del tema sobre variables CSS
├── postcss.config.js          tailwindcss + autoprefixer
├── tsconfig.json              Referencias a tsconfig.app.json y tsconfig.node.json
├── vercel.json                Reescrituras de producción
├── public/
│   └── worklets/pcm-recorder-processor.js   AudioWorklet del dictado por voz
├── template/                  Design system de referencia (no se compila)
└── src/
    ├── main.tsx               Punto de entrada: QueryClient + BrowserRouter
    ├── App.tsx                Proveedores y tabla de rutas
    ├── vite-env.d.ts          Referencia a los tipos de vite/client
    ├── styles/
    │   ├── tokens.css         Tokens de color, sombras, glass, fuentes
    │   └── index.css          Base, utilidades y animaciones
    ├── lib/                   Infraestructura sin interfaz
    │   ├── api.ts             Cliente HTTP y objeto api (93 funciones)
    │   ├── apiBase.ts         Construcción de URLs de WebSocket
    │   ├── authState.ts       Singleton de CSRF y callback de 401
    │   ├── types.ts           Tipos del dominio y de la API
    │   ├── useAuth.tsx        AuthProvider y useAuth
    │   ├── useTheme.tsx       ThemeProvider (tema y tono cálido)
    │   ├── useSidebarPin.tsx  Contexto de la barra lateral
    │   ├── useChat.ts         WebSocket del chat de Sia
    │   ├── useStt.ts          Dictado por voz (micrófono + WebSocket)
    │   ├── useTts.ts          Reproducción de la voz de Sia
    │   ├── useFileDrop.ts     Arrastrar y soltar archivos
    │   ├── useLongPress.tsx   Pulsación larga y clic derecho
    │   ├── useMediaQuery.tsx  Consultas de medios y preferencias
    │   ├── format.ts          Formato de soles, fechas y periodos
    │   ├── perfilNegocio.ts   Largos y validación de Mi empresa (RUC, DNI, CCI)
    │   └── busColors.ts       Paleta de colores de buses
    ├── pages/                 Una página por ruta (10 archivos)
    └── components/
        ├── (raíz)             Layout, Sidebar, TopBar, SiaFab, SiaOrb, ui.tsx, etc.
        ├── buses/             2 archivos
        ├── calendar/          5 archivos
        ├── chat/              8 archivos
        ├── dashboard/         10 archivos
        ├── documents/         10 archivos
        ├── gastos/            2 archivos
        └── invoices/          12 archivos
```

Todas las importaciones internas usan el alias `@` que apunta a `src/`, definido en [vite.config.ts](../Frontend/vite.config.ts) y en `paths` de [tsconfig.app.json](../Frontend/tsconfig.app.json).

---

## 4. Arranque de la aplicación

### 4.1 Documento HTML

[index.html](../Frontend/index.html) declara `lang="es"`, el título `bovApp` y como favicon `/template/assets/logo-mark.svg`. Antes de cargar React ejecuta un script en línea que lee `localStorage` (`bov_theme` y `bov_warmth`) y aplica las clases `dark` y `warmth-<nivel>` al elemento `<html>`. Así el primer pintado ya usa el tema correcto y no se produce un destello de tema claro antes del oscuro. El script está envuelto en `try/catch` para tolerar navegadores sin acceso a `localStorage`.

### 4.2 Punto de entrada

[main.tsx](../Frontend/src/main.tsx) crea un único `QueryClient` con estas opciones por defecto:

```ts
const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 30_000, refetchOnWindowFocus: false },
  },
});
```

y monta la aplicación dentro de `React.StrictMode`, `QueryClientProvider` y `BrowserRouter`. También importa [index.css](../Frontend/src/styles/index.css), que a su vez importa [tokens.css](../Frontend/src/styles/tokens.css).

### 4.3 Árbol de proveedores

```mermaid
flowchart TD
    A["React.StrictMode"] --> B["QueryClientProvider"]
    B --> C["BrowserRouter"]
    C --> D["ThemeProvider"]
    D --> E["AuthProvider"]
    E --> F["Routes"]
    F --> G["/login: LoginPage"]
    F --> H["ProtectedRoute"]
    H --> I["AppLayout"]
    I --> J["SidebarPinProvider"]
    J --> K["Sidebar"]
    J --> L["Outlet con la página activa"]
    J --> M["SiaFab"]
```

`ThemeProvider` y `AuthProvider` se declaran en [App.tsx](../Frontend/src/App.tsx); `SidebarPinProvider` vive dentro de [AppLayout.tsx](../Frontend/src/components/AppLayout.tsx), porque solo tiene sentido en las páginas autenticadas.

---

## 5. Enrutamiento y navegación

### 5.1 Tabla de rutas

Definida en [App.tsx](../Frontend/src/App.tsx). Todas las páginas se importan de forma estática: no hay carga diferida ni división de código.

| Ruta | Página | Protegida | Etiqueta en la barra lateral |
|---|---|---|---|
| `/login` | `LoginPage` | No | (no aparece) |
| `/` | Redirección a `/calendar` | Sí | |
| `/calendar` | `CalendarPage` | Sí | Calendario |
| `/dashboard` | `DashboardPage` | Sí | Resumen |
| `/gastos` | `GastosPage` | Sí | Gastos |
| `/invoices` | `InvoicesPage` | Sí | Facturas |
| `/facturacion` | `FacturacionPage` (acepta `?tab=clientes`, `?tab=emisor` y `?nueva=<id>`) | Sí | Facturación |
| `/facturacion/nueva` | `NuevaPreliminarPage` (acepta `?base=<id>`) | Sí | (no aparece; se abre desde Facturación) |
| `/documents` | `DocumentsPage` | Sí | Documentos |
| `/notifications` | `NotificationsPage` | Sí | Notificaciones |
| `/buses` | `BusesPage` | Sí | Buses |
| `/chat` | `ChatPage` (acepta `?q=<pregunta>`) | Sí | Asistente |
| `/business` | `BusinessProfilePage` | Sí | Mi empresa |
| `*` | Redirección a `/calendar` | Sí | |

Las rutas protegidas cuelgan de una ruta de layout sin `path` cuyo elemento es `<ProtectedRoute><AppLayout/></ProtectedRoute>`; cada página se renderiza en el `<Outlet>` del layout. No existen rutas con parámetros: por ejemplo, no hay `/documents/:id`, por lo que no es posible enlazar directamente un documento concreto. El visor público de presentaciones no es una ruta de la SPA (ver sección 14.3).

### 5.2 Guardia de rutas

[ProtectedRoute.tsx](../Frontend/src/components/ProtectedRoute.tsx) consulta `useAuth()`:

- Mientras `isLoading` es verdadero (validación inicial de la sesión), muestra un indicador de carga a pantalla completa.
- Si no hay usuario, redirige a `/login` con `state={{ from: location }}` para volver a la página original tras iniciar sesión.
- En otro caso, renderiza sus hijos.

### 5.3 Layout

[AppLayout.tsx](../Frontend/src/components/AppLayout.tsx) compone la estructura común:

- Contenedor de altura `h-dvh` (altura dinámica del viewport, para que en móviles el contenido no quede oculto tras la barra del navegador) con el fondo ambiental `ambient-mesh`.
- `Sidebar` en posición fija. El `<main>` reserva un relleno izquierdo (`padding-left`) de 240 px si la barra está fijada y de 64 px si no; la expansión por hover no desplaza el contenido, la barra crece por encima.
- Transición entre páginas con `AnimatePresence mode="wait"` y un `motion.div` cuya clave es la ruta: desvanecimiento con desplazamiento vertical de 4 px en 0,2 s, o solo desvanecimiento de 0,12 s si el usuario prefiere movimiento reducido.
- `SiaFab`, el botón flotante global del asistente (sección 13.7).

### 5.4 Barra lateral

[Sidebar.tsx](../Frontend/src/components/Sidebar.tsx) muestra diez entradas en este orden: Resumen, Calendario, Gastos, Facturas, Facturación, Asistente, Documentos, Notificaciones, Buses y Mi empresa. Cada una usa un icono de Lucide (Facturación usa `ScrollText`), salvo Asistente, que usa el avatar animado `SiaOrb`.

- Ancho animado entre 64 y 240 px, superficie `glass-tinted`, capa `z-30`.
- Indicador de la página activa: una píldora de color de marca que se desliza entre entradas mediante `layoutId="sidebar-active-pill"`.
- Insignia de avisos no leídos en Notificaciones, alimentada por la consulta `["notification-counts"]` con sondeo cada 60 s; muestra "99+" por encima de 99.
- Pie con `FeelingMenu` (tema y tono cálido) y la tarjeta del usuario. Expandida, abre un menú con "Cerrar sesión"; colapsada, el clic cierra la sesión directamente. Si el usuario es superadministrador se muestra un icono `ShieldCheck`.

El estado de la barra se gestiona en [useSidebarPin.tsx](../Frontend/src/lib/useSidebarPin.tsx): `pinned` se persiste en `localStorage` (`bov_sidebar_pinned`, por defecto fijada) y `hovered` es temporal, con retardos de 120 ms al entrar y 80 ms al salir. En dispositivos cuyo puntero principal es táctil (`(hover: none)`) la barra permanece siempre colapsada.

### 5.5 Otras piezas de navegación y presentación

| Componente | Función |
|---|---|
| [TopBar.tsx](../Frontend/src/components/TopBar.tsx) | Cabecera de página con `eyebrow` opcional, título (24 px en móvil, 32 px desde `sm`) y zona de acciones que pasa a otra fila en pantallas estrechas |
| [FeelingMenu.tsx](../Frontend/src/components/FeelingMenu.tsx) | Ventana emergente (portal, 268 px de ancho) con modo Claro, Oscuro o Sistema y tono cálido Off, Suave, Medio o Fuerte; se cierra con clic fuera o Esc |
| [Tooltip.tsx](../Frontend/src/components/Tooltip.tsx) | Tooltip propio en portal (`z-[200]`), retardo de 350 ms; en dispositivos táctiles no se muestra |
| [SiaOrb.tsx](../Frontend/src/components/SiaOrb.tsx) | Identidad visual de Sia: esfera de cuatro capas CSS con un anillo cónico que gira; admite `size` (24 por defecto) y `paused`, y respeta el movimiento reducido |
| [ui.tsx](../Frontend/src/components/ui.tsx) | Primitivas reutilizables (sección 12.1) |

---

## 6. Páginas

Cada página está en [src/pages/](../Frontend/src/pages/). A continuación se resume su propósito, sus componentes principales y los datos que consume.

### 6.1 Calendario (`/calendar`)

[CalendarPage.tsx](../Frontend/src/pages/CalendarPage.tsx) es la página inicial y el núcleo del reemplazo de la hoja de cálculo que se usaba antes: muestra, para un bus y un mes, qué días trabajó, sus gastos e ingresos extra y los totales.

- Estado local: año y mes visibles, bus activo (por defecto el primero), día seleccionado y fecha abierta en el detalle, que puede pertenecer a otro mes.
- Consultas: `["buses"]` y `["calendar", busId, year, month]` con `placeholderData: keepPreviousData`, de modo que al cambiar de mes se conserva la vista anterior con opacidad reducida mientras llega la nueva.
- Cabecera con navegación por año y por mes, botón "Hoy", botón "Tarifa" (abre `TarifaModal`) y "Descargar informe" (abre `DownloadReportModal`).
- `BusTabs`: selector de bus con el color propio de cada bus y, a su lado, el conteo de días trabajados y no trabajados del bus y mes activos.
- `MonthlyRateBanner`: tarifa oficial del mes.
- Rejilla mensual de lunes a domingo. Cada celda muestra una franja verde o roja según el día se haya marcado como trabajado o no, marcas de agua de combustible y de sueldo o adelanto, y contadores de gastos e ingresos extra. Los días de relleno de meses vecinos abren su detalle sin mover el calendario.
- `TotalsBar`: leyenda de estados e importes de ingresos, gastos y ganancia del mes.
- `MonthNotesPanel` y `DailyNotesList` bajo la rejilla.
- `DayDetail`: panel lateral de 400 px en escritorio y panel superpuesto en móvil (sección 12.2).

### 6.2 Resumen (`/dashboard`)

[DashboardPage.tsx](../Frontend/src/pages/DashboardPage.tsx) presenta indicadores financieros de la flota para un periodo y un conjunto de buses.

- Filtro (`FilterBar`): periodos predefinidos (Este mes, Mes pasado, Últimos 3 meses, Últimos 6 meses, Este año), rango personalizado y selección de buses (lista vacía significa todos).
- Cuatro `KpiCard`: Ganancia bruta, Gastos, Ganancia líquida y Días trabajados. Cada una muestra la variación porcentual frente al periodo anterior de igual duración (calculado con `previousPeriod`) y una línea de tendencia de 12 meses. En Gastos la variación se invierte, porque una bajada es positiva.
- Secciones: `BusRanking`, `ExpensesBreakdown` (al hacer clic abre `ExpensesDrillDownModal`), `TrendChart`, `BudgetProjection` (horizonte de 1, 3 o 6 meses), `CajaChicaWidget` (reserva para 1, 2, 3, 6 o 12 meses), `YearOverYearChart` y `AiInsightsSection`.
- Seis consultas propias más tres de análisis por IA (sección 10.2).

### 6.3 Gastos (`/gastos`)

[GastosPage.tsx](../Frontend/src/pages/GastosPage.tsx) lista los gastos con filtros (`GastoFilters`: texto libre, alcance, buses, categoría, fechas, importes y existencia de factura) y muestra la cantidad, el total y cuántos tienen factura.

- Cada fila (`GastoRow`) indica el alcance con una franja y una insignia (`SCOPE_META`), el bus o el reparto entre buses, la categoría y el importe.
- Desde cada fila se puede ver la factura vinculada (abre `InvoiceDetailModal` sin descartar borradores al cerrar) o subir una nueva mediante selector de archivo o arrastrando el archivo sobre la fila. Si el archivo es un duplicado exacto se abre `InvoiceDuplicateDialog`.
- La página no crea, edita ni elimina gastos directamente: esas operaciones se realizan desde el detalle del día o desde la factura vinculada.

### 6.4 Facturas (`/invoices`)

[InvoicesPage.tsx](../Frontend/src/pages/InvoicesPage.tsx) gestiona los comprobantes procesados por OCR.

- Subida mediante el botón "Subir factura" (el selector de archivos se limita con su atributo `accept`) o arrastrando el archivo sobre la página. En el arrastre, que ignora `accept`, se valida el tipo en el cliente (imágenes, incluidas JPG, PNG, WebP, HEIC, HEIF, BMP y GIF, además de PDF y XML); si no es válido se muestra un aviso.
- El backend ejecuta el OCR. Si detecta un duplicado exacto se abre `InvoiceDuplicateDialog`; en otro caso se abre `InvoiceDetailModal` con las pistas del OCR (categoría sugerida, notas y advertencias) y los posibles duplicados.
- Listado con `InvoiceFilters` (tipo, bus, fecha de la factura, fecha de subida e importes), tarjetas `InvoiceCard` y totales de gastos e ingresos del listado.
- Una factura recién subida es un borrador (`guardada=false`). Si se cierra su detalle sin guardarla desde esta página, se elimina (`discardDraftOnClose` es verdadero por defecto).

### 6.5 Documentos (`/documents`)

[DocumentsPage.tsx](../Frontend/src/pages/DocumentsPage.tsx) implementa la biblioteca de documentos con carpetas anidadas.

- Distribución en dos zonas: `FolderTree` (columna `w-64` en escritorio, es decir 16 rem, unos 248 px con la base de 15,5 px; panel deslizante `w-72` en móvil) y la zona principal con migas de pan, subcarpetas (`FolderCard`) y documentos (`DocumentCard`).
- Filtros: texto, extensión, buses, alcance, vencimiento (todos, vencidos o próximos 45 días) y la casilla de búsqueda global. Sin filtros se muestra la carpeta actual; con filtros se filtra dentro de la carpeta seleccionada (o en toda la biblioteca si se está en la raíz), salvo que la búsqueda global esté activa. La ventana de 45 días coincide con la de los avisos de vencimiento y se calcula con fechas locales.
- Menú contextual por pulsación larga o clic derecho (renombrar con `RenameDialog`, eliminar con `DeleteFolderDialog` o confirmación).
- Arrastrar un archivo sobre la página abre `UploadDocumentModal` con el archivo cargado.
- El detalle se abre en `DocumentDetailModal` (sección 12.6).

### 6.6 Notificaciones (`/notifications`)

[NotificationsPage.tsx](../Frontend/src/pages/NotificationsPage.tsx) lista hasta 200 avisos agrupados por severidad: `error` (Crítico), `warn` (Atención) e `info` (Info).

- 800 ms después de entrar, si hay avisos no leídos, se marcan todos como leídos.
- Acciones: descartar (archivar) un aviso, mostrar u ocultar las archivadas y el botón "Actualizar" de la cabecera, que invoca `POST /api/notifications/reconcile`.
- El botón "Ver (nombre del documento) en la biblioteca" navega a `/documents` sin seleccionar el documento concreto.
- Los únicos tipos de aviso definidos son `document_expiring_soon` y `document_expired`.

### 6.7 Buses (`/buses`)

[BusesPage.tsx](../Frontend/src/pages/BusesPage.tsx) muestra una tabla (desde `md`) o tarjetas (móvil) con alias, placa, modelo y color. `BusModal` crea o edita un bus: placa, alias, modelo, color de la paleta y parámetros del sueldo del chofer (sueldo diario y monto por viaje; vacíos significan usar los valores por defecto). `DeleteBusDialog` advierte que se eliminarán las tarifas históricas, los registros diarios y los gastos e ingresos extra del bus.

### 6.8 Asistente (`/chat`)

[ChatPage.tsx](../Frontend/src/pages/ChatPage.tsx) es la interfaz completa del asistente Sia. Se describe en la sección 13.

### 6.9 Mi empresa (`/business`)

[BusinessProfilePage.tsx](../Frontend/src/pages/BusinessProfilePage.tsx) edita los datos de la empresa que Sia usa en los documentos formales con membrete: razón social, RUC, giro, régimen tributario, dirección, contacto, representante legal y datos bancarios.

- Validaciones en el cliente, con las reglas y los mensajes del backend ([perfilNegocio.ts](../Frontend/src/lib/perfilNegocio.ts)): RUC de 11 dígitos, DNI de 8 y CCI de 20 dígitos. El CCI acepta espacios y guiones, muestra un contador ("18/20 dígitos", en rojo cuando ya no puede ser válido) y se envía solo con los dígitos.
- Los errores se muestran debajo de cada campo: al pulsar "Guardar cambios" (el de arriba o el de abajo) con un error, el campo se marca en rojo (`aria-invalid`), el mensaje queda debajo y el foco va al primer campo con error, que se trae a la vista. El aviso de arriba queda para los errores del servidor y también se trae a la vista.
- El guardado manda solo lo que cambió respecto de lo último que llegó del servidor (`cambiosPerfil`), y solo eso se valida. Un RUC, DNI o CCI guardado que ya no pasa la validación (la anterior aceptaba, por ejemplo, el CCI "099-100-000123456789", de 18 dígitos) no impide guardar lo demás: se avisa junto al campo ("El CCI guardado tiene 18 dígitos y debe tener 20: corrígelo o bórralo."). Una recarga del perfil (al volver a la pestaña o al subir el logo) no pisa lo que el usuario cambió y aún no guardó.
- Cada campo de texto tiene `maxLength` igual al límite del backend (`LARGOS_PERFIL`: el largo de su columna y, en razón social, dirección, ciudad y provincia, lo que entra en el PDF de la preliminar, igual que en "Mis datos de facturación"). La cuenta bancaria ("Banco y número de cuenta, hasta 120 caracteres") va en la sección "Datos bancarios" junto al CCI.
- Guardado con `PUT /api/business/profile` y confirmación visual "Guardado" durante 2,5 s. Si el backend responde un error, el aviso muestra su texto en español con `apiErrorMessage` (por ejemplo, "Cuenta bancaria: máximo 120 caracteres (tiene 154).").
- Subida y eliminación del logo (PNG, JPEG, SVG o WebP, con vista previa en `<img>`) y de la hoja membretada (PDF o DOCX, hasta 5 MB según el texto de la interfaz, con un enlace "ver / descargar").
- Anillo `CompletenessRing` con el porcentaje de completitud del perfil.

### 6.10 Inicio de sesión (`/login`)

[LoginPage.tsx](../Frontend/src/pages/LoginPage.tsx) pide correo y contraseña (con opción de mostrarla) y ofrece la casilla "Mantener sesión iniciada (30 días)". Tras iniciar sesión navega a la página de origen o a `/`. No hay registro ni recuperación de contraseña: la página indica que solo se admiten cuentas creadas por el administrador.

### 6.11 Facturación (`/facturacion` y `/facturacion/nueva`)

Módulo para armar las **preliminares de factura**: la pre-factura que el cliente aprueba antes de emitir la factura electrónica en el portal SUNAT SOL. La factura real no se emite en BovApp; cuando la emisión pase a otro sistema, en este módulo irán también las facturas emitidas. No se debe confundir con "Facturas" (`/invoices`, sección 6.4), que son los comprobantes de gastos e ingresos leídos con OCR. Las reglas de negocio están en [Preliminares de factura](16-preliminares-de-factura.md) y los endpoints, en [Referencia de la API](07-referencia-api.md), sección 3.28.

Regla principal: la web **nunca calcula montos**. El IGV, el importe total, la detracción, el neto pendiente, las cuotas y el total en letras los devuelve el backend (`/calcular` o `/desde-calendario` con `solo_calculo`) y la web solo los muestra. Los formatos de [preliminares.ts](../Frontend/src/lib/preliminares.ts) trabajan sobre el texto decimal que manda el backend ("16380.00" pasa a "S/ 16,380.00") sin convertirlo a número de coma flotante. Lo único que se calcula en el navegador son fechas: las semanas ISO para elegir el rango.

[FacturacionPage.tsx](../Frontend/src/pages/FacturacionPage.tsx) tiene el título "Preliminares de factura", el botón principal "Nueva preliminar" y tres pestañas (`role="tablist"`, navegables con las flechas; la pestaña va en la URL como `?tab=`):

| Pestaña | Contenido |
|---|---|
| Preliminares (por defecto) | `HistorialTab`: número interno (P-0001), fecha de emisión, origen (calendario, a mano o Sia), formato si es "Como la factura", cliente, resumen (tipo y semanas leídos de la descripción, o su inicio) e importe total. Acciones: "Abrir" (PDF en otra pestaña, `?inline=true`), "Descargar" y "Usar como base". Páginas de 50 con "Ver más". Con `?nueva=<id>` resalta la preliminar recién generada y muestra un aviso con su PDF. Si no hay ninguna, un estado vacío con "Nueva preliminar" |
| Clientes | `ClientesTab`: tarjetas con RUC, razón social, dirección, plazo (el mismo día del mes siguiente o N días, y el de viajes internos si es otro) y detracción (automática si el total pasa de S/ 700, siempre o nunca). Alta y edición en `ClienteModal`; borrado con confirmación ("las preliminares que ya generaste conservan sus datos") |
| Mis datos de facturación (en celular, "Mis datos") | `EmisorTab`: todos los campos de `PUT /api/preliminares/emisor` (razón social, RUC, dirección, urbanización, departamento, provincia, distrito, establecimiento y cuenta de detracciones del Banco de la Nación) precargados con `GET /emisor` (se vuelve a leer al abrir la pestaña, sin pisar lo que el usuario ya escribió), una vista de "Así sale en la preliminar" y el aviso de que la razón social, el RUC, la dirección, la provincia y el distrito son los mismos de "Mi empresa". Al guardar manda solo los campos que cambiaron (`PUT /emisor` es un parche), para no borrar lo que se guardó en "Mi empresa" mientras tanto |

Si al emisor le faltan datos (`faltantes`), las pestañas Preliminares y Clientes y el formulario muestran un aviso con el botón "Completar mis datos", que lleva a `?tab=emisor`; la pestaña tiene además un punto de aviso.

**Formulario** ([NuevaPreliminarPage.tsx](../Frontend/src/pages/NuevaPreliminarPage.tsx)). Es una página propia para que funcione igual en el celular y para que el botón "atrás" del navegador vuelva al historial. En escritorio son dos columnas (los pasos y, a la derecha, el resumen fijo al desplazarse); en celular, una sola columna con el resumen al final.

1. **Cliente**: lista de clientes guardados (`<select>`) y "Nuevo cliente", que abre `ClienteModal` y deja elegido el cliente creado. Debajo se ven su dirección, su plazo y su detracción.
2. **Qué se cobra**: "Desde el calendario" o "Escribir a mano".
   - Desde el calendario (`FormCalendario`): tipo (viajes principales o internos); rango por semanas (tarjetas de las últimas ocho semanas ISO con sus fechas, varias a la vez; "Otra semana" con número y año para semanas más antiguas; y, plegado, "Fijar el inicio o el fin a mano", por ejemplo para el domingo que el cliente paga con la semana siguiente) o por fechas; buses (todos por defecto, o elegir); en internos, la lista de ingresos extra incluidos con casillas para quitar los que no son del cliente (los quitados siguen visibles, tachados); monto corregido opcional (el resumen muestra el del calendario y el aviso del backend con la diferencia); y la descripción, que arma el backend y se puede editar ("Escrita a mano", con "Usar la automática" para volver).
   - A mano (`FormItems`): ítems con descripción, cantidad, unidad y valor unitario sin IGV; agregar y quitar filas. El valor de venta de cada línea se muestra cuando el resumen está al día.
3. **Condiciones**: fecha de emisión (hoy por defecto), forma de pago (crédito o contado), vencimiento (según el cliente, el mismo día del mes siguiente, a N días o en una fecha fija; solo al crédito), detracción (según el cliente, sí o no), observación (hasta 500 caracteres) y formato del PDF ("Preliminar SUNAT" por defecto o "Como la factura").

`armarSolicitud` ([preliminares.ts](../Frontend/src/lib/preliminares.ts)) valida el formulario (cliente, semanas seguidas y como mucho seis, fechas, buses, montos con punto decimal y dos decimales como máximo, días de 1 a 365, vencimiento posterior a la emisión) y arma la solicitud con solo los campos que aplican: por ejemplo, "según el cliente" no manda `dias_credito`, "el mismo día del mes siguiente" manda `dias_credito: null` y en viajes principales nunca se manda `excluir_ingresos`. Con errores no se pide nada al backend y el resumen dice qué falta. Junto al campo, el error de un campo obligatorio que sigue vacío (fechas del rango, ítems, días de crédito, fecha de vencimiento) espera a que el usuario pase por él (`erroresVisibles`, con el `data-campo` del control); los demás se muestran enseguida. Los errores que devuelve el backend se muestran tal cual (ya vienen en español); los de validación de FastAPI (lista de `loc` y `msg` en inglés) se traducen en `leerErrorApi`.

**Resumen en vivo** (`ResumenPreliminar`): con cada cambio, tras 450 ms sin cambios, pide el cálculo al backend (no guarda ni consume número). Muestra el tipo y las semanas, el rango impreso (del primer al último día trabajado), el detalle por bus, el valor de venta, el IGV, el importe total, la detracción, el neto pendiente de pago, las cuotas con su fecha, el total en letras, los avisos del backend (domingo trabajado, días sin tarifa, diferencia con el calendario, ingresos que vienen de una factura) y, si la detracción aplica y falta la cuenta, un enlace para agregarla. Mientras el resumen no corresponde al formulario se ve atenuado con "Calculando…" (y la descripción automática del calendario, también atenuada; si el cálculo falla, se vacía); los botones solo se activan cuando está "Al día". Sin conexión, el cálculo queda en pausa y el resumen lo dice en vez de mostrar montos viejos. Si falta la cuenta de detracciones, se muestra solo el aviso con el enlace (no el del backend, que dice lo mismo). En celular, donde el resumen queda al final, el error del cálculo o el importe total se repiten al final de "Qué se cobra", con "Ver el resumen".

**Acciones**:

- "Vista previa": `POST /vista-previa` o `/desde-calendario/vista-previa` devuelve el PDF sin número (P-S/N) y sin guardar nada; se abre en otra pestaña como `blob:`.
- "Generar preliminar": consume el siguiente número (la nota bajo los botones dice cuál será), abre el PDF guardado en otra pestaña y vuelve al historial con la nueva resaltada (`?nueva=<id>`).
- En los dos casos la pestaña se abre vacía en el mismo clic ("Preparando…") y recibe la dirección cuando responde el backend, para que el navegador no la bloquee; si la bloquea igual, aparece un enlace. Si falla, la pestaña se cierra y el error se muestra sobre el resumen.

**Usar como base** (`?base=<id>`): `formularioDesdePreliminar` precarga el cliente (el mismo o, si se borró, uno guardado con el mismo RUC; si no hay, ofrece "Guardarlo de nuevo"), los ítems, la forma de pago, el vencimiento tal como se usó (N días, fecha fija o el mismo día del mes siguiente), la detracción, la observación y el formato. La fecha de emisión es la de hoy. Si la descripción es la plantilla del calendario, también deja listo el origen "Desde el calendario" con el tipo, las semanas (con su año, también si cruzan el año), el mismo rango impreso con el inicio y el fin fijados a mano (así se repiten el rango y el monto aunque la original se haya pedido por fechas; una semana pedida que el rango no toca se deja fuera) y los buses por placa; si el calendario da otro monto que la preliminar original, ofrece usar el monto original. Si luego se cambian las semanas, los extremos fijados que ya no caen en la primera o la última semana se quitan. Lo que no se puede copiar (cuotas escritas a mano, un vencimiento que ya pasó, un bus que ya no está) se avisa, igual que el rango fijado y los buses si no eran todos. El historial no guarda el pedido original al calendario (semanas, buses, ingresos excluidos), así que se reconstruye leyendo la descripción. Si la preliminar base no se puede cargar (por ejemplo, un 404, que no se reintenta), se avisa con "Empezar de cero" y el formulario sigue vacío.

**Borrador**: lo que se llena se guarda en `sessionStorage` (`bov_preliminar_borrador`) para no perderlo si el usuario sale a completar sus datos; al volver se recupera con un aviso y "Empezar de cero". Guarda también los datos de los ingresos extra quitados (el cálculo ya no los devuelve), para seguir mostrándolos tachados al volver. Las claves de los ítems escritos a mano llevan un prefijo distinto en cada carga de la página, para no repetirse con las del borrador. Se borra al generar.

**Accesibilidad y diseño**: cada control tiene su `label`, los errores se asocian con `aria-describedby`, las opciones excluyentes son `radiogroup` navegables con las flechas y las tarjetas de semanas son botones con `aria-pressed`. Montos en `JetBrains Mono` con cifras tabulares; el azul petróleo es el único color de acción y el verde y el rojo no se usan para botones. Funciona en 390 px de ancho sin desplazamiento horizontal y en tema oscuro.

---

## 7. Capa de acceso a la API

### 7.1 Envoltorios HTTP

[api.ts](../Frontend/src/lib/api.ts) centraliza todas las llamadas REST. Las rutas son relativas (`API_BASE = "/api"`), de modo que el navegador siempre habla con el mismo origen que sirve la SPA; el servidor de desarrollo de Vite o Vercel reenvían la petición al backend (sección 16).

| Función | Uso | Comportamiento |
|---|---|---|
| `http<T>(path, init)` | Peticiones JSON | Añade `credentials: "include"` y `Content-Type: application/json`. En `POST`, `PUT`, `PATCH` y `DELETE` añade `X-CSRF-Token` si hay un token disponible. Un 401 invoca `triggerUnauthorized()` y lanza `Error("401 Sin sesión")`. Otro estado no exitoso lanza `Error("<estado> <texto>: <cuerpo>")`. Un 204 devuelve `undefined` |
| `httpForm<T>(path, formData, method)` | Subidas multipart | Igual que `http`, pero sin `Content-Type`, para que el navegador fije el límite multipart |
| `apiErrorMessage(e)` | Mensajes de error en la interfaz | Extrae `detail` (texto o `detail.message`) del JSON incluido en el mensaje de error; si no hay JSON, devuelve el mensaje original |

El objeto exportado `api` agrupa 108 funciones, una por operación (15 de ellas son de las preliminares de factura). Para la vista previa de una preliminar, que responde un PDF a un `POST`, se usa un tercer envoltorio interno, `httpBlob(path, body)`: igual que `http` (CSRF, 401 y errores), pero devuelve un `Blob`. Además de `apiErrorMessage`, la interfaz usa otros dos criterios para mostrar errores: `friendlyError` en [ChatInput.tsx](../Frontend/src/components/chat/ChatInput.tsx) y, en algunos avisos, el `message` del error sin procesar.

### 7.2 Conflictos como resultados esperados

Dos operaciones interpretan el estado 409 como un resultado normal en lugar de una excepción y devuelven una unión discriminada. Implementan su propio `fetch` con las mismas reglas de cookies, CSRF y 401:

| Función | Resultado | Conflicto reconocido |
|---|---|---|
| `uploadDocument(file, input, onConflict?)` | `{ kind: "ok", document }` o `{ kind: "conflict", conflict }` | `detail.error === "name_conflict"` (nombre repetido en la carpeta). El reintento con `onConflict` igual a `replace` o `auto_rename` lo resuelve |
| `moveInvoiceToDocuments(id, body)` | `{ kind: "ok", result }` o `{ kind: "conflict", conflict }` | `linked_movement` (la factura está registrada como gasto o ingreso) o `duplicate` (el archivo ya está en Documentos) |

Este patrón se analiza en [Patrones de diseño](04-patrones-de-diseno.md), sección 6.5.

### 7.3 Catálogo por dominio

La especificación completa de cada endpoint está en [Referencia de la API](07-referencia-api.md). La tabla resume qué agrupa el cliente web:

| Dominio | Prefijo | Funciones principales |
|---|---|---|
| Buses | `/buses` | `listBuses`, `createBus`, `updateBus`, `deleteBus` |
| Calendario y registros | `/calendar`, `/records`, `/monthly-notes`, `/monthly-rates`, `/tarifas/change`, `/payroll/week` | `getCalendar`, `createRecord`, `updateRecord`, `upsertMonthlyNote`, `upsertMonthlyRate`, `deleteMonthlyRate`, `changeTarifa`, `getPayrollWeek` |
| Gastos e ingresos extra | `/expenses`, `/extra-incomes` | CRUD completo; `listExpenses` admite `scope`, `bus_ids`, `categorias` (tiene prioridad sobre `categoria`), fechas, importes, `con_factura` y `q` |
| Dashboard | `/dashboard` | `getDashboard`, `getDashboardTrend`, `getDashboardProjection`, `getCajaChica`, `getYearOverYear` y tres informes de IA con parámetro `force` |
| Informes Excel | `/reports` | `yearlyReportUrl` (`.xlsm` de un bus) y `yearlyReportZipUrl` (ZIP de varios); devuelven URLs que se abren con `window.open` |
| Conversaciones | `/conversations` | `listConversations`, `getConversation`, `deleteConversation` |
| Empresa | `/business` | Perfil, logo, membrete y lista de regímenes |
| Adjuntos del chat | `/uploads` | `uploadPdf` (a pesar del nombre acepta PDF, DOCX, PPTX, XLSX, XML e imágenes) y `deleteUpload` |
| Presentaciones | `/slide-previews`, `/share` | Metadatos, URL de cada slide, URL de descarga PDF o PPTX, creación y revocación de enlaces públicos |
| Facturas | `/invoices` | Listado, detalle, edición, duplicados, subida con OCR, adjuntar a un movimiento, vincular, consulta de la factura de un movimiento, registrar como gasto o ingreso, eliminar, archivo y `moveDocumentToInvoices` |
| Documentos | `/library` | Carpetas, documentos, subida con conflicto de nombre, archivo, texto extraído, vista previa PDF y `moveInvoiceToDocuments` |
| Notificaciones | `/notifications` | Listado, contadores, marcar todo como leído, descartar y reconciliar |
| Preliminares de factura | `/preliminares` | Datos del emisor (`getEmisorFacturacion`, `updateEmisorFacturacion`), clientes de facturación (alta, edición, borrado y listado), `calcularPreliminar` y `calcularDesdeCalendario` (este agrega `solo_calculo: true`), `generarPreliminar` y `generarDesdeCalendario`, `vistaPreviaPreliminar` y `vistaPreviaDesdeCalendario` (PDF como `Blob`), `listPreliminares`, `getPreliminar` y `preliminarPdfUrl` |
| Autenticación | `/auth` | `authLogin`, `authLogout`, `authRefresh` |

Los documentos de la biblioteca usan el prefijo `/api/library/*` para no colisionar con `/api/documents/*`, que corresponde a los documentos generados por Sia.

### 7.4 Recursos consumidos por URL

Algunas funciones no hacen `fetch`; devuelven una URL del mismo origen que se usa como `src` de `<img>` o `<iframe>`, como `href` de un enlace o como destino de un `fetch` posterior, de modo que el navegador envía la cookie de sesión automáticamente: `invoiceFileUrl`, `documentFileUrl`, `documentPreviewPdfUrl`, `businessLogoUrl`, `businessLetterheadUrl`, `slidePreviewSlideUrl`, `slidePreviewDownloadUrl` y `preliminarPdfUrl` (además de `yearlyReportUrl` y `yearlyReportZipUrl`, que se abren con `window.open`).

Cuando se necesita forzar una descarga de un recurso que el servidor entrega con `Content-Disposition: inline`, se usa `fetch(url, { credentials: "include" })`, se convierte la respuesta en `Blob` y se hace clic sobre un enlace `<a download>` temporal. Así ocurre en `DocumentDetailModal` (archivo original) y en `SlidePreviewCard` (PDF y PPTX).

Fuera de `api.ts` se usan también:

- `WS /api/chat/ws` en [useChat.ts](../Frontend/src/lib/useChat.ts) y `WS /api/stt/ws?lang=es&sample_rate=16000` en [useStt.ts](../Frontend/src/lib/useStt.ts).
- `GET /api/documents/{download_id}/download` en `DownloadCard` de [MessageBubble.tsx](../Frontend/src/components/chat/MessageBubble.tsx).
- `POST /api/tts` en `useTts().speak`, función heredada que ya no se invoca.

### 7.5 Funciones sin uso

Una búsqueda en el código confirma que estas funciones de `api` no se invocan desde ninguna página ni componente: `createConversation` (el WebSocket crea la conversación), `getMonthlyRate` (la tarifa mensual llega dentro de `CalendarMonth`), `exportSlidePreview` (sustituida por `slidePreviewDownloadUrl`), `getDocument`, `markNotificationSeen`, `authMe` y `authRegister` (no hay interfaz de registro).

---

## 8. Autenticación, sesión, cookies y CSRF

Esta sección explica la parte que implementa el navegador.

### 8.1 Modelo

- La sesión se mantiene con cookies emitidas por el backend: `bov_access` (token de acceso) y `bov_refresh` (token de renovación), ambas `httpOnly`, más `bov_csrf`, que no es `httpOnly` para que el cliente pueda leerla. Según [security.py](../Backend/src/bovapp/services/security.py) y los valores por defecto de [config.py](../Backend/src/bovapp/config.py) (`auth_access_token_minutes = 480`, `auth_refresh_token_days_short = 7`, `auth_refresh_token_days_long = 30`), el token de acceso dura 8 horas y el de renovación 7 días, o 30 si se marcó "Mantener sesión iniciada".
- Todas las peticiones usan `credentials: "include"`.
- Protección CSRF por doble envío: en cada mutación el cliente copia el valor de la cookie `bov_csrf` en el encabezado `X-CSRF-Token`, y el backend comprueba que coincidan.
- No se guarda ningún token en `localStorage` ni en `sessionStorage`.

### 8.2 Módulo `authState.ts`

[authState.ts](../Frontend/src/lib/authState.ts) es un singleton de módulo, sin React, que permite a `api.ts` comunicarse con el `AuthProvider`:

- `getCsrfToken()` lee primero la cookie viva `bov_csrf` y sincroniza con ella el valor en memoria; si la cookie no existe, usa el valor en memoria. El comentario del código explica el motivo: dos renovaciones concurrentes podían rotar el token y dejar la cookie y la memoria con valores distintos, lo que producía respuestas 403.
- `setCsrfToken(token)` guarda el valor recibido en el inicio de sesión o la renovación.
- `setOnUnauthorized(handler)` y `triggerUnauthorized()` registran e invocan un callback global ante un 401.

### 8.3 `AuthProvider`

[useAuth.tsx](../Frontend/src/lib/useAuth.tsx) expone `user`, `isLoading`, `isAuthenticating`, `lastError`, `login`, `logout` y `clearError`.

```mermaid
sequenceDiagram
    participant N as Navegador
    participant A as AuthProvider
    participant C as api.ts
    participant S as authState
    participant B as Backend
    N->>A: montaje de la aplicación
    A->>C: authRefresh mediante initialRefreshOnce
    C->>B: POST /api/auth/refresh con cookie bov_refresh
    alt cookie de renovación válida
        B-->>C: user y csrf_token, rota las cookies
        C-->>A: LoginResponse
        A->>S: setCsrfToken
        A-->>N: user definido, se muestran las rutas protegidas
    else sin sesión
        B-->>C: 401
        C-->>A: error
        A-->>N: user nulo, ProtectedRoute redirige a /login
    end
    Note over N,B: más tarde, cualquier petición que reciba 401
    B-->>C: 401
    C->>S: triggerUnauthorized
    S->>A: callback registrado, clearLocalSession
    A-->>N: user nulo, redirección a /login
```

Detalles de implementación:

- La renovación inicial se ejecuta una sola vez por carga mediante la promesa de módulo `initialRefreshOnce()`. En desarrollo `StrictMode` ejecuta los efectos dos veces, y sin esta deduplicación se enviaban dos renovaciones concurrentes.
- `clearLocalSession` usa una referencia y `queueMicrotask` para no encadenar limpiezas si varias peticiones fallan a la vez.
- `login` traduce un 401 al mensaje "Email o contraseña incorrectos".
- `logout` llama a `POST /api/auth/logout` e ignora un posible error antes de limpiar el estado local.

El cliente no renueva el token de acceso durante la sesión: solo llama a `/auth/refresh` al cargar la aplicación. Por lo tanto, cuando el token de acceso expira, la siguiente petición recibe 401 y el usuario vuelve a `/login`; recargar la página restauraría la sesión mientras la cookie de renovación siga vigente.

### 8.4 WebSockets

Los WebSockets no pueden enviar encabezados personalizados desde el navegador; se autentican con la cookie `bov_access`, que el backend lee en `get_user_from_ws` de [services/auth.py](../Backend/src/bovapp/services/auth.py). Si la sesión no es válida, el servidor cierra la conexión con el código 1008 (tanto en `/api/chat/ws` como en `/api/stt/ws`). `useChat` responde invocando `triggerUnauthorized()` sin intentar reconectar; `useStt` no distingue ese código y solo vuelve al estado `idle`.

---

## 9. Tipos compartidos

[types.ts](../Frontend/src/lib/types.ts) (958 líneas, 81 interfaces) replica a mano los esquemas del backend; no se generan a partir de OpenAPI. El modelo conceptual está en [Modelo de datos](05-modelo-de-datos.md).

### 9.1 Convenciones

- Los importes y decimales viajan como `string` (por ejemplo `monto: string`, `tarifa_valor: string | null`), porque el backend serializa `Decimal` como texto y así no se pierde precisión.
- Las fechas de negocio son cadenas `YYYY-MM-DD`; las marcas de tiempo (`created_at`, `updated_at`, `generated_at`) son cadenas ISO 8601 completas, salvo `UploadInfo.created_at` y `SlidePreviewMeta.expires_at`, que son números.
- Los identificadores son numéricos, salvo `AuthUser.id` (UUID), los identificadores temporales `file_id`, `preview_id` y `download_id`, y el `token` de `ShareLink` (todos cadenas).
- La interfaz de documentos se llama `LibraryDocument` para no chocar con el tipo `Document` del DOM.

### 9.2 Uniones de valores

| Tipo | Valores |
|---|---|
| `ExpenseCategory` | `llantas`, `combustible`, `sueldo`, `adelanto_sueldo`, `mantenimiento`, `repuestos`, `soat_seguro`, `peaje`, `otro` |
| `ExpenseScope` | `un_bus`, `varios_buses`, `todos_los_buses`, `extracurricular` |
| `DocumentScope` | `un_bus`, `varios_buses`, `todos_los_buses`, `general` |
| `InvoiceKind` | `gasto`, `ingreso`, `indeterminado` |
| `InvoiceFileKind` | `image`, `pdf`, `xml` |
| `InsightKind` | `monthly_analysis`, `recommendations`, `forecast` |
| `MessageRole` | `user`, `assistant`, `tool`, `system` |
| `NotificationKind` | `document_expiring_soon`, `document_expired` |
| `NotificationSeverity` | `info`, `warn`, `error` |
| `RegimenTributario` | `NRUS`, `RER`, `MYPE`, `General`, `Otro` |
| `AttachmentFileType` | `pdf`, `docx`, `pptx`, `xlsx`, `xml`, `image` |
| `UploadOnConflict` | `auto_rename`, `replace` |

### 9.3 Grupos de interfaces

| Grupo | Interfaces principales |
|---|---|
| Flota y calendario | `Bus`, `CalendarMonth`, `CalendarDay`, `CalendarOverflowDay`, `CalendarTotals`, `DailyRecord`, `MonthlyRate`, `TarifaChangeRequest`, `TarifaChangeResponse`, `PayrollWeek` |
| Movimientos | `Expense`, `ExpenseListItem`, `ExpenseBusShare`, `ExtraIncome` y sus variantes de creación y actualización |
| Dashboard | `DashboardSummary`, `DashboardTrend`, `DashboardProjection`, `DashboardCajaChica`, `DashboardYearOverYear`, `DashboardInsight` |
| Chat | `ChatMessage`, `ToolCallSummary`, `Conversation`, `ConversationDetail`, `ServerWsMessage`, `ClientWsMessage` |
| Presentaciones | `SlidePreviewMeta`, `ShareLink` |
| Facturas | `Invoice`, `InvoiceUploadResult`, `InvoiceAttachResult`, `RegisterInvoiceAsExpense`, `RegisterInvoiceAsIncome`, `InvoiceMoveResult` |
| Documentos | `LibraryDocument`, `Folder`, `FolderSummary`, `UploadNameConflict`, `UploadDocumentResult`, `MoveConflict`, `DocumentMoveResult`, `MoveInvoiceToDocumentsResult` |
| Avisos | `Notification`, `NotificationCounts` |
| Empresa | `BusinessProfile`, `BusinessProfileUpdate` |
| Autenticación | `AuthUser`, `LoginRequest`, `LoginResponse`, `RegisterRequest` |

`ServerWsMessage` es una unión discriminada por `type` con cinco variantes: `ack`, `assistant_ack`, `tool_call`, `assistant_message` y `error` (sección 13.1).

---

## 10. Estado del servidor con React Query

El uso de React Query como caché se justifica en [Patrones de diseño](04-patrones-de-diseno.md), sección 6.1. Aquí se documentan las claves concretas y sus invalidaciones.

### 10.1 Configuración global

`staleTime` de 30 s y `refetchOnWindowFocus` desactivado (ver 4.2). No se modifican `gcTime` ni `retry` a nivel global.

### 10.2 Catálogo de claves

Las claves siguen una jerarquía por dominio, lo que permite invalidar por prefijo (por ejemplo, `["calendar"]` invalida todos los meses de todos los buses).

| Clave | Función | Dónde se usa | Opciones particulares |
|---|---|---|---|
| `["buses"]` | `listBuses` | Calendario, Buses, Facturas, Documentos, filtros y modales de movimientos | Clave compartida: una sola petición en caché |
| `["calendar", busId, year, month]` | `getCalendar` | `CalendarPage`, `DayDetail` | `keepPreviousData` en la página |
| `["payroll", busId, fecha]` | `getPayrollWeek` | `DayDetail` | Se vuelve a consultar cuando cambian los datos del día |
| `["dashboard", "summary", desde, hasta, busIds]` | `getDashboard` | `DashboardPage` | `keepPreviousData` |
| `["dashboard", "summary-prev", desde, hasta, busIds]` | `getDashboard` del periodo anterior | `DashboardPage` | Para las variaciones porcentuales; `keepPreviousData` |
| `["dashboard", "trend", 12, busIds]` | `getDashboardTrend` | `DashboardPage` | `keepPreviousData` |
| `["dashboard", "projection", meses, busIds]` | `getDashboardProjection` | `DashboardPage` | `keepPreviousData` |
| `["dashboard", "caja-chica", meses, busIds]` | `getCajaChica` | `DashboardPage` | `keepPreviousData` |
| `["dashboard", "yoy", busIds]` | `getYearOverYear` | `DashboardPage` | `keepPreviousData` |
| `["dashboard", "insight", "monthly_analysis", year, month]` | `getMonthlyInsight` | `AiInsightsSection` | `staleTime: Infinity`, `retry: 1` |
| `["dashboard", "insight", "forecast"]` | `getForecastInsight` | `AiInsightsSection` | Igual que el anterior |
| `["dashboard", "insight", "recommendations", desde, hasta]` | `getRecommendationsInsight` | `AiInsightsSection` | Igual que el anterior |
| `["expenses", "list", filters]` | `listExpenses` | `GastosPage` | |
| `["expenses", "drilldown", desde, hasta, busIds, categorias]` | `listExpenses` | `ExpensesDrillDownModal` | `keepPreviousData` |
| `["expense", id]` y `["extra-income", id]` | `getExpense`, `getExtraIncome` | `RegisteredMovementCard`, `MovementQuickViewModal` y el diálogo de conflicto de "Mover a Documentos" en `InvoiceDetailModal` | En el editor, `staleTime: 0` y `refetchOnMount: "always"`; en el diálogo de conflicto, `staleTime` de 60 s |
| `["invoices", filters]` | `listInvoices` | `InvoicesPage` | |
| `["invoices", "unlinked"]` | `listInvoices({ unlinked: true })` | `PickInvoiceModal` | |
| `["invoice", id]` | `getInvoice` | `GastosPage`, `InvoiceChatCard` | En `InvoiceChatCard`, `retry` no reintenta ante un 404 |
| `["invoice-dupes", id]` | `getInvoiceDuplicates` | Modales de factura, `RegisteredMovementCard` | `staleTime: 0`; `initialData` con los duplicados devueltos por la subida |
| `["invoice-for-movement", kind, movementId]` | `getInvoiceForMovement` | `RegisteredMovementCard` | `staleTime: 0` |
| `["library", "folders"]` | `listFolders()` | `DocumentsPage` (que pasa la lista a `FolderTree` por props) | Lista plana; el árbol se construye en el cliente |
| `["library", "documents", filtros]` | `listDocuments` | `DocumentsPage` | |
| `["library", "folder", id, "summary"]` | `getFolderSummary` | `DeleteFolderDialog` | `staleTime: 0` |
| `["library", "document", id, "preview-pdf", updatedAt]` | Descarga previa del PDF de vista previa | `DocumentDetailModal` | La fecha de actualización invalida la caché al cambiar el archivo; `staleTime` de 5 min y sin reintentos |
| `["library", "document", id, "text", updatedAt]` | `documentText` | `DocumentDetailModal` | |
| `["notifications", { include_dismissed }]` | `listNotifications` | `NotificationsPage` | `staleTime` de 15 s |
| `["notification-counts"]` | `getNotificationCounts` | `Sidebar` | `refetchInterval` de 60 s |
| `["conversations"]` | `listConversations` | `ConversationList` | `refetchInterval` de 5 s |
| `["business-profile"]` | `getBusinessProfile` | `BusinessProfilePage` | Se actualiza con `setQueryData` tras guardar |
| `["regimenes"]` | `listRegimenes` | `BusinessProfilePage` | |
| `["preliminares", "emisor"]` | `getEmisorFacturacion` | `FacturacionPage`, `EmisorTab`, `NuevaPreliminarPage` | Se actualiza con `setQueryData` tras guardar (y se invalida `["business-profile"]`); `EmisorTab` la vuelve a leer al montarse (`refetchOnMount: "always"`) y `BusinessProfilePage` la invalida al guardar |
| `["preliminares", "clientes"]` | `listClientesFacturacion` | `ClientesTab`, `NuevaPreliminarPage`, `ClienteModal` | Se invalida al guardar o borrar un cliente |
| `["preliminares", "lista"]` | `listPreliminares` por páginas de 50 | `HistorialTab` | `useInfiniteQuery` con "Ver más" |
| `["preliminares", "ultima"]` | `listPreliminares(1, 0)` | `NuevaPreliminarPage` | Solo para mostrar el número que asignará "Generar" |
| `["preliminares", "detalle", id]` | `getPreliminar` | `NuevaPreliminarPage` con `?base=` | |
| `["preliminares", "calculo", solicitud]` | `calcularPreliminar` o `calcularDesdeCalendario` | `NuevaPreliminarPage` | La clave es la solicitud en JSON, tras una pausa de 450 ms (`useDebounced`); `keepPreviousData`, `retry: false`, `staleTime` de 10 s. Se invalida al guardar los datos del emisor ("Mis datos" o "Mi empresa") o un cliente y al borrar un cliente, porque el resultado depende de ellos y no de la solicitud |

El historial de una conversación no pasa por React Query: `ChatPage` llama directamente a `api.getConversation(id)` y entrega los mensajes a `useChat`.

### 10.3 Invalidaciones tras mutaciones

| Origen de la mutación | Claves invalidadas |
|---|---|
| `DayDetail`: estado del día, tarifa del día, gastos, ingresos extra, notas | `["calendar", bus, año, mes]`, `["calendar", bus]` y `["payroll", bus]` |
| `TarifaModal`, `MonthlyRateBanner` | `["calendar"]` |
| Nota del mes (`Notes.tsx`) | `["calendar", bus, año, mes]` |
| `BusModal` (crear) | `["buses"]`; al editar, también `["calendar"]` |
| Eliminar bus (`BusesPage`) | `["buses"]`, `["calendar"]` |
| Subida en `InvoicesPage` | `["invoices"]` |
| `InvoiceDetailModal`: guardar o eliminar | `["invoices"]`, `["calendar"]`, `["dashboard"]` y, al guardar, `["invoice-dupes", id]` |
| `InvoiceDetailModal`: mover a Documentos | `["invoices"]`, `["library", "documents"]` y, si se eliminó el movimiento vinculado, `["calendar"]`, `["expenses"]`, `["dashboard"]`; después navega a `/documents` |
| `RegisterMovementModal` | `["invoices"]`, `["invoice", id]`, `["expenses"]`, `["calendar"]`, `["dashboard"]` |
| `RegisteredMovementCard`: editar o quitar el movimiento | `["invoices"]`, `["calendar"]`, `["dashboard"]`, `["expenses"]` |
| `RegisteredMovementCard`: adjuntar o vincular factura | `["invoices"]`, `["expenses"]` |
| `GastosPage`: adjuntar o vincular factura | `["expenses"]` |
| `InvoiceChatCard`: "Solo guardar" | `["invoice", id]`, `["invoices"]` |
| Carpetas y documentos (`DocumentsPage`, `FolderTree`, `UploadDocumentModal`) | `["library", "folders"]` y/o `["library", "documents"]` |
| `DocumentDetailModal`: guardar | `["library", "documents"]`, `["library", "document", id]` |
| `DocumentDetailModal`: eliminar | `["library", "documents"]` |
| `DocumentDetailModal`: mover a Facturas | `["library", "documents"]`, `["invoices"]`, `["notifications"]`, `["notification-counts"]`; después navega a `/invoices` |
| `NotificationsPage`: marcar, descartar, reconciliar | `["notification-counts"]`, `["notifications"]` |
| `ChatPage`: fin de cada turno | `["conversations"]` |
| `ConversationList`: eliminar conversación | `["conversations"]` |
| `BusinessProfilePage`: guardar o subir logo o membrete | `setQueryData(["business-profile"])`; al guardar, invalida también `["preliminares", "emisor"]` y `["preliminares", "calculo"]`; al eliminar logo o membrete, invalida `["business-profile"]` |
| Facturación: `EmisorTab` (guardar), `ClienteModal` (guardar) y `ClientesTab` (borrar) | `["preliminares", "calculo"]`; además `setQueryData(["preliminares", "emisor"])` e invalida `["business-profile"]` (emisor), o `["preliminares", "clientes"]` (clientes) |
| `NuevaPreliminarPage`: generar | `["preliminares", "lista"]`, `["preliminares", "ultima"]`, `["preliminares", "clientes"]` |

Las acciones que Sia ejecuta desde el chat (registrar un gasto, marcar un día, cambiar una tarifa) no invalidan `["calendar"]`, `["dashboard"]` ni `["expenses"]`. Esos datos se actualizan cuando la consulta vuelve a montarse después de que venza su `staleTime` de 30 s, por ejemplo al navegar a la página correspondiente.

### 10.4 Técnicas empleadas

- `placeholderData: keepPreviousData` para evitar parpadeos al cambiar de filtro o de mes.
- `staleTime: Infinity` con una mutación de regeneración (`force=true`) y `setQueryData` para los análisis de IA, cuyo cálculo es costoso; el backend además los guarda en caché.
- `refetchInterval` para sondeos periódicos (contador de avisos y títulos de conversaciones).
- `enabled` condicional e `initialData` tomada de la respuesta de una subida.
- `setQueryData` tras mutaciones que devuelven la entidad actualizada.

---

## 11. Estado local y preferencias

Además de React Query, el estado se reparte entre `useState` en cada componente y tres contextos: `ThemeProvider` ([useTheme.tsx](../Frontend/src/lib/useTheme.tsx)), `AuthProvider` y `SidebarPinProvider`. Cada hook de contexto lanza un error si se usa fuera de su proveedor.

`ThemeProvider` gestiona `theme` (`light`, `dark` o `system`, por defecto `system`) y `warmth` (`off`, `low`, `medium` o `high`). Al cambiar de tema añade durante 320 ms la clase `theme-transitioning` para suavizar la transición de colores y, en modo sistema, escucha `prefers-color-scheme`.

Claves de `localStorage` (ninguna contiene datos sensibles):

| Clave | Valores | Responsable |
|---|---|---|
| `bov_theme` | `light` o `dark`; ausente equivale a sistema | `useTheme`, `index.html` |
| `bov_warmth` | `low`, `medium` o `high`; ausente equivale a desactivado | `useTheme`, `index.html` |
| `bov_sidebar_pinned` | `"1"` o `"0"` (por defecto fijada) | `useSidebarPin` |
| `bov_chat_muted` | `"1"` o `"0"` (por defecto silenciado) | `ChatPage` |
| `bov_chat_sidebar_collapsed` | `"1"` o `"0"` | `ConversationList` |

Otros hooks de infraestructura en `lib/`:

| Hook o módulo | Función |
|---|---|
| [useMediaQuery.tsx](../Frontend/src/lib/useMediaQuery.tsx) | `useMediaQuery`, `useTouchPrimary` (`(hover: none)`), `useIsMobile` (hasta 767 px), `useIsTabletUp` (desde 768 px) y `useReducedMotionPref`. Este último es necesario porque Framer Motion no respeta la regla CSS global de movimiento reducido |
| [useFileDrop.ts](../Frontend/src/lib/useFileDrop.ts) | Arrastrar y soltar: contador para eventos anidados, solo reacciona a archivos y toma el primero. Lo usan Chat, Facturas, Documentos y cada fila de Gastos |
| [useLongPress.tsx](../Frontend/src/lib/useLongPress.tsx) | Pulsación larga de 500 ms que se cancela si el dedo se desplaza más de 10 px; el clic derecho la dispara al instante |
| [format.ts](../Frontend/src/lib/format.ts) | `formatSoles` (formato `en-US`, coma de miles, hasta dos decimales), etiquetas de mes en `es-PE`, `toISODate` con fecha local, `presetRange` y `previousPeriod` |
| [busColors.ts](../Frontend/src/lib/busColors.ts) | `BUS_COLOR_PALETTE` de ocho colores (rojo, naranja, amarillo, verde, cian, azul, morado, rosa), `DEFAULT_BUS_COLOR = "#0EA5E9"`, `busColorOr` y `busColorAlpha` |

Las fechas `YYYY-MM-DD` se interpretan como fecha local y no como UTC para que, en la zona horaria de Perú (UTC-5), no se desplacen un día.

---

## 12. Componentes por dominio

### 12.1 Primitivas (`ui.tsx`)

| Componente | Descripción |
|---|---|
| `Card` | Superficie `bg-surface`, radio de 16 px, borde `line` y sombra `shadow-1` |
| `Button` | Variantes `primary` (fondo de marca), `secondary` e `ink`; altura `h-10`; efecto `.pressable` |
| `IconButton` | Botón cuadrado (`w-10 h-10`) que acepta la propiedad opcional `ariaLabel` |
| `Amount` | Importe en `JetBrains Mono` con cifras tabulares y prefijo `S/`; tamaños `sm`, `md`, `lg`, `xl` y `hero` |
| `Eyebrow` | Etiqueta pequeña en mayúsculas sobre los títulos |
| `ModalShell` | Contenedor estándar de todos los modales: portal a `document.body`, fondo `bg-ink/60` con desenfoque, animación de entrada y salida, cierre con Esc y con clic en el fondo (configurables), bloqueo del scroll del `body`, `role="dialog"` y `aria-modal`. El parámetro `zIndex` permite apilar modales |

Los modales apilados usan valores de `zIndex` crecientes: 50 por defecto; 60 para diálogos de duplicados, el modal de adjuntos del chat, `InvoicePreviewModal` (su valor por defecto) y los modales de descarga y de compartir de `SlidePreviewCard`; 65 para edición y registro de movimientos; 70 para confirmaciones de borrado y conflictos; 80 para `PickInvoiceModal` y para el visor abierto desde `RegisteredMovementCard`; 85 como valor por defecto de `MovementQuickViewModal`; 100 y 110 para visores abiertos sobre otro modal (`InvoicePreviewModal` sobre `PickInvoiceModal` y `MovementQuickViewModal` sobre `InvoicePreviewModal`); 120 para `RenameDialog`. Fuera de `ModalShell`, `FeelingMenu` usa `z-[100]`, `CardContextMenu` `z-[100]` y `z-[110]`, y los tooltips `z-[200]`.

### 12.2 Calendario (`components/calendar/`)

| Componente | Descripción |
|---|---|
| [DayDetail.tsx](../Frontend/src/components/calendar/DayDetail.tsx) | Detalle del día. Secciones: Estado del día (Trabajó o No trabajó, que crea o actualiza el registro diario), Tarifa aplicada (cambio de tarifa solo para ese día con `changeTarifa`, `fecha_inicio` igual a `fecha_fin`), Gastos del día, Ingresos extra, Sueldo del chofer (liquidación semanal de lunes a sábado con aviso cuando se usan los valores por defecto de 90 y 15 soles) y Notas del día |
| [MonthlyRateBanner.tsx](../Frontend/src/components/calendar/MonthlyRateBanner.tsx) | Tarifa oficial del mes, que el informe Excel usa como precio del día de trabajo; permite fijarla o eliminarla |
| [TarifaModal.tsx](../Frontend/src/components/calendar/TarifaModal.tsx) | Cambio de tarifa por rango: inicio (hoy, primero del mes o personalizado), fin (hoy, último del mes, personalizado o indefinido) y opción de preservar las tarifas fijadas en días individuales |
| [DownloadReportModal.tsx](../Frontend/src/components/calendar/DownloadReportModal.tsx) | Selector de buses: con uno se descarga un `.xlsm` anual; con varios, un `.zip` |
| [Notes.tsx](../Frontend/src/components/calendar/Notes.tsx) | Nota del mes y lista de días con nota |

La lógica de negocio de tarifas y sueldo se explica en [Modelo de datos](05-modelo-de-datos.md).

### 12.3 Dashboard (`components/dashboard/`)

| Componente | Descripción |
|---|---|
| `FilterBar` | Periodo y buses del resumen |
| `KpiCard` | Indicador con importe, variación y línea de tendencia |
| `BusRanking` | Gráfico de barras por bus e insignias de "Más rentable", "Más trabajado" y "Menos trabajado" (el campo `least_profitable_bus_id` del backend no se muestra) |
| `ExpensesBreakdown` | Gastos por categoría; el clic abre el desglose |
| `ExpensesDrillDownModal` | Tabla de gastos con filtros locales de fechas, categorías y buses |
| `TrendChart` | Ingresos, gastos y ganancia de los últimos 12 meses |
| `BudgetProjection` | Histórico y proyección a 1, 3 o 6 meses con seis meses de referencia |
| `CajaChicaWidget` | Reserva recomendada para cubrir entre 1 y 12 meses de gastos, con desglose por bus |
| `YearOverYearChart` | Comparación mensual del año actual con el anterior |
| `AiInsightsSection` | Tres tarjetas de análisis generados por IA (análisis del mes, predicción y recomendaciones) con indicación de caché y botón "Regenerar", y una cuarta tarjeta con preguntas de ejemplo que abren `/chat?q=...` |

### 12.4 Gastos (`components/gastos/`)

`GastoFilters` y `shared.tsx`, que define `SCOPE_META` (etiqueta, insignia y franja por alcance) y las opciones del filtro de alcance.

### 12.5 Facturas (`components/invoices/`)

| Componente | Descripción |
|---|---|
| `shared.tsx` | Estilos de campo, metadatos por tipo de factura, las nueve categorías de gasto, formatos de fecha y tamaño, y las funciones `equalSplit` (reparto exacto en céntimos entre buses) y `rebalanceShares` (redistribuye el resto al editar la parte de un bus) |
| `InvoiceCard`, `InvoiceFilters` | Tarjeta y filtros del listado |
| `InvoiceDetailModal` | Editor de la factura con visor del archivo. Gestiona el ciclo de guardado (borrador, guardada sin cambios, guardada con cambios, guardando y recién guardada), avisos de posibles duplicados, registro como gasto o ingreso, eliminación y la acción "Mover a Documentos" |
| `RegisterMovementModal` | Registra la factura como gasto o ingreso: fecha, alcance y reparto editable entre buses, validando que la suma coincida con el total |
| `RegisteredMovementCard` | Editor de un gasto o ingreso ya registrado, con gestión opcional de la factura vinculada |
| `EditMovementModal`, `MovementQuickViewModal` | Envoltorio modal del editor y visor de solo lectura |
| `InvoicePreviewModal` | Visor de solo lectura con navegación entre posibles duplicados |
| `InvoiceDuplicateDialog` | Ante un duplicado exacto: ver la existente, subir igualmente o usar la existente |
| `PickInvoiceModal` | Selección de una factura aún no vinculada |
| `ConfirmInvoiceDeleteDialog` | Confirma el borrado y pregunta si eliminar también el movimiento vinculado |

Flujo de "Mover a Documentos" en `InvoiceDetailModal`:

```mermaid
flowchart TD
    A["Usuario pulsa Mover a Documentos"] --> B{"Confirma el movimiento"}
    B -->|"No"| Z["Sin cambios"]
    B -->|"Sí"| C["moveInvoiceToDocuments"]
    C --> D{"Resultado"}
    D -->|"ok"| E["Invalida cachés y navega a /documents"]
    D -->|"conflicto linked_movement"| F["Diálogo: conservar o eliminar el gasto o ingreso"]
    F --> C
    D -->|"conflicto duplicate"| G{"Quitar la factura de Facturas"}
    G -->|"Sí"| H["deleteInvoice"] --> E
    G -->|"No"| Z
```

### 12.6 Documentos (`components/documents/`)

| Componente | Descripción |
|---|---|
| `shared.tsx` | Iconos y colores por extensión, formatos, `daysUntil` y `expiryBadge` (vencido, vence hoy, vence en 45 días o menos, o fecha neutra) |
| `FolderTree` | Árbol recursivo construido en el cliente a partir de la lista plana de carpetas, ordenado alfabéticamente en español |
| `FolderCard`, `DocumentCard`, `CardContextMenu` | Tarjetas con menú contextual por pulsación larga o clic derecho |
| `UploadDocumentModal` | Subida con nombre, descripción, carpeta, fecha de vencimiento y alcance; resuelve conflictos de nombre con Reemplazar, Mantener ambos o Cancelar |
| `DocumentDetailModal` | Vista previa según el tipo (imagen, PDF, documentos de Office convertidos a PDF por el backend con respaldo en el texto extraído, y texto plano para XML, TXT y JSON), edición de metadatos, descarga, eliminación y "Mover a Facturas" (solo PDF, JPG, JPEG, PNG, WebP, HEIC y XML) |
| `DocumentScopeFields` | Alcance del documento: General, Un bus, Varios buses (mínimo dos) o Todos los buses |
| `DeleteFolderDialog`, `RenameDialog` | Borrado de carpetas (con resumen de contenido y opción en cascada) y renombrado |

La fecha de vencimiento se introduce de forma manual en la interfaz. La detección automática por IA ocurre en el backend ([document_expiry_extractor.py](../Backend/src/bovapp/services/document_expiry_extractor.py)); no se encontró en el frontend ningún elemento que muestre una sugerencia de fecha antes de guardar.

### 12.7 Buses (`components/buses/`)

`BusModal` y `DeleteBusDialog` (sección 6.7).

### 12.8 Facturación (`components/facturacion/`)

| Componente | Descripción |
|---|---|
| `shared.tsx` | Piezas del módulo: `Campo` (etiqueta, ayuda, aviso y error con `aria-describedby`), `Seccion` (tarjeta con paso numerado), `Segmentado` (`radiogroup` con flechas), `Aviso` (información, aviso o error con icono), `FilaMonto` e `inputCls` |
| `HistorialTab.tsx`, `ClientesTab.tsx`, `EmisorTab.tsx` | Las tres pestañas de `FacturacionPage` (sección 6.11) |
| `ClienteModal.tsx` | Alta y edición de un cliente: RUC (11 dígitos; el dígito verificador de SUNAT solo avisa), plazo, plazo de internos y detracción. Un RUC repetido se avisa sin ir al servidor (el backend responde 409 igual) |
| `FormCalendario.tsx`, `FormItems.tsx` | Los dos orígenes del paso "Qué se cobra" |
| `ResumenPreliminar.tsx` | El resumen en vivo con los botones "Vista previa" y "Generar preliminar" |

La lógica pura (semanas ISO, formato de montos sobre el texto, RUC, armado de la solicitud, "Usar como base", lectura de errores) está en [preliminares.ts](../Frontend/src/lib/preliminares.ts) y se prueba en [preliminares.test.ts](../Frontend/tests/preliminares.test.ts), junto con las llamadas nuevas de `api`.

---

## 13. Chat de Sia en la web

La lógica del agente (herramientas, modelos, prompts y verificaciones) reside en el backend y se documenta en [Asistente Sia](08-asistente-sia.md). Esta sección cubre la parte del navegador.

### 13.1 Protocolo del WebSocket (`useChat`)

[useChat.ts](../Frontend/src/lib/useChat.ts) abre un WebSocket a `/api/chat/ws`, construido con `buildWsUrl` de [apiBase.ts](../Frontend/src/lib/apiBase.ts), y expone `status`, `conversationId`, `messages`, `pendingAck`, `pendingToolCalls`, `isAwaitingResponse`, `lastError`, `pendingAudio`, `sendMessage`, `setConversation` y `clearError`.

```mermaid
sequenceDiagram
    participant U as Usuario
    participant H as useChat
    participant W as Backend WS /api/chat/ws
    U->>H: sendMessage con texto y adjuntos
    H->>H: agrega el mensaje del usuario con id negativo
    H->>W: user_message con conversation_id, content, attachments, tts_enabled
    opt el pipeline genera un acuse
        W-->>H: assistant_ack con texto breve de espera
    end
    W-->>H: tool_call por cada herramienta ejecutada
    opt conversación nueva o reemplazada
        W-->>H: ack con conversation_id
    end
    W-->>H: assistant_message con message_id y content
    H->>H: inserta la respuesta con los tool_calls acumulados
    opt voz activada
        W-->>H: frame binario con audio MP3
        H-->>U: pendingAudio se reproduce con useTts
    end
```

Detalles del protocolo:

- Mensaje del cliente: `{ type: "user_message", conversation_id, content, attachments?, tts_enabled? }`. Los adjuntos se envían como `{ file_id, kind: "pdf" }` o `{ invoice_id, kind: "factura" }`. `tts_enabled: true` solo se envía si la voz está activada, porque el backend trata su ausencia como falso y así no se consumen créditos de síntesis de voz innecesariamente. La web nunca envía `quick_mode`.
- Con `conversation_id` nulo, el backend crea la conversación y la comunica en el `ack`. Según [chat_ws.py](../Backend/src/bovapp/api/chat_ws.py), el `ack` se envía al terminar el turno, justo antes de `assistant_message`, y solo si la conversación es nueva o el backend sustituyó un identificador inválido; el `assistant_ack` solo se emite si el clasificador de intención produjo un texto de acuse.
- Los frames de texto son JSON; los binarios (`Blob`) son el audio de la respuesta.
- El backend incluye también la lista `tool_calls` dentro de `assistant_message`, pero la web no la lee: el tipo `ServerWsMessage` no declara ese campo y `useChat` usa los frames `tool_call` acumulados.
- `assistant_message` toma una instantánea de las herramientas pendientes mediante una actualización funcional del estado. Un comentario del código documenta el error que esto corrige: con una referencia desactualizada se perdía el último `tool_call` (típicamente `generate_slide_preview`) y la tarjeta de la presentación no aparecía hasta recargar.
- Mensaje optimista: el mensaje del usuario se muestra de inmediato con `id: -Date.now()`. Sus adjuntos se guardan como pseudo-herramientas con el nombre `__attachment__`, que solo se usan para dibujar la burbuja.
- Reconexión automática cada 1500 ms (`RECONNECT_DELAY_MS`), sin retroceso exponencial ni límite de intentos. El cierre con código 1008 no reconecta y cierra la sesión local.
- Si el WebSocket no está abierto, `sendMessage` no encola el mensaje y fija el error "Sin conexión. Reintenta en un segundo.".
- Cada instancia de `useChat` abre su propia conexión.

### 13.2 Página del asistente

[ChatPage.tsx](../Frontend/src/pages/ChatPage.tsx) se compone de:

- `ConversationList`: integrada en escritorio (colapsable a 56 px) y en un panel deslizante en móvil. Consulta la lista cada 5 s para reflejar los títulos que genera el backend y permite crear y eliminar conversaciones.
- Columna del chat, que acepta archivos arrastrados en toda su superficie.
- Indicadores flotantes: activación de la voz (`bov_chat_muted`, silenciada por defecto porque cada respuesta hablada consume créditos del servicio de voz) y estado de la conexión.
- Estado vacío con el saludo "Hola, soy Sia" y cuatro sugerencias: Análisis, Registrar día, Tarifa y Caja chica.
- Mensajes con `MessageBubble` y turno en curso con `PendingTurn` (texto de espera, herramientas en ejecución y una animación de "pensando").

Comportamientos adicionales:

- Al seleccionar una conversación se carga su historial con `api.getConversation(id)` y se entrega a `setConversation`. "Nueva conversación" equivale a `setConversation(null, [])`.
- El enlace `/chat?q=<pregunta>` espera a que el WebSocket esté conectado, envía la pregunta una sola vez y limpia el parámetro de la URL.
- El campo de entrada se deshabilita mientras hay un turno en curso o no hay conexión.
- Al final de cada turno se invalida `["conversations"]`.

### 13.3 Entrada de texto y adjuntos

[ChatInput.tsx](../Frontend/src/components/chat/ChatInput.tsx) ofrece un área de texto que crece con el contenido (Enter envía y Mayús+Enter inserta un salto de línea), botón de adjuntar, botón de micrófono y botón de envío.

Al adjuntar un archivo, un modal pregunta cómo tratarlo ("¿Cómo lo adjuntamos?"). `suggestAttachmentKind` propone Factura para imágenes, Documento para archivos de Office y deja la elección abierta para PDF y XML.

| Tratamiento | Subida | Límite | Viaja en el mensaje como |
|---|---|---|---|
| Documento | `api.uploadPdf` (subida temporal) | 10 MB (`MAX_PDF_BYTES`) | `file_id` |
| Factura | `api.uploadInvoice` (OCR) | 15 MB (`MAX_INVOICE_BYTES`) | `invoice_id` |

Quitar un adjunto antes de enviar lo elimina en el backend: la subida temporal con `deleteUpload` o, si es una factura, el borrador con `deleteInvoice`. Si el usuario envía solo el adjunto, se usa un texto por defecto: "Te paso esta factura." o "Mira este archivo.".

### 13.4 Mensajes y tarjetas

[MessageBubble.tsx](../Frontend/src/components/chat/MessageBubble.tsx) solo dibuja los mensajes con rol `user` y `assistant`. El usuario aparece en una burbuja de color de marca, con sus adjuntos; el asistente, como texto sin burbuja renderizado con `react-markdown` y `remark-gfm`. Los encabezados `h1` a `h3` se convierten en párrafos en negrita, las tablas tienen desplazamiento horizontal y los enlaces inventados por el modelo, como `[aquí](sandbox:)`, se reemplazan por su texto.

Según los `tool_calls` guardados en cada mensaje se muestran tarjetas especializadas:

| Herramienta | Tarjeta |
|---|---|
| `generate_slide_preview` | `SlidePreviewCard` (sección 14) |
| `process_invoice` | `InvoiceChatCard`: resumen del comprobante con acciones para registrar, editar o solo guardar |
| `ask_report_format` | `ReportFormatCard`: elección entre presentación, documento formal con membrete o ambos |
| `generate_business_document` y `generate_document` (heredada) | `DownloadCard`, que descarga de `/api/documents/{download_id}/download` y avisa que el enlace expira en 24 horas |
| `generar_preliminar_factura` | `DownloadCard` con el PDF de la preliminar (el resultado trae `downloads` con la misma forma que `generate_business_document`); si la herramienta falló, se muestra su chip |
| `register_invoice_expense`, `register_invoice_income` | No se muestran como chip (la factura ya se representa con `InvoiceChatCard`) |
| Cualquier otra | Chip de `ToolCallCard` |

[ToolCallCard.tsx](../Frontend/src/components/chat/ToolCallCard.tsx) asigna a cada herramienta un icono, una etiqueta en pasado ("Registró gasto", "Marcó día", "Cambió tarifa") y un tono: `read`, `write`, `delete` o `neutral`. Las herramientas sin entrada en su tabla se muestran con la etiqueta genérica "Acción"; de las 25 herramientas declaradas en [tool_schemas.py](../Backend/src/bovapp/services/tool_schemas.py) (`generar_preliminar_factura` tiene la etiqueta "Armó preliminar"), en los mensajes ya completados este es el caso de `list_documents`, `read_document`, `update_document_expiry` y `find_expiring_documents`. Durante el turno en curso, `PendingTurn` no filtra la lista, por lo que `process_invoice`, `ask_report_format`, `register_invoice_expense` y `register_invoice_income` también aparecen momentáneamente como "Acción".

### 13.5 Dictado por voz

El dictado se implementa con Web Audio y un AudioWorklet, y el backend actúa como intermediario con el servicio de transcripción. Según [useStt.ts](../Frontend/src/lib/useStt.ts), [stt_ws.py](../Backend/src/bovapp/api/stt_ws.py) y [stt.py](../Backend/src/bovapp/services/stt.py) (modelo por defecto `scribe_v2_realtime`), ese servicio es ElevenLabs Scribe Realtime; el navegador nunca se conecta directamente con él, de modo que la clave del proveedor no se expone.

```mermaid
flowchart LR
    A["Micrófono getUserMedia mono"] --> B["AudioContext a frecuencia nativa"]
    B --> C["AudioWorklet pcm-recorder"]
    C -->|"PCM Int16 16 kHz, bloques de 50 ms"| D["WebSocket /api/stt/ws"]
    D --> E["Backend"]
    E --> F["Servicio de transcripción"]
    F --> E
    E -->|"ready, partial, final, error, closed"| D
    D --> G["useStt: partialText y finalText"]
    G --> H["Texto del ChatInput"]
```

- El worklet [pcm-recorder-processor.js](../Frontend/public/worklets/pcm-recorder-processor.js) reduce la frecuencia de muestreo a 16 kHz promediando las muestras de cada intervalo, cuantiza a enteros de 16 bits y emite bloques de 800 muestras (50 ms): copia el búfer con `slice(0)` y transfiere esa copia al hilo principal como objeto transferible, sin una segunda copia en `postMessage`.
- Los fragmentos generados antes de que el WebSocket se abra se guardan en cola.
- Mensajes del servidor: `ready` (escuchando), `partial` (texto provisional), `final` (se acumula en `finalText`), `error` y `closed`.
- `stop()` apaga el micrófono, envía `{ type: "stop" }`, pasa al estado `finalizing` y espera hasta 2500 ms (`FINALIZING_TIMEOUT_MS`) la última transcripción antes de cerrar.
- Estados: `idle`, `connecting`, `listening`, `finalizing` y `error`.
- `ChatPage` vuelca en el campo de texto cada fragmento final nuevo (la referencia `consumedFinalRef` evita duplicados). El mensaje no se envía solo: el usuario lo revisa y lo envía.

### 13.6 Voz de Sia

[useTts.ts](../Frontend/src/lib/useTts.ts) reproduce con `speakBlob` el MP3 recibido por el WebSocket del chat. Mantiene un único audio a la vez (un contador de solicitudes descarta audios obsoletos), libera las URL de objeto y se detiene si el usuario silencia la voz. Al enviar un mensaje nuevo se detienen la voz y el dictado. La función `speak(text)`, que usaba `POST /api/tts`, está marcada como obsoleta y no se invoca.

### 13.7 Botón flotante global

[SiaFab.tsx](../Frontend/src/components/SiaFab.tsx) muestra el acceso a Sia en todas las páginas salvo `/chat` y `/login`: un botón circular con el `SiaOrb` de 56 px y el tooltip "Pregúntale a Sia".

- Abre un panel compacto de 400 por 620 px que crece desde la esquina inferior derecha. Se monta la primera vez que se abre y después solo se oculta, para conservar la conversación entre aperturas.
- Reutiliza `useChat` (con su propia conexión), `MessageBubble` y `PendingTurn`. Solo admite texto: sin dictado, sin adjuntos y sin voz (`ttsEnabled: false`).
- Enter envía y Esc minimiza. Ofrece tres sugerencias rápidas y un botón de pantalla completa que navega a `/chat`.
- Como el componente no se dibuja en `/chat`, el panel se desmonta al entrar en esa página y su conversación deja de estar en memoria; sigue disponible en la lista de conversaciones porque el backend la guarda.

### 13.8 Diferencias con la app Android

La web no implementa el modo rápido de voz ni las vistas previas con confirmación antes de guardar que utiliza la app Android (ver [App Android](10-app-android.md) y [Asistente Sia](08-asistente-sia.md)). En el backend, ese flujo se activa con `quick_mode: true` en el mensaje del WebSocket, que hace que [agent.py](../Backend/src/bovapp/services/agent.py) ejecute las herramientas de escritura en modo `dry_run`, y se completa con `POST /api/voice/confirm` ([voice.py](../Backend/src/bovapp/api/voice.py)); la web nunca envía `quick_mode` ni llama a ese endpoint. En la web, las herramientas de escritura se ejecutan en el backend durante el turno y la interfaz solo las informa mediante chips de tono `write` o `delete`.

---

## 14. Presentaciones y visor público

### 14.1 Tarjeta de presentación en el chat

[SlidePreviewCard.tsx](../Frontend/src/components/chat/SlidePreviewCard.tsx) se muestra por cada `generate_slide_preview` exitoso:

- Carga los metadatos con `GET /api/slide-previews/{id}`. Si recibe 404 muestra "No se encontró este preview. Pídele a Sia que regenere el reporte.".
- Carrusel en el que cada slide es un `<iframe>` que apunta a `/api/slide-previews/{id}/slides/{n}`, con tamaño nativo de 1280 por 720 px escalado mediante `transform: scale()`. El ancho disponible se mide con `ResizeObserver`, con un máximo de 560 px, y el contenedor mantiene la proporción 16:9.
- Acciones: descargar en PDF o PPTX, pantalla completa (con flechas del teclado y Esc), compartir y "Modificar", que rellena el campo de texto con `Modifica el slide N de M: ` (o `Modifica este slide: ` si la presentación tiene una sola slide).
- Las descargas usan `fetch` y `Blob`, mientras un modal muestra un progreso estimado con la curva `95 * (1 - exp(-t / TAU))`, porque el servidor no informa el avance real.

Las URL de descarga son persistentes. Según [slide_previews.py](../Backend/src/bovapp/api/slide_previews.py), el backend guarda las slides en una caché de disco de 24 horas y, cuando expira, las reconstruye a partir de los `tool_calls` almacenados en el mensaje, de modo que la presentación está disponible mientras exista la conversación.

### 14.2 Compartir por enlace

El modal de compartir, definido dentro de `SlidePreviewCard.tsx`:

1. Al abrirse llama a `api.createShareLink(previewId)`, que crea o reutiliza el enlace de esa presentación.
2. Construye la URL pública como `window.location.origin + share_path`, donde `share_path` tiene la forma `/api/share/<token>`.
3. Ofrece copiar la URL, compartir por WhatsApp (`https://wa.me/?text=...`) o correo (`mailto:`) y, si el navegador lo admite, la hoja nativa de `navigator.share`.
4. "Dejar de compartir" llama a `POST /api/share/{token}/revoke`, y el enlace deja de funcionar de inmediato.

El modal informa que cualquiera con el enlace puede ver la presentación, en modo de solo lectura. No existe en la web una pantalla para listar todos los enlaces compartidos.

### 14.3 Visor público

El visor no forma parte de la SPA. El enlace apunta a `/api/share/<token>` en el dominio de la web; en producción Vercel reenvía `/api/*` al backend, y la regla de reescritura de la SPA excluye `api/`, por lo que el enlace nunca cae en `index.html`. El HTML del visor lo genera [share.py](../Backend/src/bovapp/api/share.py) e incluye:

- Carrusel con control de zoom de 100 a 400 % (botones, teclado y ajuste a pantalla).
- Cada slide dentro de un `<iframe sandbox="allow-scripts">` sin `allow-same-origin`, lo que lo aísla en un origen opaco sin acceso a cookies.
- Política CSP estricta con nonce, `X-Robots-Tag: noindex, nofollow`, `Referrer-Policy: no-referrer` y `Cache-Control: no-store`.
- Acceso sin sesión; el token tiene 256 bits de entropía.


---

## 15. Design system

### 15.1 Carpeta `template/`

[Frontend/template/](../Frontend/template/) contiene el design system de referencia: [README.md](../Frontend/template/README.md), [colors_and_type.css](../Frontend/template/colors_and_type.css), el logotipo en `assets/`, 18 fichas HTML en `preview/` (logo, colores, tipografía, espaciado, radios, botones, botón de voz, celdas de calendario, chips, campos, barra de pestañas, tarjetas, transcripción e iconografía) y prototipos JSX en `ui_kits/android/` y `ui_kits/web/`.

Esta carpeta no se compila con la aplicación: `tsconfig.app.json` solo incluye `src`, y Tailwind solo analiza `index.html` y `src/`. La única referencia desde la aplicación es el favicon de `index.html`. El README indica que el sistema se infirió de la especificación del producto, sin recursos de marca previos.

Principios del design system:

- Producto pensado primero para la voz, con Android como plataforma principal y la web como complemento con más densidad de información.
- Usuario objetivo: el dueño de la flota, descrito en el README como probablemente mayor, práctico y poco aficionado a la tecnología.
- Español con "tú", frases cortas, sin emojis. Alias de buses en minúsculas (`k1r`, `p2r`). Importes con prefijo `S/` y cifras tabulares.
- Estados del día: "Trabajó", "No trabajó" y "Sin registro".
- Azul petróleo `#14525E` como único color de acción; verde y rojo reservados para trabajado y no trabajado.
- Objetivos táctiles de al menos 48 px y botón de voz de 96 px.
- Iconos Lucide con trazo de 2 px.

### 15.2 Tokens de la web

Los tokens reales están en [tokens.css](../Frontend/src/styles/tokens.css) (encabezado "Fase 13.1, rediseño"). La paleta de marca es igual en ambos modos:

| Token | Valor |
|---|---|
| `--teal-50` a `--teal-700` | `#E6F0F2`, `#C5DDE2`, `#8FB7C0`, `#4E8590`, `#14525E`, `#0E3D46`, `#0A2A31`, `#06181C` |
| `--teal-hi` | `#1A6675` (variante para hover) |

Neutros y semánticos por modo:

| Token | Claro | Oscuro |
|---|---|---|
| `--ink` | `#0F1A1D` | `#FFFFFF` |
| `--fg-1` | `#0F1A1D` | `#E8EEF0` |
| `--fg-2` | `#4B5961` | `#A8B5BD` |
| `--fg-3` | `#7B8A93` | `#6B7B85` |
| `--line` | `#E2E8EA` | `#1F282D` |
| `--surface` | `#FFFFFF` | `#11171A` |
| `--surface-2` | `#EEF3F5` | `#1A2226` |
| `--bg` | `#F4F7F8` | `#0A0E10` |
| `--worked` | `#2F8F66` | `#3FAA7A` |
| `--not-worked` | `#C94A4A` | `#E06868` |
| `--no-record` | `#AEBAC1` | `#6B7B85` |
| `--warn` | `#CC8A1F` | `#E0A040` |
| `--info` | `var(--teal-400)` | `var(--teal-300)` |

Además se definen superficies de vidrio (`--glass-bg` y variantes, con `blur(24px) saturate(180%)`), sombras de dos capas (`--shadow-1` a `--shadow-3` y `--shadow-mic`), resplandores de marca, degradados ambientales (`--gradient-mesh-1`, `--gradient-mesh-sia`), un degradado para textos destacados y el anillo de foco `--ring-focus`.

### 15.3 Tipografía

[tokens.css](../Frontend/src/styles/tokens.css) importa desde Google Fonts `Inter` (pesos 400 a 900) y `JetBrains Mono` (400 a 600). Tailwind asigna `Inter` a `font-sans` y `JetBrains Mono` a `font-mono`. [index.css](../Frontend/src/styles/index.css) fija `html { font-size: 15.5px }`, un tamaño base algo mayor que el habitual para ganar legibilidad. Los importes, celdas del calendario e indicadores usan la fuente monoespaciada con cifras tabulares (`Amount`, clase `.tabular`).

### 15.4 Integración con Tailwind

[tailwind.config.ts](../Frontend/tailwind.config.ts) usa `darkMode: "class"` y extiende el tema de modo que todos los colores apunten a variables CSS. Así, el cambio de tema consiste solo en alternar la clase `.dark`:

| Extensión | Contenido |
|---|---|
| Colores | `brand` (50 a 700 y `hi`), `ink`, `fg`, `surface`, `bg`, `line`, `worked`, `not-worked`, `no-record`, `warn`, `info`, `glass` |
| Radios | `sm` 6 px, `md` 12 px, `lg` 20 px, `xl` 28 px, `pill` 999 px |
| Sombras | `1`, `2`, `3`, `mic`, `glow-brand`, `glow-soft`, `ring-focus` |
| Espaciado | `mic` 96 px, `tap` 48 px, `tab-bar` 72 px, `sidebar-collapsed` 64 px, `sidebar-expanded` 240 px |
| Curvas | `out-soft` `cubic-bezier(0.2, 0.8, 0.2, 1)` y `out-spring` `cubic-bezier(0.34, 1.56, 0.64, 1)` |
| Duraciones | 120, 280 y 420 ms |
| Fondos | `mesh-1`, `mesh-sia` |

`index.css` añade las utilidades `.tabular`, `.glass`, `.glass-strong`, `.glass-tinted`, `.ambient-mesh`, `.ambient-mesh-sia`, `.glow-brand`, `.glow-soft`, `.ring-focus` y `.pressable` (escala 0,97 al pulsar), y las animaciones `ambient-float`, `brand-pulse`, `chat-shimmer` y `sia-orb-spin`.

### 15.5 Reglas de color aplicadas

- El azul petróleo es el color de acción (botón primario, indicador activo, fecha de hoy, burbuja del usuario en el chat).
- Verde (`worked`) y rojo (`not-worked`) marcan los días trabajados y no trabajados. La web amplía su uso a la dirección del dinero: ingresos en verde y gastos en rojo, y también al signo de la ganancia.
- Ámbar (`warn`) indica vencimientos próximos y cambios sin guardar.
- Cada bus tiene un color propio de una paleta de ocho que se usa en pestañas, franjas y gráficos. Esta paleta está sincronizada con el backend e incluye un verde y un rojo, aunque en contextos distintos del estado del día.

### 15.6 Tema oscuro y tono cálido

- Tema oscuro con paleta propia (sección 15.2), aplicado por la clase `.dark` en `<html>`.
- Tono cálido: una capa `body::after` con `mix-blend-mode: multiply` y `pointer-events: none` tiñe toda la interfaz. Intensidades: `low` `rgba(255, 230, 170, 0.22)`, `medium` `rgba(255, 210, 130, 0.40)` y `high` `rgba(255, 185, 85, 0.55)`.

Ambos se añadieron en la fase de rediseño y no forman parte del design system original.

### 15.7 Movimiento y accesibilidad

- `@media (prefers-reduced-motion: reduce)` en `index.css` anula animaciones y transiciones CSS; en Framer Motion se consulta `useReducedMotionPref` para simplificar las variantes.
- Los modales declaran `role="dialog"` y `aria-modal`; `IconButton` y varios botones de solo icono declaran `aria-label`, aunque no es obligatorio en el componente.
- En dispositivos táctiles se desactivan los tooltips y la expansión por hover de la barra lateral.

### 15.8 Divergencias entre la web y el design system

| Aspecto | Design system (`template/`) | Implementación web |
|---|---|---|
| Fuente de interfaz | Manrope | Inter |
| Degradados | Prohibidos | Fondo ambiental, texto destacado, resplandores y `SiaOrb` |
| Radios | 4, 12, 20 y 999 px | 6, 12, 20, 28 y 999 px; muchas tarjetas usan 16 o 18 px |
| Fondo de modales | Tinta al 50 % sin desenfoque | `bg-ink/60` con `backdrop-blur-sm` |
| Vidrio | Solo en elementos flotantes | También en la barra lateral y en tooltips de gráficos |
| Tema oscuro y tono cálido | No existen | Implementados |
| Botón de voz de 96 px | Siempre al alcance del pulgar | En la web el micrófono está dentro del campo del chat |

Se mantienen el azul petróleo como color de acción, JetBrains Mono para importes, Lucide como iconografía, la ausencia de emojis, el tratamiento de "tú", los estados "Trabajó", "No trabajó" y "Sin registro" y el prefijo `S/`.

---

## 16. Build y despliegue

El procedimiento operativo completo se encuentra en [Despliegue y operación](12-despliegue-y-operacion.md).

### 16.1 Scripts

| Script | Comando | Descripción |
|---|---|---|
| `dev` | `vite` | Servidor de desarrollo en el puerto 5173 |
| `build` | `tsc -b && vite build` | Verificación de tipos del proyecto con referencias y build de producción en `dist/` |
| `preview` | `vite preview` | Servidor local del build |

### 16.2 Desarrollo local

[vite.config.ts](../Frontend/vite.config.ts) reenvía `/api` a `http://localhost:8000` con `changeOrigin: true` y `ws: true`, de modo que también se reenvían los WebSockets. Así, en desarrollo el navegador trabaja siempre con el mismo origen y las cookies funcionan sin configuración adicional.

### 16.3 TypeScript

[tsconfig.app.json](../Frontend/tsconfig.app.json) usa `target` ES2022, `moduleResolution: "bundler"`, `jsx: "react-jsx"`, `strict`, `noUnusedLocals`, `noUnusedParameters`, `noFallthroughCasesInSwitch`, `isolatedModules` y `noEmit`. Como el script de build ejecuta `tsc -b`, una importación o variable sin usar, o cualquier error de tipos, impide el build. El historial contiene correcciones de ambos casos: `40c5f57` ("quitar imports no usados") y `7056f80`, que añadió `adelanto_sueldo` a un `Record` de categorías con el mensaje "(build Vercel)".

### 16.4 Variable de entorno

La única variable es `VITE_API_URL`, leída en [apiBase.ts](../Frontend/src/lib/apiBase.ts). Contiene la URL completa del backend sin `/api` y solo se usa para construir las URL de WebSocket. Si no está definida (desarrollo local), se usa `window.location.origin`. No hay archivos `.env` en `Frontend/`; su valor en producción se configura en Vercel y no está en el repositorio.

### 16.5 Producción en Vercel

[vercel.json](../Frontend/vercel.json) define dos reescrituras:

```json
{
  "$schema": "https://openapi.vercel.sh/vercel.json",
  "rewrites": [
    { "source": "/api/:path*", "destination": "https://api.example.com/api/:path*" },
    { "source": "/((?!api/|assets/|worklets/|favicon|robots|sitemap).*)", "destination": "/index.html" }
  ]
}
```

```mermaid
flowchart LR
    N["Navegador"] -->|"HTML, JS, CSS y worklets"| V["Vercel"]
    N -->|"fetch /api/..."| V
    V -->|"reescritura /api/*"| A["Backend en api.example.com"]
    N -->|"WebSocket directo a VITE_API_URL"| A
```

- Las peticiones HTTP se hacen al mismo dominio de la web, y Vercel las reenvía al backend. Para el navegador son peticiones del mismo origen, por lo que las cookies son propias del sitio.
- Cualquier otra ruta que no sea `api/`, `assets/` (salida de Vite), `worklets/` (el AudioWorklet) ni archivos de favicon, robots o sitemap devuelve `index.html`, lo que permite recargar rutas internas de la SPA.
- Vercel no reenvía WebSockets, según el comentario de [apiBase.ts](../Frontend/src/lib/apiBase.ts), por lo que el chat y el dictado se conectan directamente a `VITE_API_URL` con `wss://`. Para que esas conexiones se autentiquen, la cookie `bov_access` debe ser válida para el host de `VITE_API_URL`; el backend permite configurar su dominio con `AUTH_COOKIE_DOMAIN` (ver [Backend](06-backend.md)). Los valores de producción no están en el repositorio.
- El comentario de `apiBase.ts` menciona Railway como destino y pone como ejemplo una URL de `railway.app`, mientras que `vercel.json` apunta al dominio `api.example.com`. Desde el frontend no puede determinarse qué infraestructura hay detrás de ese dominio.

---

## 17. Convenciones del código

- Un archivo por página en `pages/` y componentes agrupados por dominio en `components/<dominio>/`; los dominios `gastos`, `invoices` y `documents` tienen un `shared.tsx` con constantes, etiquetas y utilidades comunes (en `dashboard` no existe; `ExpensesBreakdown` y `ExpensesDrillDownModal` declaran cada uno sus propias etiquetas de categoría).
- Toda llamada REST pasa por el objeto `api`; los componentes no construyen URLs de la API a mano, salvo el WebSocket y las descargas de documentos generados.
- Claves de React Query jerárquicas que empiezan por el nombre del dominio.
- Formularios con `useState` y validación manual; los errores se muestran en línea.
- Los hooks se declaran antes de cualquier `return` condicional. `DayDetail.tsx` documenta un error de pantalla en blanco causado por incumplir esta regla.
- Modales siempre a través de `ModalShell`; menús y tooltips en portales para evitar recortes por `overflow` o `transform`.
- Comentarios en español que explican el motivo de las decisiones, a menudo citando el error que corrigen.
- Textos de la interfaz en español neutro con "tú"; el commit `5013bda` eliminó el voseo de la interfaz y de Sia, y los cambios aún sin confirmar corrigen restos ("Pregúntale a Sia", "habla tranquilo").
- Sin pruebas automatizadas ni linter configurado; la calidad se apoya en el modo estricto de TypeScript (ver [Pruebas y calidad](13-pruebas-y-calidad.md)).

---

## 18. Observaciones técnicas y limitaciones conocidas

| Observación | Detalle |
|---|---|
| Chat sin invalidación de datos | Las escrituras de Sia no invalidan calendario, dashboard ni gastos (sección 10.3) |
| Reconexión sin retroceso | `useChat` reintenta cada 1,5 s indefinidamente si el backend no responde |
| Sin renovación del token en sesión | 8 horas después del último inicio de sesión o recarga de la página, la primera petición recibe 401 y el usuario vuelve a `/login` aunque la cookie de renovación siga vigente |
| Sondeo de conversaciones | `ConversationList` consulta la lista cada 5 s mientras está montada |
| Sin enlaces profundos | No hay rutas con parámetros; el botón "Ver ... en la biblioteca" de los avisos lleva a la lista general |
| Categoría sin etiqueta | `ExpensesBreakdown` no define etiqueta ni color para `adelanto_sueldo`, que se muestra con su clave interna y un color neutro; el desglose (`ExpensesDrillDownModal`) sí la incluye |
| Herramientas sin etiqueta | Cuatro herramientas del backend se muestran como "Acción" en el chat (sección 13.4) |
| Atajo anunciado no implementado | El tooltip del botón de fijar la barra lateral indica "Colapsar (Ctrl+B)", pero no existe ningún manejador de teclado para ese atajo |
| Texto desactualizado | Sin buses, el calendario sugiere crearlos desde `POST /api/buses`, aunque ya existe la página `/buses` |
| Tipo desalineado | `ClientWsMessage` en `types.ts` no incluye `invoice_id` ni `tts_enabled`; no se usa para construir el mensaje, que se arma como objeto genérico en `useChat` |
| Comentario desactualizado | La cabecera de `SlidePreviewCard.tsx` indica que la vista previa vive una hora, mientras que el backend la reconstruye sin límite (sección 14.1) |
| Favicon fuera de `public/` | `index.html` referencia `/template/assets/logo-mark.svg`; no se ejecutó un build para verificar que el archivo se incluya en `dist/` |
| Funciones sin uso | Siete funciones de `api` y `useTts().speak` (sección 7.5) |
| Opacidad sobre colores con variables | Tailwind 3 no genera las clases con modificador de opacidad cuando el color es una variable CSS (`bg-warn-bg/60`, `bg-not-worked-bg/60`, `border-brand/20`, `focus-visible:ring-brand/25`, `bg-bg-deep/60`): esas clases no producen ningún estilo. Varias pantallas las usan, por ejemplo en los avisos de error con fondo y en el anillo de foco de los inputs, que en la práctica no se ven. La pantalla Facturación usa en su lugar los tokens sin opacidad (`bg-warn-bg`, `bg-info-bg`), colores `rgba` explícitos y `shadow-ring-focus` |
| Página montada dos veces al navegar | `AppLayout` envuelve `<Outlet />` en `AnimatePresence mode="wait"`: durante la animación de salida, el `<Outlet />` del elemento que sale ya muestra la página nueva, así que la página destino se monta dos veces (una en el elemento que sale y otra en el que entra). Se repiten consultas y efectos de montaje; `NuevaPreliminarPage` lo tiene en cuenta para no anunciar como "recuperado" un borrador recién guardado |

---

## 19. Diferencias con la documentación anterior

El archivo [ARCHITECTURE.md](../ARCHITECTURE.md) de la raíz contiene una sección sobre el frontend que ya no refleja el código:

| `ARCHITECTURE.md` indica | Código actual |
|---|---|
| Fuente Manrope | Inter |
| Radios `sm: 4px` | `sm: 6px`, y existe `xl: 28px` |
| Token CSRF en `localStorage` | Cookie `bov_csrf` más un valor en memoria; nada en `localStorage` |
| `useStt` con Whisper | WebSocket `/api/stt/ws` con PCM de 16 kHz; el backend ([stt_ws.py](../Backend/src/bovapp/api/stt_ws.py)) hace de proxy hacia ElevenLabs Scribe Realtime (modelo `scribe_v2_realtime`) |
| `useTts` con cola de audio | Un solo audio a la vez, recibido como frame binario del WebSocket del chat |
| El WebSocket encola mensajes mientras hay un turno pendiente | El campo se deshabilita durante el turno y `sendMessage` no encola si no hay conexión |
| `types.ts` de unas 200 líneas | 958 líneas |
| Omite `apiBase.ts`, `busColors.ts`, `useLongPress`, `useMediaQuery`, `useSidebarPin`, `useTheme`, `SiaFab`, `SiaOrb`, `FeelingMenu`, `Tooltip`, `MonthlyRateBanner`, `CardContextMenu`, `RenameDialog` | Todos existen y se describen en este documento |

---

## 20. Guía rápida para extender el frontend

Agregar una página:

1. Crear `src/pages/NuevaPage.tsx` usando `TopBar` para la cabecera.
2. Registrar la ruta dentro de la ruta de layout protegida en [App.tsx](../Frontend/src/App.tsx).
3. Añadir la entrada al arreglo de ítems de [Sidebar.tsx](../Frontend/src/components/Sidebar.tsx) con un icono de Lucide.

Consumir un endpoint nuevo:

1. Declarar los tipos de petición y respuesta en [types.ts](../Frontend/src/lib/types.ts), con importes como `string` y fechas como `YYYY-MM-DD`.
2. Añadir la función al objeto `api` de [api.ts](../Frontend/src/lib/api.ts) usando `http` o `httpForm`, para heredar cookies, CSRF y el manejo de 401. Si un 409 es un resultado esperado, devolver una unión discriminada como `uploadDocument`.
3. Leer con `useQuery` y una clave que empiece por el dominio; escribir con `useMutation` e invalidar en `onSuccess` todas las claves cuyos datos cambien, incluidos `["calendar"]` y `["dashboard"]` cuando se alteren importes.
4. Mostrar los errores con `apiErrorMessage`.
5. Ejecutar `npm run build` antes de publicar, porque `noUnusedLocals` y `noUnusedParameters` detienen el build ante cualquier símbolo sin usar.
