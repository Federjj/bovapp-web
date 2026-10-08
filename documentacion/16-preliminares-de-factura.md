# Preliminares de factura

**Proyecto:** BovApp, sistema de gestión de flota de buses con asistente de voz
**Autor:** Fabricio Obando Gamboa
**Versión del documento:** 1.0, octubre de 2026

---

## 1. Propósito y alcance

Este documento describe el generador de **preliminares de factura** de BovApp: qué es una preliminar, las reglas de cálculo y de armado que aplica, cómo está construido (un núcleo puro reutilizable y una capa de integración con BovApp), los dos formatos del PDF, las tablas nuevas, los endpoints, la herramienta de Sia, el uso por línea de comandos y las pruebas.

El generador es **provisional**: las preliminares y las facturas se emitirán más adelante desde siresu. Por eso el cálculo y el dibujo del PDF viven en un paquete independiente, sin base de datos ni FastAPI, que se puede llevar a siresu sin cambios.

La descripción corresponde al código del área de trabajo al 7 de octubre de 2026. La función todavía no está confirmada en git ni desplegada.

| Tema relacionado | Documento |
|---|---|
| Estructura general del backend | [Documentación técnica del backend](06-backend.md) |
| Tablas de la función y tablas existentes (buses, tarifas, días trabajados, ingresos extra) | [Modelo de datos](05-modelo-de-datos.md) |
| Catálogo de endpoints | [Referencia de la API](07-referencia-api.md) |
| Agente, herramientas y documentos que genera Sia | [Asistente Sia](08-asistente-sia.md) |
| Cómo ejecutar las pruebas | [Pruebas y aseguramiento de la calidad](13-pruebas-y-calidad.md) |

## 2. Qué es una preliminar

El negocio factura a su cliente el servicio de transporte de trabajadores por semanas. Antes de emitir la factura electrónica en el portal SUNAT SOL, le envía una **preliminar** (pre-factura) para que la revise y la apruebe. Hasta ahora se armaba a mano en el propio portal: lo que el cliente recibe es la pantalla "PRELIMINAR DE FACTURA ELECTRÓNICA" que SUNAT SOL muestra antes de pulsar "Emitir", impresa desde Chrome en una hoja A4. El formato no es obligatorio, pero los clientes están acostumbrados a recibirlo así.

El generador dibuja el PDF en uno de dos formatos, que se eligen con el campo `formato`:

| Formato | Qué reproduce | Cuándo se usa |
|---|---|---|
| `preliminar_sunat` (por defecto) | La pantalla de la preliminar del portal SUNAT SOL, con su estilo y ajustada a la hoja A4 | Siempre, salvo que se pida otra cosa: es lo que el cliente ya recibe |
| `factura_sunat` | La representación impresa de la factura electrónica (SEE-SOL), en carta, marcada como preliminar | Cuando se pide la preliminar "como la factura" |

Ninguno de los dos puede pasar por una factura real:

| Elemento | Factura de SUNAT (representación impresa) | `preliminar_sunat` | `factura_sunat` |
|---|---|---|---|
| Título y recuadro del documento | "FACTURA ELECTRONICA", RUC y serie-número (E001-101) | Barra "PRELIMINAR DE FACTURA ELECTRÓNICA" y recuadro "FACTURA ELECTRONICA / RUC" sin número, igual que el portal | "PRELIMINAR DE FACTURA", RUC y "N° P-0001" |
| Correlativo interno (P-0001) | No aplica | No se imprime: va en los metadatos del PDF y en el nombre del archivo | Impreso en el recuadro |
| Marca de agua | No tiene | No tiene: el título ya dice PRELIMINAR, igual que en SUNAT | "PRELIMINAR" en diagonal, gris claro, detrás del contenido |
| Pie | "Esta es una representación impresa de la factura electrónica…" | No tiene | "Documento preliminar para revisión y aprobación del cliente. No es un comprobante de pago ni tiene validez tributaria. La factura electrónica se emitirá en el Sistema de SUNAT." |

## 3. Reglas de negocio

Todas las cuentas se hacen con `Decimal` y redondeo a dos decimales HALF_UP; nunca con `float`. Las reglas de cálculo se verificaron con dos facturas reales del negocio; las de armado (descripción, semanas, rango, placas y vencimiento), con unas 70 preliminares y facturas reales.

| Concepto | Regla |
|---|---|
| Valor de venta de un ítem | Cantidad x valor unitario (sin IGV). Lo habitual es un único ítem: 1.00 UNIDAD. |
| Sub Total Ventas y Valor Venta | Suma de los ítems. |
| Anticipos, Descuentos, ISC, ICBPER, Otros Cargos, Otros Tributos, Monto de redondeo, Operaciones gratuitas | 0.00, como en el original. |
| IGV | 18 % del valor de venta (configurable). |
| Importe Total | Valor de venta + IGV. |
| Detracción (SPOT) | 10 % del importe total, exacto a céntimos; bien o servicio 026 "Servicio de transporte de personas", medio de pago 003 "Transferencia de fondos", cuenta del emisor en el Banco de la Nación. Con el modo `auto` aplica solo si el importe total **supera** S/ 700.00; también se puede forzar (`si`) o quitar (`no`). El modo por defecto es el del cliente (sección 3.5). |
| Monto neto pendiente de pago | Importe total - detracción. |
| Crédito | Por defecto, una cuota por el neto que vence el **mismo día del mes siguiente** a la fecha de emisión; si ese día no existe, el último día de ese mes (05/10 a 05/11, 31/08 a 30/09, 31/01 a 28/02, o a 29/02 en un año bisiesto, 15/12 a 15/01). Con `dias_credito` igual a N, vence N días después de la emisión (hay clientes que pagan a 10 o a 7 días). Con `fecha_vencimiento`, vence en esa fecha, que debe ser posterior a la emisión y no se combina con `cuotas` ni con `dias_credito`. También se aceptan cuotas escritas a mano, con dos decimales como máximo, si suman exactamente el neto: con más decimales lo impreso no cuadraría al céntimo (350.465 + 350.455 suman el neto 700.92, pero se imprimirían 350.47 + 350.46 = 700.93). Toda cuota vence **después** de la fecha de emisión (al menos 1 día de crédito): si vence el mismo día, SUNAT no acepta la factura al crédito. Se admite el pago al contado (sin crédito ni cuotas). |
| Fecha de emisión | Por defecto, hoy en Lima (`today_lima`), igual que el portal. |
| Tope | El importe total no puede pasar de S/ 9,999,999,999.99; un monto así es casi siempre un error de tipeo y se rechaza con un mensaje claro. |
| Cuenta de detracciones | La del Banco de la Nación tiene 11 dígitos (se aceptan guiones, p. ej. 00-123-456789). Un número más largo, como el CCI de 20 dígitos, se rechaza. |
| Monto en letras | "DIECINUEVE MIL TRESCIENTOS VEINTIOCHO Y 40/100 SOLES": parte entera en palabras, céntimos como `NN/100` (también `00/100`). Siempre se calcula; solo el formato `factura_sunat` lo imprime ("SON: …"). |

Ejemplos reales reproducidos en las pruebas con datos ficticios equivalentes:

| Caso | Valor de venta | IGV | Total | Detracción | Neto | Cuota |
|---|---|---|---|---|---|---|
| Viajes principales, semanas 29 y 30 (3 buses x 12 días x S/ 455) | 16,380.00 | 2,948.40 | 19,328.40 | 1,932.84 | 17,395.56 | Mismo día del mes siguiente (emisión 12/09, vence 12/10) |
| Viajes internos, semana 30 | 660.00 | 118.80 | 778.80 | 77.88 | 700.92 | A 14 días |

### 3.1 Monto en letras

La conversión es propia ([letras.py](../Backend/src/bovapp/services/preliminares/letras.py)); no reutiliza [tts.py](../Backend/src/bovapp/services/tts.py), que tiene errores conocidos con 10, 101 a 199 y los millones. Aplica las reglas del español: UNO al final del número y UN delante de MIL o MILLÓN ("CIENTO UN MIL", "UN MILLÓN"), VEINTIUNO y VEINTIÚN, las tildes de DIECISÉIS, VEINTIDÓS, VEINTITRÉS y VEINTISÉIS, CIEN y CIENTO, MIL sin "UN", MILLONES y MIL MILLONES, hasta 999 999 999 999.

