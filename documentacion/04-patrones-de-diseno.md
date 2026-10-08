# Patrones de diseño

**Proyecto:** BovApp, sistema de gestión de flota de buses con asistente de voz
**Autor:** Fabricio Obando Gamboa
**Versión del documento:** 1.0, septiembre de 2026

---

## 1. Introducción

Este documento cataloga los patrones de diseño que el código de BovApp aplica de forma verificable en sus tres componentes: el backend (FastAPI), el frontend web (Vite, React y TypeScript) y la app Android (Kotlin y Jetpack Compose). Para cada patrón se indica:

- **Problema**: la necesidad concreta del sistema que motiva el patrón.
- **Dónde**: archivos, clases o funciones en los que se implementa.
- **Fragmento**: un extracto real y abreviado del código (las omisiones se marcan con `...`) o un esquema.
- **Consecuencias**: ventajas obtenidas, costos y limitaciones observadas.

Solo se documentan patrones confirmados en el código fuente en su estado de septiembre de 2026, incluidos los cambios presentes en el árbol de trabajo. La sección 7 reúne los patrones que se evaluaron y no se encontraron, o que se aplican solo de forma parcial.

Convenciones de rutas:

| Abreviatura | Ruta real |
|---|---|
| Backend | `Backend/src/bovapp/` |
| Web | `Frontend/src/` |
| Android | `Bovapp/app/src/main/java/com/bova/Bovapp/` |

La carpeta `Bovapp/` de la app Android no forma parte del repositorio git principal; sus enlaces funcionan en la copia local del proyecto (ver [Documentación técnica de la app Android](10-app-android.md)).

Documentos relacionados: la estructura global se describe en [Arquitectura del sistema](03-arquitectura.md); las entidades, en [Modelo de datos](05-modelo-de-datos.md); el asistente, en [Asistente Sia](08-asistente-sia.md).

## 2. Mapa de patrones

| N.º | Patrón | Componente | Ubicación principal |
|---|---|---|---|
| 3.1 | Arquitectura en capas | Backend | `api/`, `services/`, `models/`, `schemas/` |
| 3.2 | MVVM con Repository y flujo unidireccional de datos | Android | `ui/`, `data/` |
| 3.3 | SPA con caché de estado del servidor | Web | `pages/`, `components/`, `lib/` |
| 4.1 | Inyección de dependencias con `Depends` | Backend | [auth.py](../Backend/src/bovapp/services/auth.py), [db.py](../Backend/src/bovapp/db.py) |
| 4.2 | Objetos de transferencia de datos con Pydantic | Backend | `schemas/` |
| 4.3 | Capa de servicios | Backend | `services/` |
| 4.4 | Unidad de trabajo con la sesión de SQLAlchemy | Backend | [db.py](../Backend/src/bovapp/db.py) |
| 4.5 | Guardia de propiedad por usuario | Backend | todos los routers de negocio |
| 4.6 | Adaptador parametrizable, fábrica y singleton perezoso para LLM | Backend | [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py) |
| 4.7 | Estrategia intercambiable de almacenamiento | Backend | [object_storage.py](../Backend/src/bovapp/services/object_storage.py) |
| 4.8 | Reintentos con retroceso exponencial | Backend | [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py) |
| 4.9 | Tubería de etapas con atajos | Backend | [pipeline.py](../Backend/src/bovapp/services/pipeline.py) |
| 4.10 | Agente con llamada a herramientas y registro de ejecutores | Backend | [agent.py](../Backend/src/bovapp/services/agent.py), [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py) |
| 4.11 | Vista previa y confirmación (ejecución en seco) | Backend y Android | [voice.py](../Backend/src/bovapp/api/voice.py) |
| 4.12 | Verificación posterior con ronda de recuperación | Backend | [quick_completeness.py](../Backend/src/bovapp/services/quick_completeness.py) |
| 4.13 | Observador mediante callbacks y WebSocket | Backend, Web y Android | [chat_ws.py](../Backend/src/bovapp/api/chat_ws.py) |
| 4.14 | Proxy de WebSocket para voz a texto | Backend | [stt_ws.py](../Backend/src/bovapp/api/stt_ws.py) |
| 4.15 | Bloqueo pesimista con `SELECT ... FOR UPDATE` | Backend | [invoices.py](../Backend/src/bovapp/api/invoices.py), [library.py](../Backend/src/bovapp/api/library.py) |
| 4.16 | Deduplicación por hash SHA-256 | Backend y Android | `api/invoices.py`, `api/library.py`, `ScanUploader.kt` |
| 4.17 | Caché de resultados con clave hash canónica | Backend | [dashboard_insights.py](../Backend/src/bovapp/services/dashboard_insights.py) |
| 4.18 | Reconciliación periódica y tareas en segundo plano | Backend | [notifications_scheduler.py](../Backend/src/bovapp/services/notifications_scheduler.py), [main.py](../Backend/src/bovapp/main.py) |
| 4.19 | Plantillas de vista con manifiesto | Backend | [documents.py](../Backend/src/bovapp/services/documents.py), `Backend/templates/slides/` |
| 4.20 | URL de capacidad para compartir | Backend | [share.py](../Backend/src/bovapp/api/share.py) |
| 5.1 | Inyección de dependencias con Hilt y singletons | Android | `di/` |
| 5.2 | Repository con `Result<T>` y traducción centralizada de errores | Android | `data/*/*Repository.kt`, `data/api/ApiResult.kt` |
| 5.3 | DTO con mapeadores a modelo de dominio | Android | `data/api/dto/`, repositorios |
| 5.4 | MVVM con `StateFlow`, estados sellados y eventos de una sola vez | Android | `ui/*/*ViewModel.kt` |
| 5.5 | Cadena de interceptores y renovación de sesión con candado | Android | `data/auth/` |
| 5.6 | Ámbitos de corrutinas que sobreviven a la pantalla | Android | `ScanUploader`, `ChatWsClient`, `VoiceRecorderViewModel` |
| 5.7 | Offline-first y caché local | Android | `data/scan/`, `data/files/`, `ui/library/` |
| 5.8 | Exclusión mutua por recurso | Android | `ScanUploader`, `RemoteFiles` |
| 5.9 | Idempotencia en el cliente | Android | `DayDetailViewModel`, `ScanUploader` |
| 5.10 | Descarte de respuestas obsoletas por generación | Android | `DayDetailViewModel`, `DocumentsViewModel` |
| 5.11 | Sondeo condicionado a suscriptores | Android | `MoreViewModel` |
| 6.1 | React Query como caché del estado del servidor | Web | [main.tsx](../Frontend/src/main.tsx), páginas y componentes |
| 6.2 | Hooks personalizados | Web | `lib/use*.ts(x)` |
| 6.3 | Proveedores de contexto y ruta protegida | Web | [App.tsx](../Frontend/src/App.tsx), [ProtectedRoute.tsx](../Frontend/src/components/ProtectedRoute.tsx) |
| 6.4 | Componentes controlados | Web | formularios y modales |
| 6.5 | Envoltorio HTTP centralizado y uniones discriminadas | Web | [api.ts](../Frontend/src/lib/api.ts), [authState.ts](../Frontend/src/lib/authState.ts) |
| 6.6 | Interfaz optimista y reconexión | Web | [useChat.ts](../Frontend/src/lib/useChat.ts) |
| 6.7 | Composición con portal para modales | Web | [ui.tsx](../Frontend/src/components/ui.tsx) |

## 3. Patrones arquitectónicos

### 3.1 Arquitectura en capas (backend)

**Problema.** El backend atiende dos clientes distintos (web con cookies y Android con token Bearer), expone REST y WebSocket, ejecuta lógica de negocio y coordina proveedores externos de IA y almacenamiento. Sin una separación explícita, el transporte, las reglas de negocio y la persistencia quedarían entrelazados.

**Dónde.**

- [api/](../Backend/src/bovapp/api): 27 routers FastAPI registrados en [main.py](../Backend/src/bovapp/main.py) bajo el prefijo `/api`, más el módulo auxiliar [http_utils.py](../Backend/src/bovapp/api/http_utils.py).
- [services/](../Backend/src/bovapp/services): lógica de negocio reutilizable (liquidación, facturas, reclasificación, avisos) y todo lo relacionado con IA (agente, prompts, STT, TTS).
- [models/](../Backend/src/bovapp/models): entidades ORM de SQLAlchemy 2.0 sobre la base declarativa `Base` y el mixin `TimestampMixin` de [base.py](../Backend/src/bovapp/models/base.py).
- [schemas/](../Backend/src/bovapp/schemas): contratos de entrada y salida en Pydantic.
- [db.py](../Backend/src/bovapp/db.py) y [config.py](../Backend/src/bovapp/config.py): infraestructura transversal (motor asíncrono, sesión, configuración).

```mermaid
flowchart TD
    C["Clientes: web y Android"] --> A["api: routers FastAPI"]
    A --> SC["schemas: Pydantic"]
    A --> S["services: negocio e IA"]
    A --> M["models: ORM SQLAlchemy"]
    S --> M
    S --> SC
    M --> DB["PostgreSQL"]
    S --> EXT["Proveedores externos: OpenAI, DeepSeek, ElevenLabs, almacenamiento de objetos"]
```

**Consecuencias.**

- La separación es **relajada**, no estricta: 19 módulos de `api/` construyen consultas `select(...)` directamente, de modo que el CRUD simple vive en el propio router (por ejemplo, [buses.py](../Backend/src/bovapp/api/buses.py)). Los servicios concentran la lógica que se reutiliza desde varios puntos de entrada (REST, herramientas de Sia, tareas periódicas).
- Se reduce el código de relleno en operaciones sencillas, a costa de algunas duplicaciones; por ejemplo, [home.py](../Backend/src/bovapp/api/home.py) define su propia constante `LIMA_TZ` además de la de [timezone.py](../Backend/src/bovapp/services/timezone.py).
- El detalle de la topología completa se encuentra en [Arquitectura del sistema](03-arquitectura.md) y en [Documentación técnica del backend](06-backend.md).

