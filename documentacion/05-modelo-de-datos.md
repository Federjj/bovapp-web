# Modelo de datos

**Proyecto:** BovApp, sistema de gestión de flota de buses con asistente de voz
**Autor:** Fabricio Obando Gamboa
**Versión del documento:** 1.0, septiembre de 2026

---

## 1. Propósito y alcance

Este documento describe el modelo de datos persistente de BovApp: las entidades relacionales definidas con SQLAlchemy, sus columnas, claves, índices y restricciones, los tipos enumerados de PostgreSQL, las relaciones entre tablas, las reglas de negocio que se calculan a partir de los datos y la historia de migraciones de Alembic.

La fuente de verdad es el código del backend:

- Modelos ORM: [Backend/src/bovapp/models/](../Backend/src/bovapp/models/) (16 archivos con tablas, más [base.py](../Backend/src/bovapp/models/base.py) y [\_\_init\_\_.py](../Backend/src/bovapp/models/__init__.py)).
- Migraciones: [Backend/alembic/versions/](../Backend/alembic/versions/) (21 revisiones).
- Cálculos derivados: [calendar.py](../Backend/src/bovapp/api/calendar.py), [dashboard.py](../Backend/src/bovapp/api/dashboard.py), [expense_queries.py](../Backend/src/bovapp/services/expense_queries.py), [payroll.py](../Backend/src/bovapp/services/payroll.py) y [tarifas.py](../Backend/src/bovapp/api/tarifas.py).

Las tecnologías de persistencia se presentan en [Stack tecnológico](02-stack-tecnologico.md); la capa de acceso a datos y los servicios, en [Documentación técnica del backend](06-backend.md); los contratos HTTP que exponen estas entidades, en [Referencia de la API](07-referencia-api.md).

## 2. Tecnología de persistencia y convenciones

### 2.1 Motor y acceso

- Motor: PostgreSQL. El entorno de desarrollo de [docker-compose.yml](../docker-compose.yml) usa la imagen `postgres:16-alpine`.
- ORM: SQLAlchemy 2.0 en modo asíncrono (`Mapped[...]`, `mapped_column`) con el controlador `asyncpg`. La URL se construye en [config.py](../Backend/src/bovapp/config.py) como `postgresql+asyncpg://...`.
- Sesiones: [db.py](../Backend/src/bovapp/db.py) define `SessionLocal` con `expire_on_commit=False` y la dependencia `get_db()`, que entrega una sesión por petición. No hay commit automático: cada endpoint confirma la transacción de forma explícita.
- Migraciones: Alembic, con `target_metadata = Base.metadata` en [alembic/env.py](../Backend/alembic/env.py). Se aplican con `alembic upgrade head` al arrancar el contenedor ([entrypoint.sh](../Backend/entrypoint.sh)); si la migración falla, el servidor no arranca.

### 2.2 Convenciones de modelado

| Convención | Detalle |
|---|---|
| Base declarativa | Todas las clases heredan de `Base(DeclarativeBase)` ([base.py](../Backend/src/bovapp/models/base.py)). No se define `naming_convention`: los nombres de restricciones provienen de las migraciones o los asigna PostgreSQL. |
| Marcas de tiempo | `TimestampMixin` agrega `created_at` y `updated_at` (`timestamptz`, `NOT NULL`, `server_default now()`); `updated_at` se actualiza con `onupdate=func.now()` del lado del ORM, no con un trigger. No usan el mixin: `messages` (solo `created_at`), `expense_buses`, `document_buses`, `dashboard_insight_cache` (usa `generated_at`), `shared_links` (solo `created_at`) y `preliminares_factura` (solo `created_at`). |
| Claves primarias | `users.id` es UUID (generado en el ORM con `uuid4`). El resto de tablas usa `integer` autoincremental. Las tablas puente `expense_buses` y `document_buses` tienen clave primaria compuesta. |
| Montos | `numeric(10,2)` (tipo `Decimal` en Python) para tarifas, gastos, partes de gastos, ingresos extra, tarifa del mes y sueldos del chofer. `invoices.monto_total` y los totales de `preliminares_factura` usan `numeric(12,2)`. La moneda implícita es el sol peruano; las facturas guardan `moneda` (por defecto `PEN`). |
| Enumeraciones | `sqlalchemy.Enum(ClasePython, name="...")` nativo de PostgreSQL. Las clases heredan de `(str, enum.Enum)`. En la base se almacena el NOMBRE del miembro (mayúsculas); la API expone el valor (minúsculas). Ver la sección 11. |
| JSON | `messages.tool_calls`, `invoices.raw_extracted` y `preliminares_factura.entrada` son `json`; `dashboard_insight_cache.snapshot_json` es `jsonb`. |
| Zona horaria | Casi todos los timestamps son `timestamptz`. Son `timestamp` sin zona: `dashboard_insight_cache.period_desde`, `period_hasta`, `generated_at` y `shared_links.created_at`, `revoked_at`, `last_viewed_at`. |
| Carga de relaciones | `Expense.bus_links` y `Document.bus_links` usan `lazy="selectin"`, necesario en contexto asíncrono para evitar cargas perezosas implícitas. |
| Origen del registro | `daily_records`, `expenses` y `extra_incomes` tienen `created_by varchar(20)` con valor por defecto `"manual"` en el ORM. Otros valores que asigna el código: `"chat"` (herramientas de Sia en [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py)) y `"factura"` (registro desde un comprobante en [invoices.py](../Backend/src/bovapp/services/invoices.py)). No existe enum ni restricción `CHECK` para este campo. |
| Restricciones `CHECK` | No se encontró ninguna en modelos ni migraciones. Las validaciones de rango (montos mayores que cero, sueldos mayores o iguales a cero) se realizan en los esquemas Pydantic de la API. |

### 2.3 Aislamiento por usuario

El modelo es multiusuario a nivel de columna: las tablas principales de negocio tienen `user_id uuid NOT NULL` con clave foránea a `users.id` `ON DELETE CASCADE` e índice. Cada endpoint filtra por el usuario autenticado y responde 404 ante un recurso ajeno.

Excepciones sin `user_id` propio, que heredan el aislamiento de la fila padre:

- `messages`, a través de `conversation_id`.
- `expense_buses`, a través de `expense_id`.
- `document_buses`, a través de `document_id`.

En siete tablas (`buses`, `tarifas`, `daily_records`, `expenses`, `extra_incomes`, `monthly_notes`, `conversations`) la columna `user_id` tiene en la base un `server_default` igual al UUID del usuario por defecto `00000000-0000-4000-8000-000000000001`, introducido por la migración `7f4b9c2d5e80` como mecanismo de transición. Ese valor por defecto no se declara en los modelos ORM y no se eliminó en migraciones posteriores.

## 3. Inventario de entidades

El esquema contiene 22 tablas propias de la aplicación, más la tabla `alembic_version` que mantiene Alembic. Las tres tablas de facturación se agregaron en octubre de 2026 con el generador de preliminares de factura ([Preliminares de factura](16-preliminares-de-factura.md)).

| Tabla | Clase ORM | Archivo | Dominio | Migración de creación |
|---|---|---|---|---|
| `users` | `User` | [user.py](../Backend/src/bovapp/models/user.py) | Usuarios | `7f4b9c2d5e80` |
| `business_profiles` | `BusinessProfile` | [business_profile.py](../Backend/src/bovapp/models/business_profile.py) | Usuarios | `7f4b9c2d5e80` |
| `buses` | `Bus` | [bus.py](../Backend/src/bovapp/models/bus.py) | Flota | `885ae501be66` |
| `tarifas` | `Tarifa` | [tarifa.py](../Backend/src/bovapp/models/tarifa.py) | Flota | `885ae501be66` |
| `daily_records` | `DailyRecord` | [daily_record.py](../Backend/src/bovapp/models/daily_record.py) | Operación diaria | `885ae501be66` |
| `monthly_rates` | `MonthlyRate` | [monthly_rate.py](../Backend/src/bovapp/models/monthly_rate.py) | Operación diaria | `d4a6f8b1c209` |
| `monthly_notes` | `MonthlyNote` | [monthly_note.py](../Backend/src/bovapp/models/monthly_note.py) | Operación diaria | `cf59b7476cd9` |
| `expenses` | `Expense` | [expense.py](../Backend/src/bovapp/models/expense.py) | Movimientos | `885ae501be66` |
| `expense_buses` | `ExpenseBus` | [expense.py](../Backend/src/bovapp/models/expense.py) | Movimientos | `e1a2b3c4d5f6` |
| `extra_incomes` | `ExtraIncome` | [extra_income.py](../Backend/src/bovapp/models/extra_income.py) | Movimientos | `c174ff84ca24` |
| `invoices` | `Invoice` | [invoice.py](../Backend/src/bovapp/models/invoice.py) | Comprobantes | `b8d3c5a91f24` |
| `folders` | `Folder` | [document.py](../Backend/src/bovapp/models/document.py) | Documentos | `f9a8b7c6d5e4` |
| `documents` | `Document` | [document.py](../Backend/src/bovapp/models/document.py) | Documentos | `f9a8b7c6d5e4` |
| `document_buses` | `DocumentBus` | [document.py](../Backend/src/bovapp/models/document.py) | Documentos | `f9a8b7c6d5e4` |
| `notifications` | `Notification` | [notification.py](../Backend/src/bovapp/models/notification.py) | Avisos | `a1c2e4f6b8d0` |
| `conversations` | `Conversation` | [conversation.py](../Backend/src/bovapp/models/conversation.py) | Asistente Sia | `0cb4eecccda3` |
| `messages` | `Message` | [conversation.py](../Backend/src/bovapp/models/conversation.py) | Asistente Sia | `0cb4eecccda3` |
| `dashboard_insight_cache` | `DashboardInsightCache` | [dashboard_insight_cache.py](../Backend/src/bovapp/models/dashboard_insight_cache.py) | Soporte | `b2c4d6e8f1a3` |
| `shared_links` | `SharedLink` | [shared_link.py](../Backend/src/bovapp/models/shared_link.py) | Soporte | `a7f1c3e9d520` |
| `facturacion_emisor` | `FacturacionEmisor` | [preliminar.py](../Backend/src/bovapp/models/preliminar.py) | Facturación | `b6d4f2a8c913` |
| `facturacion_clientes` | `ClienteFacturacion` | [preliminar.py](../Backend/src/bovapp/models/preliminar.py) | Facturación | `b6d4f2a8c913` |
| `preliminares_factura` | `PreliminarFactura` | [preliminar.py](../Backend/src/bovapp/models/preliminar.py) | Facturación | `b6d4f2a8c913` |

## 4. Diagrama entidad-relación

El diagrama incluye las 22 tablas y todas las claves foráneas. Por legibilidad, cada entidad muestra sus claves y los atributos que definen su semántica; el detalle completo de columnas está en la sección 5.

