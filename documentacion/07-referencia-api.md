# Referencia de la API

**Proyecto:** BovApp, sistema de gestión de flota de buses con asistente de voz
**Autor:** Fabricio Obando Gamboa
**Versión del documento:** 1.0, septiembre de 2026

---

## 1. Introducción

Este documento describe la interfaz HTTP y WebSocket que expone el backend de BovApp. Es la referencia para quien desarrolle un cliente nuevo, depure una integración o evalúe el contrato entre el backend y sus dos clientes (la aplicación web y la app Android).

Aquí se documentan el contrato (rutas, parámetros, respuestas y errores) y las convenciones transversales. Otros documentos cubren los temas relacionados:

- La estructura interna del backend, el arranque (`main.py`), la configuración y las tareas en segundo plano están en [Documentación técnica del backend](06-backend.md).
- El significado de cada entidad (bus, tarifa, registro diario, gasto, factura, documento) está en [Modelo de datos](05-modelo-de-datos.md).
- El funcionamiento del asistente Sia (agente, herramientas, modo rápido, verificación de completitud) está en [Asistente Sia: chat, voz e inteligencia artificial](08-asistente-sia.md).

La fuente de verdad es el código de [Backend/src/bovapp/api/](../Backend/src/bovapp/api/) y [main.py](../Backend/src/bovapp/main.py). Todo lo que se afirma aquí se contrastó con el código del árbol de trabajo de septiembre de 2026; el router de preliminares de factura (sección 3.28), agregado el 7 de octubre de 2026, se contrastó con el código de esa fecha.

### 1.1 Resumen cuantitativo

La aplicación FastAPI se declara con `title="BovApp API"` y `version="0.1.0"` ([main.py](../Backend/src/bovapp/main.py)). Registra 27 routers bajo el prefijo `/api` y un endpoint suelto, `GET /health`. En total hay 137 endpoints: 134 HTTP de los routers, 2 WebSocket y el de salud.

| Prefijo | Módulo | Endpoints | Propósito |
|---|---|---|---|
| `/api/auth` | [auth.py](../Backend/src/bovapp/api/auth.py) | 7 | Inicio y cierre de sesión (web y móvil), registro de usuarios |
| `/api/buses` | [buses.py](../Backend/src/bovapp/api/buses.py) | 5 | Flota del usuario |
| `/api/tarifas` | [tarifas.py](../Backend/src/bovapp/api/tarifas.py) | 6 | Tarifas por bus con vigencia por rango de fechas |
| `/api/records` | [records.py](../Backend/src/bovapp/api/records.py) | 5 | Registro diario (día trabajado o no trabajado) |
| `/api/expenses` | [expenses.py](../Backend/src/bovapp/api/expenses.py) | 5 | Gastos, incluidos los compartidos entre buses |
| `/api/extra-incomes` | [extra_incomes.py](../Backend/src/bovapp/api/extra_incomes.py) | 5 | Ingresos extra (viajes) |
| `/api/calendar` | [calendar.py](../Backend/src/bovapp/api/calendar.py) | 1 | Vista mensual consolidada de un bus |
| `/api/monthly-notes` | [monthly_notes.py](../Backend/src/bovapp/api/monthly_notes.py) | 2 | Nota libre por bus y mes |
| `/api/monthly-rates` | [monthly_rates.py](../Backend/src/bovapp/api/monthly_rates.py) | 3 | Tarifa oficial del mes |
| `/api/payroll` | [payroll.py](../Backend/src/bovapp/api/payroll.py) | 1 | Liquidación semanal del chofer |
| `/api/dashboard` | [dashboard.py](../Backend/src/bovapp/api/dashboard.py) | 8 | Resumen, tendencias, proyección y análisis con IA |
| `/api/reports` | [reports.py](../Backend/src/bovapp/api/reports.py) | 2 | Informe anual en Excel |
| `/api/conversations` | [conversations.py](../Backend/src/bovapp/api/conversations.py) | 4 | Historial del chat con Sia |
| `/api/chat` | [chat_ws.py](../Backend/src/bovapp/api/chat_ws.py) | 2 | WebSocket del asistente y prueba de vida |
| `/api/tts` | [tts.py](../Backend/src/bovapp/api/tts.py) | 1 | Texto a voz |
| `/api/stt` | [stt_ws.py](../Backend/src/bovapp/api/stt_ws.py) | 3 | Voz a texto (WebSocket en tiempo real y transcripción por lotes) |
| `/api/documents` | [documents.py](../Backend/src/bovapp/api/documents.py) | 3 | Documentos generados por Sia |
| `/api/library` | [library.py](../Backend/src/bovapp/api/library.py) | 15 | Biblioteca de documentos del usuario |
| `/api/notifications` | [notifications.py](../Backend/src/bovapp/api/notifications.py) | 6 | Avisos de vencimiento |
| `/api/slide-previews` | [slide_previews.py](../Backend/src/bovapp/api/slide_previews.py) | 4 | Presentaciones generadas por Sia |
| `/api/share` | [share.py](../Backend/src/bovapp/api/share.py) | 4 | Enlaces públicos de solo lectura |
| `/api/uploads` | [uploads.py](../Backend/src/bovapp/api/uploads.py) | 5 | Adjuntos temporales del chat |
| `/api/invoices` | [invoices.py](../Backend/src/bovapp/api/invoices.py) | 15 | Facturas y comprobantes con OCR |
| `/api/voice` | [voice.py](../Backend/src/bovapp/api/voice.py) | 1 | Confirmación de acciones del asistente por voz |
| `/api/business` | [business.py](../Backend/src/bovapp/api/business.py) | 9 | Perfil del negocio, logo y hoja membretada |
| `/api/home` | [home.py](../Backend/src/bovapp/api/home.py) | 1 | Pantalla de inicio de la app Android |
| `/api/preliminares` | [preliminares.py](../Backend/src/bovapp/api/preliminares.py) | 15 | Preliminares de factura: datos del emisor, clientes, cálculo, vista previa, generación e historial |

Hay dos routers con nombres parecidos. `/api/documents` sirve los archivos que genera Sia (PDF, PPTX, DOCX). `/api/library` gestiona los archivos que sube el usuario, como el SOAT o la revisión técnica.

---

## 2. Convenciones generales

### 2.1 URL base y documentación autogenerada

- Todas las rutas de negocio empiezan con `/api`. La única excepción es `GET /health`, que responde `{"status": "ok"}` sin autenticación.
- En producción, la web publicada en Vercel reenvía `/api/:path*` a `https://api.example.com/api/:path*` ([vercel.json](../Frontend/vercel.json)). Los WebSocket no pasan por ese reenvío: el cliente web construye la URL `ws`/`wss` con la variable `VITE_API_URL` o, si no está definida (desarrollo local), con el origen de la propia página ([apiBase.ts](../Frontend/src/lib/apiBase.ts)).
- El código no desactiva `/docs`, `/redoc` ni `/openapi.json` (no se usa `docs_url` ni `openapi_url` en ningún módulo). Por eso FastAPI publica por defecto la especificación OpenAPI y su interfaz interactiva. Este documento complementa esa especificación con las reglas de negocio y los mensajes de error que no aparecen en ella.

### 2.2 Formato de datos

| Aspecto | Convención |
|---|---|
| Cuerpo de petición y respuesta | JSON (`application/json`), salvo las subidas `multipart/form-data` y las descargas binarias |
| Montos | Tipo `Decimal` en el backend. Pydantic v2 los serializa como cadena, por ejemplo `"530.00"`. El cliente web los tipa como `string` ([types.ts](../Frontend/src/lib/types.ts)) |
| Fechas | `date` en formato ISO `YYYY-MM-DD` |
| Marcas de tiempo | `datetime` en ISO 8601 |
| Identificadores | Entero autoincremental para las entidades de negocio. El usuario usa UUID y se expone como cadena en `UserPublic.id` |
| Día actual | Se calcula en la zona horaria `America/Lima` (`today_lima()` en [timezone.py](../Backend/src/bovapp/services/timezone.py); [home.py](../Backend/src/bovapp/api/home.py) usa su propio `ZoneInfo("America/Lima")`) |
| Listas CSV en query | Parámetros como `bus_ids` o `categorias` se envían como texto separado por comas, por ejemplo `bus_ids=1,2,3` |
| Actualizaciones parciales | Los `PATCH` y el `PUT /api/business/profile` aplican solo los campos presentes en el cuerpo (`model_dump(exclude_unset=True)`). Un `null` explícito se distingue de un campo ausente |

### 2.3 Autenticación

El backend acepta dos transportes para el mismo JWT de acceso. Los dos comparten el motor de tokens de [security.py](../Backend/src/bovapp/services/security.py). Las dependencias que resuelven al usuario están en [auth.py](../Backend/src/bovapp/services/auth.py).

| Característica | Cliente web | App Android |
|---|---|---|
| Inicio de sesión | `POST /api/auth/login` | `POST /api/auth/login-mobile` |
| Renovación | `POST /api/auth/refresh`, con la cookie `bov_refresh` | `POST /api/auth/refresh-mobile`, con `refresh_token` en el cuerpo |
| Transporte del access token | Cookie `bov_access` (httpOnly) | Header `Authorization: Bearer <jwt>` |
| Protección CSRF | Double-submit: cookie `bov_csrf` y header `X-CSRF-Token` | No aplica: los tokens en header no los envía el navegador automáticamente |
| Cierre de sesión | `POST /api/auth/logout` borra las tres cookies (con la salvedad de 7.4) | El cliente descarta sus tokens (no hay endpoint de servidor) |
| WebSocket | Cookie `bov_access` en el handshake | Query `?token=<jwt>` |

**Tokens JWT.** Se firman con HS256 (`AUTH_JWT_ALGORITHM`) y la clave `AUTH_JWT_SECRET`. En [config.py](../Backend/src/bovapp/config.py), la clave por defecto es un valor de desarrollo que en producción debe sustituirse.

| Token | Claims | Duración por defecto |
|---|---|---|
| Access | `sub` (UUID del usuario), `kind="access"`, `is_superadmin`, `iat`, `exp` | `AUTH_ACCESS_TOKEN_MINUTES = 480` (8 horas) |
| Refresh | `sub`, `kind="refresh"`, `remember_me`, `iat`, `exp` | 7 días (`AUTH_REFRESH_TOKEN_DAYS_SHORT`) o 30 días si `remember_me` (`AUTH_REFRESH_TOKEN_DAYS_LONG`) |

Cada renovación emite un nuevo par access/refresh y conserva el indicador `remember_me` del token original. Los tokens no tienen estado: no hay tabla de sesiones ni lista de revocación.

**Cookies web.** Las cookies se configuran en `_cookie_kwargs` de [security.py](../Backend/src/bovapp/services/security.py).

| Cookie | httpOnly | Vida | Atributos comunes |
|---|---|---|---|
| `bov_access` | Sí | Hasta la expiración del access | `path="/"`, `secure=AUTH_COOKIE_SECURE` (defecto `False`), `samesite=AUTH_COOKIE_SAMESITE` (defecto `"lax"`), `domain=AUTH_COOKIE_DOMAIN` solo si no está vacío |
| `bov_refresh` | Sí | Hasta la expiración del refresh | Iguales |
| `bov_csrf` | No (JavaScript la lee) | Igual que el refresh | Iguales |

**Resolución del usuario en peticiones HTTP.** La dependencia `get_current_user_optional` toma el token del header `Authorization: Bearer` si existe y, si no, de la cookie `bov_access`. Si hay un header Bearer bien formado, la cookie se ignora aunque el token del header sea inválido. Un header `Authorization` con otro esquema se ignora y se usa la cookie. `get_current_user` responde `401 "Sesión inválida o expirada"` con el header `WWW-Authenticate: Bearer` cuando no hay usuario válido. Esto incluye el caso de un token válido cuyo usuario ya no existe.

```mermaid
flowchart TD
    A["Petición HTTP"] --> B{"¿Header Authorization Bearer?"}
    B -->|"Sí"| C["Token del header"]
    B -->|"No"| D{"¿Cookie bov_access?"}
    D -->|"Sí"| E["Token de la cookie"]
    D -->|"No"| X["401 Sesión inválida o expirada"]
    C --> F{"¿JWT válido con kind access?"}
    E --> F
    F -->|"No"| X
    F -->|"Sí"| G{"¿Existe el usuario del sub?"}
    G -->|"No"| X
    G -->|"Sí"| H["current_user disponible para el endpoint"]
```

**Flujo web.** El cliente web envía `credentials: "include"` en cada petición y agrega `X-CSRF-Token` a los métodos `POST`, `PUT`, `PATCH` y `DELETE` ([api.ts](../Frontend/src/lib/api.ts)). Al cargar la página llama a `POST /api/auth/refresh` para recuperar la sesión y un token CSRF nuevo ([useAuth.tsx](../Frontend/src/lib/useAuth.tsx)). Ante cualquier 401 posterior cierra la sesión local.

```mermaid
sequenceDiagram
    participant N as Navegador
    participant API as Backend
    N->>API: POST /api/auth/login con email y password
    API-->>N: 200 LoginResponse y cookies bov_access, bov_refresh, bov_csrf
    N->>API: GET /api/buses con cookie bov_access
    API-->>N: 200 lista de buses
    N->>API: POST /api/buses con cookies y header X-CSRF-Token
    API-->>N: 201 bus creado
    Note over N,API: Al recargar la página
    N->>API: POST /api/auth/refresh con cookie bov_refresh
    API-->>N: 200 con cookies rotadas y csrf_token nuevo
```

**Flujo móvil.** La app Android agrega el header Bearer mediante un interceptor de OkHttp. No lo agrega en `login-mobile` ni en `refresh-mobile`. Ante un 401 renueva el par de tokens con un `TokenAuthenticator` y reintenta la petición. El detalle está en [Documentación técnica de la app Android](10-app-android.md).

```mermaid
sequenceDiagram
    participant A as App Android
    participant API as Backend
    A->>API: POST /api/auth/login-mobile
    API-->>A: access_token y refresh_token en el cuerpo
    A->>API: Petición con Authorization Bearer
    API-->>A: 401 si el access expiró
    A->>API: POST /api/auth/refresh-mobile con refresh_token
    API-->>A: Nuevo par de tokens
    A->>API: Reintento con el nuevo Bearer
```

### 2.4 Protección CSRF