### 3.2 MVVM con Repository y flujo unidireccional de datos (Android)

**Problema.** La app móvil debe mantener un estado de interfaz coherente ante rotaciones, cambios de pantalla, pérdida de señal y respuestas que llegan tarde, sin que las pantallas de Compose conozcan detalles de red.

**Dónde.** Las pantallas principales de `ui/` tienen un `@HiltViewModel` (18 clases) que publica un `StateFlow` de estado inmutable; los ViewModel dependen de repositorios `@Singleton` de `data/<dominio>/`, que a su vez usan la interfaz Retrofit `BovApi` o almacenamiento local. Ejemplo completo: [BusesScreen.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/buses/BusesScreen.kt), [BusesViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/buses/BusesViewModel.kt) y [BusRepository.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/bus/BusRepository.kt).

```mermaid
flowchart TD
    UI["Composable de pantalla"] -->|"acciones del usuario"| VM["ViewModel con HiltViewModel"]
    VM -->|"StateFlow de UiState"| UI
    VM -->|"eventos de una sola vez"| UI
    VM --> R["Repository Singleton"]
    R --> API["BovApi: interfaz Retrofit"]
    R --> LOC["Almacenamiento local: archivos y preferencias"]
    API --> HTTP["OkHttpClient con AuthInterceptor y TokenAuthenticator"]
```

**Consecuencias.**

- La interfaz es una función del estado; las acciones fluyen hacia el ViewModel como llamadas a métodos públicos y el estado fluye de vuelta como `StateFlow`. Los patrones concretos se detallan en las secciones 5.1 a 5.4.
- No existe una capa de casos de uso (use cases): los ViewModel invocan directamente a los repositorios. Es una simplificación razonable para el tamaño actual, pero concentra coordinación en ViewModel grandes. El caso extremo es [VoiceRecorderViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/voice/VoiceRecorderViewModel.kt), el único ViewModel que recibe `BovApi` directamente (por ejemplo, para `confirmVoiceAction`) sin pasar por un repositorio.
- Hay dependencias invertidas puntuales: repositorios de `data/` importan la utilidad `com.bova.Bovapp.ui.util.Money`, y el componente de datos `LibraryOfflineCache` está declarado dentro de [DocumentsViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/library/DocumentsViewModel.kt).

### 3.3 SPA con caché de estado del servidor (web)

**Problema.** La web es una aplicación de una sola página que muestra datos que viven en el servidor y cambian por acciones propias, por el asistente o por la app móvil.

**Dónde.** `pages/` contiene una página por ruta, `components/` los componentes por dominio y `lib/` la capa de acceso a datos ([api.ts](../Frontend/src/lib/api.ts)), los tipos ([types.ts](../Frontend/src/lib/types.ts)) y los hooks. El estado remoto se gestiona con TanStack React Query 5 (sección 6.1) y el estado local con `useState` y contextos (sección 6.3).

**Consecuencias.** No existe un almacén global tipo Redux: el estado del servidor vive en la caché de React Query y el estado de interfaz en los componentes. Se simplifica el código, pero la frescura de los datos depende de las invalidaciones que cada mutación declare (ver 6.1). El detalle se encuentra en [Documentación técnica del frontend web](09-frontend-web.md).

## 4. Patrones del backend

### 4.1 Inyección de dependencias con `Depends` de FastAPI

**Problema.** Cada endpoint necesita una sesión de base de datos, el usuario autenticado y, en las mutaciones de la web, la validación CSRF. Repetir esa lógica en cada función sería propenso a errores.

**Dónde.** [db.py](../Backend/src/bovapp/db.py) define `get_db()`; [services/auth.py](../Backend/src/bovapp/services/auth.py) define `get_current_user_optional`, `get_current_user`, `require_superadmin` y `require_csrf`. Las dependencias se componen: `get_current_user` depende de `get_current_user_optional`, que depende de `get_db`.

```python
# api/buses.py
@router.get("/{bus_id}", response_model=BusRead)
async def get_bus(
    bus_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Bus:
    bus = await db.get(Bus, bus_id)
    if bus is None or bus.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")
    return bus
```

Las mutaciones de negocio declaran la validación CSRF a nivel de decorador: `dependencies=[Depends(require_csrf)]`. `require_csrf` omite la comprobación para `GET`, `HEAD` y `OPTIONS` y para solicitudes con cabecera `Authorization: Bearer` (cliente móvil). Excepciones verificadas en el código: los endpoints de inicio de sesión, renovación y cierre de sesión de `api/auth.py`, `POST /api/voice/confirm` y `POST /api/stt/transcribe` no declaran `require_csrf`.

**Consecuencias.** La autenticación y la sesión se declaran en la firma, lo que hace visibles las precondiciones de cada endpoint y facilita sustituir dependencias en pruebas. Los WebSocket no admiten las mismas dependencias de cookie y cabecera, por lo que usan el ayudante explícito `get_user_from_ws(ws, db)`.

### 4.2 Objetos de transferencia de datos con Pydantic

**Problema.** Separar el contrato público de la API de la forma interna de las tablas, validar entradas (montos, colores, longitudes) y permitir actualizaciones parciales.

**Dónde.** [schemas/](../Backend/src/bovapp/schemas) sigue la convención `XBase`, `XCreate`, `XUpdate` y `XRead` en las entidades principales (`Bus`, `Tarifa`, `DailyRecord`, `Expense`, `ExtraIncome`); otros módulos usan variantes (`...Upsert`, `...Request`, `...Result`). Algunos endpoints definen además esquemas en línea (por ejemplo, `ConfirmRequest` en [voice.py](../Backend/src/bovapp/api/voice.py)).

```python
# schemas/bus.py
class BusUpdate(BaseModel):
    placa: str | None = Field(None, min_length=1, max_length=20)
    alias: str | None = Field(None, min_length=1, max_length=20)
    modelo: str | None = None
    color: str | None = Field(None, pattern=_HEX_COLOR_PATTERN)
    sueldo_diario: Decimal | None = Field(None, ge=0)
    ...

class BusRead(BusBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
```

El router aplica la actualización parcial con `payload.model_dump(exclude_unset=True)`, de modo que solo se modifican los campos enviados.

**Consecuencias.** La validación ocurre antes de tocar la base de datos y los errores llegan al cliente como 422 con detalle estructurado. `from_attributes=True` permite devolver entidades ORM directamente con `response_model`. El equivalente en Android son los DTO de kotlinx.serialization (sección 5.3); en la web, las interfaces de [types.ts](../Frontend/src/lib/types.ts). Mantener los tres contratos sincronizados es manual.

### 4.3 Capa de servicios

**Problema.** Varias reglas de negocio se ejecutan desde más de un punto de entrada: la API REST, las herramientas del asistente Sia y las tareas periódicas. Duplicarlas produciría resultados distintos según el canal.

**Dónde.**

| Servicio | Función | Consumidores verificados |
|---|---|---|
| [payroll.py](../Backend/src/bovapp/services/payroll.py) | `compute_week(db, user_id, bus, ref)` | [api/payroll.py](../Backend/src/bovapp/api/payroll.py) |
| [invoices.py](../Backend/src/bovapp/services/invoices.py) | `register_invoice_as_expense`, `register_invoice_as_income` | [api/invoices.py](../Backend/src/bovapp/api/invoices.py) y las herramientas `register_invoice_expense` / `register_invoice_income` de [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py) |
| [expense_queries.py](../Backend/src/bovapp/services/expense_queries.py) | `shared_shares_by_bus`, `shared_shares_by_month`, `shared_shares_by_category` | [api/dashboard.py](../Backend/src/bovapp/api/dashboard.py) |
| [reclassify.py](../Backend/src/bovapp/services/reclassify.py) | nombres y compatibilidad al mover entre Facturas y Documentos | `api/invoices.py`, `api/library.py` |
| [notifications_scheduler.py](../Backend/src/bovapp/services/notifications_scheduler.py) | `reconcile_user_notifications` | tarea periódica y `POST /api/notifications/reconcile` |

```python
# api/invoices.py (router delgado que delega en el servicio)
invoice = await _get_owned_invoice(invoice_id, current_user, db)
try:
    await register_invoice_as_expense(
        db, invoice=invoice, bus_id=payload.bus_id, fecha=payload.fecha,
        ..., created_by="factura",
    )
except ValueError as exc:
    raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
```

**Consecuencias.** Los servicios señalan errores de negocio con excepciones de Python (`ValueError`) y el router las traduce a códigos HTTP, de modo que el mismo servicio puede usarse desde una herramienta del agente, que las traduce a un resultado `{"error": ...}`. El campo `created_by` (`"manual"`, `"chat"`, `"factura"`) registra el canal de origen. Las reglas de negocio se describen en [Documentación técnica del backend](06-backend.md).

### 4.4 Unidad de trabajo con la sesión de SQLAlchemy

**Problema.** Operaciones como registrar un gasto compartido crean varias filas relacionadas (`expenses`, `expense_buses` y el vínculo en `invoices`) que deben confirmarse o descartarse juntas.

**Dónde.** [db.py](../Backend/src/bovapp/db.py) crea un `async_sessionmaker` con `expire_on_commit=False`, y `get_db()` entrega una `AsyncSession` por solicitud. Los WebSocket y las tareas en segundo plano abren su propia sesión con `async with SessionLocal() as db` (por ejemplo, [chat_ws.py](../Backend/src/bovapp/api/chat_ws.py) abre una por turno de chat).