### 3.2 Descripción del servicio

Plantilla en mayúsculas, igual a la de las preliminares que el cliente ya recibe (con placas ficticias):

> POR LA PRESTACIÓN DEL SERVICIO DE TRANSPORTE DE TRABAJADORES EN LA SEMANA 29 Y 30 (DESDE EL 13/07/2026 HASTA EL 25/07/2026), EN LAS UNIDADES ABC-123/DEF-456/GHI-789 CORRESPONDIENTE AL SERVICIO PRINCIPAL POR S/16,380.00

- **Tipo.** Viajes principales: "CORRESPONDIENTE AL SERVICIO PRINCIPAL" (la versión anterior decía "SERVICIO DE VIAJES PRINCIPALES", que no coincidía con ninguna preliminar real). Viajes internos: "CORRESPONDIENTE AL SERVICIO DE VIAJES INTERNOS".
- **Forma.** "S/" pegado al monto ("POR S/3,520.00"), coma después del paréntesis del rango, placas unidas con "/" y "EN LA UNIDAD" cuando hay una sola placa ("EN LAS UNIDADES" con varias). El monto es el valor de venta final sin IGV: el del calendario o el indicado a mano (sección 3.4).
- **Texto de semanas.** Una semana: "EN LA SEMANA 30"; dos: "EN LA SEMANA 29 Y 30"; tres o más: "EN LAS SEMANAS 28, 29 Y 30".
- **Número de semana.** Si el pedido trae `semanas`, el texto usa esas, en el orden recibido. Si solo trae fechas, son las semanas ISO de los días que **no** son domingo (`semanas_del_servicio`): un domingo suelto al inicio se cobra con la semana del lunes siguiente (21/12/2025 a 27/12/2025 es la SEMANA 52 y no "51 Y 52"; 13/09/2026 a 19/09/2026 es la 38) y un domingo al final ya es de la misma semana ISO (03/11/2025 a 09/11/2025 es la 45). Si el rango es un único domingo, se usa la semana ISO de ese domingo.
- **Semanas seguidas.** Las semanas pedidas deben ser seguidas (como mucho 6): `[28, 30]` es un error, porque se cobraría también la 29 sin avisar. Pueden cruzar el año: con el año 2026 (que tiene 53 semanas), `[53, 1]` es la semana 53 de 2026 y la 1 de 2027; el año indicado es siempre el de la primera semana. `[52, 1]` en 2026 es un error (falta la 53). Sin año, se toma el de la fecha `desde` si se indicó (si es domingo, el de la semana del lunes siguiente) y, si no, la aparición más reciente de la primera semana (en enero de 2027, la 53 es de 2026).
- **Placas.** Las de los buses con movimientos en el rango, en el **orden de la flota**: el mismo de la lista de buses, del calendario y del panel de resumen (`Bus.id`, orden de alta), y no el orden en que llegan los datos o los `bus_ids`.
- La descripción también puede escribirse a mano.

### 3.3 Rango del servicio (DESDE y HASTA)

| Pedido | Rango que se imprime |
|---|---|
| Por fechas (`desde` y `hasta`) | Exactamente esas fechas. |
| Por semanas (`semanas`, `anio` opcional) | Del primer al último **día con trabajo** dentro de la ventana de lunes a domingo de esas semanas. Día con trabajo es un registro diario con `trabajado` en verdadero (la misma regla del calendario) de los buses elegidos o, si no se eligen, de todos. Si no hay ningún día con trabajo, de lunes a sábado. |
| Por semanas con `desde` y/o `hasta` | Las fechas indicadas se respetan tal cual y el extremo que falta se calcula como en la fila anterior. Sirve, por ejemplo, para el domingo que el cliente cobra con la semana siguiente: `desde` = domingo 21/12/2025 con `semanas` = `[52]`. |

Con esta regla salen bien los casos del corpus: un feriado el lunes hace empezar el rango el martes, una semana corta termina el jueves y un domingo trabajado al final se incluye (el rango dice "HASTA EL" ese domingo y se agrega un aviso), en lugar de quedar sin cobrar porque la siguiente preliminar empieza el lunes. En viajes internos se usa el mismo rango de días trabajados de los buses y, además, los días con ingresos extra sumados. Los días trabajados sin tarifa también cuentan para el rango, aunque su monto no se sume (sección 3.4).

Validaciones del pedido por semanas:

- Un día del rango que pertenece a otra semana es un error 422. El domingo con que empieza un rango fijado a mano puede cobrarse con la semana que cierra o con la del lunes siguiente.
- Una semana pedida que el rango no toca es un error si las dos fechas se fijaron a mano y, si no, un aviso; el texto usa igual las semanas pedidas.
- Un `desde` posterior a las semanas pedidas o un `hasta` anterior a ellas es un error.
- Un `desde` o `hasta` que cae en las semanas pedidas pero de otro año (por ejemplo, Sia manda el año actual con una fecha del año anterior) es un error que dice el año, antes de consultar el calendario: "La fecha 'desde' (22/12/2025) es de la semana 52 de 2025, pero se pidió la semana 52 de 2026 (del 21/12/2026 al 27/12/2026): revisa el año."
- El rango no puede pasar de 400 días.

### 3.4 Monto desde el calendario

| Tipo | Monto |
|---|---|
| Viajes principales | Suma de la tarifa de cada día marcado como trabajado en el rango, con la misma regla que el calendario ([calendar.py](../Backend/src/bovapp/api/calendar.py)): la tarifa guardada en el día y, si no hay, la tarifa vigente del bus en esa fecha. Un día trabajado sin tarifa no se suma y se informa como aviso. |
| Viajes internos | Suma de los ingresos extra del rango. Cada ingreso sumado se devuelve en `ingresos_incluidos` (id, fecha, bus, placa, descripción y monto) para revisarlo, porque no todo ingreso extra es del cliente (p. ej. un viaje privado); los que no lo son se quitan con `excluir_ingresos`. Los ingresos creados al registrar una factura subida nunca se suman (ya están facturados y su monto incluye IGV) y se informan como aviso. |

Por defecto se consideran todos los buses del usuario; se pueden elegir algunos. El ejemplo cuadra: 3 buses x 12 días x S/ 455 = S/ 16,380.

**Monto escrito a mano.** El endpoint `/desde-calendario` y la herramienta de Sia aceptan `monto`: el valor de venta sin IGV (mayor que 0, con dos decimales como máximo) que reemplaza al calculado. Se usa cuando el usuario cobra otro monto; en el corpus hay preliminares que se volvieron a editar a mano para bajar el monto. El resultado conserva el monto del calendario en `monto_calendario` y agrega un aviso con la diferencia, por ejemplo: "Se usó el monto indicado, S/ 8,640.00, en lugar del que da el calendario, S/ 16,380.00 (S/ 7,740.00 menos)." La descripción y el ítem usan el monto final. Si el calendario no tiene movimientos en el rango, sigue siendo un error aunque venga `monto`. En Sia, `monto` puede llegar como texto ("S/ 8,640.00"), pero con punto decimal y, si se quiere, comas de miles: un texto con punto de miles o coma decimal ("8.640", "8.640,00", "8,64") es ambiguo y se rechaza en lugar de leerse como S/ 8.64 o S/ 864.00.

### 3.5 Condiciones por cliente

Cada cliente de facturación guarda sus condiciones por defecto ([models/preliminar.py](../Backend/src/bovapp/models/preliminar.py)):

| Campo | Valores | Por defecto en un cliente nuevo |
|---|---|---|
| `dias_credito` | Nulo = el mismo día del mes siguiente; un número de 1 a 365 = esos días después de la emisión | Nulo |
| `dias_credito_internos` | Plazo propio de los viajes internos; nulo = el mismo `dias_credito` | Nulo |
| `detraccion` | `auto` (solo si el total supera S/ 700), `si` (siempre) o `no` (nunca) | `auto` |

La detracción no se cambia de forma global: un cliente que la lleva siempre, incluso con montos chicos, se configura con `si` (con S/ 389.40 de importe total, la detracción es S/ 38.94).

Orden en que se eligen las condiciones de una preliminar:

| Condición | En la API REST | En la herramienta de Sia |
|---|---|---|
| Plazo | `dias_credito` de la solicitud (un `null` explícito es "mes siguiente"); si se indican `fecha_vencimiento` o `cuotas`, no se usa el plazo del cliente; luego lo escrito en `cliente` (con viajes internos, su `dias_credito_internos`); luego el cliente guardado; por último, el mismo día del mes siguiente. | `dias_credito`, `fecha_vencimiento` o `vence_mes_siguiente` (el mismo día del mes siguiente aunque el cliente tenga otro plazo) si el usuario los dicta, uno solo; si no, el plazo del cliente guardado (con viajes internos, el de internos si lo tiene); sin cliente guardado, el mismo día del mes siguiente. |
| Detracción | `detraccion.aplica` de la solicitud, lo escrito en `cliente`, el cliente guardado y, por último, `auto`. | El argumento `detraccion`, el cliente guardado y, por último, `auto`. |

`/calcular` y la generación usan la misma función de condiciones, así la vista previa y el documento dan los mismos montos.

## 4. Arquitectura

```mermaid
flowchart LR
    subgraph Nucleo["Núcleo puro: services/preliminares/"]
        M[modelo.py] --> C[calculo.py]
        C --> L[letras.py]
        D[descripcion.py]
        R[render_pdf.py] --> C
        R --> RS[render_preliminar_sunat.py]
        R --> RC[render_comun.py]
        RS --> RC
        RC --> F["fuentes/ (Vera.ttf, VeraBd.ttf y licencia)"]
        CLI[cli.py / __main__.py] --> R
    end
    subgraph Integracion["Integración BovApp"]
        S[services/preliminares_bovapp.py]
        API[api/preliminares.py]
        T[tool_executor: generar_preliminar_factura]
    end
    BD[(business_profiles, facturacion_emisor,<br/>facturacion_clientes, preliminares_factura,<br/>buses, tarifas, daily_records, extra_incomes)]
    API --> S
    T --> S
    S --> Nucleo
    S --> BD
    S --> G[generated_docs: download_id]
```

### 4.1 Núcleo puro

[services/preliminares/](../Backend/src/bovapp/services/preliminares/) solo depende de la librería estándar, pydantic y PyMuPDF, y entre sus módulos usa importaciones relativas.

| Archivo | Responsabilidad |
|---|---|
| [modelo.py](../Backend/src/bovapp/services/preliminares/modelo.py) | `PreliminarEntrada` (datos) y `PreliminarCalculado` (montos), documentados campo por campo, y los formatos (`FormatoPdf`, `FORMATOS_PDF` y `FORMATO_DEFECTO`). La entrada rechaza campos desconocidos para que un nombre mal escrito no pase en silencio, y no admite `fecha_vencimiento` junto con `cuotas`, `dias_credito` o el pago al contado. |
| [calculo.py](../Backend/src/bovapp/services/preliminares/calculo.py) | `calcular(entrada)`: totales, IGV, detracción, neto, cuotas y letras. `mismo_dia_mes_siguiente` y `vencimiento_por_defecto` calculan el vencimiento de la cuota única. |
| [letras.py](../Backend/src/bovapp/services/preliminares/letras.py) | Monto en letras. |
| [descripcion.py](../Backend/src/bovapp/services/preliminares/descripcion.py) | Plantilla de la descripción (`descripcion_servicio`, que acepta las semanas del pedido) y semanas ISO: `semanas_del_servicio` (sin domingos), `ordenar_semanas`, `lunes_a_domingo`, `anio_del_rango`, `anio_por_defecto` y `semanas_sin_tocar` (revisa que un rango escrito a mano corresponda a las semanas pedidas). |
| [formato.py](../Backend/src/bovapp/services/preliminares/formato.py) | Formatos de montos ("16,380.00" y "1932.84") y fechas. |
| [render_pdf.py](../Backend/src/bovapp/services/preliminares/render_pdf.py) | Punto de entrada del PDF: `renderizar_pdf(entrada, calculado=None, formato=None)` y `comprobar_diagramacion(...)`, que verifica sin dibujar que el contenido entra y devuelve cuántas páginas tendrá. Eligen el dibujo con `formato_de`: el argumento `formato` si se pasa y, si no, `entrada.formato`; un formato desconocido es un `ValueError`. Contiene además el dibujo del formato `factura_sunat`. |
| [render_preliminar_sunat.py](../Backend/src/bovapp/services/preliminares/render_preliminar_sunat.py) | Dibujo del formato `preliminar_sunat` (sección 5.1). |
| [render_comun.py](../Backend/src/bovapp/services/preliminares/render_comun.py) | Utilidades que comparten los dos formatos: `texto_pdf` (normalización a Latin-1), métricas de las fuentes, `partir_lineas` (ajuste de línea) y `ErrorDiagramacion`. `render_pdf` las reexporta, de modo que las importaciones anteriores siguen funcionando. |
| [fuentes/](../Backend/src/bovapp/services/preliminares/fuentes/) | `Vera.ttf`, `VeraBd.ttf` y `bitstream-vera-license.txt` (sección 5.1). |
| [errores.py](../Backend/src/bovapp/services/preliminares/errores.py) | Explica en español los errores de validación de pydantic ("items[1].descripcion: es demasiado largo (máximo 2000 caracteres)"). |
| [cli.py](../Backend/src/bovapp/services/preliminares/cli.py) | Línea de comandos (sección 9). |

**Diseño para una IA.** La IA (Sia u otra) solo entrega datos; el código hace todas las cuentas. Así un modelo de lenguaje nunca calcula el IGV, la detracción, el vencimiento ni el monto en letras.

### 4.2 Integración con BovApp

[preliminares_bovapp.py](../Backend/src/bovapp/services/preliminares_bovapp.py) conecta el núcleo con los datos del usuario: arma los datos del emisor, busca o crea clientes, resuelve el rango pedido (`resolver_rango` devuelve un `RangoPedido`), calcula el monto desde el calendario (`calcular_desde_calendario`, que devuelve un `ResultadoCalendario`; su método `usar_monto` aplica el monto escrito a mano), asigna el correlativo, guarda el historial y deja el PDF como documento descargable con el mismo mecanismo que los demás documentos de Sia ([generated_docs.py](../Backend/src/bovapp/services/generated_docs.py), `download_id` de 24 horas). Todas las consultas filtran por `user_id`, y los buses se leen siempre en el orden de la flota (`buses_del_usuario` y `resolver_buses`).

Antes de guardar verifica que no falte nada (datos del emisor: razón social, RUC y dirección; la cuenta de detracciones cuando la detracción aplica) y que el cálculo cuadre, y dibuja el PDF, que a la vez revisa que el contenido entre en el formato (se diagrama una sola vez); si algo falla responde 422 y no guarda nada ni usa el número. El diagramado y el dibujo corren fuera del bucle de eventos (`asyncio.to_thread`), también en la vista previa, en la re-descarga y en la herramienta de Sia, para no frenar las demás solicitudes del proceso. Es seguro con PyMuPDF: cada llamada crea y usa su propio documento, PyMuPDF no suelta el GIL mientras trabaja MuPDF (dos hilos nunca están dentro de MuPDF a la vez) y sus ligaduras usan un contexto de MuPDF por hilo. Si dos procesos piden un número al mismo tiempo, la restricción única `(user_id, numero)` lo detecta y se reintenta con el siguiente. Ese INSERT (y el de un cliente nuevo) va dentro de un punto de guardado (`begin_nested`): si choca, solo se deshace él, no lo que la sesión tenga pendiente, como la conversación y el mensaje del chat en curso.

## 5. Formato del PDF

Los dos formatos comparten la normalización de texto: las fuentes base 14 solo dibujan Latin-1, así que antes de medir y dibujar `texto_pdf` cambia las comillas tipográficas, rayas, "…", viñetas, el euro y los espacios especiales (el espacio duro pasa a espacio normal) por su equivalente simple, y une las tildes escritas aparte a su letra. Sin esto saldrían como "·". Lo que no tiene equivalente se cambia por "?": un emoji es un solo "?", aunque lleve tono de piel o selector de variante, o sea una secuencia (familia, bandera). Los anchos se miden con las métricas de la fuente: la misma cuenta que `Font.text_length` (los avances de cada carácter, sumados en orden, por el tamaño; PyMuPDF no aplica interletraje), pero con el avance de cada carácter guardado, porque el ajuste de línea mide miles de cadenas y `text_length` consulta la fuente carácter por carácter cada vez; da exactamente el mismo número. `pymupdf.get_text_length` se descartó porque mide de menos las cadenas con "Ñ" u "ó". El ajuste de línea es por palabras y, cuando una palabra no entra, después de un guion ("TRUJILLO-TRUJILLO-" / "TRUJILLO"), como en los originales.