La dependencia `require_csrf` se declara en el decorador de cada mutación (`dependencies=[Depends(require_csrf)]`) y aplica estas reglas en orden:

1. Los métodos `GET`, `HEAD` y `OPTIONS` pasan sin comprobación.
2. Si la petición trae un header `Authorization: Bearer ...` bien formado, se omite la comprobación. El usuario se resuelve con ese mismo token y la cookie se ignora, así que omitir el CSRF no permite usar la cookie sin él.
3. En cualquier otro caso, la cookie `bov_csrf` y el header `X-CSRF-Token` deben existir y ser idénticos. Se comparan en tiempo constante con `secrets.compare_digest`. Si no, se responde `403 "CSRF token inválido o faltante (cookie bov_csrf y header X-CSRF-Token deben matchear)"`.

El token CSRF se genera con `secrets.token_urlsafe(32)`. Se renueva en cada login y refresh web, y también se devuelve en el campo `csrf_token` de `LoginResponse`.

Estas mutaciones no declaran `require_csrf`:

- `POST /api/auth/login`, `/refresh`, `/logout`, `/login-mobile` y `/refresh-mobile`.
- `POST /api/voice/confirm` y `POST /api/stt/transcribe`, pensadas para la app Android con Bearer.

### 2.5 Niveles de acceso

Las tablas de la sección 3 usan esta leyenda en la columna **Acceso**:

| Valor | Significado |
|---|---|
| Pública | Sin autenticación |
| Sesión | Requiere `get_current_user` (cookie `bov_access` o Bearer) |
| Sesión + CSRF | Además requiere `require_csrf` (ver 2.4) |
| Superadmin + CSRF | Requiere `require_superadmin` (403 `"Requiere permisos de superadmin"`) y `require_csrf` |
| Token WS | Autenticación del handshake WebSocket mediante `get_user_from_ws` (ver sección 4) |

**Aislamiento por usuario.** Todos los recursos de negocio tienen `user_id`. Los endpoints cargan el objeto y, si no existe o pertenece a otro usuario, responden **404** (no 403) con un mensaje como `"Bus no encontrado"`. Así no se revela si existe un recurso ajeno. Las excepciones a este patrón se detallan en la sección 7.

### 2.6 Convención de errores

Los errores siguen el formato por defecto de FastAPI:

```json
{"detail": "Bus no encontrado"}
```

- Los errores de validación de Pydantic (cuerpo, query, formulario o path con tipo incorrecto) responden **422**. El campo `detail` trae una lista de objetos con `type`, `loc`, `msg` e `input`. Excepción: las rutas de `/api/business` (sección 3.26) devuelven esos mismos errores como un texto en español en `detail`, con el nombre del campo y, si es muy largo, el máximo ([validacion.py](../Backend/src/bovapp/api/validacion.py)).
- Algunos endpoints también devuelven **422** con `detail` de texto para validaciones semánticas, por ejemplo `"hasta debe ser >= desde"`. El cliente debe aceptar ambas formas de `detail`.
- Un texto más largo que su columna que llegue a PostgreSQL (SQLSTATE `22001`, "value too long for type character varying(n)") responde **422** `"Uno de los datos es demasiado largo para guardarse. Acórtalo e inténtalo de nuevo."` en cualquier endpoint, en lugar de 500. Es la defensa general de [main.py](../Backend/src/bovapp/main.py) para lo que se escape de la validación de cada ruta: registra en el log la ruta, el error y la sentencia SQL sin sus valores. Lo mismo pasa con un texto que trae el carácter nulo U+0000, que PostgreSQL no guarda (SQLSTATE `22021`): responde **422** `"Uno de los datos tiene caracteres que no se pueden guardar. Revísalo e inténtalo de nuevo."`. Cualquier otro error de la base sigue respondiendo 500.
- Tres conflictos de la biblioteca devuelven **409** con `detail` como objeto estructurado: `name_conflict`, `linked_movement` y `duplicate` (ver 3.24).
- Los mensajes están en español.
- Las columnas **Errores** de la sección 3 listan solo los errores que el endpoint lanza de forma explícita. Los 401 y 403 de autenticación y CSRF, y los 422 de validación, pueden ocurrir en cualquier endpoint protegido.

| Código | Uso en BovApp |
|---|---|
| 400 | Reglas de negocio rechazadas por un servicio (`ValueError` al registrar una factura), herramienta no permitida en `/api/voice/confirm`, página fuera de rango, ingreso extra sin bus |
| 401 | Sin sesión, token inválido o expirado, credenciales incorrectas, refresh inválido |
| 403 | CSRF inválido o usuario sin rol de superadmin |
| 404 | Recurso inexistente o ajeno, archivo físico ausente, enlace público no disponible |
| 409 | Unicidad (placa o alias, registro diario duplicado, email), movimiento con factura ya vinculada, carpeta no vacía, conflictos estructurados de la biblioteca |
| 413 | Archivo o audio que supera el límite |
| 415 | Tipo de archivo no soportado |
| 422 | Validación de Pydantic y validaciones semánticas; texto más largo que su columna en la base |
| 500 | Falla interna al generar documentos (`"Falla interna: ..."`) |
| 502 | Fallo de un servicio externo o de una conversión: transcripción de ElevenLabs, vista previa con LibreOffice, reclasificación de archivos |
| 503 | Síntesis de voz no disponible (`TtsError`) |

### 2.7 Archivos, descargas y límites

- Casi todas las descargas usan el helper `content_disposition` de [http_utils.py](../Backend/src/bovapp/api/http_utils.py); las excepciones son `GET /api/library/documents/{id}/preview.pdf` y `GET /api/business/profile/letterhead`, que fijan el header con un nombre ASCII constante. El helper genera `attachment` o `inline` con dos nombres, según RFC 6266: `filename="<ascii>"` y `filename*=UTF-8''<codificado>`. El helper existe porque un nombre con tildes en forma NFD (por ejemplo "Revisión Técnica.pdf") producía un error 500 al codificar el header.
- Los archivos persistentes (facturas, documentos, logo, hoja membretada y vistas previas PDF) se transmiten desde el almacenamiento de objetos con `StreamingResponse`. El cliente nunca accede directamente al almacenamiento. Ver [Documentación técnica del backend](06-backend.md).
- Los archivos temporales viven en el disco del contenedor con un identificador `uuid4().hex`: adjuntos del chat (1 hora), documentos generados (24 horas) y vistas previas de slides (24 horas).

| Endpoint de subida | Límite | Tipos aceptados |
|---|---|---|
| `POST /api/uploads/pdf` | 10 MB | PDF, DOCX, PPTX, XLSX/XLSM, XML o imagen (JPG/PNG/WebP/HEIC) |
| `POST /api/invoices` y variantes de adjuntar o mover | 15 MB | Imagen, PDF o XML |
| `POST /api/library/documents` | 15 MB | El endpoint no rechaza tipos; normaliza la extensión |
| `POST /api/business/profile/logo` | 2 MB | PNG, JPEG, SVG, WEBP |
| `POST /api/business/profile/letterhead` | 5 MB | PDF o DOCX |
| `POST /api/stt/transcribe` | 5 MB | Audio (se recomienda WAV de 16 kHz mono) |
| `POST /api/tts` | 2000 caracteres de texto | No aplica |

### 2.8 CORS

`CORSMiddleware` se configura con `allow_origins` tomado de `APP_CORS_ORIGINS` (lista separada por comas, por defecto `http://localhost:5173`), además de `allow_credentials=True`, `allow_methods=["*"]` y `allow_headers=["*"]`. No hay otros middlewares ni limitación de tasa.

### 2.9 Enumeraciones

| Enumeración | Valores | Definición |
|---|---|---|
| `ExpenseCategory` | `llantas`, `combustible`, `sueldo`, `adelanto_sueldo`, `mantenimiento`, `repuestos`, `soat_seguro`, `peaje`, `otro` | [expense.py](../Backend/src/bovapp/models/expense.py) |
| `ExpenseScope` | `un_bus`, `varios_buses`, `todos_los_buses`, `extracurricular` | [expense.py](../Backend/src/bovapp/models/expense.py) |
| `DocumentScope` | `un_bus`, `varios_buses`, `todos_los_buses`, `general` | [document.py](../Backend/src/bovapp/models/document.py) |
| `InvoiceKind` | `gasto`, `ingreso`, `indeterminado` | [invoice.py](../Backend/src/bovapp/models/invoice.py) |
| `InvoiceFileKind` | `image`, `pdf`, `xml` | [invoice.py](../Backend/src/bovapp/models/invoice.py) |
| `NotificationKind` | `document_expiring_soon`, `document_expired` | [notification.py](../Backend/src/bovapp/models/notification.py) |
| `NotificationSeverity` | `info`, `warn`, `error` | [notification.py](../Backend/src/bovapp/models/notification.py) |
| `MessageRole` | `user`, `assistant`, `tool`, `system` | [conversation.py](../Backend/src/bovapp/models/conversation.py) |
| Regímenes tributarios | `NRUS`, `RER`, `MYPE`, `General`, `Otro` | [business_profile.py](../Backend/src/bovapp/models/business_profile.py) |
| Recursos compartibles | `slide_preview` | [shared_link.py](../Backend/src/bovapp/models/shared_link.py) |

---

## 3. Referencia de endpoints por router

Los esquemas se describen con sus campos reales. `?` indica un campo opcional y los rangos entre corchetes son restricciones de validación. Los esquemas comunes están en [Backend/src/bovapp/schemas/](../Backend/src/bovapp/schemas/). Algunos routers declaran sus esquemas en el propio módulo.

### 3.1 Salud

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| GET | `/health` | Pública | Ninguna | `{"status": "ok"}` | Ninguno | Prueba de vida del proceso |

### 3.2 Autenticación: `/api/auth`

Fuente: [auth.py](../Backend/src/bovapp/api/auth.py).

**Esquemas**

- `LoginRequest` y `MobileLoginRequest`: `email` (EmailStr), `password` [1..200 caracteres], `remember_me` (bool, defecto `false`).
- `RegisterRequest`: `email`, `password` [8..200], `display_name` [1..120], `is_superadmin` (bool, defecto `false`).
- `UserPublic`: `id` (UUID como cadena), `email?`, `display_name`, `is_superadmin`, `last_login_at?`. Nunca incluye el hash de la contraseña.
- `LoginResponse`: `user` (`UserPublic`), `csrf_token`.
- `MobileRefreshRequest`: `refresh_token` [mínimo 1].
- `MobileTokenResponse`: `access_token`, `refresh_token`, `access_expires_at`, `refresh_expires_at`, `user`.

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| POST | `/api/auth/login` | Pública | `LoginRequest` | 200 `LoginResponse` y tres `Set-Cookie` | 401 `"Credenciales inválidas"` | Inicio de sesión web. Actualiza `last_login_at`. El mismo mensaje cubre email inexistente, usuario sin contraseña y contraseña incorrecta |
| POST | `/api/auth/refresh` | Pública (cookie `bov_refresh`) | Cookie `bov_refresh` | 200 `LoginResponse` y cookies rotadas | 401 `"Refresh token faltante"`; 401 con el texto del token (`"Token expirado"`, `"Token inválido: ..."`, `"Token tipo inválido: ..."`); 401 `"User no existe"` | Renueva access, refresh y CSRF |
| POST | `/api/auth/logout` | Pública | Ninguna | 204 y borrado de las tres cookies | Ninguno | Cierre de sesión web. No invalida tokens en el servidor |
| GET | `/api/auth/me` | Sesión | Ninguna | 200 `UserPublic` | 401 | Usuario de la sesión actual |
| POST | `/api/auth/register` | Superadmin + CSRF | `RegisterRequest` | 201 `UserPublic` | 409 `"Ya existe un usuario con ese email"`; 409 `"Error creando user: ..."` | Crea un usuario y su `BusinessProfile` vacío |
| POST | `/api/auth/login-mobile` | Pública | `MobileLoginRequest` | 200 `MobileTokenResponse` sin cookies | 401 `"Credenciales inválidas"` | Inicio de sesión de la app Android |
| POST | `/api/auth/refresh-mobile` | Pública | `MobileRefreshRequest` | 200 `MobileTokenResponse` | 401 con el texto del token; 401 `"User no existe"` | Rotación de tokens móviles |

Las contraseñas se verifican con bcrypt (passlib, 12 rondas). Antes de aplicar el hash se truncan a 72 bytes UTF-8, que es el límite de bcrypt.

### 3.3 Buses: `/api/buses`

Fuente: [buses.py](../Backend/src/bovapp/api/buses.py), esquemas en [bus.py](../Backend/src/bovapp/schemas/bus.py).

**Esquemas**

- `BusCreate`: `placa` [1..20], `alias` [1..20], `modelo?`, `color?` (patrón `^#[0-9A-Fa-f]{6}$`), `sueldo_diario?` [>= 0], `monto_por_viaje?` [>= 0].
- `BusUpdate`: los mismos campos, todos opcionales.
- `BusRead`: campos de `BusCreate` más `id`.

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| GET | `/api/buses` | Sesión | Ninguna | `list[BusRead]` ordenada por `id` | Ninguno | Flota del usuario |
| POST | `/api/buses` | Sesión + CSRF | `BusCreate` | 201 `BusRead` | 409 `"Placa o alias ya existe"` | Crea un bus. Sin `color`, asigna uno de una paleta de ocho colores de forma rotativa |
| GET | `/api/buses/{bus_id}` | Sesión | Ninguna | `BusRead` | 404 `"Bus no encontrado"` | Detalle |
| PATCH | `/api/buses/{bus_id}` | Sesión + CSRF | `BusUpdate` | `BusRead` | 404; 409 `"Placa o alias ya existe"` | Edición parcial |
| DELETE | `/api/buses/{bus_id}` | Sesión + CSRF | Ninguna | 204 | 404 | Elimina el bus. Tarifas, registros diarios, ingresos extra, notas y tarifas mensuales, y las partes de gastos o documentos compartidos se borran en cascada; en gastos, documentos y facturas asociados directamente al bus, la referencia `bus_id` queda en `null` |

Si `sueldo_diario` o `monto_por_viaje` son `null`, la liquidación semanal usa los valores por defecto 90 y 15. Un valor 0 configurado se respeta (ver 3.11).

### 3.4 Tarifas: `/api/tarifas`

Fuente: [tarifas.py](../Backend/src/bovapp/api/tarifas.py), esquemas en [tarifa.py](../Backend/src/bovapp/schemas/tarifa.py).

