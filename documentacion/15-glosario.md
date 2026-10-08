# Glosario

**Proyecto:** BovApp, sistema de gestión de flota de buses con asistente de voz
**Autor:** Fabricio Obando Gamboa
**Versión del documento:** 1.0, septiembre de 2026

---

## 1. Propósito y alcance

Este glosario reúne los términos que aparecen en el resto de la documentación, en la interfaz y en el código de BovApp. Se divide en dos ámbitos:

- **Dominio:** conceptos del negocio de transporte y de su contabilidad (tarifa, día trabajado, gasto compartido, liquidación del chofer) y términos tributarios y vehiculares propios del contexto peruano (RUC, serie y número, SOAT, revisión técnica).
- **Técnico:** conceptos de arquitectura, inteligencia artificial, seguridad, infraestructura y clientes que el proyecto usa con un significado concreto (Sia, modo rápido, dry run, tool calling, reconciliación, preview, entre otros).

Cada entrada ofrece una definición breve y, cuando corresponde, indica dónde aparece en el sistema (archivo, endpoint, tabla o pantalla). El glosario no sustituye a los documentos temáticos: cuando un concepto se desarrolla en otro documento, la entrada lo enlaza.

## 2. Convenciones

- Las entradas se ordenan alfabéticamente sin considerar tildes ni mayúsculas.
- Los términos se escriben en español; se conservan en inglés los que así se usan en el código o en la práctica habitual de la industria (dry run, tool calling, WebSocket, preview).
- Cada entrada se marca con su ámbito: *Dominio*, *Técnico* o *Dominio y técnico* cuando el término pertenece a ambos.
- El texto en `monoespaciado` corresponde a identificadores reales del código: campos, valores de enumeración, funciones, constantes y rutas de la API.
- Los enlaces al código son relativos a la carpeta `documentacion/`. Los enlaces a la aplicación Android apuntan a la carpeta `Bovapp/`, que no forma parte del repositorio git; esos enlaces solo funcionan en la copia local del proyecto.
- Los montos se expresan en soles (S/).
- La mención "Véase también" remite a otras entradas de este mismo glosario.

## 3. Siglas y abreviaturas

| Sigla | Significado | Uso en BovApp |
|---|---|---|
| API | Application Programming Interface | Interfaz HTTP y WebSocket del backend, bajo el prefijo `/api` |
| CCI | Código de Cuenta Interbancario | Campo `cci` del perfil del negocio |
| CITV | Centro de Inspección Técnica Vehicular | Entidad que emite el certificado de revisión técnica |
| CSP | Content Security Policy | Cabecera del visor público de presentaciones |
| CSRF | Cross-Site Request Forgery | Protección de las peticiones de escritura de la web |
| DNI | Documento Nacional de Identidad | Campo `rep_dni` del representante legal en el perfil del negocio |
| IGV | Impuesto General a las Ventas | 18 % del valor de venta en las preliminares de factura |
| JWT | JSON Web Token | Tokens de sesión (access y refresh) |
| LLM | Large Language Model (modelo de lenguaje de gran tamaño) | Modelos de OpenAI y DeepSeek usados por Sia |
| MVVM | Model-View-ViewModel | Patrón de la capa de interfaz de la app Android |
| OCR | Optical Character Recognition (reconocimiento óptico de caracteres) | Lectura automática de comprobantes y documentos escaneados |
| ORM | Object-Relational Mapping | SQLAlchemy en el backend |
| PCM | Pulse-Code Modulation | Formato del audio que se envía al STT (16 kHz, mono, 16 bits) |
| PEN | Código ISO 4217 del sol peruano | Moneda por defecto de las facturas (`moneda = "PEN"`) |
| RT | Revisión técnica | Documento vehicular con fecha de vencimiento |
| RUC | Registro Único de Contribuyentes | Identificador tributario de 11 dígitos |
| SEE | Sistema de Emisión Electrónica | En la forma SEE-SOL, el sistema de SUNAT con el que el negocio emite sus facturas desde el portal; el formato `factura_sunat` de las preliminares reproduce su representación impresa |
| SOAT | Seguro Obligatorio de Accidentes de Tránsito | Documento vehicular con fecha de vencimiento; categoría de gasto `soat_seguro` |
| SOL | SUNAT Operaciones en Línea | Portal de SUNAT donde el negocio emite sus facturas; el formato `preliminar_sunat` reproduce su pantalla de preliminar |
| SPA | Single-Page Application | Arquitectura del frontend web |
| SPOT | Sistema de Pago de Obligaciones Tributarias | Sistema de detracciones; el código de las preliminares lo cita en la leyenda de la detracción |
| STT | Speech-to-Text (voz a texto) | Transcripción de la voz del usuario |
| SUNAT | Superintendencia Nacional de Aduanas y de Administración Tributaria | Autoridad tributaria del Perú; define el formato de los comprobantes electrónicos |
| TTS | Text-to-Speech (texto a voz) | Voz sintetizada de Sia |
| UBL | Universal Business Language | Estándar XML de los comprobantes electrónicos de SUNAT (versión 2.1) |
| VAD | Voice Activity Detection (detección de actividad de voz) | Criterio de corte de frases en el STT en tiempo real |
| WS | WebSocket | Canales `/api/chat/ws` y `/api/stt/ws` |

## 4. Términos

