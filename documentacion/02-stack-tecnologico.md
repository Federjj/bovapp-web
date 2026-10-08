# Stack tecnológico

**Proyecto:** BovApp, sistema de gestión de flota de buses con asistente de voz
**Autor:** Fabricio Obando Gamboa
**Versión del documento:** 1.0, septiembre de 2026

---

## 1. Alcance y convenciones

Este documento enumera las tecnologías que componen BovApp, con sus versiones reales y una justificación breve de cada elección. Cubre las tres piezas del sistema: el backend (API única), el frontend web y la aplicación Android, además de la base de datos, el almacenamiento de archivos, los servicios externos de inteligencia artificial y la infraestructura de despliegue.

Criterios aplicados:

- Las versiones se tomaron de los archivos de manifiesto de cada proyecto. Cada tecnología enlaza al archivo donde se declara.
- Las justificaciones provienen de comentarios del código, docstrings o mensajes de commit. Cuando el repositorio no documenta el motivo de una elección, solo se describe el uso observado.
- La descripción corresponde al estado del código al 28 de septiembre de 2026 (rama `main`, último commit `2bd46bf` del 13 de septiembre de 2026, más cambios aún no confirmados en el árbol de trabajo). Ninguno de esos cambios pendientes modifica versiones de dependencias.
- El detalle funcional de cada capa se trata en otros documentos: [Arquitectura del sistema](03-arquitectura.md), [Backend](06-backend.md), [Asistente Sia](08-asistente-sia.md), [Frontend web](09-frontend-web.md), [App Android](10-app-android.md) y [Despliegue y operación](12-despliegue-y-operacion.md).

Sobre la precisión de las versiones:

| Pieza | Cómo se fijan las versiones | Consecuencia |
|---|---|---|
| Backend | [pyproject.toml](../Backend/pyproject.toml) declara versiones mínimas (`>=`). No existe archivo de bloqueo (`uv.lock`, `requirements.txt` ni similar). | La versión exacta instalada depende del momento en que se construye la imagen Docker. |
| Frontend web | [package.json](../Frontend/package.json) declara rangos (`^`); [package-lock.json](../Frontend/package-lock.json) fija la versión resuelta. | Las instalaciones son reproducibles. En este documento se indican ambos valores. |
| App Android | Catálogo [libs.versions.toml](../Bovapp/gradle/libs.versions.toml) con versiones exactas, más CameraX fijada directamente en [app/build.gradle.kts](../Bovapp/app/build.gradle.kts). | Las versiones de las dependencias quedan fijadas; las librerías de Compose sin versión propia las resuelve el BOM. |

---

## 2. Visión general

| Capa | Tecnología principal | Versión | Fuente |
|---|---|---|---|
| Backend | Python con FastAPI | Python >= 3.12 (imagen `python:3.12-slim`); FastAPI >= 0.115.0 | [pyproject.toml](../Backend/pyproject.toml), [Dockerfile](../Backend/Dockerfile) |
| Base de datos | PostgreSQL | `postgres:16-alpine` en desarrollo; la versión de producción no figura en el repositorio | [docker-compose.yml](../docker-compose.yml) |
| Almacenamiento de archivos | Cloudflare R2 (API compatible con S3) o disco local | aioboto3 >= 13.2.0 | [object_storage.py](../Backend/src/bovapp/services/object_storage.py) |
| Frontend web | React, TypeScript y Vite | React 18.3.1, TypeScript 5.9.3, Vite 5.4.21 (versiones resueltas) | [package.json](../Frontend/package.json), [package-lock.json](../Frontend/package-lock.json) |
| App Android | Kotlin con Jetpack Compose | Kotlin 2.1.20, Compose BOM 2024.12.01 | [libs.versions.toml](../Bovapp/gradle/libs.versions.toml) |
| IA conversacional | OpenAI y DeepSeek | Ver sección 4 | [config.py](../Backend/src/bovapp/config.py), [agent.py](../Backend/src/bovapp/services/agent.py) |
| Voz | ElevenLabs (STT Scribe y TTS) | `scribe_v2_realtime`, `scribe_v2`, `eleven_turbo_v2_5` | [stt.py](../Backend/src/bovapp/services/stt.py), [tts.py](../Backend/src/bovapp/services/tts.py) |
| Hosting | Railway (backend, según comentarios del código) y Vercel (web) | No aplica | [Dockerfile](../Backend/Dockerfile), [vercel.json](../Frontend/vercel.json) |

El siguiente diagrama resume cómo se conectan las tecnologías en producción:

```mermaid
flowchart LR
    WEB["Navegador: SPA React en Vercel"] -->|"HTTPS /api con rewrite de Vercel"| API["Backend FastAPI en contenedor Docker, api.example.com"]
    WEB -->|"WebSocket directo a VITE_API_URL"| API
    MOVIL["App Android Kotlin y Compose"] -->|"HTTPS y WSS"| API
    API --> PG[("PostgreSQL")]
    API --> R2["Cloudflare R2"]
    API --> OAI["OpenAI"]
    API --> DS["DeepSeek"]
    API --> EL["ElevenLabs"]
    API --> BIN["Chromium headless y LibreOffice dentro del contenedor"]
```

---

## 3. Backend

### 3.1 Lenguaje, empaquetado y ejecución

| Elemento | Valor | Fuente |
|---|---|---|
| Lenguaje | Python, `requires-python = ">=3.12"` | [pyproject.toml](../Backend/pyproject.toml) |
| Paquete | `bovapp` versión `0.1.0`, estructura `src/` (`packages = ["src/bovapp"]`) | [pyproject.toml](../Backend/pyproject.toml) |
| Sistema de construcción | `hatchling` | [pyproject.toml](../Backend/pyproject.toml) |
| Imagen base | `python:3.12-slim` | [Dockerfile](../Backend/Dockerfile) |
| Instalador de dependencias en la imagen | `uv` 0.5.11 (copiado de `ghcr.io/astral-sh/uv:0.5.11`), `uv pip install --system -e .` | [Dockerfile](../Backend/Dockerfile) |
| Servidor ASGI | `uvicorn[standard]` >= 0.32.0; 2 workers en producción, 1 worker con `--reload` en desarrollo | [entrypoint.sh](../Backend/entrypoint.sh), [docker-compose.yml](../docker-compose.yml) |
| Zona horaria de negocio | `zoneinfo.ZoneInfo("America/Lima")` de la biblioteca estándar | [timezone.py](../Backend/src/bovapp/services/timezone.py) |

