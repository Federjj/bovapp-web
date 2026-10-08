# Documentación técnica del backend

**Proyecto:** BovApp, sistema de gestión de flota de buses con asistente de voz
**Autor:** Fabricio Obando Gamboa
**Versión del documento:** 1.0, septiembre de 2026

---

## 1. Propósito y alcance

Este documento describe la organización interna del backend de BovApp: estructura de carpetas, punto de entrada de la aplicación, configuración, acceso a datos, servicios, tareas en segundo plano, almacenamiento de archivos, manejo de errores, tratamiento de la zona horaria, convenciones de código y el procedimiento para agregar un endpoint nuevo.

El backend es un único servicio HTTP y WebSocket que atiende tanto al frontend web como a la aplicación Android. Toda la lógica de negocio, el acceso a la base de datos y la integración con proveedores de inteligencia artificial residen en él; los clientes no se comunican directamente con la base de datos, el almacenamiento de objetos ni las APIs externas.

El contenido corresponde al estado del código fuente del repositorio en septiembre de 2026, incluidos los módulos más recientes (por ejemplo, [quick_completeness.py](../Backend/src/bovapp/services/quick_completeness.py), [reclassify.py](../Backend/src/bovapp/services/reclassify.py) y la carpeta [tests](../Backend/tests/)).

Temas que se tratan en otros documentos del conjunto y que aquí solo se enlazan:

| Tema | Documento |
|---|---|
| Versiones y justificación de las tecnologías | [Stack tecnológico](02-stack-tecnologico.md) |
| Vista global de componentes y despliegue | [Arquitectura del sistema](03-arquitectura.md) |
| Patrones aplicados | [Patrones de diseño](04-patrones-de-diseno.md) |
| Tablas, columnas, relaciones y migraciones | [Modelo de datos](05-modelo-de-datos.md) |
| Detalle de cada endpoint | [Referencia de la API](07-referencia-api.md) |
| Pipeline de chat, agente, herramientas, STT y TTS | [Asistente Sia](08-asistente-sia.md) |
| Docker, Railway, variables de entorno en producción, respaldos | [Despliegue y operación](12-despliegue-y-operacion.md) |
| Pruebas automatizadas y herramientas de calidad | [Pruebas y aseguramiento de la calidad](13-pruebas-y-calidad.md) |

---

## 2. Resumen técnico

| Aspecto | Valor | Fuente |
|---|---|---|
| Lenguaje | Python, versión mínima 3.12 (`requires-python = ">=3.12"`) | [pyproject.toml](../Backend/pyproject.toml) |
| Imagen de contenedor | `python:3.12-slim` | [Dockerfile](../Backend/Dockerfile) |
| Framework web | FastAPI (`>=0.115.0`) sobre el servidor ASGI uvicorn (`>=0.32.0`) | [pyproject.toml](../Backend/pyproject.toml) |
| ORM | SQLAlchemy 2 (`sqlalchemy[asyncio]>=2.0.36`) en modo asíncrono, con el controlador `asyncpg` | [db.py](../Backend/src/bovapp/db.py) |
| Base de datos | PostgreSQL | [docker-compose.yml](../docker-compose.yml) |
| Migraciones | Alembic, 21 revisiones lineales, cabecera `e8c2f4a6b971` | [alembic/versions](../Backend/alembic/versions/) |
| Validación y configuración | Pydantic v2 y pydantic-settings | [config.py](../Backend/src/bovapp/config.py) |
| Paquete | `bovapp` versión `0.1.0`, estructura `src/`, construido con hatchling | [pyproject.toml](../Backend/pyproject.toml) |
| Nombre de la aplicación | `FastAPI(title="BovApp API", version="0.1.0")` | [main.py](../Backend/src/bovapp/main.py) |

El listado completo de dependencias y sus versiones se encuentra en [Stack tecnológico](02-stack-tecnologico.md).

---

## 3. Estructura de carpetas y módulos

### 3.1 Árbol del directorio `Backend/`

```text
Backend/
├── Dockerfile              Imagen de producción (Python 3.12, Chromium, LibreOffice)
├── entrypoint.sh           Aplica migraciones y arranca uvicorn con 2 workers
├── pyproject.toml          Metadatos del paquete, dependencias, Ruff y pytest
├── alembic.ini             Configuración de Alembic (prepend_sys_path = src)
├── .env.example            Plantilla de variables de entorno
├── alembic/
│   ├── env.py              Migraciones en modo asíncrono, URL tomada de Settings
│   └── versions/           20 archivos de migración
├── templates/
│   ├── reporte_template.xlsm   Plantilla Excel del informe anual (con macros)
│   └── slides/             manifest.json, plantillas Jinja2 *.html.j2 y assets
├── scripts/                Scripts manuales (seed, inspección de la plantilla Excel y pruebas manuales de flujos)
├── tests/                  Pruebas automatizadas con pytest
└── src/bovapp/
    ├── main.py             Punto de entrada: app FastAPI, lifespan, CORS, routers
    ├── config.py           Clase Settings (variables de entorno)
    ├── db.py               Motor asíncrono, fábrica de sesiones y get_db
    ├── api/                Routers HTTP y WebSocket (27 módulos) + http_utils.py
    ├── models/             Modelos ORM (16 archivos de tablas + base.py)
    ├── schemas/            Esquemas Pydantic de entrada y salida
    └── services/           Lógica de negocio, integraciones e IA (32 módulos
                            y el subpaquete preliminares/)
```

### 3.2 Responsabilidad de cada paquete

| Paquete | Contenido | Regla de uso |
|---|---|---|
| [api/](../Backend/src/bovapp/api/) | Un módulo por recurso; cada uno define `router = APIRouter()` sin prefijo. Incluye [http_utils.py](../Backend/src/bovapp/api/http_utils.py) con `content_disposition()`, que construye un encabezado `Content-Disposition` compatible con RFC 6266 para nombres de archivo con tildes, y [validacion.py](../Backend/src/bovapp/api/validacion.py) con la clase de ruta que devuelve los 422 de validación como texto en español (la usa `business.py`, que la pasa como `APIRouter(route_class=...)`). | Recibe la petición, resuelve dependencias (usuario, sesión, CSRF), valida propiedad de los recursos, invoca servicios o consulta modelos y traduce errores a códigos HTTP. |
| [models/](../Backend/src/bovapp/models/) | Clases declarativas de SQLAlchemy 2.0 (`Mapped`, `mapped_column`). [base.py](../Backend/src/bovapp/models/base.py) define `Base` y `TimestampMixin`; [\_\_init\_\_.py](../Backend/src/bovapp/models/__init__.py) reexporta todos los modelos, lo que registra las tablas en `Base.metadata` para Alembic. | Sin lógica de negocio, salvo propiedades derivadas simples. Detalle en [Modelo de datos](05-modelo-de-datos.md). |
| [schemas/](../Backend/src/bovapp/schemas/) | Modelos Pydantic v2 con el patrón `XBase`, `XCreate`, `XUpdate` y `XRead`. | Contrato JSON de la API. Algunos esquemas pequeños se declaran directamente en el módulo del router (por ejemplo, en `auth.py`, `voice.py` o `share.py`). |
| [services/](../Backend/src/bovapp/services/) | Lógica reutilizable por varios routers o por las herramientas del asistente, integraciones con proveedores externos, almacenamiento y tareas periódicas. | No importa FastAPI ni depende de objetos `Request`, con la excepción de [services/auth.py](../Backend/src/bovapp/services/auth.py), que define las dependencias de autenticación. Las funciones que acceden a datos reciben una `AsyncSession` y parámetros explícitos. |

### 3.3 Capas lógicas

```mermaid
flowchart TB
    WEB["Frontend web"]
    APK["App Android"]
    subgraph PROC["Proceso uvicorn: bovapp.main:app"]
        CORS["CORSMiddleware"]
        RT["Routers api/*"]
        DEP["Dependencias: get_db, get_current_user, require_csrf"]
        SRV["Servicios services/*"]
        ORM["Modelos SQLAlchemy models/*"]
        BG["Tareas asyncio en segundo plano"]
    end
    PG[("PostgreSQL")]
    OBJ["Object storage: disco local o Cloudflare R2"]
    TMP["Directorio temporal del contenedor"]
    EXT["APIs externas: OpenAI, DeepSeek, ElevenLabs"]
    WEB --> CORS
    APK --> CORS
    CORS --> RT
    RT --> DEP
    RT --> SRV
    RT --> ORM
    SRV --> ORM
    ORM --> PG
    SRV --> OBJ
    SRV --> TMP
    SRV --> EXT
    BG --> SRV
```

La separación entre routers y servicios no es estricta en todo el código. Varios routers contienen lógica de dominio propia (por ejemplo, el algoritmo de cambio de tarifa por rango en [tarifas.py](../Backend/src/bovapp/api/tarifas.py), el cálculo de totales mensuales en [calendar.py](../Backend/src/bovapp/api/calendar.py) y las agregaciones de [dashboard.py](../Backend/src/bovapp/api/dashboard.py)). Además, [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py) reutiliza funciones privadas de la capa API: `_monthly_totals` de `api/dashboard.py` y `_months_fully_covered` y `_upsert_monthly_rates_for_covered_months` de `api/tarifas.py` (estas dos últimas con importación local para evitar un ciclo de importación). Ambos puntos se recogen en la sección 13.

---

## 4. Punto de entrada: `main.py`

El archivo [main.py](../Backend/src/bovapp/main.py) crea la instancia de FastAPI, configura el registro de eventos, define el ciclo de vida (`lifespan`), agrega el middleware CORS, expone el endpoint de salud y registra todos los routers.

### 4.1 Registro de eventos (logging)

Se adjunta un `StreamHandler` propio al logger `bovapp`, con nivel `INFO`, salida a `stdout` y formato `[%(asctime)s] [%(levelname)s] %(name)s: %(message)s` (hora en formato `%H:%M:%S`). La propiedad `propagate=False` evita que los mensajes se dupliquen a través del logger raíz y los independiza de la configuración de logging que aplique uvicorn. Los módulos que registran eventos obtienen su logger con `logging.getLogger(__name__)`, por lo que quedan bajo la jerarquía `bovapp.*`.

### 4.2 Ciclo de vida (`lifespan`)

La función `lifespan` es un `asynccontextmanager` que se ejecuta al arrancar y al detener cada proceso de uvicorn.

```mermaid
sequenceDiagram
    participant U as uvicorn
    participant L as lifespan
    participant OS as object_storage
    participant DB as PostgreSQL
    participant T as Tareas asyncio
    U->>L: arranque del proceso
    L->>OS: get_backend
    OS-->>L: backend local o R2, registrado en el log
    opt BOOTSTRAP_ADMIN_EMAIL y BOOTSTRAP_ADMIN_PASSWORD definidas
        L->>DB: consulta si existe algún superadmin
        DB-->>L: resultado
        opt no existe ningún superadmin
            L->>DB: crea o promueve el usuario y asegura su BusinessProfile
        end
    end
    opt INVOICE_DRAFT_CLEANUP_INTERVAL_MINUTES mayor que cero
        L->>T: create_task de la limpieza de borradores de facturas
    end
    L->>T: create_task del scheduler de notificaciones
    L-->>U: yield, la API atiende peticiones
    U->>L: apagado
    L->>T: cancela las tareas creadas y espera su finalización
```

