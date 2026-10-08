# Arquitectura del sistema

**Proyecto:** BovApp, sistema de gestión de flota de buses con asistente de voz
**Autor:** Fabricio Obando Gamboa
**Versión del documento:** 1.0, septiembre de 2026

---

## 1. Propósito y alcance

Este documento describe la arquitectura de BovApp: cómo se descompone el sistema en contenedores y componentes, cómo se comunican entre sí y con los servicios externos, cómo se resuelven los flujos más importantes, qué procesos corren en segundo plano y qué decisiones arquitectónicas dieron forma al conjunto. Está dirigido tanto al jurado que evalúa el proyecto como al desarrollador que necesita un mapa del sistema antes de entrar al detalle de cada módulo.

El nivel de detalle es deliberadamente arquitectónico. El detalle de implementación se encuentra en los documentos específicos:

| Tema | Documento |
|---|---|
| Qué es BovApp, usuarios y alcance funcional | [Visión general del sistema](01-vision-general.md) |
| Tecnologías y versiones | [Stack tecnológico](02-stack-tecnologico.md) |
| Patrones de diseño aplicados en el código | [Patrones de diseño](04-patrones-de-diseno.md) |
| Tablas, relaciones y migraciones | [Modelo de datos](05-modelo-de-datos.md) |
| Módulos del backend | [Documentación técnica del backend](06-backend.md) |
| Endpoints REST y WebSocket | [Referencia de la API](07-referencia-api.md) |
| Chat, voz, herramientas y modelos de IA | [Asistente Sia](08-asistente-sia.md) |
| Cliente web | [Documentación técnica del frontend web](09-frontend-web.md) |
| Cliente Android | [Documentación técnica de la app Android](10-app-android.md) |
| Infraestructura, variables de entorno y operación | [Despliegue y operación](12-despliegue-y-operacion.md) |
| Registro de decisiones y deuda técnica | [Decisiones técnicas, limitaciones y trabajo futuro](14-decisiones-y-limitaciones.md) |

### 1.1 Base del análisis

- La descripción corresponde al código del repositorio al 28 de septiembre de 2026: rama `main`, último commit `2bd46bf` (13 de septiembre de 2026) más cambios locales todavía no confirmados en git.
- Dos capacidades existen solo en esa versión local, que en este documento se denomina **versión en desarrollo**: la reclasificación de archivos entre Facturas y Documentos ([reclassify.py](../Backend/src/bovapp/services/reclassify.py), endpoints nuevos en [api/invoices.py](../Backend/src/bovapp/api/invoices.py) y [api/library.py](../Backend/src/bovapp/api/library.py)) y la verificación de completitud de montos en el asistente de voz ([quick_completeness.py](../Backend/src/bovapp/services/quick_completeness.py) y la ronda de recuperación de [agent.py](../Backend/src/bovapp/services/agent.py)). Ninguna de las dos aparece en el commit `2bd46bf`.
- El generador de preliminares de factura (router `/api/preliminares`, tres tablas, la herramienta `generar_preliminar_factura` y el subpaquete `services/preliminares/`) se agregó el 7 de octubre de 2026 y tampoco está confirmado en git; las cifras de este documento ya lo incluyen. Se describe en [Preliminares de factura](16-preliminares-de-factura.md).
- El código de la app Android vive en la carpeta `Bovapp/`, que está excluida del repositorio git (`.gitignore`, entrada `/Bovapp/`). Los enlaces a archivos Android de este documento solo funcionan en la copia local del proyecto.

---

## 2. Visión arquitectónica en síntesis

BovApp sigue una arquitectura cliente-servidor con **un único backend** que atiende a **dos clientes**:

- Una **aplicación web de página única (SPA)** construida con React, pensada para escritorio y para el navegador del teléfono.
- Una **aplicación Android nativa** construida con Kotlin y Jetpack Compose, orientada a la voz: la pantalla de arranque es el asistente Sia.

El backend es un **monolito modular en capas** escrito con FastAPI. Concentra toda la lógica de negocio, la persistencia en PostgreSQL, el almacenamiento de archivos y la integración con los proveedores de inteligencia artificial (OpenAI, DeepSeek y ElevenLabs). Los clientes se ocupan de la presentación y de capturar la entrada (texto, voz, archivos) y, en el caso de Android, mantienen una capa de persistencia local para funcionar con señal irregular. Las reglas de negocio residen en el backend; los clientes solo realizan cálculos auxiliares de interfaz, como proponer el reparto equitativo de un gasto compartido, que el backend vuelve a validar (la suma de las partes debe igualar el monto).

La siguiente tabla resume los impulsores que explican la forma de la arquitectura:

| Impulsor | Consecuencia arquitectónica |
|---|---|
| El usuario principal es una persona mayor, no técnica, que prefiere hablar a escribir | La app Android arranca en el asistente de voz (`startDestination = Routes.VOICE` en [MainActivity.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/MainActivity.kt)); existe un modo de voz optimizado para latencia |
| Una frase mal interpretada no debe escribir datos erróneos | Los registros por voz (gastos, ingresos, días trabajados y tarifas) se previsualizan sin tocar la base de datos y se confirman explícitamente con el botón "Listo" |
| El proyecto lo desarrolla y opera una sola persona | Un solo backend para ambos clientes, hosting gestionado, sin colas de mensajes ni microservicios |
| Los servicios de IA tienen costo por uso | Modelo elegido según la tarea, síntesis de voz opcional (`tts_enabled` falso por defecto), caché persistente de los análisis del dashboard |
| El teléfono puede quedarse sin señal o con señal débil (caso previsto en los comentarios del código Android) | Android abre sin señal con el último usuario validado, conserva una copia local de la biblioteca de documentos y sube los escaneos cuando vuelve la red |
| Los datos son del negocio familiar y sensibles | Aislamiento de datos por usuario (`user_id` en las tablas principales), cookies `httpOnly` con CSRF en la web, token Bearer en Android, enlaces públicos con token no adivinable |
| El negocio opera en Perú | Las fechas de negocio se calculan en la zona `America/Lima` ([timezone.py](../Backend/src/bovapp/services/timezone.py)) |

---

## 3. Vista de contexto

La vista de contexto muestra a BovApp como una caja negra, las personas que interactúan con él y los sistemas externos de los que depende.

```mermaid
flowchart LR
    owner["Dueño de la flota"]
    guest["Visitante con enlace público"]
    ops["Operador técnico"]
    bov["BovApp"]
    openai["OpenAI API"]
    deepseek["DeepSeek API"]
    eleven["ElevenLabs"]
    r2["Cloudflare R2"]
    mlkit["Google Play Services ML Kit"]
    cdn["jsDelivr CDN"]
    fonts["Google Fonts"]

    owner -->|"habla, registra y consulta desde Android y web"| bov
    guest -->|"ve una presentación en solo lectura"| bov
    ops -->|"despliega y configura variables de entorno"| bov
    bov -->|"modelos de lenguaje y visión"| openai
    bov -->|"agente del chat web y vencimientos"| deepseek
    bov -->|"voz a texto y texto a voz"| eleven
    bov -->|"archivos persistentes"| r2
    bov -->|"escáner de documentos en el teléfono"| mlkit
    bov -->|"librería dom-to-pptx al exportar PPTX"| cdn
    bov -->|"tipografías de las diapositivas"| fonts
```

### 3.1 Actores

| Actor | Rol | Cómo accede |
|---|---|---|
| Dueño de la flota | Usuario principal. Registra días trabajados, gastos, ingresos, facturas y documentos; consulta resultados; conversa con Sia | App Android (principalmente por voz) y web. Las cuentas no se crean desde los clientes: el primer superadministrador se genera al arrancar el backend a partir de variables de entorno (`BOOTSTRAP_ADMIN_*`, [main.py](../Backend/src/bovapp/main.py)) y el alta de otros usuarios existe solo como endpoint restringido al superadministrador (`POST /api/auth/register`); la web define la función `authRegister` en `api.ts`, pero ninguna pantalla la usa |
| Visitante con enlace público | Persona sin cuenta (por ejemplo, un socio) que recibe el enlace de una presentación | Navegador, `GET /api/share/<token>`, sin sesión |
| Operador técnico | Despliega el backend y la web, configura claves y variables de entorno | Plataformas de hosting; no interactúa con la aplicación como usuario |

### 3.2 Sistemas externos

| Sistema | Uso en BovApp | Quién lo invoca | Evidencia en el código |
|---|---|---|---|
| OpenAI (`https://api.openai.com/v1`) | Clasificador de intención y redactor final del chat web; agente del asistente de voz (`gpt-5-mini`); lectura de facturas y adjuntos con visión (`gpt-4o` por defecto); análisis del dashboard | Backend | [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py), [agent.py](../Backend/src/bovapp/services/agent.py), [invoices.py](../Backend/src/bovapp/services/invoices.py) |
| DeepSeek (`https://api.deepseek.com/v1`) | Agente con herramientas del chat web; detección de fechas de vencimiento en documentos | Backend | [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py), [document_expiry_extractor.py](../Backend/src/bovapp/services/document_expiry_extractor.py) |
| ElevenLabs | Voz a texto en tiempo real (`scribe_v2_realtime`) y por lotes (`scribe_v2`); texto a voz (`eleven_turbo_v2_5`) | Backend (los clientes nunca hablan con ElevenLabs) | [stt.py](../Backend/src/bovapp/services/stt.py), [tts.py](../Backend/src/bovapp/services/tts.py) |
| Cloudflare R2 | Almacenamiento de objetos compatible con S3 cuando `STORAGE_BACKEND=r2` | Backend | [object_storage.py](../Backend/src/bovapp/services/object_storage.py) |
| Google Play Services (ML Kit Document Scanner) | Escaneo de documentos con recorte automático y salida PDF | App Android, en el dispositivo | [AndroidManifest.xml](../Bovapp/app/src/main/AndroidManifest.xml) (meta-data `docscanner`), [VoiceScreen.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/screens/VoiceScreen.kt), [FileSources.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/components/FileSources.kt) |
| jsDelivr CDN | Carga de la librería `dom-to-pptx` dentro de Chromium headless al exportar presentaciones a PPTX editable | Backend | [documents.py](../Backend/src/bovapp/services/documents.py) |
| Google Fonts | Tipografías que enlazan las plantillas de diapositivas (`Backend/templates/slides`) | Navegador del usuario o del visitante al mostrar las diapositivas; también el Chromium headless del backend, que carga el HTML de las plantillas al exportar | CSP de cada diapositiva del visor público (`fonts.googleapis.com` y `fonts.gstatic.com`) en [share.py](../Backend/src/bovapp/api/share.py) |