Justificación: el comentario del `Dockerfile` indica que dos workers de uvicorn son el punto de equilibrio para el plan Hobby de Railway. La imagen solo instala las dependencias de ejecución (sin el extra `dev`).

Observación: `ZoneInfo` toma los datos de zonas horarias del sistema operativo o, si no existen, del paquete `tzdata` de PyPI, que no está declarado en `pyproject.toml`. No se verificó que la imagen construida incluya esa base de datos. Una ejecución nativa en Windows, que no trae la base IANA, necesitaría instalar `tzdata`.

### 3.2 Framework web, validación y configuración

| Paquete | Versión mínima | Uso en BovApp |
|---|---|---|
| fastapi | 0.115.0 | 27 routers registrados bajo `/api` en [main.py](../Backend/src/bovapp/main.py), incluidos dos WebSocket: `/api/chat/ws` y `/api/stt/ws`. |
| pydantic | 2.10.0 | Esquemas de entrada y salida de la API (`schemas/`). |
| pydantic-settings | 2.6.0 | Clase `Settings` que lee variables de entorno y `.env` ([config.py](../Backend/src/bovapp/config.py)). |
| python-multipart | 0.0.20 | Subida de archivos (facturas, documentos, logo y membrete de la empresa, audio y adjuntos del chat). |
| websockets | 13.0 | Cliente WebSocket hacia ElevenLabs para la transcripción en tiempo real ([stt.py](../Backend/src/bovapp/services/stt.py), [stt_ws.py](../Backend/src/bovapp/api/stt_ws.py)). |

Justificación observada en el código: el backend es asíncrono (motor SQLAlchemy asíncrono, cliente `httpx` asíncrono y WebSocket nativos), y las operaciones bloqueantes, como la conversión con LibreOffice, se ejecutan en un pool de hilos o como subproceso asíncrono. Esto permite atender llamadas a proveedores de IA que pueden tardar decenas de segundos (el cliente de DeepSeek tiene un tiempo límite de 120 s) sin bloquear el proceso. Además, FastAPI ofrece soporte nativo de WebSocket, que usan el chat y la transcripción de voz.

### 3.3 Persistencia relacional

| Componente | Versión | Uso |
|---|---|---|
| SQLAlchemy (extra `asyncio`) | >= 2.0.36 | ORM tipado (`Mapped`, `mapped_column`). Motor `create_async_engine` con `pool_pre_ping=True` ([db.py](../Backend/src/bovapp/db.py)). |
| asyncpg | >= 0.30.0 | Driver asíncrono de PostgreSQL (URL `postgresql+asyncpg://`). |
| Alembic | >= 1.14.0 | 21 migraciones lineales, con `e8c2f4a6b971` (cuenta bancaria del perfil del negocio de hasta 120 caracteres, sobre `b6d4f2a8c913` de las preliminares de factura) como revisión más reciente. Se aplican automáticamente en cada arranque del contenedor. |
| PostgreSQL | `postgres:16-alpine` (desarrollo) | Motor de base de datos. |

Justificación: el modelo de datos usa características propias de PostgreSQL, lo que lo convierte en una dependencia firme y no intercambiable. Entre ellas: columnas `UUID`, `JSONB` (caché de análisis del dashboard), tipos `ENUM` nativos y un índice parcial (`postgresql_where`) en la migración de notificaciones. El `entrypoint.sh` ejecuta `alembic upgrade head` antes de iniciar el servidor y, si la migración falla, no arranca. Según su comentario, "un schema desactualizado puede corromper datos". El detalle de tablas y migraciones se encuentra en [Modelo de datos](05-modelo-de-datos.md).

### 3.4 Autenticación y criptografía

| Paquete | Versión | Uso |
|---|---|---|
| passlib (extra `bcrypt`) | >= 1.7.4 | `CryptContext` con esquema bcrypt y 12 rondas ([security.py](../Backend/src/bovapp/services/security.py)). |
| bcrypt | >= 4.0, < 5.0 | Versión acotada. El comentario de `pyproject.toml` indica que bcrypt 5.x rompe passlib 1.7. |
| PyJWT | >= 2.10.0 | Tokens JWT firmados con HS256. Por defecto, el token de acceso dura 480 minutos y el de refresco 7 o 30 días. |
| email-validator | >= 2.2.0 | Validación `EmailStr` en los modelos Pydantic de [auth.py](../Backend/src/bovapp/api/auth.py). |

El diseño de sesión (cookies httpOnly y CSRF en la web, Bearer en Android) se explica en [Documentación técnica del backend](06-backend.md).

### 3.5 Clientes de servicios externos

| Paquete | Versión | Uso |
|---|---|---|
| httpx | >= 0.28.0 | Llamadas REST a OpenAI, DeepSeek y ElevenLabs (STT por lotes y TTS). |
| websockets | >= 13.0 | Sesión de transcripción en tiempo real con ElevenLabs. |
| aioboto3 | >= 13.2.0 | Acceso asíncrono a Cloudflare R2 mediante la API S3. Se importa de forma diferida y solo cuando `STORAGE_BACKEND=r2`. |
| boto3 | >= 1.35.0 | Declarado junto a aioboto3. El código importa directamente solo `aioboto3`. |

Justificación:

- No se usan los SDK oficiales de OpenAI ni de ElevenLabs. Según el docstring de [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py), OpenAI y DeepSeek "exponen la misma API (chat completions con function calling)". Por eso basta un único cliente `LLMClient` parametrizado con `base_url`, clave y modelo.
- Para R2, el comentario de `pyproject.toml` explica que R2 expone una API compatible con S3, por lo que el SDK de AWS funciona con solo cambiar el `endpoint_url`.

### 3.6 Generación de documentos y procesamiento de archivos