```mermaid
erDiagram
    users ||--o| business_profiles : "perfil de negocio"
    users ||--o{ buses : "posee"
    users ||--o{ tarifas : "posee"
    users ||--o{ daily_records : "posee"
    users ||--o{ monthly_rates : "posee"
    users ||--o{ monthly_notes : "posee"
    users ||--o{ expenses : "posee"
    users ||--o{ extra_incomes : "posee"
    users ||--o{ invoices : "posee"
    users ||--o{ folders : "posee"
    users ||--o{ documents : "posee"
    users ||--o{ notifications : "recibe"
    users ||--o{ conversations : "posee"
    users ||--o{ dashboard_insight_cache : "posee"
    users ||--o{ shared_links : "crea"
    users ||--o| facturacion_emisor : "datos de facturación"
    users ||--o{ facturacion_clientes : "factura a"
    users ||--o{ preliminares_factura : "emite"
    buses ||--o{ tarifas : "tiene"
    buses ||--o{ daily_records : "registra"
    buses ||--o{ monthly_rates : "fija"
    buses ||--o{ monthly_notes : "anota"
    buses |o--o{ expenses : "gasto de un bus"
    buses ||--o{ expense_buses : "recibe parte"
    buses ||--o{ extra_incomes : "genera"
    buses |o--o{ invoices : "asociada a"
    buses |o--o{ documents : "documento de un bus"
    buses ||--o{ document_buses : "comparte"
    tarifas |o--o{ daily_records : "tarifa aplicada"
    expenses ||--o{ expense_buses : "se reparte en"
    expenses |o--o{ invoices : "respaldado por"
    extra_incomes |o--o{ invoices : "respaldado por"
    folders |o--o{ folders : "contiene"
    folders |o--o{ documents : "agrupa"
    documents ||--o{ document_buses : "aplica a"
    documents |o--o{ notifications : "origina"
    conversations ||--o{ messages : "contiene"
    facturacion_clientes |o--o{ preliminares_factura : "cliente de"

    users {
        uuid id PK
        string email UK
        string display_name
        string password_hash
        bool is_superadmin
        bool is_default
    }
    business_profiles {
        int id PK
        uuid user_id FK "UNIQUE"
        string razon_social
        string ruc
        string regimen_tributario
        string logo_path
        string letterhead_path
    }
    buses {
        int id PK
        uuid user_id FK
        string placa UK
        string alias UK
        string color
        numeric sueldo_diario
        numeric monto_por_viaje
    }
    tarifas {
        int id PK
        uuid user_id FK
        int bus_id FK
        numeric valor
        date fecha_inicio
        date fecha_fin "NULL indica sin fin"
    }
    daily_records {
        int id PK
        uuid user_id FK
        int bus_id FK "UNIQUE con fecha"
        date fecha
        bool trabajado
        int tarifa_aplicada_id FK
        string created_by
    }
    monthly_rates {
        int id PK
        uuid user_id FK
        int bus_id FK "UNIQUE con year y month"
        int year
        int month
        numeric valor
    }
    monthly_notes {
        int id PK
        uuid user_id FK
        int bus_id FK "UNIQUE con year y month"
        int year
        int month
        text contenido
    }
    expenses {
        int id PK
        uuid user_id FK
        int bus_id FK "solo scope un_bus"
        date fecha
        numeric monto "monto total"
        expense_category categoria
        expense_scope scope
        string created_by
    }
    expense_buses {
        int expense_id PK "FK a expenses"
        int bus_id PK "FK a buses"
        numeric monto_parte
    }
    extra_incomes {
        int id PK
        uuid user_id FK
        int bus_id FK
        date fecha
        numeric monto
        string created_by
    }
    invoices {
        int id PK
        uuid user_id FK
        invoice_file_kind file_kind
        string file_sha256
        invoice_kind kind
        string emisor_ruc
        string serie
        string numero
        numeric monto_total
        int bus_id FK
        int expense_id FK
        int extra_income_id FK
        bool guardada
    }
    folders {
        int id PK
        uuid user_id FK
        string name
        int parent_folder_id FK
    }
    documents {
        int id PK
        uuid user_id FK
        int folder_id FK
        string name
        date fecha_vencimiento
        string file_sha256
        document_scope scope
        int bus_id FK
    }
    document_buses {
        int document_id PK "FK a documents"
        int bus_id PK "FK a buses"
    }
    notifications {
        int id PK
        uuid user_id FK
        notification_kind kind
        notification_severity severity
        int related_document_id FK
        timestamptz seen_at
        timestamptz dismissed_at
    }
    conversations {
        int id PK
        uuid user_id FK
        string title
        timestamptz last_message_at
    }
    messages {
        int id PK
        int conversation_id FK
        message_role role
        text content
        json tool_calls
        string tool_call_id
    }
    dashboard_insight_cache {
        int id PK
        uuid user_id FK
        string insight_kind
        string params_hash
        jsonb snapshot_json
        timestamp generated_at
    }
    shared_links {
        int id PK
        string token UK
        uuid user_id FK
        string resource_type
        string resource_id
        timestamp revoked_at
    }
    facturacion_emisor {
        int id PK
        uuid user_id FK "UNIQUE"
        string departamento
        string cuenta_detracciones
    }
    facturacion_clientes {
        int id PK
        uuid user_id FK
        string ruc "UNIQUE con user_id"
        string razon_social
        int dias_credito "NULL indica mes siguiente"
        int dias_credito_internos
        string detraccion
    }
    preliminares_factura {
        int id PK
        uuid user_id FK
        int numero "UNIQUE con user_id"
        int cliente_id FK
        date fecha_emision
        numeric importe_total
        json entrada
        string origen
    }
```

## 5. Detalle de entidades

En las tablas siguientes, "Nulo" indica si la columna admite `NULL`; "Por defecto" distingue entre el valor por defecto del ORM (aplicado por SQLAlchemy al insertar) y el de la base (`server_default`). Los tipos se expresan en términos de PostgreSQL.

### 5.1 Usuarios y perfil del negocio

#### `users`

Usuario autenticable del sistema. El docstring del módulo describe una etapa inicial con un único usuario marcado `is_default`; el código actual ya admite varios usuarios, con autenticación y alta de cuentas nuevas por un superadministrador (`POST /api/auth/register`).

| Columna | Tipo | Nulo | Por defecto | Restricciones y notas |
|---|---|---|---|---|
| `id` | `uuid` | No | ORM: `uuid4` | PK |
| `email` | `varchar(255)` | Sí | | UNIQUE (`uq_users_email`) |
| `display_name` | `varchar(120)` | No | | Nombre visible |
| `password_hash` | `varchar(255)` | Sí | | Hash bcrypt; nulo solo en filas anteriores a la autenticación |
| `is_superadmin` | `boolean` | No | ORM y BD: `false` | Solo un superadministrador puede registrar usuarios |
| `is_default` | `boolean` | No | ORM y BD: `false` | Marca heredada del usuario original de la etapa de un solo usuario |
| `last_login_at` | `timestamptz` | Sí | | Último inicio de sesión |
| `created_at`, `updated_at` | `timestamptz` | No | BD: `now()` | `TimestampMixin` |

Relación ORM: `business_profile` (uno a uno, `uselist=False`, `cascade="all, delete-orphan"`).

La migración `7f4b9c2d5e80` inserta un usuario por defecto con UUID fijo `00000000-0000-4000-8000-000000000001`. Ese mismo valor está definido como `DEFAULT_USER_ID` en [services/auth.py](../Backend/src/bovapp/services/auth.py) y se usa como respaldo en [pipeline.py](../Backend/src/bovapp/services/pipeline.py) y [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py).

#### `business_profiles`

Datos comerciales y legales del negocio, en relación uno a uno con `users`. Todos los campos de negocio son opcionales porque se completan de forma progresiva; el asistente los usa para generar documentos y presentaciones, y el RUC permite clasificar comprobantes como gasto o ingreso.

| Columna | Tipo | Nulo | Restricciones y notas |
|---|---|---|---|
| `id` | `integer` | No | PK |
| `user_id` | `uuid` | No | FK `users.id` `ON DELETE CASCADE` (`fk_business_profiles_user_id`); UNIQUE (`uq_business_profiles_user_id`) |
| `razon_social` | `varchar(255)` | Sí | |
| `ruc` | `varchar(11)` | Sí | Índice `ix_business_profiles_ruc` |
| `giro_negocio` | `varchar(255)` | Sí | |
| `regimen_tributario` | `varchar(40)` | Sí | Valores esperados en `REGIMENES_TRIBUTARIOS = ["NRUS", "RER", "MYPE", "General", "Otro"]`; se validan en la API, sin restricción en la base |
| `direccion` | `text` | Sí | |
| `ciudad`, `provincia` | `varchar(120)` | Sí | |
| `telefono` | `varchar(40)` | Sí | |
| `email` | `varchar(255)` | Sí | |
| `rep_primer_nombre`, `rep_segundo_nombre`, `rep_tercer_nombre`, `rep_apellido_paterno`, `rep_apellido_materno` | `varchar(80)` | Sí | Representante legal, en campos separados |
| `rep_dni` | `varchar(8)` | Sí | La API exige 8 dígitos |
| `rep_cargo` | `varchar(120)` | Sí | |
| `cuenta_bancaria` | `varchar(120)` | Sí | Banco y número de cuenta en un solo texto. Era `varchar(40)` hasta la migración `e8c2f4a6b971`: una cuenta de 54 caracteres con el nombre completo del banco hacía responder 500 a `PUT /api/business/profile` |
| `cci` | `varchar(20)` | Sí | Solo los 20 dígitos del Código de Cuenta Interbancario: la API acepta espacios y guiones y los quita |
| `logo_path`, `letterhead_path` | `varchar(255)` | Sí | Rutas relativas de los archivos en el almacenamiento de objetos |
| `letterhead_mime` | `varchar(80)` | Sí | Tipo de la hoja membretada (PDF o DOCX) |
| `created_at`, `updated_at` | `timestamptz` | No | `TimestampMixin` |

El modelo expone la propiedad calculada `nombre_completo_representante`, que concatena los nombres y apellidos no vacíos.

**Largos y validación.** `PUT /api/business/profile` ([api/business.py](../Backend/src/bovapp/api/business.py)) toma el largo máximo de cada texto de la propia columna del modelo y, en los datos que también se imprimen como emisor de las preliminares de factura (`razon_social`, `direccion`, `ciudad` y `provincia`), no admite más de lo que entra en el PDF: 200, 250, 80 y 80 caracteres (`largo_maximo()`; `direccion`, que es `text`, solo tiene ese tope). Así un dato más largo responde 422 con un mensaje claro en vez de llegar a la base, y lo que se guarda en "Mi empresa" siempre sirve para generar una preliminar. `PUT /api/preliminares/emisor`, que también escribe la razón social, el RUC, la dirección, la provincia y el distrito (`ciudad`), usa los mismos topes. Ninguno de los dos admite el carácter nulo (U+0000) ni otros caracteres de control, que PostgreSQL no guarda en un texto. Como defensa general, [main.py](../Backend/src/bovapp/main.py) responde 422 a cualquier error de PostgreSQL por texto demasiado largo (SQLSTATE `22001`) o por un carácter que no puede guardar (SQLSTATE `22021`) que se escape de esas validaciones. Las reglas de cada campo están en [Referencia de la API](07-referencia-api.md).

### 5.2 Flota y operación diaria

#### `buses`

| Columna | Tipo | Nulo | Por defecto | Restricciones y notas |
|---|---|---|---|---|
| `id` | `integer` | No | | PK |
| `user_id` | `uuid` | No | BD: UUID del usuario por defecto | FK `users.id` CASCADE; índice `ix_buses_user_id` |
| `placa` | `varchar(20)` | No | | UNIQUE global (no por usuario) |
| `alias` | `varchar(20)` | No | | UNIQUE global (no por usuario) |
| `modelo` | `varchar(100)` | Sí | | |
| `color` | `varchar(7)` | Sí | | Color hexadecimal `#RRGGBB`; se asigna automáticamente al crear el bus si no se indica |
| `sueldo_diario` | `numeric(10,2)` | Sí | | Sueldo diario del chofer; si es nulo, la liquidación usa 90 |
| `monto_por_viaje` | `numeric(10,2)` | Sí | | Pago al chofer por viaje interno; si es nulo, la liquidación usa 15 |
| `created_at`, `updated_at` | `timestamptz` | No | BD: `now()` | |