---

## 4. Vista de contenedores

Un contenedor, en este documento, es una unidad desplegable o ejecutable por separado: una aplicación, una base de datos o un almacén de archivos.

```mermaid
flowchart TB
    subgraph clientes["Clientes"]
        web["SPA web: React, Vite y TypeScript"]
        android["App Android: Kotlin y Jetpack Compose"]
        visor["Navegador del visitante"]
    end

    subgraph backend["Contenedor Docker del backend"]
        api["API BovApp: FastAPI y Uvicorn, REST y WebSocket"]
        tmp["Disco temporal /tmp: adjuntos, previews y documentos generados"]
    end

    db[("PostgreSQL")]
    store["Almacenamiento de objetos: Cloudflare R2 o disco local"]
    ext["Proveedores externos: OpenAI, DeepSeek y ElevenLabs"]

    web -->|"HTTPS REST vía rewrite /api de Vercel"| api
    web -->|"WSS directo: chat y voz a texto"| api
    android -->|"HTTPS REST con Bearer"| api
    android -->|"WSS con token en la URL"| api
    visor -->|"HTTPS GET del visor público"| api
    api -->|"SQL asíncrono con asyncpg"| db
    api -->|"API S3 o sistema de archivos"| store
    api --> tmp
    api -->|"HTTPS y WSS"| ext
```

### 4.1 Descripción de los contenedores

| Contenedor | Tecnología principal | Responsabilidad | Ejecución y despliegue |
|---|---|---|---|
| API BovApp | Python 3.12 o superior, FastAPI, Uvicorn, SQLAlchemy 2 asíncrono con asyncpg, Alembic, Pydantic v2 | Reglas de negocio, API REST, WebSockets de chat y voz, orquestación de IA, generación de documentos, tareas periódicas | Imagen `python:3.12-slim` ([Dockerfile](../Backend/Dockerfile)) con Chromium de Playwright y LibreOffice. [entrypoint.sh](../Backend/entrypoint.sh) aplica `alembic upgrade head` y arranca `uvicorn` con 2 workers en el puerto 8000. Los comentarios del Dockerfile, de `.env.example` y de `apiBase.ts` indican Railway como plataforma; el repositorio no contiene un archivo de configuración de Railway |
| PostgreSQL | PostgreSQL (imagen `postgres:16-alpine` en [docker-compose.yml](../docker-compose.yml)) | Persistencia relacional: 22 tablas, con aislamiento por usuario mediante `user_id` en las tablas principales | Local: docker-compose. Producción: según `.env.example`, el Postgres de la plataforma de hosting; la versión exacta de producción no consta en el repositorio |
| Almacenamiento de objetos | Abstracción propia con dos implementaciones: disco local y R2 (vía `aioboto3`) | Archivos persistentes: facturas, documentos, previews PDF de documentos Office, logo y hoja membretada | Seleccionado con `STORAGE_BACKEND` (`local` por defecto, `r2` recomendado en `.env.example` para producción). La configuración efectiva de producción no está en el repositorio |
| Disco temporal | Sistema de archivos del contenedor (`/tmp`) | Adjuntos del chat (TTL 1 h), documentos generados por Sia (TTL 24 h) y previews de presentaciones (TTL 24 h); estos dos últimos se reconstruyen desde el historial del chat | Efímero: se pierde al redesplegar |
| SPA web | React 18, Vite 5, TypeScript 5, TanStack Query 5, Tailwind CSS 3 | Interfaz completa de gestión y chat con Sia | Build estático en Vercel ([vercel.json](../Frontend/vercel.json)) |
| App Android | Kotlin 2.1.20, Compose (BOM 2024.12.01), Hilt 2.52, Retrofit 2.11 y OkHttp 4.12 | Interfaz voice-first con los módulos principales de la web (calendario, resumen, gastos, facturas, documentos, avisos y buses; no se encontró la edición del perfil de la empresa), escaneo y funcionamiento parcial sin señal | Se compila como APK; el build de release no define configuración de firma (`signingConfig`) y no se encontró configuración de publicación en tienda |
| Redis | `redis:7-alpine` en docker-compose | Declarado en `docker-compose.yml`, en la configuración (`redis_host`, `redis_port`) y como dependencia; no se encontró ningún uso en el código fuente del backend | Sin función en la arquitectura actual |

El detalle de versiones está en [Stack tecnológico](02-stack-tecnologico.md) y el de la infraestructura en [Despliegue y operación](12-despliegue-y-operacion.md).

---

## 5. Vista de componentes del backend

### 5.1 Estructura en capas

El paquete `bovapp` ([Backend/src/bovapp](../Backend/src/bovapp)) se organiza en capas con dependencias que fluyen de arriba hacia abajo:

```mermaid
flowchart TB
    main["main.py: aplicación, CORS, lifespan y registro de routers"]
    api["api: 27 routers REST y WebSocket"]
    schemas["schemas: modelos Pydantic de entrada y salida"]
    services["services: lógica de dominio, IA, archivos y seguridad"]
    models["models: 22 tablas SQLAlchemy"]
    dbm["db.py: engine asíncrono y sesiones"]
    config["config.py: Settings desde variables de entorno"]
    pg[("PostgreSQL")]
    ext["Proveedores externos y almacenamiento"]

    main --> api
    api --> schemas
    api --> services
    api --> models
    services --> models
    services --> ext
    models --> dbm
    dbm --> pg
    config -.-> main
    config -.-> services
    config -.-> dbm
```

| Capa | Ubicación | Responsabilidad |
|---|---|---|
| Arranque | [main.py](../Backend/src/bovapp/main.py) | Crea la aplicación `FastAPI(title="BovApp API", version="0.1.0")`, configura CORS con credenciales, define el `lifespan` (inicialización de almacenamiento, superadministrador inicial y tareas periódicas), expone `GET /health` y monta los 27 routers bajo `/api` |
| Configuración | [config.py](../Backend/src/bovapp/config.py) | Clase `Settings` de pydantic-settings; lee variables de entorno y `.env`; `get_settings()` con caché por proceso |
| Acceso a datos | [db.py](../Backend/src/bovapp/db.py) | `create_async_engine` con `pool_pre_ping`, `SessionLocal` y la dependencia `get_db()` que entrega una sesión por request, sin commit automático |
| API | [api/](../Backend/src/bovapp/api) | Routers por dominio: validan la entrada con Pydantic, resuelven el usuario con dependencias de autenticación, consultan modelos o delegan en servicios y confirman la transacción de forma explícita |
| Servicios | [services/](../Backend/src/bovapp/services) | 32 módulos y el subpaquete `preliminares/`: reglas de dominio, integración con IA, voz, generación de documentos, almacenamiento, seguridad y tareas periódicas |
| Modelos | [models/](../Backend/src/bovapp/models) | 22 tablas declaradas con SQLAlchemy 2 (`Mapped`, `mapped_column`) en 16 módulos |
| Esquemas | [schemas/](../Backend/src/bovapp/schemas) | 16 módulos Pydantic v2. Los de entidades con CRUD simple (buses, tarifas, registros diarios, gastos e ingresos extra) siguen el patrón `Base`, `Create`, `Update` y `Read`; el resto define modelos de lectura y de respuesta específicos |

La separación de capas no es estricta. Varios routers contienen lógica de negocio y consultas SQL propias (por ejemplo, el algoritmo de cambio de tarifa por rango en [api/tarifas.py](../Backend/src/bovapp/api/tarifas.py) y los agregados en [api/dashboard.py](../Backend/src/bovapp/api/dashboard.py)), y el ejecutor de herramientas de Sia importa funciones de routers (`_monthly_totals` de `api/dashboard.py` y funciones de `api/tarifas.py` en [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py)). La consecuencia práctica es que una regla de cálculo tiene una sola implementación que comparten la API REST y el asistente.

### 5.2 Routers por dominio

| Dominio | Routers (prefijo) |
|---|---|
| Autenticación | `auth` (`/api/auth`) |
| Operación de la flota | `buses` (`/api/buses`), `tarifas` (`/api/tarifas`), `records` (`/api/records`), `calendar` (`/api/calendar`), `monthly_notes` (`/api/monthly-notes`), `monthly_rates` (`/api/monthly-rates`), `expenses` (`/api/expenses`), `extra_incomes` (`/api/extra-incomes`), `payroll` (`/api/payroll`) |
| Análisis y reportes | `dashboard` (`/api/dashboard`), `reports` (`/api/reports`), `home` (`/api/home`, usado por Android) |
| Comprobantes y biblioteca | `invoices` (`/api/invoices`), `library` (`/api/library`), `notifications` (`/api/notifications`), `business` (`/api/business`) |
| Asistente Sia | `chat_ws` (`/api/chat`), `stt_ws` (`/api/stt`), `tts` (`/api/tts`), `voice` (`/api/voice`), `conversations` (`/api/conversations`), `uploads` (`/api/uploads`) |
| Generación y compartición | `documents` (`/api/documents`, documentos generados por Sia), `slide_previews` (`/api/slide-previews`), `share` (`/api/share`) |
| Facturación | `preliminares` (`/api/preliminares`, preliminares de factura) |
| Salud | `GET /health` en `main.py` |

