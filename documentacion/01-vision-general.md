# Visión general del sistema

**Proyecto:** BovApp, sistema de gestión de flota de buses con asistente de voz
**Autor:** Fabricio Obando Gamboa
**Versión del documento:** 1.0, septiembre de 2026

---

## 1. Propósito de este documento

Este documento presenta BovApp a nivel de producto y de sistema: el problema que resuelve, el contexto en el que nace, las personas que lo usan y sus restricciones, los objetivos, el alcance funcional de cada módulo, los tres componentes de software que lo forman y el estado actual del proyecto. Está dirigido a dos lectores: el jurado que evalúa el proyecto como trabajo de tesis y el desarrollador que se incorpora al código y necesita un mapa antes de entrar al detalle.

La descripción corresponde al código del repositorio al 28 de septiembre de 2026: el último commit de la rama `main` (`2bd46bf`, del 13 de septiembre de 2026) más un conjunto de cambios presentes en el área de trabajo que todavía no forman parte de un commit. Esas funciones se señalan como "en desarrollo" (sección 8.3).

Los detalles técnicos se desarrollan en el resto del conjunto documental:

| Documento | Contenido |
|---|---|
| [01. Visión general del sistema](01-vision-general.md) | Este documento |
| [02. Stack tecnológico](02-stack-tecnologico.md) | Lenguajes, frameworks, librerías, servicios externos y versiones |
| [03. Arquitectura del sistema](03-arquitectura.md) | Componentes, comunicación, flujos principales y despliegue lógico |
| [04. Patrones de diseño](04-patrones-de-diseno.md) | Patrones aplicados en backend, web y Android |
| [05. Modelo de datos](05-modelo-de-datos.md) | Entidades, relaciones, reglas de cálculo y migraciones |
| [06. Documentación técnica del backend](06-backend.md) | Organización y funcionamiento del servidor FastAPI |
| [07. Referencia de la API](07-referencia-api.md) | Endpoints REST y WebSocket |
| [08. Asistente Sia: chat, voz e inteligencia artificial](08-asistente-sia.md) | Chat, voz, herramientas del agente y proveedores de IA |
| [09. Documentación técnica del frontend web](09-frontend-web.md) | Aplicación React |
| [10. Documentación técnica de la app Android](10-app-android.md) | Aplicación nativa Kotlin y Jetpack Compose |
| [12. Despliegue y operación](12-despliegue-y-operacion.md) | Entornos, variables, tareas periódicas, respaldos |
| [13. Pruebas y aseguramiento de la calidad](13-pruebas-y-calidad.md) | Estrategia de pruebas y estado actual |
| [14. Decisiones técnicas, limitaciones y trabajo futuro](14-decisiones-y-limitaciones.md) | Decisiones técnicas, deuda conocida y trabajo futuro |
| [15. Glosario](15-glosario.md) | Términos del dominio y del sistema |

La portada del conjunto, con el orden de lectura sugerido, las cifras de referencia, las convenciones comunes y el mapa del repositorio, está en [README.md](README.md).

---

## 2. Contexto

### 2.1 El negocio

BovApp se construyó para una pequeña flota familiar de buses con base en Trujillo (Perú) que, según la información del negocio, opera entre Trujillo y Cajamarca (el código solo refleja esa ruta en ejemplos de descripciones de gastos). Según la documentación previa del proyecto ([ARCHITECTURE.md](../ARCHITECTURE.md)), la flota está formada por tres buses, a los que el sistema y sus usuarios se refieren por su alias: `k1r`, `p2r` y `g5s`. La moneda de trabajo es el sol peruano (S/).

La economía de cada bus se resume en pocos conceptos, que son los mismos que modela el sistema:

- **Días trabajados.** Cada día que un bus trabaja genera una **tarifa diaria** (el monto que se cobra por ese día de servicio). Un día puede quedar marcado como trabajado, como no trabajado o sin registro.
- **Ingresos extra.** Viajes adicionales o fletes que se cobran aparte de la tarifa del día.
- **Gastos.** Combustible, peajes, llantas, repuestos, mantenimiento, SOAT y seguros, sueldos y adelantos de sueldo al chofer, entre otros. Algunos gastos corresponden a un solo bus, otros se reparten entre varios (por ejemplo, una compra de llantas para toda la flota) y otros son del negocio sin bus asociado.
- **Documentos con vencimiento.** Cada bus requiere documentación vigente, como el SOAT (seguro obligatorio) y la revisión técnica; su vencimiento debe vigilarse para evitar multas.
- **Comprobantes.** Facturas y boletas de compras y ventas, físicas o electrónicas (XML en formato SUNAT).

### 2.2 Situación previa: el proceso manual en Excel

Antes de BovApp, el propietario llevaba las cuentas en un libro de Excel por bus y por año, con una hoja por mes (de "Enero" a "Diciembre"). Cada hoja contenía una cuadrícula de calendario donde los días se pintaban de verde (trabajó) o rojo (no trabajó), una tabla de facturas o gastos, una tabla de ingresos extra y fórmulas y macros que contaban las celdas por color para calcular la ganancia del mes. El libro registraba los montos de las facturas, pero no los comprobantes en sí ni los documentos del negocio, que se manejaban fuera de él.

