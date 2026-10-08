# Generador de preliminares de factura

Núcleo puro (sin base de datos ni FastAPI) que calcula y dibuja la **preliminar** de una factura: la pre-factura que se le envía al cliente para que la apruebe antes de emitir la factura electrónica en SUNAT. No tiene validez tributaria. El PDF sale en uno de dos formatos (campo `formato`):

- `preliminar_sunat` (por defecto): la pantalla "PRELIMINAR DE FACTURA ELECTRÓNICA" del portal SUNAT SOL, que es lo que los clientes ya reciben, con su estilo pero ajustada a la hoja A4 (ver abajo). El correlativo interno (P-0001) no se imprime: va en los metadatos del PDF y en el nombre del archivo.
- `factura_sunat`: la representación impresa de la factura (carta, Helvetica) marcada como preliminar: "PRELIMINAR DE FACTURA", "N° P-0001", marca de agua y un aviso de que no tiene validez tributaria.

Lo puede usar una persona, Sia o cualquier IA: la IA solo arma el JSON con los datos; todas las cuentas (IGV, total, detracción, neto, cuotas, vencimiento y monto en letras) las hace el código con `Decimal` y redondeo HALF_UP.

## Uso

```bash
# Desde Backend/, con el entorno del proyecto
.venv/Scripts/python -m bovapp.services.preliminares entrada.json -o salida.pdf
.venv/Scripts/python -m bovapp.services.preliminares entrada.json --formato factura_sunat
.venv/Scripts/python -m bovapp.services.preliminares entrada.json --solo-calculo
```

- Sin `-o`, el PDF se guarda junto al JSON (`entrada.pdf`). Con `-` como entrada, el JSON se lee de la entrada estándar.
- `--formato` reemplaza el `formato` del JSON.
- Siempre imprime el cálculo en JSON por la salida estándar (con `formato` y `paginas`, las páginas que tendrá el PDF); los avisos (por ejemplo, falta la cuenta de detracciones) y los errores, explicados en español, van por la salida de error.
- Códigos de salida: `0` bien, `1` entrada inválida, que no cuadra o que no entra en la hoja, `2` error de uso.

Desde Python:

```python
from bovapp.services.preliminares import PreliminarEntrada, calcular, renderizar_pdf

entrada = PreliminarEntrada.model_validate(datos)
calculo = calcular(entrada)              # ErrorCalculo si no cuadra
comprobar_diagramacion(entrada, calculo)  # ErrorDiagramacion si no entra en la hoja
pdf = renderizar_pdf(entrada, calculo)    # en el formato de entrada.formato
```

Para mostrar en español los errores de validación de pydantic: `errores_legibles(exc)`.

## Formato `preliminar_sunat`: el estilo del portal, ajustado a A4

Los bloques, su orden, los colores, los bordes, las fuentes (Vera en lugar de Verdana, Helvetica en lugar de Arial y Courier-Bold en lugar de Consolas), las cajas de totales tipo campo de formulario, las tres tablas de cuotas, la barra de título y el recuadro FACTURA ELECTRONICA / RUC son los de la pantalla del portal, medidos sobre preliminares reales. Lo que no se copia es la escala de impresión de Chrome: impresa con Ctrl+P salía al 86 % (1 px CSS = 0.645 pt, letras de 6.45 pt) y ocupaba solo la parte de arriba de la hoja. Aquí:

- Márgenes de 1 cm; el marco azul usa todo el ancho que queda.
- Lo vertical (letras, interlíneas, altos de las secciones, rellenos y grosores) se escribe en px del portal y se agranda por un único factor, `ESCALA` = 1.28 (`PX` = 0.645 * `ESCALA` pt): el texto pasa a 8.26 pt, el título a 10.73 pt y los totales a 9.91 pt. La preliminar habitual (un ítem, crédito con una cuota y detracción) llena la hoja en una página.
- Si con `ESCALA` la preliminar ocupa más hojas que con la letra de la impresión original (escala 1.0, 6.45 pt), se dibuja con la mayor de las `ESCALAS` (1.28, 1.24, ... 1.0) que no agrega hojas. Así, con más contenido que lo habitual sigue en una hoja, con la letra algo más chica. Con el ejemplo del paquete: hasta 2 ítems de cuatro renglones, una descripción de 11 renglones, una observación de 8 renglones o 18 cuotas entran con `ESCALA`; 3 ítems, una descripción de 12 renglones, una observación de 500 caracteres o de 9 renglones, o de 19 a 24 cuotas van con 1.24; 36 cuotas, con 1.16; 9 ítems, una descripción de 32 renglones o una observación de 28 renglones, con 1.0. Con `ESCALA` fija, todos esos casos pasaban a dos hojas: la primera medio vacía y la segunda casi solo con los totales. Las preliminares de varias hojas tampoco tienen más hojas que con la letra original: 200 ítems cortos van en 5 hojas (1.16) y no en 6.
- Lo horizontal se calcula con el ancho real de los textos a la letra de la escala: columna de etiquetas del receptor, valores hasta antes de "Forma de pago : ...", emisor ajustado antes del recuadro del documento, columnas de ítems, cajas de totales, fila de la cuenta de detracciones y tres tablas de cuotas repartidas en el ancho. En los ítems, las columnas angostas miden su encabezado y la descripción se lleva el resto; Cantidad y Valor Unitario se ensanchan si un número no entra bajo su encabezado (por ejemplo, 123456789.1234), porque partido en dos renglones se leería como otra cifra.
- En la última página, si los bloques del final no entran por poco, la caja de ítems cede su espacio vacío antes de pasarlos a otra hoja.

Las medidas de cada escala están en la clase `Geometria` de `render_preliminar_sunat.py` (`geometria(escala)`), derivadas de `MARGEN`, de la escala y del ancho de los textos.

Límites: lo que entraba con la letra de la impresión original sigue entrando, salvo la observación escrita con saltos de línea, que admite hasta 75 renglones (antes 77, por los márgenes de 1 cm). Con más, o si el receptor no entra en una hoja, `ErrorDiagramacion` pide acortar la observación o las direcciones. El peor caso que admite la entrada (200 ítems de 2,000 caracteres) se diagrama en unos 4 s y se dibuja en unos 8 s, en 51 hojas con la letra original (con ESCALA serían 201).

## Formato del JSON de entrada

Ejemplo completo con datos ficticios: [ejemplo_entrada.json](ejemplo_entrada.json). Los campos desconocidos se rechazan (así un nombre mal escrito no pasa en silencio). Montos como número o texto (`16380` o `"16380.00"`); fechas `AAAA-MM-DD`.

| Campo | Obligatorio | Descripción |
|---|---|---|
| `numero_preliminar` | no | Correlativo interno de 1 a 9999. En `factura_sunat` se imprime "N° P-0001" (sin él: "P-S/N"); en `preliminar_sunat` va en los metadatos. |
| `formato` | no | `preliminar_sunat` (por defecto) o `factura_sunat`. |
| `emisor.razon_social`, `emisor.ruc`, `emisor.direccion` | sí | Datos del emisor (RUC de 11 dígitos). |
| `emisor.urbanizacion`, `emisor.departamento`, `emisor.provincia`, `emisor.distrito` | no | Completan la cabecera y el establecimiento. |
| `emisor.establecimiento` | no | Texto completo del establecimiento; si falta, se arma con la dirección. |
| `cliente.ruc`, `cliente.razon_social`, `cliente.direccion` | sí | Receptor de la factura. La dirección se imprime tal cual. |
| `fecha_emision` | sí | Fecha de emisión. |
| `moneda` | no | Solo `"PEN"` (soles). |
| `items[]` | sí | Al menos uno: `descripcion` y `valor_unitario` (sin IGV); `cantidad` (1) y `unidad` ("UNIDAD") opcionales. |
| `igv_porcentaje` | no | 18 por defecto. |
| `detraccion.aplica` | no | `auto` (si el total supera `monto_minimo`, S/ 700), `si` (siempre) o `no` (nunca). |
| `detraccion.cuenta_banco_nacion` | si aplica | Cuenta de detracciones del emisor en el Banco de la Nación: 11 dígitos, con o sin guiones (no el CCI). |
| `detraccion.porcentaje`, `monto_minimo`, `codigo_bien_servicio`, `bien_servicio`, `codigo_medio_pago`, `medio_pago`, `leyenda` | no | Por defecto 10 %, S/ 700, 026 "Servicio de transporte de personas", 003 "Transferencia de fondos" y la leyenda del SPOT. El porcentaje admite 2 decimales como máximo (se imprime así y el monto se calcula con ese mismo porcentaje). El monto de la detracción es exacto a céntimos. |
| `forma_pago` | no | `credito` (por defecto) o `contado`. |
| `dias_credito` | no | Sin valor (por defecto): la cuota única vence el MISMO DÍA DEL MES SIGUIENTE a la emisión, con tope en el último día del mes (05/10 -> 05/11, 31/08 -> 30/09, 31/01 -> 28/02 o 29/02 en bisiesto). Con un número N: vence N días después de la emisión (al crédito, al menos 1). |
| `fecha_vencimiento` | no | Vencimiento de la cuota única fijado a mano: posterior a la emisión; no se combina con `cuotas`, con `dias_credito` ni con `contado`. |
| `cuotas[]` | no | Cuotas escritas a mano (`fecha_vencimiento`, `monto` con 2 decimales como máximo); deben sumar el neto y vencer después de la fecha de emisión. |
| `observacion` | no | Texto libre. |