En total hay 136 operaciones declaradas en los routers (134 HTTP y 2 WebSocket) más `GET /health`. El catálogo completo está en [Referencia de la API](07-referencia-api.md). Conviene no confundir `/api/documents` (descarga de documentos que genera Sia) con `/api/library` (biblioteca de archivos que sube el usuario).

### 5.3 Servicios por responsabilidad

| Grupo | Módulos | Función |
|---|---|---|
| Seguridad y sesión | `security.py`, `auth.py` | Hash bcrypt, emisión y validación de JWT, CSRF de doble envío, dependencias `get_current_user`, `require_csrf`, `require_superadmin` y `get_user_from_ws` |
| Dominio y cálculo | `payroll.py`, `expense_queries.py`, `excel_report.py`, `timezone.py`, `reclassify.py` | Liquidación semanal del chofer, reparto de gastos compartidos, informe anual Excel sobre la plantilla del usuario, fecha de negocio en Lima, reglas puras de reclasificación |
| Comprobantes y biblioteca | `invoices.py`, `documents_storage.py`, `document_previews.py`, `document_expiry_extractor.py`, `notifications_scheduler.py`, `business_assets.py` | OCR y registro de facturas, almacenamiento y extracción de texto de documentos, previews PDF con LibreOffice, detección de vencimientos con IA, reconciliación de avisos, logo y hoja membretada |
| Asistente Sia | `pipeline.py`, `intent.py`, `agent.py`, `formatter.py`, `prompts.py`, `tool_schemas.py`, `tool_executor.py`, `quick_completeness.py`, `llm_clients.py` | Orquestación de un turno de conversación, clasificación de intención, bucle de herramientas, redacción final, catálogo e implementación de las 25 herramientas, verificación de montos (versión en desarrollo), cliente HTTP común para OpenAI y DeepSeek |
| Facturación | `preliminares_bovapp.py` y el subpaquete `preliminares/` | Preliminares de factura: núcleo puro reutilizable (cálculo, descripción y PDF con PyMuPDF) e integración con el perfil, los clientes, el calendario, el historial y la herramienta de Sia |
| Voz | `stt.py`, `tts.py` | Sesiones de voz a texto con ElevenLabs y síntesis de voz, conversión de números a palabras |
| Generación de contenido | `documents.py`, `slide_previews.py`, `business_docs.py`, `generated_docs.py`, `pdf_uploads.py`, `dashboard_insights.py` | Render de diapositivas con Jinja2 y Playwright, previews de presentaciones, documentos de negocio DOCX y PDF, cachés temporales, adjuntos del chat, análisis del dashboard con IA |
| Almacenamiento | `object_storage.py` | Interfaz única `put_bytes`, `put_file`, `get_bytes`, `stream`, `delete`, `exists` y `checkout` sobre disco local o R2 |

### 5.4 Dependencias principales entre componentes

```mermaid
flowchart LR
    chatws["api/chat_ws"]
    voice["api/voice"]
    sttws["api/stt_ws"]
    inv["api/invoices"]
    lib["api/library"]
    share["api/share"]
    slides["api/slide_previews"]

    pipeline["pipeline"]
    intent["intent"]
    agent["agent"]
    formatter["formatter"]
    executor["tool_executor"]
    llm["llm_clients"]
    stt["stt"]
    tts["tts"]
    sinv["services/invoices"]
    dstore["documents_storage"]
    prev["document_previews"]
    expiry["document_expiry_extractor"]
    sched["notifications_scheduler"]
    ostore["object_storage"]
    sprev["services/slide_previews"]
    render["services/documents"]

    chatws --> pipeline
    chatws --> tts
    pipeline --> intent
    pipeline --> agent
    pipeline --> formatter
    agent --> executor
    agent --> llm
    intent --> llm
    formatter --> llm
    voice --> executor
    sttws --> stt
    inv --> sinv
    sinv --> llm
    sinv --> ostore
    lib --> dstore
    lib --> prev
    lib --> expiry
    dstore --> ostore
    prev --> ostore
    sched --> expiry
    expiry --> llm
    share --> slides
    slides --> sprev
    slides --> render
```

### 5.5 Convenciones transversales del backend

- **Sesión de base de datos por request.** `get_db()` abre una `AsyncSession` y cada endpoint llama a `commit()` de forma explícita. Los WebSockets no usan la dependencia: abren `SessionLocal()` para autenticar y, en el caso del chat, otra por cada turno de conversación.
- **Autenticación como dependencia.** Los endpoints de negocio declaran `Depends(get_current_user)`; las mutaciones agregan `dependencies=[Depends(require_csrf)]`.
- **Aislamiento por usuario.** Las tablas principales de negocio tienen `user_id`; las tablas hijas (`messages`, `expense_buses`, `document_buses`) heredan el dueño a través de su tabla padre. Ante un recurso ajeno la API responde 404 (no 403), con lo que no revela su existencia.
- **Errores.** `HTTPException` produce `{"detail": ...}`. Algunos conflictos 409 devuelven un `detail` estructurado (`name_conflict`, `linked_movement`, `duplicate`) para que el cliente decida la acción siguiente.
- **Archivos.** Primero se crea la fila para obtener el identificador, luego se guarda el archivo con clave `<prefijo>/<user_id>/<id>.<ext>`. En la mayoría de borrados y movimientos, el archivo físico se elimina después del commit y un fallo solo se registra como advertencia; algunos flujos (reemplazo de la factura de un movimiento, reemplazo del archivo de un documento, borrado de documentos y de carpetas en cascada) lo eliminan antes del commit.
- **Idempotencia ante reintentos.** Los movimientos entre Facturas y Documentos bloquean la fila con `SELECT ... FOR UPDATE`; un segundo request concurrente espera y termina en 404.
- **Fecha de negocio.** `today_lima()` de [timezone.py](../Backend/src/bovapp/services/timezone.py) representa el "hoy" del negocio; el contenedor corre en UTC.

---

## 6. Arquitectura de la web

La web es una SPA sin renderizado en servidor. Su arquitectura interna se organiza en cuatro niveles:

```mermaid
flowchart TB
    subgraph shell["Arranque y navegación"]
        mainx["main.tsx: QueryClient y BrowserRouter"]
        app["App.tsx: ThemeProvider, AuthProvider y rutas"]
        guard["ProtectedRoute y AppLayout"]
    end
    subgraph ui["Presentación"]
        pages["10 páginas"]
        comps["Componentes por dominio y SiaFab"]
    end
    subgraph state["Estado"]
        rq["TanStack Query: caché de datos del servidor"]
        ctx["Contextos: sesión, tema y barra lateral"]
        hooks["useChat, useStt y useTts"]
    end
    subgraph infra["Acceso al backend"]
        apits["api.ts: fetch con cookies y CSRF"]
        authst["authState.ts: token CSRF y aviso de 401"]
        wsbase["apiBase.ts: URL de WebSockets"]
    end
    backend["API BovApp"]

    mainx --> app --> guard --> pages --> comps
    app --> ctx
    pages --> rq
    comps --> rq
    pages --> hooks
    rq --> apits
    apits --> authst
    hooks --> wsbase
    apits --> backend
    wsbase --> backend
```

Rasgos principales:

- **Rutas protegidas.** [App.tsx](../Frontend/src/App.tsx) define `/login` y un layout protegido con nueve páginas (calendario, resumen, gastos, facturas, documentos, notificaciones, buses, asistente y perfil de la empresa); la raíz y cualquier ruta desconocida redirigen al calendario. No hay rutas con parámetros ni carga diferida de páginas.
- **Estado del servidor en TanStack Query.** Configuración global en [main.tsx](../Frontend/src/main.tsx): `staleTime` de 30 s y sin recarga al enfocar la ventana. No existe un store global adicional; el resto del estado es local o de contexto (`AuthProvider`, `ThemeProvider`, `SidebarPinProvider`).
- **Fachada de acceso.** [api.ts](../Frontend/src/lib/api.ts) expone una función por endpoint, casi todas sobre dos envoltorios (`http` para JSON y `httpForm` para multipart); las dos que deben interpretar un 409 como resultado (subida de documentos y movimiento de una factura a Documentos) llaman a `fetch` directamente con la misma política. Todas las llamadas usan `credentials: "include"`; las mutaciones agregan `X-CSRF-Token`. Un 401 invoca `triggerUnauthorized()`, que limpia la sesión local y lleva a `/login`.
- **Tiempo real por hooks.** [useChat.ts](../Frontend/src/lib/useChat.ts) mantiene un WebSocket por instancia (la página de chat y el botón flotante `SiaFab` abren conexiones propias), reconecta cada 1,5 s y no reconecta ante el cierre 1008 (no autorizado). [useStt.ts](../Frontend/src/lib/useStt.ts) captura el micrófono con un AudioWorklet que reduce el audio a PCM de 16 kHz. [useTts.ts](../Frontend/src/lib/useTts.ts) reproduce el MP3 que llega por el WebSocket del chat.
- **Visor público fuera de la SPA.** Las presentaciones compartidas no son una ruta de React: las sirve el backend en `/api/share/<token>`.

Detalle completo en [Documentación técnica del frontend web](09-frontend-web.md).

---

## 7. Arquitectura de la app Android

La app sigue el patrón MVVM con repositorios e inyección de dependencias con Hilt. Una sola `Activity` aloja toda la interfaz en Compose.

