# Documentación técnica de la app Android

**Proyecto:** BovApp, sistema de gestión de flota de buses con asistente de voz
**Autor:** Fabricio Obando Gamboa
**Versión del documento:** 1.0, septiembre de 2026

---

## 1. Propósito y alcance

Este documento describe la aplicación Android nativa de BovApp: su estructura de paquetes, su arquitectura interna, la navegación, la capa de red, la gestión de sesión, el funcionamiento sin señal, cada pantalla principal, el asistente de voz Sia en el teléfono, el escáner de documentos, el tema visual, la compilación y las pruebas. Está dirigido al jurado que evalúa el proyecto y al desarrollador que necesita modificar la app.

La app es el cliente de campo del sistema. Está pensada para el propietario de la flota, una persona mayor que prefiere hablar a escribir y que trabaja con señal irregular. Por eso arranca directamente en Sia, muestra una tarjeta de confirmación antes de guardar lo dicho por voz y conserva datos locales para seguir operando sin conexión.

### 1.1 Base del análisis

- La descripción corresponde al código de la carpeta `Bovapp/` de la copia local del proyecto al 28 de septiembre de 2026.
- La carpeta `Bovapp/` está excluida del repositorio git (regla `/Bovapp/` en el `.gitignore` raíz) y no tiene un repositorio propio. Los enlaces a archivos de la app que aparecen en este documento solo funcionan en la copia local del autor, y no existe historial de commits que permita fechar los cambios de la app.
- Salvo indicación contraria, las rutas de las tablas son relativas al paquete base `Bovapp/app/src/main/java/com/bova/Bovapp/`.
- La app consume algunos endpoints que solo existen en la versión en desarrollo del backend (cambios locales posteriores al commit `2bd46bf`, ver [Arquitectura del sistema](03-arquitectura.md)): la reclasificación entre Facturas y Documentos (`POST /api/invoices/from-document/{document_id}` y `POST /api/library/documents/from-invoice/{invoice_id}`), la localización por huella `GET /api/library/locate` y el parámetro `archive` de `POST /api/invoices`. El cliente incluye código de compatibilidad para servidores que aún no los tienen (secciones 6.4, 11.1 y 11.4).

### 1.2 Documentos relacionados

| Tema | Documento |
|---|---|
| Tecnologías y versiones de todo el sistema | [Stack tecnológico](02-stack-tecnologico.md) |
| Ubicación de la app en la arquitectura global y flujos de extremo a extremo | [Arquitectura del sistema](03-arquitectura.md) |
| Descripción detallada de los patrones aplicados en Android | [Patrones de diseño](04-patrones-de-diseno.md) |
| Contrato completo de cada endpoint | [Referencia de la API](07-referencia-api.md) |
| Lógica del agente, modo rápido y herramientas en el servidor | [Asistente Sia](08-asistente-sia.md) |
| Cliente web, con el que Android mantiene paridad funcional | [Documentación técnica del frontend web](09-frontend-web.md) |
| Estrategia de pruebas del sistema | [Pruebas y aseguramiento de la calidad](13-pruebas-y-calidad.md) |
| Deuda técnica y trabajo futuro | [Decisiones técnicas, limitaciones y trabajo futuro](14-decisiones-y-limitaciones.md) |

---

## 2. Ficha técnica

| Aspecto | Valor | Fuente |
|---|---|---|
| Identificador de aplicación y `namespace` | `com.bova.Bovapp` | [app/build.gradle.kts](../Bovapp/app/build.gradle.kts) |
| Nombre visible | `Bovapp` | `res/values/strings.xml` |
| Versión | `versionCode 1`, `versionName "1.0"` | [app/build.gradle.kts](../Bovapp/app/build.gradle.kts) |
| SDK | `compileSdk 36`, `targetSdk 36`, `minSdk 26` (Android 8.0) | [app/build.gradle.kts](../Bovapp/app/build.gradle.kts) |
| Lenguaje e interfaz | Kotlin 2.1.20, Jetpack Compose (BOM 2024.12.01) y Material 3 | [libs.versions.toml](../Bovapp/gradle/libs.versions.toml) |
| Arquitectura | MVVM con repositorios, una sola `Activity`, inyección de dependencias con Hilt 2.52 | Sección 4 |
| Red | Retrofit 2.11.0, OkHttp 4.12.0 y kotlinx.serialization 1.7.3 | Sección 6 |
| Servidor | `https://api.example.com/`, constante en [BovApiConfig.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/api/BovApiConfig.kt) | Sección 6.1 |
| Persistencia local | `EncryptedSharedPreferences`, `SharedPreferences`, archivos JSON y PDF; sin base de datos | Sección 8 |
| Pantalla de arranque | Sia (ruta `voice`) | [MainActivity.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/MainActivity.kt) |
| Tamaño del código | 127 archivos Kotlin en `src/main` (42 049 líneas), 18 ViewModels, 30 clases `@Singleton`, interfaz Retrofit con 70 métodos | Conteo sobre el código |
| Pruebas | Una clase de pruebas unitarias con 14 casos | Sección 15 |

---

## 3. Estructura del proyecto

### 3.1 Proyecto Gradle

El proyecto tiene un único módulo de aplicación, `:app`:

```text
Bovapp/
  settings.gradle.kts            nombre del proyecto, módulo :app y repositorios
  build.gradle.kts               registra los plugins con apply false
  gradle.properties              memoria de Gradle (4 GB), AndroidX, estilo Kotlin oficial
  gradle/libs.versions.toml      catálogo de versiones
  gradle/wrapper/                Gradle 8.12
  gradle/gradle-daemon-jvm.properties   JVM 21 para el daemon de Gradle
  app/
    build.gradle.kts             configuración del módulo
    download-tflite.gradle.kts   descarga de un modelo TFLite heredado (sección 14.5)
    proguard-rules.pro           plantilla sin reglas propias
    src/main/AndroidManifest.xml
    src/main/java/com/bova/Bovapp/   código Kotlin
    src/main/res/                recursos
    src/test/                    pruebas unitarias en la JVM
    src/androidTest/             prueba instrumentada de plantilla
```

En la raíz de `Bovapp/` hay además carpetas y archivos que no participan en la compilación: `scanner_backup_/` y `scanner_backup_20260901/` (copia del escáner propio que se eliminó, sección 12.1) y `layout-after.txt` (volcado de accesibilidad de una versión anterior de la pantalla de inicio).

### 3.2 Paquetes

| Paquete | Archivos | Líneas | Responsabilidad |
|---|---|---|---|
| (raíz) | 2 | 548 | `BovApplication` (`@HiltAndroidApp`, sin lógica) y `MainActivity` (compuerta de sesión, grafo de navegación y barra inferior) |
| `di` | 2 | 139 | Módulos Hilt: `NetworkModule` y `AuthBindingModule` |
| `data/api` | 14 | 1 589 | Interfaz Retrofit `BovApi`, `BovApiConfig`, `ApiResult` (errores y utilidades JSON) y los DTO en `dto/` |
| `data/auth` | 7 | 848 | Sesión: `TokenProvider`, `TokenStore`, `AuthInterceptor`, `TokenAuthenticator`, `AuthRepository`, `AuthState`, `SessionRefresher` |
| `data/audio` | 3 | 420 | Captura de micrófono (`AudioRecorder`), conversión a WAV y permiso de grabación |
| `data/voice` | 7 | 1 208 | Clientes de voz: WebSocket de transcripción y de chat, transcripción por lotes, reproductores y preferencias |
| `data/scan` | 5 | 1 426 | Gestor local de escaneos y su sincronización con el servidor |
| `data/files` | 2 | 478 | Lectura de archivos locales (`LocalFiles`) y caché de archivos del servidor (`RemoteFiles`) |
| `data/invoice` | 5 | 731 | Facturas: repositorio, modelos y el flujo heredado de subida desde Sia |
| `data/library` | 2 | 281 | Biblioteca de documentos |
| `data/calendar`, `data/expense`, `data/bus`, `data/home`, `data/dashboard`, `data/notification` | 11 | 1 299 | Repositorios y modelos de dominio del calendario, movimientos, buses, inicio, resumen y avisos |
| `data/report`, `data/document`, `data/attachment` | 4 | 520 | Descarga de informes, apertura de documentos generados por Sia y adjuntos del chat |
| `ui/screens` | 7 | 6 409 | Pantallas de nivel superior: inicio de sesión, Inicio, Calendario, Resumen, Sia y dos pantallas heredadas |
| `ui/voice` | 6 | 5 156 | `VoiceRecorderViewModel`, tarjetas de respuesta, flujo de factura por voz, historial, animación y cámara |
| `ui/calendar` | 9 | 4 816 | Subcomponentes del calendario y detalle del día (`day/`) |
| `ui/movement` | 4 | 2 352 | Hoja de edición de gastos e ingresos y reparto de gastos compartidos |
| `ui/invoices`, `ui/library`, `ui/scans` | 14 | 7 397 | Facturas, Documentos y "Mis escaneos" |
| `ui/expenses`, `ui/notifications`, `ui/buses`, `ui/more` | 9 | 3 273 | Gastos, Avisos, Buses y pestaña Más |
| `ui/dashboard`, `ui/home`, `ui/auth`, `ui/summary` | 4 | 759 | ViewModels de Resumen, Inicio, inicio de sesión y un ViewModel heredado |
| `ui/theme` | 3 | 401 | Colores, esquema Material 3 y tipografía |
| `ui/components` | 3 | 1 608 | Componentes reutilizables y selectores de archivo |
| `ui/util` | 4 | 391 | Formato de montos, fechas, etiquetas y tiempo relativo |

Los archivos más grandes son [VoiceScreen.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/screens/VoiceScreen.kt) (3 080 líneas) y [VoiceRecorderViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/voice/VoiceRecorderViewModel.kt) (2 165 líneas). Las pantallas Inicio, Calendario, Resumen, Sia y el inicio de sesión viven en `ui/screens` con sus ViewModels en paquetes aparte, mientras que la pestaña Más y las demás funcionalidades agrupan pantalla y ViewModel en su propio paquete (`ui/more`, `ui/invoices`, `ui/library`, etc.).

### 3.3 Recursos

- `values/strings.xml` solo define `app_name`. Todos los textos de la interfaz están escritos directamente en Kotlin, en español con tratamiento de "tú".
- `values/themes.xml` define `Theme.Bovapp`, que hereda (a través de `Base.Theme.Bovapp`) de `Theme.Material3.DayNight.NoActionBar` sin personalizarlo; el tema real se aplica en Compose (sección 13). `values-night/themes.xml` y `values/colors.xml` (solo `black` y `white`) son restos de la plantilla.
- `values/font_certs.xml` contiene los certificados del proveedor de fuentes descargables de Google.
- `raw/thinking_loop.mp3` es el sonido en bucle que se reproduce mientras Sia procesa.
- `xml/file_paths.xml`, `xml/backup_rules.xml` y `xml/data_extraction_rules.xml` configuran el `FileProvider` y el respaldo (sección 14.4).
- `layout/activity_main.xml` es la plantilla original del asistente de Android Studio y no se usa: `MainActivity` construye la interfaz con `setContent`.

---

## 4. Arquitectura

### 4.1 Capas

La app sigue el patrón MVVM con repositorios y un flujo de datos unidireccional. Las pantallas Compose observan el estado que exponen los ViewModels; los ViewModels llaman a repositorios y clientes de la capa de datos; los repositorios hablan con el backend a través de Retrofit o con el almacenamiento local. No existe una capa explícita de casos de uso.

```mermaid
flowchart TB
    subgraph UI["Capa de interfaz"]
        ACT["MainActivity y BovAppRoot"]
        SCR["Pantallas y hojas Compose"]
        VM["ViewModels con StateFlow"]
    end
    subgraph DATA["Capa de datos"]
        REPO["Repositorios por dominio"]
        SCANS["ScanRepository y ScanUploader"]
        VOICE["AudioRecorder, SttClient, ChatWsClient, TtsPlayer"]
        API["BovApi sobre Retrofit y OkHttp"]
        AUTH["AuthInterceptor y TokenAuthenticator"]
        LOCAL["Almacenamiento local cifrado y archivos"]
    end
    MLK["ML Kit Document Scanner"]
    BACK["API BovApp"]

    ACT --> SCR
    SCR --> VM
    SCR --> MLK
    VM --> REPO
    VM --> SCANS
    VM --> VOICE
    SCANS --> REPO
    SCANS --> LOCAL
    REPO --> API
    REPO --> LOCAL
    API --> AUTH
    AUTH -->|"HTTPS con Bearer"| BACK
    VOICE -->|"WSS con token en la URL"| BACK
```

### 4.2 Inyección de dependencias con Hilt

- [BovApplication.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/BovApplication.kt) está anotada con `@HiltAndroidApp` y `MainActivity` con `@AndroidEntryPoint`.
- Solo hay dos módulos, ambos instalados en `SingletonComponent`:
  - [NetworkModule.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/di/NetworkModule.kt) provee `Json`, `HttpLoggingInterceptor`, `OkHttpClient`, `Retrofit` y `BovApi`.
  - [AuthBindingModule.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/di/AuthBindingModule.kt) enlaza la interfaz `TokenProvider` con su implementación `TokenStore` mediante `@Binds`.
- El resto de dependencias se construye con `@Inject constructor`. Hay 30 clases `@Singleton`: repositorios, cargadores de archivos, clientes de voz, almacenes de preferencias, `RemoteFiles`, `ScanUploader`, `SessionRefresher` y `LibraryOfflineCache`, entre otras.
- Los 18 ViewModels usan `@HiltViewModel` y se obtienen en Compose con `hiltViewModel()`, a veces con una clave (`key`) para tener una instancia por bus y fecha o por movimiento.
- Dos decisiones rompen ciclos de dependencias y están documentadas en el código: `TokenAuthenticator` recibe `Provider<Json>` en lugar de `Json`, y `TokenProvider` expone `hasSession: StateFlow<Boolean>` para que `AuthRepository` detecte un cierre de sesión forzado sin que el autenticador dependa del repositorio.

| ViewModel | Dependencias inyectadas |
|---|---|
| `AuthViewModel` | `AuthRepository` |
| `HomeViewModel` | `HomeRepository`, `AuthRepository` |
| `CalendarViewModel` | `CalendarRepository`, `ReportDownloader`, `RemoteFiles`, `SavedStateHandle` |
| `DayDetailViewModel` | `CalendarRepository`, `MovementRepository` |
| `DashboardViewModel` | `DashboardRepository`, `BusRepository`, `MovementRepository` |
| `MovementEditViewModel` | `MovementRepository`, `BusRepository`, `InvoiceRepository`, `RemoteFiles`, contexto |
| `ExpensesViewModel` | `MovementRepository`, `InvoiceRepository`, `BusRepository`, `SavedStateHandle`, contexto |
| `InvoicesViewModel` | `InvoiceRepository`, `BusRepository`, contexto |
| `InvoiceDetailViewModel` | `SavedStateHandle`, `InvoiceRepository`, `BusRepository`, `MovementRepository`, `RemoteFiles` |
| `DocumentsViewModel` | `LibraryRepository`, `BusRepository`, `NotificationRepository`, `LibraryOfflineCache`, contexto |
| `DocumentDetailViewModel` | `SavedStateHandle`, `LibraryRepository`, `BusRepository`, `NotificationRepository`, `RemoteFiles`, `LibraryOfflineCache`, contexto |
| `NotificationsViewModel`, `MoreViewModel` | `NotificationRepository` |
| `BusesViewModel` | `BusRepository` |
| `ScansViewModel` | `ScanRepository`, `ScanUploader` |
| `ScanDetailViewModel` | `SavedStateHandle`, `ScanRepository`, `ScanUploader`, contexto |
| `SummaryViewModel` | `DashboardRepository` (sin uso, sección 16) |
| `VoiceRecorderViewModel` | `AudioRecorder`, `SttClient`, `BatchSttClient`, `ChatWsClient`, `VoiceConversationStore`, `BovApi`, `TtsPlayer`, `VoicePreferences`, `ThinkingSoundPlayer`, `InvoiceUploader`, `ScanUploader`, `CalendarRepository`, `GeneratedDocumentOpener`, `ChatAttachmentUploader`, `SessionRefresher` |