| Componente | Versión | Uso |
|---|---|---|
| Jinja2 | >= 3.1.0 | Plantillas HTML de diapositivas (`Backend/templates/slides/`, 15 plantillas `.html.j2` descritas en `manifest.json`), renderizadas en [documents.py](../Backend/src/bovapp/services/documents.py). |
| Playwright (Chromium headless) | >= 1.40.0; la imagen ejecuta `playwright install chromium` | Conversión de HTML a PDF de diapositivas, captura PNG de cada diapositiva para el PPTX visual, PDF de documentos de negocio con hoja membretada en PDF y exportación PPTX editable. |
| pypdf | >= 5.0.0 | Unión de los PDF por diapositiva y superposición de la hoja membretada. |
| PyMuPDF (`fitz`) | >= 1.24.0 | Extracción de texto y rasterización de PDF (OCR de facturas, adjuntos del chat y documentos) y dibujo del PDF de las preliminares de factura ([services/preliminares/](../Backend/src/bovapp/services/preliminares/)), que importa el módulo como `pymupdf`. |
| python-pptx | >= 1.0.0 | PPTX en modo visual y lectura de adjuntos PPTX. |
| python-docx | >= 1.1.0 | DOCX editable de documentos de negocio y lectura de adjuntos DOCX. |
| markdown | >= 3.7.0 | Conversión de Markdown a HTML en el flujo de PDF con membrete ([business_docs.py](../Backend/src/bovapp/services/business_docs.py)). |
| openpyxl | >= 3.1.5 | Reporte anual `.xlsm` generado desde `templates/reporte_template.xlsm` con `keep_vba=True` ([excel_report.py](../Backend/src/bovapp/services/excel_report.py)) y lectura de adjuntos XLSX. |
| Pillow | >= 10.0.0 | Tratamiento de imágenes en la generación de documentos. |
| lxml | Dependencia transitiva (no declarada) | Manipulación del XML interno del DOCX en `business_docs.py`. |
| `xml.etree.ElementTree` | Biblioteca estándar | Lectura de facturas electrónicas XML (UBL de SUNAT) sin IA y de adjuntos XML. |
| LibreOffice headless (`soffice`) | Paquetes Debian `libreoffice-impress`, `-writer`, `-calc`, `-core` | Conversión de DOCX a PDF de documentos de negocio y vista previa en PDF de documentos Office de la biblioteca (texto, hojas de cálculo y presentaciones). |
| Java | `default-jre-headless` | Requerido por algunos filtros de LibreOffice. |
| Chart.js | 4.4.0, archivo local `templates/slides/assets/chart.umd.min.js` | Gráficos dentro de las diapositivas. |
| dom-to-pptx | `@latest` desde `cdn.jsdelivr.net` (sin versión fija) | Exportación PPTX editable. Se carga en Chromium durante la generación. |
| Fuentes | `fonts-liberation` y `fonts-noto-color-emoji` en la imagen; Google Fonts (Source Sans Pro, Material Icons) enlazadas desde las plantillas; Bitstream Vera Sans y Bold empaquetadas dentro del código, con su licencia libre | Tipografía de los documentos renderizados. Las Bitstream Vera reemplazan a Verdana en el PDF de las preliminares de factura: se leen con `importlib.resources` y se declaran como `artifacts` del paquete en `pyproject.toml` ([Preliminares de factura](16-preliminares-de-factura.md)). |

Justificación (comentarios del `Dockerfile`, de `pyproject.toml` y de los servicios):

- De LibreOffice se instalan los módulos `impress`, `writer` y `calc`, más `core`. Según el `Dockerfile`, `writer` convierte DOCX a PDF (sin él, `soffice` falla con "source file could not be loaded") y `calc` genera la vista previa de hojas de cálculo. El mismo comentario atribuye a `impress` la conversión de PDF a PPTX, pero en el código actual el PPTX editable se genera con dom-to-pptx y el visual con python-pptx; `impress` interviene en la vista previa en PDF de presentaciones (`pptx`, `ppt`, `odp`) de la biblioteca ([document_previews.py](../Backend/src/bovapp/services/document_previews.py)).
- Para una hoja membretada en PDF se usa Playwright con superposición mediante pypdf. Para una membretada en DOCX, o sin membrete, se usa LibreOffice.
- Las facturas en PDF con texto vectorial se envían al modelo de texto y no a Vision, porque según [invoices.py](../Backend/src/bovapp/services/invoices.py) es "mucho más barato que Vision".

El detalle de estos flujos se documenta en [Backend](06-backend.md) y [Asistente Sia](08-asistente-sia.md).

### 3.7 Tareas en segundo plano

No se utiliza una cola de mensajes (Celery, RQ u otra). Las tareas periódicas son corrutinas `asyncio.create_task` que se lanzan en el `lifespan` de FastAPI ([main.py](../Backend/src/bovapp/main.py)). Son dos:

- Limpieza de borradores de facturas: cada 60 minutos por defecto.
- Planificador de notificaciones de vencimiento: cada 6 horas ([notifications_scheduler.py](../Backend/src/bovapp/services/notifications_scheduler.py)).

Además, la extracción de fecha de vencimiento y la generación de vistas previas de documentos se lanzan con `asyncio.create_task` sin esperar su resultado. Como cada worker de uvicorn ejecuta su propio `lifespan`, con 2 workers las dos tareas periódicas corren duplicadas. Esta limitación se analiza en [Decisiones y limitaciones](14-decisiones-y-limitaciones.md).

### 3.8 Dependencias declaradas sin uso

| Elemento | Situación |
|---|---|
| `redis` >= 5.2.0 y el servicio `redis:7-alpine` de `docker-compose.yml` | Ningún módulo de `src/` importa `redis`. Solo existen los campos `redis_host` y `redis_port` en `config.py`. El historial de conversaciones se guarda en PostgreSQL. |
| Propiedad `database_url_sync` (`postgresql+psycopg2://`) | No se usa en ningún módulo, y `psycopg2` no figura entre las dependencias. |

### 3.9 Herramientas de desarrollo del backend

El extra `dev` de `pyproject.toml` incluye:

- `ruff` >= 0.8.0, configurado con `line-length = 100`, `target-version = "py312"` y las reglas `E`, `F`, `I`, `B`, `UP` y `SIM`.
- `pytest` >= 8.3.0 y `pytest-asyncio` >= 0.24.0, con `asyncio_mode = "auto"` y `testpaths = ["tests"]`.
- `httpx`.

Ver [Pruebas y calidad](13-pruebas-y-calidad.md).

---

## 4. Servicios de inteligencia artificial

### 4.1 Proveedores e integración

| Proveedor | Endpoint base usado en el código | Protocolo | Para qué se usa |
|---|---|---|---|
| OpenAI | `https://api.openai.com/v1` | REST (Chat Completions) | Clasificación de intención, redacción final, agente de voz, análisis del dashboard, OCR y visión. |
| DeepSeek | `https://api.deepseek.com/v1` | REST (Chat Completions compatible) | Agente con herramientas del chat web y detección de fechas de vencimiento. |
| ElevenLabs | `wss://api.elevenlabs.io/v1/speech-to-text/realtime`, `https://api.elevenlabs.io/v1/speech-to-text`, `https://api.elevenlabs.io/v1/text-to-speech/{voice_id}` | WebSocket y REST | Voz a texto (en tiempo real y por lotes) y texto a voz. |

Ninguna clave de proveedor llega a los clientes. En el caso de la voz, la web y Android no se conectan a ElevenLabs directamente, sino a través del backend: un proxy WebSocket (`/api/stt/ws`) para la transcripción en tiempo real, el endpoint REST `/api/stt/transcribe` para la transcripción por lotes de Android, y el propio backend para la síntesis de voz (WebSocket del chat o `/api/tts`). Según el docstring de [stt_ws.py](../Backend/src/bovapp/api/stt_ws.py), la razón del proxy es no exponer la API key de ElevenLabs en el frontend.

El sistema no usa Whisper. Documentación anterior del proyecto y un comentario de `.env.example` lo mencionan, pero la transcripción del código es ElevenLabs Scribe.

### 4.2 Modelo por función

Los valores son los predeterminados en el código. En producción pueden sobrescribirse mediante variables de entorno configuradas en el hosting, que no forman parte del repositorio. [.env.example](../Backend/.env.example) contiene valores de modelo desactualizados (`gpt-4o-mini`, `deepseek-chat`) respecto a [config.py](../Backend/src/bovapp/config.py), que es la referencia válida.

| Función | Proveedor | Modelo por defecto | Configuración | Archivo |
|---|---|---|---|---|
| Clasificador de intención (chat web) | OpenAI | `gpt-5.4-mini`, `reasoning_effort` por defecto `high` | `OPENAI_MODEL`, `OPENAI_REASONING_EFFORT` | [intent.py](../Backend/src/bovapp/services/intent.py) |
| Agente con herramientas (chat web) | DeepSeek | `deepseek-v4-pro` | `DEEPSEEK_MODEL` | [agent.py](../Backend/src/bovapp/services/agent.py) |
| Redactor final de respuestas (chat web) | OpenAI | `gpt-5.4-mini` (esfuerzo `high`) | `OPENAI_MODEL`, `OPENAI_REASONING_EFFORT` | [formatter.py](../Backend/src/bovapp/services/formatter.py) |
| Agente de voz, "modo rápido" (Android) | OpenAI | `gpt-5-mini`, `reasoning_effort="minimal"` | Fijo en el código | [agent.py](../Backend/src/bovapp/services/agent.py) |
| Ronda de recuperación de montos omitidos (voz) | OpenAI | `gpt-5-mini`, `minimal` | Fijo en el código | [agent.py](../Backend/src/bovapp/services/agent.py) |
| Análisis del dashboard | OpenAI | `gpt-5.4-mini`, `reasoning_effort="low"` | `OPENAI_MODEL` | [dashboard_insights.py](../Backend/src/bovapp/services/dashboard_insights.py) |
| OCR de facturas en imagen o PDF escaneado | OpenAI | `gpt-4o` | `OPENAI_VISION_MODEL` | [invoices.py](../Backend/src/bovapp/services/invoices.py) |
| Extracción de datos de facturas PDF con texto | OpenAI | `gpt-5.4-mini` | `OPENAI_MODEL` | [invoices.py](../Backend/src/bovapp/services/invoices.py) |
| Facturas electrónicas XML (SUNAT) | Sin IA | Parser `xml.etree` | No aplica | [invoices.py](../Backend/src/bovapp/services/invoices.py) |
| Visión sobre adjuntos del chat (imágenes, PDF escaneados, imágenes incrustadas) | OpenAI | `gpt-4o` | `OPENAI_VISION_MODEL` | [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py) |
| OCR de PDF escaneados de la biblioteca de documentos | OpenAI | `gpt-4o` | Fijo en el código (no lee `OPENAI_VISION_MODEL`) | [documents_storage.py](../Backend/src/bovapp/services/documents_storage.py) |
| Detección de fecha de vencimiento de documentos | DeepSeek | `deepseek-v4-pro` | `DEEPSEEK_MODEL` | [document_expiry_extractor.py](../Backend/src/bovapp/services/document_expiry_extractor.py) |
| Voz a texto en tiempo real | ElevenLabs | `scribe_v2_realtime` (PCM 16 kHz, detección de silencio de 1.2 s) | Fijo en el código | [stt.py](../Backend/src/bovapp/services/stt.py) |
| Voz a texto por lotes (Android: transcripción definitiva que reemplaza el texto provisional del tiempo real) | ElevenLabs | `scribe_v2` | Fijo en el código | [stt.py](../Backend/src/bovapp/services/stt.py) |
| Texto a voz | ElevenLabs | `eleven_turbo_v2_5`, MP3 44.1 kHz y 128 kbps; velocidad 1.0 en web y 1.2 en voz | `ELEVENLABS_MODEL`, `ELEVENLABS_VOICE_ID` | [tts.py](../Backend/src/bovapp/services/tts.py), [chat_ws.py](../Backend/src/bovapp/api/chat_ws.py) |