### 5.1 Formato `preliminar_sunat` (por defecto)

Respeta el estilo de la pantalla "PRELIMINAR DE FACTURA ELECTRÓNICA" del portal SUNAT SOL, pero ajustada a la hoja A4. Los colores, los bordes, las fuentes, el orden de los bloques y sus medidas verticales se midieron sobre preliminares reales del negocio, que se imprimían con Ctrl+P desde Chrome. Esa impresión sale al 86 % (1 px CSS equivale a 0,645 pt y las letras quedan de 6,45 pt) y ocupa solo la parte de arriba de la hoja, así que se ve chica. El generador no copia esa escala: acomoda la misma pantalla a la hoja.

- **Márgenes de 1 cm** (28,35 pt) a los lados, arriba y abajo; el marco azul usa todo el ancho que queda. La hoja es A4 de PyMuPDF (595 x 842 pt).
- **Lo vertical, por un factor único.** Las letras, las interlíneas, los altos de las secciones, los rellenos y los grosores se escriben en px del portal y se agrandan por `ESCALA` = 1,28 (1 px = 0,826 pt). El texto pasa de 6,45 a 8,26 pt; el título y el recuadro del documento, a 10,73 pt; los montos de los totales, a 9,91 pt, y "Señor(es)", a 8,32 pt. Con ese factor, la preliminar habitual (un ítem, crédito con una cuota y detracción) ocupa una sola hoja y el marco termina unos 52 pt antes del borde inferior: ni se sale del margen ni deja un hueco grande.
- **Letra algo más chica cuando hace falta.** Si con `ESCALA` la preliminar ocupa más hojas que con la letra de la impresión original (escala 1,0), se dibuja con la mayor de las `ESCALAS` (1,28, 1,24, 1,20, 1,16, 1,12, 1,08, 1,04 y 1,0) que no agrega hojas. Con `ESCALA` fija, un contenido algo más largo que lo habitual pasaba a dos hojas, la primera medio vacía y la segunda casi solo con los totales, cuando con la letra original entraba en una. Umbrales con el ejemplo del paquete: con `ESCALA` entran hasta 2 ítems de cuatro renglones, una descripción de 11 renglones, una observación de 8 renglones o 18 cuotas; con 1,24 van 3 ítems, una descripción de 12 renglones, una observación de 500 caracteres o de 19 a 24 cuotas; con 1,20 o 1,16, las direcciones al máximo; con 1,16, 36 cuotas; con 1,0, 9 ítems, una descripción de 32 renglones o una observación de 28. Las preliminares de varias hojas tampoco tienen más que con la letra original: 200 ítems cortos van en 5 hojas con 1,16 (con `ESCALA` serían 6). Lo habitual se diagrama una sola vez; si no entra en una hoja, se prueban la escala más chica y, por búsqueda binaria, las intermedias.
- **Lo horizontal, medido con la letra nueva.** El ancho apenas crece (el portal impreso ya ocupaba casi toda la hoja), así que las posiciones x no se escalan: salen de los márgenes y del ancho real de los textos. La columna de etiquetas del receptor mide la etiqueta más ancha ("Establecimiento") más un espacio, y los valores llegan hasta un poco antes de "Forma de pago : …"; la dirección del emisor se ajusta antes del recuadro FACTURA ELECTRONICA / RUC; las columnas angostas de los ítems miden su encabezado más un pequeño aire y la descripción se lleva el resto (la descripción habitual ocupa cuatro renglones, como en la mayoría de las preliminares del portal), salvo que un número de Cantidad o de Valor Unitario no entre bajo su encabezado (por ejemplo, 123456789.1234): entonces esa columna se ensancha y la descripción le cede el ancho, porque un número partido en dos renglones se leería como otra cifra; las cajas de los totales y sus etiquetas van a la derecha, como en el portal, y la fila de la cuenta de detracciones y las tres tablas de cuotas se reparten en el ancho.

Los márgenes, `ESCALA` y `ESCALAS` están al comienzo de [render_preliminar_sunat.py](../Backend/src/bovapp/services/preliminares/render_preliminar_sunat.py); el resto de las medidas (`PX`, tamaños de letra y la geometría de cada bloque) está en la clase `Geometria`, una por escala (`geometria(escala)`), derivadas del margen, de la escala y del ancho de los textos, sin coordenadas sueltas: cambiar el factor o los márgenes reacomoda todo.

Secciones, de arriba abajo, dentro de un marco azul (`#4682B4`) y con bordes de sección en relieve hundido, como en el portal:

1. Barra de título "PRELIMINAR DE FACTURA ELECTRÓNICA".
2. Emisor (razón social, dirección y ubicación) y, a la derecha, el recuadro "FACTURA ELECTRONICA / RUC: …" con borde azul claro y sin número.
3. Receptor, con las etiquetas partidas en renglones como en el portal: Fecha de Emisión, Señor(es), RUC, Dirección del Receptor de la factura, Establecimiento del Emisor, Tipo de Moneda y Observación; a la derecha, "Forma de pago : Crédito" o "Contado". "Señor(es)" se escribe en letra monoespaciada gris dentro de un cuadro de dos renglones, como el campo de texto del portal.
4. Ítems: Cantidad, Unidad Medida, Descripción, Valor Unitario e ICBPER, con bordes punteados y una caja de alto mínimo.
5. Totales en cajas tipo campo de formulario con el texto gris: Sub Total Ventas, Anticipos, Descuentos, Valor Venta, ISC, IGV, ICBPER, Otros Cargos, Otros Tributos, Monto de Redondeo e Importe Total.
6. Información de la detracción: Leyenda, Bien o Servicio, Medio Pago y Nro. Cta. Banco de la Nación, con el porcentaje y el monto de la detracción en la misma fila de la cuenta.
7. Información del crédito: Monto neto pendiente de pago y Total de Cuotas.
8. Tres tablas de cuotas lado a lado ("Nº Cuota / Fec. Venc. / Monto").

No lleva la línea "SON: … SOLES", el "Valor de Venta de Operaciones Gratuitas", marca de agua, pie de aviso, "Página n de m" ni los botones Retroceder, Emitir y Cerrar del portal. El marco azul cierra 5,5 px (4,5 pt) debajo de la última sección dibujada, sin dejar el hueco de los botones.

**Variantes y contenido largo**

- **Contado:** sin los bloques de crédito ni de cuotas. **Sin detracción:** sin ese bloque. Las secciones siguientes suben, con una separación de 11 px (9,1 pt) después de los totales y de 15 px (12,4 pt) entre la detracción y el crédito, como en el portal.
- **Varias cuotas:** se reparten en los tres grupos por filas (la 1, 2 y 3 en la primera fila; la 4 vuelve al primer grupo), con un paso de 16 px (13,2 pt); la sección crece. Las tres tablas siguen la lógica de la tabla automática del portal, medida con la letra nueva: cada columna mide su texto más ancho con 1 px de relleno por lado; cada tabla, sus columnas más el borde de 1 px y los 2 px entre celdas, agrandada un 15 % (repartido entre sus columnas) mientras le quede aire en su celda; las tres se reparten el ancho de la sección en celdas proporcionales a su contenido y cada una va centrada en la suya. Si ni el contenido entra (montos de miles de millones en las tres tablas), van pegadas y centradas, sin montarse.
- **Fila de la cuenta de detracciones:** la cuenta, "Porcentaje de detracción:", el porcentaje, "Monto detracción:" y el monto van uno tras otro con separaciones fijas (16, 24, 10 y 20 px: las del portal, algo más juntas); con montos de muchas cifras se achican por igual, sin bajar de 4 px, para que no se salgan de la sección.
- **Caja de ítems:** tiene un alto mínimo (130 px) y crece si el contenido no entra; todo lo de abajo se desplaza. En la última página, si los bloques del final no entran por poco (por ejemplo, una observación de varios renglones con nueve cuotas), la caja cede su espacio vacío, hasta quedar justa a su contenido, antes de pasar esos bloques a otra hoja.
- **Textos largos:** la razón social del cliente que no entra en dos renglones ocupa los que hagan falta y la fila crece (no se oculta, como haría la barra de desplazamiento del portal); la observación, las direcciones y el establecimiento se ajustan al ancho de los valores.
- **Varias páginas:** si los ítems no entran en la hoja, continúan en las páginas siguientes, cada una con la barra de título y el bloque del emisor; los totales, la detracción y el crédito van en la última. Una descripción más alta que el espacio libre se corta entre páginas. Si el receptor (por ejemplo, una observación con decenas de saltos de línea) deja menos sitio que la caja mínima de ítems, la primera página lleva solo el receptor y los ítems empiezan en la segunda; así nada se dibuja fuera de la hoja. Funciona con 200 ítems. `ErrorDiagramacion` solo se lanza si, ni con la letra de la impresión original, el receptor entra en la primera hoja, los bloques del final entran solos en una hoja o una fila de ítems se puede partir. Todo lo que entraba con esa letra antes del ajuste a A4 sigue entrando, salvo la observación escrita con saltos de línea, que admite hasta 75 renglones (antes 77, porque los márgenes de 1 cm quitan dos). Por ejemplo, el emisor y la detracción con todos sus campos al máximo en letras anchas, con 24 o 36 cuotas, no entran con `ESCALA`, pero van en dos hojas con una escala menor, como antes.