`VoiceRecorderViewModel` es el componente con más dependencias porque orquesta todo el asistente de voz (sección 10).

### 4.3 Convenciones de la capa de datos

- **Repositorios.** Cada dominio tiene un repositorio `@Singleton` que recibe `BovApi` y expone funciones `suspend` que devuelven `kotlin.Result<T>`. Las llamadas pasan por `apiCall` o `apiCallUnit` (sección 6.4), que convierten cualquier fallo en una excepción tipada con un mensaje en español.
- **DTO frente a modelo de dominio.** Los DTO de `data/api/dto/` son `@Serializable data class` con propiedades en `snake_case` idénticas al JSON, casi todas anulables o con valor por defecto para tolerar cambios del backend. Los repositorios los convierten a modelos de dominio en `camelCase`, con `LocalDate`, `Instant` y enumeraciones, mediante funciones privadas `toDomain()` o equivalentes.
- **Montos.** El backend serializa los `Decimal` como cadenas (por ejemplo `"123.45"`). Los DTO los declaran como `Double`, porque kotlinx.serialization acepta números entre comillas al decodificar (lo verifica una prueba unitaria). Al enviar, los montos se escriben siempre como cadena con dos decimales y redondeo `HALF_UP` mediante `Money.toApi`. En la capa de datos, los montos de entrada son `BigDecimal`.
- **Nulos explícitos.** El `Json` de la app usa `explicitNulls = false`, por lo que una `data class` omite los campos nulos. Para vaciar un campo en un `PATCH` hace falta enviar `null` de forma explícita; por eso los cuerpos parciales se arman a mano con `jsonBody { ... }` (sección 6.5).
- **Fechas.** Las fechas de negocio viajan como `YYYY-MM-DD`. Los instantes del servidor se convierten a la fecha local del teléfono con `parseDateTimeToLocalDateOrNull` para evitar el corrimiento de un día por la zona horaria UTC-5.

### 4.4 Estado y eventos en la interfaz

Las pantallas comparten un conjunto de convenciones:

- Cada ViewModel mantiene un `MutableStateFlow` privado con un estado inmutable (`data class` o `sealed interface` con variantes `Loading`, `Loaded` y `Error`) y expone un `StateFlow` público. La interfaz lo observa con `collectAsStateWithLifecycle()` y las acciones del usuario son métodos públicos del ViewModel.
- Los eventos de una sola vez (mensajes, abrir un archivo, navegar) se emiten con `Channel(BUFFERED).receiveAsFlow()` o con un `StateFlow<String?>` que la interfaz consume y limpia.
- Varios ViewModels distinguen modos de carga: carga inicial con indicador grande, refresco manual con `PullToRefreshBox` de Material 3 y refresco silencioso al volver a la pantalla (`ON_RESUME`). Si un refresco falla y ya había datos, se conservan y se avisa con un mensaje en lugar de mostrar un error a pantalla completa.
- Para descartar respuestas obsoletas se usan contadores de generación y la cancelación del trabajo anterior (por ejemplo, al cambiar de mes o de bus en el calendario).
- Las hojas modales que guardan datos no se pueden cerrar mientras la operación está en curso (`confirmValueChange` y un `BackHandler` propio).
- `rememberSaveable` y `SavedStateHandle` preservan formularios y filtros ante la rotación de pantalla.

El análisis de estos patrones como solución de diseño está en [Patrones de diseño](04-patrones-de-diseno.md).

---

## 5. Arranque y navegación

### 5.1 `MainActivity` y compuerta de sesión

[MainActivity.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/MainActivity.kt) es la única `Activity`. En `onCreate` activa el dibujo de borde a borde (`enableEdgeToEdge()`), desactiva el contraste forzado de la barra de navegación en Android 10 o superior y monta `BovAppTheme { BovAppRoot() }`.

`BovAppRoot` observa el estado de sesión global (`AuthState`, sección 7) y decide qué mostrar:

```mermaid
flowchart LR
    P["Arranque del proceso"] --> I["Initializing: SplashScreen"]
    I -->|"sin token guardado"| O["LoggedOut: LoginScreen"]
    I -->|"sesión válida o sin señal con usuario guardado"| L["LoggedIn: BovAppNavigation"]
    O -->|"inicio de sesión correcto"| L
    L -->|"cierre de sesión o refresh rechazado"| O
```

El `NavController` se crea dentro de `BovAppNavigation`. Cuando la sesión termina, todo el grafo se desmonta; al volver a entrar se crea desde cero, de modo que no queda la pila de navegación del usuario anterior.

### 5.2 Rutas

La navegación usa Navigation Compose 2.8.5 con rutas de texto, un único `NavHost` y `startDestination = "voice"`: al abrir la app se entra directamente a hablar con Sia. No hay enlaces profundos.

| Ruta | Pantalla | Argumento | Acceso |
|---|---|---|---|
| `voice` | `VoiceScreen` | Ninguno | Arranque; micrófono central de la barra; caja "Di un gasto o pregunta…" de Inicio |
| `home` | `HomeScreen` | Ninguno | Pestaña "Inicio"; raíz de la pila después de cerrar Sia |
| `calendar?busId={busId}` | `CalendarScreen` | `busId` entero, opcional, `-1` por defecto | Pestaña "Calendario"; tarjeta de un bus en Inicio |
| `dashboard` | `DashboardScreen` | Ninguno | Pestaña "Resumen" |
| `more` | `MoreScreen` | Ninguno | Pestaña "Más" |
| `expenses` | `ExpensesScreen` | Ninguno | Más |
| `invoices` | `InvoicesScreen` | Ninguno | Más |
| `invoice_detail/{invoiceId}` | `InvoiceDetailScreen` | `invoiceId` entero | Facturas, Gastos, detalle de escaneo, otra factura (posible duplicado), documento reclasificado |
| `documents` | `DocumentsScreen` | Ninguno | Más |
| `document_detail/{documentId}` | `DocumentDetailScreen` | `documentId` entero | Documentos, Avisos, detalle de escaneo, factura reclasificada |
| `scans` | `ScansListScreen` | Ninguno | Más, Documentos, hoja de cámara de Sia |
| `scan_detail/{scanId}` | `ScanDetailScreen` | `scanId` texto (UUID) | Mis escaneos; Sia después de guardar un escaneo |
| `notifications` | `NotificationsScreen` | Ninguno | Más; banner de avisos de Inicio |
| `buses` | `BusesScreen` | Ninguno | Más |
| `summary` | `SummaryScreen` | Ninguno | Registrada, pero ninguna pantalla navega a ella |

```mermaid
flowchart LR
    V["voice"] -->|"cerrar Sia"| H["home"]
    H -->|"Hablar"| V
    H --> C["calendar"]
    H --> D["dashboard"]
    H --> M["more"]
    H --> N["notifications"]
    M --> E["expenses"]
    M --> INV["invoices"]
    M --> DOC["documents"]
    M --> S["scans"]
    M --> N
    M --> B["buses"]
    INV --> ID["invoice_detail"]
    E --> ID
    DOC --> DD["document_detail"]
    DOC --> S
    N --> DD
    V --> S
    V --> SD["scan_detail"]
    S --> SD
    SD --> ID
    SD --> DD
    ID -->|"mover a Documentos"| DD
    DD -->|"mover a Facturas"| ID
```

### 5.3 Barra inferior y reglas de navegación

- La barra `BovTabBar` tiene cinco elementos: Inicio, Calendario, Hablar (botón central destacado que abre Sia), Resumen y Más (con un contador de avisos sin leer). Se dibuja como una capa flotante sobre el contenido, con efecto de vidrio, y solo aparece en las cuatro rutas de pestaña (`home`, `calendar`, `dashboard`, `more`). Tampoco aparece en el primer cuadro, para que no se vea un instante sobre la pantalla de Sia al abrir la app.
- `navigateToTab(route)` navega con `popUpTo("home") { saveState = true }`, `launchSingleTop` y `restoreState`: la pila no crece al saltar entre pestañas y cada pestaña recuerda su estado.
- `closeVoice()` vuelve a Inicio si ya está en la pila. Si no está (porque Sia fue la pantalla de arranque), navega a Inicio eliminando Sia de la pila, de modo que Inicio queda como raíz y el botón "atrás" en Inicio cierra la app. En la ruta `voice`, un `BackHandler` llama a `closeVoice()`.
- `openBusCalendar(busId)` descarta el estado guardado de la pestaña Calendario (`clearBackStack`) antes de abrir el calendario del bus elegido, para que no se restaure otro bus.
- `ifOnTop(entry) { ... }` ejecuta una acción de navegación solo si la pantalla que la pide sigue en la cima de la pila. Evita dobles toques y navegaciones provocadas por avisos tardíos de pantallas que ya no están a la vista.
- Cuando una factura se mueve a Documentos, su detalle se reemplaza por el del documento (`popUpTo` inclusivo sobre la ruta de detalle), y lo mismo en sentido inverso.
- Resumen se refresca en silencio al volver a la pestaña (`ON_RESUME`) si ya tenía datos, para reflejar lo que se registró con Sia.

### 5.4 Contador de avisos compartido

`MoreViewModel` se crea una sola vez al nivel de `BovAppNavigation` y alimenta el contador de la pestaña Más, la fila "Avisos" y el banner de Inicio. Consulta `GET /api/notifications/counts`:

- Sondea cada 60 s (`POLL_INTERVAL_MS`) solo mientras alguien observa el contador (`subscriptionCount` combinado con `flatMapLatest`), serializa las consultas (`conflate`) y descarta ticks repetidos con menos de 2 s de diferencia.
- Al volver a la app (`ON_RESUME`) refresca si el último dato tiene más de 2 s; al llegar a Inicio o Más, si tiene más de 15 s (`STALE_AFTER_MS`); al salir de Avisos refresca siempre.
- Si una consulta falla, conserva el último número. Al cerrar sesión se reinicia con `reset()`.

---

## 6. Capa de red

### 6.1 Configuración del cliente HTTP

| Elemento | Valor | Archivo |
|---|---|---|
| URL base | `https://api.example.com/` | [BovApiConfig.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/api/BovApiConfig.kt) |
| Tiempo de conexión | 30 s (`HTTP_TIMEOUT_SECONDS`) | Mismo archivo |
| Tiempo de lectura y escritura | 60 s (`HTTP_READ_TIMEOUT_SECONDS`), pensado para OCR, informes y subidas | Mismo archivo |
| Ruta de renovación | `api/auth/refresh-mobile` (`REFRESH_PATH`) | Mismo archivo |
| Serialización | `Json { ignoreUnknownKeys = true; explicitNulls = false; prettyPrint = false }` con el conversor de kotlinx.serialization para Retrofit | [NetworkModule.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/di/NetworkModule.kt) |
| Registro de tráfico | `HttpLoggingInterceptor` con nivel `BODY` si la app es depurable y `BASIC` en otro caso; cabecera `Authorization` redactada | Mismo archivo |
| Cadena de OkHttp | `AuthInterceptor`, luego el interceptor de registro, y `TokenAuthenticator` como autenticador | Mismo archivo |

La URL base es una constante: no hay variantes de compilación por entorno. Para apuntar a un backend local hay que cambiar la constante y permitir temporalmente tráfico en texto plano, ya que el manifiesto no declara `usesCleartextTraffic` ni una configuración de seguridad de red.

### 6.2 Interfaz `BovApi`

[BovApi.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/api/BovApi.kt) declara 70 funciones `suspend` que devuelven `Response<T>`. La tabla las agrupa por dominio; el contrato de cada endpoint está en [Referencia de la API](07-referencia-api.md).

| Dominio | Endpoints | Consumidor principal |
|---|---|---|
| Sesión | `POST api/auth/login-mobile`, `POST api/auth/refresh-mobile`, `GET api/auth/me` | `AuthRepository`, `SessionRefresher` |
| Inicio | `GET api/home/snapshot` | `HomeRepository` |
| Buses | `GET`, `POST api/buses`; `PATCH`, `DELETE api/buses/{id}` | `BusRepository` |
| Calendario y tarifas | `GET api/calendar`; `GET`, `POST api/records`; `PATCH`, `DELETE api/records/{id}`; `POST api/tarifas/change`; `PUT api/monthly-notes`; `PUT`, `DELETE api/monthly-rates`; `GET api/payroll/week` | `CalendarRepository` |
| Movimientos | `GET`, `POST api/expenses`; `GET`, `PATCH`, `DELETE api/expenses/{id}`; `POST api/extra-incomes`; `GET`, `PATCH`, `DELETE api/extra-incomes/{id}` | `MovementRepository` |
| Resumen e informes | `GET api/dashboard`, `GET api/dashboard/caja-chica`, `GET api/reports/download`, `GET api/reports/download-zip` | `DashboardRepository`, `ReportDownloader` |
| Facturas | `GET`, `POST api/invoices`; `GET`, `PATCH`, `DELETE api/invoices/{id}`; `GET api/invoices/{id}/duplicates`; `GET api/invoices/{id}/file`; `GET api/invoices/for-movement`; `POST api/invoices/{id}/register-as-expense` y `register-as-income`; `POST api/invoices/attach-to-expense/{expense_id}` y `attach-to-income/{income_id}`; `POST api/invoices/{invoice_id}/link-to-expense/{expense_id}` y `link-to-income/{income_id}`; `POST api/invoices/from-document/{document_id}` | `InvoiceRepository`, `InvoiceUploader`, `RemoteFiles` |
| Documentos | `GET api/library/folders`; `GET`, `POST api/library/documents`; `GET`, `PATCH`, `DELETE api/library/documents/{id}`; `GET api/library/documents/{id}/file`; `POST api/library/documents/from-invoice/{invoice_id}`; `GET api/library/locate` | `LibraryRepository`, `RemoteFiles`, `ScanUploader` |
| Avisos | `GET api/notifications`, `GET api/notifications/counts`, `POST api/notifications/mark-all-seen`, `DELETE api/notifications/{id}`, `POST api/notifications/reconcile` | `NotificationRepository` |
| Voz y Sia | `POST api/stt/transcribe`, `POST api/voice/confirm`, `POST api/tts`, `GET api/conversations`, `GET api/documents/{download_id}/download`, `POST api/uploads/pdf` | `BatchSttClient`, `VoiceRecorderViewModel`, `GeneratedDocumentOpener`, `ChatAttachmentUploader` |

Cuatro rutas tienen dos firmas en la interfaz: según los comentarios del código, una corresponde al flujo de voz original y la otra a las pantallas de paridad con la web. Son `POST api/invoices` (`uploadInvoice`, que devuelve un `JsonObject` genérico, y `uploadInvoiceWithOptions`, tipada y con `archive`), `POST api/library/documents` (`uploadDocument` y `uploadDocumentFull`), `register-as-expense` y `PATCH api/invoices/{id}`. `refreshMobile` no tiene usos y `uploadDocument` solo lo invoca `DocumentUploader`, que tampoco se usa (sección 16).

