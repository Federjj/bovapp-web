# Asistente Sia: chat, voz e inteligencia artificial

**Proyecto:** BovApp, sistema de gestión de flota de buses con asistente de voz
**Autor:** Fabricio Obando Gamboa
**Versión del documento:** 1.0, septiembre de 2026

---

## 1. Propósito y alcance

Este documento describe la arquitectura y el funcionamiento interno de Sia, el asistente conversacional de BovApp, y de todos los componentes del sistema que usan inteligencia artificial. Cubre los canales de interacción (chat web y voz en Android), el pipeline de un turno de conversación, el ciclo del agente con herramientas, el catálogo de herramientas, el pipeline de voz completo, el modo rápido de voz, la estructura de los prompts, el cliente de modelos de lenguaje, el OCR de facturas y la extracción de vencimientos con visión, la generación de documentos y presentaciones, los análisis automáticos del dashboard, la latencia, los costos y las limitaciones conocidas.

No se repite aquí lo que corresponde a otros documentos del conjunto:

| Tema | Documento |
|---|---|
| Entidades `Conversation`, `Message`, `Expense`, `DailyRecord`, `Tarifa`, `DashboardInsightCache`, `SharedLink` | [Modelo de datos](05-modelo-de-datos.md) |
| Organización general del servidor y demás servicios | [Backend](06-backend.md) |
| Contratos completos de cada endpoint | [Referencia de la API](07-referencia-api.md) |
| Interfaz del chat web | [Frontend web](09-frontend-web.md) |
| Interfaz de Sia en Android (fases, tarjetas, escáner) | [App Android](10-app-android.md) |
| Variables de entorno y tareas periódicas | [Despliegue y operación](12-despliegue-y-operacion.md) |
| Pruebas automatizadas | [Pruebas y calidad](13-pruebas-y-calidad.md) |

### 1.1 Base del análisis

- Se analizó el área de trabajo del repositorio al 28 de septiembre de 2026, sobre el commit `2bd46bf` de la rama `main`. Una parte relevante del asistente no está todavía en un commit: el módulo [quick_completeness.py](../Backend/src/bovapp/services/quick_completeness.py) y la carpeta `Backend/tests/` no están versionados, y varios módulos tienen cambios locales, entre ellos [agent.py](../Backend/src/bovapp/services/agent.py), [prompts.py](../Backend/src/bovapp/services/prompts.py), [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py), [tool_schemas.py](../Backend/src/bovapp/services/tool_schemas.py), [pipeline.py](../Backend/src/bovapp/services/pipeline.py), [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py), [stt.py](../Backend/src/bovapp/services/stt.py) y [tts.py](../Backend/src/bovapp/services/tts.py). En particular, la verificación de completitud y la ronda de recuperación de la sección 8 corresponden a ese trabajo en desarrollo.
- La herramienta `generar_preliminar_factura` y el bloque de prompts que la acompaña se agregaron el 7 de octubre de 2026 y tampoco están confirmados en git; las cifras de herramientas y de tamaño de los prompts de este documento ya los incluyen. Los dos van solo en el chat completo: el modo voz no tiene la herramienta y su prompt no recibe ese bloque (sección 9.1). La función completa se describe en [Preliminares de factura](16-preliminares-de-factura.md).
- Los modelos y parámetros que se citan son los valores por defecto de [config.py](../Backend/src/bovapp/config.py) o los valores fijados en el código. Los valores efectivos en producción dependen de variables de entorno que no forman parte de este análisis.
- Las cifras de latencia y costo provienen de comentarios y docstrings del propio código. No fueron medidas de nuevo para este documento y se presentan como estimaciones registradas durante el desarrollo.
- La app Android vive en la carpeta `Bovapp/`, que está excluida del repositorio git (`.gitignore`). Sus enlaces funcionan solo en la copia local del proyecto.

---

## 2. Visión general

Sia es un agente basado en un modelo de lenguaje con llamada a funciones (function calling). El modelo no accede directamente a la base de datos: interpreta el pedido en lenguaje natural y decide qué herramientas invocar; el backend ejecuta esas herramientas, que son funciones Python con validaciones propias y filtrado por usuario, y le devuelve los resultados al modelo para que continúe o responda.

Un único backend atiende a los dos canales. Ambos entran por el mismo WebSocket (`/api/chat/ws`) y la misma función orquestadora (`run_chat_turn`); la bandera `quick_mode` que envía el cliente selecciona la variante:

- **Chat web** (`quick_mode` ausente o falso): pipeline de tres etapas (clasificador de intención, agente, redactor final), 25 herramientas y escrituras inmediatas.
- **Voz Android** (`quick_mode = true`): una sola etapa de agente optimizada para latencia, 13 herramientas y, para los registros de gastos, ingresos, días y tarifas, previsualización con confirmación explícita del usuario con el botón "Listo" (los borrados y las notas se ejecutan directamente; ver sección 15).

```mermaid
flowchart LR
    subgraph Clientes
        WEB["Web React: ChatPage y SiaFab"]
        AND["Android: VoiceScreen"]
    end
    subgraph Backend["Backend FastAPI"]
        WS["WS /api/chat/ws"]
        STTWS["WS /api/stt/ws"]
        STTB["POST /api/stt/transcribe"]
        CONF["POST /api/voice/confirm"]
        PIPE["run_chat_turn"]
        AG["run_agent"]
        EX["execute_tool"]
    end
    DB["PostgreSQL"]
    subgraph Proveedores
        OAI["OpenAI"]
        DS["DeepSeek"]
        EL["ElevenLabs"]
    end
    WEB --> WS
    WEB --> STTWS
    AND --> WS
    AND --> STTWS
    AND --> STTB
    AND --> CONF
    WS --> PIPE --> AG --> EX --> DB
    CONF --> EX
    PIPE --> OAI
    AG --> OAI
    AG --> DS
    STTWS --> EL
    STTB --> EL
    WS --> EL
```

### 2.1 Proveedores y modelos

No se usa ningún SDK de proveedor: todas las llamadas se hacen con `httpx` (REST) y `websockets` (WebSocket de ElevenLabs).

| Función | Proveedor | Modelo | Origen del valor |
|---|---|---|---|
| Clasificador de intención (web) | OpenAI | `gpt-5.4-mini` | `openai_model` en `config.py` |
| Agente del chat web | DeepSeek | `deepseek-v4-pro` | `deepseek_model` en `config.py` |
| Redactor final (web) | OpenAI | `gpt-5.4-mini` | `openai_model` |
| Agente de voz (modo rápido) | OpenAI | `gpt-5-mini` | Fijo en `agent.py` |
| Análisis del dashboard | OpenAI | `gpt-5.4-mini` | `openai_model` |
| Visión sobre adjuntos del chat | OpenAI | `gpt-4o` | `openai_vision_model` |
| OCR de facturas (imagen o PDF escaneado) | OpenAI | `gpt-4o` | `openai_vision_model` |
| OCR de facturas (PDF con texto) | OpenAI | `gpt-5.4-mini` | `openai_model` |
| OCR de documentos PDF escaneados | OpenAI | `gpt-4o` | Fijo en `documents_storage.py` |
| Extracción de vencimientos | DeepSeek | `deepseek-v4-pro` | `deepseek_model` |
| Voz a texto en tiempo real | ElevenLabs | `scribe_v2_realtime` | `DEFAULT_MODEL` en `stt.py` |
| Voz a texto por lotes | ElevenLabs | `scribe_v2` | `DEFAULT_BATCH_MODEL` en `stt.py` |
| Texto a voz | ElevenLabs | `eleven_turbo_v2_5` | `elevenlabs_model` |

El archivo [.env.example](../Backend/.env.example) está desactualizado respecto de `config.py`: propone `OPENAI_MODEL=gpt-4o-mini` y `DEEPSEEK_MODEL=deepseek-chat`, y un comentario menciona Whisper, que ya no forma parte del sistema (el reconocimiento de voz es ElevenLabs Scribe).

---

## 3. Canales de interacción

### 3.1 Chat web

- **Página de chat.** [ChatPage.tsx](../Frontend/src/pages/ChatPage.tsx) combina la lista de conversaciones, el hilo de mensajes y el campo de entrada con adjuntos. La conexión la gestiona [useChat.ts](../Frontend/src/lib/useChat.ts): abre el WebSocket, se reconecta cada 1500 ms si se corta y, ante un cierre con código 1008, trata la sesión como vencida y no reintenta.
- **Dictado.** [useStt.ts](../Frontend/src/lib/useStt.ts) abre `/api/stt/ws?lang=es&sample_rate=16000`. El AudioWorklet [pcm-recorder-processor.js](../Frontend/public/worklets/pcm-recorder-processor.js) reduce la frecuencia del micrófono a 16 kHz por promedio, cuantiza a enteros de 16 bits y emite bloques de 800 muestras (50 ms). Las transcripciones finales se vuelcan en el campo de texto; el usuario las revisa y envía manualmente. Al detener el dictado el hook espera hasta 2500 ms la última transcripción.
- **Voz de respuesta.** Es opcional y viene apagada por defecto (clave `bov_chat_muted` en `localStorage`). Solo cuando está activa el cliente envía `tts_enabled: true`, y el MP3 que llega por el WebSocket se reproduce con `speakBlob` de [useTts.ts](../Frontend/src/lib/useTts.ts).
- **Panel flotante.** [SiaFab.tsx](../Frontend/src/components/SiaFab.tsx) ofrece un chat compacto en las demás pantallas: solo texto, sin adjuntos ni dictado y siempre con `ttsEnabled: false`.
- La web nunca envía `quick_mode`, por lo que siempre recorre el pipeline completo.

### 3.2 Voz en Android

La pantalla de Sia ([VoiceScreen.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/screens/VoiceScreen.kt)) está orquestada por [VoiceRecorderViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/voice/VoiceRecorderViewModel.kt). Cada frase se envía con `quick_mode = true`. Las piezas de la capa de datos son:

| Componente | Archivo | Responsabilidad |
|---|---|---|
| `AudioRecorder` | [AudioRecorder.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/audio/AudioRecorder.kt) | Captura PCM y acumula el audio de la sesión |
| `SttClient` | [SttClient.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/voice/SttClient.kt) | WebSocket de transcripción en tiempo real |
| `BatchSttClient` | [BatchSttClient.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/voice/BatchSttClient.kt) | Transcripción por lotes como respaldo |
| `ChatWsClient` | [ChatWsClient.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/voice/ChatWsClient.kt) | WebSocket del chat en modo rápido |
| `TtsPlayer` | [TtsPlayer.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/voice/TtsPlayer.kt) | Reproducción del MP3 y progreso para los subtítulos |
| `VoiceConversationStore` | [VoiceConversationStore.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/voice/VoiceConversationStore.kt) | Conversación activa; se descarta tras 6 h sin uso |
| `VoicePreferences` | [VoicePreferences.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/voice/VoicePreferences.kt) | Preferencia de voz de respuesta, desactivada por defecto |

Los estados de la pantalla, las tarjetas y el flujo de facturas por voz se describen en [App Android](10-app-android.md).

### 3.3 Protocolo del WebSocket `/api/chat/ws`