**Fuentes.** Solo se usan fuentes libres:

| Original del portal | Sustituto | Observación |
|---|---|---|
| Verdana y Verdana Bold | Bitstream Vera Sans y Bold (`Vera.ttf` y `VeraBd.ttf`), incrustadas como subconjunto | Misma métrica que DejaVu Sans y alrededor de un 1,6 % más angosta que Verdana. |
| Arial (tabla de ítems) | Helvetica y Helvetica-Bold, base 14 | Mismas anchuras que Arial. |
| Consolas Bold ("Señor(es)") | Courier-Bold a 8,32 pt, color `#2C2C2C` | Ocupa el mismo ancho que Consolas de 11 px. |

Las fuentes Vera se empaquetan en `services/preliminares/fuentes/` junto con su licencia (`bitstream-vera-license.txt`, licencia libre de Bitstream) y se leen con `importlib.resources`. [pyproject.toml](../Backend/pyproject.toml) las declara como `artifacts` del paquete para que entren en la distribución, y la imagen Docker las incluye porque copia `src/` e instala el paquete en modo editable. Antes de guardar se llama a `subset_fonts()`, de modo que solo se incrustan los caracteres usados.

**Metadatos y nombre del archivo.** El correlativo interno va en el título ("Preliminar de factura P-0001"), en el asunto (con la razón social del cliente y la fecha de emisión) y en las palabras clave ("P-0001, preliminar de factura, RUC …"), y en el nombre del archivo (`preliminar_P-0001_<cliente>.pdf`).

**Comparación con las preliminares reales.** Se comparó lado a lado con cuatro preliminares reales: viajes principales de una semana, viajes internos, una de dos unidades y una editada a mano por el usuario (regenerada con sus montos y fechas). Tienen los mismos bloques en el mismo orden, con los mismos colores, bordes y fuentes; cada sección mide el alto del portal multiplicado por `ESCALA` (las pruebas lo verifican sección por sección); la letra es un 28 % más grande y la hoja queda aprovechada. Lo que cambia a propósito es el reparto horizontal, de modo que los cortes de línea ya no son los del portal: la dirección del cliente, por ejemplo, puede ocupar un renglón menos. Siguen las diferencias de antes: la fuente Vera en lugar de Verdana, la ausencia de botones, el marco más corto y que PyMuPDF no aplica interletraje (kerning) al insertar texto, como sí hace Chrome.

**Rendimiento.** Cada página se dibuja como una sola figura de PyMuPDF y el archivo se guarda con `clean=True`: el PDF de 200 ítems cortos pesa unos 60 KB. Medido el 7 de octubre de 2026, ya con el ajuste a A4 y la escala según el contenido (en una máquina que no estaba dedicada a la medición): la preliminar habitual (un ítem) se diagrama en 1 a 2 ms y se dibuja en 60 a 220 ms (casi todo es incrustar las fuentes); tres ítems o 36 cuotas, en unos 6 ms y 130 ms; 200 ítems de 500 caracteres (15 páginas con la letra original; 30 con `ESCALA`), en 1,6 s y unos 4 s, porque se prueban cinco escalas; el peor caso que admite la entrada (200 ítems de 2000 caracteres), en unos 4 s y 8 s, en 51 páginas con la letra original (con `ESCALA` eran 201: cada ítem ocupaba más de media hoja y iba solo en la suya). Antes de guardar el avance de cada carácter ese peor caso tardaba unos 24 s en diagramarse y otros 24 s en dibujarse, y la generación diagramaba tres veces. Todo ese trabajo corre fuera del bucle de eventos (sección 4.2).

### 5.2 Formato `factura_sunat`

Reproduce la representación impresa de la factura electrónica, marcada como preliminar (sección 2). Es el formato anterior y se conserva sin cambios.

- Carta (612 x 792 pt), fuentes base 14 Helvetica, Helvetica-Bold y Helvetica-Oblique, igual que el original.
- Coordenadas, tamaños, interlineados y recuadros tomados de dos facturas reales. Comparadas texto por texto con los originales, las posiciones coinciden con una diferencia menor a 0,3 pt, salvo la tabla de cuotas (bordes invisibles), que difiere en menos de 1 pt.
- Diseño de flujo, como el original: las filas del receptor crecen con el largo de las direcciones (las etiquetas quedan centradas verticalmente), la tabla de ítems crece 9 pt por línea de descripción y todo lo de abajo se desplaza.
- Si los ítems no entran en una página, la tabla continúa en las siguientes: cada página repite la cabecera, el aviso del pie y la marca de agua, y lleva "Página N de M"; los totales, la detracción y el crédito van en la última.
- Las cuotas se reparten en los tres grupos "Nº Cuota / Fec. Venc. / Monto" por filas (1, 2 y 3 en la primera fila).
- La marca de agua mide 96 pt y se achica cuando el marco es bajo (p. ej. contado y sin detracción), para que nunca se salga del marco ni de la hoja.
- Si la cabecera y los bloques del final no dejan sitio ni para una línea de ítems (por ejemplo, una observación muy larga con decenas de cuotas), el generador lo dice con un error claro en vez de fallar.

## 6. Modelo de datos

Migración aditiva [b6d4f2a8c913](../Backend/alembic/versions/b6d4f2a8c913_add_preliminares_factura.py) (sobre `a7f1c3e9d520`), modelos en [models/preliminar.py](../Backend/src/bovapp/models/preliminar.py). No usa enumeraciones de PostgreSQL: los modos se guardan como texto. El detalle de columnas, índices y claves foráneas está en [Modelo de datos](05-modelo-de-datos.md), sección 5.9.

| Tabla | Contenido |
|---|---|
| `facturacion_emisor` | 1:1 con el usuario. Lo que le falta al perfil del negocio para facturar: `departamento`, `urbanizacion`, `establecimiento` (texto completo opcional) y `cuenta_detracciones`. |
| `facturacion_clientes` | Clientes por usuario: `ruc` (único por usuario), `razon_social`, `direccion`, `dias_credito` (nulo = el mismo día del mes siguiente, que es el valor de los clientes nuevos; un número = esos días), `dias_credito_internos` (plazo de los viajes internos si es otro; nulo = el mismo) y `detraccion` (`auto`, `si` o `no`; `auto` por defecto). |
| `preliminares_factura` | Historial: `numero` (único por usuario), `cliente_id` (se pone en nulo si se borra el cliente), copia del RUC y la razón social del cliente, `fecha_emision`, `descripcion`, totales, `entrada` (la `PreliminarEntrada` completa en JSON) y `origen` (`manual`, `calendario` o `sia`). |