**Esquemas**

- `TarifaCreate`: `bus_id`, `valor` [> 0, 10 dígitos, 2 decimales], `fecha_inicio`, `fecha_fin?` (`null` significa vigencia indefinida).
- `TarifaUpdate`: `valor?`, `fecha_inicio?`, `fecha_fin?`.
- `TarifaRead`: campos de `TarifaCreate` más `id`.
- `TarifaChangeRequest`: `bus_id`, `fecha_inicio`, `fecha_fin` (fecha o `null`), `nuevo_valor` [> 0], `preserve_day_overrides` (bool, defecto `true`).
- `TarifaChangeResponse`: `tarifa` (`TarifaRead`), `affected_records`, `modified_tarifas`, `deleted_tarifas`.

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| GET | `/api/tarifas` | Sesión | Query `bus_id?` | `list[TarifaRead]` por `bus_id` y `fecha_inicio` descendente | Ninguno | Lista de tarifas |
| POST | `/api/tarifas` | Sesión + CSRF | `TarifaCreate` | 201 `TarifaRead` | 404 `"Bus no encontrado"`; 422 `"fecha_fin no puede ser anterior a fecha_inicio"` | Crea una tarifa sin resolver solapamientos |
| GET | `/api/tarifas/{tarifa_id}` | Sesión | Ninguna | `TarifaRead` | 404 `"Tarifa no encontrada"` | Detalle |
| PATCH | `/api/tarifas/{tarifa_id}` | Sesión + CSRF | `TarifaUpdate` | `TarifaRead` | 404; 422 por fechas invertidas | Edición directa |
| DELETE | `/api/tarifas/{tarifa_id}` | Sesión + CSRF | Ninguna | 204 | 404 | Elimina la tarifa |
| POST | `/api/tarifas/change` | Sesión + CSRF | `TarifaChangeRequest` | `TarifaChangeResponse` | 404 `"Bus no encontrado"`; 422 por fechas invertidas | Aplica una tarifa nueva a un rango y resuelve los solapamientos |

`POST /api/tarifas/change` es la operación que usan los clientes para cambiar tarifas. En una sola transacción:

1. Recorta, divide o elimina las tarifas que solapan con el rango. Un rango abierto se representa internamente con la fecha 2100-12-31.
2. Conserva las tarifas de un solo día (`fecha_inicio == fecha_fin`) si `preserve_day_overrides` es verdadero, salvo cuando el cambio es exactamente ese mismo día.
3. Crea la tarifa nueva y reasigna `tarifa_aplicada_id` de los registros diarios del rango, excepto los de fechas preservadas.
4. Crea o actualiza la tarifa oficial (`MonthlyRate`) de los meses cubiertos por completo por el rango. Para rangos lejanos o abiertos, el cálculo se limita al mes que cae 12 meses después del actual.

El papel de la tarifa congelada en el registro diario se explica en [Modelo de datos](05-modelo-de-datos.md).

### 3.5 Registros diarios: `/api/records`

Fuente: [records.py](../Backend/src/bovapp/api/records.py), esquemas en [daily_record.py](../Backend/src/bovapp/schemas/daily_record.py).

**Esquemas**

- `DailyRecordCreate`: `bus_id`, `fecha`, `trabajado` (defecto `false`), `tarifa_aplicada_id?`, `notas?`, `created_by` (defecto `"manual"`, máximo 20).
- `DailyRecordUpdate`: `trabajado?`, `tarifa_aplicada_id?`, `notas?`. No permite cambiar el bus ni la fecha.
- `DailyRecordRead`: campos de creación más `id`.

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| GET | `/api/records` | Sesión | Query `bus_id?`, `desde?`, `hasta?` | `list[DailyRecordRead]` por fecha descendente | Ninguno | Lista de registros |
| POST | `/api/records` | Sesión + CSRF | `DailyRecordCreate` | 201 `DailyRecordRead` | 404 `"Bus no encontrado"`; 422 `"Tarifa inválida"` (tarifa ajena o de otro bus); 409 `"Ya existe un registro para ese bus y fecha"` | Marca un día |
| GET | `/api/records/{record_id}` | Sesión | Ninguna | `DailyRecordRead` | 404 `"Registro no encontrado"` | Detalle |
| PATCH | `/api/records/{record_id}` | Sesión + CSRF | `DailyRecordUpdate` | `DailyRecordRead` | 404 | Edita el estado, la tarifa aplicada o las notas |
| DELETE | `/api/records/{record_id}` | Sesión + CSRF | Ninguna | 204 | 404 | Elimina el registro |

### 3.6 Gastos: `/api/expenses`

Fuente: [expenses.py](../Backend/src/bovapp/api/expenses.py), esquemas en [expense.py](../Backend/src/bovapp/schemas/expense.py).

**Esquemas**

- `ExpenseCreate`: `bus_id?`, `fecha`, `descripcion` [mínimo 1], `monto` [> 0, 10 dígitos, 2 decimales], `categoria` (`ExpenseCategory`, defecto `otro`), `created_by` (defecto `"manual"`).
- `ExpenseUpdate`: `bus_id?`, `fecha?`, `descripcion?`, `monto?`, `categoria?`, `scope?` (`ExpenseScope`), `buses?` (lista de `{bus_id, monto_parte > 0}`).
- `ExpenseRead`: campos de creación más `id`, `scope`, `monto_total_compartido?` y `buses` (lista de `{bus_id, alias?, monto_parte}`).
- `ExpenseListItem`: `id`, `fecha`, `descripcion`, `monto` (monto total), `categoria`, `scope`, `created_by`, `bus_id?`, `bus_alias?`, `buses`, `invoice_id?`.

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| GET | `/api/expenses` | Sesión | Query `scope?`, `bus_ids?` (CSV), `categoria?`, `categorias?` (CSV, tiene prioridad sobre `categoria`), `desde?`, `hasta?`, `monto_min?` [>= 0], `monto_max?` [>= 0], `con_factura?` (bool), `q?` (búsqueda en la descripción) | `list[ExpenseListItem]` por fecha e `id` descendentes | 422 `"bus_ids debe ser CSV de enteros"`; 422 `"Categoría inválida: ..."` | Listado del módulo de gastos. `bus_ids` incluye los gastos de un bus y los compartidos con parte en alguno de esos buses |
| POST | `/api/expenses` | Sesión + CSRF | `ExpenseCreate` | 201 `ExpenseRead` | 404 `"Bus no encontrado"` | Crea un gasto simple: `scope=un_bus` si tiene bus y `extracurricular` si no |
| GET | `/api/expenses/{expense_id}` | Sesión | Ninguna | `ExpenseRead` con reparto | 404 `"Gasto no encontrado"` | Detalle |
| PATCH | `/api/expenses/{expense_id}` | Sesión + CSRF | `ExpenseUpdate` | `ExpenseRead` | 404 del gasto o del bus; 404 `"Bus id=N no encontrado"`; 422 `"Un gasto compartido necesita el reparto entre buses."`; 422 `"Bus id=N repetido en el reparto."`; 422 `"Cada parte del reparto debe ser mayor a 0."`; 422 `"El reparto (S/ X) no coincide con el monto del gasto (S/ Y)."`; 422 `"Un gasto de un bus necesita el bus."` | Edición, incluido el cambio de alcance y el reparto entre buses |
| DELETE | `/api/expenses/{expense_id}` | Sesión + CSRF | Ninguna | 204 | 404 | Elimina el gasto |

`POST` no crea gastos compartidos. Un gasto compartido se obtiene de tres formas: con `PATCH` indicando `scope` (`varios_buses` o `todos_los_buses`) y `buses`, con `POST /api/invoices/{id}/register-as-expense`, o mediante las herramientas de Sia. La suma de las partes debe coincidir exactamente con el monto.

### 3.7 Ingresos extra: `/api/extra-incomes`

Fuente: [extra_incomes.py](../Backend/src/bovapp/api/extra_incomes.py), esquemas en [extra_income.py](../Backend/src/bovapp/schemas/extra_income.py).

**Esquemas**

- `ExtraIncomeCreate`: `bus_id` (obligatorio), `fecha`, `descripcion` [mínimo 1], `monto` [> 0], `created_by` (defecto `"manual"`).
- `ExtraIncomeUpdate`: `bus_id?`, `fecha?`, `descripcion?`, `monto?` (no incluye `created_by`).
- `ExtraIncomeRead`: campos de creación más `id`.

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| GET | `/api/extra-incomes` | Sesión | Query `bus_id?`, `desde?`, `hasta?` | `list[ExtraIncomeRead]` por fecha e `id` descendentes | Ninguno | Lista |
| POST | `/api/extra-incomes` | Sesión + CSRF | `ExtraIncomeCreate` | 201 `ExtraIncomeRead` | 404 `"Bus no encontrado"` | Registra un ingreso extra |
| GET | `/api/extra-incomes/{extra_id}` | Sesión | Ninguna | `ExtraIncomeRead` | 404 `"Ingreso extra no encontrado"` | Detalle |
| PATCH | `/api/extra-incomes/{extra_id}` | Sesión + CSRF | `ExtraIncomeUpdate` | `ExtraIncomeRead` | 404; 400 `"El ingreso extra requiere un bus"` (con `bus_id: null`); 404 `"Bus no encontrado"` | Edición |
| DELETE | `/api/extra-incomes/{extra_id}` | Sesión + CSRF | Ninguna | 204 | 404 | Elimina el ingreso |

Cada ingreso extra cuenta como un viaje interno en la liquidación semanal del chofer (ver 3.11).

### 3.8 Calendario: `/api/calendar`

Fuente: [calendar.py](../Backend/src/bovapp/api/calendar.py), esquemas en [calendar.py](../Backend/src/bovapp/schemas/calendar.py).

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| GET | `/api/calendar` | Sesión | Query `bus_id` [> 0], `year` [2000..2100], `month` [1..12], todos obligatorios | `CalendarMonth` | 404 `"Bus no encontrado"` | Mes completo de un bus para la vista de calendario |

**`CalendarMonth`** contiene:

- `bus_id`, `bus_alias`, `year`, `month`.
- `days`: lista de `{fecha, trabajado (bool o null), tarifa_id, tarifa_valor, notas, record_id}`.
- `overflow_days`: días de los meses vecinos que completan las semanas de lunes a domingo. Cada uno trae `{fecha, trabajado, tarifa_valor, record_id, expenses_count, extras_count, has_fuel, has_salary}` y no suma en los totales.
- `expenses` (`list[ExpenseRead]`) y `expenses_by_category` (lista de `{categoria, total, count}`).
- `extra_incomes`, `monthly_note` y `monthly_rate`.
- `totals`: `{dias_trabajados, dias_no_trabajados, dias_sin_registro, ganancia_bruta_tarifa, extra_incomes_total, ganancia_bruta_total, perdida_potencial, total_gastos, ganancia_liquida}`.

La tarifa de cada día es la tarifa aplicada del registro (congelada). Si el registro no la tiene, se usa la tarifa vigente ese día. En la lista de gastos, los gastos compartidos aparecen con la parte que corresponde al bus en `monto` y el total original en `monto_total_compartido`.

### 3.9 Notas mensuales: `/api/monthly-notes`

Fuente: [monthly_notes.py](../Backend/src/bovapp/api/monthly_notes.py), esquemas en [monthly_note.py](../Backend/src/bovapp/schemas/monthly_note.py).

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| GET | `/api/monthly-notes` | Sesión | Query `bus_id` [> 0], `year` [2000..2100], `month` [1..12] | `MonthlyNoteRead` o `null` | Ninguno | Nota del mes |
| PUT | `/api/monthly-notes` | Sesión + CSRF | `MonthlyNoteUpsert` (`bus_id`, `year`, `month`, `contenido`) | `MonthlyNoteRead` | 404 `"Bus no encontrado"` | Crea o reemplaza la nota de (usuario, bus, año, mes) |

`MonthlyNoteRead`: `id`, `bus_id`, `year`, `month`, `contenido`.

### 3.10 Tarifa oficial del mes: `/api/monthly-rates`

Fuente: [monthly_rates.py](../Backend/src/bovapp/api/monthly_rates.py), esquemas en [monthly_rate.py](../Backend/src/bovapp/schemas/monthly_rate.py).

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| GET | `/api/monthly-rates` | Sesión | Query `bus_id` [> 0], `year`, `month` | `MonthlyRateRead` o `null` | Ninguno | Tarifa fijada del mes. Con `null`, el cliente usa la tarifa vigente al fin de mes |
| PUT | `/api/monthly-rates` | Sesión + CSRF | `MonthlyRateUpsert` (`bus_id`, `year` [2000..2100], `month` [1..12], `valor` [> 0]) | `MonthlyRateRead` | 404 `"Bus no encontrado"` | Fija o actualiza la tarifa del mes |
| DELETE | `/api/monthly-rates` | Sesión + CSRF | Query `bus_id`, `year`, `month` | 204, también si no existía | Ninguno | Vuelve al valor de respaldo |

`MonthlyRateRead`: `id`, `bus_id`, `year`, `month`, `valor`.

### 3.11 Sueldo del chofer: `/api/payroll`

Fuente: [payroll.py](../Backend/src/bovapp/api/payroll.py), esquemas en [payroll.py](../Backend/src/bovapp/schemas/payroll.py), cálculo en [services/payroll.py](../Backend/src/bovapp/services/payroll.py).

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| GET | `/api/payroll/week` | Sesión | Query `bus_id` [> 0], `fecha` (cualquier día de la semana a liquidar) | `PayrollWeek` | 404 `"Bus no encontrado"` | Liquidación semanal de lunes a sábado |

`PayrollWeek` contiene:

- Datos del bus y la semana: `bus_id`, `bus_alias`, `semana_inicio` (lunes), `semana_fin` (sábado).
- Parámetros del cálculo: `sueldo_diario`, `monto_por_viaje` y `usa_default`.
- Resultado: `dias_trabajados`, `viajes_internos`, `monto_dias`, `monto_viajes`, `bruto`, `adelantos` (lista de `{id, fecha, descripcion, monto}`), `total_adelantos` y `a_pagar`.

La fórmula es `a_pagar = dias_trabajados * sueldo_diario + viajes_internos * monto_por_viaje - total_adelantos`. Los adelantos son los gastos de categoría `adelanto_sueldo`.

### 3.12 Tablero: `/api/dashboard`