Ese libro sigue siendo el formato de referencia del negocio: el sistema conserva la plantilla original con macros ([reporte_template.xlsm](../Backend/templates/reporte_template.xlsm)) y la rellena automáticamente para exportar el informe anual (sección 5.9).

### 2.3 Planteamiento del problema

El proceso manual presentaba los siguientes problemas:

1. **Registro tardío y propenso a errores.** Los datos del día se anotaban a posteriori en la hoja de cálculo y dependían de la memoria del propietario. Un cambio de tarifa obligaba a corregir celdas y fórmulas a mano.
2. **Consultas lentas.** Preguntas frecuentes como "cuánto ganó el `p2r` este mes" o "qué bus rinde más" exigían abrir varios archivos y sumar.
3. **Gastos compartidos difíciles de repartir.** Un gasto que cubre varios buses debía dividirse a mano en cada hoja.
4. **Vencimientos sin control.** No existía un aviso previo al vencimiento del SOAT o de la revisión técnica.
5. **Comprobantes dispersos.** Las facturas no estaban vinculadas al gasto o ingreso que respaldaban, y transcribir sus datos era tedioso.
6. **Barrera de uso.** El usuario principal es una persona mayor, no técnica, que prefiere hablar antes que escribir en una hoja de cálculo o en formularios.

BovApp aborda estos problemas con un backend único que centraliza los datos, una aplicación web para la gestión completa, una aplicación Android pensada para usarse en movimiento y un asistente conversacional, **Sia**, que permite registrar y consultar información en lenguaje natural, por texto o por voz.

---

## 3. Usuarios y restricciones

### 3.1 Perfiles de usuario

| Perfil | Descripción | Cómo interactúa con el sistema |
|---|---|---|
| Propietario de la flota | Usuario principal. Persona mayor, no técnica, hablante de español peruano. Registra la operación diaria y consulta resultados. | Principalmente la app Android (voz con Sia, calendario, escáner) y, para tareas de mayor detalle, la web. |
| Administrador (superadmin) | Cuenta con permisos para crear otras cuentas. La primera se crea al arrancar el backend a partir de variables de entorno (`BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD`), solo si todavía no existe ningún superadmin ([main.py](../Backend/src/bovapp/main.py)). | Alta de cuentas mediante `POST /api/auth/register`, que exige rol de superadmin ([auth.py](../Backend/src/bovapp/api/auth.py)). No se encontró una pantalla de alta de usuarios en la web ni en Android. |
| Visitante externo | Persona sin cuenta (por ejemplo, un socio o un cliente) que recibe un enlace a una presentación. | Solo lectura, a través del visor público de presentaciones (sección 5.11). |

No existe registro público de cuentas: la app Android lo indica en la pantalla de inicio de sesión ("Solo cuentas creadas por el administrador"). Cada cuenta tiene sus datos aislados: las tablas principales del negocio llevan el identificador del usuario (las tablas de detalle, como los repartos de gastos o los mensajes de una conversación, dependen de una tabla principal que sí lo lleva) y los endpoints filtran por el usuario autenticado (ver [Modelo de datos](05-modelo-de-datos.md)).

### 3.2 Restricciones que condicionan el diseño

| Restricción | Consecuencia en el diseño |
|---|---|
| Usuario mayor y no técnico | Textos en español peruano con "tú", frases cortas y palabras de estado fijas ("Trabajó", "No trabajó", "Sin registro"). Áreas táctiles de al menos 48 × 48 px, montos grandes en tipografía monoespaciada, un solo color de acción (azul petróleo `#14525E`) y el verde y el rojo reservados para trabajó y no trabajó. Estas reglas provienen del design system de [Frontend/template/](../Frontend/template/README.md). |
| Prefiere hablar a escribir (enfoque *voice-first*) | En Android, la pantalla de Sia es el destino de arranque de la app y el micrófono ocupa el centro de la barra inferior (pestaña "Hablar"). El micrófono admite tocar para empezar y terminar, o mantener presionado y soltar. |
| Los errores de reconocimiento o de interpretación son costosos | En voz, los gastos, ingresos extra, días trabajados y cambios de tarifa no se guardan sin confirmación: Sia muestra una vista previa editable y solo se persiste cuando el usuario toca "Listo" (las excepciones actuales se indican en la sección 8.4). En desarrollo se añade una verificación de que los montos dichos se hayan registrado (sección 5.10). |
| Poca o ninguna señal en ruta | La app Android abre sin señal con el último usuario validado, conserva una copia local de la biblioteca de documentos, guarda los escaneos primero en el teléfono y los sube cuando vuelve la conexión, y traduce los errores de red a mensajes comprensibles (por ejemplo, "Sin conexión. Revisa tu señal e inténtalo de nuevo."). |
| Latencia percibida en voz | El modo de voz usa un modelo de respuesta rápida con un subconjunto reducido de herramientas y confirma las acciones sin volver a pasar por el modelo de lenguaje (sección 5.10). |
| Costo de los servicios de IA | La voz sintetizada viene desactivada por defecto en web y Android; el chat web usa un proveedor de menor costo para el agente; los análisis del dashboard se guardan en caché. |
| Continuidad con el Excel | El informe anual se genera sobre la misma plantilla `.xlsm` que el propietario ya usaba, con sus macros. |

---

## 4. Objetivos

