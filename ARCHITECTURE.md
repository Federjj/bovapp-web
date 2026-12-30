# BovApp — Documentación Técnica Completa

> Aplicación de gestión de flota de buses con asistente de voz IA.
> Construida para Ramiro (Trujillo, Perú) para reemplazar el Excel manual
> con el que llevaba las cuentas de sus tres buses (K1R, P2R, G5S).

---

## Tabla de contenidos

1. [Visión General](#1-visión-general)
2. [Stack Tecnológico](#2-stack-tecnológico)
3. [Arquitectura](#3-arquitectura)
4. [Estructura del Repositorio](#4-estructura-del-repositorio)
5. [Backend](#5-backend)
6. [Frontend](#6-frontend)
7. [Sia — El Asistente IA](#7-sia--el-asistente-ia)
8. [Módulos de Negocio](#8-módulos-de-negocio)
9. [Autenticación y Seguridad](#9-autenticación-y-seguridad)
10. [Storage de Archivos](#10-storage-de-archivos)
11. [Background Tasks](#11-background-tasks)
12. [Migraciones de Base de Datos](#12-migraciones-de-base-de-datos)
13. [Deployment](#13-deployment)
14. [Variables de Entorno](#14-variables-de-entorno)
15. [Escalabilidad](#15-escalabilidad)
16. [Próximos Pasos](#16-próximos-pasos)

---

## 1. Visión General

### El problema
El usuario final (Ramiro) gestionaba a mano una flota de buses interprovinciales
en Trujillo, Perú. Llevaba:
- Tarifas variables por bus (a veces cambia el precio del flete)
- Días trabajados / no trabajados / sin registro
- Gastos diarios por bus (combustible, peajes, sueldo, etc.)
- Gastos compartidos entre varios buses (ej. una factura de neumáticos para los 3)
- Ingresos extra (viajes privados, fletes especiales)
- Facturas físicas y digitales (boletas, SOAT, RT, etc.)
- Documentos del negocio (contratos, escrituras, pólizas)

Todo en Excel + carpeta de Drive desorganizada. Difícil de consultar, propenso a errores.

### La solución
**BovApp** es una webapp full-stack con:

- **Calendario por bus** estilo "Excel mejorado" — marcás cada día como trabajado/no
  trabajado, asigna tarifa vigente, calcula ganancia
- **Dashboard** con KPIs, proyecciones, ranking de buses, breakdown de gastos,
  comparativa año a año
- **Gestión de gastos** compartidos (factura de neumáticos: 50% al k1r y 50% al p2r)
  y extracurriculares (administrativos sin bus)
- **Facturas con OCR** — sacás foto a la boleta, la app extrae los datos y la
  registra como gasto automáticamente
- **Biblioteca de documentos** con carpetas anidadas y previews reales para
  DOCX/XLSX/PPTX
- **Notificaciones automáticas** de vencimientos (SOAT, RT, pólizas)
- **Asistente IA "Sia"** que entiende español peruano, soporta voz, y puede:
  - Consultar el calendario, dashboard, gastos
  - Registrar gastos por voz ("combustible k1r 150 soles")
  - Procesar facturas con OCR
  - Generar reportes en PDF/PPTX y documentos de negocio (contratos, cotizaciones)
  - Leer documentos y avisar de vencimientos próximos
  - Auto-extraer fechas de vencimiento de PDFs escaneados con Vision OCR

### Target de usuarios
- Microempresarios del rubro transporte en Perú (1-10 buses)
- Especialmente pensado para usuarios que **no son técnicos** — la voz es la
  interfaz principal, la UI es secundaria

---

## 2. Stack Tecnológico

### Backend
| Tecnología | Versión | Para qué |
|---|---|---|
| **Python** | 3.12 | Runtime |
| **FastAPI** | ≥0.115 | Framework web async |
| **Uvicorn** | ≥0.32 | ASGI server |
| **SQLAlchemy** | ≥2.0 (async) | ORM con `Mapped[]` typing |
| **asyncpg** | ≥0.30 | Driver async Postgres |
| **Alembic** | ≥1.14 | Migraciones de schema |
| **Pydantic** | ≥2.10 | Validación de schemas |
| **Redis** | 5.x | (Reservado para cache futuro / queues) |
| **PyJWT + passlib + bcrypt** | — | Auth |
| **httpx** | ≥0.28 | Cliente HTTP para LLM/TTS |
| **websockets** | ≥13 | WS para chat y STT |
| **PyMuPDF (fitz)** | ≥1.24 | Rasterizar PDFs (preview + Vision OCR) |
| **pypdf** | ≥5 | Manipulación PDF (letterhead overlay) |
| **openpyxl** | ≥3.1 | Generación de reportes Excel |
| **python-pptx** | ≥1.0 | Generación de PPTX editables |
| **python-docx** | ≥1.1 | Generación de DOCX de negocio |
| **Playwright (Chromium)** | ≥1.40 | HTML→PDF (reportes con letterhead) |
| **Jinja2** | ≥3.1 | Templates de HTML para reportes |
| **markdown** | ≥3.7 | Markdown→HTML para documentos de negocio |
| **Pillow** | ≥10 | Procesamiento de imágenes (logo, watermark) |

### Frontend
| Tecnología | Versión | Para qué |
|---|---|---|
| **React** | 18.3 | UI |
| **TypeScript** | 5.6 | Tipado |
| **Vite** | 5.4 | Build + dev server con HMR |
| **TailwindCSS** | 3.4 | Estilos con tokens de design system |
| **React Router DOM** | 6.28 | Routing |
| **TanStack Query** | 5.62 | Data fetching + cache |
| **Lucide React** | 0.460 | Icons |
| **Framer Motion** | 12 | Animaciones de transición |
| **Recharts** | 3.8 | Gráficos del dashboard |
| **React Markdown** | 10 | Render markdown en mensajes del chat |
| **remark-gfm** | 4 | Tablas markdown estilo GitHub |

### Infraestructura
| Tecnología | Versión | Para qué |
|---|---|---|
| **PostgreSQL** | 16-alpine | BD principal |
| **Redis** | 7-alpine | Reservado (cache futuro) |
| **Docker Compose** | — | Orquestación local |
| **LibreOffice (writer/calc/impress)** | 25.2 | Conversión Office↔PDF en el server |
| **Java JRE headless** | — | Filtros LibreOffice (charts) |

### LLM / IA externa
| Provider | Modelo | Para qué |
|---|---|---|
| **DeepSeek** | `deepseek-reasoner` | Agent principal (tools + reasoning) |
| **OpenAI** | `gpt-5.4-mini` | Intent classifier + formatter |
| **OpenAI** | `gpt-4o` (Vision) | OCR de facturas, PDFs escaneados, imágenes |
| **ElevenLabs** | `eleven_turbo_v2_5` | TTS (Bella, voz femenina multilingüe) |
| **ElevenLabs** | Scribe v2 | STT (transcripción de voz del usuario) |

---

## 3. Arquitectura

### Diagrama de alto nivel

```
┌──────────────────┐
│  Browser         │
│  ┌────────────┐  │
│  │ React SPA  │  │  ← Vite dev / build estático
│  └─────┬──────┘  │
│        │ WS/HTTP │
└────────┼─────────┘
         │
         │ cookies httpOnly (JWT)
         │ X-CSRF-Token header
         ▼
┌──────────────────────────────────────────┐
│  FastAPI (uvicorn)                       │
│  ┌────────────────────────────────────┐  │
│  │ Routers (/api/*)                   │  │
│  │ ├─ REST endpoints                  │  │
│  │ └─ WebSocket /api/chat/ws          │  │
│  ├────────────────────────────────────┤  │
│  │ Services                           │  │
│  │ ├─ Pipeline (intent → agent → fmt) │  │
│  │ ├─ Tool executor (15+ tools)       │  │
│  │ ├─ LLM clients (DeepSeek/OpenAI)   │  │
│  │ ├─ Generadores (PDF/PPTX/DOCX)     │  │
│  │ ├─ OCR pipeline                    │  │
│  │ └─ Schedulers async (lifespan)     │  │
│  ├────────────────────────────────────┤  │
│  │ Models (SQLAlchemy 2.0 async)      │  │
│  └────────────────────────────────────┘  │
└─────┬──────────────┬────────────┬────────┘
      │              │            │
      │              │            │
      ▼              ▼            ▼
   ┌──────┐      ┌───────┐    ┌────────────┐
   │ PG16 │      │ Redis │    │ /app/data  │
   └──────┘      └───────┘    │ (volumen)  │
                              └────────────┘
                                     │
       Llamadas externas             │
       ──────────────────            │ Archivos:
       • DeepSeek API                │  - documents/{user}/{id}.{ext}
       • OpenAI API (Vision/STT)     │  - document_previews/...
       • ElevenLabs TTS              │  - invoices/...
                                     │  - generated_docs/...
                                     │  - business_logos/...
                                     │  - letterheads/...
```

### Capas

1. **Frontend SPA**: React app servida por Vite. Habla con el backend vía
   REST + WebSocket. Cookies httpOnly para auth.

2. **API Layer (`bovapp.api.*`)**: Routers FastAPI por dominio. Cada uno valida
   con Pydantic + chequea ownership por `user_id`.

3. **Services Layer (`bovapp.services.*`)**: Lógica de negocio, integraciones
   externas (LLM, TTS), generación de documentos, OCR.

4. **Models Layer (`bovapp.models.*`)**: SQLAlchemy 2.0 con tipado moderno
   (`Mapped[]`, `mapped_column`).

5. **Data Layer**: Postgres (data relacional) + filesystem (`/app/data` volumen
   persistente para archivos binarios).

### Patrón de request típico
```
1. Browser → POST /api/expenses
   - cookie access_token  → middleware valida JWT  → User cargado
   - X-CSRF-Token         → middleware compara con cookie csrf_token
2. Router valida body (Pydantic) + ownership (user_id)
3. Service ejecuta lógica (cálculos, side effects)
4. Repo guarda en Postgres
5. Response Pydantic → JSON
```

### Patrón del chat de Sia
```
1. Browser conecta WebSocket /api/chat/ws
2. User manda { type: "user_message", content: "..." }
3. Backend:
   a. Pipeline.run_chat_turn():
      ├─ Intent (clasifica chitchat vs execute, devuelve acknowledgment)
      ├─ Si execute: Agent (loop tool_calling con DeepSeek)
      │  └─ Para cada tool_call: TOOL_EXECUTORS[name](args, db, user_id)
      └─ Formatter (humaniza la respuesta final)
   b. WS streama eventos al cliente:
      - ack          → "Te estoy ayudando..."
      - tool_call    → cada tool ejecutada (frontend muestra cards)
      - assistant_message → texto final
4. Persiste user_message + assistant_message en `messages` table
```

---

## 4. Estructura del Repositorio

```
BovApp/
├── docker-compose.yml         ← postgres + redis + api
├── ARCHITECTURE.md            ← este archivo
│
├── Backend/
│   ├── Dockerfile             ← Python 3.12 + LibreOffice + Playwright
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── alembic/
│   │   └── versions/          ← 21 migraciones (ordenadas por dependencia)
│   └── src/bovapp/
│       ├── main.py            ← FastAPI app + lifespan + routers
│       ├── config.py          ← Settings con pydantic-settings
│       ├── db.py              ← AsyncEngine + SessionLocal
│       ├── api/               ← 23 routers FastAPI (un archivo por dominio)
│       ├── models/            ← 13 SQLAlchemy models
│       ├── schemas/           ← Pydantic schemas (request/response)
│       └── services/          ← 26 servicios (lógica + integraciones)
│
└── Frontend/
    ├── package.json
    ├── tailwind.config.ts     ← design tokens
    ├── vite.config.ts
    ├── index.html
    └── src/
        ├── App.tsx            ← Router + AuthProvider
        ├── main.tsx
        ├── pages/             ← 10 pages (una por ruta)
        ├── components/
        │   ├── AppLayout.tsx + Sidebar + TopBar + ProtectedRoute + ui.tsx
        │   ├── buses/ calendar/ chat/ dashboard/
        │   ├── documents/ gastos/ invoices/
        ├── lib/
        │   ├── api.ts         ← todas las llamadas HTTP/REST
        │   ├── types.ts       ← TypeScript types (espejo de schemas)
        │   ├── authState.ts   ← CSRF token state (no-React)
        │   ├── useAuth.tsx    ← context React
        │   ├── useChat.ts     ← hook WebSocket del chat
        │   ├── useStt.ts useTts.ts useFileDrop.ts
        │   └── format.ts      ← formatters de fecha/moneda
        └── styles/
            ├── index.css      ← entry de Tailwind
            └── tokens.css     ← variables CSS del design system
```

---

## 5. Backend

### 5.1 Modelos de Datos

Todos los modelos heredan de `Base` + `TimestampMixin` (created_at, updated_at).

#### `User`
- `id: UUID` (PK)
- `email, display_name, password_hash` (auth)
- `is_superadmin: bool`, `is_default: bool` (legacy single-user)
- `last_login_at`
- Relación: `business_profile: BusinessProfile`

#### `BusinessProfile` (1:1 con User)
Datos de la empresa para generar documentos de negocio.
- `razon_social, ruc, giro_negocio, regimen_tributario`
- `direccion, ciudad, provincia, telefono, email`
- Datos del representante legal (nombres, DNI, cargo)
- `cuenta_bancaria, cci`
- `logo_path, letterhead_path` (archivos en disco)

#### `Bus`
- `id: int` (PK autoincrement)
- `user_id: UUID` (FK)
- `placa, alias, modelo` (unique)
- Relaciones: `tarifas`, `records`, `expenses`

#### `Tarifa` (precio del flete, vigencia por rango)
- `bus_id, valor: Decimal, fecha_inicio, fecha_fin` (null = vigente)

#### `DailyRecord` (un día trabajado/no por bus)
- `bus_id, fecha, trabajado: bool`
- `tarifa_aplicada_id` (la tarifa vigente ese día)
- `notas, created_by` (manual / voice / sia)

#### `Expense`
- `bus_id: nullable` (null para extracurricular)
- `fecha, descripcion, monto, categoria: enum`
- `scope: ExpenseScope` (`un_bus / varios_buses / todos_los_buses / extracurricular`)
- Relación: `bus_links: list[ExpenseBus]` (M:N para compartidos)

#### `ExpenseBus` (join para gastos compartidos)
- `expense_id, bus_id, monto_parte: Decimal` (PK compuesta)

#### `ExtraIncome` (ingresos sueltos: viajes privados, fletes)
- `bus_id, fecha, descripcion, monto, created_by`

#### `Invoice` (Fase 6 — OCR de facturas)
- File: `file_path, file_mime, file_kind: enum (image/pdf/xml)`, `file_sha256`
- OCR extracted: `kind: enum (gasto/ingreso/indeterminado)`,
  `emisor_razon_social, emisor_ruc, serie, numero, fecha_factura, monto_total, moneda`
- `descripcion, raw_extracted: JSON, confidence_score`
- Vinculación: `bus_id, expense_id, extra_income_id` (al registrar movimiento)
- `guardada: bool` (false = borrador, se limpia tras TTL)

#### `MonthlyNote`
- `bus_id, year, month, contenido` (notas de cierre de mes por bus)

#### `Conversation` + `Message`
- Conversation: `title, last_message_at`
- Message: `role: enum (user/assistant/tool/system)`, `content`,
  `tool_calls: JSON`, `tool_call_id, name, model, tokens_*`
- Permite reconstruir el contexto del chat (incluyendo cards inline como
  slide_previews) desde la BD.

#### `Folder` (Fase 10 — biblioteca de documentos)
- Self-ref: `parent_folder_id` (NULL = raíz)
- Unique: `(user_id, parent_folder_id, name)`

#### `Document`
- Metadata: `name, description, fecha_subida, fecha_vencimiento`
- `folder_id: nullable` (ON DELETE SET NULL)
- File: `file_path, file_mime, file_extension, file_size_bytes,
  original_filename, file_sha256`
- `extracted_text: Text` (cache de texto para Sia / extractor de fechas)
- `scope: DocumentScope` (`un_bus / varios_buses / todos_los_buses / general`)
- `bus_id` (para UN_BUS) + `bus_links: DocumentBus` (M:N para varios)

#### `DocumentBus` (join)
- `(document_id, bus_id)` PK compuesta

#### `Notification` (Fase 10.4)
- `kind: NotificationKind` (DOCUMENT_EXPIRING_SOON / DOCUMENT_EXPIRED)
- `severity: NotificationSeverity` (INFO / WARN / ERROR)
- `title, body, related_document_id`
- `seen_at, dismissed_at, triggered_at`
- **Índice único parcial** `WHERE dismissed_at IS NULL` sobre
  `(user_id, kind, related_document_id)` — evita duplicados en cada pasada
  del scheduler.

### 5.2 Endpoints REST

Todos están bajo `/api/`. Resumen exhaustivo:

#### Auth (`/api/auth`)
- `POST /login` `{email, password, remember_me}` → setea cookies
- `POST /refresh`
- `POST /logout`
- `GET /me`
- `POST /register` (solo superadmin)

#### Buses (`/api/buses`)
- `GET /`, `GET /{id}`, `POST /`, `PATCH /{id}`, `DELETE /{id}`

#### Tarifas (`/api/tarifas`)
- CRUD estándar + `POST /change` (cambia tarifa y re-aplica a records existentes
  según scope: solo futuros, este mes, etc.)

#### Records (`/api/records`)
- CRUD diario por bus

#### Calendar (`/api/calendar?bus_id=&year=&month=`)
- Devuelve la grilla mensual con días + gastos + ingresos + totales calculados

#### Monthly Notes (`/api/monthly-notes`)
- `GET ?bus_id=&year=&month=`
- `PUT` (upsert)

#### Expenses (`/api/expenses`)
- `GET /` con filtros: `scope, bus_ids, categoria, desde, hasta,
  monto_min, monto_max, con_factura, q`
- CRUD individual con soporte para `bus_shares` (compartidos)

#### Extra Incomes (`/api/extra-incomes`)
- CRUD estándar

#### Dashboard (`/api/dashboard`)
- `GET /?desde=&hasta=&bus_ids=` → KPIs principales
- `GET /trend?months=12&bus_ids=` → datos para gráfico de tendencia
- `GET /projection?months_ahead=3&lookback=6` → proyección lineal
- `GET /caja-chica?months_to_cover=3` → cuánto guardar de reserva
- `GET /year-over-year?year=` → comparativa vs año anterior

#### Reports (`/api/reports`)
- `GET /download?bus_id=&year=` → Excel anual con cálculos macros
- `GET /download-zip?bus_ids=&year=` → ZIP con un Excel por bus

#### Invoices (`/api/invoices`) — Fase 6
- `POST /` → upload + OCR + duplicate detection
- `GET /`, `GET /{id}`, `GET /{id}/file`, `GET /{id}/duplicates`
- `PATCH /{id}`, `DELETE /{id}`
- `POST /{id}/register-as-expense` → crea Expense vinculado
- `POST /{id}/register-as-income` → crea ExtraIncome vinculado
- `POST /attach-to-expense/{id}` y `/attach-to-income/{id}` → upload + vincular
- `POST /{id}/link-to-expense/{id}` → vincular existentes
- `GET /for-movement?expense_id=` → factura vinculada a un movimiento

#### Business (`/api/business`)
- `GET/PUT /profile` (todos los datos de la empresa)
- `POST/GET/DELETE /profile/logo`
- `POST/GET/DELETE /profile/letterhead`
- `GET /regimenes`

#### Conversations (`/api/conversations`)
- `GET /`, `GET /{id}`, `POST /`, `DELETE /{id}`

#### Chat WS (`/api/chat/ws`)
- WebSocket bidireccional para el chat con Sia

#### STT WS (`/api/stt/ws`)
- WebSocket para transcripción de voz en tiempo real (ElevenLabs)

#### TTS (`/api/tts`)
- `POST` → genera audio con ElevenLabs

#### Uploads (`/api/uploads`) — adjuntos temporales del chat
- `POST /pdf` → guarda PDF/DOCX/PPTX/XLSX/XML temporal con TTL 1h
- `GET /{file_id}`, `GET /{file_id}/text`, `GET /{file_id}/file`
- `DELETE /{file_id}`

#### Documents (`/api/documents`) — documentos generados por Sia
- `POST /generate` → genera DOCX/PDF de negocio
- `GET /manifest` → preview del contenido
- `GET /{download_id}/download` → descarga

#### Slide Previews (`/api/slide-previews`)
- `GET /{preview_id}` → meta
- `GET /{preview_id}/slides/{index}` → HTML del slide individual
- `GET /{preview_id}/download/{format}` → PDF o PPTX persistente
- `POST /{preview_id}/export` (legacy)

#### Library (`/api/library`) — biblioteca de documentos (Fase 10)
- **Folders**:
  - `GET /folders` con `parent_folder_id, in_root`
  - `POST /folders` (auto-rename silencioso si choca)
  - `PATCH /folders/{id}` (auto-rename si choca)
  - `GET /folders/{id}/summary` (counts directos + recursivos)
  - `DELETE /folders/{id}?cascade=` (con bulk delete de docs descendientes)
- **Documents**:
  - `GET /documents` con muchos filtros (folder_id, in_root, q, extension,
    bus_ids, scope, vence_antes, vence_despues, vencidos)
  - `GET /documents/{id}`, `GET /documents/{id}/file` (inline)
  - `GET /documents/{id}/text` (texto extraído)
  - `GET /documents/{id}/preview.pdf` (LibreOffice DOCX/XLSX → PDF cacheado)
  - `POST /documents` (multipart, con `?on_conflict=auto_rename|replace`)
  - `PATCH /documents/{id}`, `DELETE /documents/{id}`

#### Notifications (`/api/notifications`) — Fase 10.4
- `GET /` con filtros (unread_only, include_dismissed, kind)
- `GET /counts` (para el badge del sidebar)
- `POST /{id}/seen`, `POST /mark-all-seen`
- `DELETE /{id}` (dismiss / archivar)
- `POST /reconcile` (forzar pasada inmediata)

### 5.3 Servicios (`bovapp.services.*`)

| Archivo | Responsabilidad |
|---|---|
| `agent.py` | Loop de tool calling con DeepSeek. Recibe instrucción, ejecuta tools en loop hasta respuesta final. Persiste tool_calls en `Message.tool_calls`. |
| `intent.py` | Clasifica el mensaje del usuario como `chitchat` o `execute`. Devuelve también un `acknowledgment` que se manda al cliente al instante. |
| `formatter.py` | Humaniza la respuesta final del agent — la transforma en lenguaje natural fluido para TTS. |
| `pipeline.py` | Orquesta intent → agent → formatter. Maneja attachments del chat (adjuntos). |
| `tool_schemas.py` | Las 24 definiciones JSON Schema (OpenAI function calling format) que se le pasan al LLM. |
| `tool_executor.py` | Implementación Python de cada tool. Dict `TOOL_EXECUTORS` mapea name → función. |
| `prompts.py` | System prompts para intent, agent y formatter. Reglas de tono, sección de bibliotecas, ejemplos. |
| `llm_clients.py` | `LLMClient` para APIs estilo OpenAI Chat Completions. Singletons `openai_client()` y `deepseek_client()`. |
| `auth.py` | `get_current_user`, `require_csrf`, `DEFAULT_USER_ID` (legacy). |
| `security.py` | `hash_password`, `verify_password` (bcrypt). `create_access_token`, `decode_token`, `new_csrf_token`. |
| `documents.py` | (Legacy) generador de documentos auto en formato Jinja2. |
| `business_docs.py` | Genera DOCX + PDF de negocio (contratos, cotizaciones, cartas) con membretado. Usa python-docx + Playwright HTML→PDF + pypdf overlay del letterhead. |
| `generated_docs.py` | Storage de los documentos generados con download_id temporal (24h). Persistente vía regeneración desde `Message.tool_calls`. |
| `slide_previews.py` | Modo "Slides": templates Jinja2 con CSS de paginación. Genera HTML individual por slide + PDF/PPTX. PPTX se hace con python-pptx nativo (editable). |
| `excel_report.py` | Reporte anual por bus con openpyxl (preserva macros del template). |
| `expense_queries.py` | Helpers para queries de gastos (totales por categoría, etc.). |
| `pdf_uploads.py` | Storage temporal de adjuntos del chat (PDF/DOCX/PPTX/XLSX/XML) con TTL 1h. Extractores de texto: `_extract_text_pdf`, `_extract_text_docx`, etc. Vision OCR para PDFs escaneados. |
| `documents_storage.py` | Storage persistente del módulo Documentos (Fase 10.1). Función `ocr_pdf_with_vision` para PDFs escaneados (Fase 10.4.6). |
| `document_previews.py` | Conversión DOCX/XLSX/PPTX → PDF con LibreOffice headless. Cache en disco + lock por document_id para concurrencia. Pre-genera al upload. |
| `document_expiry_extractor.py` | Auto-extrae fecha de vencimiento de docs con LLM (Fase 10.4.5). Prompt especializado para SOAT/RT peruanos. Vision OCR fallback. |
| `notifications_scheduler.py` | Reconciliación periódica de notificaciones de vencimiento. Loop async cada 6h. Crea / actualiza / elimina notifs según estado actual. También dispara batch de auto-expiry. |
| `invoices.py` | OCR de facturas (GPT-4o Vision). Detección de duplicados (sha256 + RUC+serie+número). Cleanup de borradores huérfanos. |
| `stt.py` | Wrapper para la transcripción con ElevenLabs Scribe. |
| `tts.py` | Wrapper para ElevenLabs. |
| `timezone.py` | Helpers `today_lima()`, `now_lima()` (UTC-5). |

### 5.4 Schemas (`bovapp.schemas.*`)

Pydantic schemas para validar requests y serializar responses. Un archivo
por dominio: `bus, calendar, conversation, daily_record, dashboard, document,
expense, extra_income, invoice, monthly_note, notification, tarifa`.

Todos usan `ConfigDict(from_attributes=True)` para mapear desde SQLAlchemy.

---

## 6. Frontend

### 6.1 Estructura

```
src/
├── App.tsx              ← <Routes> + <AuthProvider>
├── main.tsx             ← <BrowserRouter> + QueryClient
│
├── pages/               ← una página = una ruta
│   ├── LoginPage         /login
│   ├── DashboardPage     /dashboard
│   ├── CalendarPage      /calendar
│   ├── GastosPage        /gastos
│   ├── InvoicesPage      /invoices
│   ├── ChatPage          /chat
│   ├── DocumentsPage     /documents
│   ├── NotificationsPage /notifications
│   ├── BusesPage         /buses
│   └── BusinessProfilePage /business
│
├── components/
│   ├── AppLayout        ← outlet con sidebar + topbar
│   ├── Sidebar          ← nav + badge notifs + user menu
│   ├── TopBar           ← title + eyebrow + action slot
│   ├── ProtectedRoute   ← redirect a /login si no hay sesión
│   ├── ui.tsx           ← Card, Button, IconButton, Amount, Eyebrow
│   │
│   ├── buses/           ← BusModal
│   ├── calendar/        ← DayDetail, Notes, TarifaModal, DownloadReportModal
│   ├── chat/            ← MessageBubble, ChatInput, ConversationList,
│   │                       PendingTurn, SlidePreviewCard, InvoiceChatCard,
│   │                       ReportFormatCard, ToolCallCard
│   ├── dashboard/       ← KpiCard, BusRanking, TrendChart, FilterBar,
│   │                       ExpensesBreakdown, BudgetProjection,
│   │                       CajaChicaWidget, AiInsightsSection,
│   │                       YearOverYearChart
│   ├── documents/       ← FolderTree, FolderCard, DocumentCard,
│   │                       DocumentDetailModal (con preview Office),
│   │                       UploadDocumentModal (con dup detection),
│   │                       DocumentScopeFields, DeleteFolderDialog,
│   │                       shared.tsx (icons + helpers)
│   ├── gastos/          ← GastoFilters + shared
│   └── invoices/        ← InvoiceCard, InvoiceDetailModal, InvoiceFilters,
│                          InvoicePreviewModal, InvoiceDuplicateDialog,
│                          EditMovementModal, RegisterMovementModal,
│                          PickInvoiceModal, MovementQuickViewModal,
│                          RegisteredMovementCard,
│                          ConfirmInvoiceDeleteDialog
│
├── lib/
│   ├── api.ts           ← objeto `api` con TODOS los métodos HTTP
│   ├── types.ts         ← TypeScript types (~200 líneas)
│   ├── authState.ts     ← CSRF token state (no-React, leído por api.ts)
│   ├── useAuth.tsx      ← React context con login/logout/user
│   ├── useChat.ts       ← hook WebSocket del chat (manejo de estados)
│   ├── useStt.ts        ← hook STT (mic + WS ElevenLabs)
│   ├── useTts.ts        ← hook TTS (queue + AudioElement)
│   ├── useFileDrop.ts   ← hook drag&drop genérico
│   └── format.ts        ← formatSoles, monthLabel, presetRange, ...
│
└── styles/
    ├── index.css        ← @tailwind + base
    └── tokens.css       ← :root { --teal-*, --fg-*, ... }
```

### 6.2 Design System (`tokens.css` + `tailwind.config.ts`)

**Paleta**:
- **Brand**: azul petróleo (`--teal-400: #14525E` y escala 50→700)
- **Neutrals**: `--ink, --fg-1..4, --line, --surface, --bg, --bg-deep`
- **Semánticos**: `--worked` (verde), `--not-worked` (rojo), `--no-record` (gris),
  `--warn` (ámbar)

**Tipografía**:
- Sans: **Manrope** (400-800)
- Mono: **JetBrains Mono** (para soles "S/", placas, montos)

**Border radius**: `sm: 4px, md: 12px, lg: 20px, pill: 999px`

**Shadows**: `1, 2, 3, mic` (la última para el botón de mic flotante)

**Easing**: `out-soft = cubic-bezier(0.2, 0.8, 0.2, 1)`

### 6.3 Patrones del frontend

**Data fetching**: TanStack Query con queryKeys por dominio:
- `["buses"]`, `["calendar", busId, year, month]`,
  `["library", "documents", filters]`, `["notification-counts"]`, etc.
- `refetchInterval: 60_000` en queries que tienen que estar frescas (notif badge)
- `staleTime` ajustado por dominio

**Mutations**: con `useMutation` + `queryClient.invalidateQueries` en onSuccess.

**Auth**: cookie httpOnly (servidor) + CSRF token en localStorage (frontend
recupera y manda en X-CSRF-Token). El interceptor en `api.ts` lo agrega
automáticamente a métodos mutating.

**WebSocket**: `useChat.ts` mantiene el WS abierto, hace queue de mensajes
optimistas (user puede mandar mientras pending). Eventos del server:
`ack, assistant_ack, tool_call, assistant_message, error`.

---

## 7. Sia — El Asistente IA

### 7.1 Pipeline del chat

```
User message
   │
   ▼
┌─────────────────────────────────────┐
│ INTENT (OpenAI gpt-5.4-mini)        │
│  ─ Clasifica chitchat vs execute    │
│  ─ Genera acknowledgment ("Te ayudo")│
│  ─ Si execute: reformula como       │
│    instruction para el agent        │
└───────────┬─────────────────────────┘
            │
   ┌────────┴────────┐
   │                 │
chitchat          execute
   │                 │
   │                 ▼
   │      ┌─────────────────────────────┐
   │      │ AGENT (DeepSeek reasoner)   │
   │      │  Loop tool_calling:         │
   │      │  • LLM dice tool_calls      │
   │      │  • Server ejecuta tools     │
   │      │  • Result se le da al LLM   │
   │      │  • Vuelta… hasta respuesta  │
   │      └───────────┬─────────────────┘
   │                  │
   ▼                  ▼
┌─────────────────────────────────────┐
│ FORMATTER (OpenAI gpt-5.4-mini)     │
│  Humaniza la respuesta final para   │
│  que suene natural por TTS          │
└───────────┬─────────────────────────┘
            │
            ▼
       User ve respuesta + escucha TTS
```

### 7.2 Tools disponibles (24)

#### Lectura
1. `list_buses` — lista de buses con id, alias, placa
2. `query_calendar` — resumen mensual de un bus (días, gastos, ganancia)
3. `query_dashboard` — totales agregados con filtros
4. `query_projection` — proyección lineal a N meses
5. `get_business_profile` — datos de la empresa

#### Escritura — calendario/finanzas
6. `register_expense` — un_bus / varios_buses / todos_los_buses / extracurricular
7. `register_extra_income`
8. `mark_day` — trabajado / no trabajado
9. `set_day_note`, `set_month_note`
10. `change_tarifa` — con scope (futuros / mes / siempre)
11. `delete_expense`, `delete_extra_income`

#### Documentos generados
12. `generate_slide_preview` — preview inline modo Slides (con descarga PDF/PPTX)
13. `generate_business_document` — DOCX + PDF formal (contratos, cotizaciones,
    cartas) con membretado
14. `ask_report_format` — pregunta al user qué formato quiere (slides /
    documento / ambos) con botones

#### Adjuntos del chat
15. `analyze_uploaded_pdf` — lee PDF/DOCX/PPTX/XLSX/XML adjuntado al chat,
    con Vision para PDFs escaneados e imágenes embebidas

#### Facturas (OCR)
16. `process_invoice` — muestra los datos extraídos de una factura adjuntada
17. `register_invoice_expense` — crea el Expense vinculado
18. `register_invoice_income` — crea el ExtraIncome vinculado

#### Biblioteca de documentos (Fase 10.3)
19. `list_documents` — busca docs con filtros (q, extension, bus, scope,
    vencimiento)
20. `read_document` — devuelve el texto extraído de un doc
21. `update_document_expiry` — cachea fecha encontrada en el campo oficial
22. `find_expiring_documents` — atajo: docs que vencen en ≤N días con
    `days_until_expiry` calculado

### 7.3 Prompts (resumen)

**Intent** (`_INTENT_SYSTEM_TEMPLATE`):
- Personalidad de Sia (cálida, profesional, español peruano)
- Reglas estrictas anti-jerga ("papá", "loco", "broker", etc.)
- Decide kind: `chitchat` o `execute`
- Maneja seguimientos afirmativos ("sí", "dale", "muestrame")
- Resuelve fechas relativas ("la semana pasada", "este mes")
- Sin markdown en los campos de la intent (acknowledgment y final_response
  son texto plano)

**Agent** (`_AGENT_SYSTEM_TEMPLATE`):
- Reglas de uso de tools (cómo resolver bus_id, no usar count como id)
- Categorías y scopes de gastos
- Sección extensa de "🟦 ADJUNTOS DEL USUARIO" con flujo obligatorio
- Sección "🧾 PROCESAMIENTO DE FACTURAS" con árbol de decisiones
- Sección "📚 BIBLIOTECA DE DOCUMENTOS" con flujo para vencimientos (incl.
  leer el PDF si no hay fecha registrada, cachear con `update_document_expiry`)
- Sección "📝 FORMATO MARKDOWN" — permite tablas, listas, negrita;
  prohíbe headers
- Sección "GENERACIÓN DE DOCUMENTOS DE NEGOCIO" con prohibiciones (no
  cuestionario, no preguntar permiso, escribir contenido completo en markdown)

**Formatter** (`_FORMATTER_SYSTEM_TEMPLATE`):
- Toma la respuesta cruda del agent y la hace natural para TTS
- Mantiene los chips inline (download_id, preview_id) intactos

---

## 8. Módulos de Negocio

### 8.1 Buses + Tarifas
**Modelos**: `Bus`, `Tarifa`.
**Concepto**: cada bus tiene una secuencia de tarifas con fechas. La tarifa
"vigente" en una fecha dada es la que tiene `fecha_inicio ≤ X` y
`(fecha_fin IS NULL OR fecha_fin ≥ X)`. El servicio `change_tarifa` permite
cambiar con scope: solo futuros / desde este mes / siempre.

### 8.2 Calendario + Records
**Modelos**: `DailyRecord`, `MonthlyNote`.
**Endpoint**: `GET /api/calendar?bus_id=&year=&month=`.

Devuelve `CalendarMonth` con:
- `days[]`: 28-31 entries, cada uno con `trabajado, tarifa_valor, notas`
- `expenses[]`, `extra_incomes[]` del mes
- `expenses_by_category[]`
- `totals`: dias_trabajados, ganancia_bruta_tarifa,
  extra_incomes_total, ganancia_bruta_total, perdida_potencial,
  total_gastos, ganancia_liquida
- `monthly_note`

**Frontend**: `CalendarPage` con grilla 7x6, click en día abre `DayDetail`,
botón de tarifa, sección de notas.

### 8.3 Dashboard
Múltiples widgets que consultan endpoints distintos:
- **KpiCard**: ganancia bruta, gastos totales, ganancia líquida
- **BusRanking**: mejor / peor bus por ganancia
- **TrendChart**: línea de ganancia líquida a 12 meses
- **ExpensesBreakdown**: pie/bar por categoría
- **BudgetProjection**: proyección a 3 meses con regresión simple
- **CajaChicaWidget**: cuánta plata guardar para cubrir X meses
- **YearOverYearChart**: comparativa mensual vs año anterior
- **AiInsightsSection**: (placeholder para futuras insights de Sia)

### 8.4 Gastos (Fase 9)
**Tipos**:
- `un_bus`: gasto del k1r → suma a sus pérdidas
- `varios_buses`: factura compartida → reparto custom o equitativo
- `todos_los_buses`: ej. lubricantes para los 3
- `extracurricular`: contador, oficina, trámites — no atribuido a ningún bus

**UI**: `GastosPage` con filtros: scope, buses, categoría, rango fechas,
montos min/max, con factura, búsqueda libre.

### 8.5 Ingresos Extra
Viajes privados, fletes especiales, etc. Siempre atribuidos a UN bus
(scope no aplica). Suman a ganancia bruta del bus.

### 8.6 Facturas / OCR (Fase 6)
**Flow al subir**:
1. User adjunta JPG/PNG/PDF/XML SUNAT
2. Backend calcula sha256 → busca duplicado exacto
3. Si no es duplicado → llama a **GPT-4o Vision** con prompt OCR
4. Extrae: emisor, RUC, serie, número, fecha, monto, descripción, items,
   sugerencia_categoria
5. Detecta duplicados semánticos (mismo RUC + serie + número)
6. Devuelve `InvoiceUploadResult` con flags `needs_date, needs_bus,
   warning, possible_duplicates`

**Estados**:
- Borrador (`guardada=False`): se limpia tras 6h con scheduler
- Guardada (`guardada=True`): aparece en el listado
- Registrada (`expense_id` o `extra_income_id` != null): vinculada a un movimiento

**Vinculación bidireccional**: una factura puede tener un Expense o ExtraIncome
asociado; cada Expense puede mostrar SU factura.

### 8.7 Documentos (Fase 10)
La estrella del trabajo reciente. Cubre 6 fases:

**10.1 Backend core**: Folder + Document + DocumentBus, migración,
storage en `/app/data/documents/{user_id}/{id}.{ext}`, extracción de texto
al upload (PDF/DOCX/PPTX/XLSX/XML).

**10.2 Frontend**:
- Árbol de carpetas anidadas con expand/collapse
- Grid con FolderCards + DocumentCards
- Breadcrumbs + botón back
- Drag&drop global
- Filtros (q, extensión, buses, scope, vencimiento)
- Búsqueda global toggle
- **UploadDocumentModal** con duplicate detection estilo Windows
  (mantener ambos / reemplazar / cancelar, auto-rename "(1)" "(2)"...)
- **DocumentDetailModal** con preview real:
  - PDF: iframe nativo
  - Imágenes: `<img>`
  - DOCX/XLSX/PPTX/etc.: LibreOffice → PDF cacheado en iframe
  - XML/TXT: texto extraído
- **DeleteFolderDialog** con summary de contenido + bulk delete real
- Auto-rename silencioso de carpetas (crear + renombrar)
- Navegación inteligente al borrar (redirige al padre)
- Botón "+" del árbol crea en la carpeta seleccionada actualmente

**10.3 Tools de Sia**: list_documents, read_document, update_document_expiry,
find_expiring_documents + prompt con flujo de vencimientos.

**10.3.2 Markdown tables**: remark-gfm + estilos custom para que las tablas
de Sia se vean lindas.

**10.4 Notificaciones**: ver siguiente sección.

### 8.8 Chat con Sia
**Pages/components**:
- `ChatPage` (3 columnas): conversation list / messages / pending turn / input
- `MessageBubble`: render con react-markdown + tool cards inline
- `ChatInput`: text + mic + attachment (drag&drop o picker)
- `useChat`: WS hook con queue de mensajes optimistas

**Cards inline en mensajes del assistant**:
- `SlidePreviewCard`: carrusel de slides + menú descarga PDF/PPTX
- `InvoiceChatCard`: factura procesada con botones de acción
- `ReportFormatCard`: 3 botones para elegir formato (slides/doc/ambos)
- `ToolCallCard`: visualización compacta de tools que no tienen card especial
- **DownloadCard**: link a documento generado

### 8.9 Generación de Reportes
**Modo Slides** (`generate_slide_preview`):
- Templates Jinja2 con CSS de paginación (A4)
- Spec con `kind, options, data` (multibus, multi-mes)
- Preview HTML inline (un iframe por slide)
- Auto-split de tablas largas (8 ítems por slide max)
- Logo del usuario integrado (portada + esquinas)
- Descarga PDF (Playwright) o PPTX (python-pptx editable)
- **Persistencia**: se regenera desde `Message.tool_calls` cuando recargás

**Modo Business Doc** (`generate_business_document`):
- Markdown → HTML → DOCX (python-docx) + PDF (Playwright + overlay letterhead)
- Membretado del usuario: PNG header/footer aplicado vía XML directo en
  DOCX, y pypdf overlay para PDF
- Soporta: contratos, cotizaciones, cartas, avisos, acuerdos
- Marca `[FALTANTE: nombre]` cuando le faltan datos al user

**Modo Excel** (reportes anuales):
- Template `.xlsm` con macros preservadas (openpyxl + keep_vba)
- Llena con datos por mes
- 1 sheet por bus / 1 ZIP con varios

### 8.10 Notificaciones (Fase 10.4)
**Scheduler async** corre cada **6h** en el lifespan de FastAPI:
1. Para cada user:
   a. Corre auto-extract de fechas (LLM) en docs sin fecha (Fase 10.4.5)
   b. Reconcilia notificaciones con el estado actual
2. Por cada doc con `fecha_vencimiento`:
   - Si vencido → `DOCUMENT_EXPIRED` (severity ERROR)
   - Si vence ≤30 días → `DOCUMENT_EXPIRING_SOON` (severity WARN)
3. Update title/body (los días restantes cambian cada día)
4. Eliminar las que ya no aplican (doc renovado, fuera de ventana)

**Auto-extract** (`document_expiry_extractor.py`):
- Para docs sin `fecha_vencimiento` y CON `extracted_text`
- LLM con prompt especializado para SOAT/RT peruanos
- Patrones: "Fin de vigencia", "FECHA PROXIMA INSPECCION", "Vigencia: N meses"
- Confianza HIGH/MEDIUM/LOW/NONE — solo guarda con ≥ medium
- **Vision OCR fallback**: si el PDF es escaneado (sin texto), rasteriza con
  PyMuPDF 3 páginas y las manda a GPT-4o Vision para extraer texto, después
  pasa al extractor de fechas

**UI**:
- `NotificationsPage` con cards agrupadas por severidad
- Badge en sidebar con count (refetch cada 60s)
- Auto-mark como vistas al entrar
- Botón "Actualizar" fuerza reconciliación
- Sección "Archivadas" colapsable

---

## 9. Autenticación y Seguridad

### Modelo
- Cookies **httpOnly** + **SameSite=Lax** (`secure=False` en dev, `True` en prod)
- **JWT** (HS256) con expiración:
  - Access token: 8h
  - Refresh token: 7 días (corto) o 30 días ("mantener sesión iniciada")
- **CSRF token** doble: una cookie regular + un header `X-CSRF-Token`.
  Para mutations (POST/PUT/PATCH/DELETE) ambos deben coincidir.
- **bcrypt** para hashear passwords (passlib + bcrypt 4.x — pinneado por
  break en 5.x)

### Endpoints
- `POST /api/auth/login` → setea cookies y devuelve `csrf_token` al JSON
- `POST /api/auth/refresh` → rota el access (usando el refresh)
- `POST /api/auth/logout` → limpia cookies
- `GET /api/auth/me` → datos del user actual

### Frontend
- `authState.ts` guarda el CSRF en memoria + localStorage (sobrevive refresh)
- `api.ts` lo agrega automáticamente a requests mutating
- `useAuth` context: `user, login, logout, isLoading`
- `ProtectedRoute` redirige a `/login` si no hay sesión

### Bootstrap del admin
En el startup del API:
- Si `BOOTSTRAP_ADMIN_EMAIL` y `BOOTSTRAP_ADMIN_PASSWORD` en `.env` y NO hay
  superadmin → crea/upgradea uno
- Idempotente: si ya hay superadmin, no hace nada

### Aislamiento de datos
- Cada endpoint chequea `entity.user_id == current_user.id`
- FKs con `ON DELETE CASCADE` para que borrar un user limpie todo

---

## 10. Storage de Archivos

Todo bajo `/app/data` (volumen Docker persistente):

| Ruta | Contenido | TTL |
|---|---|---|
| `/app/data/documents/{user_id}/{id}.{ext}` | Documentos persistentes (biblioteca) | sin expiración |
| `/app/data/document_previews/{user_id}/{id}.pdf` | Previews PDF generados con LibreOffice | sin expiración (regenerable) |
| `/app/data/invoices/{user_id}/{id}.{ext}` | Facturas subidas con OCR | sin expiración |
| `/app/data/uploads/{file_id}.{ext}` | Adjuntos temporales del chat | 1h |
| `/app/data/generated_docs/{download_id}.{ext}` | Documentos generados por Sia (PDF/PPTX/DOCX) | 24h (regenerable desde `Message.tool_calls`) |
| `/app/data/business_logos/{user_id}.png` | Logo de la empresa | sin expiración |
| `/app/data/letterheads/{user_id}.{ext}` | Membretado (PDF o PNG) | sin expiración |

**Nota**: el volumen está montado vía `./Backend:/app` en docker-compose. En
producción habría que cambiar a un volumen dedicado (`docker volume create`)
o un object storage tipo S3.

---

## 11. Background Tasks

Corren dentro del proceso uvicorn vía `asyncio.create_task` en el `lifespan`:

1. **Invoice draft cleanup** (`_invoice_draft_cleanup_loop`):
   - Cada `invoice_draft_cleanup_interval_minutes` (default 60)
   - Borra facturas con `guardada=False` más viejas que `invoice_draft_ttl_hours` (default 6h)

2. **Notifications scheduler** (`notifications_scheduler_loop`):
   - Cada 6h
   - Por cada user:
     - Auto-extract de fechas con LLM (`auto_extract_for_user`, max 10 docs)
     - Reconciliación de notifs (`reconcile_user_notifications`)
   - También hay un endpoint `POST /api/notifications/reconcile` para
     forzarlo manual

**Cancelados gracefully en el shutdown** del lifespan.

---

## 12. Migraciones de Base de Datos

Alembic con 21 migraciones; las primeras, en orden de dependencia:

```
885ae501be66 — initial (buses, tarifas, daily_records, expenses, monthly_notes, …)
0cb4eecccda3 — add conversations and messages
c174ff84ca24 — add extra_incomes
b8d3c5a91f24 — add invoices
c5e1a9f3d7b2 — add invoice sha256
d7f2b9c4e310 — add invoice guardada
7f4b9c2d5e80 — add users business_profile
a3c8e1d6f209 — add user auth fields
dbff7a1b8d96 — add monthly_notes  (placeholder, ya creadas en initial)
cf59b7476cd9 — add monthly_notes  (igual)
e1a2b3c4d5f6 — add expense_scope and shares
f9a8b7c6d5e4 — add documents and folders (Fase 10.1)
a1c2e4f6b8d0 — add notifications (Fase 10.4)
```

Aplicación: `alembic upgrade head` (en el container o local con DATABASE_URL).

---

## 13. Deployment

### Local (desarrollo)

```bash
# levantar BD + Redis + API
docker compose up -d

# correr migraciones
docker compose exec api alembic upgrade head

# correr frontend con HMR
cd Frontend
npm install
npm run dev
# → http://localhost:5173 (proxy a localhost:8000)
```

### Producción (VPS con Docker)

```bash
# en el server
git pull
docker compose up -d --build api
docker compose exec api alembic upgrade head

# frontend: build estático servido por nginx/Caddy
cd Frontend
npm run build
# → copia dist/ a /var/www/bovapp/
```

**Reverse proxy** (nginx ejemplo):
```nginx
location /api/ {
  proxy_pass http://localhost:8000;
  proxy_http_version 1.1;
  proxy_set_header Upgrade $http_upgrade;
  proxy_set_header Connection "upgrade";  # para WS
  proxy_set_header Host $host;
  proxy_set_header X-Real-IP $remote_addr;
}
location / {
  root /var/www/bovapp;
  try_files $uri /index.html;
}
```

**Variables de entorno críticas en prod**:
- `auth_cookie_secure=true`
- `auth_jwt_secret` con `openssl rand -hex 32`
- `app_cors_origins=https://bovapp.tudominio.com`

### Imagen Docker
`Backend/Dockerfile`:
- Base: `python:3.12-slim`
- Instala: build-essential, libpq-dev, libs de Playwright Chromium, fonts,
  **LibreOffice (writer+calc+impress+core)**, Java JRE headless
- Instala paquetes Python con `uv`
- Instala Chromium con `playwright install chromium` (~150 MB)
- Tamaño final: ~2-3 GB

---

## 14. Variables de Entorno

`Backend/.env` (NO commitear):

```bash
# Postgres
POSTGRES_HOST=postgres
POSTGRES_PORT=5432
POSTGRES_USER=bovapp
POSTGRES_PASSWORD=changeme
POSTGRES_DB=bovapp

# Redis
REDIS_HOST=redis
REDIS_PORT=6379

# App
APP_ENV=production
APP_DEBUG=false
APP_CORS_ORIGINS=https://bovapp.tudominio.com

# Auth (Fase 7)
AUTH_JWT_SECRET=<openssl rand -hex 32>
AUTH_COOKIE_SECURE=true
AUTH_COOKIE_SAMESITE=lax
BOOTSTRAP_ADMIN_EMAIL=tu@email.com
BOOTSTRAP_ADMIN_PASSWORD=<una sola vez en primer arranque>
BOOTSTRAP_ADMIN_DISPLAY_NAME=Ramiro

# LLM (Fase 4+)
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-5.4-mini
OPENAI_REASONING_EFFORT=high
OPENAI_VISION_MODEL=gpt-4o
DEEPSEEK_API_KEY=sk-...
DEEPSEEK_MODEL=deepseek-reasoner

# TTS
ELEVENLABS_API_KEY=...
ELEVENLABS_VOICE_ID=AwmgI32PB22lsT7wnBFH  # Bella
ELEVENLABS_MODEL=eleven_turbo_v2_5

# Facturas
INVOICE_DRAFT_TTL_HOURS=6
INVOICE_DRAFT_CLEANUP_INTERVAL_MINUTES=60
```

---

## 15. Escalabilidad

### Lo que ya escala razonablemente bien
- **Async stack end-to-end**: FastAPI + SQLAlchemy async + asyncpg → muchas
  conexiones concurrentes sin bloquear
- **Index strategy**: índices en `user_id, fecha, scope, file_extension,
  fecha_vencimiento, file_sha256, kind, dismissed_at` (índice parcial para notifs)
- **Multi-tenant ready**: todo filtrado por `user_id`. Para soportar N empresas
  alcanza con flujo de registro
- **Aislamiento de archivos**: paths por `user_id/`
- **Caching**: react-query en frontend; HTTP cache (`Cache-Control: private,
  max-age=600`) para previews; preview PDF cacheado en disco con lock por
  document_id

### Cuellos de botella conocidos / mitigaciones

| Bottleneck | Impacto | Mitigación cuando crezca |
|---|---|---|
| LLM calls síncronos | Latencia 3-15s por turn del chat | Streaming token-a-token (no implementado); cachear queries comunes |
| LibreOffice headless | Conversión 1-3s, bloquea workers | Mover a worker pool dedicado (Celery + workers separados) o servicio aparte tipo Gotenberg |
| Playwright Chromium | Conversión HTML→PDF ~2s + ~150MB de RAM por instancia | Pool de browser contexts pre-warmed; mover a servicio dedicado |
| Storage local | Crece linealmente con uploads | Migrar `/app/data` a S3 / R2 / Spaces (cambiar `documents_storage` y similares) |
| Single Postgres | Una BD, una app | Read replicas para queries pesadas del dashboard; conexión pool tuning |
| Sin queue para tasks | Schedulers corren in-process | Para auto-expiry batch grandes: mover a Celery/Arq con Redis como broker (ya tenemos Redis pero sin uso) |
| Vision OCR caro | $0.01-0.03/PDF | Solo se ejecuta una vez por doc (cacheado en `extracted_text`); para volúmenes grandes considerar Tesseract local como first-pass |

### Para escalar a 100+ usuarios
1. Separar `web` (uvicorn workers x4) y `worker` (Celery + 2 workers) en
   docker-compose
2. Postgres con read replica para dashboard
3. Redis no solo como caché futura sino como Celery broker
4. Files a S3-compatible (Cloudflare R2 o DigitalOcean Spaces)
5. CDN para frontend estático
6. Sentry para errores
7. Prometheus + Grafana para métricas

### Lo que NO escala (decisiones para MVP)
- **Pre-generación de previews al upload**: si subes 100 docs de golpe, los
  workers de LibreOffice se ponen en cola. Para batches grandes habría que
  encolar y procesar en background workers separados
- **Reconciliación de notifs corre para TODOS los users en serie**: con N>1000
  users habría que paralelizar o particionar
- **Index parcial sobre notifs** depende de Postgres (no es portable a
  MySQL/SQLite si en algún momento cambian)

---

## 16. Próximos Pasos

### Pendientes técnicos conocidos
- App **Android** (maqueteada por el usuario) → adaptar las pantallas a los
  endpoints REST/WS que ya existen. JWT en cookies → reemplazar por
  Authorization header (más natural en mobile)
- Pulir UI/UX (lista que se irá decidiendo con el user)
- Sentry / monitoring en producción
- Backups automáticos de Postgres + `/app/data`

### Features candidatas a futuras fases
- **Push notifications** móviles para vencimientos críticos
- **Sia memory**: que recuerde preferencias entre conversaciones
- **Dashboard del admin** para soportar multi-usuario (crear nuevos users desde la UI)
- **Cobro automatizado**: facturación electrónica integrada con SUNAT
- **Sincronización con la app de bancos**: importar movimientos
- **Reportes ad-hoc**: que Sia genere reports custom desde un prompt libre
- **Vision en biblioteca**: si subes foto del SOAT (JPG/PNG sin texto), que
  Sia pueda leerla (hoy solo PDFs escaneados pasan por OCR Vision)

### Limpieza pendiente
- `services/documents.py` (legacy de Fase 5) puede eliminarse en favor de
  `business_docs.py` + `slide_previews.py`
- Las dos migraciones `*_add_monthly_notes` son redundantes
  (`dbff7a1b8d96` y `cf59b7476cd9`) — una puede limpiarse en la próxima
  squash

---

## Apéndice: glosario peruano del negocio

- **SOAT**: Seguro Obligatorio de Accidentes de Tránsito — obligatorio por
  ley, vence anualmente
- **RT / CITV**: Revisión Técnica Vehicular — inspección obligatoria, vence
  cada 6 meses (buses de transporte público) o 12 meses (particulares)
- **MTC**: Ministerio de Transportes y Comunicaciones — emite la RT
- **SUNAT**: organismo tributario de Perú — emite las facturas electrónicas (XML)
- **RUC**: número de identificación tributaria de empresas (11 dígitos)
- **NRUS, RER, MYPE, Régimen General**: regímenes tributarios distintos
  (impacta el formato de la factura que tienes que emitir)
- **Soles (S/)**: moneda nacional (también llamada "nuevo sol")

---

*Documento generado al cierre de Fase 10 — todos los módulos del MVP web
funcionando end-to-end. Versión 0.1.0.*