```python
# services/invoices.py, register_invoice_as_expense
db.add(expense)
await db.flush()  # asigna expense.id
for b_id, parte_d in links:
    db.add(ExpenseBus(expense_id=expense.id, bus_id=b_id, monto_parte=parte_d))
invoice.expense_id = expense.id
invoice.kind = InvoiceKind.GASTO
invoice.guardada = True
await db.commit()
```

**Consecuencias.** La sesión acumula los cambios y `commit()` los aplica en una sola transacción; `flush()` obtiene identificadores intermedios sin confirmar. `expire_on_commit=False` evita recargas perezosas tras el commit, que en modo asíncrono provocarían errores. La responsabilidad de confirmar es explícita en cada endpoint o servicio; no existe un decorador transaccional común. El borrado de archivos físicos no sigue una regla única: `delete_invoice` y los movimientos entre Facturas y Documentos lo hacen después del commit, mientras que `delete_document` en [api/library.py](../Backend/src/bovapp/api/library.py) borra el archivo antes del commit; en ambos casos los fallos del borrado solo se registran en el log.

### 4.5 Guardia de propiedad por usuario

**Problema.** Las tablas principales de negocio pertenecen a un usuario (`user_id` con `ON DELETE CASCADE`); las tablas hijas, como `messages`, `expense_buses` o `document_buses`, dependen de su tabla padre. Un cliente no debe poder leer ni modificar recursos ajenos, ni deducir su existencia.

**Dónde.** Patrón repetido en los routers de negocio (ver el fragmento de 4.1) y en ayudantes como `_get_owned_invoice` en [api/invoices.py](../Backend/src/bovapp/api/invoices.py). Las herramientas del agente reciben `user_id` en `execute_tool` y filtran por él.

**Consecuencias.** Ante un recurso ajeno se responde 404 y no 403, lo que no revela su existencia. Es un aislamiento lógico multiusuario sin políticas a nivel de base de datos; su corrección depende de que cada consulta incluya el filtro.

### 4.6 Adaptador parametrizable, fábrica y singleton perezoso para los clientes LLM

**Problema.** El sistema usa dos proveedores de LLM (OpenAI y DeepSeek) con la misma API de Chat Completions, y ciertos parámetros difieren según el modelo (`reasoning_effort`, `max_tokens` frente a `max_completion_tokens`, `temperature`).

**Dónde.** [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py): una única clase `LLMClient` parametrizada por `base_url`, `api_key`, `default_model`, `timeout` y `default_reasoning_effort`, y dos funciones fábrica que crean instancias únicas en el primer uso.

```python
_openai: LLMClient | None = None

def openai_client() -> LLMClient:
    global _openai
    if _openai is None:
        s = get_settings()
        _openai = LLMClient(
            base_url="https://api.openai.com/v1",
            api_key=s.openai_api_key,
            default_model=s.openai_model,
            provider_name="openai",
            default_reasoning_effort=s.openai_reasoning_effort,
        )
    return _openai
```

`deepseek_client()` es análoga, con `base_url="https://api.deepseek.com/v1"` y `timeout=120.0`. La selección del proveedor la hace el llamador: en [agent.py](../Backend/src/bovapp/services/agent.py), el modo rápido de voz usa `openai_client()` con el modelo `gpt-5-mini` y `reasoning_effort="minimal"`, mientras que el chat web usa `deepseek_client()`. El clasificador de intención, el formateador, el OCR de facturas y los insights usan `openai_client()`; la extracción de vencimientos usa `deepseek_client()`.

**Consecuencias.** Se trata de un adaptador único sobre una API compatible, no de una jerarquía de estrategias: añadir un proveedor con una API distinta requeriría una clase nueva. La clase oculta las diferencias entre modelos con y sin razonamiento. Los singletons perezosos evitan leer la configuración al importar el módulo. `get_settings()` está decorada con `@lru_cache` en [config.py](../Backend/src/bovapp/config.py), lo que la convierte a su vez en un singleton de configuración. Los modelos y parámetros se detallan en [Asistente Sia](08-asistente-sia.md).

### 4.7 Estrategia intercambiable de almacenamiento

**Problema.** En desarrollo los archivos (facturas, documentos, logos, vistas previas) se guardan en disco; en producción, en un almacenamiento de objetos compatible con S3 (Cloudflare R2). El resto del código no debe depender de esa diferencia.

**Dónde.** [object_storage.py](../Backend/src/bovapp/services/object_storage.py): la clase base `_StorageBackend` define la interfaz (`put_bytes`, `put_file`, `get_bytes`, `stream`, `delete`, `exists`, `checkout`); `_LocalDiskBackend` y `_R2Backend` la implementan; `_build_backend()` actúa como fábrica según `settings.storage_backend`; `get_backend()` guarda la instancia única; y las funciones del módulo (`put_bytes`, `get_bytes`, etc.) forman una fachada.

```python
def _build_backend() -> _StorageBackend:
    s = get_settings()
    if s.storage_backend == "r2":
        ...
        return _R2Backend(bucket=s.r2_bucket, endpoint_url=endpoint, ...)
    return _LocalDiskBackend(Path(s.storage_local_base))

async def get_bytes(key: str) -> bytes:
    return await get_backend().get_bytes(key)
```

**Consecuencias.** El cambio de almacenamiento es solo de configuración. `checkout(key)` es un gestor de contexto que entrega una ruta local para herramientas externas que solo leen archivos (LibreOffice, Playwright): en disco local devuelve la ruta real y en R2 descarga a un temporal que se limpia al salir. `main.py` inicializa el backend al arrancar para registrar en el log cuál está activo. La interfaz no usa `abc.ABC`; los métodos base lanzan `NotImplementedError`.

### 4.8 Reintentos con retroceso exponencial

**Problema.** Un turno del agente puede encadenar más de diez llamadas a herramientas; una falla de red transitoria del proveedor LLM cancelaba el turno completo.

**Dónde.** Método `LLMClient.chat` en [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py).

```python
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}
...
for attempt in range(self.max_retries + 1):
    try:
        async with httpx.AsyncClient(timeout=self.timeout) as http:
            res = await http.post(url, json=payload, headers=headers)
    except httpx.TimeoutException as exc:
        ...
        if attempt < 1:
            await asyncio.sleep(0.5)
            continue
        raise LLMError(last_error) from exc
    except httpx.HTTPError as exc:
        ...
        if attempt < self.max_retries:
            await asyncio.sleep(0.5 * (2 ** attempt))
            continue
        raise LLMError(last_error) from exc
    if res.status_code in _RETRYABLE_STATUS and attempt < self.max_retries:
        await asyncio.sleep(0.5 * (2 ** attempt))
        continue
```

**Consecuencias.** Con `max_retries=2` las esperas son de 0,5 s y 1 s. Los errores 4xx de cliente no se reintentan porque repetirlos no los corrige. Un tiempo de espera agotado se reintenta una sola vez, ya que cada intento consume el `timeout` completo (60 s por defecto, 120 s en DeepSeek). Al agotar los intentos se lanza `LLMError`, que el agente convierte en texto de respuesta: en voz, un mensaje genérico apto para leerse en voz alta que conserva las tarjetas ya generadas; en el chat web, un mensaje que incluye el error del proveedor. Otras variantes del patrón en el sistema: el retroceso de 3 s del autenticador Android (5.5), la espera de 15 minutos para escaneos con error (5.7) y la reconexión de WebSocket en la web con retardo fijo, sin retroceso (6.6).

### 4.9 Tubería de etapas con atajos

**Problema.** Un mensaje del usuario requiere clasificar la intención, ejecutar acciones sobre la base de datos y redactar una respuesta natural, pero no todos los mensajes necesitan todas las etapas, y cada llamada al LLM añade latencia.

**Dónde.** `run_chat_turn` en [pipeline.py](../Backend/src/bovapp/services/pipeline.py) orquesta tres etapas: `classify_intent` ([intent.py](../Backend/src/bovapp/services/intent.py)), `run_agent` ([agent.py](../Backend/src/bovapp/services/agent.py)) y `humanize_response` ([formatter.py](../Backend/src/bovapp/services/formatter.py)).

```mermaid
flowchart TD
    M["Mensaje del usuario"] --> Q{"quick_mode"}
    Q -->|"Sí: voz Android"| AG2["Agente con OpenAI y herramientas reducidas"]
    AG2 --> HV["humanize_for_voice: limpieza determinista"]
    Q -->|"No: chat web"| IN["classify_intent"]
    IN --> K{"kind"}
    K -->|"chitchat"| R1["Respuesta directa del clasificador"]
    K -->|"execute"| AG1["Agente con DeepSeek y todas las herramientas"]
    AG1 --> FO["humanize_response: formateador"]
```

**Consecuencias.** Los atajos reducen latencia: en voz se omiten el clasificador y el formateador, y el texto se limpia con la función determinista `humanize_for_voice` de [tts.py](../Backend/src/bovapp/services/tts.py). Cada etapa degrada de forma controlada: si el formateador falla con `LLMError`, se devuelve el texto del agente; el clasificador también tiene un resultado de respaldo. Además, un saludo puro que el clasificador marque como `execute` se fuerza a `chitchat` mediante `_is_pure_greeting_or_thanks`.

### 4.10 Agente con llamada a herramientas y registro de ejecutores

**Problema.** El asistente Sia debe traducir lenguaje natural en operaciones concretas sobre la base de datos (registrar gastos, marcar días, cambiar tarifas, consultar el calendario) de forma controlada y auditable.

**Dónde.**

- [tool_schemas.py](../Backend/src/bovapp/services/tool_schemas.py): lista `TOOLS` con 24 definiciones de función en formato JSON Schema (el contrato que ve el LLM).
- [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py): diccionario `TOOL_EXECUTORS`, que asocia cada nombre con su función `_exec_*` (el registro), y el despachador `execute_tool`.
- [agent.py](../Backend/src/bovapp/services/agent.py): bucle `run_agent` con tope `MAX_ITERATIONS = 12` y un historial de hasta `MAX_HISTORY_MESSAGES = 30` mensajes.