Implementado en [chat_ws.py](../Backend/src/bovapp/api/chat_ws.py). La autenticación ocurre antes de aceptar la conexión: el token de acceso se busca, en este orden, en la cabecera `Authorization: Bearer`, en el parámetro `?token=` y en la cookie `bov_access`. Si no hay usuario válido, la conexión se cierra con código 1008.

Mensaje del cliente al servidor (JSON):

| Campo | Tipo | Comportamiento |
|---|---|---|
| `type` | `"user_message"` | Cualquier otro valor produce un frame de error |
| `content` | texto | Obligatorio; vacío produce el error "content vacío" |
| `conversation_id` | entero o `null` | `null` crea una conversación nueva |
| `attachments` | lista | `{"file_id", "kind"}` para archivos temporales o `{"invoice_id", "kind": "factura"}` para facturas ya subidas; los elementos mal formados se descartan sin error |
| `tts_enabled` | booleano | Si falta, se asume `false` para no consumir créditos de voz |
| `quick_mode` | booleano | Si falta, `false`; `true` activa el modo rápido de voz |
| `slides_mode` | booleano | Se acepta por compatibilidad y no tiene efecto |

El docstring del módulo indica que `tts_enabled` vale `true` por defecto; el código hace lo contrario. Rige el código.

Frames del servidor al cliente:

| Frame | Cuándo se envía |
|---|---|
| `{"type": "assistant_ack", "content"}` | Solo en la web: texto breve del clasificador ("Analizando…") mientras trabaja el agente |
| `{"type": "tool_call", "name", "args", "result"}` | Por cada herramienta ejecutada, en vivo |
| `{"type": "ack", "conversation_id"}` | Si la conversación es nueva o el backend la reemplazó |
| `{"type": "assistant_message", "message_id", "content", "tool_calls"}` | Respuesta final; incluye todas las llamadas a herramientas para que el cliente arme las tarjetas desde un único frame |
| Frame binario | MP3 de la respuesta, justo después de `assistant_message`, si `tts_enabled` es verdadero y hay texto |
| `{"type": "error", "message"}` | Error de validación o del pipeline |

La conexión procesa un turno a la vez y cada turno abre su propia sesión de base de datos. Los errores de síntesis de voz solo se registran en el log; el cliente recibe el texto sin audio.

### 3.4 Otros endpoints del asistente

| Endpoint | Archivo | Uso |
|---|---|---|
| `WS /api/stt/ws` | [stt_ws.py](../Backend/src/bovapp/api/stt_ws.py) | Proxy hacia ElevenLabs Scribe en tiempo real (web y Android) |
| `POST /api/stt/transcribe` | [stt_ws.py](../Backend/src/bovapp/api/stt_ws.py) | Transcripción por lotes de un audio completo (Android) |
| `POST /api/tts` | [tts.py](../Backend/src/bovapp/api/tts.py) | Síntesis de un texto de hasta 2000 caracteres |
| `POST /api/voice/confirm` | [voice.py](../Backend/src/bovapp/api/voice.py) | Ejecución real de una previsualización de voz |
| `/api/conversations` | [conversations.py](../Backend/src/bovapp/api/conversations.py) | Listado, detalle, creación y borrado de conversaciones |
| `POST /api/uploads/pdf` | [uploads.py](../Backend/src/bovapp/api/uploads.py) | Adjuntos temporales del chat (acepta más tipos que PDF) |
| `/api/slide-previews`, `/api/share`, `/api/documents` | Ver sección 12 | Presentaciones y documentos generados |
| `/api/dashboard/insights/*` | [dashboard.py](../Backend/src/bovapp/api/dashboard.py) | Análisis automáticos del dashboard |

---

## 4. Turno de chat: `run_chat_turn`

La función `run_chat_turn` de [pipeline.py](../Backend/src/bovapp/services/pipeline.py) ejecuta un turno completo y lo persiste. Recibe la sesión de base de datos, el identificador de conversación, el mensaje, los adjuntos, dos callbacks (`on_ack` y `on_tool_call`) y las banderas `quick_mode` y `slides_mode` (esta última sin efecto desde la unificación del flujo de presentaciones). Devuelve un `ChatResult` con los identificadores de los mensajes, el texto final y las llamadas a herramientas.

Pasos:

1. Calcula la fecha de hoy en la zona `America/Lima` y obtiene el `display_name` del usuario para que Sia lo llame por su nombre (si no existe, usa "el usuario").
2. Construye el prefijo de adjuntos (sección 4.1). Ese prefijo lo ven solo los modelos; en la base de datos se guarda el mensaje limpio.
3. Carga la conversación o crea una nueva con título tomado de los primeros 50 caracteres del mensaje. Si el identificador no existe o pertenece a otro usuario, en la web se produce un error; en modo rápido se crea una conversación nueva sin avisar (caso de una conversación borrada desde la web mientras el teléfono la tenía en caché).
4. Persiste el mensaje del usuario y carga el historial previo.
5. En la web ejecuta el clasificador de intención; en modo rápido lo omite.
6. Si la intención es charla (`chitchat`), responde directamente sin agente ni redactor.
7. En otro caso ejecuta el agente. Si el clasificador omitió los marcadores de adjunto en la instrucción reformulada, el pipeline los vuelve a agregar al final.
8. En la web pasa el resultado por el redactor final; en modo rápido aplica `humanize_for_voice` (sección 8.11).
9. Persiste el mensaje del asistente con el texto, las llamadas a herramientas (`[{name, args, result}]`), la etiqueta de modelo y la suma de tokens de todas las etapas.

```mermaid
sequenceDiagram
    participant C as Cliente web
    participant W as chat_ws
    participant P as run_chat_turn
    participant I as Clasificador OpenAI
    participant A as Agente DeepSeek
    participant T as execute_tool
    participant F as Redactor OpenAI
    participant DB as PostgreSQL
    C->>W: user_message
    W->>P: run_chat_turn
    P->>DB: guarda mensaje del usuario y lee historial
    P->>I: mensaje, historial reciente y fecha
    I-->>P: kind, acknowledgment, instruction
    P-->>C: assistant_ack
    P->>A: prompt, historial e instrucción
    loop hasta 12 iteraciones
        A-->>P: tool_calls
        P->>T: ejecuta cada herramienta
        T->>DB: lee o escribe
        P-->>C: tool_call
        P->>A: resultados de las herramientas
    end
    A-->>P: texto final
    P->>F: pedido, texto del agente y resumen técnico
    F-->>P: respuesta redactada
    P->>DB: guarda mensaje del asistente
    W-->>C: assistant_message
    W-->>C: audio MP3 si tts_enabled
```

### 4.1 Prefijo de adjuntos

`_build_attachment_prefix` genera un bloque `[Adjuntos del usuario en este mensaje: ...]` con una línea por adjunto:

- Factura (`invoice_id`): marcador `[factura:N]` con la indicación de procesarla con `process_invoice`.
- Archivo temporal (`file_id`): marcador `[adjunto_pdf:ID]` con nombre, número de páginas, diapositivas u hojas (en DOCX y XML solo una etiqueta genérica), tamaño y tipo. El marcador conserva el nombre histórico "pdf" aunque el archivo sea DOCX, PPTX, XLSX, XML o imagen.
- Archivo expirado: el marcador indica que no se encontró y que se pida al usuario volver a subirlo.

### 4.2 Clasificador de intención

[intent.py](../Backend/src/bovapp/services/intent.py) envía a OpenAI el prompt del clasificador, los últimos 6 mensajes (las respuestas del asistente se recortan a 240 caracteres) y el mensaje actual, y espera un JSON con `kind` (`chitchat` o `execute`), `acknowledgment`, `final_response` e `instruction`. La instrucción es el pedido reformulado de forma autosuficiente, con las fechas relativas ya resueltas.

El clasificador es tolerante a fallos: si OpenAI falla o el JSON no se puede leer, el turno continúa como `execute` con el mensaje original y el aviso "Pensando…". Además, el pipeline aplica una regla determinista: si el clasificador marcó como `execute` un mensaje que es solo un saludo o un agradecimiento (conjuntos `_PURE_GREETINGS` y `_PURE_THANKS`, hasta 30 caracteres), el turno se convierte en charla con una respuesta fija.

### 4.3 Redactor final

[formatter.py](../Backend/src/bovapp/services/formatter.py) recibe el pedido original, el texto del agente y un resumen técnico de las herramientas (`nombre: OK`, `consulta hecha` o `ERROR`) y devuelve una respuesta natural y breve. Si OpenAI falla, se usa el texto del agente sin cambios. No elimina Markdown porque la web lo renderiza con `react-markdown` y GFM.

### 4.4 Persistencia de conversaciones

Web y voz comparten las tablas `conversations` y `messages`. En la práctica solo se guardan mensajes con rol `user` y `assistant`; las llamadas a herramientas viajan dentro del mensaje del asistente en la columna `tool_calls`. En voz se guardan también las previsualizaciones (`preview: true`), aunque el usuario nunca las confirme. La columna `model` registra el camino seguido: `openai-intent` (charla), `deepseek+openai` (web) o `gpt-5-mini-quick` (voz).

---

## 5. El agente

`run_agent` en [agent.py](../Backend/src/bovapp/services/agent.py) implementa el ciclo de razonamiento con herramientas. Devuelve un `AgentResult` con el texto final, la lista de `ToolCallRecord(name, args, result)`, los mensajes crudos del modelo y los tokens consumidos.

### 5.1 Construcción de los mensajes

La conversación enviada al modelo tiene tres partes:

1. Un mensaje `system` generado por `agent_prompt` (sección 9), que en voz incluye además la flota del usuario y el apéndice de voz.
2. El historial: de los últimos 30 mensajes guardados (`MAX_HISTORY_MESSAGES`), los de rol `user` o `assistant` con texto. Las llamadas a herramientas de turnos anteriores no se reenvían, porque se guardan en un formato propio pensado para el frontend y no en el formato de function calling.
3. La instrucción del turno como mensaje `user`.

### 5.2 Ciclo de iteraciones

```mermaid
flowchart TD
    A["Construir mensajes: system, historial, instrucción"] --> B{"Iteración menor a 12"}
    B -->|"No"| Z["Devolver el último texto útil o el mensaje de pedido demasiado complejo"]
    B -->|"Sí"| C["Llamar al modelo con las herramientas activas"]
    C -->|"LLMError"| E["Respuesta de respaldo"]
    C --> D{"La respuesta trae tool_calls"}
    D -->|"No"| F["Texto final"]
    D -->|"Sí"| G["Ejecutar cada herramienta con execute_tool"]
    G --> H["Notificar on_tool_call y agregar el resultado como mensaje tool"]
    H --> Q{"Modo rápido y ronda confirmable"}
    Q -->|"Sí"| R["Cierre del turno de voz, sección 8.6"]
    Q -->|"No"| B
```

En cada iteración:

- Se llama al modelo con `temperature=0.2` (que en voz se descarta por usar esfuerzo de razonamiento, ver sección 10.2) y la lista de herramientas activa (25 en la web, 13 en voz). En voz, la primera llamada usa `tool_choice="required"`; el resto usa la elección automática.
- Se acumulan los tokens reportados por el proveedor.
- Si la respuesta no trae llamadas a herramientas, su texto es la respuesta final (o "Listo." si viene vacío).
- Si trae llamadas, se ejecutan en orden. Los argumentos que no son JSON válido se reemplazan por un objeto vacío. Cada resultado se notifica al cliente mediante `on_tool_call` (las excepciones del callback se ignoran para no interrumpir el agente) y se agrega al historial como mensaje `tool`.

`MAX_ITERATIONS = 12` es un fusible de seguridad. Un comentario del código registra que antes era 6 y se aumentó porque las consultas complejas (varios buses, cálculos mes a mes) necesitan más rondas.

### 5.3 Manejo de errores

- Si el proveedor falla (`LLMError`) en el chat completo (web y Android), el usuario nunca ve el error crudo del proveedor (suele ser JSON en inglés); el detalle queda en el registro y `_friendly_llm_error` responde según la causa: "Sia tardó demasiado en responder. Inténtalo de nuevo en un momento." (tiempo agotado), "No pude conectarme con el motor de Sia. Revisa tu conexión e inténtalo de nuevo." (error de red), "Sia no está disponible por un problema de configuración del servidor. Avísale al administrador." (HTTP 401 o 403), "Sia está con mucha demanda. Inténtalo de nuevo en un minuto." (429), "El motor de Sia no está disponible ahora. Inténtalo de nuevo en unos minutos." (500 o más), "No pude procesar este mensaje. Intenta decirlo de otra forma." (400) y, en cualquier otro caso, "Tuve un problema técnico y no pude responder. Inténtalo de nuevo en un momento."
- En voz nunca se lee el error crudo: si ya había previsualizaciones válidas se conservan y se agrega "Tuve un problema técnico; si falta algo, repítemelo."; si no había nada, se responde "Tuve un problema técnico. Inténtalo de nuevo en un momento."
- Si se agotan las 12 iteraciones, se devuelve el último texto no vacío que haya producido el modelo o, en su defecto, un mensaje que pide dividir el pedido en partes más pequeñas.

---

## 6. Catálogo de herramientas

Los esquemas JSON de las herramientas están en [tool_schemas.py](../Backend/src/bovapp/services/tool_schemas.py) (lista `TOOLS`) y sus implementaciones en [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py) (diccionario `TOOL_EXECUTORS`). La separación permite que las descripciones, escritas para que las lea el modelo, evolucionen sin tocar la lógica.

### 6.1 Herramientas disponibles

Tipos: **L** lectura, **E** escritura en base de datos, **G** generación de archivos, **I** efecto solo en la interfaz. **Voz** indica si la herramienta está en el conjunto del modo rápido. **Dry run** indica si admite previsualización sin escribir.

| # | Herramienta | Tipo | Voz | Dry run | Propósito |
|---|---|---|---|---|---|
| 1 | `list_buses` | L | No | No | Lista los buses del usuario con id, alias, placa y modelo |
| 2 | `query_calendar` | L | Sí | No | Resumen mensual de un bus: días trabajados, tarifa vigente y por día, ingresos, extras, gastos propios y compartidos, ganancia líquida, nota del mes |
| 3 | `query_dashboard` | L | Sí | No | Totales de un rango de fechas: ganancia bruta, gastos, ganancia líquida y días trabajados |
| 4 | `query_projection` | L | Sí | No | Proyección de 1 a 24 meses a partir del promedio de los últimos meses cerrados |
| 5 | `register_expense` | E | Sí | Sí | Registra un gasto de un bus, compartido entre buses o general (extracurricular) |
| 6 | `register_extra_income` | E | Sí | Sí | Registra un ingreso extra de un bus |
| 7 | `mark_day` | E | Sí | Sí | Marca un día como trabajado o no trabajado y congela la tarifa vigente |
| 8 | `set_day_note` | E | Sí | No | Guarda la nota de un día ya registrado |
| 9 | `set_month_note` | E | Sí | No | Crea o actualiza la nota mensual de un bus |
| 10 | `change_tarifa` | E | Sí | Sí | Aplica una tarifa nueva a un rango de fechas y reasigna los días afectados |
| 11 | `delete_expense` | E | Sí | No | Borra un gasto y devuelve una copia de lo borrado |
| 12 | `delete_extra_income` | E | Sí | No | Borra un ingreso extra |
| 13 | `ask_report_format` | I | No | No | Muestra en la web la tarjeta para elegir entre presentación, documento formal o ambos |
| 14 | `generate_business_document` | G | No | No | Genera un documento de negocio en DOCX y/o PDF (ambos por defecto) a partir de Markdown |
| 15 | `generar_preliminar_factura` | G y E | No | No | Genera la preliminar de una factura (pre-factura para que el cliente la apruebe) con el monto del calendario o uno dictado; guarda el historial con su correlativo y puede crear el cliente o guardar la cuenta de detracciones. Con `solo_calculo` solo calcula |
| 16 | `generate_slide_preview` | G | No | No | Renderiza las diapositivas pedidas (de 1 a 30 según el esquema) y guarda una previsualización |
| 17 | `get_business_profile` | L | No | No | Devuelve los datos de la empresa del usuario |
| 18 | `analyze_uploaded_pdf` | L | No | No | Lee un adjunto temporal del chat, con visión para imágenes y PDF escaneados |
| 19 | `process_invoice` | L | No | No | Devuelve los datos del OCR de una factura ya subida |
| 20 | `register_invoice_expense` | E | No | No | Registra una factura como gasto |
| 21 | `register_invoice_income` | E | No | No | Registra una factura como ingreso |
| 22 | `list_documents` | L | Sí | No | Lista documentos de la biblioteca con filtros |
| 23 | `read_document` | L | No | No | Devuelve el texto extraído de un documento (20 000 caracteres por defecto, 50 000 como máximo) |
| 24 | `update_document_expiry` | E | No | No | Guarda o borra la fecha de vencimiento de un documento |
| 25 | `find_expiring_documents` | L | Sí | No | Documentos que vencen en los próximos N días (por defecto 45) |

`generar_preliminar_factura` es la única herramienta con nombre en español y la única que rechaza los parámetros que no están en su esquema (un nombre mal escrito devuelve un error en lugar de ignorarse). Su lógica no vive en [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py), que solo delega, sino en [preliminares_bovapp.py](../Backend/src/bovapp/services/preliminares_bovapp.py); sus argumentos y su resultado se detallan en [Preliminares de factura](16-preliminares-de-factura.md), sección 8.

La descripción de `query_dashboard` promete un ranking de buses y un desglose por categoría que la implementación no devuelve: solo entrega los totales listados.

Existen dos funciones que no están registradas como herramientas ni se invocan desde otra parte del código: `_exec_generate_document` y `_exec_confirm_data_for_document`, en desuso desde la unificación del flujo de presentaciones. Un comentario de `TOOL_EXECUTORS` afirma que la primera la usa `POST /api/slide-previews/{id}/export`, pero ese endpoint y `POST /api/documents/generate` llaman directamente a `generate_document` de [documents.py](../Backend/src/bovapp/services/documents.py).

### 6.2 Ejecución: `execute_tool`

`execute_tool(name, args, db, *, user_id, dry_run)` es el único punto de entrada:

- Una herramienta desconocida devuelve `{"error": "Tool 'x' desconocida"}`.
- Toda herramienta recibe el `user_id`, y las que consultan la base de datos filtran por él.
- Con `dry_run=True`, solo las herramientas del conjunto `_DRY_RUN_AWARE_TOOLS` (`register_expense`, `register_extra_income`, `mark_day`, `change_tarifa`) devuelven una previsualización sin escribir. Las demás se ejecutan normalmente aunque `dry_run` sea verdadero.
- Cualquier excepción se convierte en `{"error": "Error ejecutando 'x': ..."}`. Los errores se devuelven al modelo como resultado, de modo que este puede corregir los argumentos o explicar el problema.
- Las herramientas de escritura hacen `commit` por sí mismas; en la web cada escritura queda guardada en el momento en que el modelo la invoca.

### 6.3 Reglas de validación compartidas

- **Resolución del bus** (`_resolve_bus`): acepta `bus_id`, `bus_alias`, `alias` o `bus`; cada valor se prueba como id numérico y luego como alias sin distinguir mayúsculas. Si falla, el error enumera los buses disponibles.
- **Alcance del gasto**: `scope` puede ser `un_bus`, `varios_buses`, `todos_los_buses` o `extracurricular`. Si no viene, se infiere: con reparto entre buses es `varios_buses`, con bus es `un_bus` y sin bus es `extracurricular`.
- **Reparto**: `todos_los_buses` sin partes explícitas reparte en partes iguales entre todos los buses; `_equal_split_cents` reparte en céntimos exactos y asigna el residuo a los primeros. Las partes deben sumar exactamente el monto.
- **Categoría tolerante**: `_normalize_expense_category` ignora mayúsculas, tildes, plurales y sinónimos frecuentes (por ejemplo "gasolina" o "diesel" se convierten en `combustible`). Lo que no se reconoce se registra como `otro` sin error, para no provocar reintentos del modelo que aumenten la latencia en voz.
- **Monto obligatorio**: un gasto o ingreso con monto menor o igual a cero se rechaza con un mensaje que pide al modelo preguntar el monto en lugar de registrar S/ 0.
- **Tarifas**: `mark_day` guarda la tarifa vigente en el registro del día; `change_tarifa` recorta, divide o elimina las tarifas que se superponen con el rango nuevo, conserva por defecto las tarifas de un solo día, reasigna los días del rango y actualiza las tarifas mensuales de los meses cubiertos por completo. Las reglas de negocio se detallan en [Modelo de datos](05-modelo-de-datos.md).

---

## 7. Pipeline de voz completo

Esta sección sigue un comando de voz desde que el usuario presiona el micrófono en Android hasta que los datos quedan guardados.

### 7.1 Captura de audio

`AudioRecorder` usa `AudioRecord` con la fuente `VOICE_RECOGNITION`, 16 000 Hz, mono y PCM de 16 bits. Lee bloques de 1600 muestras (100 ms), los publica en un flujo para el envío en vivo y además acumula todo el audio de la sesión para un eventual reenvío por lotes. La amplitud (RMS normalizada y suavizada con un promedio exponencial de factor 0.55) alimenta la animación de la pantalla. No se aplican efectos de supresión de ruido adicionales porque la fuente `VOICE_RECOGNITION` ya los incorpora.

Al empezar a grabar, el ViewModel conecta a la vez el WebSocket de transcripción y el del chat, de modo que el establecimiento de la conexión del chat queda fuera del camino crítico. Si el token de acceso está vencido, primero lo renueva.

### 7.2 Transcripción en tiempo real

El backend actúa como proxy para no exponer la clave de ElevenLabs en los clientes. `WS /api/stt/ws` autentica igual que el chat y abre una sesión con Scribe en tiempo real configurada por `SttConfig` en [stt.py](../Backend/src/bovapp/services/stt.py):

| Parámetro | Valor |
|---|---|
| Modelo | `scribe_v2_realtime` |
| Idioma | `es` (se puede cambiar con `?lang=`) |
| Formato | `pcm_16000` |
| Confirmación de segmentos | `vad` (detección de silencio) |
| Umbral de silencio | 1.2 s (un comentario indica que 1.0 s cortaba frases) |