Fuente: [dashboard.py](../Backend/src/bovapp/api/dashboard.py), esquemas en [dashboard.py](../Backend/src/bovapp/schemas/dashboard.py). Todos los endpoints son `GET` con acceso **Sesión**. En los que aceptan `bus_ids` (CSV, los cinco primeros de la tabla), el parámetro es opcional: si se omite, se incluyen todos los buses. Si no es una lista de enteros, se responde 422 `"bus_ids debe ser CSV de enteros"`. Los tres endpoints de análisis con IA no filtran por bus.

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| GET | `/api/dashboard` | Sesión | `desde` y `hasta` (obligatorios), `bus_ids?` | `DashboardSummary` | 422 `"hasta debe ser >= desde"` | Resumen del período por bus, totales, gastos por categoría y ranking |
| GET | `/api/dashboard/trend` | Sesión | `months` [1..60, defecto 12], `bus_ids?` | `DashboardTrend` | 422 CSV | Serie mensual de los últimos N meses, incluido el actual |
| GET | `/api/dashboard/projection` | Sesión | `months_ahead` [1..24, defecto 3], `lookback` [1..24, defecto 6], `bus_ids?` | `DashboardProjection` | 422 CSV | Proyección con el promedio simple de los `lookback` meses completos anteriores. Divide por `lookback`, no por los meses con datos |
| GET | `/api/dashboard/caja-chica` | Sesión | `months_to_cover` [1..24, defecto 3], `lookback` [1..24, defecto 6], `bus_ids?` | `DashboardCajaChica` | 422 CSV | Reserva sugerida: promedio mensual de gastos multiplicado por los meses a cubrir |
| GET | `/api/dashboard/year-over-year` | Sesión | `year?` [2000..2100, defecto el año actual en Lima], `bus_ids?` | `DashboardYearOverYear` | 422 CSV | Comparación mes a mes con el año anterior |
| GET | `/api/dashboard/insights/monthly` | Sesión | `year` [2000..2100] y `month` [1..12] (obligatorios), `force` (defecto `false`) | `DashboardInsight` | Ninguno | Análisis del mes generado por IA |
| GET | `/api/dashboard/insights/recommendations` | Sesión | `desde` y `hasta` (obligatorios), `force` | `DashboardInsight` | 422 `"hasta debe ser >= desde"` | Entre 3 y 5 recomendaciones para el período |
| GET | `/api/dashboard/insights/forecast` | Sesión | `months_lookback` [3..24, defecto 12], `force` | `DashboardInsight` | Ninguno | Tendencia, estacionalidad y predicción cualitativa |

**Esquemas principales**

- `DashboardSummary`: `desde`, `hasta`, `buses`, `totals`, `expenses_by_category` y `ranking`.
  - Cada elemento de `buses` trae `{bus_id, alias, placa, dias_trabajados, dias_no_trabajados, dias_sin_registro, ganancia_bruta, total_gastos, ganancia_liquida}`.
  - `totals`: `{ganancia_bruta, gastos_por_bus, gastos_generales, total_gastos, ganancia_liquida, dias_trabajados, dias_no_trabajados, dias_sin_registro}`.
  - `ranking`: `{most_worked_bus_id, least_worked_bus_id, most_profitable_bus_id, least_profitable_bus_id}`.
- `DashboardTrend`: `points`, lista de `{year, month, ganancia_bruta, total_gastos, ganancia_liquida, dias_trabajados}`.
- `DashboardProjection`: `lookback_months`, `months_ahead`, `avg_ganancia_bruta`, `avg_total_gastos`, `avg_ganancia_liquida` y `points`, lista de `{year, month, ganancia_bruta_estimada, total_gastos_estimado, ganancia_liquida_estimada}`.
- `DashboardCajaChica`: `lookback_months`, `months_to_cover`, `avg_monthly_expenses`, `avg_monthly_expenses_por_bus`, `avg_monthly_expenses_generales`, `recommended_reserve` y `breakdown`, lista de `{bus_id, alias, avg_monthly_expenses}`.
- `DashboardYearOverYear`: `current_year`, `previous_year` y `points`. Cada punto trae `month`, `current_ganancia_bruta`, `current_total_gastos`, `current_ganancia_liquida`, `current_dias_trabajados` y los mismos campos con prefijo `previous_`.
- `DashboardInsight`: `kind` (`monthly_analysis`, `recommendations` o `forecast`), `period_desde?`, `period_hasta?`, `markdown`, `snapshot` (objeto), `generated_at?` y `cached` (bool).

Los análisis con IA se guardan en caché en base de datos por usuario, tipo y parámetros. `force=true` los regenera y reemplaza la entrada guardada. Un `markdown` vacío indica un error del modelo de lenguaje que el cliente trata como un fallo leve; ese resultado vacío no se guarda en caché y, si se pidió con `force=true`, además se elimina la entrada anterior. El detalle está en [Asistente Sia: chat, voz e inteligencia artificial](08-asistente-sia.md).

### 3.13 Informes en Excel: `/api/reports`

Fuente: [reports.py](../Backend/src/bovapp/api/reports.py).

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| GET | `/api/reports/download` | Sesión | Query `bus_id` [> 0], `year` [2000..2100, defecto el año actual en Lima] | Binario `application/vnd.ms-excel.sheet.macroEnabled.12` (`.xlsm`) como adjunto | 404 `"Bus N no encontrado"`; 404 con el mensaje del generador | Informe anual de un bus |
| GET | `/api/reports/download-zip` | Sesión | Query `bus_ids` (CSV, obligatorio), `year` | `application/zip` con el nombre `"{year} REPORTES ({n} buses).zip"` | 422 `"bus_ids debe ser CSV de enteros"`; 422 `"Pasa al menos un bus"`; 404 si algún bus es ajeno | Un `.xlsm` por bus dentro de un ZIP. Valida la propiedad de todos los buses antes de generar |

### 3.14 Conversaciones: `/api/conversations`

Fuente: [conversations.py](../Backend/src/bovapp/api/conversations.py), esquemas en [conversation.py](../Backend/src/bovapp/schemas/conversation.py).

**Esquemas**

- `ConversationRead`: `id`, `title?`, `last_message_at?`, `created_at`, `updated_at`.
- `ConversationDetail`: `ConversationRead` más `messages`, lista de `MessageRead`.
- `MessageRead`: `id`, `conversation_id`, `role` (`MessageRole`), `content?`, `tool_calls?` (lista de objetos), `tool_call_id?`, `name?`, `model?`, `tokens_prompt?`, `tokens_completion?`, `created_at`.
- `ConversationCreate`: `title?`.

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| GET | `/api/conversations` | Sesión | Ninguna | `list[ConversationRead]` por `last_message_at` descendente (nulos al final) y `id` descendente | Ninguno | Historial |
| POST | `/api/conversations` | Sesión + CSRF | `ConversationCreate` | 201 `ConversationRead` | Ninguno | Crea una conversación vacía. El WebSocket también la crea si recibe `conversation_id: null` |
| GET | `/api/conversations/{conversation_id}` | Sesión | Ninguna | `ConversationDetail` | 404 `"Conversación no encontrada"` | Conversación con sus mensajes y las llamadas a herramientas registradas |
| DELETE | `/api/conversations/{conversation_id}` | Sesión + CSRF | Ninguna | 204 | 404 | Elimina la conversación y sus mensajes |

Las vistas previas de presentaciones y los documentos de negocio se reconstruyen a partir de `Message.tool_calls`. Al borrar una conversación ya no se pueden reconstruir: cuando expira la copia en la caché de disco (24 horas), los enlaces públicos que dependen de ella responden 404 (ver 3.21 y 3.22).

### 3.15 Chat: `/api/chat`

Fuente: [chat_ws.py](../Backend/src/bovapp/api/chat_ws.py).

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| WS | `/api/chat/ws` | Token WS | Mensajes JSON `user_message` | Frames JSON y binarios (MP3) | Cierre 1008 sin autenticación; frames `error` | Conversación con Sia. Protocolo completo en la sección 4 |
| GET | `/api/chat/_ping` | Pública | Ninguna | `{"status": "chat ws router up"}` | Ninguno | Prueba de vida del router |

### 3.16 Texto a voz: `/api/tts`

Fuente: [tts.py](../Backend/src/bovapp/api/tts.py), servicio en [services/tts.py](../Backend/src/bovapp/services/tts.py).

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| POST | `/api/tts` | Sesión + CSRF | `TtsRequest`: `text` [1..2000], `voice_id?`, `model?` | Bytes `audio/mpeg`, `Cache-Control: private, max-age=60` | 503 con el mensaje de `TtsError` | Sintetiza voz con ElevenLabs a partir de un texto arbitrario |

La app Android lo usa en el flujo de facturas para leer en voz alta la nota del OCR. El cliente web conserva la llamada en la función `speak` de [useTts.ts](../Frontend/src/lib/useTts.ts), marcada como obsoleta y sin usos: en la web el audio llega por el WebSocket del chat (sección 4). Si no se envían `voice_id` ni `model`, se usan `ELEVENLABS_VOICE_ID` y `ELEVENLABS_MODEL` de la configuración. El formato de salida por defecto es `mp3_44100_128`.

### 3.17 Voz a texto: `/api/stt`

Fuente: [stt_ws.py](../Backend/src/bovapp/api/stt_ws.py), servicio en [services/stt.py](../Backend/src/bovapp/services/stt.py).

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| WS | `/api/stt/ws` | Token WS | Query `lang` (defecto `"es"`), `sample_rate` (defecto `16000`); frames de audio PCM | Frames JSON | Cierre 1008 sin autenticación; 1011 ante errores | Proxy de transcripción en tiempo real hacia ElevenLabs. Protocolo en la sección 5 |
| GET | `/api/stt/_ping` | Pública | Ninguna | `{"status": "stt ws router up"}` | Ninguno | Prueba de vida del router |
| POST | `/api/stt/transcribe` | Sesión (sin CSRF) | Multipart `file` (audio); query `language_code` [2..5 caracteres, defecto `"es"`] | `TranscribeResponse`: `text`, `language_code` | 422 `"Archivo de audio vacío"`; 413 `"Audio demasiado grande (máx 5 MB)"`; 502 con el mensaje de `SttError` | Transcripción por lotes del audio completo |

La transcripción por lotes llama a `POST https://api.elevenlabs.io/v1/speech-to-text` con el modelo `scribe_v2` (`DEFAULT_BATCH_MODEL`) y un tiempo límite de 30 segundos. Si el cliente no informa el tipo de contenido, se asume `audio/wav`.

### 3.18 Confirmación por voz: `/api/voice`

Fuente: [voice.py](../Backend/src/bovapp/api/voice.py).

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| POST | `/api/voice/confirm` | Sesión (sin CSRF) | `ConfirmRequest`: `tool_name` [1..64], `args` (objeto, defecto `{}`) | `ConfirmResponse`: `ok` (bool), `result` (objeto) | 400 `"Tool 'X' no soportada en /api/voice/confirm. Solo: [...]"`; 422 con el texto de `result["error"]` | Ejecuta de verdad la herramienta cuya vista previa confirmó el usuario, sin pasar por el modelo de lenguaje |

Solo se aceptan las herramientas de `_DRY_RUN_AWARE_TOOLS` en [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py): `register_expense`, `register_extra_income`, `mark_day` y `change_tarifa`. `execute_tool` captura las excepciones y las devuelve como `{"error": "Error ejecutando '<nombre>': ..."}`. Por eso, en la práctica, los fallos llegan al cliente como 422.

```mermaid
sequenceDiagram
    participant A as App Android
    participant S as STT por lotes
    participant W as WebSocket de chat
    participant V as Confirmación por voz
    A->>S: POST /api/stt/transcribe con el audio
    S-->>A: Texto transcrito
    A->>W: user_message con quick_mode true
    W-->>A: tool_call con la vista previa en dry_run
    W-->>A: assistant_message
    Note over A: El usuario revisa la tarjeta y pulsa Listo
    A->>V: POST /api/voice/confirm con tool_name y args
    V-->>A: ok y result
```

### 3.19 Adjuntos temporales: `/api/uploads`

Fuente: [uploads.py](../Backend/src/bovapp/api/uploads.py), servicio en [pdf_uploads.py](../Backend/src/bovapp/services/pdf_uploads.py).

`UploadInfoResponse`: `file_id`, `original_name`, `size_bytes`, `pages`, `created_at` (epoch), `expires_at` (epoch), `file_type` (defecto `"pdf"`).

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| POST | `/api/uploads/pdf` | Sesión + CSRF | Multipart `file` | 201 `UploadInfoResponse` | 415 `"Tipo de archivo no soportado: ... Se aceptan: PDF, DOCX, PPTX, XLSX/XLSM, XML o imagen (JPG/PNG/WebP/HEIC)."`; 413 `"Archivo demasiado grande (máximo 10 MB)"`; 422 con el mensaje de `UploadError` | Sube un adjunto y extrae su texto. La ruta conserva `/pdf` por razones históricas, pero acepta varios formatos |
| GET | `/api/uploads/{file_id}` | Sesión | Ninguna | `UploadInfoResponse` | 404 `"Archivo no encontrado o expirado (TTL 1h)"` | Metadatos |
| GET | `/api/uploads/{file_id}/text` | Sesión | Query `page?` (desde 1) | Sin `page`: `{file_id, pages, full_text, pages_text}`. Con `page`: `{file_id, page, text}` | 404; 400 `"Página fuera de rango (1..N)"` | Texto extraído |
| GET | `/api/uploads/{file_id}/file` | Sesión | Ninguna | Bytes en línea con el MIME del tipo detectado, `Cache-Control: private, max-age=300` | 404 | Vista previa o descarga |
| DELETE | `/api/uploads/{file_id}` | Sesión + CSRF | Ninguna | 204, también si no existía | Ninguno | Borra el adjunto antes de que expire |

El `file_id` se envía después en `attachments` del WebSocket de chat. Sia lee el contenido con la herramienta `analyze_uploaded_pdf`. Los archivos se guardan en `/tmp/bovapp_uploads` con un tiempo de vida de 1 hora.

### 3.20 Documentos generados: `/api/documents`