Los dos WebSocket (`/api/stt/ws` y `/api/chat/ws`) no pasan por Retrofit; se describen en la sección 10.

### 6.3 Interceptores y autenticador

- **`AuthInterceptor`** ([AuthInterceptor.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/auth/AuthInterceptor.kt)) agrega `Authorization: Bearer <access>` a cada petición, salvo a las rutas que terminan en `/login-mobile` o `/refresh-mobile` y a las que ya traen la cabecera. Sin token, deja pasar la petición sin cabecera y el 401 lo resuelve el autenticador.
- **`TokenAuthenticator`** ([TokenAuthenticator.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/auth/TokenAuthenticator.kt)) implementa `okhttp3.Authenticator`, que OkHttp invoca ante un 401. Su algoritmo es el siguiente:

```mermaid
flowchart TD
    A["Respuesta 401"] --> B{"La cadena ya reintentó"}
    B -->|"sí"| X["Devuelve null y el 401 llega a apiCall"]
    B -->|"no"| C{"Origen de la respuesta"}
    C -->|"login-mobile"| X
    C -->|"refresh-mobile"| CL["Borra la sesión y devuelve null"]
    C -->|"otro endpoint"| L["Entra al bloqueo refreshLock"]
    L --> R{"Hay refresh token"}
    R -->|"no"| X
    R -->|"sí"| O{"Otro hilo ya renovó el access"}
    O -->|"sí"| RT["Reintenta con el access vigente"]
    O -->|"no"| BK{"Ese refresh falló por red hace menos de 3 s"}
    BK -->|"sí"| IO["Lanza IOException de sin conexión"]
    BK -->|"no"| RF["POST refresh-mobile con un cliente sin interceptores"]
    RF -->|"Ok"| SV["Guarda los tokens y reintenta con el nuevo Bearer"]
    RF -->|"Rejected, 401 o 403"| RJ["Borra la sesión si nadie la cambió y devuelve null"]
    RF -->|"Transient"| TR["Conserva los tokens, registra el intento y lanza IOException"]
```

Detalles relevantes:

- El conteo de reintentos recorre `priorResponse`; con dos respuestas en la cadena se abandona, lo que evita bucles de renovación.
- El bloqueo `synchronized(refreshLock)` impide que varias peticiones simultáneas con el mismo token vencido disparen varias renovaciones; las que llegan tarde detectan que el token ya cambió y reintentan con el nuevo.
- La renovación usa un `OkHttpClient` propio, sin interceptores, con los mismos tiempos de espera, y serializa `RefreshRequestDto` con el `Json` obtenido de `Provider<Json>`.
- El resultado se clasifica en una interfaz sellada privada `RefreshResult { Ok, Rejected, Transient }`. Solo un 401 o 403 del servidor cierra la sesión; un error de red, un 5xx, un cuerpo vacío o un JSON inválido conservan los tokens, y la petición original falla como `NetworkException` con el mensaje de sin conexión. Así, abrir la app sin señal nunca expulsa al usuario.

### 6.4 `ApiResult`, `apiCall` y mensajes de error

[ApiResult.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/api/ApiResult.kt) centraliza el manejo de errores de red para que ninguna pantalla muestre texto técnico en inglés.

| Tipo | Significado |
|---|---|
| `ApiException(code, message, detail)` | Respuesta HTTP no exitosa. `detail` es el campo `detail` del cuerpo de error de FastAPI. Tiene ayudas `detailObject()` y `detailString(key)`. |
| `NetworkException(message, cause)` | No hubo respuesta: sin señal, tiempo de espera agotado, fallo de DNS. |
| `UserFacingException(message)` | Error local con un mensaje ya redactado para el usuario (por ejemplo, un archivo demasiado grande). |

`apiCall(block)` ejecuta la llamada y devuelve `Result.success(body)` si la respuesta es 2xx con cuerpo. Un 2xx sin cuerpo se trata como error (`"Respuesta vacía del servidor."`); una respuesta no exitosa se convierte en `ApiException`; `SocketTimeoutException` se convierte en `NetworkException` con el mensaje de tiempo agotado y cualquier otra `IOException` en `NetworkException` sin conexión. La cancelación de corrutinas (`CancellationException`) se relanza siempre. `apiCallUnit` hace lo mismo para respuestas 204.

`errorMessageFor(code, detail)` elige el mensaje con esta prioridad:

1. 401: "Tu sesión expiró. Vuelve a ingresar."
2. 404 con `detail` igual a `"Not Found"` (el 404 genérico de FastAPI, que indica una ruta inexistente): "Esta función necesita la última versión del servidor." Este caso permite detectar que la app habla con un backend sin los endpoints de la versión en desarrollo.
3. 500 o superior: "Hubo un problema en el servidor. Inténtalo en un rato."
4. `detail` de texto no vacío: ese mismo texto. El backend ya redacta en español sus errores de negocio.
5. `detail` como objeto con `message`: ese mensaje.
6. 422 con `detail` como lista de errores de validación: "Revisa los datos: " seguido del primer mensaje, sin el prefijo "Value error, ".
7. Mensaje por código: 403 "No tienes permiso para hacer esto.", 404 "No se encontró lo que buscabas. Puede que ya se haya borrado.", 409 "Hay un conflicto con otro registro. Revisa los datos.", 413 "El archivo pesa demasiado.", 415 "Ese tipo de archivo no se puede subir.", 422 "Revisa los datos e inténtalo de nuevo." y, en cualquier otro caso, "Algo salió mal. Inténtalo de nuevo."

La extensión `Throwable.userMessage()` es la vía habitual por la que la interfaz obtiene el texto de un error: devuelve el mensaje de las excepciones tipadas (y de `IOException` y `SocketTimeoutException`) y, para cualquier excepción desconocida, el mensaje genérico. Las excepciones al patrón (sección 6.6) arman su texto por su cuenta: `AuthViewModel` muestra el `message` de sus excepciones propias y `VoiceRecorderViewModel` traduce errores de red con `humanizeNetworkError`, que, si el texto no coincide con ningún patrón conocido, devuelve el texto alternativo que se le pase o, en su defecto, el texto recibido.

### 6.5 Cuerpos JSON, multipart y lectura tolerante

- `jsonBody { ... }` construye un `RequestBody` a partir de un `JsonObject`, que conserva los `JsonNull` explícitos. Se usa en los `PATCH` parciales y en los cuerpos con claves variables.
- `multipartFile(bytes, filename, mime)` y `textPart(value)` construyen las partes de las subidas de archivos.
- `parseIsoDateOrNull`, `parseInstantOrNull` y `parseDateTimeToLocalDateOrNull` leen fechas de forma tolerante; `asDoubleOrNull`, `asIntOrNull` y `asStringOrNull` aceptan tanto números como cadenas.
- `LoginRequestDto` marca `remember_me` con `@EncodeDefault`: sin esa anotación, al coincidir con el valor por defecto, el campo no se enviaba y el backend emitía un refresh de 7 días en lugar de 30.

### 6.6 Excepciones al patrón

Algunas clases anteriores a `ApiResult` manejan los errores por su cuenta: `HomeRepository`, `InvoiceUploader`, `ChatAttachmentUploader`, `DocumentUploader` y `AuthRepository.login`. Usan `try/catch` propio, algunas capturan `Throwable` (lo que incluye la cancelación) y producen mensajes como `"Error HTTP 413: ..."`. `VoiceRecorderViewModel` reinterpreta ese formato con una expresión regular (`UPLOADER_HTTP_ERROR`) y lo pasa por `errorMessageFor` para mostrar un texto en español.

---

## 7. Autenticación y sesión

### 7.1 Componentes

| Clase | Rol |
|---|---|
| `TokenProvider` | Interfaz: `hasSession`, `getAccessToken()`, `getRefreshToken()`, `saveTokens()`, `saveUser()`, `getUser()`, `clear()`. |
| `TokenStore` | Implementación cifrada de `TokenProvider` (sección 7.2). |
| `AuthInterceptor` y `TokenAuthenticator` | Adjuntan el token y lo renuevan ante un 401 (sección 6.3). |
| `AuthRepository` | Fuente única del estado de sesión, `state: StateFlow<AuthState>`, con un ámbito de corrutinas propio (`SupervisorJob` con `Dispatchers.IO`). |
| `AuthState` | Interfaz sellada: `Initializing`, `LoggedOut`, `LoggedIn(user)`. |
| `SessionUser` | Usuario de la sesión: `id`, `email`, `displayName`, `isSuperadmin`. |
| `SessionRefresher` | Renueva el token de acceso antes de abrir los WebSocket de Sia (sección 7.5). |

Todas están en [data/auth](../Bovapp/app/src/main/java/com/bova/Bovapp/data/auth/AuthRepository.kt). El flujo completo entre la app y el backend se muestra en la sección 9.2 de [Arquitectura del sistema](03-arquitectura.md).

### 7.2 Almacenamiento cifrado de tokens

[TokenStore.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/auth/TokenStore.kt) guarda la sesión con `EncryptedSharedPreferences` en el archivo `bovapp_secure_prefs`:

- La clave maestra se crea con `MasterKey.KeyScheme.AES256_GCM` y vive en el Android Keystore. Las claves del archivo se cifran con `AES256_SIV` y los valores con `AES256_GCM`.
- Se almacenan `access_token`, `refresh_token` y los datos del último usuario validado (`user_id`, `user_email`, `user_display_name`, `user_is_superadmin`), que permiten abrir la app sin señal.
- `hasSession` arranca en verdadero si hay un token de acceso o de renovación guardado, y cambia a falso en `clear()`.
- Las lecturas y escrituras capturan las excepciones de descifrado y solo las registran, para que un valor ilegible no cierre la app.
- Si el archivo no se puede abrir (caso típico: se restauró un respaldo en otro teléfono, donde la llave del Keystore no existe), se borra y se crea de nuevo; si vuelve a fallar, también se elimina la llave maestra del Keystore y se recrea. El usuario solo tiene que volver a ingresar.
- Las reglas de respaldo (`backup_rules.xml` y `data_extraction_rules.xml`) excluyen `bovapp_secure_prefs.xml` de la copia en la nube y de la transferencia entre dispositivos.

### 7.3 Arranque con sesión guardada y modo sin señal

Al construirse, `AuthRepository` observa `hasSession` (si la sesión desaparece mientras el estado es `LoggedIn`, pasa a `LoggedOut`) y lanza `bootstrap()`:

```mermaid
flowchart TD
    S["bootstrap"] --> T{"Hay token de acceso"}
    T -->|"no"| LO["LoggedOut"]
    T -->|"sí"| U{"Hay usuario guardado"}
    U -->|"no, sesión de una versión antigua"| W["Espera GET /api/auth/me"]
    U -->|"sí"| P["GET /api/auth/me en paralelo, espera como máximo 3 s"]
    P -->|"respondió a tiempo"| AP["applyMeResult"]
    P -->|"no respondió"| OP["LoggedIn con el usuario guardado y la validación sigue en segundo plano"]
    OP --> AP
    W --> AP
    AP -->|"Valid"| LI["LoggedIn y guarda el usuario"]
    AP -->|"Rejected, 401 o 403"| LX["LoggedOut y borra la sesión"]
    AP -->|"Unavailable, sin señal o 5xx"| UN["LoggedIn con el usuario guardado, o LoggedOut si no hay"]
```

- La espera máxima es `BOOTSTRAP_WAIT_MS = 3_000`.
- `fetchMe()` nunca lanza excepciones (salvo la cancelación): clasifica la respuesta en `Valid`, `Rejected` o `Unavailable`.
- `applyMeResult` actualiza el estado con `compareAndSet` sobre el estado esperado. Si el usuario cerró sesión mientras la validación estaba en curso, el resultado tardío no pisa el cierre.

El resultado es que la app abre sin señal con el último usuario validado y solo vuelve al inicio de sesión cuando el servidor rechaza explícitamente la sesión.

### 7.4 Inicio y cierre de sesión

- `AuthRepository.login(email, password)` envía `POST api/auth/login-mobile` con `remember_me = true`. Un 2xx guarda tokens y usuario y cambia el estado a `LoggedIn`; la pantalla no navega por sí misma, sino que `BovAppRoot` cambia de grafo al observar el nuevo estado. Un 401 produce `InvalidCredentialsException` ("Email o contraseña incorrectos") y un fallo de red produce una `NetworkException` propia del paquete `data.auth` ("No pude conectarme. Revisa tu internet e intenta de nuevo.").
- Según la configuración del backend ([config.py](../Backend/src/bovapp/config.py)), el token de acceso dura 480 minutos (8 horas) y el de renovación 7 días, o 30 días si se pidió mantener la sesión. Como Android envía siempre `remember_me = true`, la renovación dura 30 días, y el backend conserva ese indicador al emitir un nuevo refresh.
- La pantalla de inicio de sesión muestra la casilla "Mantener sesión iniciada (30 días)", pero su valor no llega al repositorio: es solo visual.
- `logout()` borra los tokens y el usuario y cambia el estado a `LoggedOut`. No llama al backend: los JWT no tienen estado en el servidor y el refresh no se revoca. Tampoco borra la copia local de la biblioteca, los archivos en caché, los escaneos ni las preferencias de voz (sección 16).

### 7.5 Renovación antes de los WebSocket

Los WebSocket de transcripción y de chat envían el token en la URL (`?token=`) y usan clientes OkHttp propios, por lo que no pasan por `TokenAuthenticator`. Con el token de acceso vencido, el handshake fallaría; es lo que ocurre al abrir la app a la mañana siguiente.

[SessionRefresher.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/auth/SessionRefresher.kt) resuelve el caso:

- `accessTokenExpired(marginSeconds = 10)` decodifica la parte central del JWT (Base64 URL sin relleno), lee `exp` y responde si el token vence en 10 segundos o menos.
- `refreshIfExpired()` hace, bajo un `Mutex`, una llamada `GET api/auth/me` si el token venció. El 401 resultante activa el `TokenAuthenticator`, que renueva la sesión. Los errores se ignoran.

`VoiceRecorderViewModel` lo invoca antes de conectar los WebSocket (sección 10.3).

---

## 8. Funcionamiento sin señal y persistencia local

### 8.1 Inventario de datos locales

La app no usa una base de datos local. La persistencia combina preferencias compartidas, archivos JSON y archivos binarios:

| Dato | Ubicación | Clase | Ciclo de vida |
|---|---|---|---|
| Tokens y último usuario | `shared_prefs/bovapp_secure_prefs.xml`, cifrado | `TokenStore` | Se borra al cerrar sesión o si el refresh es rechazado. Excluido del respaldo. |
| Voz de Sia activada | `shared_prefs/bovapp_voice_prefs.xml`, clave `tts_enabled` (falso por defecto) | `VoicePreferences` | Persistente |
| Conversación activa del asistente | `shared_prefs/bovapp_voice_conv.xml`, claves `conversation_id` y `last_used_at` | `VoiceConversationStore` | Se descarta tras 6 horas sin uso (`SESSION_TTL_MS`) o a pedido |
| Copia de la biblioteca | `filesDir/library_offline.json` | `LibraryOfflineCache` | Se reescribe en cada listado y detalle; se borra si entra otra cuenta |
| Archivos de facturas y documentos | `cacheDir/remote_files/` | `RemoteFiles` | Caché del sistema; se reutiliza sin señal |
| Escaneos | `filesDir/scans/{uuid}.pdf` y `filesDir/scans/index.json` | `ScanStore`, `ScanRepository` | Persistentes; los gestiona el usuario |
| Informes anuales | `cacheDir/reports/` y, en Android 10 o superior, `Descargas/BovApp` | `ReportDownloader` | El archivo de Descargas queda a disposición del usuario |
| Documentos generados por Sia | `cacheDir/generated_docs/` | `GeneratedDocumentOpener` | Descartables |
| Audio de Sia | `cacheDir/sia_tts_*.mp3` | `TtsPlayer` | Se borra al terminar la reproducción |
| Fotos de la cámara de Sia | `cacheDir/camera/photo_*.jpg` | `PhotoCameraScreen` | Temporales |