Dos tareas concurrentes trasladan los mensajes. Hacia el proveedor, cada frame binario de audio se convierte en un JSON `input_audio_chunk` con el audio en base64, y el mensaje `{"type": "stop"}` envía una confirmación (`commit`) final. Según el código, al procesar `stop` la tarea de subida termina y el proxy cancela la de bajada (`asyncio.wait` con `FIRST_COMPLETED`) y cierra la sesión, por lo que la transcripción que produzca ese último commit puede no llegar al cliente, aunque un comentario del código supone lo contrario; no se verificó en ejecución. Hacia el cliente, `session_started` se traduce en `ready`, `partial_transcript` en `partial`, `committed_transcript` en `final` y cualquiera de los 13 tipos de error del proveedor en `error`. El proxy envía un `ready` preliminar al abrir la sesión y otro al recibir `session_started`. En Android, `SttClient` guarda en un búfer hasta 100 bloques de audio (unos 10 s) mientras llega el `ready`.

### 7.3 Decisión al soltar el micrófono y transcripción por lotes

Al soltar el micrófono (o tocarlo de nuevo), `stopRecording` detiene la captura, envía `stop` al WebSocket de transcripción y lo cierra 400 ms después (`FAST_CLOSE_DELAY_MS`). Luego decide:

- **Camino rápido**: si la transcripción en tiempo real ya produjo texto, se envía de inmediato al chat. Un comentario del ViewModel explica que el reenvío por lotes usaba el mismo modelo, costaba varios segundos y no reconocía mejor los alias de los buses; la tarjeta de confirmación actúa como red de seguridad.
- **Respaldo**: si no hubo texto pero sí audio, el PCM se envuelve en WAV y se envía a `POST /api/stt/transcribe`, que lo transcribe con `scribe_v2` (tiempo límite de 30 s, máximo 5 MB con 413 si se supera, 422 si está vacío, 502 si falla el proveedor).
- Si no se capturó audio, la pantalla vuelve al estado inicial.

### 7.4 Envío al agente

El texto se envía por el WebSocket del chat con `quick_mode: true`, el `conversation_id` guardado (o `null`), la preferencia `tts_enabled` y los adjuntos pendientes. Si el WebSocket no está abierto, el cliente espera hasta 5 s antes de mostrar "No se pudo conectar con Sia.". En el servidor el turno sigue el modo rápido descrito en la sección 8.

### 7.5 Respuesta, tarjetas y voz

- Los frames `tool_call` llegan en vivo, pero el cliente toma como fuente de verdad la lista `tool_calls` incluida en `assistant_message`. Así se evitan tarjetas fantasma por frames que lleguen desordenados.
- Android filtra las herramientas de escritura (`MUTATING_TOOLS`, igual a `_DRY_RUN_AWARE_TOOLS`) para armar una tarjeta por ítem. Si no hay ítems, la respuesta es una consulta y se muestra como subtítulo.
- Si la voz de respuesta está activa, el backend aplica `numbers_to_spoken` al texto y sintetiza el MP3 con velocidad 1.2. El cliente espera el audio hasta 15 s antes de cerrar el WebSocket.

### 7.6 Síntesis de voz

`synthesize` en [tts.py](../Backend/src/bovapp/services/tts.py) llama a `POST https://api.elevenlabs.io/v1/text-to-speech/{voice_id}` con salida `mp3_44100_128`, `stability` 0.5, `similarity_boost` 0.75, `style` 0.0, refuerzo de hablante activado y velocidad acotada al rango [0.7, 1.2]. La síntesis no es en streaming y tiene un tiempo límite de 60 s. El chat web usa velocidad 1.0 y la voz de Android 1.2. El endpoint `POST /api/tts` usa la misma función sin conversión de números; Android lo emplea para leer el aviso que acompaña la previsualización de una factura.

`numbers_to_spoken` convierte, en este orden, fechas ISO (`2026-01-04`), fechas con barra (`04/01`), montos con `S/` ("cinco mil doscientos setenta y cuatro soles con un céntimo") y porcentajes. Los alias como `k1r` no se tocan.

### 7.7 Confirmación

Cuando el usuario toca "Listo", la app envía `POST /api/voice/confirm` por cada ítem, en secuencia, con `tool_name` y `args`. Si un ítem falla, se detiene, informa cuántos se guardaron y retira de la tarjeta los ya guardados para que un segundo "Listo" no los duplique. Las llamadas se ejecutan en un ámbito de corrutinas que sobrevive al cierre de la pantalla, de modo que la escritura termina aunque el usuario salga de Sia. "Repetir" descarta la previsualización sin registrar gastos, ingresos, días ni tarifas; la previsualización solo queda en el historial de la conversación (sección 4.4). El detalle del servidor está en la sección 8.12.

```mermaid
sequenceDiagram
    participant U as Usuario
    participant APP as App Android
    participant STT as Proxy STT
    participant EL as ElevenLabs
    participant CHAT as chat_ws
    participant AG as Agente gpt-5-mini
    participant V as voice/confirm
    participant DB as PostgreSQL
    U->>APP: mantiene presionado el micrófono
    APP->>STT: abre WS de transcripción
    APP->>CHAT: abre WS del chat por adelantado
    APP->>STT: bloques PCM de 100 ms
    STT->>EL: input_audio_chunk en base64
    EL-->>STT: parciales y finales
    STT-->>APP: partial y final
    U->>APP: suelta el micrófono
    APP->>CHAT: user_message con quick_mode true
    CHAT->>AG: prompt con flota, 13 herramientas, tool_choice required
    AG-->>CHAT: llamadas de escritura
    CHAT->>DB: solo lectura, previsualización en dry run
    CHAT-->>APP: tool_call por cada previsualización
    CHAT-->>APP: assistant_message con texto determinista
    CHAT->>EL: síntesis del texto a velocidad 1.2 si tts_enabled
    CHAT-->>APP: audio MP3 si tts_enabled
    APP-->>U: tarjeta, audio y botón Listo
    U->>APP: toca Listo
    loop por cada ítem
        APP->>V: tool_name y args
        V->>DB: ejecución real sin LLM
        V-->>APP: ok y resultado
    end
```

---

## 8. Modo rápido de voz

El modo rápido existe para que el asistente por voz responda en el menor tiempo posible y, al mismo tiempo, no registre gastos, ingresos, días ni tarifas sin que el usuario lo vea y lo confirme (los borrados y las notas quedan fuera de esta garantía; ver sección 15). Solo lo usa Android.

### 8.1 Diferencias con el chat web

| Aspecto | Chat web | Voz (`quick_mode = true`) |
|---|---|---|
| Clasificador de intención | Sí (OpenAI) | No |
| Modelo del agente | `deepseek-v4-pro` | `gpt-5-mini` con `reasoning_effort="minimal"` |
| Herramientas | 24 | 13 |
| Flota en el prompt | No (usa `list_buses`) | Sí (`_fleet_context`) |
| `tool_choice` en la primera llamada | Automático | `required` |
| Escrituras | Inmediatas | Previsualización y confirmación posterior |
| Texto final | Redactado por el modelo y reescrito por el redactor | Síntesis determinista (rondas confirmables) o texto del modelo; en ambos casos pasa por `humanize_for_voice` |
| Velocidad de la voz | 1.0 | 1.2 |
| Conversación inexistente | Error | Se crea una nueva |
| Etiqueta `Message.model` | `deepseek+openai` | `gpt-5-mini-quick` |

### 8.2 Modelo, razonamiento y elección de herramienta

El agente de voz usa `gpt-5-mini` (valor fijo en el código, no configurable) con `reasoning_effort="minimal"`. El comentario del código registra una medición en producción: con esfuerzo `low` o `medium` el modelo tardaba unos 9 s antes de responder, frente a unos 0.4 a 1 s con `minimal`. El razonamiento dejó de ser necesario porque las escrituras ya no usan la redacción del modelo (sección 8.10) y las consultas pasan por un limpiador determinista.

La primera llamada fuerza `tool_choice="required"`. Se introdujo para corregir un fallo en el que el modelo narraba la acción ("voy a registrar…") sin invocar la herramienta, de modo que la tarjeta no aparecía. Las rondas siguientes vuelven a la elección automática para permitir cerrar con texto.

### 8.3 Inyección de la flota

`_fleet_context` hace una consulta a la tabla de buses del usuario y `agent_prompt` inserta, después del prompt base del agente y antes del apéndice de voz, un bloque "FLOTA ACTUAL DEL USUARIO" con una línea por bus (alias, `bus_id` y placa). El bloque indica usar esos datos directamente, no llamar a `list_buses` y, si el usuario nombra un bus que no figura, no inventarlo ni negarlo de forma tajante, porque el reconocimiento de voz suele deformar los nombres. Según el comentario del código, esta consulta cuesta unos 10 ms frente a los 1 a 2 s de una ronda adicional del modelo.

### 8.4 Herramientas disponibles en voz

`_QUICK_MODE_TOOL_NAMES` contiene `register_expense`, `register_extra_income`, `mark_day`, `change_tarifa`, `set_day_note`, `set_month_note`, `delete_expense`, `delete_extra_income`, `query_calendar`, `query_dashboard`, `query_projection`, `list_documents` y `find_expiring_documents`. Se excluyen `list_buses` (la flota ya está en el prompt) y las herramientas de reportes, presentaciones, facturas, preliminares de factura y documentos extensos, cuyos esquemas son grandes y aumentan el tiempo de procesamiento de la entrada.

### 8.5 Dry run y previsualizaciones

En modo rápido el agente llama a `execute_tool` con `dry_run=True`. Las cuatro herramientas que lo admiten validan los datos (bus, monto, reparto, fechas) sin escribir y devuelven una previsualización con `preview: true` y sin identificador. En `register_expense` y `register_extra_income` tiene la misma forma que el resultado real; `mark_day` y `change_tarifa` devuelven un resumen propio (por ejemplo, `change_tarifa` no calcula qué tarifas ni qué días cambiarían). Una previsualización fallida (con `error` o sin `preview`) no se notifica al cliente por `on_tool_call`: Android la habría mostrado como tarjeta y la confirmación posterior habría devuelto 422. En su lugar, el modelo explica el problema en su texto.

### 8.6 Corto-circuito tras una ronda confirmable

Después de cada ronda, `_is_confirmable_round` devuelve verdadero si todas las herramientas de la ronda admiten dry run y todas produjeron una previsualización válida. En ese caso el agente no vuelve a llamar al modelo para redactar la confirmación: pasa directamente al cierre del turno (`_complete_quick_turn`). Lo habitual es que ocurra en la primera ronda, de modo que la tarjeta queda lista después de una sola llamada al modelo. Si la ronda mezcla lecturas, contiene previsualizaciones fallidas o herramientas sin dry run (borrados, notas), el ciclo continúa de la forma habitual.