### 4.1 Objetivo general

Desarrollar un sistema de información para la gestión operativa y financiera de una pequeña flota de buses, que reemplace el registro manual en Excel y que pueda operarse por voz mediante un asistente con inteligencia artificial, adaptado a un usuario mayor y no técnico y a condiciones de conectividad limitada.

### 4.2 Objetivos específicos

1. Registrar por bus y por día el estado de trabajo y la tarifa aplicada, conservando el valor histórico aunque la tarifa cambie después.
2. Registrar gastos e ingresos extra, incluidos los gastos compartidos entre varios buses y los gastos generales del negocio, y calcular ingresos, gastos y ganancia por bus y para toda la flota.
3. Calcular la liquidación semanal del sueldo del chofer a partir de los días trabajados, los viajes y los adelantos.
4. Digitalizar comprobantes mediante reconocimiento automático (OCR con IA) y vincularlos a los gastos o ingresos que respaldan.
5. Mantener una biblioteca de documentos del negocio con fechas de vencimiento y generar avisos antes de que venzan.
6. Ofrecer un tablero de indicadores con tendencias, proyecciones y análisis generados por IA.
7. Exportar el informe anual por bus en el formato Excel que el negocio ya utilizaba.
8. Proveer un asistente conversacional (Sia) capaz de consultar y registrar información en lenguaje natural, por texto en la web y por voz en Android, con confirmación explícita antes de guardar.
9. Generar presentaciones y documentos formales a pedido, y permitir compartir presentaciones con personas sin cuenta mediante enlaces de solo lectura revocables.
10. Proveer una aplicación móvil que funcione en campo, con escáner de documentos y tolerancia a la falta de señal.

---

## 5. Alcance funcional por módulo

La siguiente matriz resume dónde está disponible cada módulo. "Completo" indica que la función está disponible con todas sus opciones en ese cliente; "Parcial" indica un subconjunto, detallado en la sección correspondiente.

| Módulo | Web | Android | Sia |
|---|---|---|---|
| 5.1 Flota (buses) | Completo | Parcial: alta y edición, sin baja | Consulta la flota |
| 5.2 Calendario y tarifas | Completo | Completo | Marca días, cambia tarifas, escribe notas |
| 5.3 Gastos e ingresos | Completo | Completo | Registra, consulta y borra |
| 5.4 Sueldo del chofer | En el detalle del día | En el detalle del día | No se encontró una herramienta específica |
| 5.5 Facturas con OCR | Completo | Parcial: al registrar una factura no ofrece el alcance "varios buses" | Procesa y registra facturas adjuntas |
| 5.6 Biblioteca de documentos | Completo | Parcial: sin crear ni borrar carpetas; con copia sin señal | Lista, lee y actualiza vencimientos |
| 5.7 Avisos de vencimiento | Completo | Completo | Consulta documentos por vencer |
| 5.8 Dashboard e insights | Completo, con análisis por IA | Parcial: sin gráficos de tendencia ni análisis por IA | Consulta indicadores y proyecciones |
| 5.9 Reportes Excel | Completo | Completo | No aplica |
| 5.10 Sia | Chat de texto con dictado | Voz con confirmación | No aplica |
| 5.11 Presentaciones compartibles | Completo | No disponible | Genera las presentaciones |
| 5.12 Escáner de documentos | No disponible | Completo | No aplica |
| 5.13 Perfil de la empresa | Completo | No disponible | Lee el perfil |
| 5.14 Preliminares de factura | Solo a través de Sia (tarjeta de descarga del PDF) | Solo a través del chat completo de Sia | Genera la preliminar con el monto del calendario |

### 5.1 Flota (buses)

Cada bus se registra con placa y alias obligatorios y, de forma opcional, modelo, color identificatorio, sueldo diario del chofer y monto por viaje. Si no se elige un color, el backend asigna uno de una paleta de ocho según la cantidad de buses ya registrados ([buses.py](../Backend/src/bovapp/api/buses.py)). El alias es el nombre con el que el usuario se refiere al bus al hablar con Sia. La web permite crear, editar y eliminar buses; Android permite crear y editar, pero su interfaz no ofrece la eliminación.

### 5.2 Calendario y tarifas

Es el núcleo del reemplazo del Excel. Para cada bus y mes se muestra una cuadrícula de lunes a domingo donde cada día aparece como trabajado, no trabajado o sin registro, con indicadores de gastos, ingresos extra, combustible y sueldo. Al pie se calculan los totales del mes: días por estado, ingresos por tarifa, ingresos extra, gastos, ganancia y la pérdida potencial por días no trabajados ([calendar.py](../Backend/src/bovapp/api/calendar.py)).

Las tarifas se manejan en tres niveles:

- **Tarifa por rango.** Se aplica desde una fecha hasta otra, o de forma indefinida. El algoritmo recorta, parte o elimina las tarifas que se solapan y, por defecto, respeta los días cuya tarifa se editó individualmente ([tarifas.py](../Backend/src/bovapp/api/tarifas.py)).
- **Tarifa de un día.** Se edita desde el detalle del día y no afecta al resto del mes.
- **Tarifa del mes.** Valor oficial por bus, año y mes, que usan el informe Excel y Sia; se actualiza sola cuando un cambio de tarifa por rango cubre meses completos ([monthly_rates.py](../Backend/src/bovapp/api/monthly_rates.py)).