Nota sobre `reasoning_effort`: el cliente de OpenAI aplica el valor de `OPENAI_REASONING_EFFORT` (por defecto `high`) a toda llamada que use el modelo por defecto, salvo que la función indique otro valor, como ocurre en el análisis del dashboard (`low`) y en la voz (`minimal`). Cuando se fuerza otro modelo (por ejemplo, `gpt-4o` para visión), el parámetro no se envía ([llm_clients.py](../Backend/src/bovapp/services/llm_clients.py)).

### 4.3 Criterios de selección documentados en el código

- **DeepSeek para el chat web.** El comentario de [agent.py](../Backend/src/bovapp/services/agent.py) indica: "La web sigue con DeepSeek (más barato, suficiente para chat largo)". El chat web es la vía donde se generan conversaciones extensas, reportes y presentaciones.
- **Un modelo de OpenAI de baja latencia para la voz.** El asistente de voz de Android pasó de `gpt-4o-mini` a `gpt-5-mini` (commits `badacf3` y `1761715`, 9 de junio de 2026). El esfuerzo de razonamiento empezó en `minimal`, pasó después por `low` y `medium` para mejorar la redacción, y el commit `48c435a` (1 de septiembre de 2026) lo devolvió a `minimal`, porque con `low` o `medium` el modelo tardaba alrededor de 9 s en responder. El comentario del código registra respuestas de 0.4 a 1 s con `minimal`.
- **Clasificador y redactor en la web.** El clasificador produce un acuse inmediato (frame `assistant_ack`) antes de que termine el agente, y el redactor reescribe la salida técnica en lenguaje natural. En la voz ambos pasos se omiten: el comentario de [pipeline.py](../Backend/src/bovapp/services/pipeline.py) estima que saltar el clasificador ahorra una llamada de 500 a 800 ms.
- **Visión solo cuando es necesaria.** Los XML de SUNAT se leen sin IA, y los PDF con texto usan el modelo de texto. Solo las imágenes y los PDF escaneados pasan por `gpt-4o`.
- **ElevenLabs para voz.** Según el comentario de [config.py](../Backend/src/bovapp/config.py), `eleven_turbo_v2_5` ofrece una latencia cercana a 150 ms, buena calidad y soporte multilingüe. El mismo proveedor cubre STT y TTS.

### 4.4 Resiliencia de las llamadas

Todas las llamadas a los modelos de lenguaje esperan la respuesta completa, sin streaming: no existe un método `chat_stream`, que el docstring de [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py) menciona solo como trabajo futuro. `LLMClient` reintenta hasta dos veces ante errores 429, 500, 502, 503 y 504 o ante cortes de conexión, con espera exponencial de 0.5 s y 1 s, y reintenta una sola vez ante un tiempo agotado. Los tiempos límite son de 60 s para OpenAI y 120 s para DeepSeek. El comportamiento completo del asistente se describe en [Asistente Sia](08-asistente-sia.md).

---

## 5. Frontend web

### 5.1 Lenguaje y herramientas de construcción

| Herramienta | Declarada | Resuelta (lockfile) | Configuración relevante |
|---|---|---|---|
| TypeScript | ^5.6.3 | 5.9.3 | `strict`, `noUnusedLocals`, `noUnusedParameters`, `target ES2022`, `moduleResolution bundler` ([tsconfig.app.json](../Frontend/tsconfig.app.json)) |
| Vite | ^5.4.11 | 5.4.21 | Puerto 5173, alias `@` hacia `src/`, proxy de `/api` (HTTP y WebSocket) a `http://localhost:8000` ([vite.config.ts](../Frontend/vite.config.ts)) |
| @vitejs/plugin-react | ^4.3.4 | 4.7.0 | Soporte de React y JSX. |
| @types/node, @types/react, @types/react-dom | ^22.19.19, ^18.3.12, ^18.3.1 | 22.19.19, 18.3.28, 18.3.7 | Tipos. |

Scripts de `package.json`: `dev` (`vite`), `build` (`tsc -b && vite build`) y `preview`. No hay scripts de pruebas ni de lint. La versión de Node no está fijada: no existen `.nvmrc` ni el campo `engines`.

### 5.2 Librerías de ejecución

| Paquete | Declarada | Resuelta | Uso |
|---|---|---|---|
| react, react-dom | ^18.3.1 | 18.3.1 | Interfaz de usuario (SPA sin renderizado en servidor). |
| react-router-dom | ^6.28.0 | 6.30.3 | Enrutamiento (`BrowserRouter`, rutas protegidas, layout con `Outlet`). |
| @tanstack/react-query | ^5.62.0 | 5.100.10 | Estado del servidor: caché de consultas, mutaciones e invalidaciones. |
| framer-motion | ^12.38.0 | 12.38.0 | Animaciones de transición de páginas, modales y barra lateral. |
| lucide-react | ^0.460.0 | 0.460.0 | Iconografía. |
| recharts | ^3.8.1 | 3.8.1 | Gráficos del dashboard. |
| react-markdown | ^10.1.0 | 10.1.0 | Renderizado de las respuestas de Sia y de los análisis de IA. |
| remark-gfm | ^4.0.1 | 4.0.1 | Tablas GFM dentro del Markdown. El prompt del agente pide tablas GFM para los "cuadros". |

### 5.3 Estilos, tipografía e iconos

| Elemento | Versión o valor | Detalle |
|---|---|---|
| Tailwind CSS | ^3.4.15 (3.4.19) | `darkMode: "class"`. Los colores se definen como variables CSS en [tokens.css](../Frontend/src/styles/tokens.css), lo que permite alternar entre modo claro y oscuro con la clase `.dark` ([tailwind.config.ts](../Frontend/tailwind.config.ts)). |
| PostCSS y Autoprefixer | ^8.4.49 (8.5.14) y ^10.4.20 (10.5.0) | Procesamiento de CSS. |
| Tipografía | Inter (texto) y JetBrains Mono (montos), cargadas desde Google Fonts | Importadas en `tokens.css`. |
| Iconos | Lucide | Mediante `lucide-react`. |

La guía de diseño original (`Frontend/template/`) especifica Manrope como fuente principal. La implementación actual usa Inter, adoptada en el rediseño de la interfaz del 4 de junio de 2026 (commit `461fa5f`). Ver [Frontend web](09-frontend-web.md).