### 8.2 Criterio de servidor inalcanzable

La función `Throwable.isServerUnreachable()` (en [DocumentsViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/library/DocumentsViewModel.kt)) considera que no se pudo hablar con el servidor cuando el error es una `NetworkException` o una `ApiException` con código 408, 429 o 500 o superior. En esos casos las pantallas de la biblioteca muestran la copia local en lugar de un error, con el banner "Sin señal. Estás viendo lo último guardado en el celular." o un aviso de que el servidor no responde.

### 8.3 Copia local de la biblioteca

`LibraryOfflineCache` es un `@Singleton` declarado dentro de [DocumentsViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/library/DocumentsViewModel.kt):

- Guarda las carpetas, los documentos y las listas por carpeta (claves `"root"` y `"folder:{id}"`) en `filesDir/library_offline.json`, con el formato `{v: 1, owner, folders, docs, lists}`.
- Escribe de forma atómica (archivo temporal y renombrado) y protege el acceso con un `Mutex`.
- La copia pertenece a una sola cuenta (`owner`, el identificador del usuario). Si entra otra cuenta, borra la copia y también `cacheDir/remote_files/`, para que no se vean documentos ajenos. Si vuelve a entrar la misma cuenta, la copia se conserva.
- Permite buscar sin señal con normalización sin tildes (descomposición NFD) y ordenar con un `Collator` para `es-PE`.

### 8.4 Caché de archivos del servidor

[RemoteFiles.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/files/RemoteFiles.kt) descarga y conserva los archivos de facturas y documentos en `cacheDir/remote_files/`:

- Nombres: `inv_{id}.{ext}` para facturas y `doc_{id}_{hash}.{ext}` para documentos, donde el hash se deriva de `updated_at`. Un cambio en el documento invalida la copia; tras una descarga correcta se borran las versiones anteriores.
- Si la descarga de un documento falla por red, se devuelve la copia más reciente aunque esté desactualizada: los documentos ya vistos se pueden abrir sin señal.
- Hay un `Mutex` por archivo: si la vista previa está descargando y el usuario toca "Abrir" o "Compartir", la segunda operación espera y reutiliza el archivo.
- La descarga escribe primero un temporal `.part` y luego lo renombra, para no dejar archivos a medio escribir.
- `open()` lanza `ACTION_VIEW` a través del `FileProvider` (para XML prueba también `text/plain`) y devuelve `Success`, `NoViewerApp` o `Failed`. `share()` usa `ACTION_SEND` con selector.
- `previewBitmaps()` genera la vista previa: hasta tres páginas de un PDF con `PdfRenderer` (1 240 px de ancho) o una imagen reducida a 1 600 px en su lado mayor, respetando la rotación EXIF. Otros formatos no tienen vista previa y la interfaz ofrece abrirlos con otra app.

### 8.5 Lectura de archivos locales

[LocalFiles.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/files/LocalFiles.kt) lee cualquier `Uri` elegido por el usuario (escáner, galería o selector de archivos) y aplica el límite de 15 MB del servidor (`MAX_BYTES`), tanto con el tamaño declarado como durante la lectura. Determina el tipo MIME a partir del sistema o de la extensión, y produce mensajes como "El archivo pesa más de 15 MB." o "El archivo está vacío.". También calcula la huella `sha256Hex` que usa la sincronización de escaneos.

### 8.6 Resto de las pantallas

Calendario, Resumen, Gastos, Facturas y Avisos no tienen caché persistente: conservan el último estado en su ViewModel mientras la pantalla vive y, si un refresco falla, mantienen los datos visibles y avisan (por ejemplo, el aviso de datos desactualizados de Resumen). Los escaneos siguen un modelo propio de guardado local primero, descrito en la sección 12.

---

## 9. Pantallas principales y sus ViewModels

### 9.1 Mapa de pantallas

| Pantalla | ViewModel | Endpoints principales |
|---|---|---|
| Inicio de sesión | `AuthViewModel` | `POST api/auth/login-mobile` |
| Inicio | `HomeViewModel` | `GET api/home/snapshot` |
| Calendario | `CalendarViewModel` | `GET api/buses`, `GET api/calendar`, `PUT api/monthly-notes`, `PUT` y `DELETE api/monthly-rates`, `POST api/tarifas/change`, descarga de informes |
| Detalle del día (hoja) | `DayDetailViewModel` | `GET api/calendar`, `GET api/payroll/week`, `api/records`, `api/expenses`, `api/extra-incomes` |
| Edición de movimientos (hoja) | `MovementEditViewModel` | `PATCH` y `DELETE` de gastos e ingresos, vinculación de facturas |
| Resumen | `DashboardViewModel` | `GET api/dashboard`, `GET api/dashboard/caja-chica`, `GET api/expenses` |
| Más | `MoreViewModel` | `GET api/notifications/counts` |
| Gastos | `ExpensesViewModel` | `GET api/expenses`, adjuntar o vincular factura |
| Facturas y detalle | `InvoicesViewModel`, `InvoiceDetailViewModel` | Sección 11.1 |
| Documentos y detalle | `DocumentsViewModel`, `DocumentDetailViewModel` | Sección 11.3 |
| Avisos | `NotificationsViewModel` | `GET api/notifications`, `POST api/notifications/reconcile`, `POST api/notifications/mark-all-seen`, `DELETE api/notifications/{id}` |
| Buses | `BusesViewModel` | `GET`, `POST api/buses`, `PATCH api/buses/{id}` |
| Mis escaneos y detalle | `ScansViewModel`, `ScanDetailViewModel` | Sección 12 |
| Sia | `VoiceRecorderViewModel` | Sección 10 |

### 9.2 Inicio de sesión

[LoginScreen.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/screens/LoginScreen.kt) y [AuthViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/auth/AuthViewModel.kt). El formulario (`LoginFormState`) tiene correo, contraseña, visibilidad de la contraseña, la casilla de mantener sesión y el estado de envío. El botón "Iniciar sesión" se habilita solo con ambos campos completos. No hay registro público: la pantalla indica que solo se admiten cuentas creadas por el administrador. Los errores conocidos muestran su propio mensaje y cualquier otro, "Algo salió mal. Intenta de nuevo.".

### 9.3 Inicio

[HomeScreen.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/screens/HomeScreen.kt) y [HomeViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/home/HomeViewModel.kt). Muestra el saludo con el nombre del usuario y la fecha del día, una caja "Di un gasto o pregunta…" que abre Sia, un banner de avisos de vencimiento cuando hay avisos sin leer, el estado de hoy de cada bus (trabajó, no trabajó o sin registro, con su tarifa) y la actividad reciente con tiempo relativo. Tocar un bus abre su calendario. El avatar con las iniciales abre el diálogo de cierre de sesión.

El estado es `Loading`, `Success(data, user, isRefreshing)` o `Error`. Al volver a la pantalla solo recarga si la última carga tiene más de 3 s (`RESUME_REFRESH_MIN_AGE_MS`) y no hay otra en curso. Esta pantalla es exclusiva de Android: el cliente web no consume el endpoint `GET api/home/snapshot`.

### 9.4 Calendario

[CalendarScreen.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/screens/CalendarScreen.kt), [CalendarViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/calendar/CalendarViewModel.kt) y los componentes de `ui/calendar/`. Es el calendario mensual por bus, con paridad funcional con la página de calendario de la web.

- **Estado.** `CalendarUiState` guarda los buses, el bus elegido, el mes (`YearMonth`), los datos del mes (`Loading`, `Loaded` o `Error`), las acciones pendientes y los mensajes. Las acciones del mes se identifican con `CalendarAction { MONTHLY_NOTE, MONTHLY_RATE, MONTHLY_RATE_CLEAR, TARIFA, REPORT }`, cada una con su propio indicador de progreso y su propio error.
- **Bus inicial.** Se lee del argumento de navegación `busId` a través de `SavedStateHandle`.
- **Carga.** Cambiar de mes o de bus cancela la carga anterior y descarta respuestas que no correspondan al bus y mes elegidos. Con datos en pantalla, el refresco atenúa el contenido y muestra una barra de progreso fina. Al volver a la pantalla se refresca en silencio, lo que muestra lo registrado por Sia.
- **Cuadrícula.** `CalendarMonthGrid` empieza en lunes, marca cada día con su estado, el día actual y el seleccionado, e indica notas, gastos e ingresos extra. Los días con combustible o con sueldo o adelanto llevan un tinte propio. Los días de los meses vecinos se ven atenuados y se pueden abrir.
- **Paneles del mes.** Totales (ingresos, gastos, ganancia, días por estado), tarifa del mes, notas del mes y notas de los días. El diálogo de tarifa del mes aclara que es "la tarifa oficial del mes" que usan el informe de Excel y Sia, y que no cambia la tarifa de cada día.
- **Cambio de tarifa por rango.** `TarifaRangeSheet` permite definir la nueva tarifa desde hoy, el primer día del mes o una fecha elegida, hasta hoy, el último día del mes, una fecha elegida o de forma indefinida, con la opción "Mantener los días con tarifa editada a mano" (`preserve_day_overrides`). Llama a `POST api/tarifas/change`.
- **Informe anual.** `ReportDownloadSheet` descarga el informe de uno o varios buses: un bus produce un `.xlsm` y varios un `.zip`. [ReportDownloader.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/report/ReportDownloader.kt) toma el nombre de la cabecera `Content-Disposition` (con prioridad para `filename*` en UTF-8), guarda el archivo en `cacheDir/reports/` y, en Android 10 o superior, lo copia a `Descargas/BovApp` mediante `MediaStore`. Al terminar, un diálogo permite abrirlo o compartirlo.

### 9.5 Detalle del día

`DayDetailSheet`, [DayDetailViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/calendar/day/DayDetailViewModel.kt) y `DaySections.kt`. Es una hoja modal con una instancia de ViewModel por bus y fecha (`hiltViewModel(key = "day-$busId-$fecha")`), que funciona también para días de meses vecinos.

- Carga en paralelo el mes que contiene la fecha y la liquidación semanal del chofer (`GET api/payroll/week`).
- Secciones: estado del día (trabajó, no trabajó o quitar la marca), tarifa aplicada (el cambio solo afecta a ese día), gastos del día con formulario de alta, ingresos extra, sueldo del chofer (días trabajados, viajes internos, adelantos y monto a pagar) y notas del día.
- Marcar un día sin registro previo crea el registro con la tarifa vigente. Si el servidor responde 409 porque el registro se creó desde otro dispositivo, `CalendarRepository` busca el registro existente y lo actualiza.
- **Creación sin duplicados.** Si al crear un gasto o ingreso se pierde la respuesta por un fallo de red, el ViewModel registra la operación en `uncertainCreates` y recarga el día para comprobar si el movimiento nuevo ya existe (identificador nuevo con la misma descripción, categoría y monto). Si al reintentar no puede verificarlo, no reenvía la creación.
- Cada cambio correcto avisa al calendario para que se refresque en silencio. Tocar un movimiento abre la hoja de edición.

### 9.6 Edición de gastos e ingresos

`MovementEditSheet`, [MovementEditViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/movement/MovementEditViewModel.kt), `SplitEditor.kt` e `InvoiceAttachSection.kt`. Se abre para un gasto o un ingreso extra ya registrado (`MovementRef`).

- Un gasto puede ser de un bus, compartido entre varios buses, de todos los buses o del negocio sin bus (`extracurricular`). Esta última opción se ofrece desde la pantalla Gastos; desde el calendario solo aparece si el gasto ya era del negocio.
- El reparto de un gasto compartido se calcula al céntimo con `Money.splitEqually` (los céntimos sobrantes van a las primeras partes) y `Money.rebalance` (reparte la diferencia proporcionalmente con el método del mayor resto). La validación exige que la suma de las partes sea igual al total y que cada parte sea positiva.
- Al quitar un gasto con factura vinculada, la hoja pregunta si se conserva la factura o se borra también.
- La sección de factura permite verla, reemplazarla, adjuntar una nueva (escáner, galería o archivo) o elegir una factura guardada sin vincular.

### 9.7 Resumen

[DashboardScreen.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/screens/DashboardScreen.kt) y [DashboardViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/dashboard/DashboardViewModel.kt).

- Períodos: `DashboardPeriod { THIS_MONTH, LAST_MONTH, LAST_3_MONTHS, LAST_6_MONTHS, THIS_YEAR }` y filtro de buses (vacío significa todos).
- Pide en paralelo el período actual y el anterior para calcular la variación porcentual de cada indicador. El período anterior se desplaza por meses completos si el rango abarca meses completos, o por días en otro caso.
- Muestra totales del período, rendimiento por bus (más rentable, más y menos trabajado, ganancia por día trabajado), gastos por categoría con detalle de cada gasto (`GET api/expenses`) y la reserva sugerida de caja chica para 1, 3 o 6 meses (`GET api/dashboard/caja-chica`).
- No incluye los análisis redactados por IA ni los gráficos de tendencia de la web.

La ruta `summary` y su `SummaryScreen` delegan en esta misma pantalla; `SummaryViewModel` ya no se usa.

### 9.8 Más

[MoreScreen.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/more/MoreScreen.kt) reúne las secciones que no están en la barra inferior: Gastos, Facturas, Documentos, Mis escaneos, Avisos (con contador), Buses y Cerrar sesión (con confirmación). Las filas tienen al menos 72 dp de alto.

### 9.9 Gastos

[ExpensesScreen.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/expenses/ExpensesScreen.kt) y [ExpensesViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/expenses/ExpensesViewModel.kt).

- Filtros: texto (con espera de 400 ms, `SEARCH_DEBOUNCE_MS`), período (`ExpensePeriod { THIS_MONTH, LAST_MONTH, LAST_3_MONTHS, THIS_YEAR, ALL }`), buses y categorías. Se guardan en `SavedStateHandle` con claves `expenses_*`.
- La tarjeta de totales se calcula en el teléfono: cantidad de gastos, total y cuántos tienen factura.
- "Subir factura" en un gasto sin comprobante abre la hoja de origen (escáner, galería o archivo) y llama a `POST api/invoices/attach-to-expense/{expense_id}`. Si el archivo ya existe, un diálogo ofrece usar la factura existente (`link-to-expense`, solo si no está vinculada a un movimiento), subirla igual o verla.
- Tocar un gasto abre la hoja de edición con la opción de gasto del negocio habilitada.

### 9.10 Buses

[BusesScreen.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/buses/BusesScreen.kt), [BusesViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/buses/BusesViewModel.kt) y `BusEditSheet.kt`. Permite crear y editar buses: placa, alias (el nombre con el que el usuario se refiere al bus al hablar con Sia), modelo, color de una paleta de ocho y sueldo del chofer (monto diario y monto por viaje interno). Si el sueldo se deja vacío, se aplican los valores por defecto de S/ 90 por día y S/ 15 por viaje, y el repositorio envía `null` explícito para volver a ellos. Un 409 se traduce en "Esa placa o alias ya existe.". La interfaz no ofrece eliminar buses, aunque `BusRepository` tiene el método.

### 9.11 Avisos