Los datos del emisor combinan `business_profiles` (razón social, RUC, dirección, provincia y distrito, que es su campo `ciudad`) con `facturacion_emisor`. "Mi empresa" y "Mis datos de facturación" admiten los mismos topes en esos campos, que son los del PDF (razón social 200 caracteres, dirección 250, provincia y distrito 80), y ninguna de las dos acepta el carácter nulo ni otros caracteres de control. Si un perfil guardado antes de esos topes tiene un dato más largo, la preliminar responde 422 diciendo cuál, con el nombre que ve el usuario ("la razón social tiene 230 caracteres (máximo 200); el distrito (la ciudad en 'Mi empresa') tiene 110 caracteres (máximo 80)") y dónde corregirlo, y la pestaña "Mis datos de facturación" lo marca en el campo. El PDF no se guarda: se vuelve a dibujar desde `entrada`, que siempre da el mismo resultado. El formato elegido viaja dentro de `entrada` (campo `formato`), sin columna propia, de modo que la re-descarga sale en el mismo formato; una entrada guardada sin ese campo se dibuja como `preliminar_sunat`. Si una entrada guardada ya no se puede leer o dibujar (por ejemplo, tras un cambio del formato), la re-descarga responde 422 con el motivo y la del chat, 404, como cuando falla regenerar un documento de Sia; nunca un error 500.

La migración se editó en su lugar al pasar `dias_credito` a nulo sin valor por defecto, porque no estaba aplicada en ningún entorno. El 7 de octubre de 2026 se aplicó en la base de desarrollo local y se validó desde cero en un PostgreSQL 16 desechable (también su reversión); producción todavía no la tiene.

## 7. API

Router [api/preliminares.py](../Backend/src/bovapp/api/preliminares.py), esquemas en [schemas/preliminar.py](../Backend/src/bovapp/schemas/preliminar.py). Todas las rutas exigen sesión y filtran por usuario; las mutaciones y los POST exigen CSRF, como el resto de la API. La web las usa desde el módulo Facturación (sección 12); la app Android todavía no tiene pantalla propia y usa la función a través de Sia.

| Método y ruta | Descripción |
|---|---|
| `GET /api/preliminares/emisor` | Datos del emisor y `faltantes`. |
| `PUT /api/preliminares/emisor` | Parche parcial de los datos del emisor (parte va al perfil del negocio). |
| `GET /api/preliminares/clientes` | Lista de clientes. |
| `POST /api/preliminares/clientes` | Alta (409 si el RUC ya existe). |
| `GET`, `PATCH`, `DELETE /api/preliminares/clientes/{id}` | Leer, editar y borrar un cliente. |
| `POST /api/preliminares/calcular` | Calcula una preliminar con ítems escritos a mano, sin guardar ni consumir número. |
| `POST /api/preliminares` | Genera: asigna el número, guarda el historial y devuelve el cálculo, `pdf_url` y `download_url`. |
| `POST /api/preliminares/desde-calendario` | Genera con el monto del calendario. Con `solo_calculo: true` solo calcula. |
| `GET /api/preliminares` | Historial (`limite`, `desplazamiento`), de la más reciente a la más antigua. |
| `GET /api/preliminares/{id}` | Detalle con la entrada y el cálculo. |
| `POST /api/preliminares/vista-previa` | Devuelve el PDF de una preliminar con ítems escritos a mano, sin guardar ni consumir número. |
| `POST /api/preliminares/desde-calendario/vista-previa` | Igual, con el monto del calendario. |
| `GET /api/preliminares/{id}/pdf` | PDF redibujado desde el historial, en su formato (`inline=true` para verlo en el navegador). No expira. 422 si la entrada guardada ya no se puede dibujar. |

**Clientes.** `ClienteCrear` recibe `ruc`, `razon_social`, `direccion`, `dias_credito` (1 a 365; `null` por defecto, que es "mes siguiente"), `dias_credito_internos` (1 a 365 o `null`) y `detraccion` (`auto` por defecto). En el `PATCH`, `dias_credito` y `dias_credito_internos` aceptan `null`; los demás campos no pueden quedar vacíos.

**Condiciones comunes** de `/calcular`, de la generación y de `/desde-calendario`:

| Campo | Uso |
|---|---|
| `cliente_id` o `cliente` | Uno de los dos: un cliente guardado o sus datos. Con `cliente` y un RUC nuevo, se guarda si `guardar_cliente` es verdadero (por defecto). |
| `formato` | `preliminar_sunat` (por defecto) o `factura_sunat`. |
| `fecha_emision` | Por defecto, hoy en Lima. |
| `forma_pago` | `credito` (por defecto) o `contado`. |
| `dias_credito` | 1 a 365. Si se omite, el plazo del cliente; un `null` explícito es el mismo día del mes siguiente. |
| `fecha_vencimiento` | Vencimiento de la cuota única fijado a mano: posterior a la emisión; no se combina con `cuotas`, con `dias_credito` ni con el contado. |
| `cuotas` | Hasta 36 cuotas escritas a mano (`fecha_vencimiento` y `monto`, con 2 decimales como máximo) que deben sumar el neto. |
| `observacion` | Hasta 500 caracteres. |
| `detraccion` | `{aplica, porcentaje}`; sin `aplica` se usa la del cliente. El porcentaje admite 2 decimales como máximo (es el que se imprime y con el que se calcula el monto). |
| `igv_porcentaje` | Por defecto 18. |

`POST /api/preliminares` y `/calcular` reciben además `items` (de 1 a 200). `/desde-calendario` recibe:

| Campo | Uso |
|---|---|
| `tipo` | Obligatorio: `principales` o `internos`. |
| `desde`, `hasta` | Rango por fechas; con `semanas`, extremos fijados a mano (sección 3.3). Hace falta `desde` y `hasta`, o `semanas`. |
| `semanas`, `anio` | Semanas ISO seguidas y el año de la primera (2000 a 2100). |
| `bus_ids` | Buses a incluir; por defecto, todos. Las placas se imprimen en el orden de la flota. |
| `monto` | Valor de venta sin IGV escrito a mano (mayor que 0, 12 dígitos y 2 decimales como máximo). |
| `excluir_ingresos` | Solo internos: hasta 200 ids de `ingresos_incluidos`. |
| `descripcion` | Descripción escrita a mano (hasta 2000 caracteres). |
| `solo_calculo` | Solo calcula; no guarda ni consume número. |

Las respuestas de historial (`PreliminarResumen` y sus derivadas) incluyen `formato`, leído de la entrada guardada. `/desde-calendario` devuelve además `calendario` con `tipo`, `desde`, `hasta`, `semanas`, `monto`, `monto_calendario`, `unidades`, `detalle_por_bus`, `avisos` y, en viajes internos, `ingresos_incluidos`. Los errores de datos responden 422 con un mensaje claro ("Faltan datos del emisor para la preliminar: …").

## 8. Herramienta de Sia

`generar_preliminar_factura` está en el chat completo y **no** en el modo rápido de voz (no figura en `_QUICK_MODE_TOOL_NAMES`).

| Argumento | Uso |
|---|---|
| `tipo` | Obligatorio: `principales` o `internos`. |
| `cliente` | RUC o parte de la razón social. Si se omite y hay un solo cliente guardado, se usa ese. |
| `cliente_ruc`, `cliente_razon_social`, `cliente_direccion` | Para un cliente que no está guardado: con los tres se crea. |
| `semanas`, `anio` | Rango por semanas, tal como las dice el usuario ("semana 29 y 30" es `[29, 30]`). Las convierte el backend, no el modelo (sección 3.3). |
| `desde`, `hasta` | Rango por fechas; junto con `semanas`, solo si el usuario fija esa fecha ("la semana 52 desde el domingo 21"). |
| `buses` | Alias o placas de los buses a incluir. |
| `monto` | Solo si el usuario dicta cuánto cobrar: valor de venta sin IGV. Acepta un número o un texto como "S/ 8,640.00" (mayor que 0, con dos decimales como máximo); un texto con punto de miles o coma decimal ("8.640", "8,64") es ambiguo y se rechaza. |
| `dias_credito` | Solo si el usuario dice un plazo en días ("a 10 días"). |
| `fecha_vencimiento` | Solo si el usuario dice la fecha exacta en que vence. |
| `vence_mes_siguiente` | `true` solo si el usuario pide que venza el mismo día del mes siguiente y el cliente tiene otro plazo guardado (p. ej. +10 días). `dias_credito`, `fecha_vencimiento` y `vence_mes_siguiente` no se combinan entre sí, y los dos últimos tampoco con el contado: la herramienta lo rechaza antes de crear nada. |
| `formato` | Por defecto `preliminar_sunat`; `factura_sunat` solo si el usuario pide la preliminar "como la factura". |
| `fecha_emision`, `forma_pago`, `detraccion`, `observacion`, `descripcion` | Opcionales, solo si el usuario los menciona. |
| `excluir_ingresos` | Solo internos: ids de `ingresos_incluidos` que no son del cliente. |
| `solo_calculo` | Calcula y devuelve los montos sin generar el PDF ni usar un número. |
| `cuenta_detracciones` | Solo si la herramienta la pidió y el usuario la dictó: se guarda en los datos del emisor. |