Fuente: [documents.py](../Backend/src/bovapp/api/documents.py).

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| POST | `/api/documents/generate` | Sesión + CSRF | `GenerateDocumentRequest`: `slides` (1..50 de `{template, data}`), `format` (`"pdf"` o `"pptx"`, defecto `"pdf"`), `pptx_mode` (`"editable"` o `"visual"`, defecto `"editable"`), `base_name?` | Bytes PDF o PPTX como adjunto, `Cache-Control: private, no-cache` | 422 con el mensaje de `DocumentRenderError`; 500 `"Falla interna: ..."` | Genera slides directamente, sin caché |
| GET | `/api/documents/manifest` | Sesión | Ninguna | Contenido de `templates/slides/manifest.json` | Ninguno | Catálogo de plantillas de slides |
| GET | `/api/documents/{download_id}/download` | Sesión | Ninguna | Bytes `pdf`, `docx` o `pptx` como adjunto, `Cache-Control: private, max-age=300` | 404 `"Documento no encontrado. Si lo viste en un chat más viejo, puede que el mensaje fue borrado o el formato cambió."` | Descarga un documento generado por Sia |

La descarga busca primero en la caché temporal (`/tmp/bovapp_generated`, 24 horas). Si el documento expiró, revisa los últimos 500 mensajes del asistente del usuario en busca de una llamada a `generate_business_document` o a `generar_preliminar_factura` que haya producido ese `download_id`. Si la encuentra, regenera el documento de negocio con el perfil de negocio actual o vuelve a dibujar la preliminar desde su historial (`preliminar_id` del resultado, ver 3.28), y lo sirve. El resultado se guarda en la caché, pero `save_generated` le asigna un `download_id` nuevo que no se devuelve al cliente, así que cada petición posterior con el identificador original vuelve a regenerarlo. Solo los documentos de negocio y las preliminares se reconstruyen por esta vía; los `download_id` producidos por `POST /api/slide-previews/{id}/export` no quedan registrados en ningún mensaje y dejan de funcionar al expirar la caché. En `pptx_mode`, `editable` produce texto editable mediante LibreOffice y `visual` inserta una imagen por slide.

### 3.21 Presentaciones de Sia: `/api/slide-previews`

Fuente: [slide_previews.py](../Backend/src/bovapp/api/slide_previews.py).

**Esquemas**

- `SlidePreviewOut`: `preview_id`, `slides_count`, `base_name`, `expires_at` (epoch), `slides` (lista de `{index, template}`, sin HTML).
- `ExportPreviewRequest`: `format` (`"pdf"` o `"pptx"`, defecto `"pdf"`), `pptx_mode` (`"editable"` o `"visual"`, defecto `"editable"`).
- `ExportPreviewResponse`: `download_id`, `format`, `filename`, `size_bytes`.

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| GET | `/api/slide-previews/{preview_id}` | Sesión | Ninguna | `SlidePreviewOut` | 404 `"Preview no encontrado. Pídele a Sia que regenere el reporte."` | Metadatos del carrusel |
| GET | `/api/slide-previews/{preview_id}/slides/{index}` | Sesión | Ninguna | `text/html` del slide, `Cache-Control: private, max-age=60`, `X-Frame-Options: SAMEORIGIN` | 404 del preview; 404 `"Slide #N no existe en este preview"` | HTML que el cliente inserta en un `iframe` |
| GET | `/api/slide-previews/{preview_id}/download/{format}` | Sesión | `format` en la ruta: `pdf` o `pptx` | Adjunto PDF o PPTX (PPTX siempre en modo `editable`), `Cache-Control: private, max-age=60` | 404; 422 `"No se pudo generar: ..."`; 500 `"Falla interna: ..."` | Descarga directa. Regenera en cada llamada. Es la ruta que usa la web |
| POST | `/api/slide-previews/{preview_id}/export` | Sesión + CSRF | `ExportPreviewRequest` | `ExportPreviewResponse` | 404; 422; 500 | Genera el archivo, lo guarda en la caché de documentos generados y devuelve un `download_id` para `/api/documents/{download_id}/download` |

Las vistas previas se sirven desde una caché en disco (`/tmp/bovapp_slide_previews`, 24 horas). Si la caché expiró, se reconstruyen desde la llamada a `generate_slide_preview` registrada en `Message.tool_calls`, con el logo actual del negocio. La búsqueda recorre los últimos 500 mensajes del asistente del usuario que tienen llamadas a herramientas, así que una vista previa sigue disponible mientras exista su mensaje original dentro de esa ventana.

### 3.22 Enlaces públicos: `/api/share`

Fuente: [share.py](../Backend/src/bovapp/api/share.py).

**Esquemas**

- `CreateShareRequest`: `resource_type` (literal `"slide_preview"`), `resource_ref` (el `preview_id`).
- `ShareOut`: `token`, `resource_type`, `resource_ref`, `share_path` (`"/api/share/{token}"`), `created_at`, `revoked` (bool).

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| POST | `/api/share` | Sesión + CSRF | `CreateShareRequest` | 200 `ShareOut` | 422 de validación de Pydantic si `resource_type` no es `"slide_preview"`; 404 `"No encontré esa presentación (o no es tuya)."` | Crea un enlace, o reutiliza el enlace activo si ya existe uno para ese recurso |
| POST | `/api/share/{token}/revoke` | Sesión + CSRF | Ninguna | `ShareOut` con `revoked=true` | 404 `"Link no encontrado"` | Revoca el enlace. Solo lo puede hacer el dueño |
| GET | `/api/share/{token}` | Pública | Ninguna | Página HTML del visor | 404 `"Este link no está disponible."` (token inexistente o revocado, o dueño eliminado); 404 `"Esta presentación ya no está disponible."` | Visor público de solo lectura |
| GET | `/api/share/{token}/slides/{index}` | Pública | Ninguna | HTML del slide con un script de medición de altura | 404 `"Este link no está disponible."`; 404 `"No disponible."`; 404 `"Slide no existe."` | Contenido de cada `iframe` del visor |

Características de los endpoints públicos:

- El token se genera con `secrets.token_urlsafe(32)` y no existe un endpoint para listar enlaces.
- Los endpoints públicos no leen la sesión del visitante. Siempre muestran la presentación del dueño del enlace.
- Responden con `Cache-Control: no-store`, `X-Robots-Tag: noindex, nofollow`, `Referrer-Policy: no-referrer`, `X-Content-Type-Options: nosniff` y una cabecera `Content-Security-Policy` con `default-src 'none'`. La del visor solo admite scripts con un nonce generado en cada petición. La de cada slide admite scripts y estilos en línea y Google Fonts, pero no conexiones a otros orígenes.
- Cada slide se carga en un `iframe sandbox="allow-scripts"` sin `allow-same-origin`.
- Cada carga de la página del visor (`GET /api/share/{token}`) incrementa `view_count` y actualiza `last_viewed_at`. Las peticiones de los slides no cuentan.
- Los errores 404 se devuelven como JSON (`{"detail": ...}`), porque los genera `HTTPException`, aunque la respuesta normal sea HTML.

El cliente web arma la URL pública como `${window.location.origin}${share_path}`.

### 3.23 Avisos: `/api/notifications`

Fuente: [notifications.py](../Backend/src/bovapp/api/notifications.py), esquemas en [notification.py](../Backend/src/bovapp/schemas/notification.py).

**Esquemas**

- `NotificationRead`: `id`, `kind`, `severity`, `title`, `body?`, `related_document_id?`, `related_document_name?` (lo completa el endpoint), `seen_at?`, `dismissed_at?`, `triggered_at`, `created_at`, `updated_at`.
- `NotificationCounts`: `total` y `unread`, contando solo los avisos no descartados.

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| GET | `/api/notifications` | Sesión | Query `unread_only` (defecto `false`), `include_dismissed` (defecto `false`), `kind?`, `limit` [1..500, defecto 100] | `list[NotificationRead]` por severidad (`error`, `warn`, `info`) y luego `triggered_at` descendente | Ninguno | Lista. Por defecto excluye los descartados |
| GET | `/api/notifications/counts` | Sesión | Ninguna | `NotificationCounts` | Ninguno | Contador para la insignia de la interfaz |
| POST | `/api/notifications/{notification_id}/seen` | Sesión + CSRF | Ninguna | `NotificationRead` | 404 `"Notificación no encontrada"` | Marca el aviso como visto (`seen_at`) |
| POST | `/api/notifications/mark-all-seen` | Sesión + CSRF | Ninguna | 204 | Ninguno | Marca como vistos todos los avisos activos no leídos |
| DELETE | `/api/notifications/{notification_id}` | Sesión + CSRF | Ninguna | 204 | 404 | Descarta el aviso (`dismissed_at`). No lo borra de la base de datos |
| POST | `/api/notifications/reconcile` | Sesión + CSRF | Ninguna | `{"ok": true, "created": n, "updated": n, "deleted": n}` | Ninguno | Ejecuta en el momento la reconciliación de avisos del usuario |

Los avisos se generan para documentos que vencen dentro de 45 días (`EXPIRING_SOON_WINDOW_DAYS`) o que ya vencieron. El proceso periódico está descrito en [Documentación técnica del backend](06-backend.md).

### 3.24 Biblioteca de documentos: `/api/library`

Fuente: [library.py](../Backend/src/bovapp/api/library.py), esquemas en [document.py](../Backend/src/bovapp/schemas/document.py).

**Esquemas**

- `FolderCreate`: `name` [1..120], `parent_folder_id?`.
- `FolderUpdate`: `name?` [1..120], `parent_folder_id?`. Un `null` explícito mueve la carpeta a la raíz.
- `FolderRead`: `id`, `name`, `parent_folder_id?`, `created_at`, `updated_at`.
- `DocumentUpdate`: `name?` [1..200], `description?`, `fecha_vencimiento?`, `folder_id?`, `scope?` (`DocumentScope`), `bus_id?`, `bus_ids?` (lista de enteros).
- `DocumentRead`: `id`, `name`, `description?`, `fecha_subida`, `fecha_vencimiento?`, `folder_id?`, `file_mime`, `file_extension`, `file_size_bytes`, `original_filename`, `scope`, `bus_id?`, `buses` (lista de `{bus_id, alias?}`), `created_at`, `updated_at`.
- `InvoiceToDocumentRequest`: `name?` [1..200], `folder_id?`, `linked?` (`"keep"` o `"delete"`), `force` (defecto `false`).
- `DocumentMoveResult`: `document` (`DocumentRead`), `source_invoice_id`.
- `LocateResult`: `kind?` (`"factura"` o `"documento"`), `id?`, `name?`, `guardada?`.

**Carpetas**

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| GET | `/api/library/folders` | Sesión | Query `parent_folder_id?` (si se omite, devuelve todas) | `list[FolderRead]` por nombre | Ninguno | Lista de carpetas. El cliente arma el árbol |
| POST | `/api/library/folders` | Sesión + CSRF | `FolderCreate` | 201 `FolderRead` | 404 `"Carpeta padre no encontrada"` | Crea una carpeta. Si el nombre ya existe, lo renombra automáticamente como "X (1)", "X (2)", etc. |
| PATCH | `/api/library/folders/{folder_id}` | Sesión + CSRF | `FolderUpdate` | `FolderRead` | 404 `"Carpeta no encontrada"`; 404 `"Carpeta padre no encontrada"`; 422 `"Una carpeta no puede ser su propio padre."`; 422 `"No puedes mover una carpeta dentro de su propio subárbol."`; 409 `"No se pudo guardar el cambio en la carpeta."` | Renombra o mueve la carpeta, con control de ciclos y renombrado automático |
| GET | `/api/library/folders/{folder_id}/summary` | Sesión | Ninguna | `{folder_id, name, direct_subfolders, direct_documents, total_subfolders, total_documents}` | 404 | Conteos para confirmar un borrado |
| DELETE | `/api/library/folders/{folder_id}` | Sesión + CSRF | Query `cascade` (defecto `false`) | 204 | 404; 409 ``"La carpeta no está vacía. Usa `cascade=true` para borrar el contenido."`` | Elimina la carpeta. Con `cascade=true` borra el subárbol, los documentos, sus archivos y sus vistas previas |

**Documentos**

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| GET | `/api/library/documents` | Sesión | Query `folder_id?`, `in_root?`, `q?` (nombre y descripción), `extension?`, `bus_ids?` (CSV), `scope?`, `vence_antes?`, `vence_despues?`, `vencidos?` | `list[DocumentRead]` por `fecha_subida` descendente | 422 `"Debe ser CSV de enteros (ej. '1,2,3')"` | Listado con filtros combinables. `bus_ids` incluye los documentos del bus, los asociados y los de alcance `todos_los_buses` |
| GET | `/api/library/documents/{document_id}` | Sesión | Ninguna | `DocumentRead` | 404 `"Documento no encontrado"` | Detalle |
| GET | `/api/library/documents/{document_id}/file` | Sesión | Ninguna | Archivo en línea con su MIME, `Cache-Control: private, max-age=300` | 404; 404 `"Archivo no encontrado"` | Ver o descargar el original |
| GET | `/api/library/documents/{document_id}/text` | Sesión | Ninguna | `{text, extension}` | 404 | Texto extraído al subir el archivo |
| GET | `/api/library/documents/{document_id}/preview.pdf` | Sesión | Ninguna | `application/pdf` en línea, `Cache-Control: private, max-age=600` | 404; 415 `"No generamos preview para .ext"`; 502 `"No se pudo generar el preview (archivo corrupto o no compatible)"`; 502 `"Preview no disponible"` | Vista previa PDF de documentos de Office, generada con LibreOffice |
| POST | `/api/library/documents` | Sesión + CSRF | Multipart: `file` y `name` [1..200] (obligatorios), `description?`, `folder_id?`, `fecha_vencimiento?`, `scope` (defecto `general`), `bus_id?`, `bus_ids?` (CSV). Query `on_conflict?` (`auto_rename` o `replace`) | 201 `DocumentRead` | 404 de carpeta o bus; 422 `"Archivo vacío"`; 413 `"Archivo demasiado grande (máximo 15 MB)"`; 422 `"scope=un_bus requiere bus_id"`; 422 `"scope=varios_buses requiere bus_ids (al menos uno)"`; 409 `name_conflict` | Sube un documento |
| PATCH | `/api/library/documents/{document_id}` | Sesión + CSRF | `DocumentUpdate` | `DocumentRead` | 404 de documento, carpeta o bus; 422 por alcance incompleto | Edita los metadatos sin reemplazar el archivo |
| DELETE | `/api/library/documents/{document_id}` | Sesión + CSRF | Ninguna | 204 | 404 | Elimina el documento, su archivo y su vista previa |
| POST | `/api/library/documents/from-invoice/{invoice_id}` | Sesión + CSRF | `InvoiceToDocumentRequest` opcional (acepta `{}` o cuerpo vacío) | 201 `DocumentMoveResult` | 404 `"Factura no encontrada"`; 409 `linked_movement`; 404 `"Carpeta no encontrada"`; 404 `"El archivo original ya no está disponible."`; 422 `"Archivo vacío"`; 409 `duplicate`; 502 `"No se pudo mover la factura. Inténtalo de nuevo."` | Convierte una factura en documento |
| GET | `/api/library/locate` | Sesión | Query `sha256` (patrón `^[0-9a-f]{64}$`) | `LocateResult`, con todos los campos `null` si no existe | 422 por patrón | Indica dónde está hoy un archivo: primero busca en facturas y luego en documentos |

