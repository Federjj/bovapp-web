# Decisiones técnicas, limitaciones y trabajo futuro

**Proyecto:** BovApp, sistema de gestión de flota de buses con asistente de voz
**Autor:** Fabricio Obando Gamboa
**Versión del documento:** 1.0, septiembre de 2026

---

## 1. Propósito y alcance

Este documento reúne tres piezas que complementan la descripción técnica del sistema:

1. La **cronología del desarrollo**, reconstruida a partir del historial de git.
2. El **registro de decisiones técnicas**, en formato ADR breve (contexto, decisión y consecuencias), con la fecha y la evidencia de cada decisión.
3. Las **limitaciones conocidas y la deuda técnica**, verificadas en el código, junto con el **trabajo futuro** que se sugiere a partir de ellas.

Está dirigido al jurado de la tesis, que necesita entender por qué el sistema tiene su forma actual, y al desarrollador que se incorpora al proyecto, que necesita saber qué partes son deliberadas y cuáles son deuda pendiente. La descripción de cada componente no se repite aquí: se enlaza el documento correspondiente del conjunto.

### 1.1 Fuentes y método

- **Código fuente.** Es la fuente de verdad. Cada dato concreto (rutas, constantes, modelos, endpoints) se verificó en el código actual del repositorio.
- **Comentarios y docstrings.** Buena parte de los motivos de diseño están escritos en los propios módulos (por ejemplo, en [agent.py](../Backend/src/bovapp/services/agent.py), [api/voice.py](../Backend/src/bovapp/api/voice.py) o [api/share.py](../Backend/src/bovapp/api/share.py)). Cuando un motivo procede de un comentario y no de una medición reproducible, se indica.
- **Historial de git.** Mensajes y diferencias de los 93 commits de la rama `main`. Se usan para fechar las decisiones y para identificar valores anteriores.
- **Documentación previa.** [ARCHITECTURE.md](../ARCHITECTURE.md), creado el 2 de junio de 2026, y el design system de [Frontend/template/](../Frontend/template/README.md). Se usan solo para identificar alternativas o planes originales; ambos están desactualizados en varios puntos.

Cuando un dato no pudo confirmarse en el código, se declara de forma explícita.

### 1.2 Convenciones

- Las decisiones se identifican como **DT-nn**. La columna "Relación" remite, cuando existe, a la decisión equivalente del resumen de [Arquitectura del sistema](03-arquitectura.md) (identificadores **AD-nn**).
- Las limitaciones se identifican como **L-nn**.
- Estados de una decisión:
  - **Vigente**: aplicada en el código confirmado en git.
  - **Vigente con cambios en desarrollo**: aplicada, con modificaciones aún no confirmadas en git.
  - **En desarrollo**: existe solo en el área de trabajo, sin commit.
  - **Reemplazada**: sustituida por otra decisión posterior.
  - **Abierta**: comportamiento actual reconocido como provisional, a la espera de una decisión de producto.
- Los commits se citan por su hash corto (por ejemplo, `0f0d478`).

### 1.3 Estado del código documentado

El último commit del repositorio es `2bd46bf`, del 13 de septiembre de 2026. Al cierre de este documento, el área de trabajo contiene cambios sin confirmar: 46 archivos modificados y tres rutas de código nuevas sin seguimiento ([quick_completeness.py](../Backend/src/bovapp/services/quick_completeness.py), [reclassify.py](../Backend/src/bovapp/services/reclassify.py) y la carpeta `Backend/tests/`), además de la propia carpeta `documentacion/`. Las decisiones que dependen de esos cambios se marcan como "en desarrollo". El 7 de octubre de 2026 se agregó, también sin confirmar en git, el generador de preliminares de factura (DT-32). Qué versión está desplegada en producción no puede verificarse desde el repositorio.

La aplicación Android, en la carpeta `Bovapp/`, está excluida del control de versiones (regla `/Bovapp/` en [.gitignore](../.gitignore)) y no tiene repositorio propio. Sus enlaces en este documento funcionan solo en la copia local del proyecto, y su cronología no puede reconstruirse con git.

---

## 2. Cronología del desarrollo

### 2.1 Datos generales del historial

| Dato | Valor |
|---|---|
| Rango de fechas | 16 de mayo de 2026 (`29777c5`, "primer commit") a 13 de septiembre de 2026 (`2bd46bf`) |
| Número de commits | 93 |
| Ramas y etiquetas | Una sola rama (`main`); sin etiquetas de versión |
| Autoría | Un único autor |
| Versión declarada | `0.1.0` en el backend ([pyproject.toml](../Backend/pyproject.toml) y `FastAPI(version="0.1.0")` en [main.py](../Backend/src/bovapp/main.py)) y en el frontend ([package.json](../Frontend/package.json)); `versionName = "1.0"` y `versionCode = 1` en Android. Ninguna se ha incrementado |
| Estilo de mensajes | Libre en mayo; en junio conviven mensajes libres con los primeros prefijos del tipo Conventional Commits (`fix:`, `feat(auth):`), que predominan desde julio (`feat(...)`, `fix(...)`, `perf(sia-voz)`) |

Distribución de commits por mes:

| Mes | Commits | Rasgo dominante |
|---|---|---|
| Mayo de 2026 | 21 | Construcción de los módulos principales |
| Junio de 2026 | 43 | Rediseño, paso a producción, backend para Android y modo de voz |
| Julio de 2026 | 4 | Color por bus y tarifa del mes |
| Agosto de 2026 | 8 | Sueldo del chofer y ajustes de Sia |
| Septiembre de 2026 | 17 | Latencia de voz, robustez, avisos y enlaces públicos |

### 2.2 Fases del desarrollo

Las fases siguientes agrupan los commits por tema y fecha. Son una reconstrucción a posteriori; la numeración interna que usa el propio código se muestra en la sección 2.4.

| Fase | Fechas | Commits representativos | Contenido |
|---|---|---|---|
| A. Fundación | 16 y 17 de mayo | `29777c5`, `f0c6938` | Backend FastAPI con buses, tarifas, registros diarios, gastos, calendario, notas mensuales y dashboard; migración inicial; frontend Vite y React; design system completo en `Frontend/template/`; informe Excel sobre la plantilla del propietario; ingresos extra |
| B. Asistente, autenticación y documentos generados | 18 al 21 de mayo | `7009406`, `1a39a8f`, `d91a517`, `fda30db`, `7c8e5ae` | Pipeline de chat intención, agente y redacción; WebSocket de chat; síntesis de voz; transcripción con ElevenLabs; autenticación con usuarios y perfil de empresa; motor de presentaciones; documentos sobre hoja membretada; adjuntos en el chat |
| C. Facturas y gastos compartidos | 28 y 29 de mayo | `cee4caf`, `3bc39b2`, `cd9d2cf`, `fa7e663`, `b7a51e1` | Lectura de comprobantes con OCR y visión; gastos compartidos entre buses; vínculo entre factura y movimiento; cambio de modelo de OpenAI a `gpt-5.4-mini` |
| D. Biblioteca y avisos | 29 y 30 de mayo | `1edc4f6`, `1a3a047`, `0631f1e`, `bb6c6f0`, `9cd28aa` | Biblioteca de documentos con carpetas; vista previa con LibreOffice; herramientas de biblioteca para Sia; avisos de vencimiento y extracción automática de la fecha |
| E. Insights y primera documentación | 2 de junio | `8c7491b` | Insights del dashboard generados por modelo de lenguaje ([dashboard_insights.py](../Backend/src/bovapp/services/dashboard_insights.py)); creación de `ARCHITECTURE.md` |
| F. Rediseño de la interfaz | 4 y 5 de junio | `461fa5f`, `a8979ea`, `b82e648`, `eae9a49` | Rediseño completo con modo oscuro y tipografía Inter; diseño adaptable; caché de insights; primera eliminación de voseo |
| G. Paso a producción | 5 de junio | `1a9241a`, `368e6fe`, `e3420c0`, `1cbf6fa`, `cbd92d1` | Imagen Docker de producción con `entrypoint.sh`; almacenamiento local o en Cloudflare R2; configuración de Vercel |
| H. Backend para Android y modo de voz | 6 al 10 de junio | `0f44cdb`, `1972521`, `435af3a`, `badacf3`, `1761715`, `d96c455`, `32ff4f3` | Autenticación Bearer para móvil; `GET /api/home/snapshot`; transcripción por lotes; asistente rápido con previsualización y confirmación; síntesis de voz en el modo de voz de Android; lectura natural de números |
| I. Calendario y tarifas | 17 de junio al 12 de julio | `8587c03`, `64b04b9`, `f47fd4f`, `76d92d5`, `da35972` | Tarifa editable por día; filas de ajuste en el Excel; color por bus; tarifa del mes explícita; tablas en las respuestas de Sia |
| J. Sueldo del chofer | 2 al 11 de agosto | `0f0d478`, `763cd1e`, `317c7c9`, `66988c6` | Liquidación semanal; categoría `adelanto_sueldo`; marcas en el calendario; cambio del modelo de DeepSeek por defecto |
| K. Latencia del modo de voz | 24 de agosto al 1 de septiembre | `d6e0764`, `a6d9317`, `df617cd`, `48c435a`, `77aca7d`, `92876c4`, `4536bbf` | Flota inyectada en el prompt; confirmación sintetizada sin segunda llamada; razonamiento mínimo; menos herramientas en voz; `tool_choice="required"` en la primera ronda |
| L. Robustez, avisos y enlaces públicos | 6 al 13 de septiembre | `5013bda`, `d3e3470`, `ea84d06`, `b84e240`, `573832c`, `6725617`, `2bd46bf` | Eliminación total del voseo; reintentos ante fallos transitorios; `Content-Disposition` seguro; aviso de vencimiento a 45 días; enlaces públicos de presentaciones |
| M. Trabajo en desarrollo | Posterior al 13 de septiembre, sin commit | Sin commit | Verificación de completitud en voz; reclasificación entre Facturas y Documentos; fecha de Lima en todo el backend; primeras pruebas con pytest (ver 2.5) |

### 2.3 Diagrama de la cronología

```mermaid
flowchart TD
    A["A. Fundación - mayo 16 y 17"] --> B["B. Asistente, auth y documentos - mayo 18 al 21"]
    B --> C["C. Facturas y gastos compartidos - mayo 28 y 29"]
    C --> D["D. Biblioteca y avisos - mayo 29 y 30"]
    D --> E["E. Insights y ARCHITECTURE.md - junio 2"]
    E --> F["F. Rediseño de interfaz - junio 4 y 5"]
    F --> G["G. Paso a producción - junio 5"]
    G --> H["H. Backend Android y modo de voz - junio 6 al 10"]
    H --> I["I. Calendario y tarifas - junio 17 a julio 12"]
    I --> J["J. Sueldo del chofer - agosto 2 al 11"]
    J --> K["K. Latencia de voz - agosto 24 a septiembre 1"]
    K --> L["L. Robustez y enlaces públicos - septiembre 6 al 13"]
    L --> M["M. En desarrollo - sin commit"]
```