```mermaid
flowchart TD
    A["Ronda con solo previsualizaciones válidas"] --> B["Limpiar y deduplicar: _finalize_quick_mutations"]
    B --> C{"Verificación aplicable"}
    C -->|"No: sin previsualizaciones, autocorrección o adjuntos"| S["Sintetizar confirmación"]
    C -->|"Sí"| D["Extraer montos dichos y compararlos con los registrados"]
    D --> E{"Faltan montos"}
    E -->|"No"| S
    E -->|"Sí"| F["Ronda de recuperación: tool_choice auto, límite 6 s"]
    F --> G["Aceptar solo previsualizaciones que cubran un monto pendiente"]
    G --> H{"Siguen faltando"}
    H -->|"No"| S
    H -->|"Sí"| I["Agregar aviso de montos no registrados"]
    I --> S
    S --> T["Texto final con cierre: Toca Listo para guardar"]
```

### 8.7 Limpieza y deduplicación

`_finalize_quick_mutations` deja en la respuesta solo lo que el cliente debe mostrar y confirmar:

- Quita las previsualizaciones fallidas, también de lo que se persiste.
- Si el modelo vuelve a emitir en una ronda posterior una previsualización idéntica a una anterior, conserva solo la más reciente. La clave de comparación combina herramienta, bus, alcance, monto normalizado a dos decimales, categoría, fecha, estado de trabajo y fecha de vigencia. Dos ítems idénticos dentro de la misma ronda ("10 de cochera y 10 de cochera") se respetan como dos gastos.

### 8.8 Verificación de completitud

El 27 de septiembre de 2026 se detectó que el comando "Apúntame 500 soles de combustible para el P2R y 62 soles de peajes" producía una sola llamada a `register_expense` por S/ 500; el corto-circuito confirmaba en la primera ronda y el S/ 62 se perdía sin aviso. Para evitarlo se creó [quick_completeness.py](../Backend/src/bovapp/services/quick_completeness.py), un módulo puro (solo biblioteca estándar) que compara los montos que el usuario dijo con los que quedaron en las previsualizaciones.

El criterio es conservador. Un falso negativo reproduce el comportamiento anterior; un falso positivo cuesta, como máximo, una llamada adicional al modelo y una tarjeta visible que el usuario puede quitar. Nada se guarda sin "Listo".

**Detección de montos** (`extract_money_mentions`). Tras normalizar el texto (sin tildes, en minúsculas y con las variantes de "S/" unificadas), solo cuenta números con contexto fuerte de dinero:

- prefijo `S/`;
- palabra `soles`, `sol`, `lucas` o `luquitas`;
- número seguido de "de", "en", "para", "del" o "por concepto de" y un rubro conocido de una lista de alrededor de 90 palabras (combustible, peaje, cochera, repuestos, trámites, personal, comida, ingresos, etc.). Los meses no son rubros, para no confundir "5 de agosto" con un monto.

Reconoce formas como "2 mil 500" o "mil 500" e interpreta "1.500" como miles y "45.50" como decimal. Descarta números pegados a letras o barras (alias como P2R, placas, fechas), precios por unidad ("15 soles el galón", "300 cada una"), totales ("en total"), céntimos, porcentajes y los céntimos dichos como "62 con 50" o "12 soles 50" (el 50 no cuenta como monto aparte). Las repeticiones cercanas del mismo monto ("50 soles, sí, 50 soles de combustible") cuentan una sola vez.

**Casos en que no se verifica** (`should_skip_check`): si el mensaje trae adjuntos o contiene expresiones de autocorrección ("no, eran", "perdón", "mejor dicho", "o sea", "me equivoqué", "borra", "más bien", entre otras).

**Cobertura.** `register_expense` y `register_extra_income` cubren su monto (y, en gastos compartidos, cada parte); `change_tarifa` cubre la tarifa nueva; `mark_day` no cubre nada, porque su monto es la tarifa del día. Sin embargo, `drop_fare_mentions` descarta una mención sin rubro igual a la tarifa de un día marcado como trabajado ("el P2R trabajó hoy a 350 soles"). La comparación (`missing_mentions`) es una diferencia de multiconjuntos: cada registro cubre una sola mención. Después se descartan coincidencias aritméticas:

| Situación | Ejemplo | Resultado |
|---|---|---|
| Total anunciado sin rubro | "gasté 100 soles: 60 de combustible y 40 de peaje" | El 100 no se considera faltante |
| Montos fusionados | 200 de combustible y 10 de peaje registrados como un gasto de S/ 210 | Los dos montos se dan por cubiertos |
| Precio por cantidad | "2 llantas de 600 soles" registrado como S/ 1,200 | El 600 se da por cubierto (múltiplos de 2 a 20) |

### 8.9 Ronda de recuperación

Si faltan montos, `_recover_missing_items` hace una única llamada adicional al modelo:

- Agrega a la conversación un mensaje `system` titulado "VERIFICACIÓN AUTOMÁTICA (no es un mensaje del usuario)" con los montos faltantes y su fragmento de texto, lo ya registrado, y la instrucción de registrar cada faltante en la misma respuesta, con el bus nombrado en el comando (o como extracurricular si es un gasto administrativo) y la misma fecha de los ítems ya registrados, sin registrar correcciones, repeticiones, precios unitarios ni totales.
- Usa `tool_choice="auto"`, de modo que el modelo puede no llamar a nada si la detección fue un falso positivo.
- Tiene un límite de 6 s (`_RECOVERY_TIMEOUT_S`, con `asyncio.wait_for`). Un comentario indica que normalmente tarda entre 0.5 y 1.5 s.
- Filtra antes de ejecutar: solo acepta `register_expense`, `register_extra_income` y `change_tarifa` (`_RECOVERABLE_TOOLS`), siempre en dry run. Nunca ejecuta un borrado ni una nota.
- Acepta solo previsualizaciones válidas que cubran un monto todavía pendiente (`consume_mention`). Si el modelo repite el S/ 500 ya registrado o inventa un monto, se descarta.
- Cualquier excepción o tiempo agotado deja el turno con lo que ya había; las tarjetas existentes no se pierden.

Si después de la recuperación aún faltan montos, el texto final incluye un aviso como "Ojo: mencionaste S/ 62 y no lo anoté aparte; si era otro gasto, dímelo con su rubro.". El mismo aviso se agrega cuando el modelo cierra con texto en lugar de herramientas.

### 8.10 Síntesis determinista de la confirmación

`_synthesize_quick_confirmation` construye la frase que se muestra y se lee, a partir del mismo conjunto final de previsualizaciones que recibe el cliente, de modo que texto y tarjetas siempre coinciden:

| Herramienta | Plantilla |
|---|---|
| `register_expense` | "Registré S/ X en {categoría}{destino}." (destino: "para el {alias}", "para toda la flota", "repartido entre N buses" o "como gasto general") |
| `register_extra_income` | "Anoté un ingreso extra de S/ X para el {alias}: {descripción}." |
| `mark_day` | "Marqué el {alias} como trabajado o no trabajado hoy, ayer o el D de mes." |
| `change_tarifa` | "Dejé la tarifa del {alias} en S/ X." |

A las cláusulas se agregan, si existen, la pregunta del modelo por un monto faltante (`_model_question` conserva solo preguntas que contienen "cuánto", "monto", "precio" o "cost") y el aviso de faltantes, y siempre el cierre "Toca Listo para guardar.". Los montos se formatean con `format_soles` ("S/ 500", "S/ 62.50", "S/ 1,500"). En el camino habitual, sin montos faltantes, el cierre no hace ninguna llamada adicional al modelo.

### 8.11 Post-procesado para voz

`humanize_for_voice` se aplica al texto final de voz antes de persistirlo y enviarlo; el resultado se muestra en pantalla y se sintetiza. Convierte tablas Markdown en frases separadas por comas, quita viñetas y asteriscos, expande abreviaturas ("76GL" pasa a "76 galones"), pasa a minúsculas las palabras en mayúsculas de cuatro o más letras (conserva siglas cortas como los alias), reemplaza rayas y dos puntos por comas y convierte saltos de línea en pausas. Después, `chat_ws` aplica `numbers_to_spoken` solo al texto que se sintetiza.

### 8.12 Confirmación en el servidor

`POST /api/voice/confirm` ([voice.py](../Backend/src/bovapp/api/voice.py)) recibe `ConfirmRequest{tool_name, args}`:

- Devuelve 400 si `tool_name` no está en `_DRY_RUN_AWARE_TOOLS`; esa lista blanca impide usar el endpoint para ejecutar herramientas arbitrarias.
- Ejecuta la herramienta con `dry_run=False`, sin pasar por ningún modelo. El docstring estima unos 50 ms.
- Devuelve 422 con el mensaje en español si la herramienta responde con `error`, y 200 con `{ok: true, result}` si guarda.

Android permite editar la previsualización antes de confirmar (monto, categoría, fecha, detalle, bus), quitar ítems o agregar un gasto manual. Esos cambios modifican `args` en el cliente, aunque el docstring de `ConfirmRequest` indica que la app no debería modificarlos; el servidor vuelve a validar todo al ejecutar, pero no compara los argumentos con la previsualización original.

### 8.13 Evolución del modo rápido

| Fecha | Commit | Cambio |
|---|---|---|
| 2026-06-09 | `badacf3` | Primer modo rápido para Android con `gpt-4o-mini` y endpoints de voz |
| 2026-06-09 | `1761715` | Cambio a `gpt-5-mini` |
| 2026-09-01 | `a6d9317` | Inyección de la flota en el prompt |
| 2026-09-01 | `df617cd`, `bf5a5b9` | Corto-circuito tras el dry run |
| 2026-09-01 | `1a314eb`, `48c435a` | `reasoning_effort` en `low` y luego en `minimal` |
| 2026-09-01 | `77aca7d` | Recorte del conjunto de herramientas |
| 2026-09-01 | `4536bbf` | `tool_choice="required"` en la primera llamada |
| 2026-09-27 | Sin commit | Verificación de completitud y ronda de recuperación |

El docstring de `run_agent` todavía menciona `gpt-4o-mini`; el código usa `gpt-5-mini`.

---

## 9. Prompts

Todos los prompts del asistente están en [prompts.py](../Backend/src/bovapp/services/prompts.py). Se describen su estructura y sus reglas principales; no se transcriben.

### 9.1 Organización

| Plantilla | Función que la usa | Tamaño |
|---|---|---|
| `_INTENT_SYSTEM_TEMPLATE` | `intent_prompt(today, user_name)` | 20 325 caracteres |
| `_AGENT_SYSTEM_TEMPLATE` | `agent_prompt(today, user_name, slides_mode, quick_mode, fleet_context)` | 46 647 caracteres |
| `_PRELIMINARES_CAPACIDAD` y `_PRELIMINARES_BLOQUE` | `agent_prompt` con `quick_mode=False` (en voz quedan vacíos) | 198 y 4 406 caracteres |
| `_QUICK_MODE_APPENDIX` | `agent_prompt` con `quick_mode=True` | 13 691 caracteres |
| `_FORMATTER_SYSTEM_TEMPLATE` | `formatter_prompt(user_name)` | 7 078 caracteres |