**Conflictos estructurados (409).** Estos tres casos devuelven `detail` como objeto:

| `error` | Endpoint | Campos adicionales | Resolución por parte del cliente |
|---|---|---|---|
| `name_conflict` | `POST /api/library/documents` sin `on_conflict` | `message`, `existing_id`, `existing_name`, `existing_original_filename`, `existing_fecha_subida`, `suggested_name` | Reintentar con `on_conflict=auto_rename` o `on_conflict=replace`. `replace` conserva el mismo `id` |
| `linked_movement` | `POST /api/library/documents/from-invoice/{id}` cuando la factura está vinculada y falta `linked` | `message`, `movement_kind` (`gasto` o `ingreso`), `expense_id`, `extra_income_id`, `fecha`, `monto` | Reintentar con `linked: "keep"` (conserva el movimiento sin comprobante) o `linked: "delete"` (borra el movimiento) |
| `duplicate` | `POST /api/library/documents/from-invoice/{id}` cuando ya existe un documento con el mismo SHA-256 | `message`, `existing_document_id`, `existing_name` | Reintentar con `force: true` |

**Comportamientos relevantes**

- **Alcance de un documento subido.** `un_bus` guarda el bus en `Document.bus_id`. `varios_buses` crea asociaciones con los buses indicados. `todos_los_buses` asocia todos los buses que el usuario tiene en ese momento. `general` no asocia buses.
- **Tareas posteriores a la subida.** Después de confirmar la subida se programan en segundo plano la vista previa PDF (solo para las extensiones de oficina convertibles, `PDF_CONVERTIBLE_EXTS`) y, si el documento no tiene fecha de vencimiento y tiene texto o es PDF, la detección automática del vencimiento.
- **Conversión de factura en documento.** El endpoint `from-invoice` hace lo siguiente:
  - Bloquea la factura con `SELECT ... FOR UPDATE` para que un reintento concurrente termine en 404.
  - Si la factura provenía de un documento, restaura la carpeta, el vencimiento, el nombre y los buses compartidos que tenía.
  - Crea el documento y elimina la factura en la misma transacción. El archivo anterior se borra después de confirmar.

### 3.25 Facturas: `/api/invoices`

Fuente: [invoices.py](../Backend/src/bovapp/api/invoices.py), esquemas en [invoice.py](../Backend/src/bovapp/schemas/invoice.py).

**Esquemas**

- `InvoiceRead`: `id`, `file_kind`, `file_mime`, `file_size_bytes`, `original_filename`, `kind`, `emisor_razon_social?`, `emisor_ruc?`, `serie?`, `numero?`, `fecha_factura?`, `fecha_subida`, `monto_total?`, `moneda`, `descripcion?`, `confidence_score?`, `bus_id?`, `expense_id?`, `extra_income_id?`, `notes?`, `guardada`, `created_at`, `updated_at`, `linked_movement_fecha?`. No expone la ruta interna del archivo.
- `InvoiceUploadResult`: `invoice?`, `extracted` (resultado del OCR), `needs_date`, `needs_bus`, `sugerencia_categoria?`, `notas_ocr?`, `warning?`, `duplicate_of?`, `possible_duplicates`.
- `InvoiceMoveResult`: `InvoiceUploadResult` más `source_document_id`.
- `InvoiceAttachResult`: `invoice?`, `duplicate_of?`.
- `InvoiceUpdate`: `kind?`, `emisor_razon_social?`, `emisor_ruc?` [máximo 11], `serie?` [máximo 10], `numero?` [máximo 20], `fecha_factura?`, `monto_total?` [>= 0, 12 dígitos], `moneda?` [máximo 3], `descripcion?`, `bus_id?`, `notes?`, `guardada?`.
- `RegisterAsExpenseRequest`: `bus_id?`, `fecha?`, `descripcion?`, `monto?` [> 0], `categoria?`, `scope?`, `buses?` (lista de `{bus_id, monto_parte > 0}`). Los campos omitidos se toman de los datos extraídos de la factura.
- `RegisterAsIncomeRequest`: `bus_id` (obligatorio), `fecha?`, `descripcion?`, `monto?`.

`POST /api/invoices` y las variantes `attach-to-expense` y `attach-to-income` validan el archivo en este orden (en las variantes de adjuntar, después de comprobar el movimiento y su factura previa): vacío (422 `"Archivo vacío"`), tamaño (413 `"Archivo demasiado grande (máximo 15 MB)"`) y tipo (415 `"Tipo no soportado para facturas: ... Aceptamos imagen (JPG/PNG/WebP/HEIC), PDF o XML SUNAT."`).

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| POST | `/api/invoices` | Sesión + CSRF | Multipart `file`; query `force` (defecto `false`), `archive` (defecto `false`) | 201 `InvoiceUploadResult` | 422, 413, 415 | Sube un comprobante y ejecuta el OCR con IA |
| POST | `/api/invoices/attach-to-expense/{expense_id}` | Sesión + CSRF | Multipart `file`; query `force`, `replace` | 201 `InvoiceAttachResult` | 404 `"Gasto no encontrado"`; 409 `"Este gasto ya tiene una factura vinculada (#N)."`; 422, 413, 415 | Adjunta un comprobante a un gasto existente sin crear otro gasto |
| POST | `/api/invoices/attach-to-income/{income_id}` | Sesión + CSRF | Multipart `file`; query `force`, `replace` | 201 `InvoiceAttachResult` | 404 `"Ingreso no encontrado"`; 409 `"Este ingreso ya tiene una factura vinculada (#N)."`; 422, 413, 415 | Adjunta un comprobante a un ingreso extra |
| POST | `/api/invoices/from-document/{document_id}` | Sesión + CSRF | Query `force` (defecto `false`), `remove_source` (defecto `false`) | 201 `InvoiceMoveResult` | 404 `"Documento no encontrado"`; 415 `"Solo fotos, PDF o XML se pueden pasar a Facturas."`; 404 `"El archivo original ya no está disponible."`; 422; 413; 502 `"No se pudo mover el documento. Inténtalo de nuevo."` | Convierte un documento de la biblioteca en factura |
| POST | `/api/invoices/{invoice_id}/link-to-expense/{expense_id}` | Sesión + CSRF | Query `replace` (defecto `false`) | `InvoiceRead` | 404 de factura o gasto; 409 `"Esta factura ya está vinculada a un movimiento."`; 409 `"Este gasto ya tiene una factura vinculada (#N)."` | Vincula una factura existente a un gasto |
| POST | `/api/invoices/{invoice_id}/link-to-income/{income_id}` | Sesión + CSRF | Query `replace` | `InvoiceRead` | 404; 409 equivalentes | Vincula una factura existente a un ingreso extra |
| GET | `/api/invoices` | Sesión | Query `kind?`, `bus_id?`, `emisor_ruc?`, `subida_desde?`, `subida_hasta?` (sobre la fecha de subida), `fecha_desde?`, `fecha_hasta?` (sobre `fecha_factura`), `monto_min?`, `monto_max?`, `unlinked?` | `list[InvoiceRead]` por `fecha_subida` descendente | Ninguno | Lista solo las facturas archivadas (`guardada=true`) |
| GET | `/api/invoices/for-movement` | Sesión | Query `expense_id?` o `extra_income_id?` | `InvoiceRead` o `null` | 422 `"Pasa expense_id o extra_income_id"` | Factura vinculada a un movimiento |
| GET | `/api/invoices/{invoice_id}` | Sesión | Ninguna | `InvoiceRead` | 404 `"Factura no encontrada"` | Detalle |
| GET | `/api/invoices/{invoice_id}/duplicates` | Sesión | Ninguna | `list[InvoiceRead]` con `linked_movement_fecha` | 404 | Posibles duplicados anteriores a la factura |
| GET | `/api/invoices/{invoice_id}/file` | Sesión | Ninguna | Archivo en línea, `Cache-Control: private, max-age=300` | 404 `"El archivo original ya no está disponible"` | Archivo original |
| PATCH | `/api/invoices/{invoice_id}` | Sesión + CSRF | `InvoiceUpdate` | `InvoiceRead` | 404; 404 `"Bus no encontrado"` | Edición manual. Con `guardada=true` se archiva un borrador |
| POST | `/api/invoices/{invoice_id}/register-as-expense` | Sesión + CSRF | `RegisterAsExpenseRequest` | `InvoiceRead` | 404; 400 con el mensaje del servicio (por ejemplo, factura ya registrada, sin monto o reparto inválido) | Crea el gasto vinculado con `created_by="factura"` |
| POST | `/api/invoices/{invoice_id}/register-as-income` | Sesión + CSRF | `RegisterAsIncomeRequest` | `InvoiceRead` | 404; 400 con el mensaje del servicio | Crea el ingreso extra vinculado |
| DELETE | `/api/invoices/{invoice_id}` | Sesión + CSRF | Query `delete_linked` (defecto `false`) | 204 | 404 | Elimina la factura y, si se pide, también el movimiento vinculado. El archivo se borra después de confirmar |

**Detección de duplicados y borradores**

- **Duplicado exacto.** Antes del OCR se compara el SHA-256 de los bytes con las facturas archivadas del usuario. Si coincide y `force` es falso, no se crea nada: la respuesta es 201 con `invoice: null` y `duplicate_of` con la factura existente.
- **Duplicado semántico.** Tras crear la factura se buscan facturas anteriores con el mismo RUC del emisor, serie y número, o con el mismo archivo. Se informan en `possible_duplicates` como aviso y la factura sí se crea.
- **Fallo del OCR.** Si el OCR falla, la factura se guarda igual y `warning` explica que los datos pueden completarse a mano.
- **Borradores.** Por defecto la factura nace como borrador (`guardada=false`). Un proceso periódico borra los borradores con más de `INVOICE_DRAFT_TTL_HOURS` horas (6 por defecto). Con `archive=true` (flujo de la app Android) nace archivada.
- **Adjuntar a un movimiento.** Un movimiento tiene como máximo una factura. Con `replace=true` se elimina la anterior. La factura adjunta nace archivada, con `kind` fijado a `gasto` o `ingreso`.
- **Documento que ya está en Facturas.** Si el archivo de `from-document` ya existe como factura archivada y no se indica `force`, se devuelve `invoice: null` con `duplicate_of` y el documento no se modifica. Con `remove_source=true`, se elimina el documento y sus metadatos se guardan en la factura existente para poder restaurarlos.

### 3.26 Perfil del negocio: `/api/business`

Fuente: [business.py](../Backend/src/bovapp/api/business.py).

**Esquemas**

- `BusinessProfileRead` tiene los siguientes campos:
  - Datos del negocio: `razon_social`, `ruc`, `giro_negocio`, `regimen_tributario`, `direccion`, `ciudad`, `provincia`, `telefono`, `email`, `cuenta_bancaria`, `cci`.
  - Representante: `rep_primer_nombre`, `rep_segundo_nombre`, `rep_tercer_nombre`, `rep_apellido_paterno`, `rep_apellido_materno`, `rep_dni`, `rep_cargo`, `nombre_completo_representante`.
  - Archivos: `has_logo`, `has_letterhead`, `letterhead_mime`.
- `BusinessProfileUpdate`: los mismos campos editables, todos opcionales (parche parcial). Reglas:
  - Los textos se guardan sin espacios en los extremos; vacío o solo espacios equivale a `null` y borra el valor.
  - Cada texto admite como máximo el largo de su columna en `business_profiles` (el esquema lo toma del modelo) y, si también se imprime como emisor de las preliminares de factura, lo que entra en el PDF (`largo_maximo`): `razon_social` 200 caracteres, `direccion` 250 (en la base es `text`), `ciudad` y `provincia` 80; `giro_negocio` y `email` 255; `rep_cargo` y `cuenta_bancaria` 120; los cinco nombres y apellidos del representante 80; `telefono` 40. Son los mismos topes de `PUT /api/preliminares/emisor`, así lo que se guarda aquí siempre sirve para generar una preliminar.
  - Ningún texto admite el carácter nulo (U+0000) ni otros caracteres de control (salvo tabulación y saltos de línea): `"Cuenta bancaria: tiene caracteres no válidos."`.
  - `ruc`: 11 dígitos; `rep_dni`: 8 dígitos.
  - `cci`: 20 dígitos. Acepta espacios y guiones entre los dígitos y se guarda solo con los 20 dígitos (`"002-191-123456789012-34"` se guarda como `"00219112345678901234"`). Cuenta dígitos, no caracteres: `"099-100-000123456789"` tiene 18 y se rechaza. Vacío o solo espacios borra el CCI; algo escrito sin ningún dígito (`"---"`) es un error y no borra el guardado.
  - `regimen_tributario` admite `"NRUS"`, `"RER"`, `"MYPE"`, `"General"` u `"Otro"`.