### 2.4 Numeración de fases en el código

Los comentarios del código usan una numeración propia de fases, heredada del plan de trabajo. Se reproduce porque ayuda a ubicar el origen de cada módulo al leer el código.

| Fase en el código | Tema | Ejemplos de ubicación |
|---|---|---|
| 4, 4.1, 4.2 | Configuración de IA, chat sin streaming (4.1) y síntesis de voz con ElevenLabs (4.2) | [config.py](../Backend/src/bovapp/config.py), [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py), [formatter.py](../Backend/src/bovapp/services/formatter.py) |
| 5, 5.6 | Documentos generados por Sia; usuario por defecto de transición | [models/user.py](../Backend/src/bovapp/models/user.py), [services/auth.py](../Backend/src/bovapp/services/auth.py) |
| 6 | Facturas con OCR y documentos de negocio | [services/invoices.py](../Backend/src/bovapp/services/invoices.py), [business_docs.py](../Backend/src/bovapp/services/business_docs.py), [main.py](../Backend/src/bovapp/main.py) |
| 7, 7.1 | Autenticación con JWT, cookies y CSRF | [config.py](../Backend/src/bovapp/config.py) |
| 8.1 | Flujo único de reportes mediante vista previa de presentaciones | [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py) |
| 9 a 9.5 | Gastos compartidos, módulo de gastos y vínculo con facturas | [expense_queries.py](../Backend/src/bovapp/services/expense_queries.py), [models/expense.py](../Backend/src/bovapp/models/expense.py) |
| 10.1 a 10.4.5 | Biblioteca, vistas previas, herramientas de Sia, avisos y vencimiento automático | [api/library.py](../Backend/src/bovapp/api/library.py), [notifications_scheduler.py](../Backend/src/bovapp/services/notifications_scheduler.py) |
| 11 | Detalle de gastos por categoría | `ExpensesDrillDownModal.tsx` |
| 12 | Insights del dashboard | [dashboard_insights.py](../Backend/src/bovapp/services/dashboard_insights.py) |
| 13.1 a 13.13 | Rediseño de la interfaz web | componentes de `Frontend/src/` |
| 14.A | Caché de insights en el servidor | [models/dashboard_insight_cache.py](../Backend/src/bovapp/models/dashboard_insight_cache.py) |
| 15 | Enlaces públicos de presentaciones | [api/share.py](../Backend/src/bovapp/api/share.py) |
| 16 | Almacenamiento de objetos | [object_storage.py](../Backend/src/bovapp/services/object_storage.py) |
| 17 | Endpoints para la app Android | [api/auth.py](../Backend/src/bovapp/api/auth.py) |

La app Android usa otra nomenclatura en sus comentarios y scripts de compilación (B2.1, B3.A.x, B4.A, entre otras), sin fechas asociadas; algunos mensajes de commit del backend la citan (por ejemplo, B4.A.2 en `1972521`).

### 2.5 Trabajo no confirmado en git

El área de trabajo contiene un bloque de cambios coherente que aún no tiene commit. Sus componentes principales, todos verificados en el código actual, son:

| Tema | Evidencia |
|---|---|
| Verificación de completitud de montos en el modo de voz, con una ronda de recuperación | [quick_completeness.py](../Backend/src/bovapp/services/quick_completeness.py) (444 líneas) y cambios en [agent.py](../Backend/src/bovapp/services/agent.py) |
| Reclasificación de archivos entre Facturas y Documentos | [reclassify.py](../Backend/src/bovapp/services/reclassify.py); `POST /api/invoices/from-document/{document_id}`, `POST /api/library/documents/from-invoice/{invoice_id}` y `GET /api/library/locate` |
| Fecha de negocio en zona `America/Lima` | 14 usos de `date.today()` reemplazados por `today_lima()` ([timezone.py](../Backend/src/bovapp/services/timezone.py)) |
| Avisos descartados que no se recrean salvo edición posterior del documento o cambio del tipo de aviso | [notifications_scheduler.py](../Backend/src/bovapp/services/notifications_scheduler.py) |
| Extracción de vencimiento que no sobrescribe una fecha puesta a mano | `UPDATE` condicionado a `fecha_vencimiento IS NULL` en [document_expiry_extractor.py](../Backend/src/bovapp/services/document_expiry_extractor.py) |
| Conteo correcto de gastos compartidos en consultas | `count(distinct expense_id)` en [expense_queries.py](../Backend/src/bovapp/services/expense_queries.py) |
| Normalización de categorías y validación de montos en herramientas de Sia | `_CATEGORY_SYNONYMS` en [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py); el rechazo de montos no positivos, que en `2bd46bf` cubría solo los gastos, se extiende a ingresos extra, tarifas y partes de gastos compartidos |
| Liquidación que respeta un sueldo configurado en cero | comparación `is None` en [payroll.py](../Backend/src/bovapp/services/payroll.py) |
| Primeras pruebas automatizadas del backend | 63 pruebas en `Backend/tests/` (ver [Pruebas y calidad](13-pruebas-y-calidad.md)) |
| Generador de preliminares de factura (7 de octubre de 2026) | [services/preliminares/](../Backend/src/bovapp/services/preliminares/), [preliminares_bovapp.py](../Backend/src/bovapp/services/preliminares_bovapp.py), [api/preliminares.py](../Backend/src/bovapp/api/preliminares.py), la herramienta `generar_preliminar_factura`, la migración `b6d4f2a8c913` y 457 pruebas (DT-32) |

### 2.6 Rasgos del proceso de desarrollo

- **Iterativo y guiado por el uso real.** Varias decisiones responden a fallos observados en uso. El caso más documentado es el de [quick_completeness.py](../Backend/src/bovapp/services/quick_completeness.py), cuyo docstring registra que el 27 de septiembre de 2026 una orden con dos gastos registró solo el primero.
- **Motivos escritos en el código.** Los docstrings y comentarios explican las decisiones con más detalle que los mensajes de commit, que son breves en los primeros meses.
- **Prioridad a la latencia percibida en voz.** Ocho commits del 1 de septiembre de 2026 se dedican a reducir el tiempo de respuesta del asistente por voz o a corregir su comportamiento.
- **Corrección lingüística recurrente.** El voseo se corrigió en cuatro commits (`eae9a49`, `eabeb65`, `5013bda` y `2bd46bf`), más correcciones adicionales en el área de trabajo.
- **Documentación previa congelada.** `ARCHITECTURE.md` se escribió al cierre de la fase 10 (2 de junio, `8c7491b`) y no tiene commits posteriores; en el área de trabajo solo recibió correcciones de voseo. Este conjunto de documentos la reemplaza.

---

## 3. Registro de decisiones técnicas

### 3.1 Índice

| Id | Fecha | Decisión | Estado | Relación |
|---|---|---|---|---|
| DT-01 | 2026-05-16 | Backend único asíncrono para web y Android | Vigente | AD-01 |
| DT-02 | 2026-05-16 | Design system definido antes del código | Vigente, con divergencias (DT-28) | |
| DT-03 | 2026-05-21 | Aislamiento por `user_id` con usuario por defecto de transición | Vigente | AD-07 |
| DT-04 | 2026-05-17 | Informe Excel sobre la plantilla real del propietario | Vigente | |
| DT-05 | 2026-05-29 | Gastos compartidos con tabla puente y alcance | Vigente con cambios en desarrollo | |
| DT-06 | 2026-06-17 a 2026-07-12 | Tarifa del mes explícita y preservación de tarifas de un día | Vigente | |
| DT-07 | 2026-08-02 | Sueldo del chofer calculado al vuelo | Vigente con cambios en desarrollo | |
| DT-08 | 2026-05-18; ampliación sin commit | Fecha de negocio en zona `America/Lima` | Vigente con cambios en desarrollo | |
| DT-09 | 2026-05-18 | Pipeline de tres etapas con modelos por tarea | Vigente | AD-03 |
| DT-10 | 2026-05-18 | Chat sobre WebSocket con audio en el mismo canal | Vigente | AD-02 |
| DT-11 | 2026-05-21 | Transcripción con ElevenLabs Scribe mediante proxy propio | Vigente | AD-05 |
| DT-12 | 2026-05-21 a 2026-09-01 | Evolución de los modelos de lenguaje | Registro histórico | AD-03 |
| DT-13 | 2026-06-09 | Modo de voz con previsualización y confirmación explícita | Vigente | AD-04 |
| DT-14 | 2026-09-01 | Reducción de latencia del modo de voz | Vigente | |
| DT-15 | 2026-09-12 | Reintentos y tiempos de espera frente a los proveedores | Vigente | |
| DT-16 | Sin commit | Verificación de completitud de montos en voz | En desarrollo | |
| DT-17 | 2026-05-21 | Presentaciones con plantillas HTML y Chromium; flujo único con vista previa | Vigente | AD-12 |
| DT-18 | 2026-05-28 | Lectura de comprobantes en tres caminos | Vigente | AD-13 |
| DT-19 | 2026-05-30 | Vista previa de archivos de Office con LibreOffice | Vigente | |
| DT-20 | 2026-05-30 | Avisos de vencimiento reconciliados dentro del proceso | Vigente con cambios en desarrollo | AD-09 |
| DT-21 | Sin commit | Reclasificación entre Facturas y Documentos | En desarrollo | |
| DT-22 | 2026-09-12 | Enlaces públicos de solo lectura para presentaciones | Vigente | AD-11 |
| DT-23 | 2026-05-21 y 2026-06-06 | Doble transporte de credenciales | Vigente | AD-06 |
| DT-24 | 2026-06-05 | Almacenamiento abstracto local o Cloudflare R2 | Vigente | AD-08 |
| DT-25 | 2026-06-05 | Despliegue gestionado con migraciones en el arranque | Vigente | AD-10, AD-14 |
| DT-26 | Sin historial | Sesión de Android que funciona sin señal | Vigente en la copia local | AD-15 |
| DT-27 | Septiembre de 2026 | Escáner de ML Kit y escaneos locales con subida diferida | Vigente en la copia local | AD-15 |
| DT-28 | 2026-06-04 | Rediseño visual con modo oscuro | Vigente | |
| DT-29 | 2026-06-05 a 2026-09-13 | Español neutro con "tú" en interfaz y prompts | Vigente con cambios en desarrollo | |
| DT-30 | 2026-07-04 | Color de identificación por bus | Vigente | |
| DT-31 | 2026-06-09 | Escrituras por voz sin previsualización | Abierta | AD-04 |
| DT-32 | Sin commit (2026-10-07) | Preliminares de factura con un núcleo puro y el formato del portal SUNAT SOL | En desarrollo | |