Pasos en orden:

1. **Inicialización del almacenamiento de objetos.** Se llama a `object_storage.get_backend()` para que el log indique desde el arranque qué backend está activo. Si `STORAGE_BACKEND=r2` y la configuración de R2 está incompleta, se lanza `RuntimeError` y el proceso no arranca (comportamiento de falla temprana).
2. **Creación del primer superadministrador.** Solo si `BOOTSTRAP_ADMIN_EMAIL` y `BOOTSTRAP_ADMIN_PASSWORD` tienen valor. Si ya existe algún usuario con `is_superadmin=True`, no hace nada. En caso contrario busca un usuario con ese correo; si no existe, reutiliza el usuario heredado marcado con `is_default=True`; si tampoco existe, crea uno nuevo. Asigna correo, nombre visible, hash de la contraseña (`hash_password` de [security.py](../Backend/src/bovapp/services/security.py)) y `is_superadmin=True`, crea el `BusinessProfile` si falta y confirma la transacción. Luego registra una advertencia que recomienda eliminar `BOOTSTRAP_ADMIN_PASSWORD` del entorno tras el primer inicio de sesión.
3. **Limpieza periódica de borradores de facturas.** Si `INVOICE_DRAFT_CLEANUP_INTERVAL_MINUTES` es mayor que cero, se crea la tarea `_invoice_draft_cleanup_loop` (sección 8).
4. **Scheduler de notificaciones.** Se crea la tarea `notifications_scheduler_loop(interval_hours=6)`; el intervalo está fijo en el código y no es configurable por variable de entorno.
5. **Apagado.** Tras el `yield`, se cancelan las tareas creadas y se espera su `CancelledError`.

### 4.3 Middlewares

La aplicación registra un único middleware:

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

- `allow_origins` proviene de `APP_CORS_ORIGINS`, una lista separada por comas.
- `allow_credentials=True` es necesario porque el cliente web se autentica con cookies.
- La autenticación y la protección CSRF no son middlewares, sino dependencias de FastAPI declaradas en cada endpoint (sección 6.3). Las cabeceras de seguridad específicas del visor público de presentaciones se definen dentro de [share.py](../Backend/src/bovapp/api/share.py).

La instancia se crea con `debug=settings.app_debug`. Con `APP_DEBUG=true` (valor por defecto en el código), una excepción no controlada devuelve la traza en la respuesta 500 y, además, el motor de SQLAlchemy registra todas las sentencias SQL (sección 6.1). En producción la variable debe fijarse en `false`.

FastAPI publica por defecto la documentación interactiva en `/docs` y `/redoc` y el esquema en `/openapi.json`; el código no desactiva estas rutas.

### 4.4 Endpoint de salud

`GET /health` devuelve `{"status": "ok"}`. No comprueba la base de datos ni los proveedores externos; solo indica que el proceso responde. Los routers de WebSocket exponen además `GET /api/chat/_ping` y `GET /api/stt/_ping`.

### 4.5 Registro de routers

Los 27 routers se registran con `app.include_router(<módulo>.router, prefix=..., tags=[...])`. El prefijo se define en `main.py` y no en el módulo, lo que concentra en un solo lugar el mapa de rutas.

| Módulo | Prefijo | Responsabilidad |
|---|---|---|
| [auth.py](../Backend/src/bovapp/api/auth.py) | `/api/auth` | Inicio y cierre de sesión web (cookies) y móvil (tokens en el cuerpo), renovación de tokens, usuario actual y alta de usuarios por el superadministrador |
| [buses.py](../Backend/src/bovapp/api/buses.py) | `/api/buses` | CRUD de buses; asigna un color de la paleta al crear |
| [tarifas.py](../Backend/src/bovapp/api/tarifas.py) | `/api/tarifas` | CRUD de tarifas y cambio de tarifa por rango (`POST /change`) |
| [records.py](../Backend/src/bovapp/api/records.py) | `/api/records` | CRUD de registros diarios (día trabajado o no trabajado) |
| [expenses.py](../Backend/src/bovapp/api/expenses.py) | `/api/expenses` | CRUD y listado filtrable de gastos, con reparto entre buses |
| [extra_incomes.py](../Backend/src/bovapp/api/extra_incomes.py) | `/api/extra-incomes` | CRUD de ingresos extra |
| [calendar.py](../Backend/src/bovapp/api/calendar.py) | `/api/calendar` | Vista mensual de un bus con totales del mes |
| [monthly_notes.py](../Backend/src/bovapp/api/monthly_notes.py) | `/api/monthly-notes` | Nota libre por bus y mes |
| [monthly_rates.py](../Backend/src/bovapp/api/monthly_rates.py) | `/api/monthly-rates` | Tarifa oficial del mes por bus |
| [payroll.py](../Backend/src/bovapp/api/payroll.py) | `/api/payroll` | Liquidación semanal del sueldo del chofer |
| [dashboard.py](../Backend/src/bovapp/api/dashboard.py) | `/api/dashboard` | Resumen por rango, tendencia, proyección, caja chica, comparación interanual e insights generados con IA |
| [reports.py](../Backend/src/bovapp/api/reports.py) | `/api/reports` | Informe anual en Excel (`.xlsm`) por bus y archivo ZIP de varios buses |
| [conversations.py](../Backend/src/bovapp/api/conversations.py) | `/api/conversations` | Historial de conversaciones con Sia |
| [chat_ws.py](../Backend/src/bovapp/api/chat_ws.py) | `/api/chat` | WebSocket `/ws` del chat web y del asistente de voz de Android |
| [tts.py](../Backend/src/bovapp/api/tts.py) | `/api/tts` | Síntesis de voz (texto a MP3) |
| [stt_ws.py](../Backend/src/bovapp/api/stt_ws.py) | `/api/stt` | WebSocket `/ws` de transcripción en tiempo real y `POST /transcribe` por lotes |
| [documents.py](../Backend/src/bovapp/api/documents.py) | `/api/documents` | Generación y descarga de documentos creados por Sia (no es la biblioteca) |
| [library.py](../Backend/src/bovapp/api/library.py) | `/api/library` | Biblioteca de documentos: carpetas, archivos, vistas previas, paso desde Facturas y localización por hash |
| [notifications.py](../Backend/src/bovapp/api/notifications.py) | `/api/notifications` | Avisos de vencimiento: listado, contadores, marcado como leído, descarte y reconciliación manual |
| [slide_previews.py](../Backend/src/bovapp/api/slide_previews.py) | `/api/slide-previews` | Vista previa de presentaciones, descarga en PDF o PPTX y exportación |
| [share.py](../Backend/src/bovapp/api/share.py) | `/api/share` | Enlaces públicos de solo lectura para presentaciones, revocables |
| [uploads.py](../Backend/src/bovapp/api/uploads.py) | `/api/uploads` | Archivos temporales adjuntados al chat |
| [invoices.py](../Backend/src/bovapp/api/invoices.py) | `/api/invoices` | Comprobantes: subida con OCR, registro como gasto o ingreso, vinculación con movimientos, edición y paso desde Documentos |
| [voice.py](../Backend/src/bovapp/api/voice.py) | `/api/voice` | Confirmación de acciones propuestas por voz (`POST /confirm`) |
| [business.py](../Backend/src/bovapp/api/business.py) | `/api/business` | Perfil del negocio, logotipo y hoja membretada |
| [home.py](../Backend/src/bovapp/api/home.py) | `/api/home` | Resumen único para la pantalla de inicio de Android |
| [preliminares.py](../Backend/src/bovapp/api/preliminares.py) | `/api/preliminares` | Preliminares de factura: datos del emisor, clientes de facturación, cálculo, generación (también desde el calendario), historial y PDF ([Preliminares de factura](16-preliminares-de-factura.md)) |

### 4.6 Arranque en producción

El contenedor ejecuta [entrypoint.sh](../Backend/entrypoint.sh), que:

1. Ejecuta `alembic upgrade head`. Si la migración falla, el script termina (`set -euo pipefail`) y el servidor no arranca, para no operar con un esquema desactualizado.
2. Ejecuta `uvicorn bovapp.main:app --host 0.0.0.0 --port 8000 --workers 2 --proxy-headers --forwarded-allow-ips='*'`.

En desarrollo, [docker-compose.yml](../docker-compose.yml) reemplaza el comando por `alembic upgrade head && uvicorn ... --reload` con un solo proceso. Con dos workers, cada proceso ejecuta su propio `lifespan`; las consecuencias se describen en la sección 8.3. Los detalles de la imagen y del despliegue se encuentran en [Despliegue y operación](12-despliegue-y-operacion.md).

---

## 5. Configuración: `config.py`

### 5.1 Mecanismo

[config.py](../Backend/src/bovapp/config.py) define la clase `Settings(BaseSettings)` con:

```python
model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")
```

- Cada campo se lee de la variable de entorno homónima en mayúsculas (pydantic-settings no distingue mayúsculas y minúsculas). Si no existe, se usa el valor por defecto del código.
- El archivo `.env` se busca en el directorio de trabajo del proceso. En la imagen de producción no existe, porque [.dockerignore](../Backend/.dockerignore) lo excluye, y las variables las inyecta la plataforma de despliegue. En desarrollo con Docker Compose el archivo `Backend/.env` se carga mediante `env_file`.
- `extra="ignore"` permite que el archivo `.env` contenga claves que no corresponden a ningún campo sin provocar errores de validación.
- `get_settings()` está decorada con `@lru_cache`, por lo que la configuración se lee una sola vez por proceso y se comparte como instancia única.

### 5.2 Variables de configuración

Los valores secretos se omiten. Donde el código trae un valor de desarrollo para una credencial, se indica como tal.

**Base de datos**

| Variable | Tipo | Valor por defecto | Propósito |
|---|---|---|---|
| `POSTGRES_HOST` | str | `localhost` | Host de PostgreSQL |
| `POSTGRES_PORT` | int | `5432` | Puerto de PostgreSQL |
| `POSTGRES_USER` | str | `bovapp` | Usuario de la base de datos |
| `POSTGRES_PASSWORD` | str | valor de desarrollo | Contraseña de la base de datos; debe definirse en cada entorno |
| `POSTGRES_DB` | str | `bovapp` | Nombre de la base de datos |

**Redis**

| Variable | Tipo | Valor por defecto | Propósito |
|---|---|---|---|
| `REDIS_HOST` | str | `localhost` | Declarada, sin uso en el código |
| `REDIS_PORT` | int | `6379` | Declarada, sin uso en el código |

**Aplicación**