### 5.4 APIs nativas del navegador

- `fetch` con `credentials: "include"` para todas las peticiones HTTP. No se usa axios.
- `WebSocket` para el chat (`/api/chat/ws`) y la transcripción (`/api/stt/ws`). En producción la URL WebSocket se construye con la variable `VITE_API_URL`, porque Vercel no hace proxy de WebSocket ([apiBase.ts](../Frontend/src/lib/apiBase.ts)).
- `getUserMedia` con `AudioWorklet` para capturar el micrófono y convertirlo a PCM de 16 bits a 16 kHz. El worklet está en [pcm-recorder-processor.js](../Frontend/public/worklets/pcm-recorder-processor.js) y se usa desde [useStt.ts](../Frontend/src/lib/useStt.ts).
- `HTMLAudioElement` para reproducir el MP3 de texto a voz ([useTts.ts](../Frontend/src/lib/useTts.ts)).
- `localStorage` para las preferencias de tema, el estado de la barra lateral y de la lista de conversaciones, y el silenciado de la voz en el chat.

### 5.5 Alternativas que no se usan

No hay librería de componentes (los componentes base están escritos a mano con Tailwind), ni gestor de estado global (se usan Context de React y React Query). Tampoco hay librerías de formularios, de fechas ni de internacionalización: se usan `Date` nativo y `toLocaleDateString("es-PE")`. No hay framework de pruebas ni ESLint o Prettier instalados; la única verificación estática es `tsc -b` dentro de `npm run build`.

---

## 6. Aplicación Android

### 6.1 Ubicación del código

El proyecto Android está en la carpeta `Bovapp/` de la copia local del repositorio. Esa carpeta está excluida de git (regla `/Bovapp/` en `.gitignore`) y no tiene un repositorio propio, por lo que los enlaces de esta sección solo funcionan en la copia local del autor.

### 6.2 Lenguaje y cadena de compilación

| Elemento | Versión | Fuente |
|---|---|---|
| Kotlin (con los plugins `kotlin.android`, `kotlin.plugin.compose` y `kotlin.plugin.serialization`) | 2.1.20 | [libs.versions.toml](../Bovapp/gradle/libs.versions.toml) |
| Android Gradle Plugin | 8.9.1 | [libs.versions.toml](../Bovapp/gradle/libs.versions.toml) |
| KSP | 2.1.20-1.0.32 | [libs.versions.toml](../Bovapp/gradle/libs.versions.toml) |
| Gradle (wrapper) | 8.12 | [gradle-wrapper.properties](../Bovapp/gradle/wrapper/gradle-wrapper.properties) |
| JVM del daemon de Gradle | toolchain 21 | `gradle/gradle-daemon-jvm.properties` |
| Nivel de bytecode | Java y Kotlin 17 | [app/build.gradle.kts](../Bovapp/app/build.gradle.kts) |
| `compileSdk` y `targetSdk` | 36 | [app/build.gradle.kts](../Bovapp/app/build.gradle.kts) |
| `minSdk` | 26 (Android 8.0) | [app/build.gradle.kts](../Bovapp/app/build.gradle.kts) |
| Identificador y versión | `com.bova.Bovapp`, `versionCode 1`, `versionName "1.0"` | [app/build.gradle.kts](../Bovapp/app/build.gradle.kts) |
| ABI empaquetadas | `arm64-v8a` y `armeabi-v7a` | [app/build.gradle.kts](../Bovapp/app/build.gradle.kts) |

Justificación: según el comentario de `app/build.gradle.kts`, Hilt usa KSP por ser "procesador de anotaciones moderno, sucesor de kapt". El `minSdk` se subió de 24 a 26 porque LiteRT 1.4.1 fallaba en versiones anteriores a Android 8. LiteRT ya no se usa, pero el valor se mantuvo.

### 6.3 Librerías

| Librería | Versión | Uso |
|---|---|---|
| Jetpack Compose (BOM) | 2024.12.01 | `ui`, `ui-graphics`, `ui-tooling-preview`, `material3`, `material-icons-extended` y `ui-text-google-fonts`. Toda la interfaz es Compose; la única vista clásica es el `PreviewView` de CameraX, integrado con `AndroidView`. |
| androidx.activity:activity-compose | 1.13.0 | `setContent` en la actividad única `MainActivity`. |
| androidx.core:core-ktx | 1.18.0 | Extensiones de Kotlin. |
| androidx.navigation:navigation-compose | 2.8.5 | Un `NavHost` con rutas de texto. La pantalla de inicio es el asistente de voz (`Routes.VOICE`). |
| Hilt (`hilt-android`, `hilt-compiler` vía KSP) | 2.52 | Inyección de dependencias ([NetworkModule.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/di/NetworkModule.kt), 18 ViewModels `@HiltViewModel`). |
| androidx.hilt:hilt-navigation-compose | 1.2.0 | `hiltViewModel()` en los composables. |
| Retrofit | 2.11.0 | Interfaz declarativa `BovApi` para la API REST. |
| retrofit2-kotlinx-serialization-converter | 1.0.0 | Conversión JSON con kotlinx.serialization. |
| OkHttp y logging-interceptor | 4.12.0 | Motor HTTP, interceptor del encabezado Bearer, `Authenticator` de renovación de tokens y WebSocket de chat y STT. |
| kotlinx-serialization-json | 1.7.3 | DTO `@Serializable`. |
| kotlinx-coroutines-android | 1.9.0 | Concurrencia. |
| androidx.lifecycle (viewmodel-compose, runtime-compose) | 2.8.7 | ViewModels y recolección de `StateFlow` con conciencia de ciclo de vida. |
| androidx.security:security-crypto | 1.1.0-alpha06 | `EncryptedSharedPreferences` para los tokens JWT ([TokenStore.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/auth/TokenStore.kt)). |
| CameraX (core, camera2, lifecycle, view) | 1.4.0 | Cámara propia del modo Foto. |
| Google ML Kit Document Scanner (`play-services-mlkit-document-scanner`) | 16.0.0-beta1 | Escaneo de documentos a PDF (bordes, recorte, filtros y varias páginas). |
| Haze (`dev.chrisbanes.haze:haze`) | 1.5.4 | Vidrio esmerilado (desenfoque del fondo) en la barra de pestañas y las cabeceras flotantes; en Android 11 o anterior usa un velo casi opaco. |
| com.google.android.material (Views) | 1.10.0 | Tema XML base de la actividad (`Theme.Material3.DayNight.NoActionBar`). |
| JUnit, androidx.test.ext:junit, Espresso | 4.13.2, 1.3.0, 3.7.0 | Pruebas. |