```python
# services/tool_executor.py
ToolFn = Callable[[dict, AsyncSession, UUID], Awaitable[dict]]

TOOL_EXECUTORS: dict[str, ToolFn] = {
    "list_buses": _exec_list_buses,
    "query_calendar": _exec_query_calendar,
    "register_expense": _exec_register_expense,
    ...
}

async def execute_tool(name, args, db, *, user_id=None, dry_run=False):
    fn = TOOL_EXECUTORS.get(name)
    if fn is None:
        return {"error": f"Tool '{name}' desconocida"}
    ...
    try:
        if dry_run and name in _DRY_RUN_AWARE_TOOLS:
            return await fn(args, db, effective_user_id, dry_run=True)
        return await fn(args, db, effective_user_id)
    except Exception as exc:
        return {"error": f"Error ejecutando '{name}': {exc}"}
```

```mermaid
flowchart TD
    I["Instrucción, historial y contexto"] --> L["Llamada al LLM con la lista de herramientas"]
    L --> T{"¿La respuesta trae tool_calls?"}
    T -->|"No"| F["Texto final del turno"]
    T -->|"Sí"| E["execute_tool por cada llamada"]
    E --> CB["on_tool_call: aviso al cliente"]
    CB --> H["Resultado añadido como mensaje role tool"]
    H --> N{"¿Quedan iteraciones de las 12?"}
    N -->|"Sí"| L
    N -->|"No"| R["Rescate del último contenido útil"]
```

**Consecuencias.**

- El contrato (esquemas) está separado de la implementación (ejecutores): se puede entregar al modelo un subconjunto de esquemas sin modificar los ejecutores. En voz se usan las 13 herramientas de `_QUICK_MODE_TOOL_NAMES`, sin `list_buses` (la flota se inyecta en el prompt mediante `_fleet_context`), sin `get_business_profile` y sin las herramientas pesadas de informes, presentaciones, facturas, análisis de PDF y lectura o edición de documentos.
- En voz, si una ronda contiene solo vistas previas válidas de herramientas mutantes (`_is_confirmable_round`), el bucle se corta sin otra llamada al LLM y la frase de confirmación se arma de forma determinista con `_synthesize_quick_confirmation`, después de la verificación de completitud de la sección 4.12.
- `execute_tool` nunca propaga excepciones: las convierte en `{"error": ...}` para que el modelo pueda explicar el problema o pedir aclaración. En la primera ronda de voz se fuerza `tool_choice="required"` para que un comando siempre ejecute una herramienta.
- El tope de iteraciones actúa como fusible contra bucles; al agotarlo se devuelve el último contenido útil del modelo.
- Limitación: `_history_to_openai_msgs` solo reenvía el texto de turnos anteriores, no las llamadas a herramientas previas. El catálogo completo y los prompts se documentan en [Asistente Sia](08-asistente-sia.md).

### 4.11 Vista previa y confirmación (ejecución en seco)

**Problema.** El usuario principal dicta comandos por voz; un error de transcripción o de interpretación no debe persistir datos incorrectos. Se requiere mostrar primero lo que se va a guardar y persistir solo tras una confirmación explícita.

**Dónde.**

- Backend: el conjunto `_DRY_RUN_AWARE_TOOLS` de [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py) (`register_expense`, `register_extra_income`, `mark_day`, `change_tarifa`); cada uno de esos ejecutores valida todo y, si `dry_run=True`, devuelve un resultado con `preview: True` y sin `id` (por ejemplo, `_expense_preview`). El agente pasa `dry_run=quick_mode` a `execute_tool`.
- Endpoint de confirmación: `POST /api/voice/confirm` en [voice.py](../Backend/src/bovapp/api/voice.py), que ejecuta la misma herramienta con `dry_run=False` y los argumentos que envía el cliente (los de la vista previa, con las ediciones que el usuario haya hecho en la tarjeta), sin volver a pasar por el LLM.
- Android: `acceptAnswer` y `confirmAll` de [VoiceRecorderViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/voice/VoiceRecorderViewModel.kt), con la lista `MUTATING_TOOLS` equivalente.

```python
# api/voice.py
if body.tool_name not in _DRY_RUN_AWARE_TOOLS:
    raise HTTPException(status.HTTP_400_BAD_REQUEST, ...)
result = await execute_tool(
    body.tool_name, body.args, db,
    user_id=current_user.id,
    dry_run=False,
)
if "error" in result:
    raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, result["error"])
```

```mermaid
sequenceDiagram
    actor U as Usuario
    participant APP as App Android
    participant WS as WebSocket de chat
    participant AG as Agente
    participant EX as execute_tool
    participant VC as Endpoint voice confirm
    participant DB as PostgreSQL
    U->>APP: Dicta un comando
    APP->>WS: user_message con quick_mode true
    WS->>AG: run_chat_turn
    AG->>EX: herramienta mutante con dry_run true
    EX-->>AG: vista previa sin persistir
    AG-->>WS: on_tool_call por herramienta y resultado del turno
    WS-->>APP: frames tool_call y assistant_message
    APP->>U: Tarjeta editable
    U->>APP: Toca Listo
    APP->>VC: POST con tool_name y args
    VC->>EX: misma herramienta con dry_run false
    EX->>DB: INSERT o UPDATE y commit
    VC-->>APP: ok y result
```

**Consecuencias.**

- Cancelar ("Repetir") no deja registros basura, y el usuario puede editar los datos de la tarjeta antes de confirmar. La confirmación tiene baja latencia porque no invoca al LLM.
- La lista blanca impide que el endpoint se use para ejecutar herramientas arbitrarias. En Android, las acciones se confirman en secuencia; si una falla, las ya guardadas se retiran de la tarjeta para que un segundo "Listo" solo envíe las pendientes.
- Limitaciones verificadas: `set_day_note`, `set_month_note`, `delete_expense` y `delete_extra_income` forman parte de las herramientas de voz pero no admiten ejecución en seco, por lo que se ejecutan de inmediato sin tarjeta de confirmación. En el chat web no se usa el modo rápido y todas las escrituras son inmediatas.
- Variante del mismo principio en facturas: la subida crea un **borrador** (`guardada=False`) que el usuario revisa antes de archivarlo o registrarlo; `cleanup_orphan_invoice_drafts` elimina los borradores abandonados (TTL por defecto de 6 h, revisión cada 60 minutos según [config.py](../Backend/src/bovapp/config.py)).

### 4.12 Verificación posterior con ronda de recuperación

**Problema.** El modelo de voz, configurado para mínima latencia, puede emitir menos llamadas a herramientas que montos dictados (por ejemplo, registrar solo uno de dos gastos), y el faltante se perdería sin aviso.

**Dónde.** [quick_completeness.py](../Backend/src/bovapp/services/quick_completeness.py) es un módulo puro (solo biblioteca estándar) que extrae menciones de dinero del texto (`extract_money_mentions`) y calcula las no cubiertas (`missing_mentions`). [agent.py](../Backend/src/bovapp/services/agent.py) lo usa a través de `_find_missing` (invocada desde `run_agent` y `_complete_quick_turn`) y de `consume_mention` en `_recover_missing_items`.

**Consecuencias.**

- Como máximo se ejecuta una ronda adicional, con un límite de tiempo `_RECOVERY_TIMEOUT_S = 6.0` y restringida a `_RECOVERABLE_TOOLS` (`register_expense`, `register_extra_income`, `change_tarifa`), siempre en ejecución en seco. Una aserción garantiza que ese conjunto esté contenido en `_DRY_RUN_AWARE_TOOLS`.
- Si aun así falta un monto, se añade un aviso al texto final en lugar de omitirlo.
- El diseño es conservador: un falso positivo cuesta una ronda extra al LLM (con `tool_choice="auto"`, de modo que el modelo puede no llamar ninguna herramienta) y, como mucho, una tarjeta visible adicional que el usuario puede quitar, porque nada se guarda sin confirmación. Al ser puro, el módulo se prueba sin base de datos (ver [Pruebas y aseguramiento de la calidad](13-pruebas-y-calidad.md)).

### 4.13 Observador mediante callbacks y WebSocket

**Problema.** Un turno del asistente puede tardar varios segundos. El cliente necesita retroalimentación progresiva (acuse, cada herramienta ejecutada, respuesta final, audio) sin que la lógica del agente conozca el transporte.

**Dónde.**

- Backend: `run_chat_turn` acepta los callbacks opcionales `on_ack` y `on_tool_call` (tipos `OnAck` y `OnToolCall` en [pipeline.py](../Backend/src/bovapp/services/pipeline.py)) y pasa `on_tool_call` a `run_agent`. [chat_ws.py](../Backend/src/bovapp/api/chat_ws.py) los implementa enviando frames JSON (`assistant_ack`, `tool_call`) y, al final, `assistant_message` y el audio TTS como frame binario.
- Android: [ChatWsClient.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/voice/ChatWsClient.kt) publica cada frame como un `ChatEvent` sellado (`Ack`, `AssistantAck`, `ToolCall`, `AssistantMessage`, entre otros) en un `MutableSharedFlow<ChatEvent>(extraBufferCapacity = 32)`.
- Web: [useChat.ts](../Frontend/src/lib/useChat.ts) procesa los mismos frames y actualiza el estado de React.

```python
# api/chat_ws.py
async def on_tool_call(name: str, args: dict[str, Any], result: dict[str, Any]) -> None:
    await ws.send_json({"type": "tool_call", "name": name, "args": args, "result": result})
```

**Consecuencias.** El agente queda desacoplado del WebSocket: los callbacks son opcionales y sus excepciones se ignoran para no interrumpir el turno. En voz no se notifican las vistas previas fallidas, para no generar tarjetas que luego fallarían al confirmar. Como los frames sueltos pueden llegar desordenados, el backend también incluye las `tool_calls` dentro del frame `assistant_message`: Android las toma como fuente de verdad para armar la tarjeta, mientras que la web construye el mensaje con la instantánea de los frames `tool_call` acumulados, leída mediante una actualización funcional del estado. El protocolo completo se describe en [Referencia de la API](07-referencia-api.md).