[NotificationsScreen.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/notifications/NotificationsScreen.kt) y [NotificationsViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/notifications/NotificationsViewModel.kt). Lista los avisos de documentos por vencer o vencidos agrupados por gravedad ("Crítico", "Atención" e "Info"), con acceso al documento y opción de archivar.

- Refrescar ejecuta `POST api/notifications/reconcile` (sin bloquear si falla) y vuelve a cargar.
- Archivar es optimista: el aviso desaparece de inmediato y vuelve a su lugar si el `DELETE` falla.
- A los 800 ms de la primera carga correcta marca todos los avisos como vistos, una sola vez por visita y en un contexto `NonCancellable`, y actualiza el contador de la pestaña Más.
- El pie indica que el sistema revisa los vencimientos cada 6 horas, lo que coincide con el intervalo con que el backend lanza su tarea periódica de avisos.

---

## 10. Sia en Android

Sia es el asistente conversacional del sistema. En Android funciona por voz, con un modo rápido en el servidor que previsualiza las acciones antes de guardarlas. La lógica del agente en el backend se describe en [Asistente Sia](08-asistente-sia.md) y el flujo de extremo a extremo en la sección 9.3 de [Arquitectura del sistema](03-arquitectura.md). Esta sección cubre el lado del cliente.

### 10.1 Componentes

| Pieza | Tipo | Responsabilidad |
|---|---|---|
| [VoiceScreen.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/screens/VoiceScreen.kt) | Composable | Barra superior, transcripción, animación, tarjetas, micrófono, botones de adjunto, hojas y diálogos |
| [VoiceRecorderViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/voice/VoiceRecorderViewModel.kt) | `@HiltViewModel` | Orquesta grabación, transcripción, turno de chat, voz, confirmación, factura, historial, adjuntos y escaneos |
| [AudioRecorder.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/audio/AudioRecorder.kt) | `@Singleton` | Captura PCM de 16 bits, mono, 16 kHz |
| `WavBuilder` | `object` | Envuelve el PCM en un WAV con cabecera RIFF de 44 bytes |
| `rememberAudioPermissionState` | Composable | Permiso de micrófono, con acceso a los ajustes si fue denegado de forma permanente |
| [SttClient.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/voice/SttClient.kt) | `@Singleton` | WebSocket de transcripción en tiempo real |
| `BatchSttClient` | `@Singleton` | Transcripción del audio completo como respaldo |
| [ChatWsClient.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/voice/ChatWsClient.kt) | `@Singleton` | WebSocket del chat con Sia |
| `TtsPlayer` | `@Singleton` | Reproducción del MP3 de la voz de Sia y progreso para los subtítulos |
| `ThinkingSoundPlayer` | `@Singleton` | Sonido en bucle mientras Sia procesa |
| `VoicePreferences`, `VoiceConversationStore` | `@Singleton` | Preferencia de voz y conversación activa |
| [AnswerCards.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/voice/AnswerCards.kt) | Composables | Tarjetas de previsualización por herramienta |
| `InvoicePreviewCard.kt` | Composables | Flujo de factura por voz |
| `ConversationHistorySheet.kt` | Composable | Historial de conversaciones |
| `OndaSonora.kt` | Composable | Animación de tres formas deformadas dibujada con `Canvas` |
| `PhotoCameraScreen.kt` | Composable | Cámara propia con CameraX |

### 10.2 Fases de la pantalla

El ViewModel expone `VoiceUiState(phase, elapsedMs, amplitude, transcript, errorMessage, assistantAck, answer)`, construido con `combine` y `SharingStarted.Eagerly`. La fase determina toda la presentación:

| Fase (`VoicePhase`) | Significado | Indicador superior | Micrófono y adjuntos |
|---|---|---|---|
| `IDLE` | Lista para hablar | "INACTIVO" | Disponibles; indicación "Mantén presionado o toca para hablar" |
| `LISTENING` | Grabando y transcribiendo | "ESCUCHANDO" | Micrófono activo con cronómetro; adjuntos ocultos |
| `PARSED` | Terminó la grabación, se espera el texto o su envío | "TRANSCRIBIENDO" | Adjuntos ocultos |
| `THINKING` | Esperando la respuesta de Sia | "PENSANDO" | Adjuntos ocultos; suena el bucle de espera |
| `SPEAKING` | Respuesta a una pregunta, sin acciones | "SIA HABLA" | Disponibles; hablar interrumpe a Sia |
| `ANSWERED` | Hay acciones o documentos para revisar | "LISTO" | Disponibles; grabar de nuevo reemplaza la previsualización |
| `SAVING` | Confirmando en el servidor | "INACTIVO" | Barra del micrófono oculta; cerrar está bloqueado |
| `SAVED` | Guardado correcto, durante 700 ms | "INACTIVO" | Barra oculta |
| `ERROR` | Algo falló | "ERROR" | El micrófono reinicia y vuelve a grabar |

El micrófono admite dos gestos: un toque corto alterna entre empezar y terminar, y una pulsación de al menos 200 ms (`HOLD_THRESHOLD_MS`) funciona como pulsar para hablar, que termina al soltar. La barra inferior del micrófono es fija para que el dedo no pierda el botón al cambiar de fase.

### 10.3 Ciclo de un turno de voz

```mermaid
sequenceDiagram
    participant U as Usuario
    participant VS as VoiceScreen
    participant VM as VoiceRecorderViewModel
    participant AR as AudioRecorder
    participant STT as SttClient
    participant CH as ChatWsClient
    participant TTS as TtsPlayer
    participant API as Backend REST

    U->>VS: toca o mantiene el micrófono
    VS->>VM: startRecording
    VM->>VM: SessionRefresher revisa el vencimiento del JWT
    VM->>STT: connect a /api/stt/ws
    VM->>CH: connect a /api/chat/ws por adelantado
    VM->>AR: start
    loop cada 100 ms mientras graba
        AR-->>VM: fragmento PCM
        VM->>STT: sendAudio
        STT-->>VM: texto parcial o final
    end
    U->>VS: suelta o vuelve a tocar
    VS->>VM: stopRecording
    VM->>STT: stop y cierre a los 400 ms
    alt la transcripción en tiempo real produjo texto
        VM->>CH: sendUserMessage con quick_mode
    else sin texto pero con audio
        VM->>API: POST /api/stt/transcribe con el WAV completo
        API-->>VM: texto
        VM->>CH: sendUserMessage con quick_mode
    end
    CH-->>VM: tool_call por cada herramienta ejecutada
    CH-->>VM: ack si la conversación es nueva
    CH-->>VM: assistant_message con tool_calls
    VM->>VS: fase ANSWERED o SPEAKING
    opt bocina activada
        CH-->>VM: frame binario con el MP3
        VM->>TTS: playMp3
    end
    U->>VS: toca Listo
    VS->>VM: acceptAnswer
    loop por cada acción, en orden
        VM->>API: POST /api/voice/confirm
    end
    VM->>VS: SAVED y luego IDLE
```

Pasos con más detalle:

1. **Inicio.** `startRecording()` corta la voz de Sia si estaba sonando, cierra el chat anterior, limpia el estado y pasa a `LISTENING`. Si el JWT venció, primero ejecuta `refreshIfExpired()` y después conecta; el audio se graba igualmente desde el primer momento. Conectar el chat mientras el usuario habla saca el handshake del camino crítico.
2. **Grabación.** `AudioRecorder` emite fragmentos de 100 ms que el ViewModel reenvía a `SttClient`. Los textos parciales se muestran en vivo y los finales se acumulan.
3. **Fin de la grabación.** `stopRecording()` detiene el micrófono, incorpora el último parcial, envía `{"type":"stop"}` y programa el cierre del WebSocket a los 400 ms (`FAST_CLOSE_DELAY_MS`). Si la transcripción en tiempo real produjo texto, lo envía de inmediato sin esperar la transcripción por lotes: según el comentario del código, esta usa el mismo modelo y no mejoraba el reconocimiento de los alias de bus. Solo si no hubo texto se recurre a `POST api/stt/transcribe` con el audio completo. Sin audio, vuelve a `IDLE`.
4. **Turno de chat.** `triggerChatTurn()` pasa a `THINKING`, espera hasta 5 s a que el WebSocket esté abierto (`CHAT_OPEN_TIMEOUT_MS`) y envía el mensaje con el `conversation_id` activo, la preferencia de voz, `quick_mode = true` y los adjuntos pendientes.
5. **Respuesta.** El `assistant_message` trae las llamadas a herramientas embebidas, que se toman como fuente de verdad y reemplazan lo acumulado con los `tool_call` previos. Si hay acciones o documentos, la fase pasa a `ANSWERED`; si no, a `SPEAKING`. Con la voz activada, el WebSocket se mantiene abierto hasta 15 s (`TTS_WAIT_TIMEOUT_MS`) para recibir el audio; si no, se cierra de inmediato.

La latencia se puede medir con `adb logcat -s VoiceLatency`, que registra marcas desde que se suelta el micrófono hasta que la tarjeta está lista.

### 10.4 Captura de audio y transcripción

- `AudioRecorder` usa `AudioRecord` con la fuente `VOICE_RECOGNITION`, 16 000 Hz, mono y PCM de 16 bits, y un búfer del doble del mínimo. Lee fragmentos de 1 600 muestras (100 ms) y los publica en un `SharedFlow` con capacidad extra de 64. Calcula la amplitud (RMS normalizado y suavizado con una media exponencial de factor 0,55) para la animación y acumula todo el audio de la sesión para la transcripción por lotes.
- No aplica supresión de ruido, control de ganancia ni cancelación de eco adicionales: la fuente `VOICE_RECOGNITION` ya los aplica y el doble procesamiento recortaba el audio.
- `SttClient` se conecta a `wss://api.example.com/api/stt/ws?lang=es&sample_rate=16000&token=<JWT>`. Envía el audio como frames binarios y `{"type":"stop"}` al terminar; recibe `ready`, `partial`, `final`, `error` y `closed`. Mientras el servidor no envía `ready`, conserva hasta 100 fragmentos (unos 10 s), de modo que el usuario puede empezar a hablar antes de que termine el handshake; el envío y el vaciado de ese búfer comparten un mismo bloqueo para no desordenar el audio.
- `BatchSttClient` envía el WAV completo (`audio.wav`, `audio/wav`) a `POST api/stt/transcribe?language_code=es`.
- La transcripción la realiza ElevenLabs Scribe a través del backend; el cliente no conoce el modelo ni la clave del proveedor (ver [Stack tecnológico](02-stack-tecnologico.md)).

### 10.5 Canal de chat

`ChatWsClient` se conecta a `wss://api.example.com/api/chat/ws?token=<JWT>`. No hay mensaje de bienvenida: la conexión se considera abierta en `onOpen`.

- **Del cliente al servidor:** `{"type":"user_message", "content", "conversation_id", "tts_enabled", "quick_mode", "attachments"}`. `conversation_id` se envía como `null` explícito para iniciar una conversación nueva, y `attachments` es una lista de objetos `{file_id, kind}`.
- **Del servidor al cliente:** `ack` (con el identificador de una conversación nueva), `assistant_ack` (texto provisional), `tool_call` (nombre, argumentos y resultado de cada herramienta), `assistant_message` (texto final con `tool_calls` embebidos), `error` y, si se pidió voz, un frame binario con el MP3. En modo rápido el backend no envía `assistant_ack`, porque ese texto lo produce el clasificador de intención, que se omite; el orden observado en [chat_ws.py](../Backend/src/bovapp/api/chat_ws.py) es `tool_call`, `ack` (solo si la conversación es nueva), `assistant_message` y el audio.
- Los frames de texto se procesan de forma síncrona en el hilo lector de OkHttp y se emiten con `tryEmit` en un `SharedFlow` con capacidad extra de 32. Antes se lanzaba una corrutina por frame y el `assistant_message` podía adelantarse a un `tool_call`, lo que dejaba tarjetas incompletas.
- Los errores que envía el servidor nunca se muestran tal cual: se reemplazan por "Sia tuvo un problema. Inténtalo de nuevo.". Un fallo de conexión se traduce según su causa (sin respuesta, 5xx u otro).
- Ambos clientes marcan `closedByUs` cuando el cierre lo pide la app, para no tratar como error un fallo posterior del socket.

Con `quick_mode = true`, el backend omite el clasificador de intención y el redactor final ([pipeline.py](../Backend/src/bovapp/services/pipeline.py)), y ejecuta las herramientas de registro en modo simulación (`dry_run`): lo que muestra la tarjeta todavía no está guardado. Además, el agente solo dispone del subconjunto de herramientas `_QUICK_MODE_TOOL_NAMES` de [agent.py](../Backend/src/bovapp/services/agent.py): registro (`register_expense`, `register_extra_income`, `mark_day`, `change_tarifa`), notas y borrados (`set_day_note`, `set_month_note`, `delete_expense`, `delete_extra_income`) y consultas (`query_calendar`, `query_dashboard`, `query_projection`, `list_documents`, `find_expiring_documents`). Como la app envía siempre `quick_mode = true`, las herramientas que no están en ese conjunto no se ofrecen al agente desde Android.

### 10.6 Tarjetas de confirmación

El ViewModel clasifica las herramientas de cada respuesta con dos conjuntos:

- `MUTATING_TOOLS = {register_expense, register_extra_income, mark_day, change_tarifa}`, que coincide con `_DRY_RUN_AWARE_TOOLS` de [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py). Solo estas se confirman con `POST api/voice/confirm`.
- `DOCUMENT_TOOLS = {generate_document, generate_business_document}`, cuyos resultados traen un `download_id` para abrir el documento generado. Ninguna de las dos está en el conjunto de herramientas del modo rápido (sección 10.5), y `generate_document` ya no está registrada como herramienta en [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py), por lo que con el backend actual este camino del cliente no se activa desde Sia en Android.

Cualquier otra herramienta se ignora para la tarjeta. Esto incluye las consultas y también las escrituras que el backend ejecuta sin previsualización en modo voz (notas y borrados), un caso tratado en [Decisiones técnicas, limitaciones y trabajo futuro](14-decisiones-y-limitaciones.md).

| Herramienta | Tarjeta | Título | Contenido |
|---|---|---|---|
| `register_expense` | `ExpenseCard` | "Gasto registrado" | Monto editable, bus o tipo (del negocio o compartido), categoría, fecha y detalle |
| `register_extra_income` | `IncomeCard` | "Ingreso extra registrado" | Monto, bus, fecha y detalle |
| `mark_day` | `DayMarkedCard` | "Día trabajado", "Día no trabajado" o "Día marcado" | Bus, fecha y tarifa si viene |
| `change_tarifa` | `TarifaChangedCard` | "Tarifa actualizada" | Nueva tarifa, bus y fecha de vigencia |
| Otra | `GenericToolCard` | Nombre de la herramienta | Nota o "Listo." |

Con varias acciones, las tarjetas se agrupan por bus en una tira de chips (grupos por bus, gastos del negocio y gastos compartidos) y el texto de Sia queda en una nota plegable. Antes de confirmar, el usuario puede:

- Tocar la transcripción para corregirla y reprocesarla; la previsualización se descarta y el texto corregido se envía de nuevo.
- Editar monto, categoría, fecha o detalle en las tarjetas de gasto e ingreso, y cambiar el bus en cualquier tarjeta (sin bus significa gasto del negocio). Los cambios solo modifican el estado local.
- Cuando hay más de una acción, quitar una de ellas o agregar un gasto manual; este último se añade como una llamada sintética a `register_expense` con `created_by: "manual_voice"`. Con una sola acción, descartarla equivale a "Repetir".

Nada llega a la base de datos hasta tocar "Listo". Las respuestas sin acciones muestran el botón "Entendido".