```mermaid
flowchart TB
    subgraph uiA["Interfaz"]
        act["MainActivity: splash, login o navegación"]
        screens["Pantallas Compose"]
        vms["18 ViewModels con StateFlow"]
    end
    subgraph dataA["Datos"]
        repos["Repositorios por dominio"]
        retro["BovApi: Retrofit y OkHttp"]
        authA["AuthInterceptor, TokenAuthenticator y SessionRefresher"]
        local["Persistencia local: TokenStore, escaneos, copia de la biblioteca y caché de archivos"]
    end
    subgraph voiceA["Subsistema de voz"]
        rec["AudioRecorder PCM 16 kHz"]
        wsA["SttClient y ChatWsClient"]
        batch["BatchSttClient"]
        play["TtsPlayer"]
    end
    mlk["ML Kit Document Scanner"]
    backendA["API BovApp"]

    act --> screens --> vms
    screens --> mlk
    vms --> repos
    vms --> wsA
    vms --> batch
    vms --> rec
    vms --> play
    vms --> retro
    repos --> retro
    repos --> local
    retro --> authA
    retro --> backendA
    batch --> retro
    wsA --> backendA
```

Rasgos principales:

- **Capas.** Pantallas Compose que observan `StateFlow` de ViewModels (`@HiltViewModel`), que a su vez usan repositorios `@Singleton` construidos sobre la interfaz Retrofit [BovApi.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/api/BovApi.kt). Los repositorios devuelven `Result<T>` y traducen los errores a mensajes en español. No existe una capa explícita de casos de uso.
- **Red.** [NetworkModule.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/di/NetworkModule.kt) configura OkHttp con `AuthInterceptor` (agrega `Authorization: Bearer`) y `TokenAuthenticator` (renueva el token ante un 401). La URL base es la constante `BASE_URL = "https://api.example.com/"` de [BovApiConfig.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/api/BovApiConfig.kt); no hay variantes de build por entorno.
- **Navegación.** Un único `NavHost` con rutas de texto y `startDestination` en la pantalla de voz; barra inferior con Inicio, Calendario, Hablar, Resumen y Más.
- **Persistencia local sin base de datos.** No se usa Room. Los tokens se guardan cifrados con `EncryptedSharedPreferences` (archivo `bovapp_secure_prefs`); la biblioteca de documentos tiene una copia offline en `library_offline.json`; los escaneos se guardan como PDF en `filesDir/scans` con un índice JSON; los archivos descargados de facturas y documentos se guardan en caché (los de documentos, con invalidación por `updated_at`).
- **Voz.** `VoiceRecorderViewModel` orquesta la grabación, la transcripción, el turno con Sia, la reproducción del audio y la confirmación de acciones. Las escrituras de confirmación corren en un ámbito de corrutinas que sobrevive al cierre de la pantalla (`writeScope`).
- **Escaneo.** Google ML Kit Document Scanner produce un PDF que se guarda primero en el teléfono y luego se sube a Facturas o Documentos (sección 10).

Detalle completo en [Documentación técnica de la app Android](10-app-android.md).

---

## 8. Comunicación entre componentes

### 8.1 Matriz de comunicación

| Origen | Destino | Protocolo | Credencial | Uso |
|---|---|---|---|---|
| SPA web | API (a través del rewrite `/api/:path*` de Vercel) | HTTPS, JSON y multipart | Cookie `bov_access` y header `X-CSRF-Token` en mutaciones | Toda la operación REST |
| SPA web | API (directo, URL de `VITE_API_URL`) | WSS | Cookie `bov_access` en el handshake | Chat `/api/chat/ws` y voz a texto `/api/stt/ws` |
| App Android | API | HTTPS, JSON y multipart | `Authorization: Bearer <access>` | Toda la operación REST |
| App Android | API | WSS | Token de acceso en el parámetro `?token=` | Chat y voz a texto |
| Navegador del visitante | API (vía el dominio web y su rewrite) | HTTPS GET | Token del enlace en la ruta | Visor público de presentaciones |
| API | PostgreSQL | Protocolo de PostgreSQL con asyncpg | Credenciales por variables de entorno | Persistencia |
| API | R2 | API S3 con `aioboto3` | Claves de acceso R2 | Archivos persistentes |
| API | OpenAI y DeepSeek | HTTPS con `httpx` (formato Chat Completions) | API key | Modelos de lenguaje y visión |
| API | ElevenLabs | WSS (voz a texto en tiempo real) y HTTPS (lotes y síntesis) | Header `xi-api-key` | Voz |

### 8.2 API REST

- Todas las rutas de negocio cuelgan de `/api`. Los cuerpos son JSON salvo las subidas de archivos (multipart). Las fechas viajan en formato ISO 8601 y los montos se manejan como `Decimal` en el backend.
- La autenticación admite dos transportes que conviven en la misma dependencia: cookie (web) o header Bearer (Android). La protección CSRF solo se exige a clientes que usan cookies (ver 9.1 y 9.2).
- Los errores siguen el formato estándar de FastAPI (`{"detail": ...}`) con mensajes en español; la validación produce 422.
- Los archivos persistentes se entregan siempre a través de la API (`StreamingResponse`); los clientes nunca acceden directamente a R2.

### 8.3 WebSocket del chat: `/api/chat/ws`

Implementado en [api/chat_ws.py](../Backend/src/bovapp/api/chat_ws.py). La autenticación se resuelve antes de aceptar la conexión con `get_user_from_ws`, que busca el token en este orden: header `Authorization: Bearer`, parámetro `?token=` y cookie `bov_access`. Si no hay usuario válido, el servidor cierra con código 1008. La web usa la cookie; Android usa el parámetro `?token=`.

Mensaje del cliente (uno por turno):

| Campo | Tipo | Significado |
|---|---|---|
| `type` | `"user_message"` | Obligatorio |
| `conversation_id` | entero o `null` | `null` crea una conversación nueva |
| `content` | texto | Mensaje del usuario, no vacío |
| `attachments` | lista opcional | `{"file_id", "kind"}` para adjuntos temporales o `{"invoice_id", "kind": "factura"}` para facturas ya subidas |
| `tts_enabled` | booleano | Si falta, se asume falso y no se genera audio |
| `quick_mode` | booleano | Verdadero activa el modo rápido de voz (solo lo envía Android) |

Mensajes del servidor, en el orden típico de un turno:

| Frame | Cuándo |
|---|---|
| `{"type": "assistant_ack", "content"}` | Solo en modo normal, si el clasificador de intención produjo un acuse breve; se envía antes de ejecutar el agente |
| `{"type": "tool_call", "name", "args", "result"}` | Uno por cada herramienta ejecutada, en vivo; en modo rápido se omiten las previsualizaciones que fallaron |
| `{"type": "ack", "conversation_id"}` | Si la conversación era nueva o el backend la reemplazó |
| `{"type": "assistant_message", "message_id", "content", "tool_calls"}` | Respuesta final; incluye la lista completa de herramientas para que el cliente arme las tarjetas desde un solo frame |
| Frame binario MP3 | Si `tts_enabled` es verdadero y hay texto; velocidad 1,2 en modo rápido y 1,0 en modo normal |
| `{"type": "error", "message"}` | Error del turno; la conexión sigue abierta |

La conexión procesa un turno a la vez. Cada turno persiste el mensaje del usuario y el del asistente (con sus `tool_calls`) en las tablas `conversations` y `messages`, de modo que web y Android comparten historial.

### 8.4 Voz a texto: `/api/stt/ws` y `/api/stt/transcribe`

El backend actúa como **proxy** entre el cliente y ElevenLabs Scribe para no exponer la API key en los clientes (motivo documentado en [api/stt_ws.py](../Backend/src/bovapp/api/stt_ws.py)).

| Modalidad | Endpoint | Entrada | Salida | Clientes |
|---|---|---|---|---|
| Tiempo real | `WS /api/stt/ws?lang=es&sample_rate=16000` | Frames binarios PCM 16 bits mono a 16 kHz; texto `{"type": "stop"}` al terminar | `ready`, `partial`, `final`, `error`, `closed` | Web y Android |
| Por lotes | `POST /api/stt/transcribe` | Archivo WAV multipart (máximo 5 MB) | `{"text", "language_code"}` | Android, como respaldo si el tiempo real no produjo texto |

Aguas arriba, el backend abre `wss://api.elevenlabs.io/v1/speech-to-text/realtime` con el modelo `scribe_v2_realtime` y confirmación por detección de silencio, o llama a la API REST con `scribe_v2` para el modo por lotes ([stt.py](../Backend/src/bovapp/services/stt.py)).

### 8.5 Texto a voz

- **Vía principal:** el MP3 viaja por el mismo WebSocket del chat, inmediatamente después de `assistant_message`. Antes de sintetizar, `numbers_to_spoken` convierte montos, fechas y porcentajes a palabras ([tts.py](../Backend/src/bovapp/services/tts.py)).
- **Vía auxiliar:** `POST /api/tts` devuelve `audio/mpeg` para un texto dado. En la web, la función `speak` de [useTts.ts](../Frontend/src/lib/useTts.ts) que lo usa está marcada como obsoleta y no se invoca; Android lo usa para leer en voz alta la nota del flujo de factura por voz.
- La síntesis es opcional en ambos clientes y está desactivada por defecto para no consumir créditos de ElevenLabs.

### 8.6 Resolución de direcciones por entorno

| Entorno | HTTP | WebSocket |
|---|---|---|
| Desarrollo web | `fetch("/api/...")` relativo; el proxy de Vite reenvía `/api` a `http://localhost:8000` con soporte de WebSocket ([vite.config.ts](../Frontend/vite.config.ts)) | Mismo origen que la página (`window.location.origin`) |
| Producción web | Vercel reescribe `/api/:path*` a `https://api.example.com/api/:path*`; para el navegador la API es del mismo origen y, con `AUTH_COOKIE_DOMAIN` vacío (valor por defecto), las cookies quedan en el dominio de la web | Vercel no reenvía WebSockets; `buildWsUrl` usa `VITE_API_URL` y se conecta directamente al backend ([apiBase.ts](../Frontend/src/lib/apiBase.ts)) |
| Android | `https://api.example.com/` fijo | La misma base con esquema `wss://` |