Cada registro diario queda vinculado a la tarifa aplicada ese día (campo `tarifa_aplicada_id`), de modo que un cambio posterior de tarifa no altera los días ya registrados, salvo que se aplique explícitamente sobre un rango que los incluya. El calendario incluye además notas por día y por mes, y el detalle del día concentra el estado, la tarifa, los gastos, los ingresos extra, el sueldo del chofer y la nota.

### 5.3 Gastos e ingresos extra

Los gastos se clasifican en nueve categorías (`llantas`, `combustible`, `sueldo`, `adelanto_sueldo`, `mantenimiento`, `repuestos`, `soat_seguro`, `peaje`, `otro`) y en cuatro alcances ([expense.py](../Backend/src/bovapp/models/expense.py)):

| Alcance | Significado | Cómo se contabiliza |
|---|---|---|
| `un_bus` | Gasto de un solo bus | El monto completo en ese bus |
| `varios_buses` | Gasto repartido entre buses elegidos | Cada bus suma su parte |
| `todos_los_buses` | Gasto repartido entre toda la flota | Cada bus suma su parte |
| `extracurricular` | Gasto general del negocio, sin bus | Solo en el total del negocio |

En los gastos compartidos la suma de las partes debe coincidir con el monto total; el reparto equitativo se calcula al céntimo. Los ingresos extra siempre pertenecen a un bus. Las reglas de cálculo son: ingresos del bus igual a la suma de tarifas de los días trabajados más los ingresos extra; gastos del bus igual a sus gastos propios más su parte en los compartidos; ganancia igual a ingresos menos gastos. El total del negocio agrega además los gastos generales. El detalle se encuentra en el [Modelo de datos](05-modelo-de-datos.md).

La web y Android ofrecen un listado de todos los gastos con filtros (texto, período, buses, categorías, montos y existencia de comprobante) y permiten adjuntar la factura a un gasto registrado sin ella.

### 5.4 Sueldo del chofer

El sistema calcula la liquidación semanal del chofer de cada bus, de lunes a sábado ([payroll.py](../Backend/src/bovapp/services/payroll.py)):

```
a pagar = días trabajados × sueldo diario + viajes internos × monto por viaje − adelantos
```

Los viajes internos son la cantidad de ingresos extra del bus en la semana y los adelantos son los gastos del bus con categoría `adelanto_sueldo`. Si el bus no tiene configurados sus montos se usan S/ 90 por día y S/ 15 por viaje; un valor de 0 configurado se respeta. El cálculo se hace al vuelo y no se almacena, y se muestra en el detalle del día en ambos clientes.

### 5.5 Facturas con OCR

El usuario sube una foto, un PDF o el XML de un comprobante y el sistema extrae emisor, RUC, serie, número, fecha, monto, moneda y descripción ([invoices.py](../Backend/src/bovapp/services/invoices.py)):

- **XML SUNAT (UBL 2.1):** se interpreta con un analizador propio, sin IA.
- **PDF:** si tiene texto se procesa con un modelo de lenguaje; si es escaneado, se rasteriza y se envía a un modelo de visión.
- **Imagen:** se procesa con un modelo de visión (por defecto `gpt-4o`, configurable).

Antes del OCR se detectan duplicados exactos por huella SHA-256 y, después, posibles duplicados por RUC, serie y número. Cuando la extracción no determina si el comprobante es de compra o de venta, se compara con el RUC del perfil de la empresa: si coincide con el emisor, la factura se clasifica como ingreso; si coincide con el receptor, como gasto. La factura puede registrarse como gasto (con cualquier alcance) o como ingreso, vincularse a un movimiento ya existente o solo archivarse. Las facturas subidas y no guardadas quedan como borrador y se eliminan automáticamente pasadas 6 horas (valor por defecto de `invoice_draft_ttl_hours`). El tamaño máximo por archivo es de 15 MB.

En desarrollo: un archivo puede moverse entre Facturas y Documentos sin volver a subirlo, conservando sus bytes y los metadatos necesarios para restaurarlo si regresa ([reclassify.py](../Backend/src/bovapp/services/reclassify.py)).

### 5.6 Biblioteca de documentos

Repositorio de documentos del negocio organizado en carpetas anidadas ([library.py](../Backend/src/bovapp/api/library.py)). Cada documento tiene nombre, descripción, fecha de vencimiento opcional y un alcance (general, un bus, varios buses o toda la flota). Acepta PDF, imágenes y archivos de Office, entre otros; los archivos de Word, Excel y PowerPoint se convierten a PDF con LibreOffice para su vista previa. Si se sube un documento con un nombre ya existente en la carpeta, el usuario elige entre reemplazarlo o conservar ambos.

Cuando un documento se sube sin fecha de vencimiento, el backend intenta extraerla con un modelo de lenguaje (con OCR por visión para los PDF escaneados) y solo la guarda si la confianza es alta o media ([document_expiry_extractor.py](../Backend/src/bovapp/services/document_expiry_extractor.py)). En Android, la biblioteca conserva una copia local para consultarla sin señal; la creación, el renombrado y la eliminación de carpetas se realizan desde la web.

### 5.7 Avisos de vencimiento