### 3.2 Plataforma y datos

#### DT-01. Backend único asíncrono para web y Android

- **Fecha y evidencia:** 2026-05-16 (`29777c5`); endpoints móviles desde 2026-06-06 (`0f44cdb`). [pyproject.toml](../Backend/pyproject.toml), [main.py](../Backend/src/bovapp/main.py).
- **Estado:** vigente.

**Contexto.** El sistema tiene dos clientes, la web y la app Android, que operan sobre las mismas reglas de negocio (tarifas, gastos compartidos, sueldo del chofer, avisos). El proyecto lo desarrolla una sola persona.

**Decisión.** Un único backend Python con FastAPI, SQLAlchemy 2 en modo asíncrono con `asyncpg`, Alembic y Pydantic v2, organizado como monolito modular: 27 routers registrados bajo `/api` en [main.py](../Backend/src/bovapp/main.py), con servicios y modelos separados por dominio.

**Consecuencias.** Las reglas de negocio se implementan una sola vez. El backend expone algunos endpoints pensados para un solo cliente, como `GET /api/home/snapshot`, `POST /api/auth/login-mobile`, `POST /api/voice/confirm` y `POST /api/stt/transcribe`. El detalle de la organización interna está en [Documentación técnica del backend](06-backend.md).

#### DT-02. Design system definido antes del código

- **Fecha y evidencia:** 2026-05-16. El primer commit (`29777c5`) ya incluye los 39 archivos de [Frontend/template/](../Frontend/template/README.md).
- **Estado:** vigente como referencia, con divergencias posteriores (DT-28).

**Contexto.** El usuario final es el propietario de la flota, una persona mayor que prefiere hablar a escribir.

**Decisión.** Definir antes de programar un design system con tokens de color y tipografía, un único color de acción (azul petróleo `#14525E`), verde y rojo reservados para "trabajó" y "no trabajó", montos en JetBrains Mono, áreas táctiles de al menos 48 x 48 px, sin gradientes ni emojis, y kits de interfaz para Android y web.

**Consecuencias.** Web y Android comparten color de marca y semántica de estados. El design system no se actualizó tras el rediseño de junio, por lo que hoy describe una tipografía y reglas que la implementación ya no sigue en su totalidad (ver DT-28 y L-27).

#### DT-03. Aislamiento por `user_id` con usuario por defecto de transición

- **Fecha y evidencia:** 2026-05-21, commit `1a39a8f`, con las migraciones `7f4b9c2d5e80` y `a3c8e1d6f209` (fechadas el 19 de mayo). [models/user.py](../Backend/src/bovapp/models/user.py), [services/auth.py](../Backend/src/bovapp/services/auth.py).
- **Estado:** vigente.

**Contexto.** La primera versión del sistema no tenía usuarios. Al incorporar autenticación había que conservar los datos existentes.

**Decisión.** Agregar una columna `user_id` a las tablas de negocio y filtrar cada consulta por el usuario autenticado. Los datos previos se asociaron a un usuario marcado como `is_default`, y [services/auth.py](../Backend/src/bovapp/services/auth.py) conserva la constante `DEFAULT_USER_ID` como respaldo de transición. El primer superadministrador se crea en el arranque a partir de variables de entorno.

**Consecuencias.** El modelo admite varios usuarios, aunque el docstring de `models/user.py` describe la operación actual como de un solo usuario. Quedan restricciones pensadas para un único usuario, como la unicidad global de placa y alias de los buses (L-22). Ver [Modelo de datos](05-modelo-de-datos.md).

#### DT-04. Informe Excel sobre la plantilla real del propietario

- **Fecha y evidencia:** 2026-05-17 (`f0c6938`); filas de ajuste por tarifa desde 2026-06-24 (`64b04b9`). [excel_report.py](../Backend/src/bovapp/services/excel_report.py), plantilla `Backend/templates/reporte_template.xlsm`.
- **Estado:** vigente.

**Contexto.** El propietario llevaba su control anual en un libro Excel con macros y fórmulas propias. El sistema debía entregar un resultado que el propietario reconociera.

**Decisión.** En lugar de generar un Excel desde cero, cargar la plantilla `.xlsm` con `openpyxl` y `keep_vba=True`, clonarla por bus y escribir solo celdas de datos, sin tocar las fórmulas. Cuando un día tiene una tarifa distinta a la del mes, se inyectan filas de "Ajuste tarifa" en la tabla de gastos o de ingresos extra para que el total calculado por la plantilla sea exacto.

**Consecuencias.** El informe conserva el formato y las macros del propietario. El generador depende de la estructura de celdas de la plantilla (por ejemplo, `N7` como precio del día de trabajo), de modo que un cambio en la plantilla obliga a revisar el código.

#### DT-05. Gastos compartidos con tabla puente y alcance

- **Fecha y evidencia:** 2026-05-29, migración `e1a2b3c4d5f6` (commit `3bc39b2`). [models/expense.py](../Backend/src/bovapp/models/expense.py), [expense_queries.py](../Backend/src/bovapp/services/expense_queries.py).
- **Estado:** vigente con cambios en desarrollo.

**Contexto.** Hay comprobantes que cubren varios buses y gastos administrativos que no pertenecen a ninguno.

**Decisión.** Un gasto tiene un alcance (`ExpenseScope`): `un_bus`, `varios_buses`, `todos_los_buses` o `extracurricular`. Los gastos compartidos guardan la parte de cada bus en la tabla puente `expense_buses` (`monto_parte`), y el reparto entre todos los buses es una foto fija del momento del registro.

**Consecuencias.** Los indicadores por bus descuentan solo su parte. Las consultas que cruzan la tabla puente deben evitar contar dos veces un mismo gasto; en el área de trabajo se corrigió el conteo con `count(distinct expense_id)`.

#### DT-06. Tarifa del mes explícita y preservación de tarifas de un día

- **Fecha y evidencia:** tarifa editable por día el 2026-06-17 (`8587c03`); tarifa del mes el 2026-07-12 (`76d92d5`, migración `d4a6f8b1c209`); corrección de duplicados el 2026-08-11 (`317c7c9`). [schemas/tarifa.py](../Backend/src/bovapp/schemas/tarifa.py), [api/tarifas.py](../Backend/src/bovapp/api/tarifas.py), [excel_report.py](../Backend/src/bovapp/services/excel_report.py).
- **Estado:** vigente.

**Contexto.** Las tarifas tienen vigencia por rango de fechas, y un día puntual puede cobrarse distinto (media jornada, día especial). Un cambio de tarifa de rango amplio pisaba los días ajustados a mano. Además, el precio base del mes en el Excel se calculaba con heurísticas que no coincidían con lo que el propietario esperaba.

**Decisión.** Tres niveles de tarifa:

1. **Tarifa del mes** (`MonthlyRate`, por bus, año y mes), fijada de forma explícita.
2. **Tarifa por rango** (`Tarifa` con `fecha_inicio` y `fecha_fin`), aplicada con `POST /api/tarifas/change`.
3. **Tarifa de un día** (una `Tarifa` con `fecha_inicio == fecha_fin`).

`TarifaChangeRequest` incluye `preserve_day_overrides=True` por defecto, de modo que un cambio de rango no pisa las tarifas de un día. Si el rango cubre meses completos, se actualiza también `MonthlyRate` para esos meses, con un tope de doce meses hacia el futuro cuando el rango es indefinido.

El docstring de `_compute_month_tarifa_ajustes` en `excel_report.py` registra las tres iteraciones del precio base del mes en el Excel: primero la tarifa más frecuente, luego la vigente al fin de mes y, por último, la tarifa del mes explícita con la vigente al fin de mes como respaldo.

**Consecuencias.** El historial de tarifas se conserva y los ajustes manuales sobreviven a los cambios de rango. Sia expone `tarifa_mes_vigente` y la tarifa real de cada día en `query_calendar`. El cálculo de ingresos combina tres fuentes, lo que exige coherencia entre calendario, dashboard e informe (L-23).

#### DT-07. Sueldo del chofer calculado al vuelo

- **Fecha y evidencia:** 2026-08-02 (`0f0d478`, migraciones `e5b1c8d2a7f3` y `f6c2d9e3b8a4`). [payroll.py](../Backend/src/bovapp/services/payroll.py).
- **Estado:** vigente con cambios en desarrollo.

**Contexto.** El chofer se liquida cada sábado según los días trabajados, los viajes internos y los adelantos recibidos.

**Decisión.** Calcular la liquidación al vuelo, sin tabla propia, para una semana de lunes a sábado: `sueldo_diario` por día trabajado más `monto_por_viaje` por cada ingreso extra de la semana, menos los gastos de categoría `adelanto_sueldo`. Los valores se configuran por bus y, para cada uno que no esté configurado, se usa `DEFAULT_SUELDO_DIARIO = 90` o `DEFAULT_MONTO_POR_VIAJE = 15`. En el área de trabajo se cambió la comparación a `is None` para que un valor configurado en cero sea válido.

**Consecuencias.** No hay datos duplicados que mantener, pero tampoco historial: si se cambia la tarifa del chofer, una semana ya pagada se recalcula con el valor nuevo. Los viajes internos se identifican por convención (cada ingreso extra cuenta como un viaje). La nueva categoría requirió dos migraciones el mismo día: según el docstring de `f6c2d9e3b8a4`, la primera versión añadía el valor en minúsculas, pero SQLAlchemy persiste el nombre del miembro del enum (`ADELANTO_SUELDO`) y no su valor. Ambas migraciones ejecutan `ALTER TYPE ... ADD VALUE IF NOT EXISTS` dentro de `autocommit_block()`, fuera de la transacción de Alembic.

#### DT-08. Fecha de negocio en zona `America/Lima`

- **Fecha y evidencia:** funciones de zona horaria desde 2026-05-18 (`7009406`); extensión a todo el backend sin commit. [timezone.py](../Backend/src/bovapp/services/timezone.py).
- **Estado:** vigente con cambios en desarrollo.

**Contexto.** El contenedor corre en UTC y el negocio opera en Lima (UTC-5). Con `date.today()`, "hoy" cambiaba cinco horas antes de lo esperado.

**Decisión.** Usar `today_lima()` y `now_lima()`, basadas en `ZoneInfo("America/Lima")`, en todo cálculo de fecha de negocio. Ambas funciones existen desde `7009406` y en el código confirmado se usaban solo en el pipeline del chat, en los prompts (mediante `date_context`) y en una herramienta de Sia. En el área de trabajo se sustituyeron los 14 usos restantes de `date.today()` en dashboard, reportes, tarifas, biblioteca, avisos, extractor de vencimientos, insights y herramientas de Sia; no queda ninguno en `Backend/src/` fuera del docstring de `timezone.py`.