Que la cookie de sesión viaje en el handshake del WebSocket de producción depende de la configuración de dominio de las cookies (`AUTH_COOKIE_DOMAIN`) y del valor de `VITE_API_URL`, ambos definidos fuera del repositorio. No se pudo verificar en el código.

---

## 9. Flujos clave

### 9.1 Inicio de sesión y renovación en la web

```mermaid
sequenceDiagram
    participant U as Usuario
    participant W as SPA web
    participant A as API /api/auth
    participant DB as PostgreSQL

    U->>W: abre la aplicación
    W->>A: POST /api/auth/refresh con cookie bov_refresh
    alt refresh válido
        A->>DB: busca el usuario
        A-->>W: 200 con usuario y csrf_token, rota las tres cookies
        W->>W: guarda el token CSRF en memoria
    else sin cookie o token vencido
        A-->>W: 401
        W->>U: muestra la pantalla de login
        U->>W: email, contraseña y mantener sesión
        W->>A: POST /api/auth/login
        A->>DB: busca el usuario por email
        A->>A: verifica la contraseña con bcrypt
        A->>DB: actualiza last_login_at
        A-->>W: 200 con usuario y csrf_token, emite bov_access, bov_refresh y bov_csrf
    end
    W->>A: mutación con cookie bov_access y header X-CSRF-Token
    A->>A: require_csrf compara cookie bov_csrf y header
    A-->>W: respuesta
    Note over W,A: un 401 posterior limpia la sesión local y redirige a /login
```

| Cookie | `httpOnly` | Duración | Uso |
|---|---|---|---|
| `bov_access` | Sí | 480 minutos (`AUTH_ACCESS_TOKEN_MINUTES`) | JWT de acceso |
| `bov_refresh` | Sí | 7 días, o 30 días si se marcó "mantener sesión" | JWT de renovación |
| `bov_csrf` | No (la lee el JavaScript) | Igual que el refresh | Token de doble envío |

Observaciones:

- Los JWT se firman con HS256 por defecto (`AUTH_JWT_ALGORITHM`, [security.py](../Backend/src/bovapp/services/security.py)). Son sin estado: no hay tabla de tokens ni lista de revocación; el cierre de sesión solo elimina las cookies.
- La web renueva la sesión al cargar la aplicación (una sola llamada, deduplicada para el modo estricto de React en [useAuth.tsx](../Frontend/src/lib/useAuth.tsx)). No reintenta automáticamente tras un 401 durante la sesión: redirige al login.

### 9.2 Inicio de sesión y renovación en Android

```mermaid
sequenceDiagram
    participant U as Usuario
    participant R as AuthRepository
    participant T as TokenStore cifrado
    participant H as OkHttp con AuthInterceptor
    participant K as TokenAuthenticator
    participant A as API /api/auth

    Note over R,T: al abrir la app
    R->>T: lee tokens y último usuario
    alt hay token y usuario guardado
        R->>A: GET /api/auth/me en paralelo
        R->>R: espera hasta 3 s y si no hay respuesta entra con el usuario guardado
    else sin sesión
        R-->>U: estado LoggedOut, la app muestra el login
        U->>R: email y contraseña
        R->>A: POST /api/auth/login-mobile con remember_me verdadero
        A-->>R: access_token y refresh_token en el cuerpo
        R->>T: guarda tokens y usuario
    end
    H->>A: request con Authorization Bearer
    A-->>H: 401 por token vencido
    H->>K: authenticate
    K->>K: bloqueo compartido para evitar renovaciones simultáneas
    K->>A: POST /api/auth/refresh-mobile con un cliente sin interceptores
    alt renovación aceptada
        A-->>K: tokens nuevos
        K->>T: guarda tokens
        K-->>H: devuelve la request con el token nuevo
        H->>A: repite la request original
    else rechazada con 401 o 403
        K->>T: borra la sesión y la app vuelve al login
    else error transitorio de red
        K->>K: conserva los tokens y reporta sin conexión
    end
    Note over R,A: antes de abrir un WebSocket, SessionRefresher revisa el vencimiento del JWT y fuerza la renovación con GET /api/auth/me
```

| Aspecto | Web | Android |
|---|---|---|
| Transporte del token | Cookies `httpOnly` | Header `Authorization: Bearer` |
| Endpoints | `/api/auth/login`, `/refresh`, `/logout` | `/api/auth/login-mobile`, `/refresh-mobile` |
| CSRF | Obligatorio en mutaciones | No aplica: `require_csrf` omite la verificación si hay Bearer |
| Almacenamiento | Navegador (cookies) y token CSRF en memoria | `EncryptedSharedPreferences` con clave en Android Keystore, excluido del respaldo en la nube |
| Renovación | Al cargar la aplicación | Automática ante 401 (`TokenAuthenticator`) y preventiva antes de los WebSockets (`SessionRefresher`) |
| Duración del refresh | 7 o 30 días según "mantener sesión" | Siempre 30 días (`remember_me` fijo en verdadero) |
| Sin señal | No aplica | Entra con el último usuario validado |

Piezas Android: [AuthRepository.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/auth/AuthRepository.kt), [TokenStore.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/auth/TokenStore.kt), [AuthInterceptor.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/auth/AuthInterceptor.kt), [TokenAuthenticator.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/auth/TokenAuthenticator.kt), [SessionRefresher.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/auth/SessionRefresher.kt).

### 9.3 Registro por voz con previsualización y confirmación

Este es el flujo central del producto: el dueño dice, por ejemplo, "anota 500 soles de combustible para el P2R", ve una tarjeta con lo que Sia entendió y la confirma con "Listo". Ningún gasto, ingreso, día o tarifa se escribe en la base de datos hasta la confirmación; lo único que se persiste antes es el historial de la conversación.

```mermaid
sequenceDiagram
    participant U as Usuario
    participant APP as App Android
    participant STT as API voz a texto
    participant EL as ElevenLabs Scribe
    participant CH as API chat WS
    participant AG as Pipeline y agente
    participant OA as OpenAI gpt-5-mini
    participant DB as PostgreSQL
    participant CF as API /api/voice/confirm

    U->>APP: presiona el micrófono
    APP->>STT: abre WSS de voz a texto con token
    APP->>CH: abre WSS del chat por adelantado
    APP->>STT: audio PCM 16 kHz en fragmentos
    STT->>EL: reenvía el audio
    EL-->>STT: transcripción parcial y final
    STT-->>APP: partial y final
    U->>APP: suelta el micrófono
    alt el tiempo real produjo texto
        APP->>APP: usa ese texto de inmediato
    else sin texto
        APP->>STT: POST /api/stt/transcribe con el WAV completo
        STT-->>APP: texto
    end
    APP->>CH: user_message con quick_mode verdadero
    CH->>AG: run_chat_turn
    AG->>DB: inserta el mensaje del usuario, sin confirmar aún
    AG->>OA: prompt con la flota inyectada, 13 herramientas y tool_choice required
    OA-->>AG: llamadas a herramientas
    AG->>AG: execute_tool en dry_run devuelve previsualizaciones sin escribir
    AG-->>CH: frames tool_call
    CH-->>APP: frames tool_call
    opt montos mencionados sin registrar, versión en desarrollo
        AG->>OA: una ronda de recuperación con límite de 6 s
    end
    AG->>AG: confirmación redactada sin otra llamada al modelo
    AG->>DB: guarda el mensaje del asistente con sus tool_calls y confirma
    CH-->>APP: assistant_message con tool_calls
    opt bocina activada
        CH-->>APP: frame binario MP3
    end
    APP->>U: muestra tarjetas editables y reproduce el audio
    U->>APP: corrige si hace falta y toca Listo
    loop por cada acción, en secuencia
        APP->>CF: POST tool_name y args
        CF->>DB: execute_tool sin dry_run
        CF-->>APP: ok y resultado
    end
    APP->>U: Guardado
```

Puntos arquitectónicos del flujo:

- **Preparación anticipada.** Al empezar a grabar, la app abre en paralelo el WebSocket de voz a texto y el del chat, de modo que el handshake no queda en el camino crítico. Si el JWT está vencido, `SessionRefresher` lo renueva antes y el audio se sigue grabando mientras tanto.
- **Modo rápido del backend.** Con `quick_mode` verdadero, [pipeline.py](../Backend/src/bovapp/services/pipeline.py) omite el clasificador de intención y el redactor final; [agent.py](../Backend/src/bovapp/services/agent.py) usa OpenAI `gpt-5-mini` con `reasoning_effort="minimal"`, un subconjunto de 13 herramientas, la flota del usuario inyectada en el prompt (evita una ronda para consultar los buses) y `tool_choice="required"` en la primera ronda.
- **Previsualización sin efectos.** `execute_tool(..., dry_run=True)` solo afecta a las cuatro herramientas de `_DRY_RUN_AWARE_TOOLS`: `register_expense`, `register_extra_income`, `mark_day` y `change_tarifa` ([tool_executor.py](../Backend/src/bovapp/services/tool_executor.py)). Si todas las herramientas de una ronda (normalmente la primera) son previsualizaciones válidas, el turno se cierra sin otra llamada al modelo, salvo la ronda de recuperación de la versión en desarrollo, y el texto de confirmación se arma de forma determinista.
- **Confirmación sin modelo de lenguaje.** [api/voice.py](../Backend/src/bovapp/api/voice.py) ejecuta de verdad la herramienta con los argumentos de la tarjeta (que el usuario pudo editar) y solo acepta las cuatro herramientas anteriores. La app confirma las acciones en secuencia, se detiene en el primer error y quita de la tarjeta las ya guardadas para que un segundo "Listo" no las duplique.
- **Escrituras no previsualizadas.** El conjunto de voz también incluye `set_day_note`, `set_month_note`, `delete_expense` y `delete_extra_income`. Como no son conscientes de `dry_run`, en modo voz se ejecutan inmediatamente, sin tarjeta ni confirmación. Es una decisión de producto pendiente (ver [Decisiones técnicas, limitaciones y trabajo futuro](14-decisiones-y-limitaciones.md)).
- **Diferencia con el chat web.** En la web el turno pasa por tres etapas: clasificador de intención (OpenAI), agente con las 25 herramientas (DeepSeek) y redactor final (OpenAI); los saludos y la charla casual se responden solo con el clasificador. Allí las herramientas de escritura se ejecutan de inmediato, sin previsualización. El detalle de ambos modos está en [Asistente Sia](08-asistente-sia.md).