### 10.7 Confirmación con "Listo" y escrituras que sobreviven al cierre

`acceptAnswer()` corta la voz de Sia, pasa a `SAVING` y confirma cada acción en secuencia con `POST api/voice/confirm` y el cuerpo `{tool_name, args}`, usando los argumentos tal como quedaron en la tarjeta:

- Si todas se guardan, pasa a `SAVED` durante 700 ms y vuelve a `IDLE`. Sia queda abierta, lista para otro turno.
- Si la acción número *i* falla, se detiene. Las acciones ya guardadas se quitan de la tarjeta, de modo que un segundo "Listo" solo envía las que faltan, y se muestra un mensaje como "Se guardaron 2 de 3." seguido del motivo del servidor y de "Toca Listo para reintentar lo que falta.".

Las escrituras aceptadas por el usuario se ejecutan en `writeScope`, un `CoroutineScope(SupervisorJob() + Dispatchers.IO)` declarado en el `companion object` del ViewModel, que vive tanto como el proceso. `runSurvivingClose { ... }` lanza la escritura en ese ámbito y espera su resultado: si la pantalla se destruye a la mitad, la escritura termina igual y solo se descarta el resultado. Se usa para confirmar acciones, archivar o registrar una factura y guardar un escaneo. Como complemento, mientras se guarda, la X y el botón "atrás" no cierran Sia y muestran "Espera un momento, estoy guardando…".

### 10.8 Voz de Sia y sonidos

- La bocina de la barra superior activa o desactiva la voz de Sia. La preferencia se guarda en `VoicePreferences` y está desactivada por defecto para no consumir créditos del servicio de voz.
- `TtsPlayer` escribe el MP3 en un archivo temporal y lo reproduce con `MediaPlayer` (uso de medios, contenido de voz), un audio a la vez, y publica el progreso cada 50 ms. En la fase `SPEAKING`, ese progreso controla un subtítulo que se escribe al ritmo del audio; con la voz desactivada, el texto aparece completo.
- `ThinkingSoundPlayer` reproduce `res/raw/thinking_loop.mp3` en bucle durante `THINKING`.
- `OndaSonora` dibuja tres formas deformadas por ruido con `Canvas`, sin desenfoques que exijan Android 12. En `LISTENING` responde a la amplitud real; en `THINKING` y `SPEAKING`, a un pulso simulado.

### 10.9 Historial y conversación activa

- `VoiceConversationStore` guarda el `conversation_id` activo y la hora del último uso. Tras 6 horas sin uso lo descarta y el siguiente turno inicia una conversación nueva.
- El botón "Chat" de la barra superior abre el historial (`GET api/conversations`); elegir una conversación la convierte en la activa y el próximo turno continúa en ella. Una pulsación larga ofrece empezar de cero.

### 10.10 Adjuntos, cámara y documentos generados

- El botón de adjuntos ofrece dos destinos: subir un comprobante como factura (flujo de la sección 10.11) o adjuntar un archivo al chat. En el segundo caso, `ChatAttachmentUploader` lo sube a `POST api/uploads/pdf` (la ruta conserva el nombre histórico, pero acepta PDF, DOCX, PPTX, XLSX, XML e imágenes) y el `file_id` viaja con el siguiente mensaje para que Sia lo analice. El backend antepone al mensaje una lista de los adjuntos, pero la herramienta que lee su contenido (`analyze_uploaded_pdf`) no forma parte del conjunto del modo rápido (sección 10.5); no se verificó en un dispositivo qué responde Sia en ese caso.
- El botón de cámara ofrece "Foto" (cámara propia con CameraX, que produce un adjunto para el chat), "Escáner" (ML Kit, sección 12) y "Mis escaneos".
- Si una respuesta trae documentos generados (caso que el modo rápido actual no produce, sección 10.6), se listan en la tarjeta. "Abrir" los descarga con `GET api/documents/{download_id}/download` a `cacheDir/generated_docs/` y los abre con el visor del sistema mediante el `FileProvider`.

### 10.11 Factura por voz

Subir un comprobante desde Sia abre un flujo propio, cuyo estado (`InvoiceUiState`) es independiente de la fase de voz. Mientras está activo, el centro de la pantalla muestra la factura y se ocultan el micrófono y los adjuntos.

```mermaid
flowchart TD
    N["None"] -->|"elige archivo"| UP["Uploading: lectura OCR"]
    UP -->|"archivo repetido"| DU["Duplicate"]
    UP -->|"éxito"| PR["Preview: campos editables"]
    UP -->|"error"| FA["Failed"]
    DU -->|"Subir igual"| UP
    DU -->|"Cerrar"| N
    FA -->|"Reintentar o Cerrar"| N
    PR -->|"Solo guardar"| AR["Archiving: PATCH guardada"]
    AR -->|"error"| FA
    AR -->|"éxito"| AD["Archived durante 1,1 s"]
    AD --> N
    PR -->|"Registrar como gasto"| PB["PickingBus"]
    PB -->|"cancelar"| PR
    PB -->|"register-as-expense"| RE["RegisteredAsExpense durante 1,3 s"]
    RE --> N
    PR -->|"Descartar"| N
```

- La subida usa `InvoiceUploader` y `POST api/invoices` sin el parámetro `archive`, por lo que la factura nace como borrador (`guardada = false`). En la vista previa, cada campo (emisor, RUC, serie, número, fecha, monto, moneda, descripción, notas y bus) se corrige con un `PATCH` inmediato de ese campo.
- "Solo guardar" archiva la factura con `PATCH {guardada: true}`. "Registrar como gasto" pide el bus (o gasto del negocio) y llama a `POST api/invoices/{id}/register-as-expense`, que también la archiva en el servidor. Ambas escrituras corren en `writeScope`.
- "Descartar" solo cierra el flujo en el teléfono. El borrador queda en el servidor, que elimina los borradores con más de 6 horas en una tarea periódica (`cleanup_orphan_invoice_drafts` en [services/invoices.py](../Backend/src/bovapp/services/invoices.py)).
- Con la voz activada, Sia lee una nota guía al terminar el OCR.

### 10.12 Manejo de errores

- `humanizeNetworkError` traduce textos técnicos de red a "Sin conexión. Revisa tu WiFi o datos móviles." o "La conexión tardó mucho. Prueba de nuevo.".
- Si el WebSocket del chat no abre en 5 s, la fase pasa a `ERROR` con "No se pudo conectar con Sia.".
- Si la transcripción por lotes falla y no hay texto, se informa que no se pudo transcribir la voz.
- Reintentos disponibles: "Listo" reintenta las acciones pendientes, el micrófono en `ERROR` reinicia la grabación, "Repetir" descarta la previsualización y vuelve a `IDLE`, la factura fallida ofrece "Reintentar" y el duplicado "Subir igual".
- Al construirse, el ViewModel pide a `ScanUploader` reintentar los escaneos pendientes y muestra como aviso los mensajes de sincronización.

---

### 10.13 Chat completo con Sia

Además del asistente rápido por voz, la app tiene un chat completo equivalente al de la web (ruta `chat`, en [AdvancedChatScreen.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/screens/AdvancedChatScreen.kt) y el paquete `ui/chat/`). Se abre con el botón "Chat" de la pantalla de Sia (el toque largo sigue ofreciendo empezar de cero en la voz) y con la fila "Chat con Sia" de Más.

- **Lista de conversaciones** (`ChatList.kt`): las reales del usuario (`GET /api/conversations`), botón "Nueva conversación" y borrado con confirmación (`DELETE /api/conversations/{id}`; lo que Sia registró no se borra).
- **Conversación** (`ChatConversation.kt`, `ChatComposer.kt`): carga los mensajes con `GET /api/conversations/{id}`, muestra burbujas del usuario y de Sia (los mensajes de herramientas no se muestran como burbuja) y, a partir de los `tool_calls`, tarjetas de lo que Sia hizo (gasto o ingreso registrado, día marcado, tarifa, documento con botón "Abrir", también para el PDF de una preliminar de factura, presentación, formato de reporte). Las respuestas se dibujan con un renderizador de Markdown propio, sin dependencias (`ui/chat/markdown/`): negrita, cursiva, código, títulos, listas y tablas con desplazamiento horizontal.
- **Modo completo:** envía `quick_mode=false`, igual que la web: clasificador, agente y formateador, y las herramientas se ejecutan de verdad (no hay botón "Listo").
- **Conexión propia:** el `ChatViewModel` crea su propia instancia de `ChatWsClient` (no la del asistente rápido, que sigue viva en la pila de navegación y recibiría los eventos) y la cierra al salir; antes de conectar renueva el token si venció (`SessionRefresher`).
- **Entrada:** texto multilínea, dictado (graba y transcribe con `BatchSttClient`; el texto queda en el campo para revisarlo), adjuntos (escáner, galería o archivo, subidos con `ChatAttachmentUploader`) y bocina para escuchar la respuesta (`tts_enabled`).
- **Reintento sin duplicar:** si un envío falla, antes de reenviar consulta al servidor si el mensaje ya quedó guardado.
- **Lección de plataforma:** una expresión regular con la bandera `(?U)` funcionaba en las pruebas de la JVM pero Android (ICU) no la acepta, y la app se cerraba al abrir el chat. Se detectó en el emulador; por eso las expresiones regulares de la app evitan banderas exclusivas de Java.

## 11. Facturas y documentos

### 11.1 Facturas

[InvoicesScreen.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/invoices/InvoicesScreen.kt), [InvoicesViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/invoices/InvoicesViewModel.kt), [InvoiceDetailScreen.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/invoices/InvoiceDetailScreen.kt), [InvoiceDetailViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/invoices/InvoiceDetailViewModel.kt), `RegisterInvoiceSheet.kt` y [InvoiceRepository.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/invoice/InvoiceRepository.kt).

- **Listado.** Filtra por tipo (gasto, ingreso o sin clasificar) y por bus. Permite subir una factura nueva desde el escáner, la galería o un archivo. Los PDF del escáner se nombran `Factura dd-MM-yyyy HHmm.pdf`.
- **Subida.** `InvoiceRepository.upload(..., archive = true)` crea la factura ya guardada. Si el servidor no conoce `archive` y la devuelve como borrador, el repositorio envía `PATCH {guardada: true}`. El resultado es `InvoiceUploadOutcome.Created` (abre el detalle y conserva en memoria la categoría sugerida por el OCR) o `Duplicate` (diálogo de factura repetida). Un 415 muestra "Ese tipo de archivo no se puede leer como factura. Usa foto, PDF o XML.".
- **Detalle.** Formulario editable (tipo, emisor, RUC de 11 dígitos, fecha, serie, número, monto, moneda PEN, USD o EUR, descripción, bus y notas). Al guardar, `changesFrom(base)` arma un `PATCH` solo con los campos cambiados y envía `null` explícito para los vaciados. Incluye vista previa del archivo con zoom, aviso de posibles duplicados (`GET api/invoices/{id}/duplicates`), abrir y compartir, y los diálogos modelados en `InvoiceDetailDialog` (mover, decisión sobre el movimiento vinculado, duplicado en Documentos, borrar y salir sin guardar).
- **Registro.** `RegisterInvoiceSheet` registra la factura como gasto (de un bus, de todos los buses o del negocio) o como ingreso, con la fecha de la factura, la de hoy o una elegida. Los campos que se dejan vacíos los completa el servidor con los datos del OCR.

### 11.2 Vinculación con movimientos

`InvoiceRepository` ofrece `forMovement(ref)` (factura de un gasto o ingreso; el servidor puede devolver `null` en JSON), `attach(ref, archivo, force, replace)` para subir y vincular en un paso, y `link(invoiceId, ref, replace)` para vincular una factura ya guardada. `MovementRef` es la interfaz sellada común (`Expense(id)` o `Income(id)`) que usan la hoja de edición, la pantalla de gastos y el detalle de factura.

### 11.3 Documentos

[DocumentsScreen.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/library/DocumentsScreen.kt), [DocumentsViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/library/DocumentsViewModel.kt), [DocumentDetailScreen.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/library/DocumentDetailScreen.kt), [DocumentDetailViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/library/DocumentDetailViewModel.kt), `UploadDocumentSheet.kt` y [LibraryRepository.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/library/LibraryRepository.kt).

- **Navegación por carpetas.** Muestra la ruta de carpetas desde "Raíz". La búsqueda (con espera de 400 ms) y el filtro de vencimiento (`ExpiryFilter { ALL, EXPIRED, SOON }`, donde "Vencen pronto" significa dentro de 30 días) se aplican a todas las carpetas. El botón "atrás" primero quita la búsqueda o el filtro, luego sube de carpeta y por último sale. La creación y gestión de carpetas se realiza desde la web.
- **Modo sin señal.** Usa `LibraryOfflineCache` (sección 8.3).
- **Subida.** `UploadDocumentSheet` pide nombre (hasta 200 caracteres), descripción, vencimiento opcional (si se deja vacío, el servidor intenta leerlo del documento) y alcance (general, un bus o todos los buses). Si el nombre ya existe, el servidor responde 409 y la hoja ofrece "Mantener ambos" (`on_conflict=auto_rename`) o "Reemplazar el existente" (`on_conflict=replace`). Después de subir o editar, se pide al servidor que reconcilie los avisos.
- **Detalle.** Muestra primero lo guardado en el teléfono y luego lo del servidor; ofrece vista previa, abrir, compartir, editar datos, mover a Facturas y eliminar. El alcance "Varios buses" solo se ofrece al editar si el documento ya lo tenía, porque su selección se hace en la web.

### 11.4 Reclasificación entre Facturas y Documentos

Un archivo puede cambiar de sección conservando su historia. El flujo del servidor se describe en la sección 9.5 de [Arquitectura del sistema](03-arquitectura.md); en el cliente:

- **De factura a documento.** `InvoiceRepository.moveToDocuments(invoiceId, name, linked, force)` llama a `POST api/library/documents/from-invoice/{invoice_id}`. Si el servidor responde 409 con `detail.error = "linked_movement"`, el resultado es `NeedsLinkedDecision` y la interfaz pregunta si se conserva o se borra el gasto o ingreso vinculado (`linked = "keep"` o `"delete"`). Con `"duplicate"`, el resultado es `Duplicate` y se ofrece quitar la factura porque el documento ya existe.
- **De documento a factura.** `LibraryRepository.moveToInvoices(documentId, force)` llama a `POST api/invoices/from-document/{document_id}`, que ejecuta el OCR en el servidor. Si ya existe la factura, la interfaz pregunta "Ya está en Facturas. ¿Lo quito de Documentos?" y `removeDuplicateOfInvoice` repite la llamada con `remove_source=true`: el servidor borra el documento y guarda su vencimiento, carpeta y buses en la factura para restaurarlos si vuelve a Documentos. Con un servidor que ignora `remove_source`, el cliente borra el documento con `DELETE` como antes.
- Tras mover, la pantalla de detalle se reemplaza por la del nuevo elemento (sección 5.3).

---

## 12. Escáner y "Mis escaneos"

"Mis escaneos" es un gestor local de documentos escaneados. Cada escaneo es un PDF que se guarda primero en el teléfono y se sube, cuando hay señal, a Facturas o a Documentos.

### 12.1 Captura con ML Kit

El escáner es la pantalla de Google ML Kit Document Scanner (`play-services-mlkit-document-scanner` 16.0.0-beta1), configurada con `setGalleryImportAllowed(true)`, `setResultFormats(RESULT_FORMAT_PDF)` y `setScannerMode(SCANNER_MODE_FULL)`: detecta bordes, recorta, admite varias páginas e importar desde la galería. Se lanza con `StartIntentSenderForResult` y devuelve el `Uri` del PDF y el número de páginas. El módulo lo provee Google Play Services; el manifiesto declara `com.google.mlkit.vision.DEPENDENCIES = docscanner` para que se descargue al instalar la app.