| Variable | Tipo | Valor por defecto | Propósito |
|---|---|---|---|
| `APP_ENV` | str | `development` | Declarada, sin uso en el código |
| `APP_DEBUG` | bool | `True` | Activa `FastAPI(debug=...)` y el registro de SQL del motor (`echo`) |
| `APP_CORS_ORIGINS` | str | `http://localhost:5173` | Orígenes permitidos por CORS, separados por comas |

**Inteligencia artificial y voz**

| Variable | Tipo | Valor por defecto | Propósito |
|---|---|---|---|
| `OPENAI_API_KEY` | str | vacío | Credencial de OpenAI |
| `OPENAI_MODEL` | str | `gpt-5.4-mini` | Modelo por defecto del cliente OpenAI (clasificador de intención, formateador, insights del dashboard y OCR de PDF de facturas con texto) |
| `OPENAI_REASONING_EFFORT` | str | `high` | Se envía como `reasoning_effort` cuando la llamada usa el modelo por defecto y no indica un esfuerzo propio; vacío significa que no se envía. Valores admitidos según el comentario del código: `minimal`, `low`, `medium`, `high`, `xhigh` |
| `OPENAI_VISION_MODEL` | str | `gpt-4o` | Modelo de visión para el OCR de facturas y la lectura de imágenes adjuntas al chat |
| `DEEPSEEK_API_KEY` | str | vacío | Credencial de DeepSeek |
| `DEEPSEEK_MODEL` | str | `deepseek-v4-pro` | Modelo por defecto del cliente DeepSeek (agente del chat web y extracción de fechas de vencimiento) |
| `ELEVENLABS_API_KEY` | str | vacío | Credencial de ElevenLabs (STT y TTS) |
| `ELEVENLABS_VOICE_ID` | str | identificador de una voz | Voz usada en la síntesis |
| `ELEVENLABS_MODEL` | str | `eleven_turbo_v2_5` | Modelo de síntesis de voz |

**Autenticación**

| Variable | Tipo | Valor por defecto | Propósito |
|---|---|---|---|
| `AUTH_JWT_SECRET` | str | marcador de desarrollo | Clave de firma de los JWT; debe reemplazarse obligatoriamente fuera del entorno local |
| `AUTH_JWT_ALGORITHM` | str | `HS256` | Algoritmo de firma |
| `AUTH_ACCESS_TOKEN_MINUTES` | int | `480` | Vigencia del token de acceso (8 horas) |
| `AUTH_REFRESH_TOKEN_DAYS_SHORT` | int | `7` | Vigencia del token de renovación sin "mantener sesión" |
| `AUTH_REFRESH_TOKEN_DAYS_LONG` | int | `30` | Vigencia del token de renovación con "mantener sesión" |
| `AUTH_COOKIE_SECURE` | bool | `False` | Atributo `Secure` de las cookies; debe ser `true` bajo HTTPS |
| `AUTH_COOKIE_SAMESITE` | str | `lax` | Atributo `SameSite` de las cookies |
| `AUTH_COOKIE_DOMAIN` | str | vacío | Dominio de las cookies; vacío equivale al host actual |
| `BOOTSTRAP_ADMIN_EMAIL` | str | vacío | Correo del primer superadministrador (sección 4.2) |
| `BOOTSTRAP_ADMIN_PASSWORD` | str | vacío | Contraseña inicial del primer superadministrador |
| `BOOTSTRAP_ADMIN_DISPLAY_NAME` | str | `Admin` | Nombre visible del primer superadministrador |

**Almacenamiento de objetos**

| Variable | Tipo | Valor por defecto | Propósito |
|---|---|---|---|
| `STORAGE_BACKEND` | str | `local` | `local` (disco) o `r2` (Cloudflare R2 u otro servicio compatible con S3) |
| `STORAGE_LOCAL_BASE` | str | `/app/data` | Directorio base del backend local, sin barra final |
| `R2_ACCOUNT_ID` | str | vacío | Cuenta de Cloudflare; permite derivar el endpoint |
| `R2_ACCESS_KEY_ID` | str | vacío | Credencial de R2 |
| `R2_SECRET_ACCESS_KEY` | str | vacío | Credencial de R2 |
| `R2_BUCKET` | str | vacío | Nombre del bucket |
| `R2_ENDPOINT_URL` | str | vacío | Endpoint S3 explícito; tiene prioridad sobre el derivado |
| `R2_REGION` | str | `auto` | Región S3 |

**Facturas**

| Variable | Tipo | Valor por defecto | Propósito |
|---|---|---|---|
| `INVOICE_DRAFT_TTL_HOURS` | int | `6` | Antigüedad a partir de la cual se eliminan los borradores de factura no guardados |
| `INVOICE_DRAFT_CLEANUP_INTERVAL_MINUTES` | int | `60` | Frecuencia de la limpieza; cero o negativo la desactiva |

### 5.3 Propiedades derivadas

| Propiedad | Resultado | Uso |
|---|---|---|
| `database_url` | `postgresql+asyncpg://{user}:{password}@{host}:{port}/{db}` | Motor de la aplicación y [alembic/env.py](../Backend/alembic/env.py) |
| `database_url_sync` | URL con el dialecto `postgresql+psycopg2` | Sin uso; `psycopg2` no figura entre las dependencias |
| `cors_origins_list` | Lista de orígenes a partir de `APP_CORS_ORIGINS`, sin espacios ni elementos vacíos | Middleware CORS |
| `r2_endpoint` | `R2_ENDPOINT_URL` si existe; si no, `https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com`; si no, cadena vacía | Backend R2 |

No existe una variable `DATABASE_URL` para la aplicación: la URL se construye siempre a partir de las variables `POSTGRES_*`.

### 5.4 Parámetros fijos en el código

Algunos valores de operación no son configurables por entorno. Los más relevantes son:

| Parámetro | Valor | Ubicación |
|---|---|---|
| Intervalo del scheduler de notificaciones | 6 horas | `main.py` (`interval_hours=6`) |
| Ventana de aviso de vencimiento | 45 días | `EXPIRING_SOON_WINDOW_DAYS` en [notifications_scheduler.py](../Backend/src/bovapp/services/notifications_scheduler.py) |
| Documentos por usuario en cada pasada de extracción automática de vencimientos | 10 | `reconcile_all_users` en el mismo módulo |
| Modelo del agente en modo voz | `gpt-5-mini` con `reasoning_effort="minimal"` | [agent.py](../Backend/src/bovapp/services/agent.py) |
| Iteraciones máximas del agente e historial enviado | 12 iteraciones, 30 mensajes | `MAX_ITERATIONS`, `MAX_HISTORY_MESSAGES` en [agent.py](../Backend/src/bovapp/services/agent.py) |
| Tiempo máximo de espera de los clientes LLM | OpenAI 60 s, DeepSeek 120 s | [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py) |
| Modelo del OCR de PDF escaneados de la biblioteca | `gpt-4o` (no usa `OPENAI_VISION_MODEL`) | `ocr_pdf_with_vision` en [documents_storage.py](../Backend/src/bovapp/services/documents_storage.py) |
| Tiempo máximo de conversión con LibreOffice | 60 s | `_SOFFICE_TIMEOUT` en [document_previews.py](../Backend/src/bovapp/services/document_previews.py) |
| Workers de uvicorn en producción | 2 | [entrypoint.sh](../Backend/entrypoint.sh) |

Los límites de tamaño de archivo se listan en la sección 9.4.

### 5.5 Relación con `.env.example`

[.env.example](../Backend/.env.example) sirve como plantilla, pero no refleja por completo la clase `Settings`:

- No incluye `OPENAI_REASONING_EFFORT`, `OPENAI_VISION_MODEL`, `AUTH_JWT_ALGORITHM`, `AUTH_ACCESS_TOKEN_MINUTES`, `AUTH_REFRESH_TOKEN_DAYS_SHORT`, `AUTH_REFRESH_TOKEN_DAYS_LONG`, `AUTH_COOKIE_SAMESITE`, `AUTH_COOKIE_DOMAIN`, `INVOICE_DRAFT_TTL_HOURS` ni `INVOICE_DRAFT_CLEANUP_INTERVAL_MINUTES`.
- Propone valores de modelo (`OPENAI_MODEL=gpt-4o-mini`, `DEEPSEEK_MODEL=deepseek-chat`) y un `ELEVENLABS_VOICE_ID` distintos de los valores por defecto del código; si se copia la plantilla sin revisar, esos valores sustituyen a los del código. Además, como `OPENAI_REASONING_EFFORT` vale `high` por defecto y la plantilla no lo define, el cliente enviaría `reasoning_effort` a `gpt-4o-mini`, un modelo que, según el comentario de [config.py](../Backend/src/bovapp/config.py), no admite ese parámetro (no se verificó en ejecución).
- Uno de sus comentarios menciona Whisper, aunque la transcripción actual usa ElevenLabs.

---

## 6. Acceso a datos

### 6.1 Motor y fábrica de sesiones

[db.py](../Backend/src/bovapp/db.py) define tres elementos:

```python
engine = create_async_engine(settings.database_url, echo=settings.app_debug, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with SessionLocal() as session:
        yield session
```

- `pool_pre_ping=True` verifica cada conexión del pool antes de usarla, lo que evita errores tras cortes de la base de datos.
- `echo=settings.app_debug` registra todas las sentencias SQL cuando la depuración está activa.
- `expire_on_commit=False` mantiene cargados los atributos de los objetos después de `commit()`. En modo asíncrono, un acceso posterior a un atributo expirado dispararía una carga implícita que SQLAlchemy no permite fuera de un contexto `await`; con esta opción el endpoint puede devolver el objeto tras confirmar la transacción. Por el mismo motivo, las relaciones que se recorren al serializar (`Expense.bus_links`, `Document.bus_links`) se declaran con `lazy="selectin"`.

### 6.2 Uso de la sesión en endpoints

- Cada petición HTTP obtiene una sesión mediante la dependencia `db: AsyncSession = Depends(get_db)`. La sesión se cierra al finalizar la dependencia.
- No hay confirmación automática: cada endpoint que modifica datos llama explícitamente a `await db.commit()`. Tras crear o modificar un objeto, se suele llamar a `await db.refresh(obj)` para obtener los valores generados por la base de datos.
- Las violaciones de unicidad se capturan como `IntegrityError`, se revierte la sesión con `await db.rollback()` y se responde 409 (por ejemplo, placa o alias repetidos en [buses.py](../Backend/src/bovapp/api/buses.py), o registro diario duplicado en [records.py](../Backend/src/bovapp/api/records.py)).
- Cuando se necesita el identificador de una fila antes de confirmar (por ejemplo, para nombrar el archivo asociado), se usa `await db.flush()`.
- En los flujos de reclasificación entre Facturas y Documentos se usa `SELECT ... FOR UPDATE` (`with_for_update()` en [invoices.py](../Backend/src/bovapp/api/invoices.py) y [library.py](../Backend/src/bovapp/api/library.py)) para serializar reintentos concurrentes del mismo cliente: la segunda petición espera y después recibe 404 porque el recurso origen ya fue movido.