### 9.4 Subida de factura con OCR

```mermaid
sequenceDiagram
    participant C as Cliente web o Android
    participant API as API /api/invoices
    participant DB as PostgreSQL
    participant ST as Almacenamiento de objetos
    participant OCR as services/invoices
    participant OA as OpenAI

    C->>API: POST /api/invoices multipart, con force y archive opcionales
    API->>API: valida tamaño máximo 15 MB y tipo imagen, PDF o XML
    API->>API: calcula SHA-256 de los bytes
    API->>DB: busca factura archivada del usuario con el mismo hash
    alt duplicado exacto y sin force
        API-->>C: 201 con invoice nulo y duplicate_of
    else archivo nuevo
        API->>DB: inserta la factura y obtiene el id
        API->>ST: guarda invoices/USER/ID.ext
        API->>OCR: analyze_invoice
        alt XML de SUNAT
            OCR->>OCR: parser UBL 2.1 sin IA
        else PDF con texto
            OCR->>OA: modelo de texto con el contenido extraído
        else imagen o PDF escaneado
            OCR->>OA: modelo de visión con la imagen
        end
        OCR-->>API: datos extraídos o error
        API->>API: aplica datos y resuelve gasto o ingreso por el RUC del negocio
        API->>DB: commit
        API->>DB: busca posibles duplicados por RUC, serie y número
        API-->>C: 201 con factura, datos extraídos, avisos y posibles duplicados
    end
    C->>API: registrar como gasto o ingreso, o archivar con guardada verdadero
```

| Camino de lectura | Condición | Mecanismo | Modelo |
|---|---|---|---|
| XML | Comprobante electrónico SUNAT | Parser UBL 2.1 propio, confianza 1,0 | Ninguno |
| PDF con texto | Al menos 100 caracteres de texto vectorial | Texto extraído con PyMuPDF enviado al modelo | `OPENAI_MODEL` (por defecto `gpt-5.4-mini`) |
| PDF escaneado | Menos de 100 caracteres de texto | Rasterización de hasta 2 páginas y visión | `OPENAI_VISION_MODEL` (por defecto `gpt-4o`) |
| Imagen | JPG, PNG, WebP, HEIC y otros | Visión | `OPENAI_VISION_MODEL` |

Decisiones reflejadas en el flujo ([api/invoices.py](../Backend/src/bovapp/api/invoices.py), [services/invoices.py](../Backend/src/bovapp/services/invoices.py)):

- **OCR de mejor esfuerzo.** Si la lectura falla, la factura y el archivo se guardan igual y la respuesta incluye un `warning` para completar los datos a mano.
- **Deduplicación en dos niveles.** El duplicado exacto (mismo hash que una factura archivada) se detecta antes de gastar OCR y no crea nada salvo que se envíe `force`. El duplicado semántico (facturas anteriores del usuario, incluidos borradores, con el mismo RUC del emisor, serie y número, o con el mismo hash) solo genera un aviso.
- **Borradores con vencimiento.** La web sube sin `archive`: la factura nace como borrador (`guardada=False`), se archiva al guardarla o registrarla, y si el usuario cierra el detalle sin guardar se elimina. Android envía `archive=true` desde el módulo de Facturas y desde la subida de escaneos; el flujo de factura dentro de Sia sube sin ese parámetro y archiva al tocar "Solo guardar" o al registrar el gasto. Los borradores que quedan huérfanos los elimina la tarea periódica de limpieza tras 6 horas (sección 10).
- **Otras entradas al mismo servicio.** Adjuntar una factura a un gasto o ingreso ya existente (`/attach-to-expense`, `/attach-to-income`), adjuntarla en el chat (viaja como `invoice_id` y Sia la procesa con la herramienta `process_invoice`, sin repetir el OCR) y moverla desde Documentos (9.5).

### 9.5 Movimiento entre Documentos y Facturas (versión en desarrollo)

Un mismo archivo puede reclasificarse entre la biblioteca de Documentos y el módulo de Facturas sin volver a subirlo. Los bytes no cambian, por lo que el hash SHA-256 permite ubicar el archivo después del movimiento.

```mermaid
sequenceDiagram
    participant C as Cliente
    participant API as API /api/invoices
    participant DB as PostgreSQL
    participant ST as Almacenamiento de objetos
    participant OA as OpenAI

    C->>API: POST /api/invoices/from-document/ID
    API->>DB: SELECT del documento FOR UPDATE
    API->>API: valida tipo foto, PDF o XML
    API->>DB: busca factura archivada con el mismo hash
    alt ya existe y sin force
        opt remove_source verdadero
            API->>DB: guarda los metadatos del documento en la factura existente y borra el documento
        end
        API-->>C: duplicate_of, el documento se conserva si no se pidió remove_source
    else no existe
        API->>ST: copia los bytes a invoices/USER/ID.ext
        API->>OA: OCR de mejor esfuerzo
        API->>DB: crea la factura archivada con raw_extracted._from_document
        API->>DB: borra el documento en la misma transacción
        alt commit correcto
            API->>ST: borra el archivo y el preview del documento
            API-->>C: 201 con la factura y source_document_id
        else error
            API->>DB: rollback
            API->>ST: borra el archivo nuevo
            API-->>C: 502 No se pudo mover el documento
        end
    end
```

| Aspecto | Documento a Factura | Factura a Documento |
|---|---|---|
| Endpoint | `POST /api/invoices/from-document/{document_id}` | `POST /api/library/documents/from-invoice/{invoice_id}` |
| Bloqueo | `SELECT ... FOR UPDATE` del documento | `SELECT ... FOR UPDATE` de la factura |
| Conservación de datos | Guarda nombre, vencimiento, carpeta, alcance y buses en `raw_extracted["_from_document"]` | Restaura esos datos si la factura vino de Documentos |
| Conflictos | Duplicado exacto en Facturas: devuelve `duplicate_of` | 409 `linked_movement` si la factura está registrada como gasto o ingreso (el cliente elige `keep` o `delete`); 409 `duplicate` si el archivo ya está en Documentos |
| Tareas posteriores | OCR dentro del request | Programa el preview PDF y la detección de vencimiento |

Complementos:

- `GET /api/library/locate?sha256=` indica dónde vive hoy un archivo. Lo usa Android para que un reintento tras un corte de red no duplique el archivo: el `ScanUploader` consulta el hash antes de volver a subir o mover ([ScanUploader.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/scan/ScanUploader.kt)).
- Las reglas puras de nombres (nombre de archivo de la factura a partir del documento y nombre del documento a partir de la factura) están en [reclassify.py](../Backend/src/bovapp/services/reclassify.py) y tienen pruebas unitarias.

### 9.6 Avisos de vencimiento por tarea periódica

Los documentos de la biblioteca (SOAT, revisión técnica, licencias) pueden tener fecha de vencimiento. El sistema genera avisos cuando faltan 45 días o menos (`EXPIRING_SOON_WINDOW_DAYS = 45`) y cuando el documento ya venció.

```mermaid
sequenceDiagram
    participant L as lifespan de FastAPI
    participant S as notifications_scheduler
    participant X as document_expiry_extractor
    participant AI as DeepSeek y OpenAI visión
    participant DB as PostgreSQL
    participant API as API /api/notifications
    participant C as Clientes web y Android

    L->>S: crea la tarea al arrancar
    loop al arrancar y cada 6 horas
        S->>DB: lista usuarios
        loop por usuario
            S->>X: auto_extract_for_user con hasta 10 documentos
            X->>AI: busca la fecha de vencimiento en el texto
            X->>DB: UPDATE de la fecha solo si sigue vacía y la confianza es alta o media
            S->>DB: documentos que vencen en 45 días o menos
            S->>DB: crea, actualiza o elimina avisos
        end
    end
    loop cada 60 s mientras la vista está activa
        C->>API: GET /api/notifications/counts
        API->>DB: cuenta avisos vivos y no leídos
        API-->>C: total y unread
    end
```

Reglas de la reconciliación ([notifications_scheduler.py](../Backend/src/bovapp/services/notifications_scheduler.py)):

| Situación del documento | Aviso | Severidad |
|---|---|---|
| Sin fecha de vencimiento o con más de 45 días por delante | Ninguno | |
| Vence entre hoy y dentro de 45 días | `document_expiring_soon` | `warn` |
| Ya venció | `document_expired` | `error` |

- **Idempotencia.** La reconciliación compara el conjunto deseado con los avisos vigentes: crea los faltantes, actualiza título y cuerpo (los días restantes cambian a diario) y elimina los que ya no corresponden, por ejemplo tras renovar un documento. Un índice único parcial en PostgreSQL (`uq_notifications_user_kind_doc_alive`, sobre `user_id`, `kind` y `related_document_id` con `dismissed_at IS NULL`) garantiza un solo aviso vivo por documento y tipo.
- **Descartes respetados.** Un aviso descartado no se recrea salvo que el documento se edite después o cambie de tipo (de "por vencer" a "vencido").
- **Disparadores adicionales.** Al subir, reemplazar o mover un documento sin fecha, el backend programa la detección de vencimiento en segundo plano (`schedule_expiry_extraction`). Los PDF sin texto útil (menos de 25 caracteres extraídos) se leen primero con visión (`gpt-4o`, hasta 3 páginas). El aviso se materializa en la siguiente reconciliación, que también puede solicitarse con `POST /api/notifications/reconcile`: la web lo ofrece como botón en la página de notificaciones y Android lo llama después de editar un documento.
- **Entrega.** No hay notificaciones push: los avisos se consultan por HTTP. La web consulta el contador cada 60 s desde la barra lateral; Android lo hace cada 60 s mientras hay una vista que lo observa (`MoreViewModel`).