- **Errores 422 en español.** El router usa la clase de ruta de [validacion.py](../Backend/src/bovapp/api/validacion.py): los errores de validación salen como `{"detail": "<texto>"}` y no como la lista de Pydantic. Varios errores se unen en un solo texto. Ejemplos: `"Cuenta bancaria: máximo 120 caracteres (tiene 154)."`, `"El CCI debe tener 20 dígitos (tiene 18)."`, `"El RUC debe tener 11 dígitos (tiene 10)."`, `"El DNI solo lleva números (8 dígitos)."`, `"Régimen tributario: no es una opción válida."`, `"Los datos enviados no son un JSON válido."`.
- **Solo se valida lo que se envía.** Es un parche: un campo que no viene en el cuerpo no se valida ni se toca. La web manda solo lo que cambió, así un RUC, DNI o CCI guardado antes con la validación anterior (por ejemplo, el CCI `"099-100-000123456789"`) no impide guardar el resto del perfil; reenviarlo tal cual sí da 422.

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| GET | `/api/business/profile` | Sesión | Ninguna | `BusinessProfileRead` | Ninguno | Perfil del negocio |
| PUT | `/api/business/profile` | Sesión + CSRF | `BusinessProfileUpdate` (aplica solo los campos enviados) | `BusinessProfileRead` | 422 con texto en español (reglas de arriba) | Edición |
| POST | `/api/business/profile/logo` | Sesión + CSRF | Multipart `file` (PNG, JPEG, SVG o WEBP) | 201 `BusinessProfileRead` | 415 `"Tipo de logo no permitido: ... Acepto PNG, JPG, SVG o WEBP."`; 413 `"Logo demasiado grande (máximo 2048 KB)"` | Sube o reemplaza el logo |
| GET | `/api/business/profile/logo` | Sesión | Ninguna | Imagen, `Cache-Control: private, max-age=600` | 404 `"Sin logo cargado"`; 404 `"Archivo del logo no encontrado"` | Devuelve el logo |
| DELETE | `/api/business/profile/logo` | Sesión + CSRF | Ninguna | 204 | Ninguno | Elimina el logo |
| POST | `/api/business/profile/letterhead` | Sesión + CSRF | Multipart `file` (PDF o DOCX) | 201 `BusinessProfileRead` | 415 `"Tipo de hoja membretada no permitido: ... Acepto PDF o DOCX."`; 413 `"Hoja membretada demasiado grande (máximo 5 MB)"` | Hoja membretada para los documentos de negocio |
| GET | `/api/business/profile/letterhead` | Sesión | Ninguna | Adjunto `letterhead.<ext>`, `Cache-Control: private, max-age=600` | 404 `"Sin hoja membretada cargada"`; 404 `"Archivo no encontrado"` | Descarga la hoja membretada |
| DELETE | `/api/business/profile/letterhead` | Sesión + CSRF | Ninguna | 204 | Ninguno | Elimina la hoja membretada |
| GET | `/api/business/regimenes` | Pública | Ninguna | `{"options": ["NRUS", "RER", "MYPE", "General", "Otro"]}` | Ninguno | Opciones del selector de régimen tributario |

El logo se inserta en las presentaciones que genera Sia. Los documentos de negocio (DOCX y PDF) no usan el logo, sino la hoja membretada cuando existe. En la subida de logo y de hoja membretada, el tipo se valida contra el `Content-Type` declarado en la parte multipart; si la parte no declara tipo, no se valida.

### 3.27 Inicio de la app: `/api/home`

Fuente: [home.py](../Backend/src/bovapp/api/home.py), esquemas en [home.py](../Backend/src/bovapp/schemas/home.py).

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| GET | `/api/home/snapshot` | Sesión | Query `limit` [1..50, defecto 10] | `HomeSnapshotDto` | Ninguno | Todos los datos de la pantalla de inicio en una sola petición |

`HomeSnapshotDto` contiene:

- `today`: fecha actual en Lima.
- `buses_today`: lista de `{bus_id, alias, placa, status, tarifa?, note?}`. `status` vale `worked`, `not_worked` o `no_record`. `tarifa` solo se informa si el bus trabajó, y es la tarifa vigente hoy.
- `recent_activity`: lista de `{kind, description, bus_alias?, amount?, category?, occurred_at}`. `kind` vale `expense`, `income`, `day_worked` o `day_not_worked`.

La actividad reciente combina los últimos `limit` registros diarios, gastos e ingresos por fecha de creación, los ordena y conserva los `limit` más recientes.

### 3.28 Preliminares de factura: `/api/preliminares`

Fuente: [preliminares.py](../Backend/src/bovapp/api/preliminares.py), esquemas en [preliminar.py](../Backend/src/bovapp/schemas/preliminar.py). Las reglas de cálculo, los formatos del PDF y la herramienta de Sia equivalente se describen en [Preliminares de factura](16-preliminares-de-factura.md). La web las usa en la pantalla "Facturación" (`/facturacion`, ver [Documentación técnica del frontend web](09-frontend-web.md), sección 6.11); la app Android todavía no.

**Esquemas**

- `EmisorLeer`: `razon_social`, `ruc`, `direccion`, `urbanizacion`, `distrito`, `provincia`, `departamento`, `establecimiento`, `cuenta_detracciones` y `faltantes`. `razon_social`, `ruc`, `direccion`, `provincia` y `distrito` se leen y se guardan en el perfil del negocio (`distrito` es su campo `ciudad`); el resto, en `facturacion_emisor`.
- `EmisorActualizar`: los mismos campos editables, todos opcionales (`null`, vacío o solo espacios borra el valor); `ruc` de 11 dígitos y `cuenta_detracciones` de 11 dígitos con o sin guiones. Largos máximos (los que entran en el PDF): `razon_social` 200, `direccion` 250, `urbanizacion` 120, `departamento`, `provincia` y `distrito` 80, `establecimiento` 300 y `cuenta_detracciones` 30. Ninguno pasa el largo de la columna donde se guarda, así que un dato largo da 422 de validación y nunca un error de la base; los que van al perfil del negocio admiten menos que en "Mi empresa" (3.26), porque el PDF los limita. Sus 422 conservan la lista de Pydantic, que la pantalla "Facturación" traduce campo por campo.
- `ClienteCrear`: `ruc` (11 dígitos), `razon_social` [1..200], `direccion` [1..300], `dias_credito?` [1..365; `null` por defecto = el mismo día del mes siguiente], `dias_credito_internos?` [1..365], `detraccion` (`auto`, `si` o `no`; defecto `auto`). `ClienteActualizar` tiene los mismos campos opcionales; solo los dos plazos aceptan `null`.
- `ClienteLeer`: `id`, los campos del cliente, `created_at` y `updated_at`.
- Condiciones comunes de las solicitudes: `cliente_id` o `cliente` (`ClienteCrear`), `guardar_cliente` (defecto `true`), `formato` (`preliminar_sunat` o `factura_sunat`; defecto `preliminar_sunat`), `fecha_emision?` (defecto, hoy en Lima), `forma_pago` (`credito` o `contado`), `dias_credito?` [1..365; un `null` explícito = el mismo día del mes siguiente], `fecha_vencimiento?`, `cuotas?` (hasta 36; montos con 2 decimales como máximo), `observacion?` [máximo 500], `detraccion?` (`{aplica?, porcentaje?}`; el porcentaje con 2 decimales como máximo) e `igv_porcentaje?`.
- `PreliminarSolicitud`: las condiciones más `items` (1..200 de `{cantidad?, unidad?, descripcion, valor_unitario}`).
- `DesdeCalendarioSolicitud`: las condiciones más `tipo` (`principales` o `internos`), `desde?`, `hasta?`, `semanas?`, `anio?` [2000..2100], `bus_ids?`, `monto?` (> 0, 2 decimales), `excluir_ingresos?` (hasta 200), `descripcion?` [máximo 2000] y `solo_calculo` (defecto `false`). Exige `desde` y `hasta`, o `semanas`.
- `CalculoRespuesta`: `entrada`, `calculo` (`PreliminarCalculado`), `faltantes` y `calendario?`.
- `PreliminarResumen`: `id`, `numero`, `numero_texto` (`"P-0001"`), `formato`, `cliente_id?`, `cliente_ruc`, `cliente_razon_social`, `fecha_emision`, `descripcion`, `valor_venta`, `igv`, `importe_total`, `detraccion_monto?`, `neto_pendiente`, `origen`, `created_at` y `pdf_url`. `PreliminarDetalle` agrega `entrada` y `calculo`; `PreliminarGenerada` agrega además `download_id`, `download_url`, `filename`, `size_bytes` y `calendario?`.

| Método | Ruta | Acceso | Entrada | Respuesta | Errores | Descripción |
|---|---|---|---|---|---|---|
| GET | `/api/preliminares/emisor` | Sesión | Ninguna | `EmisorLeer` | Ninguno | Datos del emisor que se imprimen y lo que falta |
| PUT | `/api/preliminares/emisor` | Sesión + CSRF | `EmisorActualizar` (aplica solo los campos enviados) | `EmisorLeer` | 422 de validación | Parte va al perfil del negocio y parte a `facturacion_emisor` |
| GET | `/api/preliminares/clientes` | Sesión | Ninguna | `list[ClienteLeer]` | Ninguno | Clientes de facturación del usuario |
| POST | `/api/preliminares/clientes` | Sesión + CSRF | `ClienteCrear` | 201 `ClienteLeer` | 409 `"Ya existe un cliente con RUC ..."` | Alta de un cliente |
| GET | `/api/preliminares/clientes/{cliente_id}` | Sesión | Ninguna | `ClienteLeer` | 404 `"Cliente no encontrado"` | Detalle |
| PATCH | `/api/preliminares/clientes/{cliente_id}` | Sesión + CSRF | `ClienteActualizar` | `ClienteLeer` | 404; 409 por RUC repetido; 422 `"Estos campos no pueden quedar vacíos: ..."` | Edición parcial |
| DELETE | `/api/preliminares/clientes/{cliente_id}` | Sesión + CSRF | Ninguna | 204 | 404 | Borra el cliente; sus preliminares conservan la copia del cliente |
| POST | `/api/preliminares/calcular` | Sesión + CSRF | `PreliminarSolicitud` | `CalculoRespuesta` | 404 del cliente; 422 con el mensaje del error | Calcula sin guardar ni numerar (no crea el cliente) |
| POST | `/api/preliminares` | Sesión + CSRF | `PreliminarSolicitud` | 201 `PreliminarGenerada` | 404; 409 si no se pudo asignar el número tras los reintentos; 422 | Asigna el correlativo, guarda el historial y deja el PDF descargable |
| POST | `/api/preliminares/vista-previa` | Sesión + CSRF | `PreliminarSolicitud` | `application/pdf` en línea, sin número (`P-S/N` en los metadatos), `Cache-Control: no-store` | 404 del cliente; 422 con el mismo mensaje que daría la generación | PDF de la preliminar sin guardar nada ni consumir el correlativo (no crea el cliente) |
| POST | `/api/preliminares/desde-calendario/vista-previa` | Sesión + CSRF | `DesdeCalendarioSolicitud` (se ignora `solo_calculo`) | `application/pdf` en línea, sin número, `Cache-Control: no-store` | Los mismos que `/desde-calendario` | PDF desde el calendario sin guardar nada ni consumir el correlativo |
| POST | `/api/preliminares/desde-calendario` | Sesión + CSRF | `DesdeCalendarioSolicitud` | 201 `PreliminarGenerada` o, con `solo_calculo`, 200 `CalculoRespuesta` | 404 `"Buses no encontrados: ..."`; 409; 422 (por ejemplo `"No hay días trabajados con tarifa entre el ... y el ... para los buses elegidos."`) | Monto desde el calendario (o el indicado en `monto`); `calendario` trae `monto_calendario`, `semanas`, `unidades`, `detalle_por_bus`, `avisos` e `ingresos_incluidos` en internos |
| GET | `/api/preliminares` | Sesión | Query `limite` [1..200, defecto 50], `desplazamiento` (defecto 0) | `list[PreliminarResumen]` por número descendente | Ninguno | Historial |
| GET | `/api/preliminares/{preliminar_id}` | Sesión | Ninguna | `PreliminarDetalle` | 404 `"Preliminar no encontrada"` | Detalle con la entrada y el cálculo |
| GET | `/api/preliminares/{preliminar_id}/pdf` | Sesión | Query `inline` (defecto `false`) | `application/pdf`, `Cache-Control: private, max-age=300` | 404; 422 con el motivo si la entrada guardada ya no se puede leer o dibujar | Vuelve a dibujar el PDF desde la entrada guardada, en su formato; no expira |

Los errores de datos (faltan datos del emisor o la cuenta de detracciones, las cuotas no cuadran, el rango no corresponde a las semanas pedidas, el contenido no entra en el formato) responden 422 con un mensaje en español y no consumen un número. La vista previa hace las mismas revisiones que la generación antes de dibujar, así que falla igual que fallaría la generación; las pruebas están en [test_api_preliminares_vista_previa.py](../Backend/tests/integration/test_api_preliminares_vista_previa.py).

---

## 4. Protocolo del WebSocket de chat

Ruta: `/api/chat/ws`. Fuente: [chat_ws.py](../Backend/src/bovapp/api/chat_ws.py). El pipeline que procesa cada turno está en [pipeline.py](../Backend/src/bovapp/services/pipeline.py) y se explica en [Asistente Sia: chat, voz e inteligencia artificial](08-asistente-sia.md).

### 4.1 Conexión y autenticación

- Antes de aceptar la conexión, `get_user_from_ws` busca un access token en este orden: header `Authorization: Bearer` del handshake, parámetro de query `?token=` y cookie `bov_access`. Solo acepta tokens con `kind="access"`.
- Si no hay usuario válido, el servidor ejecuta `close(code=1008, reason="No autorizado: inicia sesión")` antes de aceptar. Según la especificación ASGI, un cierre antes de aceptar rechaza el handshake con HTTP 403, por lo que el cliente puede no recibir el código 1008 ni el motivo. No se verificó en ejecución.
- La web se conecta con `buildWsUrl("/api/chat/ws")` y se autentica con la cookie ([useChat.ts](../Frontend/src/lib/useChat.ts)). La app Android usa `/api/chat/ws?token=<jwt>`.
- Los turnos de una conexión se procesan en secuencia. El servidor no lee el siguiente mensaje hasta terminar el turno en curso. Cada turno abre su propia sesión de base de datos.

### 4.2 Mensaje del cliente al servidor

El cliente envía un frame de texto JSON por turno:

```json
{
  "type": "user_message",
  "conversation_id": 42,
  "content": "Gasté 150 soles de combustible en el bus 2",
  "attachments": [
    {"file_id": "9f1c...", "kind": "pdf"},
    {"invoice_id": 17, "kind": "factura"}
  ],
  "tts_enabled": true,
  "quick_mode": false
}
```

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `type` | cadena | Sí | Debe ser `"user_message"` |
| `conversation_id` | entero o `null` | No | `null` crea una conversación nueva |
| `content` | cadena | Sí | No puede quedar vacía después de quitar los espacios |
| `attachments` | lista | No | Elementos `{"file_id": str, "kind": str}` para adjuntos de `/api/uploads/pdf` (`kind` vale `"pdf"` por defecto) o `{"invoice_id": int}` para facturas ya subidas. Los elementos mal formados se descartan sin error |
| `tts_enabled` | bool | No, defecto `false` | Si es verdadero, el servidor envía después el audio de la respuesta |
| `quick_mode` | bool | No, defecto `false` | Modo rápido del asistente por voz de Android (ver 4.4) |
| `slides_mode` | bool | No | Se acepta por compatibilidad y no tiene efecto |