Un parámetro que no está en el esquema (por ejemplo `dias_de_credito`) no se ignora: la herramienta responde con un error y no genera nada.

Devuelve el número, el `formato`, el cliente, las `semanas`, el rango (`desde` y `hasta`), las unidades, el detalle por bus, la descripción, `monto_calendario`, los montos, el monto en letras, las cuotas, los ingresos incluidos (internos), los avisos y `downloads` con la misma forma que `generate_business_document`, de modo que la web y Android muestran la tarjeta para abrir el PDF. Si falta un dato devuelve `error` (el mensaje para el usuario, sin instrucciones técnicas), `faltantes` y, aparte, `instruccion` (qué debe hacer Sia, por ejemplo volver a llamar con `cuenta_detracciones`).

El prompt del agente ([prompts.py](../Backend/src/bovapp/services/prompts.py), sección "PRELIMINARES DE FACTURA") indica cuándo usarla, que nunca calcule montos, vencimientos ni la descripción por su cuenta, cuándo usar cada argumento opcional (`monto` solo si el usuario dicta el monto, uno solo entre `dias_credito`, `fecha_vencimiento` y `vence_mes_siguiente`, `semanas` con `desde` solo para fijar el inicio, `formato` con `factura_sunat` solo "como la factura"), que mencione los avisos (también la diferencia con el calendario cuando usa `monto`) y que, en viajes internos, liste los ingresos cobrados para que el usuario los confirme. El planificador de intenciones tiene una excepción: en una preliminar no convierte "semana 29 y 30" en fechas y copia tal cual el cliente, el tipo y lo que el usuario diga de monto, días de crédito, fecha de vencimiento, forma de pago, buses o formato.

Si el archivo temporal del chat ya expiró, `GET /api/documents/{download_id}/download` vuelve a dibujar el PDF desde el historial de preliminares (con `preliminar_id` del resultado de la herramienta), igual que con los documentos de negocio.

En la web, [MessageBubble.tsx](../Frontend/src/components/chat/MessageBubble.tsx) muestra el PDF con la misma tarjeta de descarga que los documentos de negocio y [ToolCallCard.tsx](../Frontend/src/components/chat/ToolCallCard.tsx) etiqueta la herramienta como "Armó preliminar"; en Android, `ChatModels.kt` la agrega a la lista de herramientas que producen documentos.

## 9. Uso por línea de comandos

Para que una IA local o una persona genere una preliminar sin servidor:

```bash
cd Backend
.venv/Scripts/python -m bovapp.services.preliminares entrada.json -o salida.pdf
.venv/Scripts/python -m bovapp.services.preliminares entrada.json --formato factura_sunat
.venv/Scripts/python -m bovapp.services.preliminares entrada.json --solo-calculo
```

El formato del JSON está en el [README del paquete](../Backend/src/bovapp/services/preliminares/README.md) y hay un ejemplo con datos ficticios en [ejemplo_entrada.json](../Backend/src/bovapp/services/preliminares/ejemplo_entrada.json). `--formato` reemplaza el `formato` del JSON. El comando imprime siempre en JSON el `formato`, el cálculo y el número de páginas que tendrá el PDF; los avisos y los errores, explicados en español, van por la salida de error. Códigos de salida: 0 bien; 1 entrada inválida, que no cuadra o que no entra en el formato; 2 error de uso.

## 10. Pruebas

| Archivo | Pruebas | Cubre |
|---|---|---|
| [test_preliminares_letras.py](../Backend/tests/unit/test_preliminares_letras.py) | 78 | Monto en letras: unidades, decenas, centenas, miles, millones, apócopes, tildes, céntimos y redondeo. |
| [test_preliminares_calculo.py](../Backend/tests/unit/test_preliminares_calculo.py) | 78 | Los dos ejemplos reales con datos ficticios, umbral de la detracción, contado, vencimiento el mismo día del mes siguiente (con los finales de mes y los años bisiestos), `dias_credito`, `fecha_vencimiento`, cuotas (siempre después de la emisión y con dos decimales como máximo), porcentaje de la detracción con dos decimales como máximo, el campo `formato`, tope del importe, cuenta de detracciones, varios ítems con HALF_UP, validación estricta de la entrada y sus mensajes en español. |
| [test_preliminares_descripcion.py](../Backend/tests/unit/test_preliminares_descripcion.py) | 68 | Plantilla con "SERVICIO PRINCIPAL", número de semana sin domingos y con las semanas del pedido, semanas ISO (también entre años), semanas seguidas o que cruzan el año, año por defecto, rangos por semana, `semanas_sin_tocar` y formatos. |
| [test_preliminares_pdf.py](../Backend/tests/unit/test_preliminares_pdf.py) | 38 | Formato `factura_sunat`: tamaño, fuentes, textos, marcas de preliminar, marca de agua dentro del marco, signos tipográficos y emojis (uno solo "?" cada uno), geometría de flujo, ajuste de línea, variantes, varias páginas y contenido que no entra; elección del formato (y error con uno desconocido) y línea de comandos. |
| [test_preliminares_pdf_sunat.py](../Backend/tests/unit/test_preliminares_pdf_sunat.py) | 62 | Formato `preliminar_sunat`: A4 de una página, fuentes Vera incrustadas como subconjunto, textos esperados, ausencia del P-0001 (que va en los metadatos), de la marca de agua, de "SON", de las operaciones gratuitas, del pie, de "Página n de m" y de los botones; ajuste a la hoja (márgenes de 1 cm, el marco a lo ancho, la preliminar habitual en una hoja sin hueco grande abajo, letra base de 7,8 pt o más y los altos de cada sección iguales a los del portal por `ESCALA`); columnas medidas a la letra nueva (etiquetas, ":" y valores del receptor, emisor antes del recuadro, columnas de ítems, cajas de totales, fila de la cuenta de detracciones con cuatro largos de monto y las tres tablas de cuotas con cinco montos distintos); contado, sin detracción, 7 y 36 cuotas, cuotas de miles de millones, la caja de ítems que cede su espacio para no pasar a otra hoja; la escala según el contenido (la habitual con `ESCALA`; tres ítems, una descripción de 12 renglones, una observación de 500 caracteres y 19 o 36 cuotas en una hoja con la mayor escala que lo permite, nunca más chica que la de la impresión original; el emisor y la detracción al máximo con 24 o 36 cuotas en dos hojas, que con `ESCALA` no entraban); Cantidad y Valor Unitario largos sin partir (su columna crece); 200 ítems en varias páginas, sin más hojas que con la letra original, una descripción partida entre páginas, un receptor que llena la primera hoja (los ítems pasan a la segunda y nada se dibuja fuera; hasta 75 renglones de observación) y textos larguísimos que no se salen de su caja ni se montan (cada palabra se revisa con `get_text("rawdict")`, con las medidas de la escala con que se dibujó cada página); en todas, nada se dibuja fuera de los márgenes de 1 cm; fuentes y licencia dentro del paquete; `ancho` mide exactamente lo mismo que `Font.text_length`. |
| [test_preliminares_bovapp.py](../Backend/tests/unit/test_preliminares_bovapp.py) | 29 | Reglas de la integración sin base de datos: `resolver_rango` (fechas, semanas, semanas con fechas fijadas y el año que no es el de las fechas), `usar_monto`, `dias_credito_de` y los argumentos `monto` (también los textos ambiguos) y `formato` de la herramienta de Sia. |
| [test_api_preliminares.py](../Backend/tests/integration/test_api_preliminares.py) | 95 | API completa, generación desde el calendario (igual que el calendario, con el domingo final y los ingresos que no son del cliente), condiciones iguales en la vista previa y la generación, errores que no usan número, aislamiento entre usuarios, herramienta de Sia (parámetros, cliente nuevo, errores para el usuario y para la IA), choques de correlativo, re-descarga desde el chat (y la de una preliminar guardada que ya no se puede dibujar: 422, y 404 en el chat, nunca 500) y las reglas nuevas: `formato` en la API, en Sia y en el historial; rango por días trabajados (feriado al inicio, semana corta, domingo final, internos con el mismo rango); semanas junto con fechas; placas en el orden de la flota; vencimiento el mismo día del mes siguiente, a N días, con `fecha_vencimiento` y con `vence_mes_siguiente` desde Sia; monto escrito a mano con `monto_calendario` (y los montos ambiguos rechazados); cuotas con tres decimales y un porcentaje de detracción con tres decimales (422 sin usar número); el año que no es el de las fechas; y que el diagramado y el dibujo corren fuera del bucle de eventos, con una sola pasada al generar. |
| [test_api_preliminares_vista_previa.py](../Backend/tests/integration/test_api_preliminares_vista_previa.py) | 9 | Vista previa del PDF (a mano y desde el calendario): en línea, sin número y sin caché; no guarda la preliminar, no consume el correlativo ni guarda el cliente; los mismos montos, la misma descripción y los mismos errores que la generación; sesión, CSRF y aislamiento entre usuarios. |