Justificaciones documentadas en el código:

- **kotlinx.serialization.** El catálogo de versiones la describe como "más rápido y type-safe que Moshi/Gson".
- **EncryptedSharedPreferences frente a DataStore.** El comentario de `TokenStore.kt` compara las alternativas. DataStore Preferences es una API moderna, pero sin cifrado integrado (habría que combinarla con Tink o EncryptedFile). EncryptedSharedPreferences ofrece "cifrado built-in, API estable", suficiente para tokens JWT de unos 500 bytes. La clave maestra vive en el Android Keystore.
- **ML Kit Document Scanner.** Reemplaza al escáner propio anterior (FairScan, OpenCV y LiteRT). Según el comentario del catálogo, "se baja on-demand por Play Services, así que casi no pesa en el APK".

Tipografía: la app usa Plus Jakarta Sans para títulos e Inter para texto, ambas descargadas mediante Google Fonts de Play Services. Los montos usan la fuente monoespaciada del sistema, porque JetBrains Mono requeriría un archivo local ([Type.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/theme/Type.kt)). Los iconos usan Material Icons, con una tabla que traduce nombres de Lucide ([BovComponents.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/components/BovComponents.kt)).

### 6.4 APIs de la plataforma

- **Audio.** `AudioRecord` con fuente `VOICE_RECOGNITION` en PCM mono de 16 bits a 16 kHz, `MediaPlayer` para el MP3 de texto a voz y un sonido de espera.
- **PDF.** `PdfRenderer` para rasterizar páginas (miniaturas y edición de escaneos) y `PdfDocument` para reconstruir los PDF de escaneos.
- **Archivos.** `FileProvider` para compartir y abrir archivos, y `MediaStore.Downloads` para guardar reportes en Android 10 o superior.
- **Red.** `ConnectivityManager.NetworkCallback` para reintentar las subidas de escaneos pendientes cuando vuelve la conexión.
- **Seguridad.** Android Keystore para la clave maestra de cifrado.

No se usan Room, WorkManager, Firebase ni librerías de carga de imágenes. La persistencia local se hace con SharedPreferences y archivos JSON.

La URL del backend es una constante (`BASE_URL = "https://api.example.com/"` en [BovApiConfig.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/api/BovApiConfig.kt)), sin variantes de compilación por entorno. Los WebSocket se derivan de ella reemplazando `https://` por `wss://`.

### 6.5 Restos de etapas anteriores

| Elemento | Situación |
|---|---|
| `androidx.datastore:datastore-preferences` 1.1.1 | Se incluye en las dependencias, pero ningún archivo Kotlin lo importa. |
| `androidx.appcompat` 1.6.1 | Figura en el catálogo, pero no en las dependencias. |
| [download-tflite.gradle.kts](../Bovapp/app/download-tflite.gradle.kts) | Sigue aplicado: antes de cada construcción (`preBuild`) descarga `fairscan-segmentation-model.tflite` v1.2.0 desde GitHub si no está ya en `build/downloads/`, y lo empaqueta en el APK, aunque ningún código lo usa. |
| Repositorio JitPack en [settings.gradle.kts](../Bovapp/settings.gradle.kts) | Justificado en su comentario por OpenCV, que ya no se usa. |
| `org.gradle.jvmargs=-Xmx4096m` en `gradle.properties` | Según su comentario, se subió de 2 GB a 4 GB por las librerías nativas de ONNX Runtime, OpenCV y LiteRT, hoy eliminadas. |

Estos puntos se registran como deuda técnica en [Decisiones y limitaciones](14-decisiones-y-limitaciones.md).

---

## 7. Datos y almacenamiento

| Tipo de dato | Tecnología | Detalle |
|---|---|---|
| Datos de negocio, usuarios, conversaciones, caché de análisis de IA | PostgreSQL | En desarrollo, contenedor `postgres:16-alpine` (puerto del host 5434). En producción, Postgres de Railway según los comentarios de `.env.example`; la versión no es visible desde el repositorio. |
| Archivos de usuario (facturas, documentos, logo, membrete, vistas previas en PDF) | Capa `object_storage` con dos backends: `local` (disco, base `/app/data`) y `r2` (Cloudflare R2) | Se selecciona con `STORAGE_BACKEND`. Las claves usan los prefijos `invoices/`, `documents/`, `business_assets/` y `document_previews/`. Si la configuración de R2 está incompleta, el arranque falla. |
| Archivos temporales | Disco `/tmp` del contenedor | Adjuntos del chat (1 h, máximo 10 MB), documentos generados (24 h) y vistas previas de diapositivas (24 h, reconstruibles desde la base de datos). Se pierden en cada redespliegue. |
| Caché | No hay caché externa | Redis está declarado pero no se usa (sección 3.8). |
| Datos locales en Android | EncryptedSharedPreferences (tokens), SharedPreferences (preferencias de voz y conversación activa), JSON en `filesDir` (escaneos y copia sin conexión de la biblioteca) y `cacheDir` (archivos descargados) | No hay base de datos local. |

Justificación de R2: el mensaje del commit `1a9241a` (5 de junio de 2026) indica que se eligió "porque nos da 10 gb gratis", y el docstring de [object_storage.py](../Backend/src/bovapp/services/object_storage.py) añade que no cobra tráfico de salida. El backend local se conserva para el desarrollo, que así no requiere una cuenta de Cloudflare.

---

## 8. Infraestructura y despliegue

### 8.1 Contenedores