**Consecuencias.** El comportamiento no depende de la zona del servidor. Ejecutar el backend fuera de Docker en Windows requiere el paquete `tzdata`, que no está en las dependencias (ver [Despliegue y operación](12-despliegue-y-operacion.md)).

### 3.3 Asistente Sia e inteligencia artificial

El funcionamiento detallado del asistente se describe en [Asistente Sia](08-asistente-sia.md). Aquí se registran las decisiones y su evolución.

#### DT-09. Pipeline de tres etapas con modelos por tarea

- **Fecha y evidencia:** 2026-05-18 (`7009406`). [pipeline.py](../Backend/src/bovapp/services/pipeline.py), [agent.py](../Backend/src/bovapp/services/agent.py), [config.py](../Backend/src/bovapp/config.py).
- **Estado:** vigente.

**Contexto.** Una respuesta con herramientas puede tardar varios segundos, y el usuario necesita saber que fue entendido.

**Decisión.** En el chat web, cada turno pasa por tres etapas: clasificación de intención con OpenAI (que además produce un acuse inmediato), agente con herramientas sobre DeepSeek y redacción final con OpenAI. Los saludos se resuelven solo con la etapa de intención (etiqueta `openai-intent`). El modo de voz omite la intención y la redacción (DT-13) y aplica un posprocesado determinista (`humanize_for_voice`).

**Consecuencias.** Hay dos proveedores y dos claves. Según el comentario de [agent.py](../Backend/src/bovapp/services/agent.py), DeepSeek se mantiene en la web por ser más económico y suficiente para el chat largo. Cada mensaje guarda la etiqueta del camino usado (`deepseek+openai`, `openai-intent` o `gpt-5-mini-quick`).

#### DT-10. Chat sobre WebSocket con audio en el mismo canal

- **Fecha y evidencia:** 2026-05-18 (`7009406`); audio en el mismo canal desde 2026-05-21 (`1a39a8f`), ajustado para Android el 2026-06-09 (`d96c455`, `bb2d7f6`) y con velocidad diferenciada desde 2026-06-10 (`5c3b03f`). [api/chat_ws.py](../Backend/src/bovapp/api/chat_ws.py).
- **Estado:** vigente.

**Contexto.** Un turno produce varios eventos: acuse, cada herramienta ejecutada, respuesta y, opcionalmente, audio.

**Decisión.** Usar un WebSocket (`/api/chat/ws`) para el chat, con un frame por evento. Tras el mensaje final se envía el MP3 de la síntesis como frame binario en la misma conexión. La síntesis es opcional (`tts_enabled`, falso por defecto) y usa velocidad 1.2 en voz y 1.0 en la web.

**Consecuencias.** Una sola conexión para texto y audio, y ningún crédito de síntesis gastado si el cliente no lo pide. La autenticación se resuelve en el handshake: `get_user_from_ws` acepta el header `Authorization`, el parámetro `?token=` o la cookie, y el cliente de Android usa el parámetro en la URL.

#### DT-11. Transcripción con ElevenLabs Scribe mediante proxy propio

- **Fecha y evidencia:** tiempo real desde 2026-05-21 (`1a39a8f`); modo por lotes desde 2026-06-09 (`435af3a`). [stt.py](../Backend/src/bovapp/services/stt.py), [api/stt_ws.py](../Backend/src/bovapp/api/stt_ws.py).
- **Estado:** vigente.

**Contexto.** El plan original y la documentación previa preveían Whisper de OpenAI ([ARCHITECTURE.md](../ARCHITECTURE.md) y el README del design system). En el historial de git no aparece ninguna implementación con Whisper: el código usó ElevenLabs desde su primera versión.

**Decisión.** Transcribir con ElevenLabs Scribe a través de un proxy del backend: `scribe_v2_realtime` por WebSocket (`/api/stt/ws`, audio PCM de 16 kHz generado por un AudioWorklet en la web) y `scribe_v2` por lotes (`POST /api/stt/transcribe`) para clientes nativos. El docstring de `api/stt_ws.py` justifica el proxy por no exponer la clave del proveedor y por centralizar reintentos y errores. El comentario del modo por lotes lo considera más preciso para frases cortas, porque el modelo recibe el audio completo.

**Consecuencias.** El backend mantiene una conexión saliente por sesión de voz. El mismo proveedor cubre transcripción y síntesis (`eleven_turbo_v2_5`). Algunos comentarios siguen hablando de "Scribe v1" aunque el modelo configurado es `scribe_v2` (L-27).

#### DT-12. Evolución de los modelos de lenguaje

- **Evidencia:** diferencias de [config.py](../Backend/src/bovapp/config.py) y [agent.py](../Backend/src/bovapp/services/agent.py) en los commits indicados.
- **Estado:** registro histórico. Los valores efectivos en producción dependen de variables de entorno que no forman parte del repositorio; aquí se registran los valores por defecto del código.

| Fecha | Commit | Componente | Cambio |
|---|---|---|---|
| 2026-05-21 | `1a39a8f` | Agente web (DeepSeek) | `deepseek-chat` a `deepseek-reasoner` |
| 2026-05-29 | `fa7e663` | Intención, redacción y otras tareas de OpenAI | `gpt-4o-mini` a `gpt-5.4-mini`, con `openai_reasoning_effort="high"` |
| 2026-06-09 | `badacf3` | Agente de voz | Se introduce `gpt-4o-mini` en lugar de DeepSeek |
| 2026-06-09 | `1761715` | Agente de voz | `gpt-4o-mini` a `gpt-5-mini`, razonamiento `minimal` |
| 2026-06-09 | `ea471b3` | Agente de voz | Razonamiento `minimal` a `low` |
| 2026-06-10 | `881dccc` | Agente de voz | Razonamiento `low` a `medium` |
| 2026-08-02 | `0f0d478` | Agente web (DeepSeek) | `deepseek-reasoner` a `deepseek-v4-pro`; el commit no declara el motivo |
| 2026-09-01 | `1a314eb` | Agente de voz | Razonamiento `medium` a `low` |
| 2026-09-01 | `48c435a` | Agente de voz | Razonamiento `low` a `minimal` |

La visión para comprobantes usa `openai_vision_model = "gpt-4o"` desde `cee4caf`. La oscilación del razonamiento en voz se explica en el comentario de [agent.py](../Backend/src/bovapp/services/agent.py): en junio se usaba `low` o `medium` para que el modelo redactara una prosa más natural (el mensaje de `ea471b3` menciona además el cumplimiento de las reglas del modo de voz), y en septiembre, una vez que la confirmación pasó a sintetizarse de forma determinista (DT-14), el razonamiento solo añadía latencia. El mismo comentario atribuye a mediciones en producción unos 9 s con `low` o `medium` y entre 0,4 y 1 s con `minimal`; esas cifras no pueden reproducirse desde el repositorio.

**Consecuencias.** El modelo de voz está escrito en el código (`agent_model = "gpt-5-mini"`) y no es configurable por entorno (L-12). La plantilla [.env.example](../Backend/.env.example) conserva valores anteriores (`OPENAI_MODEL=gpt-4o-mini`, `DEEPSEEK_MODEL=deepseek-chat`) (L-09).

#### DT-13. Modo de voz con previsualización y confirmación explícita

- **Fecha y evidencia:** 2026-06-09 (`badacf3`). [api/voice.py](../Backend/src/bovapp/api/voice.py), `_DRY_RUN_AWARE_TOOLS` en [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py).
- **Estado:** vigente.

**Contexto.** En voz, un error de transcripción o de interpretación podía guardar datos incorrectos, y el usuario debía poder cancelar sin dejar registros basura.

**Decisión.** Con `quick_mode=true`, las herramientas de escritura se ejecutan con `dry_run=True` y devuelven una vista previa sin tocar la base de datos. La app muestra la tarjeta, el usuario confirma con "Listo" y la app llama a `POST /api/voice/confirm` con el nombre y los argumentos de la herramienta; el endpoint la ejecuta sin pasar por el modelo de lenguaje. Solo acepta las cuatro herramientas que soportan simulación: `register_expense`, `register_extra_income`, `mark_day` y `change_tarifa`.

**Consecuencias.** La confirmación es inmediata y cancelar no requiere deshacer nada. Las demás herramientas de escritura disponibles en voz no pasan por esta confirmación (DT-31). El endpoint no compara los argumentos recibidos con la vista previa original ni usa clave de idempotencia (L-14).

```mermaid
sequenceDiagram
    participant U as Usuario
    participant A as App Android
    participant W as WebSocket de chat
    participant G as Agente gpt-5-mini
    participant V as Endpoint de confirmación
    participant BD as PostgreSQL
    U->>A: Orden hablada
    A->>W: Transcripción con quick_mode=true
    W->>G: Instrucción y flota inyectada
    G-->>W: Herramienta en dry_run
    W-->>A: Vista previa y confirmación sintetizada
    U->>A: Toca Listo
    A->>V: tool_name y args
    V->>BD: Ejecución real de la herramienta
    V-->>A: Resultado
```

#### DT-14. Reducción de latencia del modo de voz

- **Fecha y evidencia:** 2026-08-24 a 2026-09-01 (`d6e0764`, `a6d9317`, `df617cd`, `bf5a5b9`, `1a314eb`, `48c435a`, `77aca7d`, `92876c4`, `4536bbf`). [agent.py](../Backend/src/bovapp/services/agent.py).
- **Estado:** vigente.

**Contexto.** El tiempo entre la orden hablada y la tarjeta de confirmación dependía de varias llamadas al modelo y de su etapa de razonamiento. El comentario de [agent.py](../Backend/src/bovapp/services/agent.py) atribuye a esta última, con razonamiento `low` o `medium`, el 98 % de la latencia del asistente por voz medida en producción; la cifra no puede reproducirse desde el repositorio.

**Decisión.** Un conjunto de medidas aplicadas en un mismo día:

1. Inyectar la flota real en el prompt (`_fleet_context`) para evitar la llamada previa a `list_buses`.
2. Tras la vista previa, sintetizar la confirmación de forma determinista (`_synthesize_quick_confirmation`) en lugar de hacer una segunda llamada al modelo.
3. Razonamiento `minimal` (DT-12).
4. Reducir las herramientas de voz a 13 (`_QUICK_MODE_TOOL_NAMES`), sin `list_buses` ni las herramientas pesadas de reportes, presentaciones, facturas y lectura de documentos; de la biblioteca se conservan `list_documents` y `find_expiring_documents`.
5. Registrar como `otro` una categoría de gasto no reconocida, en lugar de devolver un error que provocaba reintentos del modelo.
6. Forzar `tool_choice="required"` en la primera ronda, para que una orden siempre produzca la tarjeta en vez de una narración sin acción.