Las restricciones UNIQUE de `placa` y `alias` se declararon sin nombre en la migración inicial, por lo que su nombre lo asigna PostgreSQL.

Relaciones ORM: `tarifas` y `records` con `cascade="all, delete-orphan"`; `expenses` sin cascada (la clave foránea de `expenses.bus_id` es `SET NULL`). El comentario del modelo aclara que el sueldo del chofer no tiene historial de vigencia: modificarlo recalcula también semanas anteriores.

#### `tarifas`

Precio por día trabajado de un bus, vigente en un rango de fechas.

| Columna | Tipo | Nulo | Restricciones y notas |
|---|---|---|---|
| `id` | `integer` | No | PK |
| `user_id` | `uuid` | No | FK `users.id` CASCADE; índice; BD: `server_default` con el UUID del usuario por defecto |
| `bus_id` | `integer` | No | FK `buses.id` CASCADE; índice `ix_tarifas_bus_id` |
| `valor` | `numeric(10,2)` | No | Monto por día trabajado |
| `fecha_inicio` | `date` | No | Inicio de vigencia |
| `fecha_fin` | `date` | Sí | Fin de vigencia; `NULL` significa vigencia indefinida |
| `created_at`, `updated_at` | `timestamptz` | No | |

No existe restricción de no solapamiento en la base. La partición de rangos se resuelve en la aplicación (sección 9.2). Por convención, una tarifa con `fecha_inicio == fecha_fin` es un ajuste de un solo día.

#### `daily_records`

Registro de un bus en un día: trabajado o no trabajado. La ausencia de fila significa "sin registro".

| Columna | Tipo | Nulo | Por defecto | Restricciones y notas |
|---|---|---|---|---|
| `id` | `integer` | No | | PK |
| `user_id` | `uuid` | No | BD: UUID del usuario por defecto | FK `users.id` CASCADE; índice |
| `bus_id` | `integer` | No | | FK `buses.id` CASCADE; índice `ix_daily_records_bus_id` |
| `fecha` | `date` | No | | Índice `ix_daily_records_fecha` |
| `trabajado` | `boolean` | No | ORM: `False` | |
| `tarifa_aplicada_id` | `integer` | Sí | | FK `tarifas.id` `ON DELETE SET NULL`; tarifa con la que se valoriza el día |
| `notas` | `text` | Sí | | |
| `created_by` | `varchar(20)` | No | ORM: `"manual"` | Origen del registro |
| `created_at`, `updated_at` | `timestamptz` | No | BD: `now()` | |

Restricción: `UNIQUE (bus_id, fecha)` con nombre `uq_daily_record_bus_fecha`, que garantiza un único registro por bus y día.

El registro no copia el valor numérico de la tarifa: guarda una referencia a la fila de `tarifas`. El importe del día se obtiene por unión con esa tabla. El mecanismo que "congela" la tarifa histórica se describe en la sección 9.1.

#### `monthly_rates`

"Tarifa oficial del mes" que el usuario fija por bus, año y mes. La usan el informe Excel (celda N7), el calendario (indicador de tarifa del mes) y el asistente Sia como respuesta a "cuál es la tarifa".

| Columna | Tipo | Nulo | Restricciones y notas |
|---|---|---|---|
| `id` | `integer` | No | PK |
| `user_id` | `uuid` | No | FK `users.id` CASCADE; índice `ix_monthly_rates_user_id` |
| `bus_id` | `integer` | No | FK `buses.id` CASCADE; índice `ix_monthly_rates_bus_id` |
| `year` | `integer` | No | |
| `month` | `integer` | No | |
| `valor` | `numeric(10,2)` | No | |
| `created_at`, `updated_at` | `timestamptz` | No | |

Restricción: `UNIQUE (bus_id, year, month)` con nombre `uq_monthly_rate_bus_year_month`. El docstring del modelo afirma que los cambios de tarifa por rango no modifican esta tabla; sin embargo, `POST /api/tarifas/change` sí la actualiza para los meses cubiertos por completo (sección 9.3). Prevalece el comportamiento del código.

#### `monthly_notes`

Nota libre por bus, año y mes.

| Columna | Tipo | Nulo | Por defecto | Restricciones y notas |
|---|---|---|---|---|
| `id` | `integer` | No | | PK |
| `user_id` | `uuid` | No | BD: UUID del usuario por defecto | FK `users.id` CASCADE; índice |
| `bus_id` | `integer` | No | | FK `buses.id` CASCADE; índice `ix_monthly_notes_bus_id` |
| `year`, `month` | `integer` | No | | |
| `contenido` | `text` | No | ORM: `""` | |
| `created_at`, `updated_at` | `timestamptz` | No | | |

Restricción: `UNIQUE (bus_id, year, month)` con nombre `uq_monthly_note_bus_year_month`.

### 5.3 Movimientos económicos

#### `expenses`

Gasto del negocio. Según su alcance (`scope`), se atribuye a un bus, se reparte entre varios buses o queda como gasto general.

| Columna | Tipo | Nulo | Por defecto | Restricciones y notas |
|---|---|---|---|---|
| `id` | `integer` | No | | PK |
| `user_id` | `uuid` | No | BD: UUID del usuario por defecto | FK `users.id` CASCADE; índice |
| `bus_id` | `integer` | Sí | | FK `buses.id` `ON DELETE SET NULL`; índice `ix_expenses_bus_id`; solo se usa con alcance `un_bus` |
| `fecha` | `date` | No | | Índice `ix_expenses_fecha` |
| `descripcion` | `text` | No | | |
| `monto` | `numeric(10,2)` | No | | Monto TOTAL del gasto; en un gasto compartido, la suma de las partes debe ser igual a este valor |
| `categoria` | `expense_category` | No | ORM: `OTRO` | Ver sección 6 |
| `scope` | `expense_scope` | No | ORM: `UN_BUS`; BD: `'UN_BUS'` | Ver sección 6 |
| `created_by` | `varchar(20)` | No | ORM: `"manual"` | |
| `created_at`, `updated_at` | `timestamptz` | No | | |

Relaciones ORM: `bus` y `bus_links` (lista de `ExpenseBus`, `cascade="all, delete-orphan"`, `lazy="selectin"`). La constante `SHARED_SCOPES = (VARIOS_BUSES, TODOS_LOS_BUSES)` identifica los alcances que reparten el monto.

Coherencia entre alcance y columnas (aplicada por la aplicación, no por la base):

| Alcance | `bus_id` | Filas en `expense_buses` | Cómputo |
|---|---|---|---|
| `un_bus` | El bus | Ninguna | Monto entero a ese bus |
| `varios_buses` | `NULL` | Una por bus, con `monto_parte` | Cada bus suma su parte |
| `todos_los_buses` | `NULL` | Una por cada bus del usuario al momento de registrar (foto fija) | Cada bus suma su parte |
| `extracurricular` | `NULL` | Ninguna | Solo en el total del negocio ("gastos generales") |

#### `expense_buses`

Tabla puente que materializa el reparto de un gasto compartido entre buses.

| Columna | Tipo | Nulo | Restricciones y notas |
|---|---|---|---|
| `expense_id` | `integer` | No | PK compuesta; FK `expenses.id` CASCADE |
| `bus_id` | `integer` | No | PK compuesta; FK `buses.id` CASCADE; índice `ix_expense_buses_bus_id` (declarado solo en la migración) |
| `monto_parte` | `numeric(10,2)` | No | Parte del gasto atribuida al bus |

#### `extra_incomes`

Ingresos adicionales a la tarifa del día (viajes internos, fletes). Cada viaje interno se registra como un ingreso extra y así lo cuenta la liquidación del chofer.

| Columna | Tipo | Nulo | Por defecto | Restricciones y notas |
|---|---|---|---|---|
| `id` | `integer` | No | | PK |
| `user_id` | `uuid` | No | BD: UUID del usuario por defecto | FK `users.id` CASCADE; índice |
| `bus_id` | `integer` | No | | FK `buses.id` CASCADE; índice `ix_extra_incomes_bus_id`; todo ingreso extra pertenece a un bus |
| `fecha` | `date` | No | | Índice `ix_extra_incomes_fecha` |
| `descripcion` | `text` | No | | |
| `monto` | `numeric(10,2)` | No | | |
| `created_by` | `varchar(20)` | No | ORM: `"manual"` | |
| `created_at`, `updated_at` | `timestamptz` | No | | |

### 5.4 Comprobantes

#### `invoices`

Comprobantes de pago (facturas, boletas y similares) subidos como imagen, PDF o XML y procesados según el tipo de archivo: OCR con un modelo de visión, extracción de texto del PDF o analizador XML (sección 6.3). La filosofía del modelo es que el comprobante es independiente del movimiento: puede archivarse sin registrarse, o vincularse a un gasto o ingreso mediante claves foráneas opcionales.

| Columna | Tipo | Nulo | Por defecto | Restricciones y notas |
|---|---|---|---|---|
| `id` | `integer` | No | | PK |
| `user_id` | `uuid` | No | | FK `users.id` CASCADE; índice `ix_invoices_user_id` |
| `file_path` | `varchar(255)` | No | | Ruta relativa `{user_id}/{invoice_id}.{ext}` |
| `file_mime` | `varchar(80)` | No | | |
| `file_kind` | `invoice_file_kind` | No | | Tipo de archivo |
| `file_size_bytes` | `integer` | No | | |
| `original_filename` | `varchar(255)` | No | | |
| `file_sha256` | `varchar(64)` | Sí | | Índice `ix_invoices_file_sha256`; detección de duplicados exactos |
| `kind` | `invoice_kind` | No | ORM: `INDETERMINADO`; BD: `'INDETERMINADO'` | Gasto, ingreso o indeterminado |
| `emisor_razon_social` | `varchar(255)` | Sí | | |
| `emisor_ruc` | `varchar(11)` | Sí | | Índice `ix_invoices_emisor_ruc` |
| `serie` | `varchar(10)` | Sí | | Por ejemplo, `F001` |
| `numero` | `varchar(20)` | Sí | | |
| `fecha_factura` | `date` | Sí | | Fecha impresa; índice `ix_invoices_fecha_factura` |
| `fecha_subida` | `timestamptz` | No | BD: `now()` | Índice `ix_invoices_fecha_subida` |
| `monto_total` | `numeric(12,2)` | Sí | | |
| `moneda` | `varchar(3)` | No | ORM y BD: `PEN` | |
| `descripcion` | `text` | Sí | | |
| `raw_extracted` | `json` | Sí | | Resultado completo del OCR o del analizador XML |
| `confidence_score` | `float` | Sí | | Confianza de la extracción entre 0 y 1. El comentario del modelo indica que sería nula para XML, pero el analizador XML devuelve `1.0` y ese valor se guarda |
| `bus_id` | `integer` | Sí | | FK `buses.id` SET NULL; índice `ix_invoices_bus_id` |
| `expense_id` | `integer` | Sí | | FK `expenses.id` SET NULL; índice `ix_invoices_expense_id` |
| `extra_income_id` | `integer` | Sí | | FK `extra_incomes.id` SET NULL; índice `ix_invoices_extra_income_id` |
| `notes` | `text` | Sí | | |
| `guardada` | `boolean` | No | ORM: `False`; BD: `false` | Índice `ix_invoices_guardada`. `false`: borrador (no aparece en el listado); `true`: archivada |
| `created_at`, `updated_at` | `timestamptz` | No | | |

Relaciones ORM unidireccionales: `bus`, `expense` y `extra_income`. `Expense` y `ExtraIncome` no declaran la relación inversa.