| Archivo | Contenido |
|---|---|
| [Backend/Dockerfile](../Backend/Dockerfile) | `python:3.12-slim`; paquetes del sistema `build-essential` y `libpq-dev`, dependencias de Chromium, LibreOffice (impress, writer, calc y core), `default-jre-headless` y fuentes; `uv` 0.5.11; instalación del paquete; `playwright install chromium`; `EXPOSE 8000`; `CMD ["/app/entrypoint.sh"]`. |
| [Backend/entrypoint.sh](../Backend/entrypoint.sh) | `alembic upgrade head` y luego `uvicorn bovapp.main:app --host 0.0.0.0 --port 8000 --workers 2 --proxy-headers --forwarded-allow-ips='*'`. |
| [docker-compose.yml](../docker-compose.yml) | Entorno de desarrollo: servicios `postgres` (16-alpine), `redis` (7-alpine) y `api`, que construye `./Backend`, monta el código en vivo y arranca con `--reload`. |

### 8.2 Hosting

| Pieza | Plataforma | Evidencia en el repositorio |
|---|---|---|
| Backend | Railway, contenedor construido desde `Backend/Dockerfile` | Comentarios del `Dockerfile` ("Railway Hobby"), sección "Notas para deploy en Railway" de `.env.example`, comentario de [apiBase.ts](../Frontend/src/lib/apiBase.ts) y docstring de [backup_db.ps1](../scripts/backup_db.ps1) ("Railway Postgres"). No existe archivo de configuración de Railway en el repositorio. |
| Dominio de la API | `https://api.example.com` | [vercel.json](../Frontend/vercel.json) y [BovApiConfig.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/api/BovApiConfig.kt). |
| Frontend web | Vercel (build estático de Vite) | [vercel.json](../Frontend/vercel.json): rewrite de `/api/:path*` a `https://api.example.com/api/:path*` y fallback a `index.html` para las rutas de la SPA. |
| Archivos | Cloudflare R2 (backend previsto para producción; el valor real de `STORAGE_BACKEND` no figura en el repositorio) | [object_storage.py](../Backend/src/bovapp/services/object_storage.py); `.env.example` recomienda `STORAGE_BACKEND=r2` en producción. |
| App Android | No se encontró configuración de publicación en tienda; se infiere la instalación manual del APK | No hay configuración de firma de release (`signingConfig`) y la salida local de Gradle contiene `app-debug.apk`. |

El proceso de despliegue, las variables de entorno y los respaldos de la base de datos se detallan en [Despliegue y operación](12-despliegue-y-operacion.md).

### 8.3 Servicios de red requeridos en tiempo de ejecución

El contenedor del backend necesita salida a Internet hacia:

- OpenAI, DeepSeek y ElevenLabs (sección 4).
- Cloudflare R2, cuando `STORAGE_BACKEND=r2`.
- `cdn.jsdelivr.net`, para cargar `dom-to-pptx` durante la exportación PPTX editable.
- Google Fonts, porque las plantillas de diapositivas enlazan sus fuentes (Source Sans Pro y Material Icons) desde ahí. Por eso las solicitan tanto el Chromium del contenedor al renderizar las plantillas como el navegador de quien abre el visor público de presentaciones compartidas, cuya política CSP en [share.py](../Backend/src/bovapp/api/share.py) permite `fonts.googleapis.com` y `fonts.gstatic.com`.

---

## 9. Herramientas de calidad y desarrollo

| Ámbito | Herramienta | Configuración o estado |
|---|---|---|
| Backend: análisis estático | Ruff >= 0.8.0 | 100 columnas, objetivo `py312`, reglas `E`, `F`, `I`, `B`, `UP` y `SIM`. |
| Backend: pruebas | pytest >= 8.3.0 y pytest-asyncio >= 0.24.0 | Tres archivos de prueba en `Backend/tests/`. A la fecha de redacción no están confirmados en git. |
| Frontend: verificación | `tsc -b` en modo estricto | Se ejecuta dentro de `npm run build`. Cualquier error de tipos, incluido un import sin usar (`noUnusedLocals`), hace fallar el build; el historial registra correcciones por esa causa (commit `40c5f57`, imports sin usar, y `7056f80`, rotulado "build Vercel"). |
| Android: pruebas | JUnit 4.13.2 | `FoundationUtilsTest` (utilidades de montos, fechas, JSON y errores); estilo `kotlin.code.style=official`. |
| Integración continua | Ninguna | No existe `.github/` ni otro pipeline. Los únicos controles automáticos son los fallos de construcción al desplegar: en Vercel y en el hosting del backend (Railway, según los comentarios del código). |
| Respaldo de base de datos | `pg_dump` manual | [backup_db.ps1](../scripts/backup_db.ps1). |

Ver [Pruebas y calidad](13-pruebas-y-calidad.md).

---

## 10. Observaciones sobre la gestión de versiones

Los siguientes puntos no son fallos inmediatos, pero afectan la reproducibilidad o la estabilidad del stack y conviene tenerlos presentes:

1. **Backend sin archivo de bloqueo.** Dos construcciones de la imagen en fechas distintas pueden instalar versiones diferentes de las dependencias de Python. Solo `bcrypt` tiene una cota superior explícita.
2. **dom-to-pptx sin versión fija.** Se carga como `@latest` desde un CDN en cada exportación, por lo que un cambio en esa librería puede alterar la exportación PPTX sin ningún cambio en el código de BovApp.
3. **Dependencias Android en fase de prueba.** `security-crypto` está en versión alfa (`1.1.0-alpha06`) y ML Kit Document Scanner en beta (`16.0.0-beta1`).
4. **Modelos fijos en el código.** `gpt-5-mini` (voz) y `gpt-4o` (OCR de documentos de la biblioteca) no se pueden cambiar por variable de entorno.
5. **Versiones de producto sin incrementar.** El backend y el frontend siguen en `0.1.0`, y la app Android en `versionCode 1` y `versionName "1.0"`.
6. **Plantilla de entorno desactualizada.** `.env.example` no refleja los modelos por defecto actuales ni lista todas las variables que acepta `config.py`. El listado completo de variables se incluye en [Despliegue y operación](12-despliegue-y-operacion.md).