### 4.14 Proxy de WebSocket para voz a texto

**Problema.** La transcripción en tiempo real usa ElevenLabs Scribe. Conectar el navegador o el teléfono directamente expondría la clave de API.

**Dónde.** [stt_ws.py](../Backend/src/bovapp/api/stt_ws.py) recibe audio PCM de 16 bits a 16 kHz del cliente, abre la sesión con el proveedor y reenvía en ambos sentidos con dos tareas concurrentes (`asyncio.create_task`), una por dirección.

**Consecuencias.** La credencial permanece en el servidor y el protocolo hacia el cliente es propio (`ready`, `partial`, `final`, `error`, `closed`), lo que aísla a los clientes de cambios del proveedor. El costo es un salto de red adicional y el mantenimiento de dos conexiones por sesión.

### 4.15 Bloqueo pesimista con `SELECT ... FOR UPDATE`

**Problema.** Mover un archivo entre Facturas y Documentos copia los bytes, crea el registro de destino y borra el de origen; al mover un documento a Facturas, además, el OCR corre dentro de la misma solicitud (entre 5 y 15 s según el comentario del código). Si el teléfono agota su tiempo de espera y el usuario reintenta, una segunda solicitud concurrente podría crear un duplicado.

**Dónde.** `move_document_to_invoices` en [api/invoices.py](../Backend/src/bovapp/api/invoices.py) y `move_invoice_to_documents` en [api/library.py](../Backend/src/bovapp/api/library.py).

```python
# api/library.py
invoice = (
    await db.execute(
        select(Invoice).where(Invoice.id == invoice_id).with_for_update()
    )
).scalar_one_or_none()
if invoice is None or invoice.user_id != current_user.id:
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Factura no encontrada")
```

**Consecuencias.** La segunda solicitud espera a que termine la primera y luego recibe 404 porque el origen ya no existe; el cliente localiza el archivo movido mediante `GET /api/library/locate` (sección 4.16). Los bloqueos se mantienen durante toda la operación, lo que es aceptable con el volumen de un solo negocio pero no escalaría a alta concurrencia.

### 4.16 Deduplicación e identificación por hash SHA-256

**Problema.** El mismo comprobante puede subirse dos veces (desde la web y el teléfono, o por un reintento), y un archivo movido entre módulos desde otro dispositivo debe poder localizarse.

**Dónde.**

- Las tablas `invoices` y `documents` guardan `file_sha256` (`String(64)`, indexado) en [models/invoice.py](../Backend/src/bovapp/models/invoice.py) y [models/document.py](../Backend/src/bovapp/models/document.py).
- La subida de facturas en [api/invoices.py](../Backend/src/bovapp/api/invoices.py) calcula el hash antes del OCR y, salvo `force=true`, devuelve `duplicate_of` si ya existe una factura archivada con el mismo hash.
- `GET /api/library/locate?sha256=...` en [api/library.py](../Backend/src/bovapp/api/library.py) responde dónde vive hoy un archivo (`kind` igual a `"factura"`, `"documento"` o nulo).
- En Android, [ScanUploader.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/scan/ScanUploader.kt) calcula el hash con `LocalFiles.sha256Hex` y consulta `locate` para reconciliar escaneos subidos o movidos.

```python
# api/invoices.py
sha = hashlib.sha256(content).hexdigest()
if not force:
    existing = (await db.execute(
        select(Invoice)
        .where(Invoice.user_id == current_user.id)
        .where(Invoice.guardada.is_(True))
        .where(Invoice.file_sha256 == sha)
        ...
    )).scalar_one_or_none()
    if existing is not None:
        return InvoiceUploadResult(invoice=None, duplicate_of=InvoiceRead.model_validate(existing))
```

**Consecuencias.** Se evita gastar OCR en duplicados exactos y el hash actúa como identidad estable del contenido entre dispositivos. El hash solo detecta copias idénticas byte a byte; para una foto distinta del mismo comprobante, `_find_semantic_duplicates` en [api/invoices.py](../Backend/src/bovapp/api/invoices.py) compara además el RUC del emisor, la serie y el número extraídos por el OCR, y solo marca como duplicadas las facturas subidas después de la original.

### 4.17 Caché de resultados con clave hash canónica

**Problema.** Los análisis del dashboard generados por IA son costosos y lentos; repetir la misma consulta no debe volver a invocar al LLM.

**Dónde.** [dashboard_insights.py](../Backend/src/bovapp/services/dashboard_insights.py) y la tabla `dashboard_insight_cache` ([models/dashboard_insight_cache.py](../Backend/src/bovapp/models/dashboard_insight_cache.py)), con clave `(user_id, insight_kind, params_hash)`.

```python
def _params_hash(params: dict[str, Any]) -> str:
    canonical = json.dumps(params, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
```

La función orquestadora `_cached_or_generate` recibe un `generator` (una clausura que llama al LLM) y aplica el patrón de caché al margen (cache-aside): si `force=False` y hay entrada, la devuelve con `cached=True`; si no, invoca al generador y reemplaza la entrada (`_upsert_cache` borra la fila de esa clave e inserta la nueva).

**Consecuencias.** Parámetros equivalentes producen la misma clave aunque cambie el orden de las claves JSON. Un resultado vacío nunca se guarda: sin `force` se conserva la entrada previa, y con `force=True` la entrada previa se elimina para no servir un análisis obsoleto. La invalidación es manual, mediante `force=true` desde el botón "Actualizar"; en el frontend se combina con `staleTime: Infinity` (sección 6.1).

### 4.18 Reconciliación periódica y tareas en segundo plano

**Problema.** Los avisos de vencimiento de documentos dependen de la fecha actual y de datos que cambian (renovaciones, fechas editadas, documentos borrados). Mantenerlos actualizados con disparadores en cada operación sería frágil.

**Dónde.**

- `reconcile_user_notifications` en [notifications_scheduler.py](../Backend/src/bovapp/services/notifications_scheduler.py) calcula el conjunto **deseado** de avisos (documentos vencidos o por vencer dentro de `EXPIRING_SOON_WINDOW_DAYS = 45` días), lo compara con los avisos **existentes** y crea, actualiza o elimina según la diferencia. No recrea avisos descartados, salvo que el documento se haya editado después del descarte.
- `notifications_scheduler_loop(interval_hours=6)` se lanza en el `lifespan` de [main.py](../Backend/src/bovapp/main.py) con `asyncio.create_task`, junto con la limpieza periódica de borradores de facturas. Ambas tareas se cancelan al apagar la aplicación.
- `POST /api/notifications/reconcile` permite forzar una pasada.
- Tareas de disparo sin espera (fire-and-forget) con `asyncio.create_task`: `schedule_expiry_extraction` en [document_expiry_extractor.py](../Backend/src/bovapp/services/document_expiry_extractor.py), que abre su propia sesión de base de datos, y `schedule_preview_generation` en [document_previews.py](../Backend/src/bovapp/services/document_previews.py), que no usa la base de datos (convierte el archivo y guarda la vista previa en el almacenamiento de objetos).
- La misma pasada periódica, en `reconcile_all_users`, intenta además extraer vencimientos pendientes con `auto_extract_for_user` (hasta 10 documentos sin fecha por usuario y pasada).

```python
async def notifications_scheduler_loop(interval_hours: int = 6) -> None:
    interval_seconds = max(60, interval_hours * 3600)
    while True:
        try:
            async with SessionLocal() as db:
                totals = await reconcile_all_users(db)
            ...
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Falla en el scheduler de notificaciones: %s", exc)
        await asyncio.sleep(interval_seconds)
```

**Consecuencias.** La reconciliación es idempotente: ejecutarla varias veces produce el mismo estado, y un fallo se corrige solo en la siguiente pasada. Las tareas viven dentro del proceso web, sin cola de trabajos externa: si el proceso se reinicia, una tarea de disparo sin espera en curso se pierde. La extracción de vencimientos se recupera en la pasada periódica siguiente (`auto_extract_for_user`) y la vista previa se genera bajo demanda al abrirla (`ensure_preview_pdf`). Redis está declarado en la configuración y en `docker-compose.yml`, pero el código no lo utiliza.

### 4.19 Plantillas de vista con manifiesto

**Problema.** Sia genera presentaciones de resultados. Si el LLM redactara HTML libre, el diseño sería inconsistente y difícil de validar.

**Dónde.** `Backend/templates/slides/` contiene plantillas Jinja2 (`flota/`, 11 plantillas; `por_bus/`, 4 plantillas) y [manifest.json](../Backend/templates/slides/manifest.json), que describe para cada plantilla su propósito y las variables que espera. [documents.py](../Backend/src/bovapp/services/documents.py) configura el entorno Jinja2 y renderiza.

```python
_env = Environment(
    loader=FileSystemLoader(str(SLIDES_DIR)),
    autoescape=select_autoescape(["html", "j2"]),
)
_env.filters["money"] = _money
_env.filters["as_dict"] = _as_dict
_env.filters["as_list"] = _as_list
```

**Consecuencias.** El manifiesto funciona como contrato entre el LLM (que elige la plantilla y proporciona datos) y el renderizador (que controla la presentación). El escape automático reduce el riesgo de inyección de HTML desde los datos. Los errores de renderizado se devuelven con pistas para que el agente reintente con la forma correcta. No es el patrón Template Method de GoF: las plantillas no usan herencia (`{% extends %}` ni bloques); cada archivo es independiente.

### 4.20 URL de capacidad para compartir

**Problema.** Compartir una presentación con un socio sin crearle una cuenta.