Las fechas se inyectan con `date_context` de [timezone.py](../Backend/src/bovapp/services/timezone.py): `today_iso`, `today_long` (por ejemplo "lunes 28 de setiembre de 2026"), `yesterday_iso`, `month_name`, `year`, `month_start_iso` y `month_end_iso`, calculadas en la zona `America/Lima`. El prompt del agente incluye además un resumen del manifiesto de plantillas de presentaciones (`_slide_templates_summary`), que con el manifiesto actual suma unos 12 300 caracteres. En total, el prompt de sistema del agente ronda los 63 400 caracteres en el chat completo y los 72 500 en voz, más el bloque de flota. Las reglas de las preliminares de factura, agregadas en octubre de 2026, son las dos constantes `_PRELIMINARES_CAPACIDAD` y `_PRELIMINARES_BLOQUE` (unos 4 600 caracteres), que `agent_prompt` pone en sus marcadores solo en el chat completo, y unos 850 caracteres del clasificador, que la voz no usa. El prompt de voz sigue en unos 72 500 caracteres, igual que antes de las preliminares; el del chat completo medía unos 58 800.

### 9.2 Clasificador de intención

- Define a Sia como recepcionista virtual, con un tono cálido y profesional y una lista de palabras y jerga prohibidas.
- Especifica el JSON de salida y cómo decidir `kind`: saludos, agradecimientos y preguntas sobre Sia son charla con aviso vacío; pedidos de datos, registros, borrados o proyecciones son ejecución, con un aviso breve que varía ("Pensando…", "Analizando…", "Calculando…", etc.).
- Regla de seguimientos afirmativos: si el último mensaje del asistente ofrecía algo y el usuario responde "sí", la instrucción debe reformular la oferta completa.
- Reglas de resolución de fechas relativas y de contexto para que la instrucción sea autosuficiente, con ejemplos.
- Reglas para adjuntos (`[adjunto_pdf:...]` implica leerlo con `analyze_uploaded_pdf`) y facturas (`[factura:N]` implica `process_invoice` y no registrar hasta que el usuario elija).
- Excepción para las preliminares de factura: no convierte "semana 29 y 30" en fechas, para que el backend calcule el rango con los días trabajados, y copia tal cual el cliente, el tipo de viajes y lo que el usuario diga de monto, plazo, fecha de vencimiento, forma de pago, buses o formato.

### 9.3 Agente

Secciones en el orden en que aparecen:

1. Identidad y tono, con el nombre del usuario.
2. Formato: Markdown con negrita, listas y tablas GFM; sin encabezados ni enlaces inventados. "Cuadro" significa tabla. Entregar los datos en lugar de anunciarlos. Modo conciso cuando el usuario dice "solo". Cada fila de tabla en su propia línea.
3. Contexto del negocio: los alias de los ejemplos son ilustrativos; nunca afirmar que un bus no existe sin consultar `list_buses`; fecha actual; moneda en soles.
4. Reglas de uso de herramientas: fechas resueltas, uso de `bus_id` o `bus_alias`, varias operaciones en varias llamadas, categorías y diferencia entre `sueldo` y `adelanto_sueldo`, alcance de los gastos, ingresos extra y correcciones como borrado más registro nuevo.
5. Regla de ambigüedad de buses: en el chat escrito, un registro sin bus claro se pregunta.
6. Capacidades y limitaciones del asistente.
7. Adjuntos: leerlos siempre con `analyze_uploaded_pdf`.
8. Procesamiento de facturas: flujo paso a paso, extracción de datos sin registro, continuidad del `invoice_id` en turnos posteriores y gastos "sin bus".
9. Preliminares de factura (bloque "PRELIMINARES DE FACTURA", solo en el chat completo; en voz no se envía, igual que la línea de capacidad que la menciona): cuándo usar `generar_preliminar_factura` y no confundirla con las facturas subidas ni con los documentos de negocio; el modelo solo pasa datos y nunca calcula montos, vencimientos ni la descripción; cuándo usar cada argumento opcional (`monto` solo si el usuario dicta el monto, como número con punto decimal; uno solo entre `dias_credito`, `fecha_vencimiento` y `vence_mes_siguiente`, `semanas` con `desde` solo para fijar el inicio, `formato` con `factura_sunat` solo si piden la preliminar "como la factura"); qué hacer ante un `error`; la respuesta final con los avisos; la lista de ingresos cobrados en viajes internos; y `solo_calculo` para revisar antes de generar.
10. Elección de la herramienta de generación: ante un pedido ambiguo, `ask_report_format`; presentaciones con `generate_slide_preview`; contratos o cartas con `generate_business_document`.
11. Biblioteca de documentos y estrategia de vencimientos (si falta la fecha y hay texto, leer el documento y guardarla con `update_document_expiry`).
12. Documentos de negocio: sin cuestionarios previos, `[FALTANTE: ...]` para los datos que falten, consulta previa de `get_business_profile`.
13. Reportes y presentaciones: flujo único, capacidad por diapositiva, catálogo de plantillas, estructura exacta de los datos y errores frecuentes (gráficos nunca nulos, fila de totales, conclusiones).

### 9.4 Apéndice de voz

Se agrega al final del prompt del agente cuando `quick_mode` es verdadero:

- Cada mensaje es un comando: entender, ejecutar y responder breve.
- Español neutro peruano con tuteo; describe el patrón del voseo para prohibirlo sin escribir las formas prohibidas.
- Una llamada a herramienta por cada monto, todas en la misma respuesta; el bus nombrado aplica a todos los gastos del bus del comando; los gastos administrativos son extracurriculares.
- Prohibido preguntar, con una única excepción: si falta el monto, se pregunta en la misma respuesta en lugar de registrar S/ 0.
- Tabla de valores por defecto (categoría fuera del catálogo como `otro`, fecha de hoy, bus más parecido fonéticamente, etc.).
- Cierre obligatorio con "Toca Listo para guardar"; resolución del bus con la flota inyectada.
- Estilo de "secretaria al teléfono": sin tablas, listas ni encabezados; montos en formato `S/`; como máximo dos frases.
- Ejemplos de interpretación fonética de alias dictados.

### 9.5 Redactor final

Define un presentador final: tono, máximo 8 oraciones, montos con `S/`, fechas en lenguaje natural, sin repetir "registré"; excepción para tablas cuando el usuario pidió un cuadro; prohibición de escribir enlaces de descarga, porque la interfaz muestra una tarjeta aparte.

### 9.6 Observaciones sobre los prompts

- El prompt del agente (y el docstring de `run_agent`) mencionan todavía `generate_document` y `confirm_data_for_document`, que ya no son herramientas registradas. El prompt del redactor no las menciona.
- El prompt del agente afirma que la instrucción llega con las fechas resueltas; en voz no hay clasificador y el modelo debe resolverlas con la fecha inyectada.
- Algunas reglas piden revisar llamadas a herramientas de turnos anteriores (reutilizar un `invoice_id`, ajustar una presentación); como el historial solo reenvía texto (sección 5.1), el modelo depende de lo que haya quedado escrito en sus respuestas anteriores.
- En voz se envía el prompt web (sin las reglas de las preliminares) y el catálogo de presentaciones aunque esas herramientas no estén disponibles.
- Las cuatro plantillas (clasificador, agente, apéndice de voz y redactor) contienen en algún ejemplo o regla el nombre de pila del dueño escrito de forma fija, en lugar de la variable `user_name`, y un ejemplo del prompt del agente contiene datos de identificación reales del dueño y de la empresa. Ambos puntos deberían corregirse antes de usar el sistema con otros usuarios.

---

## 10. Cliente de modelos de lenguaje

[llm_clients.py](../Backend/src/bovapp/services/llm_clients.py) define `LLMClient`, un único cliente para APIs compatibles con Chat Completions de OpenAI. DeepSeek implementa la misma API, por lo que solo cambian la URL base, la clave y el modelo por defecto.

### 10.1 Instancias

| Instancia | URL base | Modelo por defecto | Esfuerzo de razonamiento por defecto | Tiempo límite |
|---|---|---|---|---|
| `openai_client()` | `https://api.openai.com/v1` | `openai_model` | `openai_reasoning_effort` (`high`) | 60 s |
| `deepseek_client()` | `https://api.deepseek.com/v1` | `deepseek_model` | Ninguno | 120 s |

Ambas son instancias únicas creadas en el primer uso. Si falta la clave, la llamada falla con `LLMError` y un mensaje que indica configurarla. Todas las llamadas son sin streaming: no existe `chat_stream`, aunque el docstring del módulo la anticipa. Cada intento abre un `httpx.AsyncClient` nuevo, sin reutilizar conexiones.

### 10.2 Parámetros de la petición

- **Esfuerzo de razonamiento.** Si el llamador pasa `reasoning_effort`, se usa ese valor. Si no, y el modelo es el por defecto, se usa el del cliente. Si el llamador indica otro modelo (por ejemplo `gpt-4o` para visión), no se envía.
- **Temperatura.** Solo se envía cuando no hay esfuerzo de razonamiento, porque los modelos con razonamiento la ignoran o la rechazan.
- **Límite de tokens.** Se envía como `max_completion_tokens` si hay razonamiento o el modelo empieza con `gpt-5`, `o1`, `o3` u `o4`; en otro caso, como `max_tokens`.

Consecuencia práctica: con la configuración por defecto, el clasificador, el redactor y el OCR de facturas en PDF con texto se ejecutan con esfuerzo `high` y su temperatura se descarta. Los análisis del dashboard piden `low` y el agente de voz `minimal`.

### 10.3 Reintentos

| Falla | Tratamiento |
|---|---|
| Tiempo agotado | Un solo reintento tras 0.5 s, porque cada intento ya consumió el tiempo límite completo |
| Otros errores de red (conexión cortada) | Hasta 2 reintentos con espera exponencial de 0.5 s y 1 s |
| HTTP 429, 500, 502, 503 o 504 | Hasta 2 reintentos con la misma espera |
| Otros HTTP 4xx | Sin reintento; `LLMError` con los primeros 500 caracteres de la respuesta |

### 10.4 Uso por componente

| Componente | Cliente | Modelo efectivo | Razonamiento | Temperatura | Límite de tokens |
|---|---|---|---|---|---|
| Clasificador | OpenAI | `gpt-5.4-mini` | `high` | Descartada | 1500 |
| Agente web | DeepSeek | `deepseek-v4-pro` | No se envía | 0.2 | Sin límite |
| Agente de voz y recuperación | OpenAI | `gpt-5-mini` | `minimal` | Descartada | Sin límite |
| Redactor | OpenAI | `gpt-5.4-mini` | `high` | Descartada | 1200 |
| Análisis del dashboard | OpenAI | `gpt-5.4-mini` | `low` | Descartada | 600 o 700 |
| Visión sobre adjuntos | OpenAI | `gpt-4o` | No se envía | 0.2 | 4000 |
| OCR de facturas por imagen | OpenAI | `gpt-4o` | No se envía | 0.1 | 6000 |
| OCR de facturas en PDF con texto | OpenAI | `gpt-5.4-mini` | `high` | Descartada | 6000 |
| OCR de documentos escaneados | OpenAI | `gpt-4o` | No se envía | 0.0 | 4000 |
| Extracción de vencimientos | DeepSeek | `deepseek-v4-pro` | No se envía | 0.0 | 1500 |

---

## 11. Visión por computadora y OCR

### 11.1 OCR de facturas