Índice: [A](#a) | [B](#b) | [C](#c) | [D](#d) | [E](#e) | [F](#f) | [G](#g) | [H](#h) | [I](#i) | [J](#j) | [K](#k) | [L](#l) | [M](#m) | [N](#n) | [O](#o) | [P](#p) | [R](#r) | [S](#s) | [T](#t) | [U](#u) | [V](#v) | [W](#w)

## A

### Access token

*Técnico.* Token JWT de corta duración que identifica al usuario en cada petición. Lleva el claim `kind="access"` y vence a los 480 minutos, es decir, 8 horas (`auth_access_token_minutes`). En la web viaja en la cookie httpOnly `bov_access`; en Android, en la cabecera `Authorization: Bearer`.

Dónde aparece: [security.py](../Backend/src/bovapp/services/security.py), [config.py](../Backend/src/bovapp/config.py). Véase también: Refresh token, JWT.

### Adelanto de sueldo

*Dominio.* Dinero que se entrega al chofer de un bus a cuenta de su pago semanal. Se registra como un gasto con la categoría `adelanto_sueldo`, distinta de `sueldo` (que puede corresponder a otras personas, por ejemplo el contador), para que la liquidación semanal descuente solo estos montos. La liquidación considera únicamente los adelantos asignados directamente al bus (alcance `un_bus`) cuya fecha cae entre el lunes y el sábado de la semana.

Dónde aparece: `ExpenseCategory.ADELANTO_SUELDO` en [expense.py](../Backend/src/bovapp/models/expense.py); cálculo en [payroll.py](../Backend/src/bovapp/services/payroll.py). Véase también: Liquidación semanal del chofer.

### Adjunto del chat

*Técnico.* Archivo que el usuario adjunta en una conversación con Sia para que el modelo lo lea: PDF, DOCX, PPTX, XLSX, XLSM, XLS, XML o imagen. Se guarda de forma temporal en `/tmp/bovapp_uploads` durante 1 hora (`TTL_SECONDS`), con un límite de 10 MB, y Sia lo consulta con la tool `analyze_uploaded_pdf`, que recurre al modelo de visión para imágenes y PDF escaneados. El endpoint `POST /api/uploads/pdf` conserva ese nombre por compatibilidad histórica, aunque acepta todos los tipos mencionados.

Dónde aparece: [pdf_uploads.py](../Backend/src/bovapp/services/pdf_uploads.py), [uploads.py](../Backend/src/bovapp/api/uploads.py). Véase también: Vision, Archivos temporales.

### Agente

*Técnico.* Componente que ejecuta el ciclo de tool calling de Sia. Envía al LLM el prompt de sistema, el historial reciente (hasta 30 mensajes, `MAX_HISTORY_MESSAGES`) y la instrucción; ejecuta las tools que el modelo solicita, le devuelve los resultados y repite hasta obtener una respuesta en texto, con un máximo de 12 rondas (`MAX_ITERATIONS`). En el chat web utiliza DeepSeek; en el modo rápido de voz, OpenAI `gpt-5-mini`.

Dónde aparece: `run_agent` en [agent.py](../Backend/src/bovapp/services/agent.py). Detalle en [Asistente Sia](08-asistente-sia.md). Véase también: Tool calling, Pipeline de chat.

### Aislamiento por usuario

*Técnico.* Regla por la cual cada usuario solo ve y modifica sus propios datos. Las tablas principales tienen la columna `user_id`; las tablas puente (`expense_buses`, `document_buses`) y los mensajes heredan el dueño de su registro padre. Cada endpoint y cada tool filtran por el usuario autenticado y, ante un recurso ajeno, la API responde 404 sin revelar si existe. Excepciones conocidas: la placa y el alias del bus son únicos a nivel global, no por usuario, y los adjuntos temporales del chat (`/api/uploads` y la tool `analyze_uploaded_pdf`) no registran propietario, de modo que el acceso depende solo de conocer su identificador aleatorio.

Dónde aparece: dependencias de [auth.py (servicio)](../Backend/src/bovapp/services/auth.py) y routers de `Backend/src/bovapp/api/`.

### Alcance de un documento

*Dominio.* Indica a qué se aplica un documento de la biblioteca (`DocumentScope`): `general` (del negocio, valor por defecto), `un_bus`, `varios_buses` o `todos_los_buses`. A diferencia de los gastos, los documentos no se reparten en montos: solo se asocian a los buses. Con `un_bus` la asociación se guarda en la columna `bus_id` del propio documento; con `varios_buses` y `todos_los_buses`, en la tabla `document_buses`. En Android el valor `general` se muestra como "Del negocio".

Dónde aparece: [document.py (modelo)](../Backend/src/bovapp/models/document.py). Véase también: Alcance de un gasto.

### Alcance de un gasto

*Dominio.* Indica a qué se atribuye un gasto (`ExpenseScope`). Tiene cuatro valores, que la web muestra como "Un bus", "Varios buses", "Todos los buses" y "Extracurricular":

| Valor | Significado |
|---|---|
| `un_bus` | El gasto pertenece a un solo bus y se le descuenta completo. |
| `varios_buses` | Se reparte entre algunos buses; cada uno recibe su parte. |
| `todos_los_buses` | Se reparte entre todos los buses existentes al momento de registrarlo (fotografía fija de la flota). |
| `extracurricular` | Gasto del negocio sin bus; solo cuenta en el total del negocio. |

Dónde aparece: [expense.py](../Backend/src/bovapp/models/expense.py), [shared.tsx (gastos)](../Frontend/src/components/gastos/shared.tsx). Véase también: Gasto compartido, Extracurricular.

### Alembic

*Técnico.* Herramienta de migraciones de esquema para SQLAlchemy. El proyecto tiene 21 migraciones lineales en `Backend/alembic/versions/`; el contenedor ejecuta `alembic upgrade head` al arrancar.

Dónde aparece: [entrypoint.sh](../Backend/entrypoint.sh). Detalle en [Modelo de datos](05-modelo-de-datos.md) y [Despliegue y operación](12-despliegue-y-operacion.md).

### Alias

*Dominio.* Nombre corto con el que el dueño identifica a cada bus en la conversación diaria. Es un texto de hasta 20 caracteres, único, que Sia usa para resolver a qué bus se refiere un comando (por ejemplo, con el parámetro `bus_alias` de las tools). En la voz, el modelo compara el alias transcrito con la flota inyectada en el prompt, porque el STT puede deformar los nombres.

Dónde aparece: campo `alias` en [bus.py](../Backend/src/bovapp/models/bus.py). Véase también: Bus, Placa, Flota.

### Almacenamiento de objetos

*Técnico.* Abstracción que guarda los archivos persistentes (facturas, documentos, previews de Office, logo y hoja membretada) mediante claves del tipo `invoices/{user_id}/{id}.{ext}`. Tiene dos implementaciones, seleccionadas con la variable `STORAGE_BACKEND`: `local` (disco, base por defecto `/app/data`) y `r2` (Cloudflare R2, compatible con S3). Los clientes nunca acceden directamente al almacenamiento: los archivos se sirven a través de la API.

Dónde aparece: [object_storage.py](../Backend/src/bovapp/services/object_storage.py), [config.py](../Backend/src/bovapp/config.py). Véase también: Cloudflare R2.

### Archivos temporales

*Técnico.* Archivos que el backend guarda en el disco efímero del contenedor (`/tmp`) y que se pierden en cada redespliegue: adjuntos del chat (`/tmp/bovapp_uploads`, 1 hora), documentos generados por Sia (`/tmp/bovapp_generated`, 24 horas) y previews de presentaciones (`/tmp/bovapp_slide_previews`, 24 horas). Los previews de presentaciones se pueden reconstruir desde la base de datos; los adjuntos y los documentos generados, no.

Dónde aparece: [pdf_uploads.py](../Backend/src/bovapp/services/pdf_uploads.py), [generated_docs.py](../Backend/src/bovapp/services/generated_docs.py), [slide_previews.py](../Backend/src/bovapp/services/slide_previews.py).

### Aviso

*Dominio y técnico.* Notificación interna que el sistema genera cuando un documento de la biblioteca está por vencer o ya venció. Hay dos tipos (`NotificationKind`): `document_expiring_soon`, cuando faltan 45 días o menos (`EXPIRING_SOON_WINDOW_DAYS`), con severidad `warn`; y `document_expired`, con severidad `error`. El usuario puede marcarlo como visto o descartarlo; descartar no borra el registro, sino que lo archiva con `dismissed_at`. La web muestra estos avisos en la página "Notificaciones" y Android en la opción "Avisos" de la pestaña "Más". No se encontró en el código un mecanismo de notificaciones push: los clientes consultan los avisos por HTTP.

Dónde aparece: [notification.py](../Backend/src/bovapp/models/notification.py), [notifications.py (API)](../Backend/src/bovapp/api/notifications.py). Véase también: Reconciliación de avisos, Vencimiento.

## B

### bcrypt

*Técnico.* Algoritmo de hash de contraseñas. El backend lo usa a través de passlib con un factor de costo 12 (`bcrypt__rounds=12`); la contraseña se trunca explícitamente a 72 bytes, el límite del algoritmo.

Dónde aparece: [security.py](../Backend/src/bovapp/services/security.py).

### Bearer

*Técnico.* Esquema de autorización en el que el cliente envía el token en la cabecera `Authorization: Bearer <jwt>`. Es el mecanismo de la app Android. Las peticiones autenticadas con Bearer no requieren token CSRF, porque el navegador no las adjunta de forma automática como a las cookies.

Dónde aparece: [auth.py (servicio)](../Backend/src/bovapp/services/auth.py); en Android, `AuthInterceptor` y [TokenAuthenticator.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/auth/TokenAuthenticator.kt). Véase también: CSRF, Cookie de sesión.

### Biblioteca de documentos

*Dominio.* Módulo "Documentos" donde el usuario guarda archivos del negocio y de los buses (SOAT, revisión técnica, licencias, contratos) organizados en carpetas, con fecha de vencimiento y buses asociados. Su API está bajo `/api/library`; no debe confundirse con `/api/documents`, que corresponde a los documentos generados por Sia.

Dónde aparece: [library.py](../Backend/src/bovapp/api/library.py), [document.py (modelo)](../Backend/src/bovapp/models/document.py); página `/documents` en la web. Véase también: Documento, Carpeta, Documento generado.

### Bootstrap del administrador

*Técnico.* Procedimiento de arranque que crea o promueve al primer superadministrador cuando están definidas las variables `BOOTSTRAP_ADMIN_EMAIL` y `BOOTSTRAP_ADMIN_PASSWORD` y todavía no existe ningún usuario con `is_superadmin = true`. Tras el primer inicio de sesión se recomienda retirar la contraseña del archivo de entorno.

Dónde aparece: función `lifespan` de [main.py](../Backend/src/bovapp/main.py). Véase también: Superadmin.

### Borrador de factura

*Dominio y técnico.* Factura recién subida que aún no se guarda (`guardada = False`): el OCR ya se ejecutó y sus datos se muestran para revisión, pero no aparece en el listado. Pasa a archivada cuando el usuario la guarda o la registra como gasto o ingreso. Los borradores con más de 6 horas (`invoice_draft_ttl_hours`) se eliminan mediante una tarea que corre cada 60 minutos. En Android, la pantalla "Facturas" y "Mis escaneos" suben con `archive=true`, de modo que esas facturas nacen archivadas; la factura adjuntada desde la pantalla de voz se sube sin ese parámetro y sigue el flujo de borrador.

Dónde aparece: [invoice.py](../Backend/src/bovapp/models/invoice.py), `cleanup_orphan_invoice_drafts` en [invoices.py (servicio)](../Backend/src/bovapp/services/invoices.py). Véase también: Factura.

### Bus

*Dominio.* Unidad de la flota. Se identifica por su placa y su alias (ambos únicos) y guarda además modelo, color de identificación (`#RRGGBB`, asignado automáticamente de una paleta de 8 colores si no se indica), `sueldo_diario` y `monto_por_viaje` del chofer. Al eliminar un bus se eliminan en cascada sus tarifas, registros diarios, ingresos extra, partes de gastos compartidos, tarifas y notas del mes y asociaciones con documentos (`document_buses`). Los gastos de un solo bus, las facturas y los documentos que apuntan al bus por su columna `bus_id` no se borran: esa columna queda en nulo (`ondelete="SET NULL"`).

Dónde aparece: [bus.py](../Backend/src/bovapp/models/bus.py), [buses.py](../Backend/src/bovapp/api/buses.py). Véase también: Alias, Placa, Flota.

## C

### Caja chica

*Dominio.* Reserva de efectivo recomendada para cubrir los gastos de los próximos meses. Se calcula como el gasto mensual promedio de los últimos meses completos (`lookback`, 6 por defecto) multiplicado por los meses que se desea cubrir (`months_to_cover`, 3 por defecto). La web la presenta como "Reserva de caja chica".

Dónde aparece: `GET /api/dashboard/caja-chica` en [dashboard.py](../Backend/src/bovapp/api/dashboard.py), [CajaChicaWidget.tsx](../Frontend/src/components/dashboard/CajaChicaWidget.tsx).

### Calendario

*Dominio.* Vista mensual de un bus que muestra, para cada día, si trabajó, la tarifa efectiva, las notas y los movimientos, junto con los totales del mes. Es la página inicial de la web (la ruta `/` redirige a `/calendar`) y una de las pestañas de la app Android.

Dónde aparece: `GET /api/calendar` en [calendar.py](../Backend/src/bovapp/api/calendar.py). Véase también: Día trabajado, no trabajado y sin registro; Día de relleno.

### Cambio de tarifa por rango

*Dominio y técnico.* Operación que fija un nuevo valor de tarifa para un rango de fechas `[fecha_inicio, fecha_fin]`, con `fecha_fin` nula para un rango indefinido (internamente se usa `INFINITY = 2100-12-31`). Recorta, divide o elimina las tarifas que se solapan con el rango, reasigna la tarifa aplicada de los días registrados dentro del rango y actualiza la tarifa del mes de los meses cubiertos por completo. Con `preserve_day_overrides = true` (valor por defecto) conserva las tarifas de un solo día.

Dónde aparece: `POST /api/tarifas/change` en [tarifas.py](../Backend/src/bovapp/api/tarifas.py); tool `change_tarifa`. Véase también: Tarifa, Override de día, Tarifa aplicada.

### Carpeta

*Dominio.* Contenedor de documentos en la biblioteca (`Folder`). Las carpetas forman un árbol mediante `parent_folder_id`. Si se crea o mueve una carpeta con un nombre ya usado en el mismo nivel, el sistema la renombra automáticamente con el formato "Nombre (1)", "Nombre (2)", etc.

Dónde aparece: [document.py (modelo)](../Backend/src/bovapp/models/document.py), [library.py](../Backend/src/bovapp/api/library.py).

### Categoría de gasto

*Dominio.* Clasificación de un gasto (`ExpenseCategory`) con nueve valores: `llantas`, `combustible`, `sueldo`, `adelanto_sueldo`, `mantenimiento`, `repuestos`, `soat_seguro`, `peaje` y `otro` (valor por defecto). Cuando Sia registra un gasto, normaliza sinónimos (por ejemplo, "gasolina" o "grifo" se convierten en `combustible`) y asigna `otro` a lo que no reconoce.

Dónde aparece: [expense.py](../Backend/src/bovapp/models/expense.py), [tool_schemas.py](../Backend/src/bovapp/services/tool_schemas.py), [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py).

### Chitchat

*Técnico.* Tipo de mensaje que el clasificador de intención identifica como saludo o charla casual. El clasificador lo responde directamente, sin invocar al agente ni ejecutar tools. El otro tipo posible es `execute`.

Dónde aparece: [intent.py](../Backend/src/bovapp/services/intent.py). Véase también: Intent classifier.

### Cliente de facturación

*Dominio y técnico.* Empresa a la que el usuario le emite preliminares y facturas (modelo `ClienteFacturacion`, tabla `facturacion_clientes`). Guarda su RUC (único por usuario), razón social y dirección, y sus condiciones por defecto: el plazo de pago (`dias_credito`; sin valor, la cuota vence el mismo día del mes siguiente), un plazo propio opcional para los viajes internos y el modo de detracción (`auto`, `si` o `no`). Sia lo crea si recibe su RUC, razón social y dirección.

Dónde aparece: [preliminar.py (modelo)](../Backend/src/bovapp/models/preliminar.py), `/api/preliminares/clientes` en [preliminares.py (API)](../Backend/src/bovapp/api/preliminares.py). Véase también: Preliminar de factura, Detracción.

### Cloudflare R2

*Técnico.* Servicio de almacenamiento de objetos compatible con S3. Es la implementación `r2` del almacenamiento de objetos; según los comentarios de la configuración, es la opción prevista para producción, mientras que el disco local se usa en desarrollo.

Dónde aparece: [object_storage.py](../Backend/src/bovapp/services/object_storage.py), [config.py](../Backend/src/bovapp/config.py). Véase también: Almacenamiento de objetos.

### Comprobante de pago

*Dominio.* Documento tributario que respalda una compra o una venta, como una factura, una boleta o una nota de crédito o débito. En BovApp todos se gestionan en el módulo "Facturas" (modelo `Invoice`), que acepta fotografías, PDF y XML electrónicos de SUNAT.

Dónde aparece: [invoice.py](../Backend/src/bovapp/models/invoice.py). Véase también: Factura, Serie y número, UBL 2.1.

### Confirmación de voz

*Técnico.* Paso en el que una escritura propuesta por voz se ejecuta de verdad. Cuando el usuario toca "Listo", la app Android envía a `POST /api/voice/confirm` el nombre de la tool y los mismos argumentos del preview (posiblemente editados por el usuario); el backend acepta solo las tools que admiten dry run y las ejecuta sin pasar por el LLM.

Dónde aparece: [voice.py](../Backend/src/bovapp/api/voice.py), [VoiceRecorderViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/voice/VoiceRecorderViewModel.kt). Véase también: Dry run, Listo, Preview.

### Conversación

*Técnico.* Hilo de mensajes entre el usuario y Sia (tablas `conversations` y `messages`). El chat web y la voz de Android comparten el mismo modelo. Cada mensaje del asistente guarda en `tool_calls` las tools ejecutadas con sus argumentos y resultados. La app Android reutiliza la misma conversación de voz y la reinicia tras 6 horas sin uso.

Dónde aparece: [conversation.py](../Backend/src/bovapp/models/conversation.py), [conversations.py](../Backend/src/bovapp/api/conversations.py), [VoiceConversationStore.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/voice/VoiceConversationStore.kt).

### Cookie de sesión

*Técnico.* Mecanismo de sesión de la web. El backend emite tres cookies: `bov_access` y `bov_refresh`, marcadas como httpOnly (no accesibles desde JavaScript), y `bov_csrf`, legible por el frontend para la protección CSRF. La política SameSite por defecto es `lax`.

Dónde aparece: [security.py](../Backend/src/bovapp/services/security.py), [auth.py (API)](../Backend/src/bovapp/api/auth.py). Véase también: CSRF, Access token, Refresh token.

### Correlativo de preliminar

*Técnico.* Número interno de cada preliminar de factura, consecutivo por usuario y que nunca se reutiliza (`numero` en la tabla `preliminares_factura`, mostrado como "P-0001"). No es la serie y número de la factura de SUNAT. En el formato `preliminar_sunat` no se imprime: va en los metadatos del PDF y en el nombre del archivo; en el formato `factura_sunat` se imprime como "N° P-0001".

Dónde aparece: [preliminares_bovapp.py](../Backend/src/bovapp/services/preliminares_bovapp.py). Véase también: Preliminar de factura, Serie y número.

### Corto-circuito

*Técnico.* Optimización del modo rápido. Si en una ronda todas las tools solicitadas son escrituras con dry run y todos sus previews son válidos, el agente no hace otra llamada al LLM para redactar la respuesta: tras la verificación de completitud, arma un texto determinista con una frase por acción, terminado en "Toca Listo para guardar.". Si en la ronda hay una consulta o algún preview falla, el ciclo normal continúa.

Dónde aparece: `_is_confirmable_round` y `_synthesize_quick_confirmation` en [agent.py](../Backend/src/bovapp/services/agent.py). Véase también: Modo rápido, Dry run.

### CSRF

*Técnico.* Ataque en el que un sitio ajeno induce al navegador a enviar una petición autenticada. La web se protege con el patrón de doble envío: el token (`secrets.token_urlsafe(32)`) viaja en la cookie `bov_csrf` y debe repetirse en la cabecera `X-CSRF-Token`; ambos se comparan en tiempo constante. La dependencia `require_csrf` se aplica a las rutas de escritura y omite las peticiones autenticadas con Bearer.

Dónde aparece: [security.py](../Backend/src/bovapp/services/security.py), `require_csrf` en [auth.py (servicio)](../Backend/src/bovapp/services/auth.py).

## D

### DeepSeek

*Técnico.* Proveedor de LLM con una API compatible con la de OpenAI. Con el modelo configurado por defecto (`deepseek-v4-pro`), impulsa el agente del chat web y la extracción automática de fechas de vencimiento.

Dónde aparece: `deepseek_client` en [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py), `deepseek_model` en [config.py](../Backend/src/bovapp/config.py). Véase también: LLM, OpenAI.

### Design system

*Técnico.* Conjunto de reglas visuales y componentes de referencia del proyecto, ubicado en `Frontend/template/`: paleta con azul petróleo (`#14525E`) como color principal, iconos Lucide, tono en segunda persona con "tú" y prohibición de emojis. La implementación web tiene sus propios tokens ([tokens.css](../Frontend/src/styles/tokens.css)), que conservan el azul petróleo pero difieren de la plantilla en otros aspectos, como la tipografía (Inter en la web, Manrope en la plantilla).

Dónde aparece: [README del design system](../Frontend/template/README.md). Detalle en [Frontend web](09-frontend-web.md).

### Detracción

*Dominio.* Parte del importe de una factura que el cliente deposita en la cuenta del emisor en el Banco de la Nación, dentro del sistema SPOT. Para el servicio de transporte de personas (código 026) es el 10 % del importe total y aplica cuando ese importe supera S/ 700. En las preliminares de factura el código la calcula a céntimos y el modo depende del cliente: `auto` (según el umbral), `si` (siempre) o `no` (nunca). El neto pendiente de pago es el importe total menos la detracción.

Dónde aparece: [calculo.py](../Backend/src/bovapp/services/preliminares/calculo.py), [modelo.py](../Backend/src/bovapp/services/preliminares/modelo.py). Véase también: Preliminar de factura, Cliente de facturación.

### Día de relleno

*Dominio.* Día del mes anterior o del siguiente que completa la cuadrícula de lunes a domingo del calendario. Se muestra con indicadores (si trabajó, si tiene gastos de combustible o de sueldo), pero no suma a los totales del mes visible. En la API se llama `overflow_days`.

Dónde aparece: [calendar.py](../Backend/src/bovapp/api/calendar.py), [calendar.py (schema)](../Backend/src/bovapp/schemas/calendar.py).

### Día trabajado, no trabajado y sin registro

*Dominio.* Los tres estados posibles de un bus en una fecha. Un registro diario (`DailyRecord`) con `trabajado = true` indica que el bus trabajó; con `trabajado = false`, que no trabajó; la ausencia de registro indica "sin registro". Existe como máximo un registro por bus y fecha (restricción `uq_daily_record_bus_fecha`). La interfaz reserva el verde para trabajado, el rojo para no trabajado y un tono neutro para sin registro.

Dónde aparece: [daily_record.py](../Backend/src/bovapp/models/daily_record.py), [records.py](../Backend/src/bovapp/api/records.py); tool `mark_day`. Véase también: Tarifa aplicada, Pérdida potencial.

### Docker

*Técnico.* Plataforma de contenedores. El backend se empaqueta con `Backend/Dockerfile`, que instala además Chromium para Playwright y LibreOffice; `docker-compose.yml` levanta el entorno local (API, PostgreSQL y Redis).

Dónde aparece: [Dockerfile](../Backend/Dockerfile), [docker-compose.yml](../docker-compose.yml). Detalle en [Despliegue y operación](12-despliegue-y-operacion.md).

### Documento

*Dominio.* Archivo guardado en la biblioteca (`Document`) con nombre visible, descripción, carpeta, fecha de vencimiento opcional, alcance y buses asociados. Admite hasta 15 MB. El sistema guarda el texto extraído (PDF, DOCX, PPTX, hojas de cálculo y XML) para que Sia pueda leerlo y, para archivos de Office, genera un preview en PDF. Si el nombre ya existe en la misma carpeta, la API responde 409 (`name_conflict`) y el cliente elige entre renombrar automáticamente (`auto_rename`) o reemplazar (`replace`).

Dónde aparece: [document.py (modelo)](../Backend/src/bovapp/models/document.py), [library.py](../Backend/src/bovapp/api/library.py). Véase también: Biblioteca de documentos, Vencimiento, Preview.

### Documento de negocio

*Técnico.* Documento formal (contrato, carta, informe) que Sia redacta en Markdown y el sistema convierte a DOCX y PDF con la tool `generate_business_document`. Usa los datos del perfil del negocio y, si existe, la hoja membretada. Los datos que faltan se marcan en el texto como `[FALTANTE: ...]` para completarlos después.

Dónde aparece: [business_docs.py](../Backend/src/bovapp/services/business_docs.py). Véase también: Perfil del negocio, Hoja membretada.

### Documento generado

*Técnico.* Archivo (PDF, PPTX o DOCX) producido por Sia a partir de una presentación o de un documento de negocio. Se guarda de forma temporal durante 24 horas y se descarga con `GET /api/documents/{download_id}/download`.

Dónde aparece: [generated_docs.py](../Backend/src/bovapp/services/generated_docs.py), [documents.py (API)](../Backend/src/bovapp/api/documents.py). Véase también: Archivos temporales, Presentación.

### Dry run

*Técnico.* Ejecución en seco de una tool de escritura (en algunos documentos, *modo simulación*): valida los argumentos y devuelve el resultado previsto, marcado con `preview: true`, sin modificar la base de datos. Solo cuatro tools lo admiten (`_DRY_RUN_AWARE_TOOLS`): `register_expense`, `register_extra_income`, `mark_day` y `change_tarifa`. El modo rápido de voz ejecuta todas las tools con `dry_run=True`; las que no lo admiten (notas del día o del mes y eliminaciones) se ejecutan de forma real, comportamiento que se documenta como limitación en [Decisiones y limitaciones](14-decisiones-y-limitaciones.md).

Dónde aparece: `execute_tool` en [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py). Véase también: Preview, Confirmación de voz, Modo rápido.

### Duplicado

*Técnico.* El sistema detecta duplicados de tres formas:

- **Exacto en facturas:** antes del OCR se calcula el SHA-256 del archivo; si coincide con el de una factura archivada, no se crea una nueva y la respuesta incluye `duplicate_of` para que el cliente pregunte si desea subirla de todos modos.
- **Semántico en facturas:** después del OCR se buscan facturas anteriores con el mismo RUC del emisor, serie y número, o con el mismo hash; se informan como aviso (`possible_duplicates`) sin impedir el registro.
- **Por nombre en documentos:** un nombre repetido en la misma carpeta produce un conflicto (409). Al subir documentos no se comprueba el hash.

Dónde aparece: [invoices.py (API)](../Backend/src/bovapp/api/invoices.py), [library.py](../Backend/src/bovapp/api/library.py). Véase también: SHA-256.

## E

### ElevenLabs

*Técnico.* Proveedor de voz del sistema. Aporta el STT (modelos Scribe `scribe_v2_realtime` por WebSocket y `scribe_v2` por lotes) y el TTS (modelo `eleven_turbo_v2_5`, salida MP3). El backend se comunica con ElevenLabs sin SDK, mediante peticiones HTTP y WebSocket directas.

Dónde aparece: [stt.py](../Backend/src/bovapp/services/stt.py), [tts.py](../Backend/src/bovapp/services/tts.py). Véase también: STT, TTS.

### Emisor y receptor

*Dominio.* Partes de un comprobante: el emisor lo expide (quien vende) y el receptor lo recibe (quien compra). Cuando la lectura deja el tipo de factura como indeterminado (lo habitual en los XML), BovApp compara el RUC de ambas partes con el RUC del perfil del negocio: si el negocio es el emisor, la factura es un ingreso; si es el receptor, es un gasto. El modelo guarda solo los datos del emisor; el RUC del receptor se usa durante la lectura y no se persiste en una columna propia.

Dónde aparece: `_resolve_invoice_kind` en [invoices.py (API)](../Backend/src/bovapp/api/invoices.py); campos `emisor_ruc` y `emisor_razon_social` en [invoice.py](../Backend/src/bovapp/models/invoice.py). Véase también: RUC, Tipo de factura.

### EncryptedSharedPreferences

*Técnico.* Almacenamiento cifrado de Android (biblioteca AndroidX Security). La app guarda allí los tokens y los datos del último usuario, en el archivo `bovapp_secure_prefs`, con una clave maestra protegida por el Android Keystore. Ese archivo se excluye de las copias de seguridad.

Dónde aparece: [TokenStore.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/auth/TokenStore.kt). Detalle en [App Android](10-app-android.md).

### Extracción automática de vencimiento

*Técnico.* Proceso que detecta con un LLM (DeepSeek) la fecha de vencimiento de un documento que se subió sin ella. Si el PDF casi no tiene texto (menos de 25 caracteres), primero se transcriben con el modelo de visión sus 3 primeras páginas. La fecha solo se guarda si el modelo informa confianza `high` o `medium`, y mediante una actualización condicional que no sobrescribe una fecha puesta a mano mientras tanto. Se ejecuta tras cada subida y en el ciclo periódico de avisos, con un máximo de 10 documentos por usuario en cada pasada.

Dónde aparece: [document_expiry_extractor.py](../Backend/src/bovapp/services/document_expiry_extractor.py). Véase también: Vencimiento, SOAT, Revisión técnica.

### Extracurricular

*Dominio.* Alcance de un gasto que pertenece al negocio y no a un bus: trámites, gastos administrativos y otros egresos generales. Se registra sin bus ni partes y solo cuenta en el total del negocio, donde aparece como "gastos generales". Cuando Sia registra un gasto sin bus y sin indicar el alcance, lo clasifica como extracurricular (`_infer_scope`).

Dónde aparece: `ExpenseScope.EXTRACURRICULAR` en [expense.py](../Backend/src/bovapp/models/expense.py); `_infer_scope` en [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py). Véase también: Alcance de un gasto, Gastos generales.

## F

### Factura

*Dominio y técnico.* En BovApp, cualquier comprobante subido al módulo "Facturas" (modelo `Invoice`, tabla `invoices`). Guarda el archivo original (imagen, PDF o XML, hasta 15 MB), los datos extraídos por OCR (emisor, RUC, serie, número, fecha, monto, moneda, ítems), su tipo, su estado (borrador o archivada) y, opcionalmente, el gasto o ingreso extra al que respalda. Un movimiento tiene como máximo una factura vinculada; la regla la valida la API (no existe una restricción única en la base de datos).

Dónde aparece: [invoice.py](../Backend/src/bovapp/models/invoice.py), [invoices.py (API)](../Backend/src/bovapp/api/invoices.py), [invoices.py (servicio)](../Backend/src/bovapp/services/invoices.py). Véase también: Comprobante de pago, Borrador de factura, Registrar una factura como gasto o ingreso.

### Fase

*Técnico.* Numeración de las etapas de desarrollo que aparece en los comentarios del código, por ejemplo "Fase 6" (OCR de facturas), "Fase 9" (gastos compartidos), "Fase 15" (compartir presentaciones) y "Fase 16" (almacenamiento de objetos). No es un concepto del sistema en ejecución; sirve para rastrear el origen de una funcionalidad.

Dónde aparece: comentarios en `Backend/src/bovapp/` y `Frontend/src/`. Detalle en [Decisiones y limitaciones](14-decisiones-y-limitaciones.md).

### FastAPI

*Técnico.* Framework web asíncrono de Python sobre el que está construido el backend (aplicación "BovApp API", versión 0.1.0). Todos los routers se registran bajo el prefijo `/api` y las validaciones de entrada y salida usan Pydantic.

Dónde aparece: [main.py](../Backend/src/bovapp/main.py). Detalle en [Backend](06-backend.md) y [Stack tecnológico](02-stack-tecnologico.md).

### Flota

*Dominio.* Conjunto de buses de un usuario. En el modo rápido, el backend inserta la flota en el prompt del agente (alias, identificador y placa de cada bus) para que el modelo resuelva los buses sin una ronda adicional de consulta.

Dónde aparece: `_fleet_context` en [agent.py](../Backend/src/bovapp/services/agent.py). Véase también: Alias, Modo rápido.

### Formatter

*Técnico.* Última etapa del pipeline del chat web: una llamada a OpenAI que reescribe la salida del agente en lenguaje natural, considerando el pedido original y un resumen de las tools ejecutadas. El modo rápido no la usa.

Dónde aparece: `humanize_response` en [formatter.py](../Backend/src/bovapp/services/formatter.py). Véase también: Pipeline de chat.

### Funcionamiento sin señal

*Técnico.* Conjunto de comportamientos de la app Android para operar con conectividad deficiente: si la validación de la sesión (`/api/auth/me`) no responde en 3 segundos, la app entra con el último usuario guardado; conserva una copia local de los metadatos de la biblioteca (`library_offline.json`) y de los archivos ya abiertos; y deja en cola los escaneos para subirlos cuando vuelva la conexión.

Dónde aparece: [AuthRepository.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/auth/AuthRepository.kt), `LibraryOfflineCache` en [DocumentsViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/library/DocumentsViewModel.kt), [RemoteFiles.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/files/RemoteFiles.kt) (copia en `cacheDir/remote_files/`), [ScanUploader.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/scan/ScanUploader.kt). Véase también: Mis escaneos.

## G

### Ganancia bruta

*Dominio.* Ingresos de un período: la suma de las tarifas de los días trabajados más los ingresos extra. En la API aparece como `ganancia_bruta` (resumen) y `ganancia_bruta_total` (calendario).

Dónde aparece: [dashboard.py](../Backend/src/bovapp/api/dashboard.py), [calendar.py](../Backend/src/bovapp/api/calendar.py). Detalle de las fórmulas en [Modelo de datos](05-modelo-de-datos.md). Véase también: Ganancia líquida.

### Ganancia líquida

*Dominio.* Resultado neto de un período: ganancia bruta menos el total de gastos. En la API se llama `ganancia_liquida` y la web la muestra como "Ganancia líquida". Las plantillas de presentaciones usan en su lugar la variable `ganancia_neta`, que Sia completa; en la mayoría equivale a ingresos menos gastos, aunque la plantilla `flota/02_resumen_general` la describe como la ganancia que queda después de pagar al socio.

Dónde aparece: [dashboard.py](../Backend/src/bovapp/api/dashboard.py), [calendar.py](../Backend/src/bovapp/api/calendar.py).

### Gasto

*Dominio.* Egreso del negocio (`Expense`, tabla `expenses`) con fecha, descripción, monto total, categoría y alcance. Puede registrarse manualmente, por Sia o desde una factura; el campo `created_by` guarda el origen (`manual`, `chat` o `factura`).

Dónde aparece: [expense.py](../Backend/src/bovapp/models/expense.py), [expenses.py](../Backend/src/bovapp/api/expenses.py). Véase también: Categoría de gasto, Alcance de un gasto, Movimiento.

### Gasto compartido

*Dominio.* Gasto con alcance `varios_buses` o `todos_los_buses`. El monto total se reparte en partes por bus, guardadas en la tabla `expense_buses` (campo `monto_parte`); la suma de las partes debe coincidir con el total, regla que valida la aplicación. En los totales de cada bus solo se suma su parte, mientras que el total del negocio cuenta cada gasto una sola vez.

Dónde aparece: `ExpenseBus` en [expense.py](../Backend/src/bovapp/models/expense.py), [expense_queries.py](../Backend/src/bovapp/services/expense_queries.py). Véase también: Reparto equitativo, Alcance de un gasto.

### Gastos generales

*Dominio.* Suma de los gastos extracurriculares de un período. El resumen los informa por separado (`gastos_generales`) y solo cuando no se filtra por bus, porque no pertenecen a ninguno.

Dónde aparece: [dashboard.py](../Backend/src/bovapp/api/dashboard.py). Véase también: Extracurricular.

## H

### Hilt

*Técnico.* Framework de inyección de dependencias de Android, basado en Dagger. La app lo usa para proveer los repositorios, los clientes de red y los ViewModel (`@HiltAndroidApp`, `@HiltViewModel`, módulo `NetworkModule`).

Dónde aparece: [NetworkModule.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/di/NetworkModule.kt). Detalle en [App Android](10-app-android.md).

### Hoja membretada

*Dominio.* Plantilla con el membrete del negocio (PDF o DOCX, hasta 5 MB) que el usuario sube en "Mi empresa". El sistema la usa como base de los documentos de negocio generados por Sia.

Dónde aparece: campo `letterhead_path` del perfil del negocio; [business.py](../Backend/src/bovapp/api/business.py), [business_docs.py](../Backend/src/bovapp/services/business_docs.py). Véase también: Documento de negocio, Perfil del negocio.

### Hoy (fecha de referencia)

*Técnico.* El sistema calcula la fecha actual en la zona horaria `America/Lima` (`today_lima()`) y no en la del servidor, para que "hoy", "ayer" y "este mes" coincidan con la fecha del usuario. Esta fecha también se inserta en los prompts de Sia.

Dónde aparece: [timezone.py](../Backend/src/bovapp/services/timezone.py).

### humanize_for_voice

*Técnico.* Posprocesamiento determinista del texto de Sia para la voz: convierte tablas y listas en frases, expande abreviaturas (por ejemplo, "GL" como "galones") y elimina marcas de formato. Antes de sintetizar el audio, `numbers_to_spoken` convierte además montos, fechas y porcentajes en palabras.

Dónde aparece: [tts.py](../Backend/src/bovapp/services/tts.py). Véase también: TTS.

## I

### Informe anual

*Dominio.* Libro de Excel con macros (`.xlsm`) de un bus y un año, generado sobre la plantilla del dueño (`Backend/templates/reporte_template.xlsm`) con una hoja por mes. Para varios buses se entrega un ZIP. Cuando un día trabajado tiene una tarifa distinta de la tarifa base del mes, el sistema agrega filas de "Ajuste tarifa" para que las fórmulas originales de la plantilla den el resultado real sin modificarlas.

Dónde aparece: `GET /api/reports/download` y `GET /api/reports/download-zip` en [reports.py](../Backend/src/bovapp/api/reports.py); [excel_report.py](../Backend/src/bovapp/services/excel_report.py).

### Ingreso extra

*Dominio.* Ingreso de un bus distinto de la tarifa regular del día, por ejemplo una ruta adicional (`ExtraIncome`, tabla `extra_incomes`). Siempre está asociado a un bus. Cada viaje interno se registra como un ingreso extra.

Dónde aparece: [extra_income.py](../Backend/src/bovapp/models/extra_income.py), [extra_incomes.py](../Backend/src/bovapp/api/extra_incomes.py); tool `register_extra_income`. Véase también: Viaje interno, Movimiento.

### Insight

*Técnico.* Análisis breve en Markdown que un LLM de OpenAI genera sobre un resumen de datos del negocio. Hay tres tipos: análisis mensual (`monthly_analysis`), recomendaciones (`recommendations`) y pronóstico (`forecast`). Los resultados se guardan en caché en la tabla `dashboard_insight_cache` según el usuario, el tipo y un hash de los parámetros; el parámetro `force=true` los regenera.

Dónde aparece: [dashboard_insights.py](../Backend/src/bovapp/services/dashboard_insights.py), endpoints `/api/dashboard/insights/*` en [dashboard.py](../Backend/src/bovapp/api/dashboard.py).

### Intent classifier

*Técnico.* Clasificador de intención: primera etapa del pipeline del chat web. Una llamada a OpenAI decide si el mensaje es `chitchat` o `execute`, reformula la instrucción con las fechas resueltas y produce un acuse breve (por ejemplo, "Pensando…") que el cliente muestra mientras trabaja el agente. El modo rápido omite esta etapa.

Dónde aparece: `classify_intent` en [intent.py](../Backend/src/bovapp/services/intent.py). Véase también: Chitchat, Pipeline de chat.

## J

### Jetpack Compose

*Técnico.* Kit declarativo de interfaz de Android con el que está construida la app, junto con Material 3 y Navigation Compose.

Dónde aparece: [libs.versions.toml](../Bovapp/gradle/libs.versions.toml). Detalle en [App Android](10-app-android.md).

### Jinja2

*Técnico.* Motor de plantillas de Python. Las diapositivas de las presentaciones son plantillas Jinja2 (`.html.j2`) que el backend completa con los datos que entrega Sia.

Dónde aparece: `Backend/templates/slides/`, [documents.py (servicio)](../Backend/src/bovapp/services/documents.py). Véase también: Presentación, Manifest de plantillas.

### JWT

*Técnico.* JSON Web Token: token firmado que contiene afirmaciones (claims) sobre el usuario. BovApp los firma con HS256 y el secreto `AUTH_JWT_SECRET`, e incluye los claims `sub` (identificador del usuario), `kind` (`access` o `refresh`), `iat` y `exp`; el access token agrega `is_superadmin` y el refresh token, `remember_me`. No existe una lista de revocación en el servidor: cerrar sesión elimina los tokens del cliente.

Dónde aparece: [security.py](../Backend/src/bovapp/services/security.py). Véase también: Access token, Refresh token.

## K

### Kotlin

*Técnico.* Lenguaje de programación de la app Android.

Dónde aparece: `Bovapp/app/src/main/java/com/bova/Bovapp/`. Detalle en [App Android](10-app-android.md) y [Stack tecnológico](02-stack-tecnologico.md).

## L

### LibreOffice

*Técnico.* Suite ofimática que el contenedor del backend ejecuta sin interfaz gráfica (`soffice --headless`) para convertir documentos de Office a PDF, tanto para los previews de la biblioteca (con un tiempo máximo de 60 segundos) como para los documentos de negocio.

Dónde aparece: [document_previews.py](../Backend/src/bovapp/services/document_previews.py), [business_docs.py](../Backend/src/bovapp/services/business_docs.py), [Dockerfile](../Backend/Dockerfile).

### Link público de presentación

*Técnico.* Enlace de solo lectura (`/api/share/{token}`) que permite ver una presentación sin iniciar sesión. El token tiene 256 bits (`secrets.token_urlsafe(32)`), no expira y se puede revocar (`revoked_at`). El visor se sirve con cabeceras restrictivas (política de seguridad de contenido, `noindex`, `Cache-Control: no-store`) y cada diapositiva se carga en un iframe aislado. El contenido corresponde al momento en que Sia generó la presentación, no a datos en vivo.

Dónde aparece: [share.py](../Backend/src/bovapp/api/share.py), [shared_link.py](../Backend/src/bovapp/models/shared_link.py). Véase también: Presentación.

### Liquidación semanal del chofer

*Dominio.* Cálculo del pago al chofer de un bus por la semana de lunes a sábado que contiene una fecha dada:

`a_pagar = sueldo_diario × días trabajados + monto_por_viaje × viajes internos − adelantos`

Si el bus no tiene configurados los valores, se usan 90 soles por día y 15 soles por viaje; un valor 0 configurado es válido. Un domingo pertenece a la semana que acaba de cerrar. El resultado puede ser negativo y no se persiste: se calcula en cada consulta.

Dónde aparece: `GET /api/payroll/week` en [payroll.py (API)](../Backend/src/bovapp/api/payroll.py); [payroll.py (servicio)](../Backend/src/bovapp/services/payroll.py). Véase también: Adelanto de sueldo, Viaje interno, Sueldo diario, Monto por viaje.

### Listo

*Técnico.* Botón de la pantalla de voz de Android que confirma los previews propuestos por Sia. Al tocarlo, la app llama a `POST /api/voice/confirm` una vez por cada elemento, en secuencia; si uno falla, se detiene y retira de la tarjeta los que ya se guardaron, para que un segundo toque no los duplique. La confirmación determinista que arma el backend en el corto-circuito termina con la frase "Toca Listo para guardar.".

Dónde aparece: [VoiceScreen.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/screens/VoiceScreen.kt), [VoiceRecorderViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/voice/VoiceRecorderViewModel.kt). Véase también: Confirmación de voz, Tarjeta de confirmación.

### LLM

*Técnico.* Modelo de lenguaje de gran tamaño. BovApp usa modelos de OpenAI y DeepSeek a través de un único cliente (`LLMClient`) compatible con la API Chat Completions, que reintenta hasta 2 veces con espera exponencial (0,5 s y 1 s) ante errores de red y respuestas HTTP 429, 500, 502, 503 y 504; un tiempo de espera agotado se reintenta una sola vez.

Dónde aparece: [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py). Detalle en [Asistente Sia](08-asistente-sia.md). Véase también: OpenAI, DeepSeek, Reasoning effort.

### Localización por hash

*Técnico.* Consulta `GET /api/library/locate?sha256=...` que indica si un archivo, identificado por su SHA-256, está en Facturas o en Documentos. La app Android la usa para que la subida de escaneos sea idempotente y para reubicar archivos movidos desde otro cliente.

Dónde aparece: [library.py](../Backend/src/bovapp/api/library.py), [ScanUploader.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/scan/ScanUploader.kt). Véase también: SHA-256, Reclasificación.

## M

### Manifest de plantillas

*Técnico.* Archivo `Backend/templates/slides/manifest.json` que describe las 15 plantillas de diapositivas (agrupadas en `flota/` y `por_bus/`): identificador, propósito y variables esperadas. Funciona como contrato entre el LLM y el renderizador y se resume dentro del prompt del agente.

Dónde aparece: [manifest.json](../Backend/templates/slides/manifest.json), [prompts.py](../Backend/src/bovapp/services/prompts.py). Véase también: Presentación, Jinja2.

### Mis escaneos

*Técnico.* Gestor local de documentos escaneados de la app Android. Cada escaneo es un PDF guardado en el dispositivo (`filesDir/scans/`) con un tipo (`SIN_TIPO`, `FACTURA` o `DOCUMENTO`) y un estado de sincronización (`LOCAL`, `PENDING`, `UPLOADING`, `SYNCED` o `ERROR`). Los escaneos con tipo se suben solos a Facturas o a Documentos cuando hay conexión.

Dónde aparece: [ScanDoc.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/scan/ScanDoc.kt), [ScanUploader.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/scan/ScanUploader.kt). Véase también: ML Kit Document Scanner, Funcionamiento sin señal.

### ML Kit Document Scanner

*Técnico.* Escáner de documentos de Google distribuido con Google Play Services. La app Android lo invoca en modo completo (`SCANNER_MODE_FULL`), con importación desde la galería habilitada y resultado en PDF. Reemplazó a un escáner propio que fue eliminado del proyecto.

Dónde aparece: [FileSources.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/components/FileSources.kt). Véase también: Mis escaneos.

### Modo rápido

*Técnico.* Modo de ejecución de Sia para la voz de Android, activado con `quick_mode: true` en el mensaje del WebSocket del chat; la web no lo envía. Algunos documentos lo llaman también *modo de voz*. Sus diferencias con el chat web:

| Aspecto | Chat web | Modo rápido (voz) |
|---|---|---|
| Clasificador de intención | Sí | No |
| Modelo del agente | DeepSeek | OpenAI `gpt-5-mini` con `reasoning_effort="minimal"` |
| Tools disponibles | 25 | 13 |
| Flota en el prompt | No | Sí |
| Escrituras | Inmediatas | Dry run y confirmación con "Listo" (las notas y las eliminaciones, que no admiten dry run, se ejecutan de inmediato) |
| Texto final | Formatter | Síntesis determinista o texto del modelo, ambos procesados con `humanize_for_voice` |
| Velocidad del TTS | 1.0 | 1.2 |

Dónde aparece: [agent.py](../Backend/src/bovapp/services/agent.py), [pipeline.py](../Backend/src/bovapp/services/pipeline.py), [chat_ws.py](../Backend/src/bovapp/api/chat_ws.py). Detalle en [Asistente Sia](08-asistente-sia.md). Véase también: Dry run, Corto-circuito, Verificación de completitud.

### Monto por viaje

*Dominio.* Pago al chofer por cada viaje interno de la semana (`Bus.monto_por_viaje`). Si el bus no lo tiene configurado, se usan 15 soles (`DEFAULT_MONTO_POR_VIAJE`).

Dónde aparece: [bus.py](../Backend/src/bovapp/models/bus.py), [payroll.py (servicio)](../Backend/src/bovapp/services/payroll.py). Véase también: Liquidación semanal del chofer.

### Movimiento

*Dominio.* Término genérico para un gasto o un ingreso extra registrado. Aparece en la interfaz y en el código cuando una misma operación aplica a ambos, por ejemplo vincular una factura (`MovementRef` en Android, `RegisteredMovementCard` en la web).

Véase también: Gasto, Ingreso extra.

### MVVM

*Técnico.* Patrón Model-View-ViewModel. En la app Android, las pantallas de Compose observan el estado que exponen los ViewModel, que a su vez consumen repositorios. Detalle en [Patrones de diseño](04-patrones-de-diseno.md).

## N

### Nota del día

*Dominio.* Texto libre asociado al registro diario de un bus (`DailyRecord.notas`). Como vive en el registro diario, requiere que el día tenga registro; la tool `set_day_note` rechaza las fechas sin registro y pide marcar el día primero.

Dónde aparece: [daily_record.py](../Backend/src/bovapp/models/daily_record.py); tool `set_day_note`.

### Nota del mes

*Dominio.* Texto libre por bus, año y mes (`MonthlyNote`, tabla `monthly_notes`), con un único registro por combinación. Se incluye en el informe anual.

Dónde aparece: [monthly_notes.py](../Backend/src/bovapp/api/monthly_notes.py); tool `set_month_note`.

### numbers_to_spoken

*Técnico.* Función que convierte en palabras las fechas, los montos en soles y los porcentajes de un texto antes de enviarlo al TTS, para que la voz los pronuncie de forma natural. Solo afecta al audio; el texto en pantalla conserva los números.

Dónde aparece: [tts.py](../Backend/src/bovapp/services/tts.py). Véase también: TTS, humanize_for_voice.

## O

### OCR

*Técnico.* Reconocimiento óptico de caracteres. En BovApp la lectura de comprobantes sigue tres caminos: los XML de SUNAT se leen con un analizador propio, sin IA; los PDF con texto se interpretan con un LLM de texto; y las imágenes y los PDF escaneados se leen con el modelo de visión. El OCR es de mejor esfuerzo: si falla, la factura se guarda igualmente con una advertencia.

Dónde aparece: `analyze_invoice` en [invoices.py (servicio)](../Backend/src/bovapp/services/invoices.py). Véase también: Vision, UBL 2.1.

### OpenAI

*Técnico.* Proveedor de LLM. En la configuración por defecto aporta `gpt-5.4-mini` (clasificador de intención, formatter, insights y lectura de PDF con texto), `gpt-5-mini` (agente del modo rápido, valor fijo en el código) y `gpt-4o` (modelo de visión).

Dónde aparece: [config.py](../Backend/src/bovapp/config.py), [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py). Véase también: LLM, Vision.

### Override de día

*Dominio.* Tarifa de un solo día (`fecha_inicio` igual a `fecha_fin`) que se crea al editar la tarifa de una fecha concreta. Los cambios de tarifa por rango la conservan por defecto (`preserve_day_overrides`).

Dónde aparece: [tarifas.py](../Backend/src/bovapp/api/tarifas.py). Véase también: Cambio de tarifa por rango.

## P

### Pérdida potencial

*Dominio.* Suma de las tarifas de los días marcados como no trabajados en el mes; representa lo que se dejó de facturar. Los días sin registro no cuentan. Es un campo del resumen mensual del calendario (`perdida_potencial`).

Dónde aparece: [calendar.py](../Backend/src/bovapp/api/calendar.py).

### Perfil del negocio

*Dominio.* Datos de la empresa del usuario (`BusinessProfile`, uno por usuario): razón social, RUC, giro, régimen tributario, dirección, teléfono, representante legal, cuenta bancaria, CCI, logo y hoja membretada. Se edita en la página "Mi empresa". Su RUC permite resolver si una factura de tipo indeterminado es gasto o ingreso; sus datos alimentan los documentos de negocio y su logo se inserta en las presentaciones.

Dónde aparece: [business_profile.py](../Backend/src/bovapp/models/business_profile.py), [business.py](../Backend/src/bovapp/api/business.py).

### Pipeline de chat

*Técnico.* Orquestación de un turno de conversación (`run_chat_turn`): guarda el mensaje del usuario, pasa por el clasificador de intención, el agente y el formatter (en la web) y guarda la respuesta con las tools ejecutadas. El modo rápido omite el clasificador y el formatter.

Dónde aparece: [pipeline.py](../Backend/src/bovapp/services/pipeline.py). Detalle en [Asistente Sia](08-asistente-sia.md).

### Placa

*Dominio.* Matrícula del vehículo. Es única y se usa, entre otros lugares, en el nombre de archivo del informe anual.

Dónde aparece: [bus.py](../Backend/src/bovapp/models/bus.py). Véase también: Bus, Alias.

### Playwright

*Técnico.* Herramienta de automatización de navegadores. El backend la usa con Chromium sin interfaz gráfica para convertir las diapositivas HTML en PDF y, con la biblioteca dom-to-pptx cargada desde un CDN, en PPTX editable.

Dónde aparece: [documents.py (servicio)](../Backend/src/bovapp/services/documents.py), [Dockerfile](../Backend/Dockerfile).

### PostgreSQL

*Técnico.* Base de datos relacional del sistema, a la que el backend accede de forma asíncrona con SQLAlchemy y el controlador asyncpg. Detalle en [Modelo de datos](05-modelo-de-datos.md).

### Preliminar de factura

*Dominio y técnico.* Pre-factura que el negocio envía a su cliente para que la apruebe antes de emitir la factura electrónica en el portal SUNAT SOL; no tiene validez tributaria. Sia la genera con la tool `generar_preliminar_factura`, con el monto del calendario (viajes principales: días trabajados por la tarifa; viajes internos: ingresos extra) o uno dictado por el usuario. El código calcula el IGV, la detracción, el neto, el vencimiento y el monto en letras. El PDF sale por defecto con el formato de la pantalla de preliminar del portal (`preliminar_sunat`) o, si se pide, con el de la representación impresa de la factura (`factura_sunat`).

Dónde aparece: [services/preliminares/](../Backend/src/bovapp/services/preliminares/), [preliminares_bovapp.py](../Backend/src/bovapp/services/preliminares_bovapp.py), `/api/preliminares`. Detalle en [Preliminares de factura](16-preliminares-de-factura.md). Véase también: Correlativo de preliminar, Cliente de facturación, Detracción.

### Presentación

*Técnico.* Conjunto de diapositivas de 1280 × 720 píxeles que Sia genera con la tool `generate_slide_preview` a partir de las plantillas Jinja2. Se revisa en el chat, se descarga en PDF o PPTX y se puede compartir con un link público.

Dónde aparece: [documents.py (servicio)](../Backend/src/bovapp/services/documents.py), [slide_previews.py (API)](../Backend/src/bovapp/api/slide_previews.py). Véase también: Preview, Link público de presentación, Manifest de plantillas.

### Preview

*Técnico.* Vista previa; en los documentos también aparece como *previsualización*. En el sistema el término tiene tres usos distintos:

1. **Preview de voz:** resultado de una tool ejecutada en dry run (`preview: true`), que la app Android muestra en una tarjeta a la espera de "Listo".
2. **Preview de presentación:** presentación renderizada, identificada por `preview_id`, guardada en caché durante 24 horas en `/tmp/bovapp_slide_previews` y reconstruible desde las tools registradas en la conversación.
3. **Preview de documento:** PDF generado con LibreOffice para visualizar archivos de Office de la biblioteca (`GET /api/library/documents/{id}/preview.pdf`), guardado en el almacenamiento de objetos.

Véase también: Dry run, Presentación, Documento.

### Proyección

*Dominio.* Estimación de los próximos meses a partir del promedio simple de los últimos meses completos (`lookback`, 6 por defecto). Genera `months_ahead` puntos (3 por defecto) desde el mes actual, todos con el mismo promedio.

Dónde aparece: `GET /api/dashboard/projection` en [dashboard.py](../Backend/src/bovapp/api/dashboard.py); tool `query_projection`.

## R

### Railway

*Técnico.* Plataforma de alojamiento del backend en producción, según los comentarios del `Dockerfile` y del archivo `.env.example`. El contenedor arranca con 2 workers de Uvicorn. Detalle en [Despliegue y operación](12-despliegue-y-operacion.md).

### React

*Técnico.* Biblioteca de interfaz del frontend web, escrito en TypeScript como una SPA.

Dónde aparece: `Frontend/src/`. Detalle en [Frontend web](09-frontend-web.md).

### Reasoning effort

*Técnico.* Parámetro de los modelos de razonamiento de OpenAI que regula cuánto "piensa" el modelo antes de responder. La configuración por defecto es `high`; el modo rápido usa `minimal` para reducir la latencia y los insights usan `low`. Cuando se envía este parámetro, el cliente no envía `temperature`.

Dónde aparece: [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py), [agent.py](../Backend/src/bovapp/services/agent.py).

### Reclasificación

*Dominio y técnico.* Traslado de un archivo entre Facturas y Documentos sin modificar sus bytes (conserva el mismo SHA-256):

- **De Documento a Factura** (`POST /api/invoices/from-document/{document_id}`): ejecuta el OCR y guarda en la factura los datos del documento de origen (nombre, vencimiento, carpeta, alcance y buses) para restaurarlos si el archivo vuelve a Documentos.
- **De Factura a Documento** (`POST /api/library/documents/from-invoice/{invoice_id}`): si la factura respalda un movimiento, la API responde 409 (`linked_movement`) y el usuario decide si conservar o eliminar ese movimiento.

En ambos sentidos se comprueba por hash si el mismo archivo ya existe en el destino: hacia Facturas se devuelve `duplicate_of` y hacia Documentos, un 409 `duplicate`, salvo que el cliente fuerce la operación.

Dónde aparece: [invoices.py (API)](../Backend/src/bovapp/api/invoices.py), [library.py](../Backend/src/bovapp/api/library.py), [reclassify.py](../Backend/src/bovapp/services/reclassify.py). Véase también: Localización por hash.

### Reconciliación de avisos

*Técnico.* Proceso que sincroniza los avisos con el estado real de los documentos. Calcula los avisos que deberían existir (documentos con vencimiento dentro de 45 días o ya vencidos), crea los que faltan, actualiza los que cambiaron (por ejemplo, el título "vence en 12 días" pasa a "vence en 11 días") y elimina los que ya no corresponden, como el de un SOAT renovado. Un aviso descartado no se vuelve a crear, salvo que el documento se edite después. Se ejecuta al arrancar el backend, cada 6 horas y a pedido con `POST /api/notifications/reconcile`.

Dónde aparece: `reconcile_user_notifications` y `notifications_scheduler_loop` en [notifications_scheduler.py](../Backend/src/bovapp/services/notifications_scheduler.py). Véase también: Aviso.

### Redis

*Técnico.* Almacén en memoria declarado en `docker-compose.yml`, en la configuración (`redis_host`, `redis_port`) y en las dependencias del backend. No se encontró código del backend que lo utilice.

Dónde aparece: [docker-compose.yml](../docker-compose.yml), [config.py](../Backend/src/bovapp/config.py).

### Refresh token

*Técnico.* JWT de larga duración (`kind="refresh"`) que permite obtener un nuevo access token sin volver a ingresar la contraseña. Vence a los 7 días, o a los 30 días si el usuario marca la opción "Mantener sesión iniciada" (`remember_me`). En cada renovación se rotan ambos tokens: en la web con `POST /api/auth/refresh` (cookie) y en Android con `POST /api/auth/refresh-mobile` (cuerpo JSON). La app Android siempre solicita la duración de 30 días y renueva el token de forma automática al recibir un 401.

Dónde aparece: [security.py](../Backend/src/bovapp/services/security.py), [auth.py (API)](../Backend/src/bovapp/api/auth.py), [TokenAuthenticator.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/auth/TokenAuthenticator.kt). Véase también: Access token.

### Régimen tributario

*Dominio.* Régimen de tributación del negocio ante SUNAT, registrado en el perfil del negocio. Las opciones del sistema son `NRUS`, `RER`, `MYPE`, `General` y `Otro` (`REGIMENES_TRIBUTARIOS`).

Dónde aparece: [business_profile.py](../Backend/src/bovapp/models/business_profile.py).

### Registrar una factura como gasto o ingreso

*Dominio.* Operación que crea un gasto o un ingreso extra a partir de una factura. Los datos no indicados se toman del OCR (fecha, descripción, monto y categoría sugerida). La factura queda archivada y vinculada al movimiento. El movimiento guarda `created_by = "factura"` cuando se registra desde los endpoints y `created_by = "chat"` cuando lo registra Sia con sus tools.

Dónde aparece: `POST /api/invoices/{id}/register-as-expense` y `register-as-income` en [invoices.py (API)](../Backend/src/bovapp/api/invoices.py); tools `register_invoice_expense` y `register_invoice_income`.

### Reparto equitativo

*Dominio y técnico.* División de un gasto compartido en partes iguales con exactitud de céntimos: cada bus recibe la división entera en céntimos y el residuo se asigna, un céntimo a la vez, a los primeros buses. Por ejemplo, S/ 100.00 entre 3 buses se reparte en 33.34, 33.33 y 33.33. La misma lógica existe en el backend (`_equal_split_cents`), en la web (`equalSplit`) y en Android (`Money.splitEqually`).

Dónde aparece: [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py), [shared.tsx (facturas)](../Frontend/src/components/invoices/shared.tsx), [Money.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/util/Money.kt). Véase también: Gasto compartido.

### Retrofit y OkHttp

*Técnico.* Bibliotecas HTTP de la app Android. Retrofit define la interfaz `BovApi` con los endpoints del backend; OkHttp ejecuta las peticiones y aporta el interceptor que añade el token Bearer y el autenticador que renueva la sesión ante un 401.

Dónde aparece: [BovApi.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/api/BovApi.kt), [NetworkModule.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/di/NetworkModule.kt).

### Revisión técnica

*Dominio.* Inspección técnica vehicular obligatoria en el Perú, realizada en un Centro de Inspección Técnica Vehicular (CITV); su certificado vence en la fecha de la próxima inspección. En BovApp se guarda como documento de la biblioteca con fecha de vencimiento. El extractor automático interpreta la "fecha próxima inspección" como vencimiento con confianza alta y, si solo encuentra una vigencia en meses más la fecha de inspección, calcula el vencimiento con confianza media. Si solo aparece la fecha de inspección, el prompt indica asumir un año con confianza baja, y ese resultado no se guarda.

Dónde aparece: prompt de [document_expiry_extractor.py](../Backend/src/bovapp/services/document_expiry_extractor.py). Véase también: SOAT, Extracción automática de vencimiento.

### Ronda de recuperación

*Técnico.* Llamada adicional al LLM que el modo rápido realiza cuando la verificación de completitud detecta montos dichos por el usuario que no quedaron registrados. Solo puede proponer `register_expense`, `register_extra_income` o `change_tarifa`, siempre en dry run, con un tiempo máximo de 6 segundos (`_RECOVERY_TIMEOUT_S`); un resultado solo se acepta si cubre un monto pendiente. Si falla, se conservan los previews ya obtenidos y se avisa al usuario.

Dónde aparece: `_recover_missing_items` en [agent.py](../Backend/src/bovapp/services/agent.py). Véase también: Verificación de completitud.

### RUC

*Dominio.* Registro Único de Contribuyentes: número de 11 dígitos que identifica a un contribuyente ante SUNAT. En BovApp se guarda el RUC del emisor de cada factura (`emisor_ruc`; si el OCR no obtiene exactamente 11 dígitos, queda vacío) y el del propio negocio en el perfil. La comparación entre ambos define si una factura es gasto o ingreso, y el RUC junto con la serie y el número permite detectar duplicados.

Dónde aparece: [invoice.py](../Backend/src/bovapp/models/invoice.py), [business_profile.py](../Backend/src/bovapp/models/business_profile.py). Véase también: Emisor y receptor, Serie y número.

## S

### Serie y número

*Dominio.* Identificación de un comprobante electrónico: la serie (hasta 10 caracteres en el modelo, por ejemplo "F001") y el número correlativo (hasta 20 caracteres), que suelen escribirse juntos como "F001-123". En los XML de SUNAT se obtienen del elemento `cbc:ID`.

Dónde aparece: campos `serie` y `numero` en [invoice.py](../Backend/src/bovapp/models/invoice.py). Véase también: RUC, Duplicado.

### SHA-256

*Técnico.* Función de hash criptográfico. El sistema calcula el SHA-256 de cada factura y documento subido (`file_sha256`) para detectar duplicados exactos y para localizar un archivo aunque haya cambiado de módulo.

Véase también: Duplicado, Localización por hash.

### Sia

*Técnico.* Nombre del asistente de inteligencia artificial de BovApp, que registra y consulta información en lenguaje natural mediante tools sobre la base de datos. En la web está disponible en la página "Asistente" (`/chat`) y en un botón flotante; en Android es la pantalla de voz, que es la pantalla de inicio de la app y también se abre con la pestaña "Hablar".

Dónde aparece: [ChatPage.tsx](../Frontend/src/pages/ChatPage.tsx), [SiaFab.tsx](../Frontend/src/components/SiaFab.tsx), [VoiceScreen.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/screens/VoiceScreen.kt). Detalle en [Asistente Sia](08-asistente-sia.md).

### Snapshot de inicio

*Técnico.* Respuesta única que alimenta la pantalla "Inicio" de Android: el estado de cada bus en el día actual y la actividad reciente (últimos registros diarios, gastos e ingresos extra).

Dónde aparece: `GET /api/home/snapshot` en [home.py](../Backend/src/bovapp/api/home.py).

### SOAT

*Dominio.* Seguro Obligatorio de Accidentes de Tránsito, exigido en el Perú a todo vehículo que circula, con una vigencia definida. En BovApp se guarda como documento con fecha de vencimiento, lo que genera los avisos correspondientes; su pago se registra como gasto de categoría `soat_seguro`. El extractor automático reconoce expresiones como "fin de vigencia" o "hasta" como fecha de vencimiento.

Dónde aparece: [document_expiry_extractor.py](../Backend/src/bovapp/services/document_expiry_extractor.py), [expense.py](../Backend/src/bovapp/models/expense.py). Véase también: Revisión técnica, Aviso.

### Soles

*Dominio.* Moneda del sistema (símbolo S/, código PEN). Los montos se guardan como decimales con dos cifras (`Numeric(10,2)` en tarifas, gastos, partes, ingresos extra y sueldos del chofer; `Numeric(12,2)` en el monto total de las facturas) y se manejan en Python como `Decimal`. Las facturas registran su propia moneda: la lectura con IA acepta PEN, USD y EUR y reemplaza cualquier otro valor por PEN; el analizador de XML toma la moneda del atributo `currencyID` del comprobante, con PEN por defecto.

Dónde aparece: modelos en `Backend/src/bovapp/models/`.

### SQLAlchemy

*Técnico.* ORM de Python con el que el backend define los modelos y accede a PostgreSQL de forma asíncrona. Detalle en [Modelo de datos](05-modelo-de-datos.md).

### STT

*Técnico.* Voz a texto. El sistema usa ElevenLabs Scribe de dos maneras:

- **Tiempo real:** el cliente envía audio PCM de 16 kHz por el WebSocket `/api/stt/ws`, que el backend reenvía a ElevenLabs (así la clave del proveedor no llega al cliente); se reciben transcripciones parciales y finales, y cada frase se cierra por detección de voz tras 1,2 segundos de silencio.
- **Por lotes:** `POST /api/stt/transcribe` recibe un audio completo de hasta 5 MB; la app Android lo usa como respaldo cuando la vía en tiempo real no entregó texto.

Dónde aparece: [stt.py](../Backend/src/bovapp/services/stt.py), [stt_ws.py](../Backend/src/bovapp/api/stt_ws.py), [useStt.ts](../Frontend/src/lib/useStt.ts), [SttClient.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/voice/SttClient.kt). Véase también: VAD, ElevenLabs.

### Sueldo diario

*Dominio.* Pago al chofer por cada día trabajado (`Bus.sueldo_diario`). Si el bus no lo tiene configurado, se usan 90 soles (`DEFAULT_SUELDO_DIARIO`).

Dónde aparece: [bus.py](../Backend/src/bovapp/models/bus.py), [payroll.py (servicio)](../Backend/src/bovapp/services/payroll.py). Véase también: Liquidación semanal del chofer.

### SUNAT

*Dominio.* Autoridad tributaria del Perú. Define el formato de los comprobantes electrónicos en XML (UBL 2.1), que el sistema lee sin IA, y administra el RUC. El negocio emite sus facturas en su portal SUNAT SOL, cuya pantalla de preliminar reproducen las preliminares de factura de BovApp.

Véase también: UBL 2.1, RUC, Preliminar de factura.

### Superadmin

*Técnico.* Rol de usuario (`is_superadmin`) que puede registrar nuevos usuarios mediante `POST /api/auth/register`. El primero se crea con el bootstrap del administrador.

Dónde aparece: [user.py](../Backend/src/bovapp/models/user.py), [auth.py (API)](../Backend/src/bovapp/api/auth.py). Véase también: Bootstrap del administrador.

## T

### Tailwind CSS

*Técnico.* Framework de estilos por clases utilitarias del frontend web. Sus colores se mapean a variables CSS que definen los temas claro y oscuro. Detalle en [Frontend web](09-frontend-web.md).

### TanStack Query

*Técnico.* Biblioteca de gestión del estado de servidor en la web (también conocida como React Query): cachea las respuestas de la API (con `staleTime` de 30 segundos por defecto), las invalida tras las mutaciones y evita peticiones repetidas.

Dónde aparece: [main.tsx](../Frontend/src/main.tsx) y las páginas de `Frontend/src/pages/`. Detalle en [Frontend web](09-frontend-web.md).

### Tarea en segundo plano

*Técnico.* Trabajo que el backend ejecuta fuera del ciclo de petición y respuesta, dentro del mismo proceso, con `asyncio.create_task`. Las periódicas son la limpieza de borradores de factura (cada 60 minutos) y el ciclo de avisos (cada 6 horas, con extracción de vencimientos y reconciliación). Las puntuales, disparadas tras una subida, son la generación de previews de Office y la extracción de vencimiento. No existe una cola ni un worker externo.

Dónde aparece: [main.py](../Backend/src/bovapp/main.py), [notifications_scheduler.py](../Backend/src/bovapp/services/notifications_scheduler.py).

### Tarifa

*Dominio.* Monto que cobra un bus por cada día trabajado (`Tarifa`, tabla `tarifas`), con un período de vigencia `[fecha_inicio, fecha_fin]`; una `fecha_fin` nula indica vigencia indefinida. La base de datos no impide el solapamiento de tarifas; la regla de tarifa vigente resuelve cuál aplica.

Dónde aparece: [tarifa.py](../Backend/src/bovapp/models/tarifa.py), [tarifas.py](../Backend/src/bovapp/api/tarifas.py). Véase también: Tarifa vigente, Tarifa aplicada, Tarifa del mes, Cambio de tarifa por rango.

### Tarifa aplicada

*Dominio.* Tarifa que queda asociada a un día en el momento de marcarlo (`DailyRecord.tarifa_aplicada_id`), por lo que se dice que la tarifa del día queda "congelada". La web, la app Android y Sia envían la tarifa vigente al crear el registro, de modo que editar después una tarifa no altera los días ya registrados. Un cambio de tarifa por rango, en cambio, sí reasigna la tarifa de los días de su rango, por diseño.

Dónde aparece: [daily_record.py](../Backend/src/bovapp/models/daily_record.py), [DayDetail.tsx](../Frontend/src/components/calendar/DayDetail.tsx), tool `mark_day` en [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py). Véase también: Tarifa vigente.

### Tarifa del mes

*Dominio.* Valor de referencia fijado explícitamente para un bus en un mes (`MonthlyRate`, tabla `monthly_rates`, uno por bus, año y mes). Se usa como tarifa base en el informe anual y como "tarifa del mes" en Sia; la web la muestra en un aviso del calendario, que indica "Sin fijar" cuando no existe. Si no está definida, se toma la tarifa vigente el último día del mes.

Dónde aparece: [monthly_rate.py](../Backend/src/bovapp/models/monthly_rate.py), [monthly_rates.py](../Backend/src/bovapp/api/monthly_rates.py), [MonthlyRateBanner.tsx](../Frontend/src/components/calendar/MonthlyRateBanner.tsx).

### Tarifa vigente

*Dominio.* Tarifa que corresponde a una fecha: entre las tarifas del bus cuya vigencia incluye ese día, la de `fecha_inicio` más reciente. En el calendario, si un día no tiene tarifa aplicada (porque no tiene registro o porque el registro no la guardó), se muestra y se usa en los totales la tarifa vigente.

Dónde aparece: `_tarifa_vigente` en [calendar.py](../Backend/src/bovapp/api/calendar.py) y [excel_report.py](../Backend/src/bovapp/services/excel_report.py). Véase también: Tarifa aplicada.

### Tarjeta de confirmación

*Técnico.* Elemento de la pantalla de voz de Android que presenta cada preview (gasto, ingreso extra, día marcado o cambio de tarifa) para su revisión antes de tocar "Listo". Permite quitar elementos, cambiar el bus o editar campos; los cambios modifican los argumentos que se envían a la confirmación.

Dónde aparece: [AnswerCards.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/voice/AnswerCards.kt), [VoiceRecorderViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/voice/VoiceRecorderViewModel.kt). Véase también: Listo, Preview.

### Tipo de factura

*Dominio.* Clasificación de una factura (`InvoiceKind`): `gasto` (compra), `ingreso` (venta emitida por el negocio) o `indeterminado` (valor por defecto, cuando el OCR no pudo decidirlo). Si queda indeterminado, el sistema intenta resolverlo con el RUC del perfil del negocio.

Dónde aparece: [invoice.py](../Backend/src/bovapp/models/invoice.py). Véase también: Emisor y receptor.

### Tool

*Técnico.* Función que el LLM puede invocar, descrita con un esquema JSON. Sia dispone de 25 tools (`TOOLS` en `tool_schemas.py`), implementadas en `TOOL_EXECUTORS`; por ejemplo, `register_expense`, `mark_day`, `query_calendar`, `list_documents` y `generate_slide_preview`. Todas filtran los datos por el usuario autenticado.

Dónde aparece: [tool_schemas.py](../Backend/src/bovapp/services/tool_schemas.py), [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py). El catálogo completo está en [Asistente Sia](08-asistente-sia.md).

### Tool calling

*Técnico.* Mecanismo, también llamado function calling, por el cual el LLM responde con una o varias llamadas a tools (nombre y argumentos JSON) en lugar de texto. El backend ejecuta cada llamada, devuelve el resultado al modelo como un mensaje con rol `tool` y repite el ciclo hasta obtener la respuesta final. En la primera ronda del modo rápido se exige al modelo que llame al menos una tool (`tool_choice="required"`).

Dónde aparece: [agent.py](../Backend/src/bovapp/services/agent.py). Véase también: Agente, Tool.

### TTS

*Técnico.* Texto a voz. El sistema usa ElevenLabs (modelo `eleven_turbo_v2_5`, salida MP3). En el chat, si el cliente lo solicita (`tts_enabled`), el audio se envía como un frame binario inmediatamente después de la respuesta de texto, a velocidad 1.2 en el modo rápido y 1.0 en la web. También existe `POST /api/tts`, limitado a 2000 caracteres. En Android la voz está desactivada por defecto, porque consume créditos del proveedor.

Dónde aparece: [tts.py (servicio)](../Backend/src/bovapp/services/tts.py), [tts.py (API)](../Backend/src/bovapp/api/tts.py), [chat_ws.py](../Backend/src/bovapp/api/chat_ws.py), [VoicePreferences.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/voice/VoicePreferences.kt). Véase también: numbers_to_spoken, humanize_for_voice.

## U

### UBL 2.1

*Técnico.* Versión del estándar XML Universal Business Language que SUNAT usa para los comprobantes electrónicos (factura, boleta, notas de crédito y de débito). El sistema lee estos XML con un analizador propio, sin IA: obtiene serie y número, fecha, RUC y razón social del emisor, RUC del receptor, importe total, moneda e ítems, y les asigna confianza 1.0.

Dónde aparece: `_analyze_xml` en [invoices.py (servicio)](../Backend/src/bovapp/services/invoices.py). Véase también: SUNAT, OCR.

### Uvicorn

*Técnico.* Servidor ASGI que ejecuta la aplicación FastAPI. En producción arranca con 2 workers; en el entorno local de Docker Compose, con recarga automática y 1 worker.

Dónde aparece: [entrypoint.sh](../Backend/entrypoint.sh), [docker-compose.yml](../docker-compose.yml).

## V

### VAD

*Técnico.* Detección de actividad de voz. El STT en tiempo real cierra cada frase cuando detecta 1,2 segundos de silencio (`commit_strategy="vad"`, `vad_silence_threshold_secs=1.2`).

Dónde aparece: [stt.py](../Backend/src/bovapp/services/stt.py). Véase también: STT.

### Vencimiento

*Dominio.* Fecha en que un documento deja de ser válido (`Document.fecha_vencimiento`). La registra el usuario o la extracción automática, y es la base de los avisos y de la tool `find_expiring_documents`.

Dónde aparece: [document.py (modelo)](../Backend/src/bovapp/models/document.py). Véase también: Aviso, Extracción automática de vencimiento.

### Vercel

*Técnico.* Plataforma que aloja el frontend web. Su configuración reenvía las peticiones `/api/*` al dominio del backend (`https://api.example.com`) y dirige el resto de las rutas a `index.html`. Los WebSocket no pasan por Vercel: se conectan directamente a la URL definida en `VITE_API_URL`.

Dónde aparece: [vercel.json](../Frontend/vercel.json). Detalle en [Despliegue y operación](12-despliegue-y-operacion.md).

### Verificación de completitud

*Técnico.* Comprobación determinista del modo rápido que compara los montos mencionados por el usuario con los montos de los previews generados. Solo reconoce menciones con contexto claro de dinero (prefijo "S/", la palabra "soles" o un número seguido de un rubro conocido) e ignora precios unitarios, totales y autocorrecciones. Si falta algún monto, se ejecuta una ronda de recuperación o se avisa al usuario en la respuesta.

Dónde aparece: [quick_completeness.py](../Backend/src/bovapp/services/quick_completeness.py), [agent.py](../Backend/src/bovapp/services/agent.py). Véase también: Ronda de recuperación, Modo rápido.

### Viaje interno

*Dominio.* Viaje adicional que realiza un bus y por el que el chofer recibe el monto por viaje en su liquidación semanal. El sistema no tiene una entidad propia para los viajes: cada viaje interno se registra como un ingreso extra, y la liquidación cuenta todos los ingresos extra del bus en la semana como viajes.

Dónde aparece: [payroll.py (servicio)](../Backend/src/bovapp/services/payroll.py). Véase también: Ingreso extra, Liquidación semanal del chofer.

### Vision

*Técnico.* Modelo multimodal de OpenAI capaz de leer imágenes (`openai_vision_model`, por defecto `gpt-4o`). Se usa para el OCR de facturas en foto o PDF escaneado, para los adjuntos del chat (hasta 5 páginas de un PDF escaneado) y para transcribir documentos escaneados de la biblioteca antes de extraer su vencimiento (3 páginas; en este caso el modelo `gpt-4o` está fijado en el código y no usa la configuración).

Dónde aparece: [invoices.py (servicio)](../Backend/src/bovapp/services/invoices.py), [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py), [documents_storage.py](../Backend/src/bovapp/services/documents_storage.py). Véase también: OCR.

### Vite

*Técnico.* Herramienta de desarrollo y empaquetado del frontend web. En desarrollo sirve la aplicación en el puerto 5173 y reenvía `/api` al backend local.

Dónde aparece: `Frontend/vite.config.ts`. Detalle en [Frontend web](09-frontend-web.md).

### Voice-first

*Dominio.* Principio de diseño del producto: el usuario principal, el dueño de la flota, prefiere hablar a escribir, por lo que la voz es la vía principal de registro y consulta. En Android, la pantalla de voz de Sia es la primera que se muestra al abrir la app.

Dónde aparece: `startDestination = Routes.VOICE` en [MainActivity.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/MainActivity.kt). Detalle en [Visión general](01-vision-general.md).

### Voseo

*Dominio.* Uso de las formas pronominales y verbales de segunda persona del singular propias del español rioplatense. Por convención del proyecto, todos los textos de la interfaz, los prompts y los mensajes de Sia se escriben en español neutro con "tú"; varios cambios del historial se dedicaron a eliminar el voseo que se había filtrado en la interfaz y en los prompts.

Dónde aparece: [prompts.py](../Backend/src/bovapp/services/prompts.py) y textos de la interfaz web y Android.

## W

### WebSocket

*Técnico.* Protocolo de comunicación bidireccional sobre una conexión persistente. El backend expone dos canales:

- `/api/chat/ws`: turnos de conversación con Sia. El cliente envía `user_message` y el servidor responde con frames JSON (`assistant_ack`, `tool_call`, `ack`, `assistant_message`, `error`) y, si se solicitó, con un frame binario que contiene el audio MP3.
- `/api/stt/ws`: envío de audio para la transcripción en tiempo real.

La autenticación acepta, en este orden, la cabecera Bearer, el parámetro `?token=` y la cookie `bov_access`; si no hay sesión válida, la conexión se cierra con el código 1008. La app Android renueva el access token antes de abrir estos canales (`SessionRefresher`), porque el token viaja en la URL y no pasa por el renovador automático de OkHttp.

Dónde aparece: [chat_ws.py](../Backend/src/bovapp/api/chat_ws.py), [stt_ws.py](../Backend/src/bovapp/api/stt_ws.py), [useChat.ts](../Frontend/src/lib/useChat.ts), [SessionRefresher.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/auth/SessionRefresher.kt).

## 5. Correspondencia entre la interfaz, el código y la API

La interfaz usa nombres en español orientados al usuario, mientras que el código y la API usan nombres más técnicos, a veces en inglés. La siguiente tabla relaciona ambos vocabularios.

| Término en la interfaz | Web | Android | Modelo y tabla | Prefijo de la API |
|---|---|---|---|---|
| Calendario | `/calendar` | Pestaña "Calendario" | `DailyRecord` (`daily_records`) | `/api/calendar`, `/api/records` |
| Resumen | `/dashboard` | Pestaña "Resumen" | Sin tabla propia; `DashboardInsightCache` para los insights | `/api/dashboard` |
| Gastos | `/gastos` | "Más", opción "Gastos" | `Expense` (`expenses`), `ExpenseBus` (`expense_buses`) | `/api/expenses` |
| Ingresos extra | Detalle del día | Detalle del día | `ExtraIncome` (`extra_incomes`) | `/api/extra-incomes` |
| Tarifas | Calendario | Calendario | `Tarifa` (`tarifas`) | `/api/tarifas` |
| Tarifa del mes | Calendario | Calendario | `MonthlyRate` (`monthly_rates`) | `/api/monthly-rates` |
| Nota del mes | Calendario | Calendario | `MonthlyNote` (`monthly_notes`) | `/api/monthly-notes` |
| Liquidación del chofer | Calendario | Calendario | Sin tabla; cálculo al vuelo | `/api/payroll` |
| Facturas | `/invoices` | "Más", opción "Facturas" | `Invoice` (`invoices`) | `/api/invoices` |
| Documentos | `/documents` | "Más", opción "Documentos" | `Document`, `Folder`, `DocumentBus` (`documents`, `folders`, `document_buses`) | `/api/library` |
| Notificaciones o Avisos | `/notifications` ("Notificaciones") | "Más", opción "Avisos" | `Notification` (`notifications`) | `/api/notifications` |
| Buses | `/buses` | "Más", opción "Buses" | `Bus` (`buses`) | `/api/buses` |
| Mi empresa | `/business` | No disponible | `BusinessProfile` (`business_profiles`) | `/api/business` |
| Asistente o Sia | `/chat` y botón flotante | Pantalla de voz, pestaña "Hablar" | `Conversation`, `Message` (`conversations`, `messages`) | `/api/chat/ws`, `/api/conversations`, `/api/uploads`, `/api/voice`, `/api/stt`, `/api/tts` |
| Presentaciones | Tarjeta en el chat | No disponible: el modo rápido no incluye las tools de generación | `SharedLink` (`shared_links`) para los links públicos | `/api/slide-previews`, `/api/share`, `/api/documents` |
| Informe anual | Calendario | Calendario | Sin tabla; plantilla `.xlsm` | `/api/reports` |
| Inicio | No disponible | Pestaña "Inicio" | Sin tabla propia | `/api/home` |
| Mis escaneos | No disponible | "Más", opción "Mis escaneos" | Sin tabla; archivos locales que se suben a Facturas o Documentos | `/api/invoices`, `/api/library` |
| Preliminar de factura | Tarjeta de descarga en el chat | Tarjeta en el chat completo con Sia | `FacturacionEmisor`, `ClienteFacturacion`, `PreliminarFactura` (`facturacion_emisor`, `facturacion_clientes`, `preliminares_factura`) | `/api/preliminares` (sin pantalla propia; se usa a través de Sia) |

La ubicación exacta de cada acción en las pantallas se describe en [Frontend web](09-frontend-web.md) y [App Android](10-app-android.md); los endpoints, en [Referencia de la API](07-referencia-api.md).

## 6. Documentos relacionados

- [Visión general del sistema](01-vision-general.md)
- [Stack tecnológico](02-stack-tecnologico.md)
- [Arquitectura del sistema](03-arquitectura.md)
- [Patrones de diseño](04-patrones-de-diseno.md)
- [Modelo de datos](05-modelo-de-datos.md)
- [Documentación técnica del backend](06-backend.md)
- [Referencia de la API](07-referencia-api.md)
- [Asistente Sia: chat, voz e inteligencia artificial](08-asistente-sia.md)
- [Documentación técnica del frontend web](09-frontend-web.md)
- [Documentación técnica de la app Android](10-app-android.md)
- [Despliegue y operación](12-despliegue-y-operacion.md)
- [Pruebas y aseguramiento de la calidad](13-pruebas-y-calidad.md)
- [Decisiones técnicas, limitaciones y trabajo futuro](14-decisiones-y-limitaciones.md)
- [Preliminares de factura](16-preliminares-de-factura.md)