Un proceso periódico, que se ejecuta al arrancar el backend y luego cada 6 horas, reconcilia los avisos de cada usuario ([notifications_scheduler.py](../Backend/src/bovapp/services/notifications_scheduler.py)):

| Situación del documento | Aviso | Severidad |
|---|---|---|
| Vence dentro de los próximos 45 días | Por vencer ("vence en N días") | Advertencia |
| Ya venció | Vencido ("venció hace N días") | Error |
| Sin fecha o con más de 45 días de margen | Ninguno | No aplica |

En cada ciclo el proceso también intenta completar la fecha de vencimiento de hasta 10 documentos por usuario. El usuario puede descartar un aviso; en la versión en desarrollo (sección 8.3), un aviso descartado no vuelve a aparecer salvo que el documento se edite o pase de "por vencer" a "vencido". La web tiene una página de notificaciones y Android muestra un contador en la pestaña "Más" y un banner en la pantalla de inicio.

### 5.8 Dashboard e insights

El tablero muestra, para un período y un conjunto de buses, los indicadores de ganancia bruta, gastos, ganancia líquida y días trabajados, con su variación frente al período anterior, además de un ranking de buses, gastos por categoría con detalle, tendencia de 12 meses, proyección basada en el promedio de los últimos meses completos, reserva sugerida de caja chica y comparación con el año anterior ([dashboard.py](../Backend/src/bovapp/api/dashboard.py)).

La web añade tres análisis redactados por IA (análisis del mes, recomendaciones del período y predicción), que se guardan en caché en la base de datos y pueden regenerarse a pedido ([dashboard_insights.py](../Backend/src/bovapp/services/dashboard_insights.py)). La pantalla "Resumen" de Android ofrece los indicadores, el rendimiento por bus, los gastos por categoría con detalle y la caja chica, sin los gráficos de tendencia, proyección ni comparación anual, ni los análisis por IA.

### 5.9 Reportes Excel

El informe anual de un bus se descarga como archivo `.xlsm` generado sobre la plantilla original del negocio, con sus macros ([excel_report.py](../Backend/src/bovapp/services/excel_report.py)). Cada hoja mensual recibe los días pintados según su estado, los gastos (propios y la parte de los compartidos), los ingresos extra, la nota del mes y la tarifa del mes. Cuando un día tuvo una tarifa distinta a la del mes, se agrega una fila de ajuste para que las fórmulas originales de la plantilla sigan dando el resultado correcto. Si se eligen varios buses, se descarga un archivo ZIP con un informe por bus. Ambos clientes permiten la descarga; Android además permite abrir o compartir el archivo.

### 5.10 Sia: asistente por chat y por voz

Sia es un agente conversacional con llamada a funciones: interpreta el pedido del usuario y ejecuta herramientas sobre la base de datos. El backend define 25 herramientas ([tool_schemas.py](../Backend/src/bovapp/services/tool_schemas.py)), agrupadas así:

| Grupo | Herramientas |
|---|---|
| Consulta | `list_buses`, `query_calendar`, `query_dashboard`, `query_projection` |
| Registro | `register_expense`, `register_extra_income`, `mark_day`, `change_tarifa`, `set_day_note`, `set_month_note` |
| Borrado | `delete_expense`, `delete_extra_income` |
| Documentos generados | `ask_report_format`, `generate_slide_preview`, `generate_business_document`, `get_business_profile` |
| Preliminares de factura | `generar_preliminar_factura` |
| Archivos y facturas | `analyze_uploaded_pdf`, `process_invoice`, `register_invoice_expense`, `register_invoice_income` |
| Biblioteca | `list_documents`, `read_document`, `update_document_expiry`, `find_expiring_documents` |

Sia funciona de dos maneras, con el mismo backend y el mismo historial de conversaciones guardado en la base de datos:

- **Chat web.** Página "Asistente" y botón flotante disponible en las demás pantallas. Un pipeline de tres etapas ([pipeline.py](../Backend/src/bovapp/services/pipeline.py)) clasifica la intención y emite un acuse inmediato, ejecuta el agente con todas las herramientas y redacta la respuesta final. Con los valores por defecto de [config.py](../Backend/src/bovapp/config.py), la clasificación y la redacción usan OpenAI (`gpt-5.4-mini`) y el agente usa DeepSeek (`deepseek-v4-pro`); los valores efectivos dependen de las variables de entorno del despliegue. La web permite dictar por voz al campo de texto, adjuntar archivos y facturas, y escuchar la respuesta (opcional). Las acciones de escritura se ejecutan directamente y se muestran como tarjetas en la conversación.
- **Voz en Android.** El modo rápido omite la clasificación y la redacción, usa OpenAI `gpt-5-mini` con nivel de razonamiento `minimal` y expone solo 13 herramientas ([agent.py](../Backend/src/bovapp/services/agent.py)). Las cuatro herramientas de registro principales (`register_expense`, `register_extra_income`, `mark_day`, `change_tarifa`) se ejecutan en modo simulación y devuelven una vista previa. El usuario puede corregir la transcripción, editar campos, quitar o agregar ítems, y al tocar "Listo" la app confirma cada acción con `POST /api/voice/confirm`, que la ejecuta sin volver a pasar por el modelo ([voice.py](../Backend/src/bovapp/api/voice.py)).