`analyze_invoice` en [invoices.py](../Backend/src/bovapp/services/invoices.py) elige el método según el tipo de archivo:

```mermaid
flowchart TD
    A["Archivo subido a POST /api/invoices"] --> B{"Tipo de archivo"}
    B -->|"XML"| C["Lectura UBL 2.1 de SUNAT sin IA"]
    B -->|"PDF"| D{"Texto vectorial de al menos 100 caracteres"}
    D -->|"Sí"| E["Modelo de texto con los primeros 8000 caracteres"]
    D -->|"No"| F["Rasterizar las 2 primeras páginas"]
    F --> G["Modelo de visión"]
    B -->|"Imagen"| G
    C --> H["Normalizar datos extraídos"]
    E --> H
    G --> H
    H --> I["Deducir gasto o ingreso comparando RUC con el perfil de la empresa"]
```

- **XML de SUNAT (UBL 2.1).** Se lee sin IA: serie y número, fecha de emisión, emisor (RUC y razón social), RUC del receptor, importe total, moneda e ítems. La confianza se fija en 1.0.
- **PDF con texto.** Si el texto extraído con PyMuPDF tiene al menos 100 caracteres, se envían sus primeros 8000 caracteres al modelo de texto, lo que resulta más económico que la visión.
- **Imagen o PDF escaneado.** Se envían las imágenes (las dos primeras páginas rasterizadas en el caso del PDF) al modelo de visión con detalle alto.
- El prompt `_VISION_SYSTEM_PROMPT` exige solo JSON con tipo (gasto, ingreso o indeterminado), emisor, RUC de 11 dígitos, serie, número, fecha ISO, monto total numérico, moneda (PEN, USD o EUR), descripción, ítems, categoría sugerida, confianza de 0 a 1 y notas sobre incertidumbres. Si la imagen no es un comprobante, pide devolver "indeterminado" con una nota.
- `_normalize_extracted` valida el resultado: RUC de exactamente 11 dígitos, conversión de fechas `DD/MM/YYYY`, números sin símbolos y moneda PEN por defecto.
- Cuando el comprobante queda indeterminado, `_resolve_invoice_kind` lo clasifica como ingreso si el emisor es la propia empresa y como gasto si la empresa es el receptor.

El endpoint `POST /api/invoices` ([invoices.py de la API](../Backend/src/bovapp/api/invoices.py)) acepta archivos de hasta 15 MB y calcula el SHA-256 del contenido antes del OCR: si coincide con una factura ya guardada y no se pasó `force`, devuelve el duplicado sin gastar una llamada al modelo. El OCR es de mejor esfuerzo: si falla, el archivo se guarda igual con una advertencia para completar los datos a mano. En el chat, `process_invoice` solo lee los datos guardados al subir; el OCR no se repite.

### 11.2 Adjuntos del chat

`analyze_uploaded_pdf` lee los archivos temporales subidos con `POST /api/uploads/pdf` (TTL de 1 h, máximo 10 MB). Al subir, el backend ya extrajo el texto: por página en PDF (PyMuPDF), global en DOCX, por diapositiva en PPTX, por hoja en XLSX y como árbol formateado en XML. La herramienta añade visión donde el texto no basta:

- **Imágenes**: se describen con el modelo de visión; el parámetro `query` permite una pregunta concreta ("extrae el RUC y el monto").
- **PDF escaneado**: si el texto tiene menos de 50 caracteres, se rasterizan hasta 5 páginas y se analizan en paralelo; el resultado indica `used_vision: true` y separa las páginas con "=== Página N ===".
- **Imágenes embebidas en DOCX, PPTX o XLSX**: se extraen, se deduplican por SHA-256 y se describen en paralelo, con un tope de seguridad de 50 (el esquema y el prompt dicen 5). La descripción se anexa al texto de la página correspondiente.
- Un fallo de visión en una imagen o página no invalida la lectura del resto.

### 11.3 Extracción de fechas de vencimiento

[document_expiry_extractor.py](../Backend/src/bovapp/services/document_expiry_extractor.py) completa la fecha de vencimiento de los documentos de la biblioteca que se subieron sin ella (SOAT, revisiones técnicas, pólizas, licencias):

1. **Disparadores.** Al subir, reemplazar o mover un archivo a Documentos sin fecha de vencimiento, si el documento tiene texto extraído o es un PDF, se lanza una tarea en segundo plano con su propia sesión de base de datos (`schedule_expiry_extraction`), sin demorar la respuesta. Además, la tarea periódica de avisos (cada 6 h, también al arrancar) procesa hasta 10 documentos sin fecha por usuario (los más recientes, con texto o en PDF) antes de reconciliar los avisos.
2. **Texto.** Si el documento es un PDF con menos de 25 caracteres de texto, se considera escaneado: se transcriben con `gpt-4o` sus primeras 3 páginas y el texto obtenido se guarda en el documento para no repetir el OCR.
3. **Extracción.** DeepSeek recibe hasta 6000 caracteres y un prompt con los patrones peruanos habituales (fin de vigencia del SOAT, "fecha próxima inspección" de la revisión técnica, la fecha de emisión no es vencimiento, formato `DD/MM/YYYY`) y devuelve un JSON con fecha, confianza (`high`, `medium`, `low` o `none`), evidencia y razonamiento.
4. **Guardado.** Solo se guarda con confianza `high` o `medium` y una fecha entre el año 2000 y cincuenta años en el futuro. La actualización es condicional (`WHERE fecha_vencimiento IS NULL`), de modo que no sobrescribe una fecha que el usuario haya ingresado mientras se esperaba al modelo.

Las imágenes sueltas (JPG o PNG) de la biblioteca no tienen texto ni se analizan con visión en este flujo, por lo que quedan fuera de la detección automática. Los avisos de vencimiento se describen en [Backend](06-backend.md).

---

## 12. Generación de documentos y presentaciones

### 12.1 Presentaciones

El contrato entre el modelo y el renderizador es el manifiesto [manifest.json](../Backend/templates/slides/manifest.json) (versión 1), que declara para cada plantilla su identificador, título, cuándo usarla y sus variables con tipo, obligatoriedad, descripción, forma y ejemplo. Los montos se envían como números crudos y los formatea el filtro Jinja2 `money`. Hay 15 plantillas `.html.j2`:

- **Flota**: `flota/01_portada`, `02_resumen_general`, `03_combustible`, `04_mantenimiento`, `05_eficiencia`, `06_servicios_internos`, `07_costos_fijos_variables`, `08_comparacion_ingresos`, `09_comparacion_gastos`, `10_rentabilidad`, `11_conclusiones`.
- **Por bus**: `por_bus/01_portada`, `02_resumen_general`, `03_analisis_mensual`, `04_conclusiones`.

Los recursos incluyen una copia local de Chart.js y 25 iconos SVG.


`generate_slide_preview` recibe de 1 a 30 diapositivas `{template, data}` y las renderiza con `render_slide_html` de [documents.py](../Backend/src/bovapp/services/documents.py). Los recursos se incrustan como data URLs, porque ni el visor del frontend ni Chromium (cuando carga el HTML con `set_content` para exportar) pueden leer rutas `file://`, y el logo de la empresa se agrega como marca de agua en la portada y en una esquina en el resto. Un error de forma en los datos devuelve un mensaje con una pista para que el modelo corrija los argumentos. El resultado se guarda como previsualización y la herramienta devuelve `preview_id`, cantidad de diapositivas y formatos disponibles.

Exportación:

- **PDF**: Playwright con Chromium sin interfaz, diapositivas de 1280 por 720 px. Si el contenido excede la altura, se comprime verticalmente con `transform: scaleY` (factor mínimo 0.5) manteniendo el texto vectorial; las páginas se unen con pypdf.
- **PPTX editable**: la biblioteca dom-to-pptx, cargada desde `cdn.jsdelivr.net` con la versión `@latest`, se ejecuta dentro de Playwright para convertir cada diapositiva; luego se unen los archivos. Los gráficos quedan como imagen. Esto requiere acceso a internet desde el servidor.
- **PPTX visual**: una imagen PNG por diapositiva, no editable.

### 12.2 Previsualización, descarga y enlaces públicos

- La previsualización se guarda en `/tmp/bovapp_slide_previews` con un TTL de 24 h. Si expira, se reconstruye a partir de `Message.tool_calls`, por lo que sigue disponible mientras exista la conversación.
- `/api/slide-previews` ([slide_previews.py](../Backend/src/bovapp/api/slide_previews.py)) ofrece los metadatos, el HTML de cada diapositiva para el visor, la descarga directa en PDF o PPTX (se regenera en cada petición) y una exportación que genera un `download_id` temporal.
- `/api/share` ([share.py](../Backend/src/bovapp/api/share.py)) crea enlaces públicos de solo lectura con un token de 256 bits (`secrets.token_urlsafe(32)`), revocables.

### 12.3 Documentos de negocio

`generate_business_document` usa [business_docs.py](../Backend/src/bovapp/services/business_docs.py):

- El DOCX se genera siempre primero con python-docx y un intérprete propio de Markdown (títulos, listas, tablas, negrita y cursiva).
- Si la empresa tiene hoja membretada en DOCX, se usa como base; si la tiene en PDF, su primera página se rasteriza y se recorta en encabezado y pie. Sin hoja membretada, se genera un encabezado de texto con los datos de la empresa.
- El PDF se produce con LibreOffice (`soffice --headless`, tiempo límite de 120 s) o, cuando la hoja membretada es PDF, con Playwright y una superposición del PDF original. Si el PDF falla y también se pidió el DOCX (el caso por defecto), el DOCX se entrega igual y el resultado incluye `pdf_warning` para que el modelo lo comunique; si solo se pidió PDF, la herramienta devuelve un error.
- Los datos faltantes quedan marcados como `[FALTANTE: ...]` para completarlos en Word.

### 12.4 Almacenamiento temporal

| Contenido | Carpeta | TTL |
|---|---|---|
| Adjuntos del chat | `/tmp/bovapp_uploads` | 1 h |
| Documentos generados (`download_id`) | `/tmp/bovapp_generated` | 24 h |
| Previsualizaciones de presentaciones | `/tmp/bovapp_slide_previews` | 24 h, reconstruibles |

Estos archivos se pierden cuando se reinicia o se vuelve a desplegar el contenedor; solo las previsualizaciones pueden reconstruirse. Entre los documentos generados, los de negocio y las preliminares de factura también se recuperan al pedir su `download_id` original: los primeros se regeneran desde `messages.tool_calls` y las preliminares se vuelven a dibujar desde su historial.

### 12.5 Preliminares de factura

`generar_preliminar_factura` genera la preliminar (pre-factura) que el usuario envía a su cliente antes de emitir la factura electrónica en SUNAT. A diferencia de los documentos de negocio, el modelo no redacta el contenido: solo pasa datos (cliente, tipo de viajes, semanas o fechas y, si el usuario los dice, monto, plazo o formato) y el núcleo puro [services/preliminares/](../Backend/src/bovapp/services/preliminares/) hace todas las cuentas (IGV, detracción, neto, vencimiento y monto en letras), arma la descripción y dibuja el PDF con PyMuPDF, por defecto con el formato de la pantalla de preliminar del portal SUNAT SOL. El resultado tiene la misma forma `downloads` que `generate_business_document`, de modo que la web y Android muestran la misma tarjeta de descarga. El detalle está en [Preliminares de factura](16-preliminares-de-factura.md).