## Salida del cálculo

El importe total no puede pasar de S/ 9,999,999,999.99 (`MAX_IMPORTE`).

`PreliminarCalculado` (ver `modelo.py`): ítems con su valor de venta, `sub_total_ventas`, `valor_venta`, `igv`, `importe_total`, los conceptos en cero del original (anticipos, descuentos, ISC, ICBPER, otros cargos y tributos, redondeo, gratuitas), `total_en_letras` ("DIECINUEVE MIL TRESCIENTOS VEINTIOCHO Y 40/100 SOLES"), `detraccion` (o `null`), `monto_neto_pendiente`, `cuotas` (con su fecha de vencimiento ya calculada) y `avisos`.

## Descripción estándar del servicio

`descripcion_servicio(desde, hasta, placas, tipo, monto, semanas=None)` arma el texto de las preliminares reales:

```
POR LA PRESTACIÓN DEL SERVICIO DE TRANSPORTE DE TRABAJADORES EN LA SEMANA 40 (DESDE EL 28/09/2026
HASTA EL 03/10/2026), EN LAS UNIDADES K1R-417/G5S-685 CORRESPONDIENTE AL SERVICIO PRINCIPAL POR S/3,520.00
```

- Viajes internos: "CORRESPONDIENTE AL SERVICIO DE VIAJES INTERNOS". Una sola placa: "EN LA UNIDAD ABC-123". El monto es el valor de venta sin IGV.
- Semanas: si se pasan `semanas`, el texto usa esas. Si no, `semanas_del_servicio` toma las semanas ISO de los días que no son domingo: un domingo suelto al inicio va con la semana del lunes siguiente (21/12/2025-27/12/2025 es la SEMANA 52) y un domingo al final ya es de la misma semana (03/11/2025-09/11/2025 es la SEMANA 45).
- `semanas_sin_tocar(desde, hasta, semanas)` revisa que un rango escrito a mano corresponda a las semanas pedidas.

## Módulos

| Archivo | Contenido |
|---|---|
| `modelo.py` | Esquemas Pydantic de entrada y salida, documentados campo por campo. |
| `calculo.py` | Totales, IGV, detracción (regla SPOT), neto, cuotas y vencimiento (mes siguiente o días). |
| `letras.py` | Monto en letras con el formato de SUNAT. |
| `descripcion.py` | Plantilla de la descripción del servicio de transporte y semanas ISO (seguidas, que pueden cruzar el año). |
| `formato.py` | Formatos de montos y fechas del original. |
| `render_pdf.py` | Punto de entrada del PDF (`renderizar_pdf`, `comprobar_diagramacion`) según `entrada.formato`, y el dibujo del formato `factura_sunat`. |
| `render_preliminar_sunat.py` | Dibujo del formato `preliminar_sunat` (la pantalla del portal SUNAT SOL, ajustada a A4). |
| `render_comun.py`, `fuentes/` | Utilidades comunes del dibujo (ajuste de líneas, signos que la fuente no tiene) y las fuentes libres que se incrustan. |
| `errores.py` | Errores de validación explicados en español. |
| `cli.py`, `__main__.py` | Línea de comandos. |

Solo depende de la librería estándar, pydantic y PyMuPDF, y usa importaciones relativas: se puede copiar a otro sistema (siresu) sin cambios. La integración con BovApp (perfil del emisor, clientes, calendario, historial, API y la herramienta de Sia) está en `bovapp/services/preliminares_bovapp.py` y `bovapp/api/preliminares.py`.