En total son 457 pruebas (353 unitarias y 104 de integración). La suite completa del backend se ejecutó el 7 de octubre de 2026, después del ajuste a A4 y de la escala según el contenido: 1 685 pruebas, 1 624 aprobadas y 61 marcadas como defecto conocido (`xfail`, ninguna de esta función), 0 fallidas, en unos 208 s.

Las pruebas usan solo datos ficticios (por ejemplo, el RUC 20999999991 y la cuenta 00000000000): los PDF reales del negocio contienen datos tributarios y bancarios y no se copian al repositorio. La comparación visual con las preliminares reales se hizo fuera del repositorio.

## 11. Limitaciones y trabajo futuro

- **Sin pantalla en Android.** La web tiene el módulo Facturación (sección 12) con el formulario, el historial, los clientes y los datos del emisor; la app Android solo muestra el PDF que genera Sia.
- **No emite comprobantes.** La factura electrónica se sigue emitiendo en el portal SUNAT SOL; el paso a siresu queda pendiente y el núcleo está pensado para moverse allí.
- **Solo soles.** `moneda` acepta solo PEN.
- **Números que no se reutilizan.** El correlativo nunca retrocede; una preliminar generada por error deja su número usado (no hay borrado del historial).
- **`preliminar_sunat` no es una copia al punto.** Respeta el estilo del portal pero está ajustada a la hoja A4: la letra es un 28 % más grande (algo menos cuando el contenido no entra en una hoja, sección 5.1) y el reparto horizontal es propio, así que los cortes de línea no coinciden con los de una preliminar impresa desde el portal. La fuente Vera reemplaza a Verdana y PyMuPDF no aplica interletraje (sección 5.1).
- **Tablas de cuotas aproximadas.** En `factura_sunat` sus columnas reproducen el reparto automático del original con una diferencia menor a 1 pt; en `preliminar_sunat` siguen la misma lógica, pero medida con la letra y el ancho de la hoja A4.
- **Tildes en el monto en letras.** Se escriben las tildes del español (DIECISÉIS, VEINTIÚN, MILLÓN); los dos ejemplos reales no permitieron verificar si SUNAT las omite. Solo afecta al formato `factura_sunat`, el único que imprime el monto en letras.
- **Contenido muy largo en `factura_sunat`.** Si la cabecera y los bloques finales no dejan sitio para los ítems (observación de cientos de caracteres con decenas de cuotas), se pide acortar en vez de pasar el bloque de crédito a otra página. El formato `preliminar_sunat` pagina y no tiene esta limitación.
- **Migración pendiente de aplicar.** La migración `b6d4f2a8c913` no está aplicada en el entorno de producción y se aplicará con el siguiente despliegue (el contenedor corre `alembic upgrade head` al arrancar). El 7 de octubre de 2026 se probó en una base PostgreSQL 16 desechable: las 20 migraciones se aplicaron desde cero, esta también se revirtió y se volvió a aplicar, y la suite de integración dio 310 aprobadas y 15 `xfail` ([Backend/tests/README.md](../Backend/tests/README.md) y [Pruebas y aseguramiento de la calidad](13-pruebas-y-calidad.md), sección 10.1). La suite habitual usa `create_all` sobre SQLite.

## 12. Pantalla web

Desde el 7 de octubre de 2026 la web tiene el módulo **Facturación** (`/facturacion`, entrada "Facturación" de la barra lateral, justo después de "Facturas"), para generar las preliminares llenando los datos a mano, sin pasar por Sia. La app Android sigue sin pantalla propia. El detalle de la interfaz está en [Documentación técnica del frontend web](09-frontend-web.md), secciones 6.11 y 12.8.

| Parte | Qué hace |
|---|---|
| Pestaña "Preliminares" | Historial (`GET /api/preliminares`): número, fecha, cliente, resumen e importe total; abrir el PDF, descargarlo y "Usar como base" para generar una nueva corregida |
| Pestaña "Clientes" | Alta, edición y borrado de clientes, con su plazo de crédito y su detracción (sección 3.5) |
| Pestaña "Mis datos de facturación" | Datos del emisor (`GET` y `PUT /api/preliminares/emisor`), incluida la cuenta de detracciones |
| "Nueva preliminar" (`/facturacion/nueva`) | Formulario en tres pasos (cliente; qué se cobra, desde el calendario o a mano; condiciones) con un resumen en vivo que pide el cálculo a `/calcular` o a `/desde-calendario` con `solo_calculo` |

La web no hace ninguna cuenta: muestra los montos, las cuotas, el total en letras y los avisos tal como los devuelve el backend, igual que Sia (sección 4.1).

**Vista previa sin gastar número.** Para la pantalla se agregaron dos rutas que reciben lo mismo que la generación y devuelven el PDF en línea, sin guardar nada ni consumir el correlativo (P-S/N en los metadatos, `Cache-Control: no-store`):

| Método y ruta | Recibe |
|---|---|
| `POST /api/preliminares/vista-previa` | Lo mismo que `POST /api/preliminares` (ítems a mano) |
| `POST /api/preliminares/desde-calendario/vista-previa` | Lo mismo que `POST /api/preliminares/desde-calendario` (se ignora `solo_calculo`) |

Las dos hacen las mismas revisiones que la generación antes de dibujar (datos del emisor, cuenta de detracciones cuando la detracción aplica, que el cálculo cuadre y que el contenido entre en el formato), así que fallan igual que fallaría la generación, con el mismo 422. No guardan el cliente nuevo. La ruta del calendario comparte con la generación y con `solo_calculo` una misma función (`_entrada_desde_calendario` en [preliminares.py](../Backend/src/bovapp/api/preliminares.py)), de modo que las tres dan los mismos montos y la misma descripción; el PDF lo dibuja `pdf_vista_previa` de [preliminares_bovapp.py](../Backend/src/bovapp/services/preliminares_bovapp.py), fuera del bucle de eventos. Pruebas: [test_api_preliminares_vista_previa.py](../Backend/tests/integration/test_api_preliminares_vista_previa.py) (9 pruebas: sin número ni guardado, condiciones de la solicitud, mismos errores que generar, calendario con monto y descripción a mano, internos con un ingreso excluido, CSRF y aislamiento entre usuarios).

**Usar como base.** El historial guarda la entrada del PDF, pero no el pedido original al calendario (semanas, buses, ingresos excluidos). Para precargar una preliminar del calendario, la web lee la descripción cuando sigue la plantilla de la sección 3.2 (tipo, semanas, rango y placas) y pide las mismas semanas con el inicio y el fin fijados en el rango impreso, así que repite el rango y el monto aunque la original se haya pedido por fechas (una semana pedida que el rango no toca se deja fuera); lo avisa, con la forma de pedir las semanas completas. Si la descripción se escribió a mano, la precarga como ítems a mano.

**Prueba de punta a punta.** El recorrido completo (datos del emisor, clientes, preliminar desde el calendario de viajes principales y de internos con un ingreso excluido, monto corregido, vista previa, generar, historial, abrir y descargar el PDF, usar como base, a mano al contado y a mano con fecha fija y formato "Como la factura") se hizo el 7 de octubre de 2026 en un entorno aislado con datos ficticios: PostgreSQL 16 desechable, donde la migración `b6d4f2a8c913` se aplicó sin errores, backend propio y Edge con Playwright, en escritorio y en celular (390 px), en tema claro y oscuro.