En la web se tomó la decisión contraria para `list_buses` (`d6e0764`): Sia debe consultar la flota y no asumirla de memoria.

**Consecuencias.** Una escritura por voz sin ambigüedades se resuelve con una sola llamada al modelo, que es el objetivo declarado en el commit `df617cd`. La primera ronda obligatoria impide que el modelo responda solo con texto; las aclaraciones llegan en rondas posteriores. La confirmación sintetizada depende de que la vista previa esté completa, lo que motivó DT-16.

#### DT-15. Reintentos y tiempos de espera frente a los proveedores

- **Fecha y evidencia:** 2026-09-12 (`d3e3470` y `573832c`). [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py).
- **Estado:** vigente.

**Contexto.** Un corte de red momentáneo hacía fallar turnos completos, en particular consultas web con muchas llamadas a herramientas.

**Decisión.** `LLMClient` reintenta hasta dos veces (`max_retries=2`) ante errores de conexión y los códigos `429`, `500`, `502`, `503` y `504`, con espera exponencial de 0,5 s y 1 s. Un tiempo agotado se reintenta una sola vez, tras 0,5 s, porque ya consumió el tiempo de espera completo. No reintenta otros errores 4xx. El tiempo de espera de DeepSeek pasó del valor por defecto del cliente, 60 s, a 90 s (`d3e3470`) y luego a 120 s (`573832c`); el cliente de OpenAI conserva los 60 s.

**Consecuencias.** Los fallos transitorios quedan ocultos al usuario a costa de una latencia mayor en el peor caso. El cliente abre un `httpx.AsyncClient` en cada intento, sin reutilizar conexiones (L-06).

#### DT-16. Verificación de completitud de montos en voz

- **Fecha y evidencia:** sin commit. [quick_completeness.py](../Backend/src/bovapp/services/quick_completeness.py), funciones `_find_missing`, `_recover_missing_items` y `_complete_quick_turn` en [agent.py](../Backend/src/bovapp/services/agent.py); pruebas `test_quick_completeness.py` y `test_quick_mode_recovery.py`.
- **Estado:** en desarrollo.

**Contexto.** El docstring del módulo registra el fallo que lo originó: el 27 de septiembre de 2026, una orden con un gasto de S/ 500 en combustible y otro de S/ 62 en peajes produjo una sola herramienta, y el segundo monto se perdió sin tarjeta, error ni aviso.

**Decisión.** Un módulo puro (solo biblioteca estándar) extrae los montos que el usuario dijo con contexto fuerte de dinero ("S/ 62", "62 soles", "62 de peajes") y descarta fechas, placas, cantidades, precios por unidad, totales y autocorrecciones. Si falta algún monto entre los registrados, el agente hace **una** ronda de recuperación con `tool_choice="auto"`, limitada a `register_expense`, `register_extra_income` y `change_tarifa` en simulación y con un tope de 6 s (`_RECOVERY_TIMEOUT_S`). Si aun así falta algo, la respuesta lo menciona de forma visible. El criterio declarado es conservador: nada se guarda sin que el usuario toque "Listo".

**Consecuencias.** Un monto omitido ya no se pierde en silencio. Un falso positivo cuesta una llamada extra al modelo y, como máximo, una tarjeta adicional que el usuario puede descartar. La lógica de extracción de montos en español hablado es heurística y su cobertura depende de las pruebas (32 casos en `test_quick_completeness.py`).

#### DT-17. Presentaciones con plantillas HTML y Chromium; flujo único con vista previa

- **Fecha y evidencia:** 2026-05-21 (`1a39a8f`). [documents.py](../Backend/src/bovapp/services/documents.py), comentario de `TOOL_EXECUTORS` en [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py), [api/slide_previews.py](../Backend/src/bovapp/api/slide_previews.py).
- **Estado:** vigente.

**Contexto.** Sia debía producir reportes visuales con gráficos a partir de los datos del negocio.

**Decisión.** Las diapositivas son plantillas Jinja2 en HTML de 1280 x 720 px, descritas en un `manifest.json` que actúa como contrato entre el modelo y el renderizador. Chromium, mediante Playwright, genera el PDF de cada diapositiva y `pypdf` las concatena. El PPTX editable se arma con la biblioteca `dom-to-pptx`, cargada desde un CDN dentro de Chromium; el modo `visual` inserta una imagen por diapositiva con `python-pptx`. En la fase 8.1 se unificó el flujo: las herramientas `generate_document` y `confirm_data_for_document` dejaron de estar disponibles para el modelo, y el único camino es `generate_slide_preview`, que muestra una vista previa en el chat desde la que se descarga el PDF o el PPTX. Las vistas previas se reconstruyen desde `messages.tool_calls` cuando vence su caché de 24 h en `/tmp`.

**Consecuencias.** Se reutilizan HTML, CSS y Chart.js para los gráficos. La generación es lenta en presentaciones grandes, porque se lanza un Chromium por diapositiva, y el PPTX editable requiere acceso a internet desde el contenedor (L-07). El prompt del agente conserva instrucciones sobre las herramientas retiradas (L-13).

#### DT-18. Lectura de comprobantes en tres caminos

- **Fecha y evidencia:** 2026-05-28 (`cee4caf`, migraciones `b8d3c5a91f24`, `c5e1a9f3d7b2` y `d7f2b9c4e310`). [services/invoices.py](../Backend/src/bovapp/services/invoices.py), [config.py](../Backend/src/bovapp/config.py).
- **Estado:** vigente.

**Contexto.** Los comprobantes llegan como fotos, PDF o XML electrónico de SUNAT, con costos y precisión de lectura distintos.

**Decisión.** Tres caminos según el tipo de archivo: XML UBL 2.1 con un analizador directo, sin IA; PDF con texto vectorial extraído por PyMuPDF, o por visión si es escaneado; e imágenes con el modelo de visión (`gpt-4o` por defecto). La lectura devuelve un nivel de confianza. Se detectan duplicados por hash SHA-256 del archivo y por RUC, serie y número. Los comprobantes sin guardar son borradores que se eliminan tras `invoice_draft_ttl_hours = 6`, con una limpieza cada 60 minutos.

**Consecuencias.** El XML se procesa sin costo de IA. Los borradores dependen de una tarea periódica dentro del proceso, afectada por L-01.

### 3.4 Documentos, archivos y avisos

#### DT-19. Vista previa de archivos de Office con LibreOffice

- **Fecha y evidencia:** 2026-05-30 (`0631f1e`). [document_previews.py](../Backend/src/bovapp/services/document_previews.py), [Dockerfile](../Backend/Dockerfile).
- **Estado:** vigente.

**Contexto.** La biblioteca admite DOCX, XLSX y otros formatos que el navegador no muestra.

**Decisión.** Convertir a PDF con LibreOffice sin interfaz dentro del contenedor, guardar el PDF como vista previa y evitar conversiones simultáneas del mismo documento con un candado por documento.

**Consecuencias.** No se envían archivos a servicios de terceros. La imagen Docker incluye LibreOffice y un JRE sin interfaz, lo que aumenta su tamaño. El candado es de memoria de proceso y no protege entre los dos workers (L-01).

#### DT-20. Avisos de vencimiento reconciliados dentro del proceso

- **Fecha y evidencia:** 2026-05-30 (`9cd28aa`, migración `a1c2e4f6b8d0`); ventana ampliada el 2026-09-12 (`b84e240`). [notifications_scheduler.py](../Backend/src/bovapp/services/notifications_scheduler.py), [models/notification.py](../Backend/src/bovapp/models/notification.py), [main.py](../Backend/src/bovapp/main.py).
- **Estado:** vigente con cambios en desarrollo.

**Contexto.** Documentos como el SOAT o la revisión técnica vencen y deben renovarse con anticipación.

**Decisión.** Una tarea `asyncio` iniciada en el `lifespan` de la aplicación reconcilia los avisos al arrancar y cada 6 horas. En cada pasada intenta extraer la fecha de vencimiento de hasta 10 documentos por usuario. Un índice único parcial sobre los avisos no descartados evita duplicados. La ventana de "por vencer" pasó de 30 a 45 días (`EXPIRING_SOON_WINDOW_DAYS = 45`). En el área de trabajo, un aviso descartado deja de recrearse salvo que el documento se edite después del descarte o cambie el tipo de aviso.

**Consecuencias.** No se necesita cola ni servicio adicional, y Redis no se usa. Con varios workers la tarea se ejecuta una vez por proceso (L-01). La extracción automática selecciona los documentos sin fecha de vencimiento, de modo que los que siguen sin fecha (por ejemplo, porque no vencen) se vuelven a enviar al modelo en cada pasada, con un costo recurrente acotado por el límite de 10 documentos por usuario.

#### DT-21. Reclasificación entre Facturas y Documentos

- **Fecha y evidencia:** sin commit. [reclassify.py](../Backend/src/bovapp/services/reclassify.py), [api/invoices.py](../Backend/src/bovapp/api/invoices.py), [api/library.py](../Backend/src/bovapp/api/library.py).
- **Estado:** en desarrollo.

**Contexto.** Los archivos escaneados desde el teléfono podían terminar en el módulo equivocado, y la única solución era borrarlos y volver a subirlos.

**Decisión.** Mover el archivo entre módulos sin volver a subirlo: `POST /api/invoices/from-document/{document_id}` y `POST /api/library/documents/from-invoice/{invoice_id}`. Los bytes no cambian, por lo que el hash SHA-256 se conserva y el archivo puede localizarse después con `GET /api/library/locate`. Al pasar un documento a Facturas se guardan sus metadatos (nombre, vencimiento, carpeta, alcance y buses) en `raw_extracted["_from_document"]` para restaurarlos si vuelve. Las operaciones bloquean la fila con `SELECT ... FOR UPDATE` para ser seguras ante reintentos del móvil. Los nombres se derivan con funciones puras cubiertas por 18 pruebas.

**Consecuencias.** La web y Android comparten la operación, y la cola de subida de Android puede resolver cambios de tipo hechos sin señal (DT-27). Solo los formatos admitidos por Facturas (`jpg`, `jpeg`, `png`, `webp`, `heic`, `pdf` y `xml`) pueden pasar a ese módulo.

#### DT-22. Enlaces públicos de solo lectura para presentaciones

- **Fecha y evidencia:** 2026-09-12 (`c34ad94`, `573832c`, migración `a7f1c3e9d520`), con ajustes del visor el 2026-09-12 y el 2026-09-13 (`6725617`, `ac75d22`). [api/share.py](../Backend/src/bovapp/api/share.py), [models/shared_link.py](../Backend/src/bovapp/models/shared_link.py).
- **Estado:** vigente.