### 4.3 Mensajes del servidor al cliente

| Orden | Frame | Contenido | Cuándo se envía |
|---|---|---|---|
| 1 | `{"type": "assistant_ack", "content": str}` | Acuse breve, por ejemplo "Vale, lo reviso" | Solo fuera del modo rápido, si el clasificador de intención produjo un acuse. Se envía antes de ejecutar el agente |
| 2 | `{"type": "tool_call", "name": str, "args": obj, "result": obj}` | Una llamada a herramienta | Una por herramienta, en vivo mientras trabaja el agente. En modo rápido no se envían las vistas previas fallidas (error o sin vista previa) |
| 3 | `{"type": "ack", "conversation_id": int}` | Identificador efectivo de la conversación | Si `conversation_id` era `null` o el servidor lo reemplazó. Se envía al terminar el pipeline |
| 4 | `{"type": "assistant_message", "message_id": int, "content": str, "tool_calls": [...]}` | Respuesta final. `tool_calls` repite las llamadas del turno como `{name, args, result}` | Siempre que el turno termina sin error |
| 5 | Frame binario | Audio MP3 de la respuesta | Solo si `tts_enabled` es verdadero y hay texto |

El audio se sintetiza con ElevenLabs después de convertir las cifras a palabras (`numbers_to_spoken`). La velocidad es 1.2 en modo rápido y 1.0 en el chat web. Si la síntesis falla, el error solo se registra en el log y el cliente no recibe audio ni mensaje de error.

`assistant_message` repite las llamadas a herramientas para que el cliente pueda construir las tarjetas desde un único frame, sin depender del orden de llegada de los frames `tool_call`.

```mermaid
sequenceDiagram
    participant C as Cliente
    participant WS as WebSocket de chat
    participant P as Pipeline de Sia
    participant T as ElevenLabs TTS
    C->>WS: Handshake con cookie o token
    WS-->>C: Conexión aceptada
    C->>WS: user_message
    WS->>P: run_chat_turn
    P-->>C: assistant_ack opcional
    P-->>C: tool_call por cada herramienta
    P-->>WS: Resultado del turno
    WS-->>C: ack si la conversación es nueva
    WS-->>C: assistant_message con tool_calls
    WS->>T: synthesize si tts_enabled
    T-->>WS: Audio MP3
    WS-->>C: Frame binario MP3
```

### 4.4 Modo rápido (`quick_mode`)

El asistente por voz de Android envía `quick_mode: true`. En ese modo:

- No se ejecutan el clasificador de intención ni el formateador de la respuesta, y no se envía `assistant_ack`.
- El agente solo dispone de un subconjunto de herramientas (`_QUICK_MODE_TOOL_NAMES` en [agent.py](../Backend/src/bovapp/services/agent.py)).
- Las cuatro herramientas de `_DRY_RUN_AWARE_TOOLS` (`register_expense`, `register_extra_income`, `mark_day` y `change_tarifa`) se ejecutan en modo de prueba (`dry_run`) y devuelven una vista previa sin escribir en la base de datos. El cliente muestra la vista previa y, si el usuario la confirma, la ejecuta con `POST /api/voice/confirm` (ver 3.18).
- Las demás herramientas del subconjunto que modifican datos (`set_day_note`, `set_month_note`, `delete_expense` y `delete_extra_income`) no tienen modo de prueba y se ejecutan directamente, sin confirmación.
- Si `conversation_id` ya no existe o no pertenece al usuario, se crea una conversación nueva sin error y el servidor lo informa con `ack`.
- El texto final se adapta para ser leído en voz alta.

Fuera del modo rápido, un `conversation_id` inválido produce un frame de error.

### 4.5 Errores del WebSocket de chat

Estos errores se envían como frames y la conexión sigue abierta:

| Frame | Causa |
|---|---|
| `{"type": "error", "message": "Esperaba {'type': 'user_message', ...}"}` | El mensaje no es un objeto o su `type` no es `user_message` |
| `{"type": "error", "message": "content vacío"}` | `content` ausente o vacío |
| `{"type": "error", "message": "Conversación N no existe"}` | `conversation_id` inválido fuera del modo rápido (`ValueError` del pipeline) |
| `{"type": "error", "message": "Error en el pipeline: ..."}` | Excepción no controlada durante el turno |

Cuando ocurre una excepción fuera de un turno, por ejemplo un frame que no es JSON, el servidor intenta enviar `{"type": "error", "message": "Server error: ..."}` y cierra con el código 1011. Si el cliente se desconecta, el servidor termina en silencio.

---

## 5. Protocolo del WebSocket de voz a texto

Ruta: `/api/stt/ws`. Fuente: [stt_ws.py](../Backend/src/bovapp/api/stt_ws.py) y [services/stt.py](../Backend/src/bovapp/services/stt.py). El backend actúa como proxy hacia ElevenLabs Scribe Realtime para que la clave de API nunca llegue al cliente.

### 5.1 Conexión

- La autenticación es igual que en el chat (4.1). Sin usuario válido, el servidor cierra con 1008 antes de aceptar.
- Parámetros de query: `lang` (defecto `"es"`) y `sample_rate` (defecto `16000`, convertido a entero sin otra validación). La conversión ocurre después de aceptar la conexión y fuera del bloque de manejo de errores, así que un valor no entero produce una excepción no controlada.
- La web usa `buildWsUrl("/api/stt/ws?lang=es&sample_rate=16000")` ([useStt.ts](../Frontend/src/lib/useStt.ts)). La app Android usa la misma ruta con `&token=<jwt>` para mostrar texto provisional mientras el usuario graba. El texto definitivo lo obtiene con `POST /api/stt/transcribe`.
- Hacia ElevenLabs, el backend abre `wss://api.elevenlabs.io/v1/speech-to-text/realtime` con los parámetros `model_id=scribe_v2_realtime`, `language_code` (el valor de `lang`), `audio_format=pcm_16000`, `commit_strategy=vad`, `vad_silence_threshold_secs=1.2`, `include_language_detection=false` e `include_timestamps=false` (`SttConfig` en [services/stt.py](../Backend/src/bovapp/services/stt.py)). El formato declarado es siempre `pcm_16000`: `sample_rate` solo se copia en el campo `sample_rate` de cada fragmento de audio, y los mensajes de confirmación usan siempre 16000.

### 5.2 Mensajes del cliente al servidor

| Frame | Efecto en el proxy |
|---|---|
| Binario: PCM de 16 bits little-endian, mono, 16 kHz | Se reenvía como `{"message_type": "input_audio_chunk", "audio_base_64": ..., "sample_rate": ..., "commit": false}` |
| `{"type": "commit"}` | Envía un fragmento vacío con `commit: true` para forzar la confirmación |
| `{"type": "stop"}` | Envía una confirmación final y termina la tarea de subida |
| `{"type": "config", ...}` u otros tipos | Se ignoran. La configuración se pasa por la query |
| Texto que no es JSON | Se ignora |

### 5.3 Mensajes del servidor al cliente

| Frame | Origen |
|---|---|
| `{"type": "ready"}` | Se envía al abrir la conexión con ElevenLabs y otra vez al recibir `session_started` (dos veces en total) |
| `{"type": "partial", "text": str}` | `partial_transcript` de ElevenLabs |
| `{"type": "final", "text": str}` | `committed_transcript` o `committed_transcript_with_timestamps` |
| `{"type": "error", "message": "<tipo>: <mensaje>"}` | Tipos de error de ElevenLabs: `auth_error`, `quota_exceeded`, `rate_limited`, `transcriber_error`, `input_error`, `error`, `commit_throttled`, `unaccepted_terms`, `queue_overflow`, `resource_exhausted`, `session_time_limit_exceeded`, `chunk_size_exceeded`, `insufficient_audio_activity` |
| `{"type": "closed"}` | ElevenLabs cerró la sesión |

Si no se puede abrir la sesión con ElevenLabs (por ejemplo, falta `ELEVENLABS_API_KEY` o se rechaza el handshake), el servidor envía `{"type": "error", "message": ...}` y cierra con 1011. Una excepción genérica produce `"Server error: ..."` y también el cierre 1011.

```mermaid
sequenceDiagram
    participant C as Cliente
    participant P as Proxy STT del backend
    participant E as ElevenLabs Realtime
    C->>P: Handshake con cookie o token
    P->>E: Abre sesión scribe_v2_realtime
    P-->>C: ready
    E-->>P: session_started
    P-->>C: ready
    loop Mientras el usuario habla
        C->>P: Frame binario PCM
        P->>E: input_audio_chunk
        E-->>P: partial_transcript
        P-->>C: partial
    end
    E-->>P: committed_transcript
    P-->>C: final
    C->>P: stop
    P->>E: commit final
```

**Observación sobre `stop`.** El proxy ejecuta dos tareas concurrentes y espera con `asyncio.wait(FIRST_COMPLETED)`. Al recibir `stop`, la tarea de subida termina, la de bajada se cancela y la sesión con ElevenLabs se cierra. Un comentario del código indica que se buscaba lo contrario. Según el código, la transcripción definitiva que ElevenLabs emita después de esa confirmación final podría no llegar al cliente. No se verificó en ejecución.

---

## 6. Uso de la API por cliente

Esta clasificación se obtuvo buscando las rutas en el código de los clientes ([api.ts](../Frontend/src/lib/api.ts) y otros módulos de `Frontend/src`, y `BovApi.kt` y los clientes WebSocket de la app Android). Las rutas construidas dinámicamente podrían no aparecer.

| Grupo | Endpoints |
|---|---|
| Solo app Android | `POST /api/auth/login-mobile` y `/refresh-mobile`; `GET /api/home/snapshot`; `GET /api/records` y `DELETE /api/records/{id}`; `POST /api/voice/confirm`; `POST /api/stt/transcribe`; `POST /api/tts`; `GET /api/library/locate` |
| Solo web | `POST /api/auth/login`, `/refresh`, `/logout` y `/register`; `GET /api/monthly-rates`; `GET /api/dashboard/trend`, `/projection`, `/year-over-year` e `/insights/*`; `POST /api/conversations`, `GET` y `DELETE /api/conversations/{id}`; `/api/business/*`; `/api/slide-previews/*`; `/api/share*`; `DELETE /api/uploads/{id}`; `POST`, `PATCH` y `DELETE` de `/api/library/folders`, `GET /api/library/folders/{id}/summary`, `/documents/{id}/text` y `/documents/{id}/preview.pdf`; `POST /api/notifications/{id}/seen`; todos los endpoints de `/api/preliminares` salvo `GET /api/preliminares/clientes/{id}` (pantalla "Facturación") |
| Ambos clientes | `GET /api/auth/me`; `GET`, `POST`, `PATCH` y `DELETE` de buses (sin `GET /api/buses/{id}`); `POST /api/tarifas/change`; `POST` y `PATCH` de registros; los cinco endpoints de gastos; `POST /api/extra-incomes` y `GET`, `PATCH` y `DELETE /api/extra-incomes/{id}`; calendario; `PUT /api/monthly-notes`; `PUT` y `DELETE /api/monthly-rates`; sueldo; `GET /api/dashboard` y `/caja-chica`; informes; `GET /api/conversations`; los quince endpoints de facturas; `GET /api/library/folders` y todos los endpoints de documentos de la biblioteca salvo los indicados en las otras filas; `GET /api/notifications`, `/counts`, `POST /mark-all-seen`, `POST /reconcile` y `DELETE /api/notifications/{id}`; `POST /api/uploads/pdf`; `GET /api/documents/{id}/download`; `WS /api/chat/ws` y `WS /api/stt/ws` |
| Sin uso en los clientes | `GET /api/buses/{id}`; `GET`, `POST`, `GET {id}`, `PATCH` y `DELETE` de `/api/tarifas` (todo salvo `/change`); `GET /api/records/{id}`; `GET /api/extra-incomes` (listado); `GET /api/monthly-notes`; `GET /api/uploads/{id}`, `/text` y `/file`; `POST /api/documents/generate`; `GET /api/documents/manifest`; `GET /api/chat/_ping` y `GET /api/stt/_ping`; `GET /api/preliminares/clientes/{id}` |

La carpeta `Bovapp/` de la app Android no está versionada en el repositorio principal, así que sus referencias solo se pueden comprobar en la copia local del proyecto.

---

## 7. Observaciones y limitaciones de la API

Estos puntos se desprenden de la lectura del código. Las decisiones asociadas se tratan en [Decisiones técnicas, limitaciones y trabajo futuro](14-decisiones-y-limitaciones.md).

1. **Perfil de negocio creado en lectura.** Si el usuario no tiene perfil, `GET /api/business/profile` crea uno en memoria con `flush` pero sin `commit`. El perfil no se guarda hasta la primera escritura. No tiene efectos visibles para el cliente.
2. **Docstrings desactualizados:**
   - La cabecera de [chat_ws.py](../Backend/src/bovapp/api/chat_ws.py) indica que `tts_enabled` vale `true` por defecto, pero el código usa `false`. Tampoco menciona `quick_mode` ni el campo `tool_calls` de `assistant_message`.
   - El docstring de [voice.py](../Backend/src/bovapp/api/voice.py) anuncia un 500 cuando `execute_tool` lanza una excepción, pero esa función captura las excepciones y las devuelve como `{"error": ...}`, que el endpoint convierte en 422 (ver 3.18).
   - Los docstrings de la transcripción por lotes hablan de "Scribe v1", pero el modelo configurado es `scribe_v2`.
   - La cabecera de [business.py](../Backend/src/bovapp/api/business.py) lo describe como "single-tenant", aunque ya usa el usuario de la sesión.
3. **Rechazo del handshake WebSocket.** El cierre con 1008 antes de aceptar probablemente llega al cliente como un HTTP 403 del handshake (ver 4.1).
4. **Posible pérdida de la última transcripción en el WebSocket de STT** tras `stop` (ver 5.3).