Uso especial de `raw_extracted`: cuando un archivo se mueve de la biblioteca de Documentos a Facturas, se guarda la clave `_from_document` con `name`, `fecha_vencimiento`, `folder_id`, `scope` y `bus_ids` del documento original, para restaurarlos si el archivo vuelve a Documentos (función `_document_restore_meta` en [api/invoices.py](../Backend/src/bovapp/api/invoices.py)). No se añadieron columnas para este fin.

Ciclo de vida: los borradores (`guardada = false`) con antigüedad mayor a `invoice_draft_ttl_hours` (6 horas por defecto) se eliminan periódicamente junto con su archivo (`cleanup_orphan_invoice_drafts` en [services/invoices.py](../Backend/src/bovapp/services/invoices.py)).

### 5.5 Biblioteca de documentos

#### `folders`

Árbol de carpetas mediante autorreferencia.

| Columna | Tipo | Nulo | Restricciones y notas |
|---|---|---|---|
| `id` | `integer` | No | PK |
| `user_id` | `uuid` | No | FK `users.id` CASCADE; índice (declarado con `index=True` en la migración) |
| `name` | `varchar(120)` | No | |
| `parent_folder_id` | `integer` | Sí | FK `folders.id` `ON DELETE CASCADE`; índice `ix_folders_parent_folder_id`; `NULL` indica carpeta raíz |
| `created_at`, `updated_at` | `timestamptz` | No | |

Restricción: `UNIQUE (user_id, parent_folder_id, name)` con nombre `uq_folder_user_parent_name`. En PostgreSQL los valores `NULL` se consideran distintos en una restricción UNIQUE ordinaria, por lo que la base no impide dos carpetas raíz con el mismo nombre. La aplicación cubre ese caso: [api/library.py](../Backend/src/bovapp/api/library.py) busca colisiones con `parent_folder_id IS NULL` y renombra al estilo "X (1)", "X (2)".

Relaciones ORM: `parent` (`remote_side="Folder.id"`) y `children` (`cascade="all, delete-orphan"`). Al borrar una carpeta se borran sus subcarpetas; los documentos contenidos quedarían con `folder_id = NULL`, por lo que el endpoint de borrado en cascada elimina antes los documentos de forma explícita.

#### `documents`

Archivo genérico (PDF, DOCX, XLSX, imagen u otro) con nombre, vencimiento opcional y asociación opcional a buses.

| Columna | Tipo | Nulo | Por defecto | Restricciones y notas |
|---|---|---|---|---|
| `id` | `integer` | No | | PK |
| `user_id` | `uuid` | No | | FK `users.id` CASCADE; índice (declarado con `index=True` en la migración) |
| `folder_id` | `integer` | Sí | | FK `folders.id` SET NULL; índice `ix_documents_folder_id`; `NULL` indica raíz |
| `name` | `varchar(200)` | No | | Nombre visible; índice `ix_documents_name` |
| `description` | `text` | Sí | | |
| `fecha_vencimiento` | `date` | Sí | | Índice `ix_documents_fecha_vencimiento`; base de los avisos de vencimiento |
| `file_path` | `varchar(255)` | No | | Ruta relativa `{user_id}/{document_id}.{ext}` |
| `file_mime` | `varchar(80)` | No | | |
| `file_extension` | `varchar(10)` | No | | Extensión normalizada; índice `ix_documents_file_extension` |
| `file_size_bytes` | `integer` | No | | |
| `original_filename` | `varchar(255)` | No | | |
| `file_sha256` | `varchar(64)` | Sí | | Índice `ix_documents_file_sha256`; localización de archivos movidos y detección de duplicados |
| `extracted_text` | `text` | Sí | | Texto extraído al subir (PDF, DOCX, PPTX, XLSX, XML); nulo en imágenes |
| `fecha_subida` | `timestamptz` | No | BD: `now()` | Índice `ix_documents_fecha_subida` |
| `scope` | `document_scope` | No | ORM: `GENERAL`; BD: `'GENERAL'` | Índice `ix_documents_scope` |
| `bus_id` | `integer` | Sí | | FK `buses.id` SET NULL; índice `ix_documents_bus_id`; solo con alcance `un_bus` |
| `created_at`, `updated_at` | `timestamptz` | No | | |

Relaciones ORM: `bus`, `folder` y `bus_links` (lista de `DocumentBus`, `cascade="all, delete-orphan"`, `lazy="selectin"`). La constante `DOCUMENT_BUS_SCOPES = (UN_BUS, VARIOS_BUSES, TODOS_LOS_BUSES)` agrupa los alcances que involucran buses.

#### `document_buses`

Relación de muchos a muchos entre documentos y buses, sin monto (un documento aplica a un conjunto de buses, no se reparte).

| Columna | Tipo | Nulo | Restricciones y notas |
|---|---|---|---|
| `document_id` | `integer` | No | PK compuesta; FK `documents.id` CASCADE |
| `bus_id` | `integer` | No | PK compuesta; FK `buses.id` CASCADE; índice `ix_document_buses_bus_id` (declarado solo en la migración) |

### 5.6 Avisos

#### `notifications`

Avisos al usuario. Actualmente solo se generan por vencimiento de documentos, mediante un proceso periódico de reconciliación ([notifications_scheduler.py](../Backend/src/bovapp/services/notifications_scheduler.py)).

| Columna | Tipo | Nulo | Por defecto | Restricciones y notas |
|---|---|---|---|---|
| `id` | `integer` | No | | PK |
| `user_id` | `uuid` | No | | FK `users.id` CASCADE; índice (declarado con `index=True` en la migración) |
| `kind` | `notification_kind` | No | | Índice `ix_notifications_kind` |
| `severity` | `notification_severity` | No | ORM: `INFO`; BD: `'INFO'` | |
| `title` | `varchar(200)` | No | | |
| `body` | `text` | Sí | | |
| `related_document_id` | `integer` | Sí | | FK `documents.id` `ON DELETE CASCADE`; índice `ix_notifications_related_document_id` |
| `seen_at` | `timestamptz` | Sí | | Marca de lectura |
| `dismissed_at` | `timestamptz` | Sí | | Marca de descarte; índice `ix_notifications_dismissed_at` |
| `triggered_at` | `timestamptz` | No | BD: `now()` | Última creación o actualización por el proceso de reconciliación |
| `created_at`, `updated_at` | `timestamptz` | No | | |

Índice único parcial, declarado solo en la migración `a1c2e4f6b8d0` mediante `op.create_index(..., unique=True, postgresql_where=...)`; su DDL equivalente es:

```sql
CREATE UNIQUE INDEX uq_notifications_user_kind_doc_alive
    ON notifications (user_id, kind, related_document_id)
    WHERE dismissed_at IS NULL;
```

Garantiza como máximo un aviso vivo por usuario, tipo y documento, lo que hace idempotente la reconciliación. Al descartar un aviso, el espacio queda libre para que pueda recrearse si el documento se edita después o cambia de tipo (de "por vencer" a "vencido").

### 5.7 Asistente Sia

#### `conversations`

| Columna | Tipo | Nulo | Restricciones y notas |
|---|---|---|---|
| `id` | `integer` | No | PK |
| `user_id` | `uuid` | No | FK `users.id` CASCADE; índice; BD: `server_default` con el UUID del usuario por defecto |
| `title` | `varchar(200)` | Sí | |
| `last_message_at` | `timestamptz` | Sí | |
| `created_at`, `updated_at` | `timestamptz` | No | |

Relación ORM: `messages` (`cascade="all, delete-orphan"`, ordenados por `Message.id`).

#### `messages`

Mensajes en el formato de llamadas a herramientas (tool calling) de OpenAI y DeepSeek. El funcionamiento del asistente se describe en [Asistente Sia](08-asistente-sia.md).

| Columna | Tipo | Nulo | Restricciones y notas |
|---|---|---|---|
| `id` | `integer` | No | PK |
| `conversation_id` | `integer` | No | FK `conversations.id` CASCADE; índice `ix_messages_conversation_id` |
| `role` | `message_role` | No | `user`, `assistant`, `tool` o `system` |
| `content` | `text` | Sí | Nulo cuando el asistente solo invoca herramientas |
| `tool_calls` | `json` | Sí | Lista de llamadas a herramientas del asistente |
| `tool_call_id` | `varchar(100)` | Sí | Identificador de la llamada a la que responde un mensaje `tool` |
| `name` | `varchar(100)` | Sí | Nombre de la herramienta (mensajes `tool`) |
| `model` | `varchar(80)` | Sí | Modelo de lenguaje utilizado |
| `tokens_prompt`, `tokens_completion` | `integer` | Sí | Consumo de tokens |
| `created_at` | `timestamptz` | No | BD: `now()` |

### 5.8 Tablas de soporte

#### `dashboard_insight_cache`

Caché persistente de los análisis generados por el modelo de lenguaje en el panel de resumen. No tiene expiración automática: se regenera cuando el usuario solicita actualizar (`force=true`).

| Columna | Tipo | Nulo | Restricciones y notas |
|---|---|---|---|
| `id` | `integer` | No | PK |
| `user_id` | `uuid` | No | FK `users.id` CASCADE; índice `ix_dashboard_insight_cache_user_id` |
| `insight_kind` | `varchar(32)` | No | Valores usados por el código: `monthly_analysis`, `forecast`, `recommendations` |
| `params_hash` | `varchar(64)` | No | SHA-256 hexadecimal del JSON canónico de los parámetros (`sort_keys=True`, separadores compactos) |
| `markdown` | `text` | No | Resultado del modelo |
| `snapshot_json` | `jsonb` | No | Datos enviados al modelo |
| `period_desde`, `period_hasta` | `timestamp` | Sí | Periodo informativo |
| `generated_at` | `timestamp` | No | BD: `now()` |

Restricciones: `UNIQUE (user_id, insight_kind, params_hash)` con nombre `uq_dashboard_insight_cache_key`, e índice `ix_dashboard_insight_cache_lookup` sobre las mismas columnas (redundante con el índice que PostgreSQL crea para la restricción UNIQUE). La actualización se implementa como borrado seguido de inserción ([dashboard_insights.py](../Backend/src/bovapp/services/dashboard_insights.py)).

#### `shared_links`

Enlaces públicos de solo lectura para compartir presentaciones generadas por Sia. El token actúa como credencial de capacidad: `secrets.token_urlsafe(32)`, es decir, 256 bits aleatorios.

| Columna | Tipo | Nulo | Por defecto | Restricciones y notas |
|---|---|---|---|---|
| `id` | `integer` | No | | PK |
| `token` | `varchar(64)` | No | | UNIQUE (`uq_shared_links_token`); su índice sirve a la consulta pública |
| `user_id` | `uuid` | No | | FK `users.id` CASCADE; índice `ix_shared_links_user_id`; dueño del recurso |
| `resource_type` | `varchar(32)` | No | | Solo `slide_preview` (`SHARE_RESOURCE_TYPES`) |
| `resource_id` | `varchar(128)` | No | | Identificador de la vista previa (`preview_id`) |
| `created_at` | `timestamp` | No | BD: `now()` | |
| `revoked_at` | `timestamp` | Sí | | `NULL` indica enlace activo |
| `last_viewed_at` | `timestamp` | Sí | | Telemetría de mejor esfuerzo |
| `view_count` | `integer` | No | BD: `0` | |

Índice `ix_shared_links_owner_resource (user_id, resource_type, resource_id)`, usado para reutilizar el enlace activo de un mismo recurso. El enlace no tiene expiración; deja de funcionar al revocarse.

`resource_id` no es una clave foránea: referencia lógicamente un `preview_id` contenido en `messages.tool_calls` del dueño, desde donde se reconstruye la presentación (ver [Asistente Sia](08-asistente-sia.md)).

### 5.9 Facturación: preliminares de factura