### 9.7 Compartir una presentación por enlace

Sia puede generar presentaciones (diapositivas HTML de 1280 x 720 renderizadas con plantillas Jinja2). El dueño puede compartirlas con alguien sin cuenta mediante un enlace de solo lectura revocable.

```mermaid
sequenceDiagram
    participant O as Dueño en la web
    participant W as SPA web
    participant API as API BovApp
    participant DB as PostgreSQL
    participant TMP as Caché en /tmp
    participant V as Visitante

    O->>W: toca Compartir en la tarjeta de la presentación
    W->>API: POST /api/share con resource_type slide_preview y resource_ref igual al preview_id
    API->>TMP: load_preview_for_user valida que el preview sea del usuario
    API->>DB: busca un enlace activo para ese preview
    alt existe
        API-->>W: el mismo token
    else no existe
        API->>DB: inserta shared_links con token de 256 bits
        API-->>W: token y share_path
    end
    W->>O: URL con el origen de la web más share_path
    O->>V: envía el enlace por WhatsApp, correo u otro medio
    V->>API: GET /api/share/TOKEN a través del dominio web
    API->>DB: enlace activo y dueño
    alt preview en caché
        API->>TMP: lee el preview
    else caché vencida
        API->>DB: busca generate_slide_preview en los últimos 500 mensajes del dueño
        API->>API: vuelve a renderizar las diapositivas con el logo actual
    end
    API-->>V: HTML del visor con CSP y nonce
    loop por diapositiva visible
        V->>API: GET /api/share/TOKEN/slides/N
        API-->>V: HTML en iframe sandbox allow-scripts
    end
    O->>W: Dejar de compartir
    W->>API: POST /api/share/TOKEN/revoke
    API->>DB: marca revoked_at y el enlace deja de responder
```

Propiedades de la solución ([api/share.py](../Backend/src/bovapp/api/share.py), [api/slide_previews.py](../Backend/src/bovapp/api/slide_previews.py)):

- **Token de capacidad.** `secrets.token_urlsafe(32)` (256 bits). No hay endpoint de listado ni forma de enumerar enlaces. Un token inexistente y uno revocado producen la misma respuesta 404.
- **El visor lo sirve el backend.** No forma parte de la SPA. Nunca usa la sesión del visitante: siempre renderiza el contenido del dueño del enlace y no acepta plantillas ni datos por la URL.
- **Aislamiento.** El visor se sirve con `Content-Security-Policy` restrictiva y nonce por request, `Cache-Control: no-store`, `X-Robots-Tag: noindex, nofollow` y `Referrer-Policy: no-referrer`. Cada diapositiva va en un `iframe` con `sandbox="allow-scripts"` sin `allow-same-origin` (origen opaco, sin acceso a cookies) y su propia CSP con `default-src 'none'` y sin `connect-src`, por lo que no puede enviar datos por fetch, XHR ni beacon; solo admite estilos y scripts en línea, recursos `data:` y las hojas de estilo y fuentes de Google Fonts.
- **Contenido reconstruible.** El preview en `/tmp` es solo una caché de 24 horas. La fuente de verdad es el mensaje del asistente persistido en `messages.tool_calls`, lo que hace que el enlace sobreviva a redespliegues. Si se borra la conversación, el enlace deja de funcionar ("Esta presentación ya no está disponible") en cuanto la caché de `/tmp` ya no tiene el preview: al vencer sus 24 horas o tras un redespliegue.
- **Vigencia.** El enlace es permanente hasta que se revoca; no tiene TTL. El backend registra `view_count` y `last_viewed_at` como telemetría de mejor esfuerzo.

---

## 10. Procesos en segundo plano

El sistema no usa colas de mensajes ni workers externos. Todo el trabajo asíncrono se ejecuta dentro del proceso de Uvicorn con `asyncio`, o en los clientes.

### 10.1 Backend

| Proceso | Disparador | Frecuencia | Qué hace | Código |
|---|---|---|---|---|
| Inicialización del almacenamiento | `lifespan` | Una vez al arrancar | Crea el backend de almacenamiento (local o R2) y registra cuál está activo | [main.py](../Backend/src/bovapp/main.py), [object_storage.py](../Backend/src/bovapp/services/object_storage.py) |
| Superadministrador inicial | `lifespan`, si existen `BOOTSTRAP_ADMIN_EMAIL` y `BOOTSTRAP_ADMIN_PASSWORD` | Una vez al arrancar | Si no hay ningún superadministrador, crea o promueve uno y su perfil de negocio | [main.py](../Backend/src/bovapp/main.py) |
| Limpieza de borradores de facturas | `lifespan`, si `INVOICE_DRAFT_CLEANUP_INTERVAL_MINUTES > 0` | Al arrancar y cada 60 min por defecto (mínimo 60 s) | Borra facturas con `guardada=False` de más de 6 h (`INVOICE_DRAFT_TTL_HOURS`), fila y archivo | `_invoice_draft_cleanup_loop` en [main.py](../Backend/src/bovapp/main.py) |
| Reconciliación de avisos | `lifespan` | Al arrancar y cada 6 h (valor fijo en el código) | Detección de vencimientos con IA (hasta 10 documentos por usuario) y reconciliación de avisos | [notifications_scheduler.py](../Backend/src/bovapp/services/notifications_scheduler.py) |
| Preview PDF de documentos Office | `asyncio.create_task` tras subir, reemplazar o mover un documento | Por evento | Convierte DOCX, XLSX, PPTX y similares a PDF con LibreOffice (límite de 60 s) y lo guarda en el almacenamiento | [document_previews.py](../Backend/src/bovapp/services/document_previews.py) |
| Detección de vencimiento | `asyncio.create_task` tras subir, reemplazar o mover un documento sin fecha que tenga texto extraído o sea PDF | Por evento | Extrae la fecha con DeepSeek (y visión para PDF escaneados) y la guarda solo si el campo sigue vacío | [document_expiry_extractor.py](../Backend/src/bovapp/services/document_expiry_extractor.py) |

Consecuencias de ejecutar las tareas dentro del proceso:

- **Una instancia por worker.** El contenedor de producción arranca Uvicorn con `--workers 2`, y en ese modo cada proceso worker ejecuta su propio `lifespan` (comportamiento de Uvicorn deducido de la configuración; no se observó en ejecución). Por eso la limpieza de borradores y la reconciliación de avisos corren una vez por worker, y el arranque del superadministrador se evalúa dos veces. La reconciliación es idempotente y el índice único parcial impide avisos vivos duplicados; el candado que evita conversiones duplicadas de previews (`asyncio.Lock` por documento) solo protege dentro de un proceso.
- **Tareas por evento no persistentes.** Si el contenedor se reinicia en medio de una tarea `create_task`, esta se pierde. El diseño lo compensa: la detección de vencimientos se reintenta en la siguiente pasada periódica y el preview PDF se genera bajo demanda cuando se solicita `GET /api/library/documents/{id}/preview.pdf`.

### 10.2 Clientes

| Cliente | Proceso | Comportamiento |
|---|---|---|
| Web | Contador de notificaciones | Consulta `GET /api/notifications/counts` cada 60 s ([Sidebar.tsx](../Frontend/src/components/Sidebar.tsx)) |
| Web | Lista de conversaciones | Consulta `GET /api/conversations` cada 5 s mientras la página del asistente está abierta |
| Web | Reconexión del chat | Reintenta cada 1,5 s sin límite, salvo cierre 1008 |
| Android | Contador de avisos | Cada 60 s solo mientras alguna vista lo observa ([MoreViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/more/MoreViewModel.kt)) |
| Android | Subida de escaneos | Cola local con estados; reintenta al recuperar la red (`NetworkCallback`) y aplica una espera de 15 min a los errores que no son de red ([ScanUploader.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/scan/ScanUploader.kt)) |
| Android | Confirmaciones de voz y archivado de facturas | Corren en `writeScope`, un ámbito que sobrevive al cierre de la pantalla de Sia |

---

## 11. Datos y almacenamiento

### 11.1 Base de datos relacional

- PostgreSQL con 22 tablas. Casi todas las tablas de negocio llevan `user_id` con `ON DELETE CASCADE`, lo que implementa un aislamiento multiusuario lógico dentro de un único esquema.
- El esquema evoluciona con Alembic: 21 migraciones en cadena lineal cuya cabeza es `e8c2f4a6b971` (agranda `business_profiles.cuenta_bancaria` a 120 caracteres). La anterior, `b6d4f2a8c913` (preliminares de factura), tampoco está aplicada en ningún entorno: las dos se despliegan juntas sobre `a7f1c3e9d520`, de enlaces compartidos. Se aplican automáticamente al arrancar el contenedor; si fallan, el backend no inicia.
- Los tipos enumerados se crean como `ENUM` nativos de PostgreSQL con los nombres en mayúsculas; la API expone los valores en minúsculas.

El diagrama entidad-relación y el detalle de cada tabla están en [Modelo de datos](05-modelo-de-datos.md).

### 11.2 Almacenamiento de objetos

| Contenido | Clave |
|---|---|
| Documentos de la biblioteca | `documents/{user_id}/{document_id}.{ext}` |
| Previews PDF de documentos Office | `document_previews/{user_id}/{document_id}.pdf` |
| Facturas | `invoices/{user_id}/{invoice_id}.{ext}` |
| Logo y hoja membretada | `business_assets/{user_id}/...` |