La misma configuración aparece en tres puntos: `rememberDocumentScanner` en [FileSources.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/components/FileSources.kt) (Gastos, Facturas, Documentos y editor de movimientos), el lanzador propio de `VoiceScreen` y la acción "Agregar página" de `ScanDetailScreen`.

El escáner anterior, de desarrollo propio (detección de bordes con un modelo TFLite y OpenCV), fue eliminado; su código se conserva fuera de la compilación en `Bovapp/scanner_backup_*`.

Desde Sia, al terminar el escaneo aparece el diálogo "Guardar escaneo": nombre obligatorio, tipo obligatorio sin valor preseleccionado (factura o boleta, o documento) y vencimiento opcional solo para documentos. El estado del diálogo sobrevive a la rotación y descartar el escaneo pide confirmación. Al aceptar, `ScanUploader.saveAndUpload` guarda el PDF (en `writeScope`), se muestra "Guardado en el celular. Subiendo…" y se abre el detalle del escaneo.

### 12.2 Modelo y estados

[ScanDoc.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/scan/ScanDoc.kt) define:

- `ScanType { SIN_TIPO, FACTURA, DOCUMENTO }`.
- `ScanSyncState { LOCAL, PENDING, UPLOADING, SYNCED, ERROR }`.
- `ScanDoc(id, name, fileName, createdAtEpochMs, pageCount, type, uploaded, remoteId, syncState, uploadedSha256, remoteName, lastError, vencimiento, editedAfterSync, syncStartedAtEpochMs)`. Todos los campos agregados después tienen valor por defecto, por lo que los índices antiguos se siguen leyendo. `isLegacyUpload` identifica los escaneos subidos con versiones anteriores de la app, que no guardaban el identificador remoto.

```mermaid
flowchart LR
    NEW["Escaneo guardado"] -->|"sin tipo"| LOCAL["LOCAL"]
    NEW -->|"con tipo"| PEND["PENDING"]
    LOCAL -->|"se elige Factura o Documento"| PEND
    PEND -->|"subida en cola"| UPL["UPLOADING"]
    UPL -->|"subido o encontrado por huella"| SYN["SYNCED"]
    UPL -->|"sin señal"| PEND
    UPL -->|"otro error"| ERR["ERROR"]
    ERR -->|"reintento manual o tras 15 min"| UPL
    SYN -->|"copia remota perdida: Guardar de nuevo o fallo al mover"| LOCAL
```

### 12.3 Almacenamiento local

- [ScanStore.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/scan/ScanStore.kt) persiste la lista en `filesDir/scans/index.json` con escritura atómica (`index.json.tmp` y renombrado). Si el índice no se puede leer, lo copia como `index.corrupt-{millis}.json` y empieza con una lista vacía, sin sobrescribir el original. Usa `coerceInputValues` para que un valor de enumeración desconocido tome su valor por defecto.
- [ScanRepository.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/scan/ScanRepository.kt) expone `scans: StateFlow<List<ScanDoc>>` ordenada por fecha y serializa todas las escrituras con un `Mutex`. `saveScan` copia el PDF de ML Kit a `filesDir/scans/{uuid}.pdf`. Borrar un escaneo solo lo elimina del teléfono; la copia en la plataforma no se toca.

### 12.4 Subida y sincronización

[ScanUploader.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/scan/ScanUploader.kt) es un `@Singleton` con ámbito de corrutinas propio, por lo que la subida continúa aunque el usuario cambie de pantalla.

- **Disparadores de reintento.** Al crearse registra un `NetworkCallback` sobre la red por defecto: reintenta 1,5 s después de que aparece una red y 0,5 s después de que una red pasa a estar validada. También reintentan el `init` de `ScansViewModel` y el de `VoiceRecorderViewModel`. Como Sia es la pantalla de arranque, el callback queda registrado al abrir la app.
- **Qué se reintenta.** Los escaneos `PENDING`; los `ERROR` solo si pasaron 15 minutos desde el último intento (`ERROR_RETRY_BACKOFF_MS`); los `UPLOADING` que quedaron huérfanos porque la app se cerró a mitad de la subida; y los escaneos antiguos, que se intentan vincular por huella.
- **Exclusión.** Hay un `Mutex` por escaneo y la subida usa `tryLock`, de modo que nunca corren dos subidas del mismo escaneo.
- **Idempotencia.** Antes de subir se calcula la huella SHA-256. Si hubo un intento previo que pudo llegar al servidor, primero se consulta `GET api/library/locate?sha256=...`: si el archivo ya está en la sección correcta, se marca como sincronizado sin volver a subirlo; si está en la otra sección (porque el usuario cambió el tipo sin señal), se mueve en el servidor. Un borrador de factura no cuenta como encontrado.
- **Subida por tipo.** Las facturas se suben con `InvoiceRepository.upload(..., archive = true)`; un duplicado se vincula a la factura existente. Los documentos se suben con alcance general, `on_conflict = "auto_rename"` y el vencimiento elegido, y el escaneo guarda el nombre final que asignó el servidor.
- **Fallos.** Un error de red deja el escaneo en `PENDING` con el aviso "Sin señal: se subirá sola cuando haya conexión." (y un único aviso emergente); cualquier otro error lo deja en `ERROR` con el mensaje de `userMessage()`.
- **Avisos.** `events: SharedFlow<String>` publica mensajes de resultado ("Guardado en Facturas", "Ya está en Documentos", avisos de sin señal) que Sia y las pantallas de escaneos muestran como avisos breves.

### 12.5 Cambio de sección, duplicados y verificación

- `move(id, to, linked, force)` cambia un escaneo entre Facturas y Documentos. Si todavía no está en la plataforma, cambia el tipo y lo encola (si hubo un intento de subida previo, antes lo busca por huella en el servidor); si ya está sincronizado, usa la reclasificación del servidor (sección 11.4). El resultado es `MoveOutcome { Ok, NeedsLinkedDecision, Duplicate, Error }`.
- `resolveDuplicate` atiende el caso "ya está en el destino": borra la copia de origen y apunta el escaneo a la existente.
- `verifyRemote(id)`, invocado al abrir el detalle, comprueba que la copia remota siga existiendo. Si el servidor responde 404, la busca por huella (pudo moverse desde la web) y la vuelve a apuntar; si no aparece, deja el aviso "No encontramos la copia en la plataforma." sin cambiar el estado `SYNCED` y ofrece "Guardar de nuevo" (`saveAgain`), que devuelve el escaneo a `LOCAL` y, si tenía tipo, lo vuelve a encolar. Sin señal no modifica nada.
- `adoptLegacy` vincula por huella los escaneos subidos con versiones anteriores de la app.
- Un 404 con el mensaje de servidor antiguo (sección 6.4) no se interpreta como "copia borrada".

### 12.6 Edición de páginas

[PdfUtils.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/scan/PdfUtils.kt) edita los PDF sin librerías externas: rasteriza las páginas con `PdfRenderer` (1 240 px de ancho) y reconstruye el archivo con `PdfDocument`. `writePdf` escribe en un temporal, sincroniza el descriptor, verifica con `PdfRenderer` que el número de páginas sea el esperado y solo entonces reemplaza el original; si algo falla, el original queda intacto.

`ScanDetailViewModel.addPages` y `deletePage` ejecutan la reescritura dentro de `withScanLock` (para no subir un archivo a medias) y en un contexto `NonCancellable`. Si el escaneo ya estaba subido, se marca `editedAfterSync` y la pantalla ofrece "Reemplazar en la plataforma" (`replaceRemote`): un documento se vuelve a subir con `on_conflict = "replace"` conservando nombre, descripción, carpeta, vencimiento, alcance y buses (mismo identificador); una factura se sube de nuevo y la anterior solo se borra si no está registrada como gasto o ingreso.

### 12.7 Pantallas

- `ScansListScreen` y `ScansViewModel`: lista de escaneos con chips de estado y confirmación de borrado, cuyo texto depende de si el escaneo está en la plataforma.
- `ScanDetailScreen` y `ScanDetailViewModel`: páginas renderizadas, agregar y quitar páginas, panel de estado de sincronización, acciones "Guardar como Factura" y "Guardar como Documento", compartir, abrir la copia en Facturas o Documentos, y los diálogos de `ScanDetailDialog` (mover, decisión sobre el movimiento vinculado, duplicado, borrar escaneo, borrar página y reemplazar). Mientras hay una operación en curso, el botón "atrás" está bloqueado.

---

## 13. Tema visual y componentes

El tema se define en Compose en `ui/theme/` y sigue el sistema de diseño del proyecto (`Frontend/template/`), con diferencias que se señalan a continuación.

### 13.1 Colores

[Color.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/theme/Color.kt) define cada token con un valor claro y uno oscuro. Los tokens son *getters* que leen el estado `isBovDarkTheme`: así funcionan en cualquier lugar (también dentro de un `Canvas`) y la interfaz se recompone sola al cambiar de modo. La paleta oscura es la misma de la web (`Frontend/src/styles/tokens.css`, bloque `.dark`).

| Grupo | Claro | Oscuro |
|---|---|---|
| Marca, azul petróleo (fondos de botones, micrófono) | `bovTeal400 #14525E` (escala `bovTeal200` a `bovTeal700`, fija en ambos modos) | Igual |
| Acento para texto e íconos de marca (`bovAccent`) | `#14525E` | `#6FA6B2` |
| Fondo teñido de marca (`bovTeal50`) | `#E6F0F2` | `#1A262B` |
| Texto (`bovFg1` a `bovFg4`) | `#0F1A1D`, `#4B5961`, `#7B8A93`, `#AEBAC1` | `#E8EEF0`, `#A8B5BD`, `#8A9BA6`, `#52606A` |
| Superficies (`bovSurface`, `bovSurface2`, `bovBg`) | `#FFFFFF`, `#EEF3F5`, `#F4F7F8` | `#11171A`, `#1A2226`, `#0A0E10` |
| Trabajado (`bovWorked`, fondo, fuerte) | `#2F8F66`, `#E0F0E8`, `#1F6A47` | `#3FAA7A`, `#162925`, `#56C28F` |
| No trabajado | `#C94A4A`, `#F6E1E1`, `#A03333` | `#E06868`, `#2A2123`, `#F08585` |
| Sin registro | `#AEBAC1`, `#EAEFF1` | `#6B7B85`, `#1C2327` |
| Aviso | `#CC8A1F`, `#F6ECD4` | `#E0A040`, `#2E2A1F` |
| Colores de bus | Paleta de ocho (`Labels.BUS_COLORS`), igual a la web | Igual |

El verde y el rojo se reservan para los estados trabajado y no trabajado. El contenido sobre un fondo de marca usa `bovOnBrand` (blanco en ambos modos). Los tokens `bovAmber50` a `bovAmber700` son alias de los tonos teal: la paleta ámbar original se reemplazó sin renombrar los tokens.

### 13.2 Esquema Material 3

[Theme.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/theme/Theme.kt) define `BovAppTheme(themeMode)`, que resuelve el modo, fija `isBovDarkTheme` antes de componer el contenido, ajusta los íconos de las barras del sistema (oscuros sobre fondo claro y claros sobre fondo oscuro) y arma el esquema de Material 3 correspondiente. En el esquema claro, `primary` es el azul petróleo, `tertiary` el verde de trabajado, `error` el rojo de no trabajado, `background` el gris claro de fondo y `surface` blanco. En el oscuro, `primary` es el acento claro (`#6FA6B2`, legible como texto sobre fondo oscuro) y los `surfaceContainer*` se fijan con la paleta del proyecto para que diálogos, hojas y menús no tomen el tinte violeta por defecto de Material.

### 13.2.1 Apariencia: claro, oscuro o automático

Como en la web, el usuario elige la apariencia en Más, tarjeta "Apariencia": Automático (sigue el modo del celular, valor por defecto), Claro u Oscuro. La preferencia la guarda [ThemePreferences.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/settings/ThemePreferences.kt) en `SharedPreferences` y la expone `ThemeViewModel`; `MainActivity` la lee y se la pasa a `BovAppTheme`.

### 13.2.2 Vidrio esmerilado

La barra de pestañas y las cabeceras flotantes de Inicio, Resumen y Más usan la biblioteca Haze (`dev.chrisbanes.haze`): desenfocan lo que pasa por detrás (`hazeSource` en el contenido y `hazeEffect` en la barra o cabecera) y le ponen un velo del color de la superficie, con el estilo compartido `bovGlassHazeStyle()`. El desenfoque real requiere Android 12 o superior; en versiones anteriores Haze usa un velo casi opaco (94 %), de modo que el contenido nunca se ve transparente detrás de la barra.

### 13.3 Tipografía

[Type.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/theme/Type.kt) usa fuentes descargables de Google Fonts a través de Play Services: "Plus Jakarta Sans" para los títulos e "Inter" para el cuerpo. Los montos usan `FontFamily.Monospace` del sistema; según el comentario del código, JetBrains Mono requeriría incluir el archivo de fuente en la app. La escala va de 56 sp (`displayLarge` y el estilo de monto destacado) a 11 sp (`labelSmall`), con cuerpo de texto de 14 a 18 sp.

Esto difiere del sistema de diseño web, que define "Manrope" para texto y títulos y "JetBrains Mono" para montos (`Frontend/template/colors_and_type.css`).

### 13.4 Iconos

`BovIcon(name)` recibe nombres al estilo de Lucide ("home", "calendar-days", "mic", etc.) y los traduce a iconos de Material (`Icons.Filled`); la app no incluye los iconos Lucide reales. Un nombre sin traducción muestra un icono de ayuda: es el caso de "dollar-sign", que usa la tarjeta de cambio de tarifa. La descripción de accesibilidad es el nombre técnico en inglés.

### 13.5 Componentes reutilizables

- [BovComponents.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/components/BovComponents.kt): `BovButton` (variantes primaria, secundaria, fantasma y tinta; alto mínimo de 48 dp), `StatusPill`, `BusChip`, `BovTabBar`, `BovScreenHeader`, `BovCard`, `BovAmount` y `BovEmptyState`.
- [BovCommon.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/components/BovCommon.kt): bloques de carga y error con "Reintentar", diálogos de confirmación y de opciones, `MoneyField` (prefijo "S/ ", teclado decimal), `DateField` (selector de fecha con conversión UTC para no correr un día), selectores de categoría y de buses, y `BovSubScreenScaffold`, el esqueleto de las subpantallas de Más.
- [FileSources.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/components/FileSources.kt): escáner, selector de imágenes, selector de archivos (PDF, imágenes y XML para facturas) y la hoja "¿De dónde lo sacamos?" con las opciones Escanear, Foto de la galería y Archivo.

### 13.6 Formato de montos y fechas

- `Money` ([Money.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/util/Money.kt)) formatea como "S/ 1,234.50" con separadores fijos (`Locale.US`) y redondeo `HALF_UP`, usa el signo menos tipográfico para negativos, interpreta entradas como "S/ 12.5", "1,234.5" o "12,50", y ofrece `toApi`, `splitEqually` y `rebalance`.
- `Dates` usa los nombres de mes del español peruano ("Setiembre"), semanas que empiezan en lunes y `expiryLabel`, que clasifica un vencimiento en vencido, vence hoy, vence pronto (hasta 30 días), fecha futura o sin vencimiento.
- `Labels` contiene las categorías de gasto (combustible, llantas, sueldo, adelanto de sueldo, mantenimiento, repuestos, SOAT o seguro, peaje y otro), los alcances y los tipos de factura.