### 6.3 Ciclo de una petición de escritura

```mermaid
sequenceDiagram
    participant C as Cliente
    participant F as FastAPI
    participant D as Dependencias
    participant E as Endpoint
    participant S as AsyncSession
    participant P as PostgreSQL
    C->>F: PATCH /api/buses/7 con cookie o Bearer
    F->>D: require_csrf
    D-->>C: 403 si el token CSRF no coincide
    F->>D: get_db y get_current_user
    D->>S: abre una sesión con SessionLocal
    S->>P: carga el User del JWT
    D-->>C: 401 si no hay sesión válida
    F->>F: valida el cuerpo con Pydantic
    F-->>C: 422 si el cuerpo es inválido
    F->>E: invoca el endpoint
    E->>S: db.get Bus y compara user_id
    E-->>C: 404 si no existe o pertenece a otro usuario
    E->>S: aplica cambios y commit
    S->>P: UPDATE
    E-->>C: 200 con BusRead
    Note over F,S: get_db cierra la sesión al finalizar la dependencia
```

El diagrama simplifica el orden interno de FastAPI; lo relevante es que las dependencias de autenticación y CSRF se resuelven antes de ejecutar el cuerpo del endpoint. El diagrama no fija el instante exacto en que se cierra la sesión respecto del envío de la respuesta, que depende de la versión de FastAPI instalada ([pyproject.toml](../Backend/pyproject.toml) solo exige `fastapi>=0.115.0`).

### 6.4 Aislamiento por usuario

Casi todas las tablas de negocio tienen una columna `user_id` con clave foránea a `users.id` (`ON DELETE CASCADE`). Cada endpoint filtra por `user_id == current_user.id` y, cuando un recurso no existe o pertenece a otro usuario, responde 404 con mensajes como "Bus no encontrado". De esta forma no se revela la existencia de recursos ajenos. El patrón habitual es:

```python
bus = await db.get(Bus, bus_id)
if bus is None or bus.user_id != current_user.id:
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")
```

### 6.5 Sesiones fuera del ciclo de petición

| Contexto | Cómo obtiene la sesión |
|---|---|
| WebSocket de chat ([chat_ws.py](../Backend/src/bovapp/api/chat_ws.py)) | Abre una sesión breve con `SessionLocal()` para autenticar en el handshake y otra nueva por cada turno de conversación |
| WebSocket de transcripción ([stt_ws.py](../Backend/src/bovapp/api/stt_ws.py)) | Sesión breve para autenticar; el resto de la conexión no usa la base de datos |
| Tareas periódicas del `lifespan` | Cada pasada abre su propia sesión con `SessionLocal()` |
| Extracción de vencimiento en segundo plano | `schedule_expiry_extraction` abre su propia sesión dentro de la tarea |

Las WebSockets no pueden usar `Depends(get_db)` de la misma manera que las rutas HTTP, por lo que la autenticación se resuelve con `get_user_from_ws(ws, db)` de [services/auth.py](../Backend/src/bovapp/services/auth.py).

### 6.6 Migraciones

[alembic/env.py](../Backend/alembic/env.py) toma la URL de `get_settings().database_url`, usa `Base.metadata` como metadatos objetivo (importando `bovapp.models`, que registra todas las tablas) y ejecuta las migraciones en modo asíncrono con `async_engine_from_config(..., poolclass=pool.NullPool)`. [alembic.ini](../Backend/alembic.ini) define `prepend_sys_path = src`, lo que permite ejecutar Alembic desde `Backend/` sin instalar el paquete (aunque sí se requieren las dependencias). Las migraciones se aplican automáticamente en cada arranque. La cadena completa se documenta en [Modelo de datos](05-modelo-de-datos.md).

---

## 7. Servicios: paquete `services/`

El paquete contiene 32 módulos y el subpaquete [preliminares/](../Backend/src/bovapp/services/preliminares/), el núcleo puro del generador de preliminares de factura (sección 7.4). Se agrupan a continuación por área; los módulos del asistente Sia se describen en profundidad en [Asistente Sia](08-asistente-sia.md).

### 7.1 Infraestructura transversal

| Módulo | Responsabilidad | Elementos principales | Consumidores |
|---|---|---|---|
| [security.py](../Backend/src/bovapp/services/security.py) | Hash de contraseñas con bcrypt (passlib, 12 rondas), emisión y verificación de JWT de acceso y renovación, generación y verificación de tokens CSRF, parámetros de cookies | `hash_password`, `verify_password`, `create_access_token`, `create_refresh_token`, `decode_token`, `new_csrf_token`, `verify_csrf`, `cookie_kwargs_*`, `TokenError`; constantes `bov_access`, `bov_refresh`, `bov_csrf`, `X-CSRF-Token` | `api/auth.py`, `services/auth.py`, `main.py` |
| [auth.py](../Backend/src/bovapp/services/auth.py) | Dependencias de FastAPI para resolver el usuario actual (cookie `bov_access` o encabezado `Authorization: Bearer`) y exigir CSRF en mutaciones de clientes con cookies | `get_current_user_optional`, `get_current_user`, `require_superadmin`, `require_csrf`, `get_user_from_ws`; `DEFAULT_USER_ID` y `get_current_user_id` heredados | Todos los routers autenticados, `pipeline.py`, `tool_executor.py` |
| [timezone.py](../Backend/src/bovapp/services/timezone.py) | Fecha y hora de Lima; variables de fecha para los prompts | `LIMA_TZ`, `now_lima`, `today_lima`, `date_context` | Ver sección 11 |
| [object_storage.py](../Backend/src/bovapp/services/object_storage.py) | Abstracción del almacenamiento persistente con dos implementaciones: disco local y Cloudflare R2 | `put_bytes`, `put_file`, `get_bytes`, `stream`, `delete`, `exists`, `checkout`, `get_backend` | Servicios de almacenamiento, `api/business.py`, `main.py` |
| [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py) | Cliente HTTP único, compatible con la API Chat Completions, para OpenAI y DeepSeek; reintentos con espera exponencial ante errores transitorios | `LLMClient.chat`, `openai_client`, `deepseek_client`, `LLMError` | Módulos de IA, OCR e insights |


### 7.2 Dominio del negocio

| Módulo | Responsabilidad | Elementos principales | Consumidores |
|---|---|---|---|
| [payroll.py](../Backend/src/bovapp/services/payroll.py) | Liquidación semanal del chofer (lunes a sábado): días trabajados por sueldo diario, más viajes internos (ingresos extra) por monto por viaje, menos adelantos (gastos de categoría `adelanto_sueldo`). Valores por defecto de 90 y 15 soles cuando el bus no los tiene configurados; un valor 0 configurado se respeta | `week_bounds`, `compute_week`, `DEFAULT_SUELDO_DIARIO`, `DEFAULT_MONTO_POR_VIAJE` | `api/payroll.py` |
| [expense_queries.py](../Backend/src/bovapp/services/expense_queries.py) | Agregación de las partes de gastos compartidos entre buses (tabla `expense_buses`) por bus, por mes y por categoría | `shared_shares_by_bus`, `shared_shares_by_month`, `shared_shares_by_category` | `api/dashboard.py` |
| [excel_report.py](../Backend/src/bovapp/services/excel_report.py) | Generación del informe anual `.xlsm` sobre la plantilla del dueño, conservando fórmulas y macros; una hoja por mes | `generate_year_report` | `api/reports.py` |
| [invoices.py](../Backend/src/bovapp/services/invoices.py) | Comprobantes: almacenamiento del archivo, OCR (XML SUNAT sin IA, PDF con texto mediante un LLM, imágenes y PDF escaneados mediante visión), registro como gasto o ingreso y limpieza de borradores | `analyze_invoice`, `register_invoice_as_expense`, `register_invoice_as_income`, `cleanup_orphan_invoice_drafts`, `save_invoice_file`, `InvoiceProcessingError` | `api/invoices.py`, `api/library.py`, `tool_executor.py`, `main.py` |
| [reclassify.py](../Backend/src/bovapp/services/reclassify.py) | Funciones puras (sin base de datos ni E/S) para mover archivos entre Facturas y Documentos: nombres resultantes y compatibilidad de formato | `document_name_from_invoice`, `invoice_filename_from_document`, `is_invoice_compatible`, `invoice_display_name` | `api/invoices.py`, `api/library.py` |
| [notifications_scheduler.py](../Backend/src/bovapp/services/notifications_scheduler.py) | Reconciliación de avisos de vencimiento de documentos: calcula los avisos que deberían existir, crea los faltantes, actualiza los que cambiaron y elimina los obsoletos; respeta los avisos descartados | `reconcile_user_notifications`, `reconcile_all_users`, `notifications_scheduler_loop`, `EXPIRING_SOON_WINDOW_DAYS` | `main.py`, `api/notifications.py`, `tool_executor.py` |

Las reglas de negocio de cada cálculo (tarifas, totales, reparto de gastos, liquidación) se documentan en [Modelo de datos](05-modelo-de-datos.md) y [Referencia de la API](07-referencia-api.md).

### 7.3 Archivos y documentos

| Módulo | Responsabilidad | Elementos principales | Consumidores |
|---|---|---|---|
| [documents_storage.py](../Backend/src/bovapp/services/documents_storage.py) | Archivos de la biblioteca en el almacenamiento persistente, normalización de extensiones, extracción de texto al subir y OCR con visión de PDF escaneados (hasta 3 páginas) | `save_document_file`, `read_document_bytes`, `stream_document`, `delete_document_file`, `checkout_document_file`, `normalize_extension`, `extract_text_from_document`, `ocr_pdf_with_vision`, `DOCUMENT_MAX_BYTES` | `api/library.py`, `api/invoices.py`, `document_previews.py`, `document_expiry_extractor.py` |
| [document_previews.py](../Backend/src/bovapp/services/document_previews.py) | Vistas previas en PDF de documentos de Office mediante LibreOffice sin interfaz; el PDF se guarda en el almacenamiento para reutilizarlo | `ensure_preview_pdf`, `stream_preview_pdf`, `delete_preview_pdf`, `schedule_preview_generation`, `is_convertible` | `api/library.py`, `api/invoices.py` |
| [business_assets.py](../Backend/src/bovapp/services/business_assets.py) | Logotipo y hoja membretada del perfil del negocio en el almacenamiento persistente | `assets_key`, `read_business_asset`, `stream_business_asset`, `delete_business_asset`, `checkout_business_asset` | `api/business.py`, `documents.py`, `business_docs.py` |
| [pdf_uploads.py](../Backend/src/bovapp/services/pdf_uploads.py) | Archivos temporales adjuntados al chat (PDF, DOCX, PPTX, XLSX, XML e imágenes) con extracción de texto por página, diapositiva u hoja; el nombre del módulo es histórico | `save_upload`, `get_metadata`, `get_file_bytes`, `delete_upload`, `detect_file_type`, `UploadError` | `api/uploads.py`, `documents_storage.py`, `pipeline.py`, `tool_executor.py` |
| [generated_docs.py](../Backend/src/bovapp/services/generated_docs.py) | Caché temporal de archivos generados (PDF, PPTX, DOCX) identificados por un `download_id` | `save_generated`, `get_generated` | `api/documents.py`, `api/slide_previews.py`, `tool_executor.py` |
| [slide_previews.py](../Backend/src/bovapp/services/slide_previews.py) | Caché temporal de vistas previas de presentaciones (HTML por diapositiva) identificadas por un `preview_id` | `save_preview`, `rebuild_preview`, `get_preview` | `api/slide_previews.py`, `tool_executor.py` |