Con el backend local, la ruta física es `STORAGE_LOCAL_BASE` (por defecto `/app/data`) más la clave. Con R2, la operación `checkout` descarga el objeto a un archivo temporal para las herramientas que necesitan una ruta local; en el código actual la usa la conversión de previews con LibreOffice.

### 11.3 Almacenamiento temporal

| Uso | Directorio | Vigencia |
|---|---|---|
| Adjuntos del chat | `/tmp/bovapp_uploads` | 1 hora, máximo 10 MB por archivo |
| Documentos generados por Sia | `/tmp/bovapp_generated` | 24 horas, regenerables desde la base de datos al descargarlos (`messages.tool_calls`; las preliminares de factura, desde `preliminares_factura`) |
| Previews de presentaciones | `/tmp/bovapp_slide_previews` | 24 horas, reconstruibles desde la base de datos |

### 11.4 Persistencia en los clientes

- **Web.** Solo preferencias en `localStorage` (tema, tono cálido, barra lateral fijada, voz silenciada, lista de conversaciones colapsada). La sesión vive en cookies y el token CSRF en la cookie `bov_csrf` y en memoria.
- **Android.** Tokens cifrados (`bovapp_secure_prefs`), preferencia de voz (`bovapp_voice_prefs`), conversación activa de Sia con vencimiento de 6 horas sin uso (`bovapp_voice_conv`), copia offline de la biblioteca (`library_offline.json`), escaneos en `filesDir/scans` y caché de archivos descargados en `cacheDir/remote_files`.

---

## 12. Decisiones arquitectónicas principales

Las decisiones se reconstruyeron a partir del código, sus comentarios y el historial de git. La columna "Alternativa" indica la opción con la que se contrasta cada decisión: cuando el código, un comentario o la documentación anterior del proyecto (`ARCHITECTURE.md`) registran una versión previa, se señala como tal; en los demás casos es la alternativa de diseño habitual, sin que exista constancia de que se haya evaluado formalmente. Del mismo modo, cuando la columna "Motivo" no cita un comentario o un docstring, el motivo se infiere de la estructura del código. El registro completo, con fechas y evidencia, está en [Decisiones técnicas, limitaciones y trabajo futuro](14-decisiones-y-limitaciones.md).

| Id | Decisión | Alternativa | Motivo | Consecuencias |
|---|---|---|---|---|
| AD-01 | Un único backend FastAPI asíncrono, organizado como monolito modular, para web y Android | Un backend por cliente | Una sola implementación de las reglas de negocio y un solo despliegue | Algunos endpoints son exclusivos de un cliente (`/api/home/snapshot`, `/api/auth/login-mobile`, `/api/voice/confirm`) |
| AD-02 | Chat sobre WebSocket con frames de progreso y audio | Request y response HTTP | Mostrar el acuse, cada herramienta ejecutada y la respuesta, y entregar el MP3 en la misma conexión ([chat_ws.py](../Backend/src/bovapp/api/chat_ws.py)) | Un turno a la vez por conexión; la autenticación se resuelve en el handshake |
| AD-03 | Modelos de IA elegidos por tarea: DeepSeek para el agente del chat web y la detección de vencimientos; OpenAI para intención, redacción, visión y análisis; `gpt-5-mini` para voz | Un único modelo para todo. Versión previa del modo de voz: `gpt-4o-mini` (aún citado en el docstring de `run_agent`) | Según los comentarios de [agent.py](../Backend/src/bovapp/services/agent.py): DeepSeek es más económico y suficiente para el chat largo, y `gpt-5-mini` con razonamiento mínimo responde en unos 0,4 a 1 s | Dos proveedores y dos claves; un cliente HTTP común con el formato de OpenAI y reintentos ante errores de red y HTTP 429, 500, 502, 503 y 504 ([llm_clients.py](../Backend/src/bovapp/services/llm_clients.py)) |
| AD-04 | Voz con previsualización (`dry_run`) y confirmación explícita por `POST /api/voice/confirm`, que ejecuta la herramienta sin modelo de lenguaje | Escritura directa desde el agente, como ocurre en el chat web | Confirmación con latencia mínima y posibilidad de cancelar sin dejar registros en la base de datos (docstring de [api/voice.py](../Backend/src/bovapp/api/voice.py)) | Solo cuatro herramientas son previsualizables; notas y borrados por voz se ejecutan de inmediato |
| AD-05 | Voz a texto a través de un proxy WebSocket propio hacia ElevenLabs Scribe, con modo por lotes de respaldo en Android | Conexión directa del cliente al proveedor. La documentación anterior preveía Whisper de OpenAI | No exponer la API key en el cliente y centralizar reintentos y errores (docstring de [api/stt_ws.py](../Backend/src/bovapp/api/stt_ws.py)) | El backend mantiene una conexión de salida por cada sesión de voz |
| AD-06 | Doble transporte de credenciales: cookies `httpOnly` con CSRF de doble envío para la web y Bearer para Android, sobre el mismo motor de JWT | Cookies también en el móvil | Un atacante de otro origen no puede fijar headers personalizados, por lo que el Bearer no necesita CSRF (docstring de [services/auth.py](../Backend/src/bovapp/services/auth.py)) | JWT sin estado: no hay revocación del lado del servidor |
| AD-07 | Aislamiento multiusuario por columna `user_id` en las tablas principales (las tablas hijas lo heredan de su tabla padre) | Esquema o base de datos por usuario | El modelo de usuario está preparado para varios usuarios aunque hoy opera prácticamente con uno (docstring de `models/user.py`) | La placa y el alias de los buses son únicos a nivel global, no por usuario |
| AD-08 | Abstracción de almacenamiento con implementaciones local y R2 | Guardar archivos directamente en el disco del contenedor, como describía la documentación anterior (`/app/data`) | Desarrollo sin cuenta en la nube y producción en R2 sin costos de egreso (docstring de [object_storage.py](../Backend/src/bovapp/services/object_storage.py)) | Las herramientas que requieren una ruta local descargan el objeto a un temporal |
| AD-09 | Tareas periódicas y por evento dentro del proceso con `asyncio` | Cola de tareas con workers externos | Simplicidad operativa: no requiere servicios adicionales | Ejecución duplicada con varios workers; Redis queda declarado sin uso |
| AD-10 | Migraciones aplicadas en el arranque del contenedor, con fallo rápido | Migraciones manuales, como describía la documentación anterior | Un esquema desactualizado puede corromper datos; es preferible que el contenedor no arranque (comentario de [entrypoint.sh](../Backend/entrypoint.sh)) | Un error de migración impide arrancar el backend |
| AD-11 | Visor público servido por el backend con token de 256 bits, CSP e `iframe` aislado | Enviar el archivo PDF o exponer una ruta de la SPA | Permitir que una persona sin cuenta vea una presentación en solo lectura sin acceso a la sesión del dueño (docstring de [api/share.py](../Backend/src/bovapp/api/share.py)) | Enlaces permanentes hasta su revocación |
| AD-12 | Previews de presentaciones reconstruibles desde `messages.tool_calls`; `/tmp` actúa solo como caché de 24 h | Guardar los renders en almacenamiento persistente | El preview no expira mientras exista la conversación, con un costo de latencia solo en el primer acceso tras vencer la caché (docstring de [api/slide_previews.py](../Backend/src/bovapp/api/slide_previews.py)) | Borrar una conversación invalida sus enlaces públicos en cuanto el preview sale de la caché de `/tmp` |
| AD-13 | Lectura de facturas en tres caminos (XML sin IA, PDF con texto, visión) con deduplicación por hash antes del OCR | Un solo camino basado en visión | El XML de SUNAT se procesa sin IA, de forma más rápida y precisa; el PDF con texto se envía como texto por ser más económico (comentarios de [services/invoices.py](../Backend/src/bovapp/services/invoices.py)) | Los borradores requieren una tarea de limpieza |
| AD-14 | Web en Vercel con rewrite de `/api` y WebSocket directo al backend | Servidor propio con proxy inverso (VPS con Docker y nginx en la documentación anterior) | El rewrite deja la API en el mismo origen que la web para HTTP; Vercel no reenvía WebSockets (comentario de [apiBase.ts](../Frontend/src/lib/apiBase.ts)) | La cookie del WebSocket de producción depende de la configuración de dominio |
| AD-15 | Android con funcionamiento parcial sin señal: sesión optimista, copia local de la biblioteca y escaneos que se guardan primero en el teléfono, con idempotencia por hash | Aplicación que exige conexión permanente | Uso del teléfono sin señal o con señal débil, caso que prevén los comentarios de [AuthRepository.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/auth/AuthRepository.kt) y [ScanUploader.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/scan/ScanUploader.kt); no consta como requisito formal | Estados de sincronización más complejos en el cliente |

---

## 13. Limitaciones arquitectónicas conocidas

Las siguientes limitaciones se derivan directamente de la arquitectura descrita. Su análisis y el trabajo futuro asociado están en [Decisiones técnicas, limitaciones y trabajo futuro](14-decisiones-y-limitaciones.md).

- **Tareas duplicadas por worker.** Con dos workers, las tareas periódicas y el arranque del superadministrador se ejecutan una vez por proceso.
- **Estado efímero en `/tmp`.** Los adjuntos del chat se pierden en cada redespliegue; los documentos generados por Sia y las presentaciones se reconstruyen desde `messages.tool_calls`, con un costo de latencia en el primer acceso y solo mientras exista la conversación.
- **Escrituras de voz sin confirmación.** Las notas y los borrados solicitados por voz se ejecutan sin previsualización.
- **Cachés de la web no invalidadas por Sia.** Las acciones que Sia ejecuta en el chat web no invalidan las consultas de calendario, dashboard o gastos; los datos se actualizan al vencer el `staleTime` o al navegar.
- **Código Android fuera de control de versiones.** La carpeta `Bovapp/` no está en git ni tiene repositorio propio.
- **Infraestructura declarada sin uso.** Redis figura en la configuración y en docker-compose, pero el código no lo utiliza.