**Dónde.** [share.py](../Backend/src/bovapp/api/share.py) y el modelo `SharedLink`: el enlace lleva un token generado con `secrets.token_urlsafe(32)` (256 bits) y es revocable mediante `revoked_at`.

**Consecuencias.** La posesión del enlace concede acceso de solo lectura sin autenticación; la seguridad depende de la entropía del token y de la revocación.

## 5. Patrones de la app Android

### 5.1 Inyección de dependencias con Hilt y singletons

**Problema.** La app comparte un único cliente HTTP, almacenes de sesión y clientes de WebSocket entre muchas pantallas; construirlos a mano en cada ViewModel duplicaría conexiones y estado.

**Dónde.**

- [NetworkModule.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/di/NetworkModule.kt): `@Module @InstallIn(SingletonComponent::class)` con métodos fábrica `@Provides @Singleton` para `Json`, `HttpLoggingInterceptor`, `OkHttpClient`, `Retrofit` y `BovApi`.
- [AuthBindingModule.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/di/AuthBindingModule.kt): `@Binds` asocia la interfaz `TokenProvider` con su implementación `TokenStore` (inversión de dependencias).
- 30 clases anotadas con `@Singleton` (repositorios, cargadores, clientes de voz, almacenes), todas con `@Inject constructor`.
- ViewModel de pantalla con `@HiltViewModel`, obtenidos en Compose con `hiltViewModel()`.

```kotlin
@Provides
@Singleton
fun provideBovApi(retrofit: Retrofit): BovApi =
    retrofit.create(BovApi::class.java)

@Binds
@Singleton
abstract fun bindTokenProvider(impl: TokenStore): TokenProvider
```

**Consecuencias.** Todas las llamadas REST comparten el `OkHttpClient` provisto por Hilt (grupo de conexiones compartido) y hay un único estado de sesión. No es el único cliente de la app: `TokenAuthenticator` usa uno propio sin interceptores para la renovación, y `ChatWsClient` y `SttClient` construyen el suyo para los WebSocket. `TokenAuthenticator` recibe `Provider<Json>` en lugar de `Json` para romper un ciclo de dependencias. El ámbito singleton hace que el estado sobreviva entre pantallas, pero exige limpiarlo al cerrar sesión; algunas cachés locales no se borran en el cierre de sesión (ver [Documentación técnica de la app Android](10-app-android.md)).

### 5.2 Repository con `Result<T>` y traducción centralizada de errores

**Problema.** Cada pantalla necesita mensajes de error comprensibles en español para un usuario no técnico, sin repetir el manejo de códigos HTTP y excepciones de red.

**Dónde.** [ApiResult.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/api/ApiResult.kt) define `apiCall` y `apiCallUnit`, las excepciones tipadas `ApiException`, `NetworkException` y `UserFacingException`, la función `errorMessageFor(code, detail)` y la extensión `Throwable.userMessage()`. Los repositorios de dominio (por ejemplo, [BusRepository.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/bus/BusRepository.kt)) devuelven `Result<T>`.

```kotlin
suspend fun <T> apiCall(block: suspend () -> Response<T>): Result<T> {
    return try {
        val resp = block()
        if (resp.isSuccessful) {
            val body = resp.body()
            if (body != null) Result.success(body)
            else Result.failure(ApiException(resp.code(), MSG_EMPTY_RESPONSE, null))
        } else {
            Result.failure(resp.toApiException())
        }
    } catch (ce: CancellationException) {
        throw ce
    } catch (t: Throwable) {
        Result.failure(t.toNetworkOrSelf())
    }
}

// BusRepository
suspend fun list(): Result<List<BusSummary>> =
    apiCall { api.listBuses() }.mapCatching { list -> list.map { it.toBusSummary() } }
```

**Consecuencias.** Los ViewModel solo distinguen éxito o fallo y muestran `userMessage()`. La cancelación de corrutinas nunca se captura. Un 404 con `detail == "Not Found"` (ruta inexistente en un servidor desactualizado) se traduce a `MSG_OLD_SERVER`. Limitación: algunos componentes (`HomeRepository`, `InvoiceUploader`, `ChatAttachmentUploader`, el inicio de sesión de `AuthRepository`) usan un manejo propio con `try/catch`, lo que genera estilos de error mixtos.

### 5.3 DTO con mapeadores a modelo de dominio

**Problema.** El backend usa nombres en `snake_case`, fechas como texto y montos como números o cadenas; la interfaz necesita tipos de Kotlin idiomáticos (`LocalDate`, enumeraciones, `camelCase`).

**Dónde.** `data/api/dto/` contiene clases `@Serializable` que reflejan el formato de transporte; los repositorios las convierten con funciones de extensión `toDomain()` o `toBusSummary()` (por ejemplo, en [CalendarRepository.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/calendar/CalendarRepository.kt)). El `Json` compartido se configura con `ignoreUnknownKeys = true` y `explicitNulls = false`.

```kotlin
private fun CalendarDayDto.toDomain(): CalendarDay = CalendarDay(
    fecha = LocalDate.parse(fecha),
    status = trabajado.toStatus(),
    tarifaValor = tarifa_valor,
    notas = notas,
    recordId = record_id,
    tarifaId = tarifa_id,
)
```

**Consecuencias.** La interfaz queda aislada del formato de la API y los campos nuevos del backend no rompen la app. Como `explicitNulls = false` omite los nulos al serializar, las actualizaciones que deben enviar `null` explícito (limpiar un campo) construyen el cuerpo a mano con `jsonBody { ... }`.

### 5.4 MVVM con `StateFlow`, estados sellados y eventos de una sola vez

**Problema.** El estado de pantalla debe sobrevivir a recomposiciones y rotaciones, y los mensajes transitorios (snackbar, navegación) no deben repetirse al volver a suscribirse.

**Dónde.** Patrón común en los ViewModel de `ui/`. Ejemplo: [BusesViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/buses/BusesViewModel.kt).

```kotlin
private val _state = MutableStateFlow(BusesUiState())
val state: StateFlow<BusesUiState> = _state.asStateFlow()

private val _messages = Channel<String>(Channel.BUFFERED)
val messages: Flow<String> = _messages.receiveAsFlow()

fun startEdit(bus: BusSummary) {
    _state.update { it.copy(editing = BusEditTarget.Edit(bus), saving = false, saveError = null) }
}
```

```kotlin
// BusesScreen.kt
val state by viewModel.state.collectAsStateWithLifecycle()
LaunchedEffect(viewModel) {
    viewModel.messages.collect { text -> ... showSnackbar(text) }
}
```

**Consecuencias.**

- El estado es una `data class` inmutable que se actualiza con `copy`, o una `sealed interface` para estados excluyentes (`HomeUiState`, `DayDetailContent`, `DashboardData`, `AuthState`). Los resultados de operaciones también se modelan con tipos sellados (`MoveOutcome`, `InvoiceUploadOutcome`, `ChatEvent`, `SttEvent`), lo que obliga a un `when` exhaustivo.
- Los eventos de una sola vez usan `Channel` expuesto como `Flow` o `SharedFlow`; en algunas pantallas se usa `StateFlow<String?>` con una función `consume`.
- Los ViewModel distinguen modos de carga (primera carga, refresco manual, refresco silencioso) y conservan los datos en pantalla si un refresco falla. El detalle por pantalla está en [Documentación técnica de la app Android](10-app-android.md).

### 5.5 Cadena de interceptores y renovación de sesión con candado

**Problema.** Cada solicitud necesita el token de acceso y, cuando este vence (8 h según el valor por defecto de `auth_access_token_minutes` en [config.py](../Backend/src/bovapp/config.py)), debe renovarse de forma transparente. Si varias solicitudes vencen a la vez, no deben lanzar varias renovaciones concurrentes.

**Dónde.** [AuthInterceptor.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/auth/AuthInterceptor.kt) añade `Authorization: Bearer` excepto en `login-mobile` y `refresh-mobile`. [TokenAuthenticator.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/auth/TokenAuthenticator.kt) implementa `okhttp3.Authenticator`, que OkHttp invoca ante un 401. Ambos se encadenan en el `OkHttpClient` de `NetworkModule` (cadena de responsabilidad de OkHttp).

```kotlin
synchronized(refreshLock) {
    val currentRefresh = tokenProvider.getRefreshToken() ?: return null
    // Si otro hilo ya renovó mientras se esperaba el candado, se reutiliza el token nuevo.
    val currentAccess = tokenProvider.getAccessToken()
    val originalAuth = originalRequest.header("Authorization")
    if (currentAccess != null && originalAuth != null && originalAuth != "Bearer $currentAccess") {
        return originalRequest.newBuilder().header("Authorization", "Bearer $currentAccess").build()
    }
    ...
    return when (val result = doRefreshBlocking(currentRefresh)) {
        is RefreshResult.Ok -> { ... }
        RefreshResult.Rejected -> { ... tokenProvider.clear() ... null }
        is RefreshResult.Transient -> { ... throw IOException(MSG_NO_CONNECTION, result.cause) }
    }
}
```

**Consecuencias.**

- Una sola renovación atiende a todas las solicitudes que esperaban; la renovación usa un `OkHttpClient` separado, sin interceptores, para evitar un bucle 401-renovación-401. Además, `responseCount(response) >= 2` corta los reintentos repetidos.
- Se distingue un rechazo real (401 o 403 del endpoint de renovación, que cierra la sesión) de un fallo transitorio (sin señal, tiempo agotado, cualquier otro código de error o una respuesta sin cuerpo, que conserva los tokens). Tras un fallo transitorio, durante 3 s (`TRANSIENT_BACKOFF_NANOS`) no se repite la renovación con el mismo token.
- Los WebSocket no pasan por el autenticador: `SessionRefresher` renueva el token antes de abrirlos, y el token viaja en la URL (`?token=`).
- Arranque optimista: [AuthRepository.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/auth/AuthRepository.kt) entra con el usuario en caché si `/me` tarda más de `BOOTSTRAP_WAIT_MS = 3_000` y usa `compareAndSet` sobre el `StateFlow<AuthState>` para evitar carreras entre la verificación tardía y otros cambios de estado.