Tablas del generador de preliminares de factura (pre-facturas que el cliente aprueba antes de que se emita la factura electrónica en SUNAT), creadas por la migración aditiva `b6d4f2a8c913`. El cálculo y el PDF los hace el núcleo puro [services/preliminares/](../Backend/src/bovapp/services/preliminares/); estas tablas guardan solo lo que BovApp necesita para no volver a pedir datos y para dibujar de nuevo un PDF ya generado. Los modos y el origen se guardan como texto, sin tipos ENUM de PostgreSQL, y el ORM no declara relaciones (`relationship`) entre estas tablas. La función completa se describe en [Preliminares de factura](16-preliminares-de-factura.md).

#### `facturacion_emisor`

Datos de facturación del emisor que no están en `business_profiles`, en relación uno a uno con el usuario. La razón social, el RUC, la dirección, la provincia y el distrito (campo `ciudad`) se siguen tomando de `business_profiles`.

| Columna | Tipo | Nulo | Restricciones y notas |
|---|---|---|---|
| `id` | `integer` | No | PK |
| `user_id` | `uuid` | No | FK `users.id` CASCADE; UNIQUE (`uq_facturacion_emisor_user_id`) |
| `departamento` | `varchar(80)` | Sí | |
| `urbanizacion` | `varchar(120)` | Sí | Urbanización, sector o zona que sigue a la dirección fiscal |
| `establecimiento` | `text` | Sí | Texto completo del establecimiento, si difiere del que se arma con la dirección fiscal |
| `cuenta_detracciones` | `varchar(30)` | Sí | Cuenta de detracciones del Banco de la Nación; la API exige 11 dígitos, con o sin guiones |
| `created_at`, `updated_at` | `timestamptz` | No | `TimestampMixin` |

#### `facturacion_clientes`

Clientes a los que el usuario emite preliminares, con sus condiciones por defecto.

| Columna | Tipo | Nulo | Por defecto | Restricciones y notas |
|---|---|---|---|---|
| `id` | `integer` | No | | PK |
| `user_id` | `uuid` | No | | FK `users.id` CASCADE; índice `ix_facturacion_clientes_user_id` |
| `ruc` | `varchar(11)` | No | | UNIQUE con `user_id` (`uq_facturacion_clientes_user_ruc`): el RUC es único por usuario, no en toda la base |
| `razon_social` | `varchar(200)` | No | | |
| `direccion` | `text` | No | | Dirección completa, tal como se imprime |
| `dias_credito` | `integer` | Sí | | Plazo de la cuota única. `NULL` (valor de los clientes nuevos) = vence el mismo día del mes siguiente a la emisión, con tope en el último día del mes; un número = esos días después de la emisión |
| `dias_credito_internos` | `integer` | Sí | | Plazo de los viajes internos si el cliente los paga con otro plazo; `NULL` = el mismo `dias_credito` |
| `detraccion` | `varchar(4)` | No | ORM y BD: `auto` | Detracción por defecto del cliente: `auto` (solo si el total supera S/ 700), `si` (siempre) o `no` (nunca) |
| `created_at`, `updated_at` | `timestamptz` | No | BD: `now()` | `TimestampMixin` |

#### `preliminares_factura`

Historial de las preliminares generadas, con un correlativo por usuario.

| Columna | Tipo | Nulo | Por defecto | Restricciones y notas |
|---|---|---|---|---|
| `id` | `integer` | No | | PK |
| `user_id` | `uuid` | No | | FK `users.id` CASCADE; índice `ix_preliminares_factura_user_id` |
| `numero` | `integer` | No | | Correlativo interno (P-0001); UNIQUE con `user_id` (`uq_preliminares_factura_user_numero`) |
| `cliente_id` | `integer` | Sí | | FK `facturacion_clientes.id` `ON DELETE SET NULL`; índice `ix_preliminares_factura_cliente_id` |
| `cliente_ruc` | `varchar(11)` | No | | Copia del cliente al generarla: el cliente puede cambiar o borrarse |
| `cliente_razon_social` | `varchar(200)` | No | | Copia del cliente al generarla |
| `fecha_emision` | `date` | No | | |
| `descripcion` | `text` | No | | Descripción del primer ítem |
| `valor_venta`, `igv`, `importe_total`, `neto_pendiente` | `numeric(12,2)` | No | | Totales para listar el historial sin recalcular |
| `detraccion_monto` | `numeric(12,2)` | Sí | | `NULL` si la detracción no aplica |
| `entrada` | `json` | No | | `PreliminarEntrada` completa, con el número ya asignado y el `formato` del PDF (`preliminar_sunat` o `factura_sunat`) |
| `origen` | `varchar(20)` | No | ORM y BD: `manual` | `manual`, `calendario` o `sia` |
| `created_at` | `timestamptz` | No | BD: `now()` | No usa `TimestampMixin`: no tiene `updated_at` |

El PDF no se guarda: `GET /api/preliminares/{id}/pdf` y la re-descarga desde el chat lo dibujan de nuevo desde `entrada`, que da siempre el mismo resultado.

## 6. Enumeraciones

Todas las enumeraciones son clases `(str, enum.Enum)` mapeadas a tipos `ENUM` nativos de PostgreSQL. La columna "Etiqueta en BD" muestra lo que se almacena; la columna "Valor en la API" muestra lo que exponen los esquemas Pydantic.

### 6.1 `expense_category` (`ExpenseCategory`, [expense.py](../Backend/src/bovapp/models/expense.py))

| Etiqueta en BD | Valor en la API | Significado |
|---|---|---|
| `LLANTAS` | `llantas` | Neumáticos |
| `COMBUSTIBLE` | `combustible` | Combustible |
| `SUELDO` | `sueldo` | Sueldos en general (por ejemplo, contador) |
| `ADELANTO_SUELDO` | `adelanto_sueldo` | Adelanto al chofer de un bus; lo descuenta la liquidación semanal |
| `MANTENIMIENTO` | `mantenimiento` | Mantenimiento |
| `REPUESTOS` | `repuestos` | Repuestos |
| `SOAT_SEGURO` | `soat_seguro` | SOAT y seguros |
| `PEAJE` | `peaje` | Peajes |
| `OTRO` | `otro` | Valor por defecto |

Orden de las etiquetas en el tipo de PostgreSQL: `LLANTAS`, `COMBUSTIBLE`, `SUELDO`, `MANTENIMIENTO`, `REPUESTOS`, `SOAT_SEGURO`, `PEAJE`, `OTRO`, `ADELANTO_SUELDO`. La última se agregó al final mediante `ALTER TYPE ... ADD VALUE` (migraciones `e5b1c8d2a7f3` y `f6c2d9e3b8a4`); el orden de la clase Python no coincide con el del tipo. Esa diferencia solo importaría si se ordenara por la columna en SQL, lo que el código actual no hace.

### 6.2 `expense_scope` (`ExpenseScope`)

| Etiqueta en BD | Valor en la API | Significado |
|---|---|---|
| `UN_BUS` | `un_bus` | Gasto de un solo bus; valor por defecto |
| `VARIOS_BUSES` | `varios_buses` | Compartido entre algunos buses, con reparto en `expense_buses` |
| `TODOS_LOS_BUSES` | `todos_los_buses` | Compartido entre todos los buses existentes al registrar |
| `EXTRACURRICULAR` | `extracurricular` | Gasto del negocio sin bus |

### 6.3 `invoice_kind` (`InvoiceKind`) e `invoice_file_kind` (`InvoiceFileKind`)

| Tipo | Etiquetas en BD | Valores en la API |
|---|---|---|
| `invoice_kind` | `GASTO`, `INGRESO`, `INDETERMINADO` | `gasto`, `ingreso`, `indeterminado` |
| `invoice_file_kind` | `IMAGE`, `PDF`, `XML` | `image`, `pdf`, `xml` |

`INDETERMINADO` es el valor por defecto y se resuelve con el RUC del perfil del negocio cuando es posible. `IMAGE` se procesa con visión por computadora, `PDF` con extracción de texto y visión si hace falta, y `XML` con un analizador estructurado del formato SUNAT.

### 6.4 `document_scope` (`DocumentScope`)

| Etiqueta en BD | Valor en la API | Significado |
|---|---|---|
| `UN_BUS` | `un_bus` | Documento de un bus (`bus_id`) |
| `VARIOS_BUSES` | `varios_buses` | Aplica a varios buses (`document_buses`) |
| `TODOS_LOS_BUSES` | `todos_los_buses` | Aplica a toda la flota |
| `GENERAL` | `general` | Documento del negocio sin bus; valor por defecto |

### 6.5 `notification_kind` y `notification_severity`

| Tipo | Etiquetas en BD | Valores en la API |
|---|---|---|
| `notification_kind` | `DOCUMENT_EXPIRING_SOON`, `DOCUMENT_EXPIRED` | `document_expiring_soon`, `document_expired` |
| `notification_severity` | `INFO`, `WARN`, `ERROR` | `info`, `warn`, `error` |

El proceso de reconciliación asigna `DOCUMENT_EXPIRED` con severidad `ERROR` a documentos vencidos y `DOCUMENT_EXPIRING_SOON` con severidad `WARN` a los que vencen en 45 días o menos (`EXPIRING_SOON_WINDOW_DAYS = 45`).

### 6.6 `message_role` (`MessageRole`)

| Etiquetas en BD | Valores en la API |
|---|---|
| `USER`, `ASSISTANT`, `TOOL`, `SYSTEM` | `user`, `assistant`, `tool`, `system` |

### 6.7 Listas de valores sin tipo ENUM

| Campo | Valores | Dónde se define |
|---|---|---|
| `business_profiles.regimen_tributario` | `NRUS`, `RER`, `MYPE`, `General`, `Otro` | `REGIMENES_TRIBUTARIOS` en [business_profile.py](../Backend/src/bovapp/models/business_profile.py) |
| `shared_links.resource_type` | `slide_preview` | `SHARE_RESOURCE_TYPES` en [shared_link.py](../Backend/src/bovapp/models/shared_link.py) |
| `dashboard_insight_cache.insight_kind` | `monthly_analysis`, `forecast`, `recommendations` | [dashboard_insights.py](../Backend/src/bovapp/services/dashboard_insights.py) |
| `created_by` (tres tablas) | `manual`, `chat`, `factura` (este último solo en `expenses` y `extra_incomes`) | Código de los endpoints y servicios |
| `facturacion_clientes.detraccion` | `auto`, `si`, `no` | `DETRACCION_MODOS` en [preliminar.py](../Backend/src/bovapp/models/preliminar.py); se validan en la API |
| `preliminares_factura.origen` | `manual`, `calendario`, `sia` | `PRELIMINAR_ORIGENES` en [preliminar.py](../Backend/src/bovapp/models/preliminar.py) |

## 7. Relaciones y cardinalidades

### 7.1 Claves foráneas