### 7.4 Generación de documentos

| Módulo | Responsabilidad | Elementos principales | Consumidores |
|---|---|---|---|
| [documents.py](../Backend/src/bovapp/services/documents.py) | Renderizado de diapositivas con plantillas Jinja2 y conversión a PDF o PPTX con Chromium sin interfaz (Playwright), python-pptx y pypdf; el modo PPTX editable carga la biblioteca `dom-to-pptx` desde un CDN, por lo que requiere acceso a internet en tiempo de ejecución | `render_slide_html`, `slides_to_pdf`, `slides_to_pptx`, `generate_document`, `load_manifest`, `DocumentRenderError` | `api/documents.py`, `api/slide_previews.py`, `prompts.py`, `tool_executor.py` |
| [business_docs.py](../Backend/src/bovapp/services/business_docs.py) | Documentos de negocio (contratos, cotizaciones, cartas) a partir de Markdown: DOCX editable con python-docx y PDF con LibreOffice o Playwright, aplicando la hoja membretada si existe | `generate_business_document`, `make_business_doc_filename`, `BusinessDocError` | `api/documents.py`, `tool_executor.py` |
| [preliminares/](../Backend/src/bovapp/services/preliminares/) (subpaquete) | Núcleo puro de las preliminares de factura, sin base de datos ni FastAPI: cálculo (IGV, detracción, neto, cuotas, vencimiento y monto en letras), descripción del servicio y PDF con PyMuPDF en dos formatos; incluye las fuentes Bitstream Vera con su licencia y una línea de comandos | `PreliminarEntrada`, `calcular`, `renderizar_pdf`, `comprobar_diagramacion`, `descripcion_servicio` | `preliminares_bovapp.py`, `api/preliminares.py` |
| [preliminares_bovapp.py](../Backend/src/bovapp/services/preliminares_bovapp.py) | Integración del núcleo con BovApp: datos del emisor, clientes de facturación, rango y monto desde el calendario, correlativo, historial, descarga temporal y la herramienta de Sia | `calcular_desde_calendario`, `resolver_rango`, `armar_entrada`, `generar_y_guardar`, `pdf_de_registro`, `herramienta_generar_preliminar`, `ErrorPreliminar` | `api/preliminares.py`, `api/documents.py`, `tool_executor.py` |

### 7.5 Asistente Sia e inteligencia artificial

| Módulo | Responsabilidad | Proveedor |
|---|---|---|
| [pipeline.py](../Backend/src/bovapp/services/pipeline.py) | Orquesta un turno de chat: clasificación de intención, agente y formateo; persiste mensajes y conversaciones | Según etapa |
| [intent.py](../Backend/src/bovapp/services/intent.py) | Clasifica el mensaje (charla o ejecución) y reformula la instrucción con fechas resueltas | OpenAI |
| [agent.py](../Backend/src/bovapp/services/agent.py) | Bucle de llamadas a herramientas; en modo voz ejecuta como vista previa las escrituras que admiten `dry_run` y verifica que se hayan registrado todos los montos mencionados | DeepSeek (web), OpenAI (voz) |
| [formatter.py](../Backend/src/bovapp/services/formatter.py) | Reescribe la respuesta del agente para el usuario (solo en el chat web) | OpenAI |
| [prompts.py](../Backend/src/bovapp/services/prompts.py) | Prompts de sistema del clasificador, del agente, del modo voz y del formateador | No aplica |
| [tool_schemas.py](../Backend/src/bovapp/services/tool_schemas.py) | Esquemas JSON de las herramientas (`TOOLS`) en formato de function calling | No aplica |
| [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py) | Implementación de las herramientas, tabla `TOOL_EXECUTORS` y punto único `execute_tool` con soporte de `dry_run` | OpenAI (visión de adjuntos) |
| [quick_completeness.py](../Backend/src/bovapp/services/quick_completeness.py) | Módulo puro que detecta montos dichos por voz y no registrados | No aplica |
| [stt.py](../Backend/src/bovapp/services/stt.py) | Transcripción de voz en tiempo real (WebSocket) y por lotes (REST) | ElevenLabs |
| [tts.py](../Backend/src/bovapp/services/tts.py) | Síntesis de voz y adaptación del texto para ser leído en voz alta | ElevenLabs |
| [dashboard_insights.py](../Backend/src/bovapp/services/dashboard_insights.py) | Análisis mensual, recomendaciones y pronóstico del dashboard, con caché en la tabla `dashboard_insight_cache` | OpenAI |
| [document_expiry_extractor.py](../Backend/src/bovapp/services/document_expiry_extractor.py) | Detección de la fecha de vencimiento dentro del texto de un documento; solo guarda la fecha con confianza alta o media y si el campo sigue vacío | DeepSeek (y OpenAI para OCR de PDF escaneados) |

Las credenciales de los proveedores nunca salen del backend: la transcripción en tiempo real, por ejemplo, se realiza mediante un WebSocket intermediario ([stt_ws.py](../Backend/src/bovapp/api/stt_ws.py)) para no exponer la clave de ElevenLabs en los clientes.

---

## 8. Tareas en segundo plano

### 8.1 Inventario

Todas las tareas se ejecutan con `asyncio.create_task` dentro del mismo proceso de uvicorn. No existe una cola de trabajos ni un proceso trabajador externo.

| Tarea | Disparador | Frecuencia | Qué hace | Módulo |
|---|---|---|---|---|
| `_invoice_draft_cleanup_loop` | `lifespan` | Al arrancar y luego cada `max(60, INVOICE_DRAFT_CLEANUP_INTERVAL_MINUTES * 60)` segundos | Llama a `cleanup_orphan_invoice_drafts`, que elimina las facturas con `guardada=False` cuya `created_at` supera `INVOICE_DRAFT_TTL_HOURS`, junto con su archivo | [main.py](../Backend/src/bovapp/main.py), [invoices.py](../Backend/src/bovapp/services/invoices.py) |
| `notifications_scheduler_loop` | `lifespan` | Al arrancar y luego cada 6 horas | Para cada usuario: primero `auto_extract_for_user` (hasta 10 documentos sin fecha de vencimiento), después `reconcile_user_notifications` | [notifications_scheduler.py](../Backend/src/bovapp/services/notifications_scheduler.py) |
| `schedule_preview_generation` | Subida, reemplazo o paso a Documentos de un archivo convertible (Office, OpenDocument, RTF o CSV, según `PDF_CONVERTIBLE_EXTS`) | Una vez por evento | Genera la vista previa PDF con LibreOffice y la guarda en el almacenamiento | [document_previews.py](../Backend/src/bovapp/services/document_previews.py) |
| `schedule_expiry_extraction` | Subida, reemplazo o paso a Documentos de un archivo sin fecha de vencimiento que tiene texto o es PDF | Una vez por evento | Ejecuta `try_auto_set_expiry` con una sesión propia | [document_expiry_extractor.py](../Backend/src/bovapp/services/document_expiry_extractor.py) |

Adicionalmente, el WebSocket de transcripción crea por cada conexión dos tareas concurrentes que trasladan audio y texto entre el cliente y ElevenLabs; terminan junto con la conexión.

### 8.2 Ciclo del scheduler de notificaciones

```mermaid
flowchart TD
    A["Inicio del bucle"] --> B["Abrir sesión con SessionLocal"]
    B --> C["Obtener todos los usuarios"]
    C --> D["auto_extract_for_user: hasta 10 documentos sin vencimiento"]
    D --> E["reconcile_user_notifications"]
    E --> F{"¿Quedan usuarios?"}
    F -->|"Sí"| D
    F -->|"No"| G["Registrar totales si hubo cambios"]
    G --> H["Esperar 6 horas"]
    H --> A
```

Los errores de un usuario se registran como advertencia y el ciclo continúa con el siguiente. Un error general del ciclo también se registra y el bucle sigue en la siguiente vuelta; solo `CancelledError` lo detiene.

### 8.3 Características y consideraciones

- **Tolerancia a fallos.** Las cuatro tareas capturan las excepciones, las registran con `logger.warning` y no interrumpen el servicio.
- **Sin persistencia.** Una tarea en curso se pierde si el proceso se reinicia. Las tareas periódicas se recuperan en el siguiente arranque, porque se ejecutan inmediatamente al iniciar. Los documentos que quedaron sin vista previa se procesan bajo demanda cuando alguien la solicita; los que quedaron sin fecha de vencimiento se retoman en la siguiente pasada del scheduler.
- **Cancelación.** En el apagado se cancelan las dos tareas periódicas; las tareas puntuales no se cancelan explícitamente.
- **Varios workers.** Con `--workers 2`, cada proceso ejecuta su propio `lifespan`, por lo que ambas tareas periódicas corren duplicadas. La reconciliación de notificaciones está protegida por el índice único parcial `uq_notifications_user_kind_doc_alive` y la limpieza de borradores es idempotente, pero el trabajo se realiza dos veces. El bloqueo por documento de `document_previews` (`_locks`, un diccionario de `asyncio.Lock` en memoria) solo evita conversiones simultáneas dentro de un mismo proceso. No se verificó en ejecución si estas duplicaciones producen efectos observables.
- **Redis.** Aunque figura en las dependencias, en la configuración y en Docker Compose, ningún módulo de `src/` importa `redis`: no se usa como cola ni como caché.

---

## 9. Almacenamiento de archivos

### 9.1 Almacenamiento persistente: `object_storage.py`

[object_storage.py](../Backend/src/bovapp/services/object_storage.py) ofrece una interfaz única de funciones asíncronas, con dos implementaciones seleccionadas por `STORAGE_BACKEND`:

| Aspecto | `_LocalDiskBackend` (`local`) | `_R2Backend` (`r2`) |
|---|---|---|
| Ubicación | `<STORAGE_LOCAL_BASE>/<key>` | Bucket S3 compatible (Cloudflare R2) mediante `aioboto3` |
| E/S | `asyncio.to_thread` para no bloquear el bucle de eventos | Cliente S3 asíncrono |
| Validación de claves | Rechaza claves con segmentos `..` (defensa contra recorrido de rutas) | No aplica |
| Objeto inexistente | `FileNotFoundError` | Los errores `NoSuchKey` o 404 se normalizan a `FileNotFoundError` |
| `checkout(key)` | Devuelve la ruta real del archivo, sin copia | Descarga a un archivo temporal y lo elimina al salir del contexto |
| Observación | `stream` lee todos los fragmentos en memoria antes de emitirlos | `delete` consulta `head_object` antes de borrar para informar si el objeto existía |