### 5.6 Ámbitos de corrutinas que sobreviven a la pantalla

**Problema.** Algunas escrituras deben completarse aunque el usuario cierre la pantalla que las inició: confirmar acciones de voz, archivar facturas o subir escaneos.

**Dónde.**

- Singletons con ámbito propio `CoroutineScope(SupervisorJob() + Dispatchers.IO)`: `AuthRepository`, [ScanUploader.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/scan/ScanUploader.kt) (con un `CoroutineExceptionHandler`) y [ChatWsClient.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/voice/ChatWsClient.kt).
- `writeScope` en el `companion object` de [VoiceRecorderViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/voice/VoiceRecorderViewModel.kt), usado por `runSurvivingClose`.
- `withContext(NonCancellable)` en [NotificationsViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/notifications/NotificationsViewModel.kt) y [ScanDetailViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/scans/ScanDetailViewModel.kt).

```kotlin
private val writeScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

private suspend fun <T> runSurvivingClose(block: suspend () -> T): T =
    writeScope.async { block() }.await()
```

**Consecuencias.** Lo que el usuario ya aceptó se guarda aunque se destruya el ViewModel; si este ya no existe, solo se descarta el resultado. `SupervisorJob` evita que el fallo de una tarea cancele las demás. Como contrapartida, estas corrutinas no están ligadas al ciclo de vida y deben mantenerse acotadas.

### 5.7 Offline-first y caché local

**Problema.** El usuario trabaja en carretera con señal intermitente. Escanear un documento, verlo de nuevo o abrir la app no debe depender de tener conexión en ese momento.

**Dónde.**

- **Escaneos**: `ScanUploader.saveAndUpload` guarda primero el PDF en el dispositivo y luego lo sube. `ScanDoc` tiene el estado `ScanSyncState { LOCAL, PENDING, UPLOADING, SYNCED, ERROR }`. `retryPending()` se dispara con un `ConnectivityManager.NetworkCallback` cuando una red pasa a tener internet validado (`NET_CAPABILITY_VALIDATED`); los errores que no son de red esperan `ERROR_RETRY_BACKOFF_MS = 15 * 60 * 1000L` antes de reintentarse automáticamente.
- **Archivos remotos**: [RemoteFiles.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/files/RemoteFiles.kt) guarda en `cacheDir/remote_files/` con nombres `inv_{id}.{ext}` y `doc_{id}_{hash de updatedAt}.{ext}`: un cambio en `updatedAt` invalida la copia y, sin señal, se devuelve la última copia guardada.
- **Biblioteca**: `LibraryOfflineCache` en [DocumentsViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/library/DocumentsViewModel.kt) conserva los datos de carpetas y documentos ya vistos (no los archivos). La copia pertenece a una sola cuenta: si entra otra cuenta en el dispositivo, se borra.
- **Escrituras atómicas**: [ScanStore.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/scan/ScanStore.kt) escribe `index.json.tmp` y lo renombra a `index.json`; `RemoteFiles` descarga a un temporal y lo renombra al terminar.

```kotlin
// ScanUploader.retryPending
s.syncState == ScanSyncState.PENDING -> enqueue(s.id, notify = false)
s.syncState == ScanSyncState.ERROR &&
    now - (s.syncStartedAtEpochMs ?: 0L) > ERROR_RETRY_BACKOFF_MS ->
    enqueue(s.id, notify = false)
s.syncState == ScanSyncState.UPLOADING -> enqueue(s.id, notify = false)
```

**Consecuencias.** El trabajo del usuario nunca se pierde por falta de señal y la sincronización es automática. El renombrado atómico evita índices o archivos a medio escribir si la app se cierra; si el índice de escaneos está dañado, se guarda una copia `index.corrupt-*.json` en lugar de sobrescribirlo. Como costo, hay más estados que gestionar y las cachés ocupan almacenamiento del dispositivo.

### 5.8 Exclusión mutua por recurso

**Problema.** Dos operaciones sobre el mismo escaneo (subir y mover) o sobre el mismo archivo remoto (vista previa y "Abrir") podrían ejecutarse a la vez y pisarse.

**Dónde.** `ScanUploader` mantiene un `HashMap<String, Mutex>` y `RemoteFiles` un `ConcurrentHashMap<String, Mutex>`, ambos con un candado por identificador obtenido con `lockFor(id)`.

```kotlin
private val locks = HashMap<String, Mutex>()

private fun lockFor(id: String): Mutex = synchronized(locks) {
    locks.getOrPut(id) { Mutex() }
}
```

**Consecuencias.** Las operaciones sobre recursos distintos siguen siendo concurrentes y las del mismo recurso se serializan; en `RemoteFiles`, la segunda llamada reutiliza el archivo que la primera ya descargó. La subida de escaneos usa `tryLock`: si ya hay una subida o un movimiento en curso para ese escaneo, el nuevo intento se omite en lugar de esperar. Los mapas de candados no se purgan, lo que es aceptable dado el número de escaneos y archivos de un usuario.

### 5.9 Idempotencia en el cliente

**Problema.** Con señal débil, el servidor puede guardar un gasto pero la respuesta no llegar. Reintentar a ciegas lo duplicaría.

**Dónde.** `uncertainCreates` y `mutate(...)` en [DayDetailViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/calendar/day/DayDetailViewModel.kt): si una alta falla con `NetworkException`, se registra como dudosa junto con un predicado que reconoce el movimiento nuevo; antes de reenviarla, se recarga el día para comprobar si ya existe. En escaneos, el hash SHA-256 y `GET /api/library/locate` cumplen la misma función (sección 4.16).

**Consecuencias.** Se evita el duplicado sin requerir claves de idempotencia en el servidor. Si no se puede comprobar (sigue sin señal), no se reenvía y se pide al usuario que revise su conexión. El mecanismo es específico de cada flujo, no una solución general.

### 5.10 Descarte de respuestas obsoletas por generación

**Problema.** Si el usuario cambia de día o de bus mientras una carga está en curso, la respuesta antigua podría sobrescribir el estado de la nueva selección.

**Dónde.** Contadores `monthGeneration` y `payrollGeneration` en [DayDetailViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/calendar/day/DayDetailViewModel.kt) y `loadGeneration` en [DocumentsViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/library/DocumentsViewModel.kt); otros ViewModel cancelan el `Job` anterior.

```kotlin
val gen = ++monthGeneration
val bus = busId
val result = calendarRepository.getCalendar(bus, f.year, f.monthValue)
if (gen != monthGeneration || bus != busId || f != fecha) return false
```

**Consecuencias.** Solo se aplica la respuesta de la solicitud más reciente, con un costo mínimo. La solicitud antigua se completa igualmente en red, pero su resultado se ignora.

### 5.11 Sondeo condicionado a suscriptores

**Problema.** El contador de avisos no leídos debe actualizarse periódicamente, pero solo mientras alguna pantalla lo muestre.

**Dónde.** [MoreViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/more/MoreViewModel.kt).

```kotlin
private val pollTicks: Flow<Unit> = _unreadCount.subscriptionCount
    .map { it > 0 }
    .distinctUntilChanged()
    .flatMapLatest { observed -> if (observed) ticker() else emptyFlow() }
```

**Consecuencias.** Sin observadores no hay tráfico de red. Los ticks se combinan con las solicitudes de refresco forzado y se descartan los que llegan poco después de otra solicitud, lo que evita consultas redundantes.

## 6. Patrones del frontend web

### 6.1 React Query como caché del estado del servidor

**Problema.** Varias pantallas muestran los mismos datos (por ejemplo, la lista de buses) y deben reflejar los cambios tras una mutación, sin gestionar a mano la carga, el error y la caché.

**Dónde.** [main.tsx](../Frontend/src/main.tsx) crea el `QueryClient` global; las páginas y componentes usan `useQuery` con claves jerárquicas (`["buses"]`, `["calendar", busId, year, month]`, `["dashboard", "summary", ...]`) y `useMutation` con invalidación por prefijo.

```tsx
// main.tsx
const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 30_000, refetchOnWindowFocus: false },
  },
});

// components/buses/BusModal.tsx
const update = useMutation({
  mutationFn: () => api.updateBus(bus!.id, { ... }),
  onSuccess: () => {
    queryClient.invalidateQueries({ queryKey: ["buses"] });
    queryClient.invalidateQueries({ queryKey: ["calendar"] });
    onClose();
  },
});
```

Variantes verificadas:

- `placeholderData: keepPreviousData` en el calendario y el dashboard, para evitar parpadeos al cambiar de mes o de filtro.
- Contenido costoso de IA en [AiInsightsSection.tsx](../Frontend/src/components/dashboard/AiInsightsSection.tsx): `staleTime: Infinity` y `retry: 1`; la regeneración usa una mutación con `force=true` y escribe el resultado con `setQueryData`, sin un GET adicional.
- Sondeo con `refetchInterval` (contador de notificaciones en el menú lateral y lista de conversaciones).

**Consecuencias.** Una sola petición atiende a todos los consumidores de una clave y la caché se comparte entre páginas. Limitación verificada: las escrituras que realiza Sia por chat no invalidan las claves `["calendar"]`, `["dashboard"]` ni `["expenses"]`; esos datos se actualizan al vencer el `staleTime` y volver a montar las consultas.

### 6.2 Hooks personalizados

**Problema.** La conexión WebSocket del chat, la captura de audio para voz a texto, la reproducción de TTS y los gestos de arrastrar o pulsar prolongadamente son lógicas con estado que varias pantallas necesitan.