| Columna | Referencia | Cardinalidad | ON DELETE | Relación ORM |
|---|---|---|---|---|
| `business_profiles.user_id` | `users.id` | 1 a 0..1 (UNIQUE) | CASCADE | `User.business_profile` y `BusinessProfile.user` |
| `facturacion_emisor.user_id` | `users.id` | 1 a 0..1 (UNIQUE) | CASCADE | No declarada |
| `user_id` de las otras 16 tablas de negocio | `users.id` | 1 a N | CASCADE | No declarada |
| `tarifas.bus_id` | `buses.id` | 1 a N | CASCADE | `Bus.tarifas` y `Tarifa.bus` |
| `daily_records.bus_id` | `buses.id` | 1 a N | CASCADE | `Bus.records` y `DailyRecord.bus` |
| `daily_records.tarifa_aplicada_id` | `tarifas.id` | 0..1 a N | SET NULL | `Tarifa.records` y `DailyRecord.tarifa_aplicada` |
| `monthly_rates.bus_id` | `buses.id` | 1 a N (una por año y mes) | CASCADE | `MonthlyRate.bus` |
| `monthly_notes.bus_id` | `buses.id` | 1 a N (una por año y mes) | CASCADE | `MonthlyNote.bus` |
| `expenses.bus_id` | `buses.id` | 0..1 a N | SET NULL | `Bus.expenses` y `Expense.bus` |
| `expense_buses.expense_id` | `expenses.id` | 1 a N | CASCADE | `Expense.bus_links` y `ExpenseBus.expense` |
| `expense_buses.bus_id` | `buses.id` | 1 a N | CASCADE | No declarada |
| `extra_incomes.bus_id` | `buses.id` | 1 a N | CASCADE | `ExtraIncome.bus` |
| `invoices.bus_id` | `buses.id` | 0..1 a N | SET NULL | `Invoice.bus` |
| `invoices.expense_id` | `expenses.id` | 0..1 a N | SET NULL | `Invoice.expense` |
| `invoices.extra_income_id` | `extra_incomes.id` | 0..1 a N | SET NULL | `Invoice.extra_income` |
| `folders.parent_folder_id` | `folders.id` | 0..1 a N | CASCADE | `Folder.parent` y `Folder.children` |
| `documents.folder_id` | `folders.id` | 0..1 a N | SET NULL | `Document.folder` |
| `documents.bus_id` | `buses.id` | 0..1 a N | SET NULL | `Document.bus` |
| `document_buses.document_id` | `documents.id` | 1 a N | CASCADE | `Document.bus_links` y `DocumentBus.document` |
| `document_buses.bus_id` | `buses.id` | 1 a N | CASCADE | `DocumentBus.bus` |
| `notifications.related_document_id` | `documents.id` | 0..1 a N | CASCADE | No declarada |
| `messages.conversation_id` | `conversations.id` | 1 a N | CASCADE | `Conversation.messages` y `Message.conversation` |
| `preliminares_factura.cliente_id` | `facturacion_clientes.id` | 0..1 a N | SET NULL | No declarada |

### 7.2 Relaciones de muchos a muchos

- `buses` y `expenses`, a través de `expense_buses`, con el atributo `monto_parte`. Solo se usa en gastos con alcance `varios_buses` o `todos_los_buses`.
- `buses` y `documents`, a través de `document_buses`, sin atributos propios.

### 7.3 Relaciones lógicas sin clave foránea

- `shared_links.resource_id` referencia un `preview_id` registrado en `messages.tool_calls` del usuario dueño.
- `invoices.raw_extracted["_from_document"]` conserva `folder_id` y `bus_ids` como valores dentro del JSON, sin integridad referencial.
- El resultado de la herramienta `generar_preliminar_factura` en `messages.tool_calls` guarda el `preliminar_id`; la descarga desde el chat lo usa para volver a dibujar el PDF desde `preliminares_factura` cuando el archivo temporal expiró.
- `preliminares_factura.entrada` copia en el JSON los datos del emisor y del cliente al momento de generarla, y `cliente_ruc` y `cliente_razon_social` conservan el cliente aunque después se edite o se borre.
- Aunque en la base un gasto o ingreso puede tener varias facturas vinculadas, los endpoints para adjuntar y vincular comprobantes mantienen como máximo una factura por movimiento (comentario "Un gasto tiene a lo sumo una factura" en [api/invoices.py](../Backend/src/bovapp/api/invoices.py)).

### 7.4 Efectos del borrado en cascada

| Se borra | Efecto en la base |
|---|---|
| Un usuario | Se borran todas sus filas de negocio (CASCADE en `user_id`) y su perfil |
| Un bus | Se borran sus tarifas, registros diarios, ingresos extra, notas y tarifas del mes, y sus filas en `expense_buses` y `document_buses`. `expenses.bus_id`, `invoices.bus_id` y `documents.bus_id` pasan a `NULL` |
| Una tarifa | Los registros diarios que la referencian quedan con `tarifa_aplicada_id = NULL` |
| Un gasto | Se borran sus partes; `invoices.expense_id` pasa a `NULL` (la factura queda archivada sin vínculo) |
| Una carpeta | Se borran sus subcarpetas; los documentos pasan a `folder_id = NULL` salvo que el endpoint los elimine antes |
| Un documento | Se borran sus asociaciones con buses y sus avisos |
| Una conversación | Se borran sus mensajes |
| Un cliente de facturación | Sus preliminares quedan con `cliente_id = NULL` y conservan la copia del RUC y la razón social |

## 8. Invariantes mantenidos por la aplicación

Las siguientes reglas no están garantizadas por restricciones de la base; las mantiene el código:

| Invariante | Dónde se valida |
|---|---|
| En un gasto compartido, la suma de `monto_parte` es igual a `expenses.monto` | `PATCH /api/expenses/{id}` ([api/expenses.py](../Backend/src/bovapp/api/expenses.py)), `register_invoice_as_expense` ([services/invoices.py](../Backend/src/bovapp/services/invoices.py)) y herramientas de Sia ([tool_executor.py](../Backend/src/bovapp/services/tool_executor.py)) |
| Coherencia entre `scope`, `bus_id` y filas de reparto | Los mismos puntos; `POST /api/expenses` asigna `un_bus` si hay bus y `extracurricular` si no lo hay |
| Partes de reparto mayores que cero, sin buses repetidos y pertenecientes al usuario | Los mismos puntos |
| Montos de tarifas, gastos e ingresos mayores que cero | Esquemas Pydantic (`gt=0`, `max_digits=10`, `decimal_places=2`) |
| Rangos de tarifas sin solapamiento | Algoritmo de `POST /api/tarifas/change` (sección 9.2); el CRUD simple de tarifas no lo verifica |
| Nombres de carpeta únicos también en la raíz | Renombrado automático en [api/library.py](../Backend/src/bovapp/api/library.py) |
| Pertenencia de los recursos referenciados al mismo usuario | Validaciones de cada endpoint (por ejemplo, la tarifa enviada al crear un registro diario) |
| Correlativo de preliminares consecutivo por usuario (el mayor más uno) | `generar_y_guardar` en [preliminares_bovapp.py](../Backend/src/bovapp/services/preliminares_bovapp.py), que reintenta si otro pedido tomó el mismo número; la unicidad sí la garantiza la restricción `uq_preliminares_factura_user_numero` |
| Totales de `preliminares_factura` iguales al cálculo de su `entrada` | `generar_y_guardar`, con el cálculo del núcleo (`calcular`) |

## 9. Reglas derivadas

Salvo la tarifa oficial del mes (`monthly_rates`, sección 9.3) y las filas de `tarifas` y `daily_records` que reescribe el cambio por rango (sección 9.2), los valores de esta sección no se almacenan: se calculan al consultar. Los montos se manejan como `Decimal`.

### 9.1 Tarifa vigente, tarifa aplicada y congelamiento

**Tarifa vigente de un día.** Entre las tarifas del bus con `fecha_inicio <= día` y (`fecha_fin IS NULL` o `fecha_fin >= día`), se elige la de `fecha_inicio` más reciente. La misma regla aparece en `_tarifa_vigente` de [api/calendar.py](../Backend/src/bovapp/api/calendar.py) y de [services/excel_report.py](../Backend/src/bovapp/services/excel_report.py), en `_tarifa_vigente_de` de [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py) y en [api/home.py](../Backend/src/bovapp/api/home.py).

**Tarifa aplicada.** Al marcar un día, el cliente asigna `tarifa_aplicada_id`:

- La web envía el `tarifa_id` que devolvió el calendario ([DayDetail.tsx](../Frontend/src/components/calendar/DayDetail.tsx)).
- La app Android envía `tarifa_aplicada_id` en el cuerpo del registro (`CalendarRepository.kt`).
- La herramienta `mark_day` de Sia usa la tarifa vigente al crear el registro y, al actualizar uno existente, solo completa `tarifa_aplicada_id` si estaba en `NULL`.
- `POST /api/records` no calcula la tarifa: guarda la que envía el cliente, tras validar que pertenezca al usuario y al bus.

**Congelamiento.** Como el registro apunta a una fila concreta de `tarifas`, crear una tarifa nueva no altera los días ya registrados. El congelamiento tiene dos límites verificados en el código: `PATCH /api/tarifas/{id}` modifica el `valor` de la fila y, con ello, el importe de todos los días que la referencian; y `POST /api/tarifas/change` reasigna deliberadamente los días del rango indicado (sección 9.2).

**Tarifa efectiva en el calendario mensual:**

```mermaid
flowchart TD
    A["Día del mes"] --> B{"¿Registro con tarifa_aplicada_id?"}
    B -->|"Sí"| C["Usar la tarifa aplicada"]
    B -->|"No"| D{"¿Existe tarifa vigente ese día?"}
    D -->|"Sí"| E["Usar la vigente con fecha_inicio más reciente"]
    D -->|"No"| F["Sin tarifa: el día aporta 0"]
```

### 9.2 Cambio de tarifa por rango

`POST /api/tarifas/change` ([api/tarifas.py](../Backend/src/bovapp/api/tarifas.py)) aplica un valor nuevo al rango `[fecha_inicio, fecha_fin]`, donde `fecha_fin` nula significa indefinido (se modela internamente como `INFINITY = date(2100, 12, 31)`):

1. Obtiene las tarifas del bus que se solapan con el rango.
2. Si `preserve_day_overrides` es verdadero (valor por defecto), conserva las tarifas de un solo día, salvo cuando el cambio es precisamente la edición de ese mismo día.
3. Ajusta las demás según su posición respecto del rango nuevo:

| Caso | Acción |
|---|---|
| Contenida en el rango | Se elimina |
| Empieza antes y termina dentro | `fecha_fin` pasa a `inicio_nuevo - 1 día` |
| Empieza dentro y termina después | `fecha_inicio` pasa a `fin_nuevo + 1 día` |
| Envuelve el rango nuevo | Se recorta hasta `inicio_nuevo - 1 día` y se crea una tarifa con el valor anterior desde `fin_nuevo + 1 día` hasta el fin original |

4. Inserta la tarifa nueva y reasigna `tarifa_aplicada_id` de todos los registros diarios del bus dentro del rango, excepto los días preservados.
5. Actualiza `monthly_rates` para los meses cubiertos por completo (sección 9.3).
6. Confirma todo en una sola transacción.

En el caso "envuelve", los registros posteriores al rango conservan la referencia a la tarifa original recortada, cuyo rango ya no incluye esas fechas; el importe resultante es el mismo porque el valor no cambia.

### 9.3 Tarifa oficial del mes

- **Fuente:** `monthly_rates.valor` si existe para `(bus, año, mes)`.
- **Respaldo:** la tarifa vigente el último día del mes. El informe Excel agrega un segundo respaldo: la primera tarifa vigente encontrada al recorrer los días del mes ([excel_report.py](../Backend/src/bovapp/services/excel_report.py)).
- **Propagación:** `POST /api/tarifas/change` (y la herramienta equivalente de Sia) inserta o actualiza `monthly_rates` en los meses completamente cubiertos por el rango. Un mes cuenta si su primer día es mayor o igual al inicio y su último día es menor o igual al fin; si el inicio no es día 1, se empieza en el mes siguiente; si el fin (o `INFINITY`, en un rango indefinido) supera el último día del mes situado 12 meses después de la fecha actual en Lima, se limita a ese día (`_months_fully_covered`). Ejemplo documentado en el código: un cambio del 1 de enero al 12 de julio actualiza de enero a junio, pero no julio.

### 9.4 Ingresos