El backend se construye una sola vez (instancia única perezosa en `get_backend()`) y se inicializa en el `lifespan`. `checkout` existe para las herramientas externas que solo leen archivos del sistema de archivos local; en el código actual lo utiliza la conversión con LibreOffice de [document_previews.py](../Backend/src/bovapp/services/document_previews.py).

Distribución de claves en el almacenamiento:

| Dominio | Clave | Valor guardado en la base de datos |
|---|---|---|
| Documentos de la biblioteca | `documents/{user_id}/{document_id}.{ext}` | `Document.file_path = "{user_id}/{document_id}.{ext}"` |
| Vistas previas PDF de Office | `document_previews/{user_id}/{document_id}.pdf` | No se guarda; la clave se deriva del documento |
| Comprobantes | `invoices/{user_id}/{invoice_id}.{ext}` | `Invoice.file_path` |
| Logotipo | `business_assets/{user_id}/logo.{ext}` | `BusinessProfile.logo_path` |
| Hoja membretada | `business_assets/{user_id}/letterhead.{ext}` | `BusinessProfile.letterhead_path` y `letterhead_mime` |

La base de datos guarda la ruta relativa sin el prefijo de dominio; cada servicio antepone su prefijo al construir la clave (`_KEY_PREFIX` en los módulos de documentos, comprobantes y activos del negocio; `_PREVIEW_PREFIX` en las vistas previas). Estos archivos no tienen vencimiento automático.

### 9.2 Patrones de escritura, lectura y borrado

1. **Fila primero, archivo después.** Para nombrar el archivo con el identificador del registro, se crea la fila con `file_path=""`, se ejecuta `flush()` para obtener el `id`, se guarda el archivo y se asigna `file_path` (por ejemplo, en la subida de comprobantes de [invoices.py](../Backend/src/bovapp/api/invoices.py)).
2. **Lectura siempre a través del backend.** Los archivos persistentes se entregan con `StreamingResponse` y un encabezado `Cache-Control` privado: `max-age=300` para los originales de comprobantes y documentos, y `max-age=600` para las vistas previas PDF, el logotipo y la hoja membretada. Los comprobantes y documentos llevan además el encabezado `Content-Disposition` construido por `content_disposition()`. Los clientes nunca acceden directamente a R2.
3. **Orden del borrado físico.** No hay una regla única. El archivo se elimina después del `commit`, con registro de los fallos como advertencia (borrado de mejor esfuerzo), en el borrado de comprobantes (`DELETE /api/invoices/{invoice_id}`) y en los movimientos entre Facturas y Documentos. En cambio, el archivo anterior se elimina antes del `commit` al reemplazar la factura de un movimiento (`attach-to-*` y `link-to-*` con `replace=true`), al borrar un documento, al borrar una carpeta en cascada, al reemplazar un documento, al borrar el logotipo o la hoja membretada (o al reemplazarlos por un archivo de otra extensión) y en la limpieza periódica de borradores de facturas.
4. **Compensación ante fallos.** En la reclasificación entre Facturas y Documentos, si la transacción falla se revierte la sesión, se elimina el archivo recién copiado y se responde 502.

### 9.3 Almacenamiento temporal

Los tres primeros usos de la tabla emplean rutas fijas bajo `/tmp`, cuyos directorios se crean al importar el módulo correspondiente; los dos últimos crean archivos o directorios temporales por operación. En todos los casos el contenido se pierde con cada redespliegue del contenedor.

| Uso | Directorio | Vigencia | Limpieza | Módulo |
|---|---|---|---|---|
| Adjuntos del chat | `/tmp/bovapp_uploads` (archivo y metadatos JSON) | 1 hora | Purga de vencidos en cada subida | [pdf_uploads.py](../Backend/src/bovapp/services/pdf_uploads.py) |
| Documentos generados por Sia | `/tmp/bovapp_generated` | 24 horas | Purga de vencidos en cada guardado; si falta, la descarga intenta regenerarlo desde los mensajes guardados en la base de datos, lo que en el código actual solo cubre los documentos de negocio (`generate_business_document`) y las preliminares de factura (`generar_preliminar_factura`, que se vuelven a dibujar desde la tabla `preliminares_factura`); ver `_rebuild_from_tool_call` en [api/documents.py](../Backend/src/bovapp/api/documents.py) | [generated_docs.py](../Backend/src/bovapp/services/generated_docs.py) |
| Vistas previas de presentaciones | `/tmp/bovapp_slide_previews` | 24 horas | Purga de vencidos en cada guardado; si falta, se reconstruye desde los mensajes guardados en la base de datos | [slide_previews.py](../Backend/src/bovapp/services/slide_previews.py) |
| Conversión con LibreOffice | Directorios `bovapp_preview_*` y `soffice_profile_*` creados con `tempfile.mkdtemp(dir="/tmp")` | Una conversión | Se eliminan al terminar | [document_previews.py](../Backend/src/bovapp/services/document_previews.py) |
| Descarga desde R2 para `checkout` | Archivo `r2_checkout_*` en el directorio temporal del sistema | Un uso | Se elimina al salir del contexto | [object_storage.py](../Backend/src/bovapp/services/object_storage.py) |

Los identificadores temporales (`file_id`, `download_id`, `preview_id`) se generan con `uuid.uuid4().hex`.

### 9.4 Límites de tamaño

| Recurso | Límite | Constante |
|---|---|---|
| Comprobante | 15 MB | `INVOICE_MAX_BYTES` en [api/invoices.py](../Backend/src/bovapp/api/invoices.py) |
| Documento de la biblioteca | 15 MB | `DOCUMENT_MAX_BYTES` en [documents_storage.py](../Backend/src/bovapp/services/documents_storage.py) |
| Adjunto temporal del chat | 10 MB | `MAX_BYTES` en [pdf_uploads.py](../Backend/src/bovapp/services/pdf_uploads.py) |
| Audio para transcripción por lotes | 5 MB | `MAX_AUDIO_BYTES`, variable local de `transcribe_batch` en [stt_ws.py](../Backend/src/bovapp/api/stt_ws.py) |
| Logotipo | 2 MB | `MAX_LOGO_BYTES` en [api/business.py](../Backend/src/bovapp/api/business.py) |
| Hoja membretada | 5 MB | `MAX_LETTERHEAD_BYTES` en [api/business.py](../Backend/src/bovapp/api/business.py) |
| Texto para síntesis de voz | 2000 caracteres | `MAX_TEXT_LEN` en [api/tts.py](../Backend/src/bovapp/api/tts.py) |

Superar un límite de tamaño de archivo o de audio produce una respuesta 413. El límite de texto para síntesis de voz se valida con Pydantic (`max_length`) y produce 422.

---

## 10. Manejo de errores y códigos HTTP

### 10.1 Estrategia general

- Los errores de negocio se comunican lanzando `HTTPException` desde los routers, con el mensaje en español en el campo `detail`.
- Hay un solo manejador global de excepciones, en [main.py](../Backend/src/bovapp/main.py), para `sqlalchemy.exc.DBAPIError`. Si el error de PostgreSQL se debe a un dato que escribió el usuario, responde 422 y registra un aviso con la ruta, el error y la sentencia SQL, sin los valores: un texto más largo que su columna (SQLSTATE `22001`, la `StringDataRightTruncationError` de asyncpg) da `"Uno de los datos es demasiado largo para guardarse. Acórtalo e inténtalo de nuevo."`, y un texto con el carácter nulo U+0000 (SQLSTATE `22021`, `CharacterNotInRepertoireError`) da `"Uno de los datos tiene caracteres que no se pueden guardar. Revísalo e inténtalo de nuevo."`. Cualquier otro error de la base (o el mismo en un WebSocket) se vuelve a lanzar y sigue siendo un 500. La transacción a medias se deshace al cerrarse la sesión de `get_db`, antes de que actúe el manejador. Es una defensa de respaldo: cada ruta debe validar el largo de sus textos (`max_length` igual al de la columna).
- La validación de cuerpos, parámetros de ruta y parámetros de consulta la realiza FastAPI con Pydantic y responde 422 con el formato estándar (`detail` como lista de errores). El router de [business.py](../Backend/src/bovapp/api/business.py) usa en cambio la clase de ruta de [validacion.py](../Backend/src/bovapp/api/validacion.py) (`ruta_con_errores_en_espanol`), que convierte esos errores en un texto en español con el nombre del campo y, si es muy largo, el máximo.
- Los servicios lanzan excepciones propias que los routers traducen a códigos HTTP:

| Excepción | Origen | Traducción habitual |
|---|---|---|
| `TokenError` | [security.py](../Backend/src/bovapp/services/security.py) | 401 en la renovación de tokens; `None` (y luego 401) en la resolución del usuario |
| `InvoiceProcessingError` | [invoices.py](../Backend/src/bovapp/services/invoices.py) | 415 si el formato no es admitido; en la subida, si el OCR falla, la factura se guarda igual y se devuelve una advertencia |
| `DocumentRenderError` | [documents.py](../Backend/src/bovapp/services/documents.py) | 422 (datos o plantilla inválidos) |
| `UploadError` | [pdf_uploads.py](../Backend/src/bovapp/services/pdf_uploads.py) | 422 |
| `SttError` | [stt.py](../Backend/src/bovapp/services/stt.py) | 502 en `POST /api/stt/transcribe`; en el WebSocket de transcripción, mensaje `{"type": "error", ...}` y cierre con el código 1011 |
| `TtsError` | [tts.py](../Backend/src/bovapp/services/tts.py) | 503 en `POST /api/tts`; en el WebSocket de chat solo se registra y no se envía audio |
| `LLMError` | [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py) | Se maneja dentro del flujo de IA con respuestas de respaldo (ver [Asistente Sia](08-asistente-sia.md)) |
| `ValueError` | Servicios de facturas y pipeline | 400 al registrar una factura; mensaje de error en el WebSocket |
| `BusinessDocError` | [business_docs.py](../Backend/src/bovapp/services/business_docs.py) | En la herramienta del asistente se devuelve como `{"error": ...}`; al regenerar una descarga expirada se registra y el endpoint responde 404 |

### 10.2 Códigos de estado utilizados