**Contexto.** Personas sin cuenta en el sistema necesitaban ver reportes sin recibir archivos ni acceder a la sesión del propietario.

**Decisión.** Enlaces con un token de 256 bits (`secrets.token_urlsafe(32)`), permanentes hasta su revocación (`revoked_at`). El visor lo sirve el backend, no la SPA: cada diapositiva va en un `iframe` con `sandbox` sin `allow-same-origin`, con CSP estricta, `X-Robots-Tag: noindex, nofollow` y `Cache-Control: no-store`. Crear o revocar un enlace exige sesión; verlo no.

**Consecuencias.** Compartir no expone la sesión del dueño ni permite inyectar plantillas o datos por la URL. El enlace no caduca por tiempo y depende de que la conversación de origen exista, porque la vista previa se reconstruye desde ella.

### 3.5 Seguridad, infraestructura y despliegue

#### DT-23. Doble transporte de credenciales

- **Fecha y evidencia:** cookies y CSRF desde 2026-05-21 (`1a39a8f`); Bearer para móvil desde 2026-06-06 (`0f44cdb`). [services/auth.py](../Backend/src/bovapp/services/auth.py), [services/security.py](../Backend/src/bovapp/services/security.py), [config.py](../Backend/src/bovapp/config.py).
- **Estado:** vigente.

**Contexto.** La web necesita sesiones seguras en el navegador; la app nativa no maneja cookies de forma natural.

**Decisión.** Un único motor de JWT HS256 con token de acceso de 8 horas (`auth_access_token_minutes = 480`) y token de renovación de 7 o 30 días. En la web, los tokens viajan en cookies `httpOnly` (`bov_access`, `bov_refresh`) y las mutaciones exigen CSRF de doble envío (cookie `bov_csrf` igual al header `X-CSRF-Token`). En Android, el token viaja en `Authorization: Bearer` y no se exige CSRF, porque otro origen no puede fijar headers personalizados.

**Consecuencias.** Ambos clientes conviven sobre los mismos endpoints. Los tokens no tienen estado en el servidor, por lo que no pueden revocarse antes de su vencimiento.

#### DT-24. Almacenamiento abstracto local o Cloudflare R2

- **Fecha y evidencia:** 2026-06-05 (`1a9241a`). [object_storage.py](../Backend/src/bovapp/services/object_storage.py), [config.py](../Backend/src/bovapp/config.py).
- **Estado:** vigente.

**Contexto.** El disco de un contenedor gestionado no es persistente entre despliegues, y el desarrollo local no debía depender de una cuenta en la nube.

**Decisión.** Una capa `object_storage` con dos implementaciones seleccionadas por `STORAGE_BACKEND`: `local` (disco bajo `STORAGE_LOCAL_BASE`) y `r2` (API compatible con S3, vía `boto3` y `aioboto3`). Las claves se organizan por dominio y usuario, por ejemplo `documents/{user_id}/{document_id}.{ext}`. Para herramientas que necesitan una ruta local (LibreOffice, Playwright), `checkout()` devuelve la ruta real con `local` y, con `r2`, descarga el objeto a un temporal y lo borra al terminar. El docstring justifica R2 por no cobrar transferencia de salida y por su capa gratuita de 10 GB; el mensaje del commit menciona solo esta última.

**Consecuencias.** Los archivos persistentes sobreviven a los redespliegues. Los temporales siguen en `/tmp` y se pierden (L-02). Qué implementación usa producción depende de variables de entorno que no forman parte del repositorio.

#### DT-25. Despliegue gestionado con migraciones en el arranque

- **Fecha y evidencia:** 2026-06-05 (`1a9241a`, `368e6fe`, `e3420c0`, `1cbf6fa`). [Dockerfile](../Backend/Dockerfile), [entrypoint.sh](../Backend/entrypoint.sh), [vercel.json](../Frontend/vercel.json), [apiBase.ts](../Frontend/src/lib/apiBase.ts).
- **Estado:** vigente.

**Contexto.** La documentación previa preveía un VPS con Docker y nginx. Para un único desarrollador, un hosting gestionado reduce la operación.

**Decisión.** La web se publica en Vercel, con un rewrite de `/api/:path*` hacia `https://api.example.com/api/:path*` y un fallback de SPA. Como Vercel no reenvía WebSockets, la web abre los WebSockets directamente contra `VITE_API_URL`. El backend es una imagen Docker basada en `python:3.12-slim` cuyo `entrypoint.sh` ejecuta `alembic upgrade head` (si falla, el contenedor no arranca) y luego Uvicorn con `--workers 2`. Los comentarios del `Dockerfile` y de `.env.example` orientan el despliegue a Railway; el repositorio no contiene archivos de configuración de esa plataforma.

**Consecuencias.** Las migraciones se aplican solas en cada despliegue. Los dos workers duplican las tareas del `lifespan` (L-01). La cookie de la web debe llegar al WebSocket directo, lo que depende de la configuración de dominio del despliegue, no visible en el repositorio. El detalle está en [Despliegue y operación](12-despliegue-y-operacion.md).

### 3.6 Aplicación Android

Las decisiones de esta sección se verificaron en la copia local de `Bovapp/`, que no está en git. La documentación completa está en [Documentación técnica de la app Android](10-app-android.md).

#### DT-26. Sesión de Android que funciona sin señal

- **Fecha y evidencia:** sin historial de git. [AuthRepository.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/auth/AuthRepository.kt), [TokenStore.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/auth/TokenStore.kt).
- **Estado:** vigente en la copia local.

**Contexto.** El usuario trabaja en ruta, con conectividad irregular, y la app debía abrirse aunque no hubiera red.

**Decisión.** Guardar los tokens y el último usuario validado en `EncryptedSharedPreferences` (AES-256-GCM con clave maestra en el Android Keystore). Al abrir la app con un usuario guardado se consulta `/me` en paralelo. Si responde en menos de 3 s (`BOOTSTRAP_WAIT_MS`), se aplica su resultado; si no, se entra con el usuario guardado y la validación termina en segundo plano. Sin usuario guardado, la app espera la respuesta de `/me`. Solo un `401` o `403` cierra la sesión; la falta de red, un tiempo agotado o un error del servidor la mantienen. Las transiciones de estado usan `compareAndSet` para no pisar un cierre de sesión ocurrido mientras tanto.

**Consecuencias.** La app abre sin señal con el último usuario conocido. El cierre de sesión solo borra los tokens locales: no revoca la renovación en el servidor ni borra las cachés offline (L-24).

#### DT-27. Escáner de ML Kit y escaneos locales con subida diferida

- **Fecha y evidencia:** septiembre de 2026, sin historial de git. [libs.versions.toml](../Bovapp/gradle/libs.versions.toml) (`mlkitDocScanner = "16.0.0-beta1"`), [ScanUploader.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/scan/ScanUploader.kt).
- **Estado:** vigente en la copia local.

**Contexto.** Hubo un escáner propio basado en OpenCV y un modelo de segmentación LiteRT (FairScan). Su código quedó respaldado en `Bovapp/scanner_backup_20260901/` (siete archivos `.kt`, duplicados en `Bovapp/scanner_backup_/`) y ya no se referencia desde `app/src/main`. CameraX sigue como dependencia, pero solo para el modo Foto (`PhotoCameraScreen`).

**Decisión.** Usar Google ML Kit Document Scanner para la captura y un gestor local "Mis escaneos": el PDF se guarda primero en el teléfono y se sube en segundo plano. La cola reintenta al recuperar la red (`NetworkCallback`) y evita duplicados buscando el archivo por su hash SHA-256 con `GET /api/library/locate` antes de volver a subirlo.

**Consecuencias.** La captura queda a cargo de un componente mantenido por Google. El APK de depuración actual pesa unos 32,7 MB (32 652 707 bytes); el tamaño anterior no puede verificarse por falta de historial. Quedan restos del escáner anterior en la configuración de compilación (L-25).

### 3.7 Interfaz y lenguaje

#### DT-28. Rediseño visual con modo oscuro

- **Fecha y evidencia:** 2026-06-04 (`461fa5f`, `a8979ea`, `b82e648`). [tokens.css](../Frontend/src/styles/tokens.css), [tailwind.config.ts](../Frontend/tailwind.config.ts).
- **Estado:** vigente.

**Contexto.** La primera interfaz web seguía el design system original. El mensaje del commit resume el objetivo: animaciones, tema oscuro y un filtro de color ("true tono"), que en la interfaz se ofrece como "Tono cálido" ([FeelingMenu.tsx](../Frontend/src/components/FeelingMenu.tsx)).

**Decisión.** Reemplazar la tipografía Manrope por Inter en la web, añadir modo oscuro por clase (`darkMode: "class"`), un filtro de tono cálido, superficies translúcidas y gradientes decorativos, y un botón flotante de Sia. El color de marca `#14525E` y los colores de estado se mantuvieron.

**Consecuencias.** La web se aparta del design system en tipografía, gradientes y animaciones con rebote. Android usa otra combinación (Plus Jakarta Sans e Inter, y la fuente monoespaciada del sistema en lugar de JetBrains Mono, según [Type.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/ui/theme/Type.kt)). El detalle está en [Documentación técnica del frontend web](09-frontend-web.md).

#### DT-29. Español neutro con "tú" en interfaz y prompts

- **Fecha y evidencia:** 2026-06-05 (`eae9a49`), 2026-08-02 (`eabeb65`), 2026-09-06 (`5013bda`) y 2026-09-13 (`2bd46bf`), más correcciones en el área de trabajo.
- **Estado:** vigente con cambios en desarrollo.

**Contexto.** El público es peruano, y en textos de interfaz, prompts y comentarios se había colado voseo rioplatense. En un asistente de voz, el registro del prompt se traslada a las respuestas habladas.

**Decisión.** Español neutro con "tú" en toda la interfaz, en los prompts de Sia y en los mensajes de error.

**Consecuencias.** Hizo falta más de una ronda de limpieza, porque el voseo reaparece en formas difíciles de detectar. Quedan restos en comentarios de [.env.example](../Backend/.env.example).

#### DT-30. Color de identificación por bus

- **Fecha y evidencia:** 2026-07-04 (`f47fd4f`, migración `c3d5e7f9a2b4`). [models/bus.py](../Backend/src/bovapp/models/bus.py).
- **Estado:** vigente.

**Contexto.** Con varios buses, el usuario necesitaba saber a simple vista qué calendario estaba viendo.