**Dónde.** `lib/`: [useChat.ts](../Frontend/src/lib/useChat.ts), [useStt.ts](../Frontend/src/lib/useStt.ts), [useTts.ts](../Frontend/src/lib/useTts.ts), [useFileDrop.ts](../Frontend/src/lib/useFileDrop.ts), [useLongPress.tsx](../Frontend/src/lib/useLongPress.tsx) y [useMediaQuery.tsx](../Frontend/src/lib/useMediaQuery.tsx) (`useTouchPrimary`, `useIsMobile`, `useIsTabletUp`, `useReducedMotionPref`).

**Consecuencias.** Los componentes consumen una interfaz declarativa (por ejemplo, `useChat()` devuelve `status`, `messages`, `sendMessage`, entre otros) y los recursos (WebSocket, `AudioContext`, URL de objetos) se liberan en la limpieza del efecto. Cada instancia de `useChat` abre su propio WebSocket, por lo que `ChatPage` y el panel compacto de `SiaFab` (que se monta tras la primera apertura) mantienen conexiones independientes.

### 6.3 Proveedores de contexto y ruta protegida

**Problema.** La sesión, el tema visual y el estado del menú lateral se necesitan en toda la aplicación, y las rutas privadas no deben mostrarse sin sesión.

**Dónde.** [App.tsx](../Frontend/src/App.tsx) anida `ThemeProvider` y `AuthProvider`; `SidebarPinProvider` envuelve el diseño en [AppLayout.tsx](../Frontend/src/components/AppLayout.tsx). Cada contexto expone un hook (`useAuth`, `useTheme`, `useSidebarPin`). [ProtectedRoute.tsx](../Frontend/src/components/ProtectedRoute.tsx) actúa como guardia de ruta.

```tsx
export default function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, isLoading } = useAuth();
  const location = useLocation();
  if (isLoading) { return ( ... spinner ... ); }
  if (!user) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }
  return <>{children}</>;
}
```

**Consecuencias.** La sesión se restaura una sola vez al montar (`initialRefreshOnce`, que evita la doble ejecución de `StrictMode` en desarrollo) y la redirección conserva la ruta de origen para volver tras iniciar sesión.

### 6.4 Componentes controlados

**Problema.** Los formularios deben validar y normalizar la entrada (por ejemplo, la placa en mayúsculas) y enviar exactamente lo que se muestra.

**Dónde.** Formularios y modales como [BusModal.tsx](../Frontend/src/components/buses/BusModal.tsx): cada campo tiene su `useState`, el `input` recibe `value` y `onChange`, y un `useEffect` reinicia el formulario cuando cambia la entidad editada.

```tsx
const [placa, setPlaca] = useState(bus?.placa ?? "");
...
<input value={placa} onChange={(e) => setPlaca(e.target.value.toUpperCase())} ... />
```

**Consecuencias.** El estado de React es la única fuente de verdad del formulario, lo que permite normalizar la entrada al escribir y construir la carga útil de la mutación directamente desde el estado. El costo es más código por campo que con una biblioteca de formularios.

### 6.5 Envoltorio HTTP centralizado y uniones discriminadas

**Problema.** Todas las peticiones deben enviar cookies, añadir el token CSRF en las mutaciones y reaccionar de forma uniforme ante una sesión vencida.

**Dónde.** `http<T>` y `httpForm<T>` en [api.ts](../Frontend/src/lib/api.ts), que exporta el objeto `api` con una función por endpoint. [authState.ts](../Frontend/src/lib/authState.ts) es un singleton de módulo (fuera de React) que guarda el token CSRF y el manejador de 401.

```ts
async function http<T>(path: string, init?: RequestInit): Promise<T> {
  const method = (init?.method || "GET").toUpperCase();
  ...
  if (MUTATING_METHODS.has(method)) {
    const csrf = getCsrfToken();
    if (csrf) headers["X-CSRF-Token"] = csrf;
  }
  const res = await fetch(`${API_BASE}${path}`, { credentials: "include", ...init, headers });
  if (res.status === 401) {
    triggerUnauthorized();
    throw new Error("401 Sin sesión");
  }
  ...
}
```

Las operaciones en las que un 409 es un resultado esperado (subir un documento con nombre repetido, mover una factura vinculada o duplicada) devuelven una **unión discriminada** en lugar de lanzar una excepción: `{ kind: "ok", ... }` o `{ kind: "conflict", conflict }`.

**Consecuencias.** `getCsrfToken()` prioriza la cookie viva `bov_csrf` sobre el valor en memoria, lo que corrigió errores 403 cuando dos renovaciones concurrentes rotaban el token. Cualquier 401 (o el cierre de un WebSocket con código 1008) limpia la sesión local y `ProtectedRoute` redirige al inicio de sesión. Los errores se representan como `Error` con el texto `"<status> <statusText>: <cuerpo>"`, y la extracción del `detail` depende de ayudantes como `apiErrorMessage`, cuyo uso no es uniforme en todas las pantallas.

### 6.6 Interfaz optimista y reconexión

**Problema.** En el chat, el mensaje del usuario debe aparecer al instante, aunque el servidor tarde varios segundos en responder, y la conexión debe restablecerse si se cae.

**Dónde.** `sendMessage` y `connect` en [useChat.ts](../Frontend/src/lib/useChat.ts).

```ts
const optimisticUserMsg: ChatMessage = {
  id: -Date.now(),
  conversation_id: conversationIdRef.current ?? 0,
  role: "user",
  content: trimmed,
  ...
};
setMessages((prev) => [...prev, optimisticUserMsg]);
```

**Consecuencias.** El identificador negativo distingue el mensaje optimista de los persistidos. Las actualizaciones de estado usan la forma funcional (`prev => ...`) para no perder frames que llegan seguidos. La reconexión usa un retardo fijo `RECONNECT_DELAY_MS = 1500`, sin retroceso exponencial ni límite de intentos, salvo el código 1008, que dispara el cierre de sesión en lugar de reconectar.

### 6.7 Composición con portal para modales

**Problema.** Los modales deben superponerse a todo el diseño, bloquear el desplazamiento, cerrarse con Escape y animarse de forma consistente.

**Dónde.** `ModalShell` en [ui.tsx](../Frontend/src/components/ui.tsx) renderiza con `createPortal` en `document.body` y recibe el contenido como `children`, junto con `zIndex`, `align`, `closeOnBackdrop` y `closeOnEsc`. Los modales de dominio (por ejemplo, `BusModal`) se componen sobre él.

**Consecuencias.** El comportamiento común (fondo, animación, accesibilidad con `role="dialog"` y `aria-modal`) se define una sola vez. El apilamiento de modales se resuelve con valores de `zIndex` asignados manualmente, que deben mantenerse coherentes entre componentes.

## 7. Patrones evaluados que no se encontraron o son parciales

| Patrón candidato | Situación verificada en el código |
|---|---|
| Capa de casos de uso en Android | No existe; los ViewModel llaman directamente a los repositorios (3.2). |
| Strategy con jerarquía de clientes LLM | No existe; hay una única clase `LLMClient` parametrizada y la selección es condicional en el llamador (4.6). La estrategia intercambiable sí se aplica en el almacenamiento (4.7). |
| Template Method (GoF) | No aplica en sentido estricto: las plantillas Jinja no usan herencia (4.19). |
| Repository en el backend | No existe una capa de repositorios; los routers y servicios consultan el ORM directamente (3.1). |
| Unidad de trabajo explícita | Solo la implícita de `AsyncSession`; no hay decorador ni gestor transaccional común (4.4). |
| Cola de trabajos o caché con Redis | Redis está declarado en `config.py`, `pyproject.toml` y `docker-compose.yml`, pero no se encontró uso en el código. Las tareas en segundo plano usan `asyncio.create_task` en el mismo proceso (4.18). |
| Vista previa y confirmación en el chat web | No se usa: la web no envía `quick_mode` y sus escrituras por chat son inmediatas (4.11). |
| Retroceso exponencial en la reconexión WebSocket web | No existe; el retardo es fijo (6.6). |
| Invalidación de caché por eventos del asistente en la web | No existe; los frames `tool_call` no invalidan consultas de React Query (6.1). |

## 8. Consecuencias globales

- **Robustez ante la conectividad del usuario final.** El conjunto de patrones de 4.11, 4.15, 4.16 y 5.5 a 5.10 responde a una restricción de dominio: el usuario principal opera desde un teléfono con señal intermitente y prefiere la voz. La combinación de ejecución en seco, bloqueos pesimistas, hash de contenido, idempotencia en el cliente y operación sin conexión evita duplicados y pérdidas sin exigir un protocolo de idempotencia formal en el servidor.
- **Latencia del asistente.** La tubería con atajos (4.9), el conjunto reducido de herramientas, la síntesis determinista de confirmaciones y la confirmación sin LLM (4.11) priorizan el tiempo de respuesta en voz; la verificación posterior (4.12) compensa el riesgo de un modelo más rápido y menos deliberativo.
- **Simplicidad frente a rigor estructural.** Se optó por capas relajadas, sin repositorios en el backend ni casos de uso en Android. Esto reduce el código para un equipo de una persona, pero concentra responsabilidades en routers y ViewModel grandes y exige disciplina en convenciones repetidas (guardia de propiedad, confirmación explícita de la transacción).
- **Contratos duplicados.** Los esquemas Pydantic, los DTO de Kotlin y los tipos de TypeScript se mantienen a mano, al igual que listas espejo como `_DRY_RUN_AWARE_TOOLS` y `MUTATING_TOOLS`. Una divergencia entre ellas no se detecta en compilación.

Las decisiones que originan estos patrones, sus limitaciones y el trabajo futuro asociado se desarrollan en [Decisiones técnicas, limitaciones y trabajo futuro](14-decisiones-y-limitaciones.md). Los términos específicos del dominio se definen en el [Glosario](15-glosario.md).