| Código | Uso en el backend |
|---|---|
| 200 | Respuesta correcta de lectura o actualización |
| 201 | Creación de un recurso (`status_code=status.HTTP_201_CREATED`) |
| 204 | Borrados y operaciones sin cuerpo de respuesta (por ejemplo, cierre de sesión) |
| 400 | Solicitud inconsistente detectada por la aplicación: herramienta no admitida en `/api/voice/confirm`, página fuera de rango en adjuntos, ingreso extra sin bus, errores de registro de facturas |
| 401 | Sin sesión válida (`"Sesión inválida o expirada"`, con encabezado `WWW-Authenticate: Bearer`), credenciales inválidas o token de renovación inválido |
| 403 | Token CSRF inválido o ausente; operación reservada al superadministrador |
| 404 | Recurso inexistente o perteneciente a otro usuario; enlace público inexistente o revocado; archivo original ausente en el almacenamiento |
| 409 | Conflictos: unicidad (placa o alias, registro diario del mismo bus y fecha, correo de usuario), carpeta no vacía, comprobante ya vinculado, conflictos de reclasificación |
| 413 | Archivo o audio que supera el límite de tamaño |
| 415 | Tipo de archivo no admitido |
| 422 | Validación de Pydantic y validaciones de negocio (por ejemplo, rango de fechas invertido, reparto de un gasto compartido que no suma el monto, tarifa que no pertenece al bus); texto más largo que su columna que llegó a PostgreSQL (manejador global de `main.py`) |
| 500 | Excepción no controlada; además, `api/documents.py` y `api/slide_previews.py` responden explícitamente `"Falla interna: ..."` cuando falla la generación de archivos |
| 502 | Falla de un componente externo o de una conversión: transcripción por lotes, vista previa con LibreOffice, reclasificación que no pudo completarse |
| 503 | Servicio de síntesis de voz no disponible |

### 10.3 Errores estructurados

En los conflictos que el cliente debe resolver con una decisión del usuario, `detail` es un objeto con un campo `error` que identifica el caso, en lugar de un texto:

| `error` | Endpoint | Campos adicionales |
|---|---|---|
| `name_conflict` | `POST /api/library/documents` sin estrategia de conflicto | `message`, `existing_id`, `existing_name`, `existing_original_filename`, `existing_fecha_subida`, `suggested_name` |
| `linked_movement` | `POST /api/library/documents/from-invoice/{invoice_id}` con factura vinculada | `message`, `movement_kind`, `expense_id`, `extra_income_id`, `fecha`, `monto` |
| `duplicate` | `POST /api/library/documents/from-invoice/{invoice_id}` con el mismo archivo ya en Documentos | `message`, `existing_document_id`, `existing_name` |

Ejemplo de respuesta 409:

```json
{
  "detail": {
    "error": "name_conflict",
    "message": "Ya existe un documento llamado \"SOAT K1R\" en esta carpeta",
    "existing_id": 12,
    "existing_name": "SOAT K1R",
    "existing_original_filename": "soat.pdf",
    "existing_fecha_subida": "2026-09-20T15:04:11+00:00",
    "suggested_name": "SOAT K1R (1)"
  }
}
```

En la subida de comprobantes (`POST /api/invoices`) y al adjuntar un comprobante a un movimiento (`attach-to-*`), los duplicados exactos no se tratan como error: la respuesta, con el código 201 que declara el endpoint, incluye `invoice: null` y `duplicate_of` con el comprobante existente, y el cliente decide si reenviar con `force=true`.

### 10.4 Errores en WebSockets y herramientas del asistente

- **WebSockets.** En ambos WebSockets, sin usuario válido, la conexión se cierra con el código 1008 antes de aceptarla. En el WebSocket de chat, los errores de un turno se envían como mensajes `{"type": "error", "message": ...}` sin cerrar la conexión. Ante una excepción no controlada (y, en el de transcripción, también ante un `SttError`), se intenta enviar el error y cerrar con el código 1011.
- **Herramientas del asistente.** `execute_tool` en [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py) nunca lanza excepciones hacia el agente: devuelve un diccionario `{"error": "..."}` que el modelo de lenguaje interpreta. Cuando la herramienta se ejecuta desde `POST /api/voice/confirm`, ese error se traduce a 422.

### 10.5 Degradación controlada

Varias operaciones auxiliares fallan sin interrumpir la operación principal: el OCR de comprobantes (el archivo se guarda y se informa una advertencia), la generación de vistas previas (el cliente puede mostrar el texto extraído), la síntesis de voz en el chat (se entrega el texto sin audio) y las tareas en segundo plano (se registran y continúan).

---

## 11. Zona horaria

### 11.1 Motivación

El contenedor se ejecuta en UTC, mientras que el negocio opera en Lima (UTC-5, sin horario de verano). Si se usara `date.today()` del sistema, entre las 19:00 y las 24:00 hora de Lima el backend consideraría que ya es el día siguiente. Esto afectaría a "hoy" en el asistente, a los meses por defecto del dashboard, a los vencimientos y a los informes.

### 11.2 Módulo `timezone.py`

[timezone.py](../Backend/src/bovapp/services/timezone.py) expone:

| Elemento | Descripción |
|---|---|
| `LIMA_TZ` | `ZoneInfo("America/Lima")` |
| `now_lima()` | Fecha y hora actuales en Lima |
| `today_lima()` | Fecha actual en Lima; sustituye a `date.today()` |
| `date_context(today=None)` | Diccionario para los prompts: `today_iso`, `today_long` (por ejemplo, "lunes 28 de setiembre de 2026"), `yesterday_iso`, `month_name`, `year`, `month_start_iso`, `month_end_iso`. Los meses se escriben con la forma peruana "setiembre" |

La búsqueda en el código no encontró usos de `date.today()` en `src/`. `today_lima()` se utiliza en:

- [api/dashboard.py](../Backend/src/bovapp/api/dashboard.py): tendencia, proyección, caja chica y comparación interanual.
- [api/reports.py](../Backend/src/bovapp/api/reports.py): año por defecto de los informes.
- [api/tarifas.py](../Backend/src/bovapp/api/tarifas.py): tope de meses cubiertos en un cambio de tarifa indefinido.
- [api/library.py](../Backend/src/bovapp/api/library.py): filtro de documentos vencidos.
- [pipeline.py](../Backend/src/bovapp/services/pipeline.py), [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py), [prompts.py](../Backend/src/bovapp/services/prompts.py) (mediante `date_context`), [notifications_scheduler.py](../Backend/src/bovapp/services/notifications_scheduler.py), [document_expiry_extractor.py](../Backend/src/bovapp/services/document_expiry_extractor.py) y [dashboard_insights.py](../Backend/src/bovapp/services/dashboard_insights.py).

### 11.3 Convención de fechas y horas

| Tipo de dato | Convención |
|---|---|
| Fechas de negocio (`Date`: día trabajado, fecha de gasto, vencimiento) | Día calendario de Lima, sin hora |
| Marcas de tiempo de auditoría (`created_at`, `updated_at`, `last_login_at`, `last_message_at`) | `DateTime(timezone=True)`; los valores generados en Python usan `datetime.now(timezone.utc)` |
| Excepciones con fecha y hora sin zona | `shared_links` (`created_at`, `revoked_at`, `last_viewed_at`) y `dashboard_insight_cache`; `share.py` guarda UTC y elimina la zona con `replace(tzinfo=None)` |

### 11.4 Inconsistencias conocidas

- [api/home.py](../Backend/src/bovapp/api/home.py) define su propio `LIMA_TZ = ZoneInfo("America/Lima")` y calcula la fecha con `datetime.now(LIMA_TZ).date()` en lugar de reutilizar `today_lima()`. El resultado es equivalente, pero la constante está duplicada.
- [notifications_scheduler.py](../Backend/src/bovapp/services/notifications_scheduler.py), [tts.py](../Backend/src/bovapp/services/tts.py) y [agent.py](../Backend/src/bovapp/services/agent.py) escriben el noveno mes como "septiembre", mientras que [timezone.py](../Backend/src/bovapp/services/timezone.py) y [excel_report.py](../Backend/src/bovapp/services/excel_report.py) usan "setiembre".
- Según la documentación de Python, en Windows (fuera de Docker) el módulo estándar `zoneinfo` necesita el paquete `tzdata` para resolver `America/Lima`, porque el sistema no incluye la base de datos IANA. Ese paquete no está declarado en [pyproject.toml](../Backend/pyproject.toml); en un entorno nuevo debe instalarse aparte.

---

## 12. Convenciones del código

### 12.1 Idioma y nomenclatura

- Los identificadores del dominio están en español (`placa`, `tarifa_aplicada_id`, `fecha_vencimiento`, `monto_parte`) y los técnicos en inglés (`user_id`, `created_at`, `file_path`). Los nombres de módulos siguen el recurso que manejan (`records.py`, `extra_incomes.py`).
- Comentarios y docstrings se escriben en español; muchos docstrings hacen referencia a la fase del proyecto en que se introdujo la funcionalidad (por ejemplo, "Fase 10.4").
- Los mensajes destinados al usuario (campo `detail`, respuestas del asistente) se redactan en español con tratamiento de "tú"; una búsqueda de formas de voseo en `api/` y `services/` no encontró coincidencias. Algunos mensajes técnicos mezclan términos en inglés (por ejemplo, "User no existe" en [api/auth.py](../Backend/src/bovapp/api/auth.py)).
- Las funciones auxiliares internas llevan prefijo de guion bajo (`_resolve_bus`, `_monthly_totals`).

### 12.2 Estilo de Python

- Anotaciones de tipo en las firmas de las funciones; `from __future__ import annotations` en 28 de los 32 módulos de servicios (y en todos los del subpaquete `preliminares/` salvo `__init__.py` y `__main__.py`).
- Las dependencias de FastAPI combinan dos estilos: `current_user: Annotated[User, Depends(get_current_user)]` para el usuario y `db: AsyncSession = Depends(get_db)` para la sesión.
- Linter Ruff configurado en [pyproject.toml](../Backend/pyproject.toml): `line-length = 100`, `target-version = "py312"` y reglas `E`, `F`, `I`, `B`, `UP` y `SIM`. No hay configuración de mypy ni ganchos de pre-commit.
- Muchas capturas amplias de excepciones intencionales se marcan con `# noqa: BLE001`, aunque no todas lo llevan. El marcador es documental: el grupo de reglas `BLE` no está activado en la configuración de Ruff.

### 12.3 Convenciones de routers y esquemas

- Cada módulo de `api/` declara `router = APIRouter()` sin prefijo; la colección se expone en la ruta `""` y los elementos en `"/{id}"`.
- La mayoría de los endpoints que devuelven JSON declaran `response_model` (algunos auxiliares devuelven un diccionario sin esquema, como `GET /api/library/folders/{folder_id}/summary`); los que devuelven archivos o HTML usan `StreamingResponse`, `Response` o `HTMLResponse`. Todos los `DELETE` declaran `status_code=204` y la mayoría de las creaciones declaran 201; una excepción es `POST /api/share`, que crea el enlace y responde con el 200 por defecto.
- Las mutaciones (`POST`, `PUT`, `PATCH`, `DELETE`) declaran `dependencies=[Depends(require_csrf)]`. Las únicas mutaciones sin esta dependencia son `login`, `refresh`, `logout`, `login-mobile` y `refresh-mobile` de `/api/auth`, `POST /api/voice/confirm` y `POST /api/stt/transcribe`. `require_csrf` omite la comprobación cuando la petición trae `Authorization: Bearer`, que es el caso de la aplicación Android.
- Esquemas con el patrón `XBase`, `XCreate(XBase)`, `XUpdate` (todos los campos opcionales) y `XRead(XBase)` con `id` y `ConfigDict(from_attributes=True)` cuando se construye desde el ORM. Las actualizaciones parciales se aplican con `payload.model_dump(exclude_unset=True)`, lo que distingue un campo omitido de un `null` explícito.