**Decisión.** Una columna `color` (`VARCHAR(7)`, formato `#RRGGBB`) con una paleta de ocho colores. La migración asignó colores según el orden de los identificadores de cada usuario, y `POST /api/buses`, si el cliente no envía un color, toma el de la paleta que corresponde a la cantidad actual de buses del usuario, de forma cíclica cada ocho (el mensaje del commit habla del "siguiente color libre", pero el código no comprueba qué colores están en uso).

**Consecuencias.** El color del bus aparece en pestañas, calendario y banners. Es un dato de presentación guardado en el modelo de dominio.

### 3.8 Decisiones abiertas

#### DT-31. Escrituras por voz sin previsualización

- **Fecha y evidencia:** desde 2026-06-09 (`badacf3`); ámbito de voz fijado el 2026-09-01 (`77aca7d`). `_QUICK_MODE_TOOL_NAMES` en [agent.py](../Backend/src/bovapp/services/agent.py); `_DRY_RUN_AWARE_TOOLS` y `execute_tool` en [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py).
- **Estado:** abierta.

**Contexto.** El conjunto de herramientas de voz incluye `set_day_note`, `set_month_note`, `delete_expense` y `delete_extra_income`. Ninguna soporta simulación, y `execute_tool` solo pasa `dry_run=True` a las herramientas que lo soportan; las demás se ejecutan de verdad.

**Situación actual.** En voz, esas cuatro herramientas guardan o borran datos de inmediato, sin tarjeta ni confirmación con "Listo". El código lo reconoce: el comentario de `_RECOVERABLE_TOOLS` las excluye de la ronda de recuperación precisamente porque "correrían de verdad".

**Opciones.** Hacerlas compatibles con la simulación e incorporarlas a `POST /api/voice/confirm`; retirarlas del conjunto de voz; o mantener el comportamiento actual y documentarlo como deliberado. La elección es una decisión de producto pendiente.

### 3.9 Facturación

#### DT-32. Preliminares de factura con un núcleo puro y el formato del portal SUNAT SOL

- **Fecha y evidencia:** sin commit (7 de octubre de 2026). [services/preliminares/](../Backend/src/bovapp/services/preliminares/), [preliminares_bovapp.py](../Backend/src/bovapp/services/preliminares_bovapp.py), [api/preliminares.py](../Backend/src/bovapp/api/preliminares.py), [models/preliminar.py](../Backend/src/bovapp/models/preliminar.py), migración `b6d4f2a8c913`.
- **Estado:** en desarrollo.

**Contexto.** Antes de emitir cada factura en el portal SUNAT SOL, el negocio le envía al cliente una preliminar para que la apruebe. Se armaba a mano en el portal y lo que el cliente recibe es la pantalla de preliminar impresa desde el navegador. La emisión de comprobantes se trasladará más adelante a siresu.

**Decisión.**

- Separar un núcleo puro ([services/preliminares/](../Backend/src/bovapp/services/preliminares/): modelo, cálculo, descripción y PDF, sin base de datos ni FastAPI y con importaciones relativas) de la integración con BovApp, para poder llevarlo a siresu sin cambios y usarlo por línea de comandos.
- Que el modelo de lenguaje solo entregue datos: el IGV, la detracción, el neto, el vencimiento y el monto en letras los calcula el código con `Decimal`, y la herramienta de Sia rechaza los parámetros que no están en su esquema.
- Reproducir por defecto la pantalla de preliminar del portal, que es lo que el cliente ya conoce, con fuentes libres empaquetadas junto con su licencia (Bitstream Vera en lugar de Verdana, Helvetica y Courier en lugar de Arial y Consolas), y conservar como alternativa la representación impresa de la factura marcada como preliminar.
- No guardar el PDF: el historial guarda la entrada completa en JSON y el PDF se vuelve a dibujar cuando se pide, con un correlativo interno por usuario que el formato del portal no imprime (va en los metadatos y en el nombre del archivo).
- Tomar las reglas de armado de un corpus de preliminares y facturas reales: "SERVICIO PRINCIPAL", semanas sin contar los domingos, rango por días trabajados, placas en el orden de la flota y vencimiento el mismo día del mes siguiente.

**Consecuencias.** El cálculo es determinista y está cubierto por 457 pruebas. Una preliminar del historial se puede volver a descargar con el mismo contenido, aunque un cambio futuro en el código del dibujo cambiaría también los PDF que se redibujen; si por un cambio así ya no se pudiera dibujar, la re-descarga responde 422 con el motivo, no un error 500. La fidelidad del formato depende de fuentes sustitutas y de que PyMuPDF no aplica interletraje. La función todavía no tiene pantalla propia: se usa a través de Sia o de la API. El detalle está en [Preliminares de factura](16-preliminares-de-factura.md).

---

## 4. Limitaciones conocidas y deuda técnica

Cada limitación se verificó en el código actual. La columna "Impacto" resume la consecuencia práctica; el trabajo futuro asociado está en la sección 5.

### 4.1 Backend y operación

| Id | Limitación | Evidencia | Impacto |
|---|---|---|---|
| L-01 | Las tareas de fondo se ejecutan una vez por worker. `entrypoint.sh` arranca Uvicorn con `--workers 2` y cada worker ejecuta el `lifespan`: limpieza de borradores de facturas, reconciliación de avisos y creación del primer superadministrador. No hay candado entre procesos | [entrypoint.sh](../Backend/entrypoint.sh), [main.py](../Backend/src/bovapp/main.py) | Trabajo duplicado; el índice único parcial evita avisos repetidos, pero, según el código (no se comprobó en ejecución), las dos pasadas simultáneas pueden enviar los mismos documentos al modelo en la extracción de vencimientos. El candado de vistas previas de Office es por proceso |
| L-02 | Estado efímero en `/tmp`: adjuntos del chat (1 h, `pdf_uploads.py`), documentos generados por Sia (24 h, `generated_docs.py`) y caché de vistas previas (24 h) | [pdf_uploads.py](../Backend/src/bovapp/services/pdf_uploads.py), [generated_docs.py](../Backend/src/bovapp/services/generated_docs.py) | Un redespliegue invalida adjuntos y descargas pendientes; las vistas previas de presentaciones se reconstruyen |
| L-03 | Redis está declarado sin uso: figura en [pyproject.toml](../Backend/pyproject.toml) (`redis>=5.2.0`), en `config.py` (`redis_host`, `redis_port`) y en `docker-compose.yml`, pero ningún módulo de `Backend/src/` lo importa | [config.py](../Backend/src/bovapp/config.py), [docker-compose.yml](../docker-compose.yml) | Un servicio más en desarrollo sin función |
| L-04 | Sin monitoreo de errores ni métricas. No se encontraron Sentry, Prometheus ni equivalentes. `GET /health` devuelve `{"status": "ok"}` sin comprobar la base de datos | [main.py](../Backend/src/bovapp/main.py) | Los fallos en producción solo se detectan por los logs o por el usuario |
| L-05 | Respaldo de la base de datos manual, con un script de PowerShell que ejecuta `pg_dump` | [backup_db.ps1](../scripts/backup_db.ps1) | La frecuencia de respaldo depende de una acción humana |
| L-06 | Rendimiento no optimizado en puntos concretos: el cliente de modelos no tiene streaming (el comentario de `llm_clients.py` lo deja para una fase futura) y abre un `httpx.AsyncClient` por intento; la generación de presentaciones lanza un Chromium por diapositiva | [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py), [documents.py](../Backend/src/bovapp/services/documents.py) | Mayor latencia en respuestas largas y en presentaciones con muchas diapositivas |
| L-07 | El PPTX editable carga `dom-to-pptx@latest` desde `cdn.jsdelivr.net` en tiempo de ejecución | `_DOM_TO_PPTX_CDN` en [documents.py](../Backend/src/bovapp/services/documents.py) | Depende de la red y de una versión no fijada; un cambio en la biblioteca puede romper la exportación sin cambios en el código |
| L-08 | El comentario del `Dockerfile` afirma que la capa de dependencias solo se reconstruye al cambiar `pyproject.toml`, pero `COPY src ./src` va antes de `uv pip install` | [Dockerfile](../Backend/Dockerfile) | Cualquier cambio de código reinstala dependencias y Chromium; construcciones más lentas |
| L-09 | La plantilla de variables está desactualizada respecto de `config.py`: `OPENAI_MODEL=gpt-4o-mini`, `DEEPSEEK_MODEL=deepseek-chat` y una mención a Whisper en las notas de despliegue | [.env.example](../Backend/.env.example), [config.py](../Backend/src/bovapp/config.py) | Quien copie la plantilla tal cual desplegará modelos distintos de los previstos |
| L-10 | La migración `dbff7a1b8d96` ("add monthly_notes") está vacía y repite el nombre de `cf59b7476cd9` | `Backend/alembic/versions/dbff7a1b8d96_add_monthly_notes.py` | Ruido en la cadena de migraciones; sin efecto funcional |

### 4.2 Asistente Sia

| Id | Limitación | Evidencia | Impacto |
|---|---|---|---|
| L-11 | Escrituras por voz sin confirmación (DT-31) | [agent.py](../Backend/src/bovapp/services/agent.py), [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py) | Una nota o un borrado mal interpretado se aplica sin revisión |
| L-12 | El modelo del agente de voz y su nivel de razonamiento están escritos en el código (`"gpt-5-mini"`, `"minimal"`), no en la configuración | [agent.py](../Backend/src/bovapp/services/agent.py) | Cambiar de modelo requiere un despliegue de código |
| L-13 | Los prompts contienen instrucciones desalineadas con el código: ocho líneas mencionan `generate_document` y `confirm_data_for_document`, que no están registradas en `TOOL_EXECUTORS`; y los prompts de intención y redacción permiten emojis ("Emojis permitidos"), en contra de la regla del design system | [prompts.py](../Backend/src/bovapp/services/prompts.py) | Contexto innecesario para el modelo y respuestas que pueden contradecir la guía visual |
| L-14 | `POST /api/voice/confirm` valida el nombre de la herramienta contra una lista blanca, pero no compara los argumentos con la vista previa ni usa clave de idempotencia | [api/voice.py](../Backend/src/bovapp/api/voice.py) | Un doble envío del cliente puede duplicar un registro; la protección depende de la app |
| L-15 | En el chat web, las escrituras de Sia se aplican de inmediato, sin confirmación, y la web no invalida las consultas de calendario, dashboard o gastos tras un turno del chat; la actualización llega al vencer `staleTime` (30 s) o al navegar | [pipeline.py](../Backend/src/bovapp/services/pipeline.py), [main.tsx](../Frontend/src/main.tsx), [ChatPage.tsx](../Frontend/src/pages/ChatPage.tsx) | Pantallas que muestran datos anteriores a la acción de Sia durante un tiempo |
| L-16 | La caché del insight de pronóstico se indexa solo por `months_lookback`, sin el mes en curso | [dashboard_insights.py](../Backend/src/bovapp/services/dashboard_insights.py) | El mismo pronóstico se sirve hasta que el usuario fuerza su actualización |
| L-17 | `execute_tool` captura cualquier excepción y la convierte en `{"error": ...}` sin hacer `rollback` de la sesión | [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py) | Si una herramienta falla a mitad de una escritura, las siguientes del mismo turno podrían encontrar la sesión en un estado inválido. No se verificó en ejecución |