### 13.7 Accesibilidad

Pensando en un usuario mayor, el comentario de [BovCommon.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/components/BovCommon.kt) fija como criterio toques de al menos 48 dp y textos de 15 sp o más. En el código predominan los textos de 15 a 18 sp, aunque ese archivo también usa algunos de 13 y 14 sp; `BovButton` tiene un alto mínimo de 48 dp y las filas de Más, de 72 dp. La pantalla de Sia admite tanto tocar como mantener presionado el micrófono y fija su posición para que no se desplace entre fases.

---

## 14. Compilación

### 14.1 Herramientas

| Herramienta | Versión | Archivo |
|---|---|---|
| Gradle | 8.12 | `gradle/wrapper/gradle-wrapper.properties` |
| JVM del daemon de Gradle | 21 | `gradle/gradle-daemon-jvm.properties` |
| Android Gradle Plugin | 8.9.1 | [libs.versions.toml](../Bovapp/gradle/libs.versions.toml) |
| Kotlin y plugins de Compose y serialización | 2.1.20 | Mismo archivo |
| KSP (procesador de anotaciones de Hilt) | 2.1.20-1.0.32 | Mismo archivo |
| Nivel de bytecode | Java 17 (`sourceCompatibility`, `targetCompatibility` y `jvmTarget`) | [app/build.gradle.kts](../Bovapp/app/build.gradle.kts) |

`settings.gradle.kts` usa `FAIL_ON_PROJECT_REPOS` con los repositorios de Google, Maven Central y JitPack. `gradle.properties` asigna 4 GB de memoria a Gradle.

### 14.2 Dependencias

| Área | Biblioteca | Versión |
|---|---|---|
| Base | `androidx.core:core-ktx` | 1.18.0 |
| Base | `androidx.activity:activity-compose` | 1.13.0 |
| Interfaz | Compose BOM (ui, ui-graphics, ui-tooling-preview, material3, material-icons-extended, ui-text-google-fonts) | 2024.12.01 |
| Interfaz | `androidx.navigation:navigation-compose` | 2.8.5 |
| Interfaz | `com.google.android.material:material` (tema XML base) | 1.10.0 |
| Inyección | `com.google.dagger:hilt-android` y `hilt-compiler` | 2.52 |
| Inyección | `androidx.hilt:hilt-navigation-compose` | 1.2.0 |
| Red | `com.squareup.retrofit2:retrofit` | 2.11.0 |
| Red | `retrofit2-kotlinx-serialization-converter` | 1.0.0 |
| Red | `okhttp` y `logging-interceptor` | 4.12.0 |
| Serialización | `kotlinx-serialization-json` | 1.7.3 |
| Almacenamiento | `androidx.security:security-crypto` | 1.1.0-alpha06 |
| Almacenamiento | `androidx.datastore:datastore-preferences` (declarada, sin uso en el código) | 1.1.1 |
| Ciclo de vida | `lifecycle-viewmodel-compose` y `lifecycle-runtime-compose` | 2.8.7 |
| Concurrencia | `kotlinx-coroutines-android` | 1.9.0 |
| Cámara | CameraX: core, camera2, lifecycle y view (versión fijada en `app/build.gradle.kts`) | 1.4.0 |
| Escáner | `play-services-mlkit-document-scanner` | 16.0.0-beta1 |
| Interfaz | `dev.chrisbanes.haze:haze` (vidrio esmerilado; 1.5.x es la última compatible con Compose 1.7) | 1.5.4 |
| Pruebas | JUnit | 4.13.2 |
| Pruebas instrumentadas | `androidx.test.ext:junit` y `espresso-core` | 1.3.0 y 3.7.0 |

No se usan Room, WorkManager, bibliotecas de carga de imágenes, Firebase ni bibliotecas de registro. El catálogo declara `appcompat` 1.6.1, pero no se incluye en las dependencias.

### 14.3 Configuración del módulo

- `minSdk 26`. Según el comentario del archivo, se subió de 24 a 26 porque la biblioteca LiteRT del escáner anterior fallaba en versiones previas a Android 8; LiteRT ya no se usa, pero el valor se mantuvo.
- `ndk.abiFilters` limita las bibliotecas nativas a `arm64-v8a` y `armeabi-v7a`.
- Builds de prueba local: `app/build.gradle.kts` acepta dos propiedades opcionales. `-PbovApiUrl=http://10.0.2.2:8000/` apunta la app al backend de la PC (llega como `BuildConfig.BOV_API_URL`, que usa `BovApiConfig.BASE_URL`, y habilita HTTP sin cifrar solo en ese caso mediante el placeholder `usesCleartextTraffic`), y `-PbovEmulador=true` agrega la arquitectura `x86_64` para el emulador. Sin esas propiedades el APK apunta a producción (`https://api.example.com/`), solo trae ARM y no permite HTTP sin cifrar. Un APK compilado con esas propiedades no debe instalarse en el celular de uso real.
- `packaging.jniLibs.pickFirsts` incluye `**/libc++_shared.so` para evitar conflictos por bibliotecas duplicadas.
- `buildFeatures.compose = true`, sin View Binding ni campos de `BuildConfig` propios.
- `release` tiene `isMinifyEnabled = false` y no declara `signingConfig`.

### 14.4 Manifiesto, permisos y `FileProvider`

[AndroidManifest.xml](../Bovapp/app/src/main/AndroidManifest.xml):

| Permiso | Uso |
|---|---|
| `INTERNET` | Comunicación con el backend |
| `ACCESS_NETWORK_STATE` | Detección de red para reintentar subidas y mostrar mensajes de sin conexión |
| `RECORD_AUDIO` | Micrófono de Sia; se pide en tiempo de ejecución |
| `MODIFY_AUDIO_SETTINGS` | Declarado; el comentario del manifiesto lo describe como opcional para mejorar la captura |
| `CAMERA` | Cámara propia de Sia con CameraX (`android.hardware.camera` declarado con `required="false"`) |

- No hay permisos de almacenamiento: los informes se guardan en Descargas con `MediaStore` y el resto de archivos vive en el almacenamiento privado de la app. No hay notificaciones del sistema: los avisos son internos y se consultan por HTTP.
- La única `Activity` es `MainActivity`, con `exported="true"`, un único filtro de intención `MAIN`/`LAUNCHER` y `windowSoftInputMode="adjustResize"`.
- `android:allowBackup="true"` con reglas que excluyen el archivo cifrado de sesión.
- El `FileProvider` (autoridad `com.bova.Bovapp.fileprovider`, no exportado) expone cinco rutas en `res/xml/file_paths.xml`: `camera` (`cache/camera/`), `generated_docs` (`cache/generated_docs/`), `scans` (`files/scans/`), `remote_files` (`cache/remote_files/`) y `reports` (`cache/reports/`).

### 14.5 Compilación y APK de depuración

No hay scripts de compilación propios ni integración continua. Se usan las tareas estándar del Android Gradle Plugin con el wrapper:

```text
gradlew.bat assembleDebug        (Windows)
./gradlew assembleDebug          (Linux o macOS)
gradlew.bat testDebugUnitTest    pruebas unitarias
```

El APK resultante queda en `Bovapp/app/build/outputs/apk/debug/app-debug.apk`. La última compilación de la copia local (28 de septiembre de 2026) pesa 32 652 707 bytes (unos 31 MB).

`app/build.gradle.kts` aplica además `download-tflite.gradle.kts`, un script heredado del escáner propio que, enganchado a `preBuild`, descarga desde GitHub el modelo `fairscan-segmentation-model.tflite` (versión v1.2.0) y lo copia a `build/generated/assets/`, que está declarado como carpeta de assets. En consecuencia:

- La primera compilación en una máquina nueva necesita acceso a GitHub, porque la descarga se hace con `java.net.URL` y no depende del modo sin conexión de Gradle. Las siguientes reutilizan el archivo de `build/downloads/`, salvo que se borre la carpeta `build/`.
- El APK incluye el modelo (4 921 040 bytes) aunque ningún código lo usa.

### 14.6 Versión de publicación

No existe una configuración de publicación completa: la versión `release` no tiene firma declarada ni reducción de código, `versionCode` y `versionName` siguen en 1 y "1.0", y no se encontró en el proyecto configuración para publicar en una tienda. En la copia local, la única salida de compilación es el APK de depuración, y no se encontró en el proyecto ningún mecanismo de distribución. Los aspectos de despliegue del sistema completo están en [Despliegue y operación](12-despliegue-y-operacion.md).

---

## 15. Pruebas unitarias

[FoundationUtilsTest.kt](../Bovapp/app/src/test/java/com/bova/Bovapp/FoundationUtilsTest.kt) (258 líneas, JUnit 4) contiene 14 pruebas que se ejecutan en la JVM, sin emulador:

| Prueba | Qué verifica |
|---|---|
| `parseInput_acceptsCommaDecimalsAndGrouping` | Lectura de montos con coma decimal, separador de miles y símbolo de moneda |
| `splitEqually_givesExactCentsToFirstItems` | Reparto en partes iguales al céntimo |
| `rebalance_keepsTheSumAndNeverGoesNegative` | Reajuste de partes que conserva la suma y no produce negativos |
| `format_usesDotDecimalAndCommaGrouping` | Formato "S/ 1,234.50" |
| `longDate_isPeruvianSpanish` | Fechas largas en español peruano |
| `expiryLabel_coversEachCase` | Etiquetas de vencimiento en cada caso |
| `appJson_decodesMoneySentAsStrings` | Decodificación de montos enviados como cadena |
| `jsonBody_keepsExplicitNulls` | Conservación de `null` explícitos en los cuerpos parciales |
| `loginRequest_alwaysSendsRememberMe` | Envío de `remember_me` aunque coincida con el valor por defecto |
| `apiCall_mapsErrorsToSpanishMessages` | Traducción de errores HTTP a mensajes en español |
| `apiCall_rethrowsCancellation` | Relanzamiento de la cancelación de corrutinas |
| `apiCall_emptyBodyIsAFailure` | Un 2xx sin cuerpo se trata como error |
| `expenseFilter_buildsCsvAndSkipsEmptyValues` | Construcción de los parámetros de filtro de gastos |
| `contentDisposition_prefersUtf8FilenameStar` | Prioridad de `filename*` en UTF-8 al nombrar informes |

Las pruebas cubren utilidades e infraestructura: formato y cálculo de montos, fechas, serialización y el contrato de manejo de errores. No hay pruebas de ViewModels, repositorios con un servidor simulado, interfaz ni integración; `ExampleUnitTest` y `ExampleInstrumentedTest` son las plantillas de Android Studio. La estrategia de pruebas del sistema completo se describe en [Pruebas y aseguramiento de la calidad](13-pruebas-y-calidad.md).

---

## 16. Limitaciones y deuda técnica

Observaciones verificadas en el código. El registro de decisiones y el plan de trabajo futuro están en [Decisiones técnicas, limitaciones y trabajo futuro](14-decisiones-y-limitaciones.md).

**Versionado y publicación**

1. Por la situación descrita en la sección 1.1, el código de la app no tiene historial de cambios ni respaldo en un repositorio.
2. No hay configuración de publicación: sin firma de `release`, sin reducción de código ni reglas de ProGuard, versión fija en 1 y "1.0", y URL del servidor fijada en el código sin variantes por entorno.

**Restos del escáner eliminado**

3. `download-tflite.gradle.kts` sigue aplicado: el APK incluye un modelo de 4,9 MB sin uso y la primera compilación requiere red. Los 4 GB de memoria de Gradle, el `minSdk 26` y el repositorio JitPack se justificaban en los comentarios por ONNX, OpenCV o LiteRT, que ya no se usan.

**Código y dependencias sin uso**

4. Código sin uso: `DocumentUploader` y `BovApi.uploadDocument`, `createCameraImageUri` (la ruta `camera` del `FileProvider` sigue en uso por `PhotoCameraScreen`), `BovApi.refreshMobile` (la renovación se hace a mano en el autenticador), la ruta `summary` con `SummaryViewModel`, y `AudioRecorder.attachAudioEffects`. Varias pantallas reciben parámetros que ya no usan, como `onConfirm` de `VoiceScreen`.
5. Dependencias declaradas sin uso: DataStore Preferences (un comentario de `ChatWsClient` indica que la conversación se guarda en DataStore, pero se guarda en `SharedPreferences`) y `appcompat` en el catálogo. `layout/activity_main.xml` es una plantilla sin uso.

**Consistencia interna**

6. Existen dos clases llamadas `NetworkException`, una en `data.api` y otra en `data.auth`.
7. El manejo de errores es mixto: las clases indicadas en la sección 6.6 no usan `apiCall`, algunas capturan también la cancelación de corrutinas y generan textos técnicos que luego hay que reinterpretar.
8. Hay dependencias invertidas entre capas: varios repositorios importan `ui.util.Money`, y `LibraryOfflineCache`, un componente de datos, está declarado en el archivo de un ViewModel.
9. La configuración del escáner de ML Kit está repetida en tres lugares, y las versiones de `VoiceScreen` y `ScanDetailScreen` no registran un manejador de fallo como sí lo hace la de `FileSources`.
10. Las tarjetas de Sia formatean montos con una función propia que trunca los céntimos en lugar de redondearlos, distinta de `Money.format`. La lista de categorías del gasto manual de Sia duplica la de `Labels`.
11. Hay comentarios desactualizados: el manifiesto indica que `RECORD_AUDIO` todavía no se usa, `ThinkingSoundPlayer` documenta un volumen del 30 % cuando el valor es 0,9, y algunos comentarios de `VoiceScreen` describen el escáner anterior.

**Comportamiento**

12. La casilla "Mantener sesión iniciada (30 días)" no tiene efecto: la app siempre pide un refresh de 30 días.
13. El cierre de sesión no borra la copia local de la biblioteca, los archivos en caché, los escaneos, la conversación activa ni la preferencia de voz; la copia de la biblioteca solo se borra si entra otra cuenta.
14. Varios mensajes de confirmación terminan con el carácter de verificación U+2713, un símbolo decorativo que el sistema de diseño evita en la interfaz. El carácter aparece en 12 archivos, entre ellos `ScanUploader` y las pantallas de gastos, movimientos, facturas, documentos y escaneos (por ejemplo, "Cambios guardados" en el detalle de documento).
15. Desajuste entre cliente y servidor en el modo rápido (sección 10.5): la app conserva el manejo de documentos generados (`DOCUMENT_TOOLS`) y el envío de adjuntos para análisis, pero el conjunto de herramientas del modo rápido no incluye `generate_business_document` ni `analyze_uploaded_pdf`. Además, por lectura del código y sin reproducirlo en un dispositivo: si una respuesta trajera solo documentos, con la voz activada pasaría a `ANSWERED` y, al llegar el audio, el ViewModel la trataría como pregunta y cambiaría a `SPEAKING`, lo que ocultaría la lista de documentos.
16. El icono "dollar-sign" no tiene traducción y la tarjeta de cambio de tarifa muestra un icono de ayuda. Las descripciones de accesibilidad de los iconos están en inglés.
17. La tipografía de Android (Plus Jakarta Sans, Inter y monoespaciada del sistema) no coincide con la del sistema de diseño web (Manrope y JetBrains Mono).

**Calidad**

18. Las pruebas automatizadas se limitan a utilidades; no hay pruebas de ViewModels, repositorios, interfaz ni instrumentadas.
19. Algunas dependencias están en fase previa a la estable: `security-crypto` 1.1.0-alpha06 y ML Kit Document Scanner 16.0.0-beta1.