### 12.4 Datos monetarios y enumeraciones

- Los montos usan `Decimal` en Python y `Numeric(10, 2)` en la base de datos (`Numeric(12, 2)` en el total de comprobantes). En la entrada se validan con `Field(gt=0, max_digits=10, decimal_places=2)` o `ge=0` según el caso. La moneda implícita es el sol peruano.
- Las enumeraciones heredan de `(str, enum.Enum)`. PostgreSQL almacena el nombre del miembro en mayúsculas (por ejemplo, `COMBUSTIBLE`), mientras que la API expone el valor en minúsculas (`combustible`).
- El campo `created_by` de registros diarios, gastos e ingresos extra toma los valores `"manual"` (por defecto), `"chat"` (herramientas del asistente) y `"factura"` (registro desde un comprobante).

### 12.5 Testabilidad

La lógica que admite pruebas sin base de datos se aísla en módulos puros que solo usan la biblioteca estándar ([quick_completeness.py](../Backend/src/bovapp/services/quick_completeness.py), [reclassify.py](../Backend/src/bovapp/services/reclassify.py)). Las pruebas están en [Backend/tests](../Backend/tests/) y se ejecutan con pytest (`asyncio_mode = "auto"`). La carpeta [Backend/scripts](../Backend/scripts/) contiene scripts manuales históricos que no forman parte de la suite. El detalle se encuentra en [Pruebas y aseguramiento de la calidad](13-pruebas-y-calidad.md).

---

## 13. Observaciones técnicas

Se listan aquí los aspectos de la implementación del backend que un desarrollador debe conocer. Su análisis y priorización se encuentran en [Decisiones técnicas, limitaciones y trabajo futuro](14-decisiones-y-limitaciones.md).

| Observación | Detalle |
|---|---|
| Configuración sin uso | `REDIS_HOST`, `REDIS_PORT`, `APP_ENV` y `database_url_sync` no se usan; la dependencia `redis` no se importa |
| Depuración activa por defecto | `APP_DEBUG` vale `True` si no se define, lo que activa trazas en las respuestas 500 y el registro de SQL |
| Tareas duplicadas con varios workers | Cada worker ejecuta el `lifespan` y sus tareas periódicas (sección 8.3) |
| Capas no estrictas | Lógica de dominio en routers y servicios que importan funciones privadas de `api/` (sección 3.3) |
| Parámetros fijos | Intervalo del scheduler, modelo del agente de voz y modelo del OCR de la biblioteca no son configurables (sección 5.4) |
| Rutas temporales fijas | Las rutas `/tmp/...` asumen un sistema tipo Unix |
| Código heredado | `DEFAULT_USER_ID` y `get_current_user_id` de la transición a multiusuario siguen presentes; `DEFAULT_USER_ID` se usa como valor de respaldo en `pipeline.py` y `execute_tool` cuando no se recibe un usuario |
| Docstrings desactualizados | `slide_previews.py` indica una vigencia de 1 hora (el código usa 24 horas); `invoices.py` indica la ruta `/app/data/invoices/...` (hoy depende del backend de almacenamiento); el docstring del módulo `excel_report.py` describe la tarifa base del mes (celda N7) como "la más común" (el código usa la tarifa oficial del mes y, si no existe, la vigente al último día del mes); `llm_clients.py` menciona un método `chat_stream()` previsto que no se implementó; `formatter.py` se refiere a la síntesis de voz como funcionalidad futura |

---

## 14. Cómo agregar un endpoint nuevo

El procedimiento siguiente reproduce las convenciones del código. Como ejemplo se usa un recurso hipotético de mantenimientos programados (`/api/mantenimientos`), que **no existe en el código actual**.

### 14.1 Pasos

```mermaid
flowchart LR
    A["Paso 1: modelo ORM"] --> B["Paso 2: migración Alembic"]
    B --> C["Paso 3: esquemas Pydantic"]
    C --> D["Paso 4: servicio si la lógica se reutiliza"]
    D --> E["Paso 5: router en api/"]
    E --> F["Paso 6: registro en main.py"]
    F --> G["Paso 7: herramienta de Sia, opcional"]
    G --> H["Paso 8: clientes web y Android"]
    H --> I["Paso 9: pruebas"]
```

**1. Modelo ORM** (solo si se necesita una tabla nueva). Crear `models/mantenimiento.py` heredando de `Base` y `TimestampMixin`, con `user_id` indexado y `ON DELETE CASCADE`, siguiendo el modelo de [monthly_rate.py](../Backend/src/bovapp/models/monthly_rate.py). Exportar la clase en [models/\_\_init\_\_.py](../Backend/src/bovapp/models/__init__.py) para que Alembic la detecte.

```python
from datetime import date
from uuid import UUID

from sqlalchemy import Date, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column

from bovapp.models.base import Base, TimestampMixin


class Mantenimiento(Base, TimestampMixin):
    __tablename__ = "mantenimientos"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    bus_id: Mapped[int] = mapped_column(
        ForeignKey("buses.id", ondelete="CASCADE"), index=True, nullable=False,
    )
    fecha: Mapped[date] = mapped_column(Date, nullable=False)
    descripcion: Mapped[str] = mapped_column(Text, nullable=False)
```

**2. Migración.** Desde `Backend/` y con la base de datos accesible, generar la revisión con `alembic revision --autogenerate -m "add mantenimientos"` y revisarla a mano antes de confirmarla, descartando cualquier operación ajena al cambio que la generación automática pudiera proponer. Solo las cinco primeras migraciones de la cadena conservan el marcador de generación automática de Alembic; las demás se escribieron manualmente. Las convenciones de las migraciones existentes son: los tipos `ENUM` se crean con `postgresql.ENUM(..., create_type=False)` y `.create(..., checkfirst=True)` usando los nombres en mayúsculas; los valores nuevos de un `ENUM` se agregan con `ADD VALUE IF NOT EXISTS` dentro de `autocommit_block()`; las columnas `NOT NULL` que se agregan a tablas con datos llevan `server_default`. La migración se aplicará automáticamente en el siguiente arranque del contenedor.

**3. Esquemas.** Crear `schemas/mantenimiento.py` con `MantenimientoBase`, `MantenimientoCreate`, `MantenimientoUpdate` (campos opcionales) y `MantenimientoRead` (con `id` y `ConfigDict(from_attributes=True)`), siguiendo [schemas/bus.py](../Backend/src/bovapp/schemas/bus.py).

**4. Servicio.** Si la lógica la usarán varios routers o una herramienta del asistente, ubicarla en `services/mantenimientos.py`, con funciones que reciban `db: AsyncSession` y `user_id` explícitos, al estilo de `compute_week` en [payroll.py](../Backend/src/bovapp/services/payroll.py). Si la lógica es trivial, puede quedar en el router. Para "hoy" debe usarse `today_lima()`.

**5. Router.** Crear `api/mantenimientos.py`:

```python
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.db import get_db
from bovapp.models import Bus, Mantenimiento, User
from bovapp.schemas.mantenimiento import MantenimientoCreate, MantenimientoRead
from bovapp.services.auth import get_current_user, require_csrf

router = APIRouter()


@router.get("", response_model=list[MantenimientoRead])
async def list_mantenimientos(
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> list[Mantenimiento]:
    result = await db.execute(
        select(Mantenimiento)
        .where(Mantenimiento.user_id == current_user.id)
        .order_by(Mantenimiento.fecha.desc())
    )
    return list(result.scalars().all())


@router.post(
    "",
    response_model=MantenimientoRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def create_mantenimiento(
    payload: MantenimientoCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Mantenimiento:
    bus = await db.get(Bus, payload.bus_id)
    if bus is None or bus.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")
    item = Mantenimiento(user_id=current_user.id, **payload.model_dump())
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item
```

Puntos de control del router: autenticación con `get_current_user` en todos los endpoints; `require_csrf` en todas las mutaciones; filtro por `user_id` en las consultas; respuesta 404 ante recursos ajenos; `commit` explícito; conversión de `IntegrityError` en 409 si la tabla tiene restricciones de unicidad; mensajes en español neutro.

**6. Registro.** En [main.py](../Backend/src/bovapp/main.py), agregar el módulo a la importación de `bovapp.api` y registrarlo:

```python
app.include_router(mantenimientos.router, prefix="/api/mantenimientos", tags=["mantenimientos"])
```

**7. Herramienta del asistente** (opcional). Si Sia debe consultar o registrar el recurso, declarar el esquema en `TOOLS` de [tool_schemas.py](../Backend/src/bovapp/services/tool_schemas.py), implementar la función en [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py) y registrarla en `TOOL_EXECUTORS`. Si la herramienta escribe datos y debe estar disponible por voz, su función debe aceptar el argumento `dry_run` y registrarse en `_DRY_RUN_AWARE_TOOLS` (definido en [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py); ese mismo conjunto es la lista blanca de `POST /api/voice/confirm`) y en `_QUICK_MODE_TOOL_NAMES` de [agent.py](../Backend/src/bovapp/services/agent.py). El procedimiento completo se describe en [Asistente Sia](08-asistente-sia.md).

**8. Clientes.** Agregar las llamadas y tipos en el frontend web ([Documentación técnica del frontend web](09-frontend-web.md)) y en la aplicación Android ([Documentación técnica de la app Android](10-app-android.md)).

**9. Pruebas.** Extraer la lógica no trivial a funciones puras y cubrirlas en `Backend/tests/` ([Pruebas y aseguramiento de la calidad](13-pruebas-y-calidad.md)). El endpoint queda documentado automáticamente en `/docs`; debe añadirse además a la [Referencia de la API](07-referencia-api.md).

### 14.2 Lista de verificación

| Verificación | Motivo |
|---|---|
| El modelo está exportado en `models/__init__.py` | Alembic solo detecta las tablas registradas en `Base.metadata` |
| La migración se revisó a mano | La generación automática no conoce las convenciones de enumeraciones, valores por defecto ni índices parciales |
| Todas las consultas filtran por `user_id` | Aislamiento de datos entre usuarios |
| Las mutaciones declaran `require_csrf` | Protección del cliente web basado en cookies |
| Los montos usan `Decimal` y `Numeric(10, 2)` | Precisión monetaria |
| Las fechas de negocio usan `today_lima()` | El contenedor se ejecuta en UTC |
| Los archivos se guardan mediante `object_storage` con prefijo de dominio | Portabilidad entre disco local y R2 |
| Los mensajes de error están en español neutro con "tú" | Coherencia con la interfaz |