---

## 13. Análisis automáticos del dashboard

[dashboard_insights.py](../Backend/src/bovapp/services/dashboard_insights.py) genera tres textos breves en Markdown para el dashboard:

| Tipo | Endpoint | Contenido | Límite de tokens |
|---|---|---|---|
| `monthly_analysis` | `GET /api/dashboard/insights/monthly?year&month` | Movimientos del mes frente al anterior | 600 |
| `recommendations` | `GET /api/dashboard/insights/recommendations?desde&hasta` | De 3 a 5 acciones sugeridas | 700 |
| `forecast` | `GET /api/dashboard/insights/forecast?months_lookback` (3 a 24, por defecto 12) | Tendencia, estacionalidad y predicción con rango y confianza (baja con menos de 6 meses) | 600 |

- Los datos se preparan con consultas SQL directas en un resumen compacto por bus: días trabajados, ingresos por tarifa, extras, gastos propios, partes de gastos compartidos, gastos generales, ganancia líquida y gastos por categoría. Ese resumen se envía como JSON. El pronóstico recibe en cambio la serie mensual de ingresos, gastos, ganancia líquida y días trabajados.
- Las pautas comunes piden un analista conciso, sin encabezados, de 3 a 6 viñetas, montos con `S/` y alias en negrita.
- Si el modelo falla, se devuelve un texto vacío y no se guarda en caché.
- **Caché**: la tabla `DashboardInsightCache` se indexa por usuario, tipo y el SHA-256 de los parámetros serializados de forma canónica. Sin `force`, una entrada existente se devuelve con `cached=true` sin llamar al modelo; con `force=true` se regenera y se reemplaza.
- El docstring del módulo estima entre 0.001 y 0.003 USD por llamada con `gpt-5.4-mini`.

---

## 14. Latencia y costos

### 14.1 Medidas de latencia en voz

| Medida | Dónde | Efecto estimado en el código |
|---|---|---|
| Omitir el clasificador de intención | `pipeline.py` | Ahorra de 500 a 800 ms |
| Omitir el redactor final | `pipeline.py` | Ahorra de 500 a 800 ms |
| `reasoning_effort="minimal"` | `agent.py` | De unos 9 s a unos 0.4 a 1 s por llamada |
| Flota inyectada en el prompt | `agent.py` | Unos 10 ms frente a 1 a 2 s de una ronda extra |
| Corto-circuito tras el dry run | `agent.py` | Una llamada al modelo en lugar de dos |
| Conjunto reducido de herramientas | `agent.py` | Menos entrada que procesar y selección más rápida |
| Categoría tolerante en lugar de error | `tool_executor.py` | Evita reintentos del modelo |
| Transcripción en tiempo real en lugar de reenvío por lotes | `VoiceRecorderViewModel.kt` | Evita una llamada REST de varios segundos |
| Apertura anticipada del WebSocket del chat | `VoiceRecorderViewModel.kt` | Saca el establecimiento de conexión del camino crítico |
| Confirmación sin modelo | `voice.py` | Unos 50 ms por ítem |
| Recuperación acotada | `agent.py` | Normalmente de 0.5 a 1.5 s, como máximo 6 s, solo si faltan montos |

Para medir, la app registra marcas de tiempo con la etiqueta de log `VoiceLatency` (desde que se suelta el micrófono hasta que llega la respuesta), y el backend registra por ronda las herramientas invocadas y la duración de la recuperación.

### 14.2 Control de costos

No se encontró en el código un cálculo de costos monetarios, salvo las estimaciones en comentarios citadas en este documento. Cada mensaje del asistente guarda `tokens_prompt` y `tokens_completion` (suma de clasificador, agente y redactor) y la etiqueta del modelo, lo que permite estimar el consumo a partir de la base de datos. Las medidas de ahorro que sí están implementadas son:

- **Voz de respuesta opcional**: el servidor no sintetiza si el cliente no lo pide; la web la trae apagada, el panel flotante nunca la pide y Android la tiene desactivada por defecto. `POST /api/tts` limita el texto a 2000 caracteres.
- **Caché de los análisis del dashboard**, que solo se regeneran a pedido.
- **OCR único por factura** y deduplicación exacta por SHA-256 antes de llamar al modelo.
- **Ruta de texto antes que visión** en facturas PDF, y umbrales de texto mínimo para decidir cuándo usar visión (50 caracteres en adjuntos, 25 en documentos).
- **Extracción de vencimientos acotada**: solo documentos sin fecha, hasta 10 por usuario y pasada, y el texto obtenido por OCR queda guardado.
- **DeepSeek para el agente web**, descrito en el código como más económico y suficiente para conversaciones largas.

Factores que elevan el costo y la latencia: el esfuerzo de razonamiento `high` por defecto en las llamadas de OpenAI con el modelo principal, el tamaño del prompt de voz (sección 9.1) y los documentos cuya fecha no se detecta con suficiente confianza, que se vuelven a enviar al modelo en cada pasada de la tarea periódica.

---

## 15. Limitaciones conocidas

1. **Escrituras de voz sin confirmación.** `set_day_note`, `set_month_note`, `delete_expense` y `delete_extra_income` están en el conjunto de voz pero no admiten dry run, por lo que se ejecutan de verdad sin tarjeta ni confirmación. La decisión de producto está pendiente.
2. **Escrituras inmediatas en la web.** En el chat web no hay paso de confirmación para gastos, días o tarifas.
3. **Confirmación con argumentos editables.** `POST /api/voice/confirm` valida los argumentos igual que la herramienta, pero no comprueba que coincidan con la previsualización original.
4. **Adjuntos en voz.** Android puede enviar adjuntos en modo rápido, pero el conjunto de herramientas de voz no incluye `analyze_uploaded_pdf` ni `process_invoice`, así que el agente no puede leerlos; la verificación de completitud se omite en esos mensajes.
5. **Historial sin herramientas.** Los turnos anteriores se reenvían solo como texto; el modelo no ve los resultados de herramientas previas.
6. **Inconsistencias de prompts y documentación interna**: referencias a herramientas retiradas, nombre del dueño fijo en el texto, prompt web completo en voz (sección 9.6), docstrings desactualizados (`gpt-4o-mini` en `run_agent`, "Scribe v1" en `stt.py`, velocidad 1.15 en `synthesize`, LibreOffice para el PPTX editable, TTL de 1 h en `slide_previews.py`) y `ocr_pdf_with_vision` con `gpt-4o` fijo en lugar de `openai_vision_model`.
7. **Conversión de números a voz.** `_int_to_words` convierte 10 en "cero" y usa "cien" en lugar de "ciento" entre 101 y 199; una fecha precedida de "el" se lee con "el" duplicado. Solo afecta al audio, no al texto en pantalla.
8. **Sin rollback tras errores de herramienta.** `execute_tool` convierte las excepciones en un resultado de error sin revertir la sesión de base de datos; no se verificó si eso deja la sesión inutilizable para las herramientas siguientes del mismo turno.
9. **Dependencias de red en tiempo de ejecución.** El PPTX editable depende de un CDN con versión no fijada.
10. **Rendimiento de la exportación.** Se lanza un navegador Chromium por diapositiva, lo que hace lenta la exportación de presentaciones grandes.
11. **Caché de análisis sin vigencia temporal.** La clave de `forecast` depende solo de `months_lookback`, de modo que el mismo texto se sirve hasta que el usuario lo regenera.
12. **Archivos efímeros.** Los adjuntos del chat se pierden en cada redespliegue del contenedor. Los documentos de negocio se regeneran desde `messages.tool_calls` al pedir su `download_id` original (y las preliminares de factura, desde su historial), pero los `download_id` de las exportaciones de presentaciones (`/slide-previews/{id}/export`) no pueden reconstruirse.
13. **Cierre del proxy de transcripción.** Al recibir `stop`, el proxy puede cerrar la sesión antes de reenviar la última transcripción confirmada (sección 7.2).

---

## 16. Mapa de archivos

| Archivo | Rol |
|---|---|
| [api/chat_ws.py](../Backend/src/bovapp/api/chat_ws.py) | WebSocket del chat y envío del audio |
| [api/stt_ws.py](../Backend/src/bovapp/api/stt_ws.py) | Proxy de transcripción en tiempo real y transcripción por lotes |
| [api/tts.py](../Backend/src/bovapp/api/tts.py) | Síntesis de voz por REST |
| [api/voice.py](../Backend/src/bovapp/api/voice.py) | Confirmación de previsualizaciones de voz |
| [services/pipeline.py](../Backend/src/bovapp/services/pipeline.py) | Orquestación de un turno |
| [services/intent.py](../Backend/src/bovapp/services/intent.py) | Clasificador de intención |
| [services/agent.py](../Backend/src/bovapp/services/agent.py) | Ciclo del agente y modo rápido |
| [services/quick_completeness.py](../Backend/src/bovapp/services/quick_completeness.py) | Verificación de completitud (sin versionar) |
| [services/formatter.py](../Backend/src/bovapp/services/formatter.py) | Redactor final |
| [services/prompts.py](../Backend/src/bovapp/services/prompts.py) | Prompts de sistema |
| [services/tool_schemas.py](../Backend/src/bovapp/services/tool_schemas.py) | Esquemas de las herramientas |
| [services/tool_executor.py](../Backend/src/bovapp/services/tool_executor.py) | Implementación de las herramientas |
| [services/llm_clients.py](../Backend/src/bovapp/services/llm_clients.py) | Cliente de OpenAI y DeepSeek |
| [services/stt.py](../Backend/src/bovapp/services/stt.py) | Cliente de ElevenLabs Scribe |
| [services/tts.py](../Backend/src/bovapp/services/tts.py) | Cliente de ElevenLabs TTS y post-procesado para voz |
| [services/invoices.py](../Backend/src/bovapp/services/invoices.py) | OCR de facturas |
| [services/document_expiry_extractor.py](../Backend/src/bovapp/services/document_expiry_extractor.py) | Detección de vencimientos |
| [services/documents.py](../Backend/src/bovapp/services/documents.py) | Renderizado y exportación de presentaciones |
| [services/business_docs.py](../Backend/src/bovapp/services/business_docs.py) | Documentos de negocio |
| [services/preliminares_bovapp.py](../Backend/src/bovapp/services/preliminares_bovapp.py) y [services/preliminares/](../Backend/src/bovapp/services/preliminares/) | Herramienta `generar_preliminar_factura` y generador de preliminares de factura (sin versionar) |
| [services/dashboard_insights.py](../Backend/src/bovapp/services/dashboard_insights.py) | Análisis del dashboard |
| [templates/slides/](../Backend/templates/slides/) | Manifiesto y plantillas de presentaciones |
| [VoiceRecorderViewModel.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/voice/VoiceRecorderViewModel.kt) | Orquestación de la voz en Android |
| [useChat.ts](../Frontend/src/lib/useChat.ts) y [useStt.ts](../Frontend/src/lib/useStt.ts) | Chat y dictado en la web |