```mermaid
flowchart TD
    H["El usuario habla"] --> T["Transcripción con ElevenLabs Scribe"]
    T --> M["Sia interpreta en modo rápido"]
    M --> P["Vista previa sin guardar"]
    P --> D{"Revisión del usuario"}
    D -->|"Editar campos"| P
    D -->|"Repetir"| H
    D -->|"Listo"| C["Confirmación en el servidor"]
    C --> G["Registro guardado en la base de datos"]
```

La transcripción de voz usa ElevenLabs Scribe (en tiempo real por WebSocket, con una transcripción por lotes como respaldo en Android) y la voz de Sia usa ElevenLabs (por defecto, el modelo `eleven_turbo_v2_5`). En desarrollo, el modo de voz detecta los montos de dinero mencionados por el usuario, los compara con los que quedaron en la vista previa y, si falta alguno, hace una única ronda de recuperación; si aun así falta, lo avisa en lugar de omitirlo ([quick_completeness.py](../Backend/src/bovapp/services/quick_completeness.py)). Además, desde la pantalla de Sia en Android se pueden subir facturas con su propio flujo de vista previa y registro (a través de la API de facturas) y retomar conversaciones anteriores. La app también permite adjuntar archivos al mensaje, pero el subconjunto de herramientas del modo de voz no incluye `analyze_uploaded_pdf` ni `process_invoice`, por lo que no se encontró en el código una vía por la que Sia lea el contenido de esos adjuntos en voz. El funcionamiento completo se describe en [Asistente Sia](08-asistente-sia.md).

### 5.11 Presentaciones y documentos generados

A pedido del usuario en el chat web, Sia genera:

- **Presentaciones.** Diapositivas de 1280 × 720 construidas con plantillas HTML (Jinja2) sobre los datos reales de la flota y renderizadas con Chromium (Playwright); se previsualizan en el chat y se descargan en PDF o PPTX ([documents.py](../Backend/src/bovapp/services/documents.py)).
- **Documentos formales.** Contratos, cotizaciones, cartas o recibos redactados por el modelo y entregados en DOCX, PDF o ambos (por defecto, ambos) sobre la hoja membretada de la empresa, o con un encabezado de texto con sus datos si no hay hoja membretada cargada ([business_docs.py](../Backend/src/bovapp/services/business_docs.py)).

Una presentación puede compartirse mediante un enlace público de solo lectura ([share.py](../Backend/src/bovapp/api/share.py)). El enlace lleva un token aleatorio de 256 bits, es permanente hasta que el dueño lo revoca y lo sirve un visor HTML del propio backend, fuera de la aplicación web, con cada diapositiva aislada en un iframe sin acceso a la sesión. El visitante no necesita cuenta. El subconjunto de herramientas del modo de voz no incluye las de generación, por lo que esta función se usa desde la web.

### 5.12 Escáner de documentos (Android)

La app Android integra el escáner de documentos de Google ML Kit: recorta automáticamente, admite varias páginas e importar desde la galería, y produce un PDF. El escaneo se guarda primero en el teléfono, en el gestor local "Mis escaneos", y el usuario indica si es una factura o un documento (con fecha de vencimiento opcional). La subida se encola y se reintenta cuando vuelve la señal; para no duplicar archivos, la app busca el archivo en el servidor por su huella SHA-256 ([ScanUploader.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/scan/ScanUploader.kt)) mediante `GET /api/library/locate`, endpoint que forma parte de los cambios en desarrollo (sección 8.3). Desde el detalle de un escaneo se pueden agregar o quitar páginas y reemplazar la copia subida.

### 5.13 Perfil de la empresa

Disponible en la web ("Mi empresa"): razón social, RUC, régimen tributario, dirección, representante legal, cuenta bancaria, logo y hoja membretada (PDF o DOCX). Los datos y la hoja membretada alimentan los documentos formales, el logo se inserta en las presentaciones y el RUC permite clasificar como gasto o ingreso las facturas cuyo tipo no se pudo determinar en la extracción (sección 5.5).

### 5.14 Preliminares de factura

Antes de emitir cada factura en el portal SUNAT SOL, el negocio envía a su cliente una preliminar (pre-factura) para que la apruebe. Sia la genera a pedido ("hazme la preliminar de la semana 29 y 30"): toma el monto del calendario (los días trabajados por la tarifa en los viajes principales, o los ingresos extra en los viajes internos), arma la descripción con las semanas, el rango de días trabajados y las placas, y el código calcula el IGV, la detracción, el neto, el vencimiento y el monto en letras. El PDF reproduce por defecto la pantalla de preliminar del portal SUNAT SOL, que es lo que el cliente ya recibe, y no tiene validez tributaria. Los clientes de facturación y el historial con su correlativo se guardan en la base de datos. La función se agregó el 7 de octubre de 2026 (sección 8.3) y es provisional, hasta que las facturas se emitan desde siresu. El detalle está en [Preliminares de factura](16-preliminares-de-factura.md).

### 5.15 Fuera del alcance actual

Según lo verificado en el código, el sistema no incluye: emisión de comprobantes electrónicos (solo los lee y genera preliminares sin validez tributaria), geolocalización o seguimiento de los buses, pagos en línea, registro público de usuarios ni una aplicación para iOS.

---