Para un bus y un periodo:

```text
ingresos_tarifa    = suma de la tarifa del día, para cada día con trabajado = true
ingresos_extra     = suma de extra_incomes.monto del bus en el periodo
ganancia_bruta     = ingresos_tarifa + ingresos_extra
```

- En el calendario mensual ([api/calendar.py](../Backend/src/bovapp/api/calendar.py)) la tarifa del día es la efectiva de la sección 9.1 (aplicada o, en su defecto, vigente). Los campos de respuesta son `ganancia_bruta_tarifa`, `extra_incomes_total` y `ganancia_bruta_total`.
- En el panel de resumen ([api/dashboard.py](../Backend/src/bovapp/api/dashboard.py)) la tarifa se obtiene con `OUTER JOIN` sobre `tarifa_aplicada_id`, sin respaldo a la vigente (sección 9.9).

### 9.5 Pérdida por días no trabajados

```text
perdida_potencial = suma de la tarifa efectiva del día, para cada día con trabajado = false
```

Los días sin registro no cuentan como pérdida. Este valor se calcula únicamente en el calendario mensual (`CalendarTotals.perdida_potencial` en [schemas/calendar.py](../Backend/src/bovapp/schemas/calendar.py)). En el mismo cálculo se obtienen `dias_trabajados`, `dias_no_trabajados` y `dias_sin_registro` (días del mes sin fila).

### 9.6 Gastos por bus, gastos generales y total del negocio

La regla contable está documentada en [expense_queries.py](../Backend/src/bovapp/services/expense_queries.py):

```text
gastos_del_bus      = suma de expenses.monto con bus_id = bus (alcance un_bus, monto entero)
                    + suma de expense_buses.monto_parte del bus (gastos compartidos)
gastos_generales    = suma de expenses.monto con scope = extracurricular
total_del_negocio   = suma de expenses.monto de todos los gastos (cada gasto una sola vez)
                    = suma de gastos_del_bus de todos los buses + gastos_generales
```

- **Calendario mensual:** `total_gastos` suma los gastos con `bus_id` igual al bus (alcance `un_bus`) y la parte del bus en los compartidos. En la lista de gastos, un compartido aparece con `monto` igual a la parte del bus y `monto_total_compartido` igual al total.
- **Panel de resumen:** los gastos por bus se calculan como en el calendario (gastos con `bus_id` del bus más sus partes compartidas). `gastos_generales` suma los extracurriculares solo cuando no hay filtro de buses; con filtro, vale 0.
- **Desglose por categoría con filtro:** suma los gastos `un_bus` de los buses filtrados más las partes compartidas por categoría; el conteo de las partes compartidas usa `COUNT(DISTINCT expense_id)` (`shared_shares_by_category`) para no contar dos veces un gasto compartido entre varios buses filtrados.
- **Reparto equitativo:** cuando Sia registra un gasto compartido sin partes explícitas, `_equal_split_cents` ([tool_executor.py](../Backend/src/bovapp/services/tool_executor.py)) reparte en centavos exactos: cada bus recibe `total_centavos // n` y los primeros `total_centavos mod n` buses reciben un centavo adicional. Por ejemplo, S/ 100.00 entre tres buses produce 33.34, 33.33 y 33.33. Con alcance `todos_los_buses` y sin lista, se usan todos los buses del usuario ordenados por `id`.

### 9.7 Ganancia líquida

```text
ganancia_liquida (por bus)   = ganancia_bruta del bus - gastos_del_bus
ganancia_liquida (negocio)   = suma de ganancia_bruta - (suma de gastos por bus + gastos_generales)
```

El panel de resumen calcula también `dias_sin_registro = max(0, días_del_rango x número_de_buses - trabajados - no_trabajados)` y un ranking de buses por días trabajados y por ganancia líquida. Las series mensuales (`GET /api/dashboard/trend`, `/api/dashboard/projection` y `/api/dashboard/year-over-year`) suman, sin filtro de buses, todos los `expenses.monto` del mes; con filtro, los gastos de esos buses más sus partes compartidas.

### 9.8 Liquidación semanal del chofer

Implementada en [services/payroll.py](../Backend/src/bovapp/services/payroll.py) y expuesta en `GET /api/payroll/week`. No se persiste: se calcula en cada consulta.

- **Semana:** de lunes a sábado que contiene la fecha de referencia (`week_bounds`). Un domingo pertenece a la semana que acaba de cerrar. La semana puede abarcar dos meses.
- **Tarifas del chofer:** `sueldo_diario` y `monto_por_viaje` del bus; si son `NULL`, se usan `DEFAULT_SUELDO_DIARIO = 90` y `DEFAULT_MONTO_POR_VIAJE = 15`. La comparación es `is not None`, por lo que un 0 configurado es un valor válido. `usa_default` es verdadero solo si ambos campos son nulos.

```text
dias_trabajados  = cantidad de daily_records del bus con trabajado = true, de lunes a sábado
viajes_internos  = cantidad de extra_incomes del bus, de lunes a sábado
adelantos        = expenses del bus (bus_id = bus) con categoria = ADELANTO_SUELDO, de lunes a sábado

monto_dias       = sueldo_diario x dias_trabajados
monto_viajes     = monto_por_viaje x viajes_internos
bruto            = monto_dias + monto_viajes
a_pagar          = bruto - suma(adelantos.monto)
```

Observaciones: todos los ingresos extra del bus cuentan como viajes, incluidos los registrados desde comprobantes; solo se descuentan adelantos con `bus_id` del bus (no partes de gastos compartidos); `a_pagar` puede resultar negativo, ya que no se acota a cero.

### 9.9 Diferencias conocidas entre cálculos

| Situación | Comportamiento |
|---|---|
| Día trabajado con `tarifa_aplicada_id = NULL` | El calendario usa la tarifa vigente; el panel de resumen suma 0. Afecta a registros creados sin tarifa y a los que perdieron la referencia al borrarse su tarifa (`ON DELETE SET NULL`) |
| Estado de "hoy" en la pantalla de inicio móvil | [api/home.py](../Backend/src/bovapp/api/home.py) muestra la tarifa vigente hoy, no la aplicada |
| Bus eliminado con gastos `un_bus` | Los gastos quedan con `bus_id = NULL` y `scope = un_bus`: no se suman a ningún bus ni a `gastos_generales`, pero sí a las series mensuales y al desglose por categoría cuando no hay filtro de buses |
| Bus eliminado con gastos compartidos | Se borra su parte en `expense_buses`, y la suma de partes deja de igualar el monto total |

## 10. Historia de migraciones

La cadena de migraciones es lineal, sin ramas ni fusiones, y tiene 21 revisiones. La revisión base es `885ae501be66` y la actual (HEAD) es `e8c2f4a6b971`. Las fechas corresponden al campo "Create Date" de cada archivo.

| N.º | Revisión | Anterior | Fecha | Archivo | Propósito |
|---|---|---|---|---|---|
| 1 | `885ae501be66` | ninguna | 2026-05-16 | [initial](../Backend/alembic/versions/885ae501be66_initial.py) | Esquema inicial autogenerado: `buses`, `tarifas`, `daily_records`, `expenses` y tipo `expense_category` con 8 etiquetas |
| 2 | `cf59b7476cd9` | `885ae501be66` | 2026-05-17 | [add_monthly_notes](../Backend/alembic/versions/cf59b7476cd9_add_monthly_notes.py) | Crea `monthly_notes` con unicidad por bus, año y mes |
| 3 | `dbff7a1b8d96` | `cf59b7476cd9` | 2026-05-17 | [add_monthly_notes](../Backend/alembic/versions/dbff7a1b8d96_add_monthly_notes.py) | Migración vacía (sin operaciones en `upgrade` ni `downgrade`); tiene el mismo mensaje que la anterior y los marcadores de autogenerado, por lo que probablemente proviene de repetir el comando de autogeneración |
| 4 | `c174ff84ca24` | `dbff7a1b8d96` | 2026-05-17 | [add_extra_incomes](../Backend/alembic/versions/c174ff84ca24_add_extra_incomes.py) | Crea `extra_incomes` |
| 5 | `0cb4eecccda3` | `c174ff84ca24` | 2026-05-18 | [add_conversations_and_messages](../Backend/alembic/versions/0cb4eecccda3_add_conversations_and_messages.py) | Crea `conversations`, `messages` y el tipo `message_role` |
| 6 | `7f4b9c2d5e80` | `0cb4eecccda3` | 2026-05-19 | [add_users_business_profile](../Backend/alembic/versions/7f4b9c2d5e80_add_users_business_profile.py) | Crea `users` y `business_profiles`, inserta el usuario por defecto y su perfil vacío, vacía las tablas de negocio y agrega `user_id` a siete tablas |
| 7 | `a3c8e1d6f209` | `7f4b9c2d5e80` | 2026-05-19 | [add_user_auth_fields](../Backend/alembic/versions/a3c8e1d6f209_add_user_auth_fields.py) | Agrega `password_hash`, `is_superadmin` y `last_login_at` a `users` |
| 8 | `b8d3c5a91f24` | `a3c8e1d6f209` | 2026-05-27 | [add_invoices](../Backend/alembic/versions/b8d3c5a91f24_add_invoices.py) | Crea `invoices` y los tipos `invoice_kind` e `invoice_file_kind` (OCR de facturas) |
| 9 | `c5e1a9f3d7b2` | `b8d3c5a91f24` | 2026-05-28 | [add_invoice_sha256](../Backend/alembic/versions/c5e1a9f3d7b2_add_invoice_sha256.py) | Agrega `invoices.file_sha256` con índice para detectar duplicados |
| 10 | `d7f2b9c4e310` | `c5e1a9f3d7b2` | 2026-05-28 | [add_invoice_guardada](../Backend/alembic/versions/d7f2b9c4e310_add_invoice_guardada.py) | Agrega `invoices.guardada` para distinguir borrador de archivada |
| 11 | `e1a2b3c4d5f6` | `d7f2b9c4e310` | 2026-05-29 | [add_expense_scope_and_shares](../Backend/alembic/versions/e1a2b3c4d5f6_add_expense_scope_and_shares.py) | Crea el tipo `expense_scope`, la columna `expenses.scope` y la tabla `expense_buses` (gastos compartidos y extracurriculares) |
| 12 | `f9a8b7c6d5e4` | `e1a2b3c4d5f6` | 2026-05-30 | [add_documents_and_folders](../Backend/alembic/versions/f9a8b7c6d5e4_add_documents_and_folders.py) | Crea el tipo `document_scope` y las tablas `folders`, `documents` y `document_buses` |
| 13 | `a1c2e4f6b8d0` | `f9a8b7c6d5e4` | 2026-05-30 | [add_notifications](../Backend/alembic/versions/a1c2e4f6b8d0_add_notifications.py) | Crea `notifications`, sus dos tipos enumerados y el índice único parcial |
| 14 | `b2c4d6e8f1a3` | `a1c2e4f6b8d0` | 2026-06-05 | [add_dashboard_insight_cache](../Backend/alembic/versions/b2c4d6e8f1a3_add_dashboard_insight_cache.py) | Crea `dashboard_insight_cache` para no repetir llamadas al modelo de lenguaje en cada recarga |
| 15 | `c3d5e7f9a2b4` | `b2c4d6e8f1a3` | 2026-07-04 | [add_bus_color](../Backend/alembic/versions/c3d5e7f9a2b4_add_bus_color.py) | Agrega `buses.color` y asigna colores a los buses existentes |
| 16 | `d4a6f8b1c209` | `c3d5e7f9a2b4` | 2026-07-12 | [add_monthly_rates](../Backend/alembic/versions/d4a6f8b1c209_add_monthly_rates.py) | Crea `monthly_rates` y la precarga desde las tarifas existentes |
| 17 | `e5b1c8d2a7f3` | `d4a6f8b1c209` | 2026-08-02 | [add_driver_salary](../Backend/alembic/versions/e5b1c8d2a7f3_add_driver_salary.py) | Agrega la etiqueta `ADELANTO_SUELDO` a `expense_category` y las columnas `sueldo_diario` y `monto_por_viaje` a `buses` |
| 18 | `f6c2d9e3b8a4` | `e5b1c8d2a7f3` | 2026-08-02 | [fix_adelanto_enum_case](../Backend/alembic/versions/f6c2d9e3b8a4_fix_adelanto_enum_case.py) | Vuelve a agregar `ADELANTO_SUELDO` en mayúsculas para corregir bases que recibieron la etiqueta en minúsculas |
| 19 | `a7f1c3e9d520` | `f6c2d9e3b8a4` | 2026-09-12 | [add_shared_links](../Backend/alembic/versions/a7f1c3e9d520_add_shared_links.py) | Crea `shared_links` (enlaces públicos de presentaciones) |
| 20 | `b6d4f2a8c913` | `a7f1c3e9d520` | 2026-10-07 | [add_preliminares_factura](../Backend/alembic/versions/b6d4f2a8c913_add_preliminares_factura.py) | Crea `facturacion_emisor`, `facturacion_clientes` y `preliminares_factura` (preliminares de factura). Es aditiva: no toca las tablas existentes. Al 7 de octubre de 2026 no está confirmada en git ni aplicada en ningún entorno |
| 21 | `e8c2f4a6b971` | `b6d4f2a8c913` | 2026-10-07 | [widen_cuenta_bancaria](../Backend/alembic/versions/e8c2f4a6b971_widen_cuenta_bancaria.py) | Agranda `business_profiles.cuenta_bancaria` de `varchar(40)` a `varchar(120)` (en PostgreSQL solo cambia el catálogo, sin reescribir la tabla). Su `downgrade` vuelve a `varchar(40)` solo si ninguna cuenta pasa de 40 caracteres; si alguna pasa, se detiene con un mensaje claro en vez de truncar datos. Se despliega junto con `b6d4f2a8c913` |