### 4.3 Seguridad

Los controles de sesión, CSRF y aislamiento por usuario se describen en [Documentación técnica del backend](06-backend.md) y en [Referencia de la API](07-referencia-api.md).

### 4.4 Modelo de datos

| Id | Limitación | Evidencia | Impacto |
|---|---|---|---|
| L-22 | `placa` y `alias` de los buses son únicos a nivel global, no por usuario | [models/bus.py](../Backend/src/bovapp/models/bus.py) | Con varios usuarios reales, dos empresas no podrían registrar la misma placa o el mismo alias |
| L-23 | Cada vista resuelve por su cuenta la tarifa de un día. El calendario y el informe Excel usan la tarifa aplicada al registro diario y, si falta, la vigente en la fecha; el dashboard suma solo por `tarifa_aplicada_id` con una unión externa, por lo que un día trabajado sin tarifa aplicada suma 0 en el dashboard. No se verificó si en la práctica existen registros así | [api/calendar.py](../Backend/src/bovapp/api/calendar.py), [api/dashboard.py](../Backend/src/bovapp/api/dashboard.py), [excel_report.py](../Backend/src/bovapp/services/excel_report.py) | Posibles diferencias entre vistas; no hay pruebas automatizadas de estos cálculos |

### 4.5 Aplicación Android

| Id | Limitación | Evidencia | Impacto |
|---|---|---|---|
| L-24 | El cierre de sesión no borra la copia offline de la biblioteca, la caché de archivos descargados, los escaneos locales ni la conversación de voz. `allowBackup="true"` excluye del respaldo solo las preferencias cifradas de sesión | [AuthRepository.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/auth/AuthRepository.kt), [backup_rules.xml](../Bovapp/app/src/main/res/xml/backup_rules.xml) | Datos del negocio que permanecen en el teléfono y en su respaldo tras cerrar sesión |
| L-25 | Restos del escáner anterior: `download-tflite.gradle.kts` sigue aplicado y descarga un modelo `.tflite` que se empaqueta sin usarse (`assets/fairscan-segmentation-model.tflite`, unos 4,9 MB dentro del APK de depuración); el repositorio JitPack se declara "para OpenCV"; `minSdk = 26` se justifica por LiteRT; `org.gradle.jvmargs=-Xmx4096m` | [build.gradle.kts](../Bovapp/app/build.gradle.kts), [settings.gradle.kts](../Bovapp/settings.gradle.kts), [gradle.properties](../Bovapp/gradle.properties) | Peso muerto en el APK, compilación inicial que requiere red y justificaciones obsoletas |
| L-26 | Sin configuración de publicación: no hay `signingConfig`, `isMinifyEnabled = false`, versión `1.0` sin incrementos y `BASE_URL` fija en el código, sin variantes para desarrollo y producción | [build.gradle.kts](../Bovapp/app/build.gradle.kts), [BovApiConfig.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/api/BovApiConfig.kt) | La distribución depende de compilaciones de depuración; apuntar a un backend local exige editar el código |

### 4.6 Calidad, repositorio y documentación

| Id | Limitación | Evidencia | Impacto |
|---|---|---|---|
| L-27 | Documentación y comentarios desalineados con el código: `ARCHITECTURE.md` describe Whisper, 14 migraciones (hoy son 20) y un despliegue en VPS; el design system no refleja el rediseño; comentarios que citan "Scribe v1" o `gpt-4o-mini` en el modo de voz; el docstring de módulo de `excel_report.py` describe el precio base del mes con la regla de la tarifa más frecuente, ya reemplazada | [ARCHITECTURE.md](../ARCHITECTURE.md), [stt.py](../Backend/src/bovapp/services/stt.py), [agent.py](../Backend/src/bovapp/services/agent.py), [excel_report.py](../Backend/src/bovapp/services/excel_report.py) | Riesgo de que un desarrollador nuevo tome como vigente información antigua |
| L-28 | Cobertura de pruebas reducida: 63 pruebas del backend, todas sin commit y centradas en lógica pura y en el agente con dobles; ninguna prueba de endpoints, cálculos del dashboard, tarifas, sueldo o autenticación; cero pruebas en el frontend; 15 pruebas unitarias en Android (una es la plantilla por defecto) | `Backend/tests/`, [Pruebas y calidad](13-pruebas-y-calidad.md) | Las regresiones en reglas de negocio no se detectan de forma automática |
| L-29 | Sin integración continua ni linters en el frontend: no existe `.github/`; Ruff está configurado pero no se ejecuta de forma automática; la única verificación estática de la web es `tsc -b` dentro de `npm run build` | [pyproject.toml](../Backend/pyproject.toml), [package.json](../Frontend/package.json) | Los errores se detectan al desplegar |
| L-30 | La app Android no está bajo control de versiones ni tiene copia remota dentro del repositorio | [.gitignore](../.gitignore) | Riesgo de pérdida del código y ausencia de historial para auditar cambios |

---

## 5. Trabajo futuro sugerido

Las propuestas se ordenan por prioridad y remiten a las limitaciones que resuelven. Son recomendaciones derivadas de este análisis, no compromisos del proyecto.

### 5.1 Prioridad alta: consolidación

1. **Confirmar el trabajo en desarrollo.** Hacer commit de la verificación de completitud, la reclasificación, la fecha de Lima y las pruebas, y desplegarlos como una versión identificable. Aprovechar para incrementar las versiones declaradas (`0.1.0`, `1.0`) y etiquetar las versiones en git.
2. **Versionar la app Android** (L-30), en un repositorio propio o dentro de este, retirando `/Bovapp/` del `.gitignore`.
3. **Resolver DT-31** (L-11). La opción más coherente con DT-13 es hacer compatibles con la simulación las cuatro herramientas y aceptarlas en `POST /api/voice/confirm`; para los borrados, la vista previa puede mostrar el registro que se va a eliminar.
4. **Coordinar las tareas de fondo** (L-01), con un candado consultivo de PostgreSQL (`pg_try_advisory_lock`) al inicio de cada pasada, o bien moviéndolas a un proceso dedicado con un único worker.
5. **Idempotencia en la confirmación de voz** (L-14): un identificador de vista previa generado por el servidor, que `POST /api/voice/confirm` acepte una sola vez y cuyos argumentos compare con los emitidos.
6. **Respaldos automáticos y monitoreo básico** (L-04, L-05): respaldo programado de la base de datos, captura de errores con un servicio de monitoreo y un `GET /health` que compruebe la conexión con PostgreSQL.

### 5.2 Prioridad media: calidad y seguridad

1. **Ampliar las pruebas** (L-28): pruebas de endpoints con `httpx.AsyncClient` contra una base de datos de prueba; pruebas de los cálculos de tarifas, dashboard, sueldo e informe Excel sobre un mismo conjunto de datos (L-23); pruebas de componentes en la web y de ViewModels en Android.
2. **Integración continua** (L-29): un flujo que ejecute Ruff, pytest, `tsc -b` y las pruebas unitarias de Android en cada push.
3. **Limpiar la configuración** (L-09, L-13, L-25, L-27): actualizar `.env.example`; retirar de los prompts las referencias a herramientas eliminadas y alinear la política de emojis; eliminar el script `.tflite`, el repositorio JitPack y las justificaciones obsoletas de Android; corregir los comentarios desactualizados.
4. **Eliminar dependencias de red en tiempo de ejecución** (L-07): incluir en la imagen una versión fija de `dom-to-pptx`.
5. **Cierre de sesión completo en Android** (L-24): borrar cachés offline y escaneos ya sincronizados al cerrar sesión, y revisar qué datos entran en el respaldo del sistema.

### 5.3 Evolución del producto y de la arquitectura

1. **Respuestas en streaming** (L-06): implementar `chat_stream()` en `LLMClient`, previsto en su comentario de cabecera, y reutilizar el cliente HTTP entre llamadas.
2. **Latencia percibida en voz:** mostrar la tarjeta de confirmación en cuanto se conozca la herramienta, sin esperar al cierre del turno.
3. **Configuración de modelos por entorno** (L-12): mover el modelo y el razonamiento del modo de voz a `config.py`.
4. **Multiusuario real** (L-22): unicidad de placa y alias por usuario y retiro del respaldo `DEFAULT_USER_ID`.
5. **Decidir el papel de Redis** (L-03): usarlo como candado distribuido y caché, lo que resolvería también L-01, o retirarlo de las dependencias y del `docker-compose.yml`.
6. **Historial de liquidaciones** (DT-07): si el negocio lo requiere, registrar cada liquidación pagada para que un cambio de tarifa del chofer no altere semanas pasadas.
7. **Invalidación de datos tras acciones de Sia en la web** (L-15): invalidar las consultas afectadas según las herramientas ejecutadas en el turno.
8. **Distribución de Android** (L-26): firma de publicación, minificación, variantes de compilación para desarrollo y producción, y un canal de distribución interno.

---

## 6. Documentos relacionados

| Documento | Relación con este documento |
|---|---|
| [Visión general del sistema](01-vision-general.md) | Contexto del proyecto, estado actual y resumen de la evolución |
| [Stack tecnológico](02-stack-tecnologico.md) | Versiones y justificación de cada tecnología |
| [Arquitectura del sistema](03-arquitectura.md) | Resumen de decisiones arquitectónicas (AD-01 a AD-15) y limitaciones de arquitectura |
| [Patrones de diseño](04-patrones-de-diseno.md) | Patrones que materializan varias de las decisiones registradas |
| [Modelo de datos](05-modelo-de-datos.md) | Tablas, migraciones y restricciones citadas en DT-03 a DT-07 |
| [Asistente Sia](08-asistente-sia.md) | Funcionamiento detallado de DT-09 a DT-16 |
| [Documentación técnica de la app Android](10-app-android.md) | Detalle de DT-26 y DT-27 |
| [Despliegue y operación](12-despliegue-y-operacion.md) | Operación de DT-24 y DT-25 |
| [Pruebas y aseguramiento de la calidad](13-pruebas-y-calidad.md) | Estado de las pruebas citado en L-28 y L-29 |
| [Glosario](15-glosario.md) | Términos del dominio y siglas |
| [Preliminares de factura](16-preliminares-de-factura.md) | Detalle de DT-32 |