## 6. Componentes del sistema

BovApp está formado por tres componentes de software que comparten un único backend:

```mermaid
flowchart LR
    P["Propietario de la flota"] --> A["App Android"]
    P --> W["Aplicación web"]
    V["Visitante con enlace"] --> S["Visor público de presentaciones"]
    A -->|"HTTPS y WebSocket con JWT"| B["Backend FastAPI"]
    W -->|"HTTPS con cookies y WebSocket"| B
    S --> B
    B --> DB[("PostgreSQL")]
    B --> F["Archivos: disco local o Cloudflare R2"]
    B --> IA["Servicios de IA: OpenAI, DeepSeek, ElevenLabs"]
```

| Componente | Tecnología principal | Ubicación | Rol |
|---|---|---|---|
| Backend | Python 3.12 o superior, FastAPI, SQLAlchemy asíncrono, PostgreSQL | [Backend/](../Backend/src/bovapp/main.py) | Única fuente de verdad. Expone la API REST y los WebSocket de chat y de transcripción, ejecuta el agente Sia, el OCR, la generación de reportes, presentaciones y documentos, y las tareas periódicas. Registra 27 routers bajo `/api` más `GET /health`. |
| Aplicación web | React 18, TypeScript, Vite, Tailwind CSS, TanStack Query | [Frontend/](../Frontend/src/App.tsx) | Cliente de gestión completa, con diez páginas: calendario, resumen, gastos, facturas, documentos, notificaciones, buses, asistente, perfil de la empresa e inicio de sesión. |
| App Android | Kotlin, Jetpack Compose, Hilt, Retrofit y OkHttp, ML Kit | [Bovapp/](../Bovapp/app/src/main/java/com/bova/Bovapp/MainActivity.kt) | Cliente de campo *voice-first*: arranca en Sia y ofrece las pestañas Inicio, Calendario, Hablar, Resumen y Más. `applicationId` `com.bova.Bovapp`, `minSdk` 26, `targetSdk` 36. |

La carpeta `Bovapp/` de la app Android no está versionada en este repositorio (el archivo `.gitignore` la excluye con la regla `/Bovapp/`); los enlaces a ella funcionan solo en una copia local que la incluya. Las versiones y dependencias se detallan en [Stack tecnológico](02-stack-tecnologico.md) y la comunicación entre componentes en [Arquitectura del sistema](03-arquitectura.md).

### 6.1 Reparto de funciones entre la web y Android

Ambos clientes consumen la misma API, pero cada uno se orienta a un uso distinto:

- **La web** es el puesto de gestión: tareas con más densidad de información, configuración y producción de entregables. Allí se encuentran las funciones exclusivas de administración de carpetas, eliminación de buses, perfil de la empresa, análisis del dashboard por IA, generación y compartición de presentaciones y documentos y registro de una factura como gasto repartido entre buses elegidos (alcance `varios_buses`).
- **Android** es la herramienta de campo: registrar y consultar rápido por voz, revisar el día de cada bus, escanear comprobantes y documentos, y trabajar con poca señal. Son exclusivas de Android la pantalla de inicio con el estado de hoy por bus y la actividad reciente (`GET /api/home/snapshot`), el asistente por voz con confirmación, el escáner con el gestor "Mis escaneos" y la copia local de la biblioteca.

Las funciones de operación diaria (calendario, tarifas, detalle del día, gastos e ingresos, sueldo del chofer, facturas, documentos, avisos, resumen e informe Excel) están disponibles en los dos clientes.

---

## 7. Principios de diseño del producto

Los siguientes principios, derivados de las restricciones de la sección 3, atraviesan todo el sistema:

1. **La voz es la entrada principal; la pantalla, el respaldo.** Todo lo que se registra por voz también puede revisarse y corregirse en el calendario.
2. **Los registros por voz se confirman antes de guardarse.** La vista previa y el botón "Listo" protegen los gastos, ingresos extra, días y tarifas de errores de transcripción o de interpretación; las excepciones actuales (borrados y notas) se describen en la sección 8.4.
3. **El pasado no cambia por accidente.** La tarifa aplicada se guarda en cada día y la tarifa del mes es una decisión explícita.
4. **Un solo backend, varios clientes.** Las reglas de negocio y los cálculos residen en el servidor, y los clientes presentan los resultados.
5. **Continuidad con lo conocido.** El informe anual mantiene el formato Excel del negocio y los estados del día conservan los colores que el propietario ya usaba.
6. **Tolerancia a la falta de señal en el móvil.** Se guarda primero en el teléfono, se reintenta después y se evitan duplicados mediante la huella de los archivos.
7. **Lenguaje claro.** Español peruano neutro con "tú", sin tecnicismos en la interfaz y con mensajes de error que indican el siguiente paso.

---

## 8. Estado actual del proyecto

### 8.1 Situación general

Los indicios del repositorio muestran que el sistema está desplegado y en uso real: los comentarios del código registran mediciones de latencia hechas en producción y correcciones motivadas por casos reales de uso (por ejemplo, el caso del 27 de septiembre de 2026 descrito en [quick_completeness.py](../Backend/src/bovapp/services/quick_completeness.py)). De acuerdo con la configuración presente en el repositorio:

- La aplicación web se publica en Vercel, que redirige `/api` hacia `https://api.example.com` ([vercel.json](../Frontend/vercel.json)).
- El backend se construye como imagen Docker y arranca aplicando las migraciones pendientes y levantando Uvicorn con dos procesos; los comentarios del `Dockerfile` y del `.env.example` lo orientan a Railway.
- Los archivos se guardan en disco local o en Cloudflare R2 según la variable `STORAGE_BACKEND`; la plantilla de variables recomienda R2 para producción. Los valores efectivos del despliegue no forman parte del repositorio.
- La app Android apunta a `https://api.example.com/` y su versión declarada es `1.0`.

El detalle operativo se describe en [Despliegue y operación](12-despliegue-y-operacion.md).

### 8.2 Evolución

El desarrollo fue iterativo y por fases, que los comentarios del código numeran (por ejemplo, "Fase 6" para facturas o "Fase 16" para el almacenamiento de objetos). El historial de git registra 93 commits entre el 16 de mayo y el 13 de septiembre de 2026. Los hitos principales son:

| Fecha | Hito |
|---|---|
| 16 y 17 de mayo de 2026 | Backend base, calendario por bus, dashboard e informe Excel sobre la plantilla del negocio |
| 18 al 21 de mayo de 2026 | Asistente Sia (pipeline de chat), voz sintetizada y transcripción, autenticación, presentaciones y documentos de negocio |
| 28 al 30 de mayo de 2026 | Facturas con OCR, gastos compartidos, biblioteca de documentos y avisos de vencimiento |
| 4 y 5 de junio de 2026 | Rediseño completo de la interfaz web y preparación para producción con almacenamiento en R2 |
| 6 al 9 de junio de 2026 | Endpoints para la app Android y asistente rápido por voz con confirmación |
| 4 y 12 de julio de 2026 | Color por bus y tarifa del mes explícita |
| 2 de agosto de 2026 | Liquidación semanal del sueldo del chofer |
| 1 de septiembre de 2026 | Reducción de latencia del asistente por voz |
| 12 y 13 de septiembre de 2026 | Enlaces públicos para compartir presentaciones y ajustes finales de lenguaje |

La app Android no tiene historial en este repositorio, por lo que su cronología no puede reconstruirse con la misma precisión. El registro de decisiones asociado a estos hitos se encuentra en [Decisiones y limitaciones](14-decisiones-y-limitaciones.md).

### 8.3 Funciones en desarrollo

Al cierre de este documento, el área de trabajo contiene cambios aún no confirmados en git: dos módulos nuevos del backend, una carpeta nueva de pruebas y 46 archivos modificados. Las funciones principales son:

- Verificación de completitud de montos en el modo de voz, con una ronda de recuperación ([quick_completeness.py](../Backend/src/bovapp/services/quick_completeness.py)).
- Movimiento de archivos entre Facturas y Documentos, en el backend, la web y Android ([reclassify.py](../Backend/src/bovapp/services/reclassify.py)), junto con la búsqueda de un archivo por su huella SHA-256 (`GET /api/library/locate`), que usa la app Android.
- Extensión del uso de la fecha de Lima (`today_lima`) a los cálculos de "hoy" del backend que todavía usaban la fecha del servidor (dashboard, tarifas, reportes, avisos y herramientas de Sia, entre otros).
- Avisos descartados que no reaparecen salvo que el documento cambie.
- Normalización de categorías de gasto dichas de forma libre (por ejemplo, "gasolina" o "petróleo" se registran como combustible) y extensión del rechazo de montos no positivos a los ingresos extra, las tarifas y las partes de un gasto repartido en las herramientas de Sia (el rechazo de gastos de S/ 0 ya forma parte del último commit).
- Primeras pruebas automatizadas con pytest en `Backend/tests/` (tres archivos).
- Generador de preliminares de factura, agregado el 7 de octubre de 2026 y todavía sin confirmar en git: tres tablas nuevas con su migración (aún no aplicada en ningún entorno), el router `/api/preliminares`, la herramienta de Sia `generar_preliminar_factura` y sus pruebas ([Preliminares de factura](16-preliminares-de-factura.md)).

Estas funciones se documentan como parte del código actual, pero no pertenecen todavía a una versión confirmada.

### 8.4 Limitaciones conocidas

Las limitaciones más relevantes, desarrolladas en [Decisiones y limitaciones](14-decisiones-y-limitaciones.md) y en [Pruebas y calidad](13-pruebas-y-calidad.md), son:

- La cobertura de pruebas automatizadas es reducida y no existe integración continua en el repositorio.
- No se encontró monitoreo de errores en producción; el respaldo de la base de datos es manual ([backup_db.ps1](../scripts/backup_db.ps1)).
- En el modo de voz, `delete_expense`, `delete_extra_income`, `set_day_note` y `set_month_note` están disponibles pero no se ejecutan en modo simulación, de modo que no pasan por la confirmación con "Listo" ([tool_executor.py](../Backend/src/bovapp/services/tool_executor.py)). Es una decisión de producto pendiente.
- Las tareas periódicas se ejecutan dentro del proceso del servidor, sin cola externa ni coordinación entre procesos.
- La documentación anterior ([ARCHITECTURE.md](../ARCHITECTURE.md), de junio de 2026) quedó desactualizada y es reemplazada por este conjunto de documentos.