Las cinco primeras migraciones son autogeneradas (contienen el marcador "commands auto generated by Alembic"); las dieciséis restantes no contienen ese marcador y tienen estructura y comentarios escritos a mano.

### 10.1 Migraciones con transformación de datos

| Revisión | Transformación |
|---|---|
| `7f4b9c2d5e80` | Inserta el usuario por defecto (UUID fijo, `display_name` "Ramiro", `is_default = true`) y su perfil. Ejecuta `DELETE FROM` sobre `messages`, `conversations`, `monthly_notes`, `extra_incomes`, `expenses`, `daily_records`, `tarifas` y `buses`; según su docstring, el usuario confirmó que los datos existentes eran ficticios. Luego agrega `user_id` con `server_default` al UUID por defecto, clave foránea `fk_{tabla}_user_id` e índice `ix_{tabla}_user_id` en siete tablas. Es destructiva: su `downgrade` no restaura los datos |
| `d7f2b9c4e310` | Agrega `guardada` con `server_default true`, de modo que las facturas existentes quedan archivadas, y luego cambia el valor por defecto a `false` para las nuevas |
| `e1a2b3c4d5f6` | Agrega `scope` con valor por defecto `UN_BUS` y ejecuta `UPDATE expenses SET scope = 'EXTRACURRICULAR' WHERE bus_id IS NULL` |
| `c3d5e7f9a2b4` | Asigna color a cada bus según su orden de creación dentro del usuario (`ROW_NUMBER() OVER (PARTITION BY user_id ORDER BY id)`, módulo 8) sobre la paleta `#EF4444`, `#F97316`, `#EAB308`, `#22C55E`, `#06B6D4`, `#3B82F6`, `#A855F7`, `#EC4899`, la misma que usa la API al crear buses |
| `d4a6f8b1c209` | Para cada combinación de usuario, bus, año y mes con al menos un registro diario inserta en `monthly_rates` la tarifa vigente el último día del mes o, en su defecto, la más reciente que se solape con el mes; omite los meses sin tarifa aplicable. Usa CTE, `make_date` y subconsultas correlacionadas (un comentario dentro de `upgrade()` menciona `LATERAL`, pero el SQL no lo usa) |

## 11. Notas sobre enumeraciones de PostgreSQL y migraciones

**Nombre frente a valor.** Las columnas se declaran como `Enum(ClasePython, name="...")` sin `values_callable`, por lo que SQLAlchemy persiste el nombre del miembro (`COMBUSTIBLE`) y no su valor (`combustible`). Las migraciones crean los tipos con los nombres en mayúsculas, convención explicitada en los comentarios de `b8d3c5a91f24`, `e1a2b3c4d5f6`, `f9a8b7c6d5e4` y `a1c2e4f6b8d0`, y en los docstrings de `e5b1c8d2a7f3` y `f6c2d9e3b8a4`. Consecuencias prácticas:

- Toda consulta SQL escrita a mano debe usar las etiquetas en mayúsculas. Por ejemplo, [api/notifications.py](../Backend/src/bovapp/api/notifications.py) ordena por severidad comparando con `"ERROR"` y `"WARN"`.
- La API JSON expone los valores en minúsculas porque los esquemas Pydantic serializan el `value` de la enumeración.

**Creación de tipos.** Las migraciones escritas a mano que crean tipos (`b8d3c5a91f24`, `e1a2b3c4d5f6`, `f9a8b7c6d5e4` y `a1c2e4f6b8d0`) los declaran con `postgresql.ENUM(..., create_type=False)` y los crean explícitamente con `.create(op.get_bind(), checkfirst=True)`. Así se evita que `op.create_table` emita un segundo `CREATE TYPE` y falle con "type already exists".

**Agregar etiquetas.** Se usa `ALTER TYPE ... ADD VALUE IF NOT EXISTS` dentro de `op.get_context().autocommit_block()`, fuera de la transacción de Alembic. PostgreSQL agrega la etiqueta al final del tipo y no ofrece una forma simple de eliminarla, por lo que los `downgrade` no la retiran.

**Caso `ADELANTO_SUELDO`.** Según el docstring de `f6c2d9e3b8a4`, una versión anterior de `e5b1c8d2a7f3` agregó la etiqueta en minúsculas (`adelanto_sueldo`) y las consultas fallaban con `invalid input value for enum expense_category: "ADELANTO_SUELDO"`. La versión actual de `e5b1c8d2a7f3` ya usa mayúsculas, de modo que en una base nueva `f6c2d9e3b8a4` no tiene efecto. En una base que haya ejecutado la versión anterior puede existir la etiqueta sobrante en minúsculas, inocua porque ningún código la usa. Si esa etiqueta existe en producción no puede verificarse desde el repositorio.

**Tipos que los `downgrade` no eliminan.** Las reversiones de `885ae501be66` y `0cb4eecccda3` borran las tablas pero no los tipos `expense_category` y `message_role`. Las migraciones posteriores sí eliminan sus tipos al revertir.

**Diferencias entre modelos y migraciones.** El esquema real resulta de las migraciones y difiere de los modelos en estos puntos:

- Índices declarados solo en migraciones: `ix_expense_buses_bus_id`, `ix_document_buses_bus_id` y el índice único parcial `uq_notifications_user_kind_doc_alive`.
- Nombres de restricciones asignados en migraciones y no en modelos: `uq_users_email`, `uq_shared_links_token`, `fk_business_profiles_user_id`, `uq_business_profiles_user_id` y `fk_{tabla}_user_id`.
- `server_default` presentes solo en las migraciones: `user_id` en siete tablas (sección 2.3) y los valores por defecto de `users.is_default`, `users.is_superadmin`, `expenses.scope`, `invoices.kind`, `invoices.moneda`, `invoices.guardada`, `documents.scope` y `notifications.severity`, que los modelos declaran solo con `default` del ORM.

Además, algunos valores por defecto existen solo en el ORM, sin `server_default` en ninguna de las dos fuentes: `daily_records.trabajado`, `created_by` en tres tablas, `expenses.categoria`, `monthly_notes.contenido` y `users.id`. Una inserción por SQL directo debe proporcionarlos explícitamente.

Por las diferencias entre modelos y migraciones, un `alembic revision --autogenerate` podría proponer cambios espurios; conviene revisar cualquier migración autogenerada antes de aplicarla. El 7 de octubre de 2026, `alembic check` sobre una base PostgreSQL 16 desechable migrada hasta `e8c2f4a6b971` propuso solo eliminar los tres índices declarados únicamente en migraciones; no encontró diferencias de tipos ni de largos de columna.

**Aplicación en despliegue.** Las migraciones se ejecutan automáticamente al iniciar el contenedor: `entrypoint.sh` en producción y el `command` del servicio `api` en `docker-compose.yml` para desarrollo. El procedimiento se detalla en [Despliegue y operación](12-despliegue-y-operacion.md).

**Pautas para nuevas migraciones**, derivadas de los patrones del repositorio:

1. Escribir las etiquetas de los tipos ENUM con los nombres de los miembros Python.
2. Agregar etiquetas nuevas con `autocommit_block()` y `IF NOT EXISTS`.
3. Agregar columnas `NOT NULL` sobre tablas con datos mediante un `server_default` y, si corresponde, cambiarlo después.
4. Nombrar explícitamente restricciones e índices para que coincidan entre entornos.
5. Mantener los modelos ORM sincronizados con la migración, incluidos índices y valores por defecto.

## 12. Datos fuera de la base relacional

Los archivos binarios no se guardan en PostgreSQL. La base almacena rutas relativas y la capa de almacenamiento de objetos (disco local o Cloudflare R2, según `STORAGE_BACKEND`) usa estas claves:

| Contenido | Clave en el almacenamiento | Columna en la base |
|---|---|---|
| Documentos | `documents/{user_id}/{document_id}.{ext}` | `documents.file_path` |
| Vistas previas PDF de documentos de oficina | `document_previews/{user_id}/{document_id}.pdf` | Ninguna |
| Comprobantes | `invoices/{user_id}/{invoice_id}.{ext}` | `invoices.file_path` |
| Logo y hoja membretada | `business_assets/{user_id}/...` | `business_profiles.logo_path`, `letterhead_path` |

Los archivos adjuntos al chat, los documentos generados por Sia y las vistas previas de diapositivas se guardan temporalmente en `/tmp` del contenedor y no tienen tabla asociada. El PDF de una preliminar de factura tampoco se guarda en el almacenamiento: su copia para la descarga desde el chat es temporal y, cuando expira, se dibuja de nuevo desde `preliminares_factura.entrada`. Los detalles están en [Documentación técnica del backend](06-backend.md).

## 13. Limitaciones del modelo

- `buses.placa` y `buses.alias` son únicos en toda la base y no por usuario: dos usuarios no pueden registrar la misma placa o el mismo alias.
- El sueldo del chofer no tiene historial de vigencia: un cambio en `sueldo_diario` o `monto_por_viaje` afecta también el recálculo de semanas anteriores.
- No existen restricciones en la base que impidan tarifas solapadas ni que validen la suma de partes de un gasto compartido.
- La liquidación del chofer no se persiste; no hay registro de semanas pagadas.
- Los borrados de buses pueden dejar gastos sin atribución, como se detalla en la sección 9.9.

Las decisiones de diseño asociadas y el trabajo futuro se discuten en [Decisiones técnicas, limitaciones y trabajo futuro](14-decisiones-y-limitaciones.md). Los términos del dominio se definen en el [Glosario](15-glosario.md).
