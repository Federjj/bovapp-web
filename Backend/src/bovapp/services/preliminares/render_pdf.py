"""Punto de entrada del PDF de la preliminar y formato "factura_sunat".

`renderizar_pdf` y `comprobar_diagramacion` eligen el dibujo según
`entrada.formato`:

- "preliminar_sunat" (por defecto): la pantalla PRELIMINAR DE FACTURA
  ELECTRÓNICA del portal SUNAT SOL, que es lo que los clientes están
  acostumbrados a recibir, con su estilo y ajustada a la hoja A4. Vive en
  `render_preliminar_sunat`.
- "factura_sunat": réplica de la REPRESENTACIÓN IMPRESA de la factura, el
  dibujo de este módulo (ver abajo).

Formato "factura_sunat": representación impresa de SEE-SOL (carta 612 x 792
pt, fuentes base 14 Helvetica, Helvetica-Bold y Helvetica-Oblique). Las
coordenadas, tamaños de letra, interlineados y recuadros se tomaron de dos
facturas reales del negocio y se respetan al punto. Lo único que cambia
frente al original:

- Recuadro superior derecho: "PRELIMINAR DE FACTURA" y "N° P-0001" en lugar
  de "FACTURA ELECTRONICA" y la serie-número oficial.
- Marca de agua diagonal "PRELIMINAR" en gris claro, detrás del contenido.
- Pie: aviso de que es un documento preliminar sin validez tributaria.

El diseño es de flujo, igual que el original: la tabla de ítems crece con el
largo de la descripción y todo lo de abajo se desplaza. Los textos largos se
ajustan por palabras (y después de un guion, como el original). Si los ítems
no entran en una página, la tabla continúa en las siguientes (cada página
repite la cabecera y el aviso) y los totales van en la última.

Las fuentes base 14 solo dibujan los caracteres de Latin-1: antes de medir o
dibujar, `texto_pdf` cambia comillas tipográficas, rayas, puntos suspensivos
y otros signos por su equivalente simple (si no, saldrían como "·").

Si la cabecera y los bloques del final no dejan sitio ni para una línea de
ítems (p. ej. una observación muy larga y decenas de cuotas), se lanza
`ErrorDiagramacion`. `comprobar_diagramacion` lo verifica sin dibujar el PDF,
para avisar antes de guardar o numerar nada.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import UTC, datetime

try:  # PyMuPDF >= 1.24 expone `pymupdf`; las versiones viejas solo `fitz`.
    import pymupdf
except ImportError:  # pragma: no cover
    import fitz as pymupdf  # type: ignore[no-redef]

from .calculo import calcular
from .formato import fecha_corta, monto_miles, monto_simple, numero_flexible
from .modelo import FORMATO_DEFECTO, FORMATOS_PDF, PreliminarCalculado, PreliminarEntrada
from .render_comun import ErrorDiagramacion, ancho, partir_lineas, texto_pdf
from .render_preliminar_sunat import comprobar as _comprobar_preliminar_sunat
from .render_preliminar_sunat import renderizar as _renderizar_preliminar_sunat

__all__ = [
    "TEXTO_PIE",
    "TITULO_DOCUMENTO",
    "ErrorDiagramacion",
    "comprobar_diagramacion",
    "formato_de",
    "partir_lineas",
    "renderizar_pdf",
    "texto_pdf",
]

ANCHO_PAGINA = 612.0
ALTO_PAGINA = 792.0
NEGRO = (0.0, 0.0, 0.0)
GRIS_MARCA = (0.86, 0.86, 0.86)

F_NORMAL = "helv"  # Helvetica
F_NEGRITA = "hebo"  # Helvetica-Bold
F_CURSIVA = "heit"  # Helvetica-Oblique

TITULO_DOCUMENTO = "PRELIMINAR DE FACTURA"
TEXTO_PIE = (
    "Documento preliminar para revisión y aprobación del cliente. No es un "
    "comprobante de pago ni tiene validez tributaria. La factura electrónica se "
    "emitirá en el Sistema de SUNAT."
)
MARCA_DE_AGUA = "PRELIMINAR"

# ─── Geometría (puntos PDF, origen arriba a la izquierda; "base" = línea base) ───

MARCO_X0, MARCO_X1, MARCO_Y0 = 11.9, 600.1, 26.8
LIMITE_INFERIOR = ALTO_PAGINA - MARCO_Y0  # el marco nunca baja de aquí

# Cabecera del emisor (izquierda)
CAB_X = 18.99
CAB_BASE_RAZON = 51.69
CAB_SALTO_PARRAFO = 11.33
CAB_INTERLINEA = 10.8
CAB_ANCHO_MAX = 375.0 - CAB_X
CAB_TAM = 9.0

# Recuadro del documento (derecha)
CAJA_DOC = (398.7, 40.9, 596.0, 80.0)
CAJA_DOC_GROSOR = 1.5
CAJA_DOC_BASES = (50.92, 62.94, 74.96)
CAJA_DOC_TAM = 9.75

# Separador y filas de datos del receptor
SEPARADOR_MIN = 91.9
SEPARADOR_TRAS_CABECERA = 6.76
SEPARADOR_X = (14.5, 597.5)
FILA_INICIO = 1.9
FILA_ALTO_MIN = 10.635
FILA_LINEA = 9.0
FILA_EXTRA = 0.94
FILA_BASE_ETIQUETA = 8.87
FILA_BASE_VALOR = 8.325
ETIQ_X, DOSP_X, VALOR_X = 18.99, 153.61, 159.24
VALOR_ANCHO_MAX = 290.0 - VALOR_X
ETIQ_TAM, VALOR_TAM = 8.25, 7.5
FORMA_PAGO_X = 446.3
FORMA_PAGO_BASE = 8.34

# Tabla de ítems
TABLA_SEPARACION = 4.845
TABLA_X = (14.1, 597.9)
TABLA_BASE_ENCABEZADO = 7.97
TABLA_LINEA_ENCABEZADO = 10.6
TABLA_BASE_PRIMERA = 18.65
TABLA_INTERLINEA = 9.0
TABLA_PIE = 4.15
TAM_TABLA = 7.5
# (x0, x1) de cada columna; la línea bajo el encabezado va por columna.
COL_CANTIDAD = (16.0, 116.4)
COL_UNIDAD = (117.9, 209.1)
COL_DESCRIPCION = (210.6, 415.6)
COL_VALOR = (417.1, 522.0)
COL_ICBPER = (523.5, 596.0)
PAD_IZQ = 0.78
PAD_DER = 0.7
DESC_ANCHO_MAX = COL_DESCRIPCION[1] - PAD_DER - (COL_DESCRIPCION[0] + PAD_IZQ)

# Totales (relativos al borde superior del recuadro de totales)
TOT_SEPARACION = 3.0
TOT_CAJA_X = (330.1, 595.6)
TOT_CAJA_ALTO = 130.9
TOT_VALOR_X = (459.7, 593.4)
TOT_ETIQ_FIN = 451.65
TOT_FILAS = (
    # etiqueta, tamaño etiqueta, base etiqueta, tamaño valor, base valor, caja (y0, y1)
    ("Sub Total Ventas", 7.5, 8.79, 7.5, 8.79, (2.3, 11.5)),
    ("Anticipos", 7.5, 20.23, 7.5, 20.23, (13.7, 22.9)),
    ("Descuentos", 7.5, 31.67, 7.5, 31.67, (25.2, 34.3)),
    ("Valor Venta", 7.5, 43.10, 7.5, 43.10, (36.6, 45.8)),
    ("ISC", 7.5, 54.54, 7.5, 54.54, (48.0, 57.2)),
    ("IGV", 7.5, 65.98, 7.5, 65.98, (59.5, 68.7)),
    ("ICBPER", 7.5, 78.11, 9.0, 78.49, (70.9, 81.5)),
    ("Otros Cargos", 7.5, 90.24, 7.5, 90.24, (83.7, 92.9)),
    ("Otros Tributos", 7.5, 101.68, 7.5, 101.68, (95.2, 104.4)),
    ("Monto de redondeo", 7.5, 113.12, 7.5, 113.12, (106.6, 115.8)),
    ("Importe Total", 9.0, 125.63, 9.0, 125.63, (118.0, 128.6)),
)
# Fin del texto del valor (el original deja un espacio final antes del borde).
TOT_VALOR_FIN = {7.5: 590.215, 9.0: 589.8}
TOT_DOSP_X = {7.5: 454.99, 9.0: 454.65}

# Bloque izquierdo de los totales (relativo al borde inferior de la tabla)
GRAT_BASE = 41.11
GRAT_ETIQ_X, GRAT_DOSP_X, GRAT_VALOR_X = 30.81, 198.39, 205.04
GRAT_CAJA = (203.9, 33.5, 325.6, 44.1)
SON_BASE = 78.61
SON_ANCHO_MAX = 326.0 - CAB_X

# Recuadros dobles (detracción y crédito)
BLOQUE_SEPARACION = 5.2
DOBLE_EXT_X = (16.4, 595.6)
DOBLE_INT_X = (18.6, 593.4)
DOBLE_MARGEN = 2.3
BLQ_X_ETIQ = 21.99
BLQ_INTERLINEA = 9.94
DET_BASE_TITULO = 11.03
DET_BASE_FILA1 = 20.97
DET_ALTO_INTERIOR = 53.4  # 2.3 -> 55.7
DET_X_VALOR = 155.52
DET_X_PORC_ETIQ, DET_X_PORC_VALOR = 236.24, 351.26
DET_X_MONTO_ETIQ, DET_X_MONTO_VALOR = 431.99, 513.78
DET_ANCHO_LEYENDA = DOBLE_INT_X[1] - 4.0 - DET_X_VALOR
CRE_BASE_TITULO = 11.02
CRE_DOSP_X, CRE_VALOR_X = 198.67, 224.3
CRE_INT1_FIN = 35.8
CRE_INT2_INICIO = 38.1
CRE_BASE_CUOTAS_ENC = 49.83
CRE_BASE_CUOTA1 = 59.77
CRE_INT2_PIE = 7.93
CRE_EXT_PIE = 2.2

# Tabla de cuotas: tres grupos "Nº Cuota / Fec. Venc. / Monto" con bordes
# invisibles. El ancho de cada grupo depende del monto más largo que contiene
# (reparto proporcional, como lo hace la representación de SUNAT).
CUO_X0, CUO_ANCHO = 18.6, 574.8
CUO_BASE_GRUPO = 62.9
CUO_DESPLAZ = (3.0, 3.6, 2.2)
CUO_FRACCION = (0.745, 0.736, 0.731)
CUO_X_NRO = (3.8, 2.03, 7.6)
CUO_X_FECHA = (39.4, 47.15, 46.93)
CUO_PAD_DER = 2.7

# Pie
PIE_SEPARACION = 3.0
PIE_X = (14.1, 597.9)
PIE_TAM = 12.0
PIE_BASE = 11.28
PIE_INTERLINEA = 14.4
PIE_FINAL = 5.12
PIE_ANCHO_MAX = 572.0
MARCO_PIE = 3.0


# Marca de agua: tamaño máximo, mínimo, giro y margen dentro del marco.
MARCA_TAM_MAX = 96.0
MARCA_TAM_MIN = 40.0
MARCA_GIRO = 38.0
MARCA_MARGEN = 8.0
MARCA_ALTO_MAYUSCULA = 0.72  # alto de las mayúsculas de Helvetica-Bold / tamaño


# ───────────────────────────── utilidades ─────────────────────────────

# `texto_pdf`, `partir_lineas` y las métricas viven en `render_comun` (las
# comparte el formato "preliminar_sunat"); aquí se usan con las base 14.
_ancho = ancho


class _Lienzo:
    """Atajos de dibujo sobre una página de PyMuPDF."""

    def __init__(self, pagina: pymupdf.Page) -> None:
        self.p = pagina

    def texto(self, x: float, base: float, s: str, fuente: str, tam: float,
              color: tuple[float, float, float] = NEGRO) -> None:
        if s:
            self.p.insert_text((x, base), texto_pdf(s), fontname=fuente, fontsize=tam,
                               color=color)

    def texto_der(self, x_fin: float, base: float, s: str, fuente: str, tam: float) -> None:
        self.texto(x_fin - _ancho(s, fuente, tam), base, s, fuente, tam)

    def texto_centro(self, x_centro: float, base: float, s: str, fuente: str, tam: float) -> None:
        self.texto(x_centro - _ancho(s, fuente, tam) / 2, base, s, fuente, tam)

    def linea(self, x0: float, y0: float, x1: float, y1: float, grosor: float = 0.75) -> None:
        self.p.draw_line((x0, y0), (x1, y1), color=NEGRO, width=grosor)

    def recuadro(self, x0: float, y0: float, x1: float, y1: float, grosor: float = 0.75) -> None:
        self.p.draw_rect(pymupdf.Rect(x0, y0, x1, y1), color=NEGRO, width=grosor)


# ───────────────────────────── bloques ─────────────────────────────


@dataclass
class _Fila:
    etiqueta: str
    lineas: list[str]
    fuente: str = F_NEGRITA
    dos_puntos_chico: bool = False

    @property
    def alto(self) -> float:
        return max(FILA_ALTO_MIN, len(self.lineas) * FILA_LINEA + FILA_EXTRA)


@dataclass
class _LineaItem:
    texto: str
    item: int  # índice del ítem
    primera: bool  # primera línea del ítem: lleva cantidad, unidad y valor


@dataclass
class _Plan:
    """Todo lo que se dibuja, ya partido en líneas y con alturas conocidas."""

    entrada: PreliminarEntrada
    calc: PreliminarCalculado
    cab_parrafos: list[list[str]]
    filas: list[_Fila]
    items: list[list[str]]
    son: list[str]
    leyenda: list[str]
    pie: list[str]
    grupos_cuotas: list[list[int]] = field(default_factory=list)


def _armar_plan(entrada: PreliminarEntrada, calc: PreliminarCalculado) -> _Plan:
    emisor, cliente = entrada.emisor, entrada.cliente

    cab: list[list[str]] = [partir_lineas(emisor.razon_social, F_NEGRITA, CAB_TAM, CAB_ANCHO_MAX)]
    if emisor.linea_direccion():
        cab.append(partir_lineas(emisor.linea_direccion(), F_NORMAL, CAB_TAM, CAB_ANCHO_MAX))
    if emisor.ubicacion(" - "):
        cab.append(partir_lineas(emisor.ubicacion(" - "), F_NORMAL, CAB_TAM, CAB_ANCHO_MAX))

    def valor(s: str, fuente: str = F_NEGRITA) -> list[str]:
        return partir_lineas(s, fuente, VALOR_TAM, VALOR_ANCHO_MAX)

    filas = [
        _Fila("Fecha de Emisión", [fecha_corta(entrada.fecha_emision)]),
        _Fila("Señor(es)", valor(cliente.razon_social)),
        _Fila("RUC", [cliente.ruc], dos_puntos_chico=True),
        _Fila("Dirección del Receptor de la factura", valor(cliente.direccion)),
        _Fila("Establecimiento del Emisor", valor(emisor.texto_establecimiento())),
        _Fila("Tipo de Moneda", ["SOLES"]),
        _Fila("Observación", valor(entrada.observacion or "", F_NORMAL), fuente=F_NORMAL),
    ]

    items = [
        partir_lineas(it.descripcion, F_NORMAL, TAM_TABLA, DESC_ANCHO_MAX) for it in calc.items
    ]
    son = partir_lineas(f"SON: {calc.total_en_letras}", F_NEGRITA, 9.0, SON_ANCHO_MAX)
    leyenda = (
        partir_lineas(calc.detraccion.leyenda, F_NORMAL, 7.5, DET_ANCHO_LEYENDA)
        if calc.detraccion else []
    )
    pie = partir_lineas(TEXTO_PIE, F_CURSIVA, PIE_TAM, PIE_ANCHO_MAX)

    # Cuotas repartidas en los tres grupos por filas: 1, 2, 3 en la primera fila.
    grupos: list[list[int]] = [[], [], []]
    for i in range(len(calc.cuotas)):
        grupos[i % 3].append(i)

    return _Plan(entrada, calc, cab, filas, items, son, leyenda, pie, grupos)


# ─── alturas ───


def _alto_pie(plan: _Plan) -> float:
    return PIE_BASE + (len(plan.pie) - 1) * PIE_INTERLINEA + PIE_FINAL


def _alto_detraccion(plan: _Plan) -> float:
    if plan.calc.detraccion is None:
        return 0.0
    extra = (max(1, len(plan.leyenda)) - 1) * BLQ_INTERLINEA
    return BLOQUE_SEPARACION + DOBLE_MARGEN + DET_ALTO_INTERIOR + extra + DOBLE_MARGEN


def _filas_cuotas(plan: _Plan) -> int:
    return max(1, max((len(g) for g in plan.grupos_cuotas), default=0))


def _alto_credito(plan: _Plan) -> float:
    if plan.calc.forma_pago != "credito":
        return 0.0
    filas = _filas_cuotas(plan)
    return (
        BLOQUE_SEPARACION + CRE_BASE_CUOTA1 + (filas - 1) * BLQ_INTERLINEA
        + CRE_INT2_PIE + CRE_EXT_PIE
    )


def _cola_final(plan: _Plan) -> float:
    """Alto de todo lo que va debajo de la tabla en la última página."""
    return (
        TOT_SEPARACION + TOT_CAJA_ALTO + _alto_detraccion(plan) + _alto_credito(plan)
        + PIE_SEPARACION + _alto_pie(plan) + MARCO_PIE
    )


def _cola_intermedia(plan: _Plan) -> float:
    return PIE_SEPARACION + _alto_pie(plan) + MARCO_PIE


def _capacidad(tabla_y: float, cola: float) -> int:
    """Cuántas líneas de ítems entran en la página."""
    return math.floor((LIMITE_INFERIOR - cola - tabla_y - (TABLA_PIE + TABLA_BASE_PRIMERA
                                                           - TABLA_INTERLINEA)) / TABLA_INTERLINEA)


def _repartir_paginas(plan: _Plan, tabla_y: float) -> list[list[_LineaItem]]:
    """Reparte las líneas de los ítems en páginas (los ítems enteros si se puede)."""
    pendientes: list[list[_LineaItem]] = [
        [_LineaItem(t, i, j == 0) for j, t in enumerate(lineas)]
        for i, lineas in enumerate(plan.items)
    ]
    cap_final = _capacidad(tabla_y, _cola_final(plan))
    cap_intermedia = _capacidad(tabla_y, _cola_intermedia(plan))
    if cap_final < 1 or cap_intermedia < 2:
        raise ErrorDiagramacion(
            "el contenido no entra en la hoja: acorta la observación o las direcciones, "
            "o usa menos cuotas"
        )

    paginas: list[list[_LineaItem]] = []
    while pendientes:
        total = sum(len(b) for b in pendientes)
        if total <= cap_final:
            paginas.append([ln for b in pendientes for ln in b])
            break
        presupuesto = min(cap_intermedia, total - 1)
        pagina: list[_LineaItem] = []
        while pendientes and len(pagina) + len(pendientes[0]) <= presupuesto:
            pagina.extend(pendientes.pop(0))
        if not pagina:  # un ítem que no entra solo: se parte entre páginas
            bloque = pendientes[0]
            pagina, pendientes[0] = bloque[:presupuesto], bloque[presupuesto:]
        paginas.append(pagina)
    return paginas


# ─── dibujo ───


def tam_marca_de_agua(alto_marco: float) -> float:
    """Tamaño de letra para que la marca girada quepa dentro del marco.

    El texto girado ocupa `ancho*sen + alto*cos` de alto y `ancho*cos + alto*sen`
    de ancho, y ambos crecen con el tamaño. En una preliminar corta (contado y
    sin detracción) el marco es bajo y la marca se achica; nunca baja de
    `MARCA_TAM_MIN`.
    """
    rad = math.radians(MARCA_GIRO)
    ancho_1 = _ancho(MARCA_DE_AGUA, F_NEGRITA, 1.0)
    alto_girado_1 = ancho_1 * math.sin(rad) + MARCA_ALTO_MAYUSCULA * math.cos(rad)
    ancho_girado_1 = ancho_1 * math.cos(rad) + MARCA_ALTO_MAYUSCULA * math.sin(rad)
    disponible_alto = alto_marco - 2 * MARCA_MARGEN
    disponible_ancho = (MARCO_X1 - MARCO_X0) - 2 * MARCA_MARGEN
    tam = min(MARCA_TAM_MAX, disponible_alto / alto_girado_1,
              disponible_ancho / ancho_girado_1)
    return max(MARCA_TAM_MIN, tam)


def _dibujar_marca_de_agua(lz: _Lienzo, centro_y: float, alto_marco: float) -> None:
    tam = tam_marca_de_agua(alto_marco)
    ancho = _ancho(MARCA_DE_AGUA, F_NEGRITA, tam)
    centro = pymupdf.Point(ANCHO_PAGINA / 2, centro_y)
    # Línea base a media altura de las mayúsculas: el texto queda centrado.
    inicio = pymupdf.Point(centro.x - ancho / 2, centro.y + tam * MARCA_ALTO_MAYUSCULA / 2)
    giro = pymupdf.Matrix(MARCA_GIRO)
    lz.p.insert_text(
        inicio, MARCA_DE_AGUA, fontname=F_NEGRITA, fontsize=tam, color=GRIS_MARCA,
        morph=(centro, giro),
    )


def _dibujar_cabecera(lz: _Lienzo, plan: _Plan) -> float:
    """Emisor, recuadro del documento y filas del receptor. Devuelve el y de la tabla."""
    calc, entrada = plan.calc, plan.entrada

    base = CAB_BASE_RAZON
    for n, parrafo in enumerate(plan.cab_parrafos):
        if n > 0:
            base += CAB_SALTO_PARRAFO
        fuente = F_NEGRITA if n == 0 else F_NORMAL
        for k, linea in enumerate(parrafo):
            if k > 0:
                base += CAB_INTERLINEA
            lz.texto(CAB_X, base, linea, fuente, CAB_TAM)

    x0, y0, x1, y1 = CAJA_DOC
    lz.recuadro(x0, y0, x1, y1, CAJA_DOC_GROSOR)
    centro = (x0 + x1) / 2
    # Como en el original, el RUC y el número se centran con un espacio final.
    for texto, b in zip(
        (TITULO_DOCUMENTO, f"RUC: {entrada.emisor.ruc} ", f"N° {calc.numero_texto} "),
        CAJA_DOC_BASES,
        strict=True,
    ):
        lz.texto_centro(centro, b, texto, F_NEGRITA, CAJA_DOC_TAM)

    separador = max(SEPARADOR_MIN, base + SEPARADOR_TRAS_CABECERA)
    lz.linea(SEPARADOR_X[0], separador, SEPARADOR_X[1], separador)

    arriba = separador + FILA_INICIO
    forma = "Crédito" if calc.forma_pago == "credito" else "Contado"
    lz.texto(FORMA_PAGO_X, arriba + FORMA_PAGO_BASE, f"Forma de pago: {forma}", F_NORMAL, 7.5)

    for fila in plan.filas:
        alto = fila.alto
        base_etiqueta = arriba + (alto - FILA_ALTO_MIN) / 2 + FILA_BASE_ETIQUETA
        lz.texto(ETIQ_X, base_etiqueta, fila.etiqueta, F_NORMAL, ETIQ_TAM)
        alto_valor = len(fila.lineas) * FILA_LINEA + FILA_EXTRA
        base_valor = arriba + (alto - alto_valor) / 2 + FILA_BASE_VALOR
        if fila.dos_puntos_chico:
            lz.texto(DOSP_X, base_valor, ":", F_NORMAL, VALOR_TAM)
        else:
            lz.texto(DOSP_X, base_etiqueta, ":", F_NORMAL, ETIQ_TAM)
        for k, linea in enumerate(fila.lineas):
            lz.texto(VALOR_X, base_valor + k * FILA_LINEA, linea, fila.fuente, VALOR_TAM)
        arriba += alto
    return arriba + TABLA_SEPARACION


def _dibujar_tabla(lz: _Lienzo, plan: _Plan, y: float, lineas: list[_LineaItem]) -> float:
    """Tabla de ítems desde `y`; devuelve su borde inferior."""
    base_enc = y + TABLA_BASE_ENCABEZADO
    for (x0, x1), titulo, alineado in (
        (COL_CANTIDAD, "Cantidad", "c"),
        (COL_UNIDAD, "Unidad Medida", "c"),
        (COL_DESCRIPCION, "Descripción", "i"),
        (COL_VALOR, "Valor Unitario", "c"),
        (COL_ICBPER, "ICBPER", "c"),
    ):
        if alineado == "c":
            lz.texto_centro((x0 + x1) / 2, base_enc, titulo, F_NEGRITA, TAM_TABLA)
        else:
            lz.texto(x0 + PAD_IZQ, base_enc, titulo, F_NEGRITA, TAM_TABLA)
        lz.linea(x0, y + TABLA_LINEA_ENCABEZADO, x1, y + TABLA_LINEA_ENCABEZADO)

    base = y + TABLA_BASE_PRIMERA
    for k, ln in enumerate(lineas):
        b = base + k * TABLA_INTERLINEA
        if ln.primera:
            it = plan.calc.items[ln.item]
            lz.texto_der(COL_CANTIDAD[1] - 0.8, b, numero_flexible(it.cantidad),
                         F_NORMAL, TAM_TABLA)
            lz.texto_centro(sum(COL_UNIDAD) / 2, b, it.unidad, F_NORMAL, TAM_TABLA)
            lz.texto_der(COL_VALOR[1] - PAD_DER, b, numero_flexible(it.valor_unitario),
                         F_NORMAL, TAM_TABLA)
            lz.texto_der(COL_ICBPER[1] - PAD_DER, b, "0.00", F_NORMAL, TAM_TABLA)
        lz.texto(COL_DESCRIPCION[0] + PAD_IZQ, b, ln.texto, F_NORMAL, TAM_TABLA)

    abajo = base + (max(1, len(lineas)) - 1) * TABLA_INTERLINEA + TABLA_PIE
    lz.recuadro(TABLA_X[0], y, TABLA_X[1], abajo)
    return abajo


def _dibujar_totales(lz: _Lienzo, plan: _Plan, tabla_abajo: float) -> float:
    calc = plan.calc
    arriba = tabla_abajo + TOT_SEPARACION
    valores = (
        calc.sub_total_ventas, calc.anticipos, calc.descuentos, calc.valor_venta, calc.isc,
        calc.igv, calc.icbper, calc.otros_cargos, calc.otros_tributos, calc.monto_redondeo,
        calc.importe_total,
    )
    for (etiqueta, t_et, b_et, t_val, b_val, (c0, c1)), valor in zip(
        TOT_FILAS, valores, strict=True
    ):
        lz.texto_der(TOT_ETIQ_FIN, arriba + b_et, etiqueta, F_NORMAL, t_et)
        lz.texto(TOT_DOSP_X[t_et], arriba + b_et, ":", F_NORMAL, t_et)
        lz.recuadro(TOT_VALOR_X[0], arriba + c0, TOT_VALOR_X[1], arriba + c1)
        lz.texto_der(TOT_VALOR_FIN[t_val], arriba + b_val, f"S/ {monto_miles(valor)}",
                     F_NORMAL, t_val)
    abajo = arriba + TOT_CAJA_ALTO
    lz.recuadro(TOT_CAJA_X[0], arriba, TOT_CAJA_X[1], abajo)

    # Bloque izquierdo: operaciones gratuitas y monto en letras.
    b = tabla_abajo + GRAT_BASE
    lz.texto(GRAT_ETIQ_X, b, "Valor de Venta de Operaciones Gratuitas", F_NORMAL, 9.0)
    lz.texto(GRAT_DOSP_X, b, ":", F_NORMAL, 9.0)
    lz.texto(GRAT_VALOR_X, b, f"S/ {monto_miles(calc.valor_venta_gratuitas)}", F_NORMAL, 9.0)
    gx0, gy0, gx1, gy1 = GRAT_CAJA
    lz.recuadro(gx0, tabla_abajo + gy0, gx1, tabla_abajo + gy1)
    for k, linea in enumerate(plan.son):
        lz.texto(CAB_X, tabla_abajo + SON_BASE + k * CAB_INTERLINEA, linea, F_NEGRITA, 9.0)
    return abajo


def _recuadro_doble(lz: _Lienzo, arriba: float, abajo: float) -> None:
    lz.recuadro(DOBLE_EXT_X[0], arriba, DOBLE_EXT_X[1], abajo)
    lz.recuadro(DOBLE_INT_X[0], arriba + DOBLE_MARGEN, DOBLE_INT_X[1], abajo - DOBLE_MARGEN)


def _dibujar_detraccion(lz: _Lienzo, plan: _Plan, previo: float) -> float:
    det = plan.calc.detraccion
    if det is None:
        return previo
    arriba = previo + BLOQUE_SEPARACION
    abajo = previo + _alto_detraccion(plan)
    _recuadro_doble(lz, arriba, abajo)

    lz.texto(BLQ_X_ETIQ, arriba + DET_BASE_TITULO, "Información de la detracción", F_NEGRITA, 7.5)
    b = arriba + DET_BASE_FILA1
    lz.texto(BLQ_X_ETIQ, b, "Leyenda:", F_NORMAL, 7.5)
    for k, linea in enumerate(plan.leyenda or [""]):
        if k > 0:
            b += BLQ_INTERLINEA
        lz.texto(DET_X_VALOR, b, linea, F_NORMAL, 7.5)
    b += BLQ_INTERLINEA
    lz.texto(BLQ_X_ETIQ, b, "Bien o Servicio:", F_NORMAL, 7.5)
    lz.texto(DET_X_VALOR, b, f"{det.codigo_bien_servicio}  {det.bien_servicio}", F_NORMAL, 7.5)
    b += BLQ_INTERLINEA
    lz.texto(BLQ_X_ETIQ, b, "Medio de pago:", F_NORMAL, 7.5)
    lz.texto(DET_X_VALOR, b, f"{det.codigo_medio_pago}  {det.medio_pago}", F_NORMAL, 7.5)
    b += BLQ_INTERLINEA
    lz.texto(BLQ_X_ETIQ, b, "Nro. Cta. Banco de la Nación:", F_NORMAL, 7.5)
    # La cuenta tiene 11 dígitos (lo valida el modelo): entra en su casilla.
    lz.texto(DET_X_VALOR, b, det.cuenta_banco_nacion or "", F_NORMAL, 7.5)
    lz.texto(DET_X_PORC_ETIQ, b, "Porcentaje de detracción:", F_NORMAL, 7.5)
    lz.texto(DET_X_PORC_VALOR, b, monto_simple(det.porcentaje), F_NORMAL, 7.5)
    lz.texto(DET_X_MONTO_ETIQ, b, "Monto detracción:", F_NORMAL, 7.5)
    lz.texto(DET_X_MONTO_VALOR, b, f"S/ {monto_simple(det.monto)}", F_NORMAL, 7.5)
    return abajo


def _dibujar_credito(lz: _Lienzo, plan: _Plan, previo: float) -> float:
    calc = plan.calc
    if calc.forma_pago != "credito":
        return previo
    arriba = previo + BLOQUE_SEPARACION
    abajo = previo + _alto_credito(plan)
    lz.recuadro(DOBLE_EXT_X[0], arriba, DOBLE_EXT_X[1], abajo)
    lz.recuadro(DOBLE_INT_X[0], arriba + DOBLE_MARGEN, DOBLE_INT_X[1], arriba + CRE_INT1_FIN)
    lz.recuadro(DOBLE_INT_X[0], arriba + CRE_INT2_INICIO, DOBLE_INT_X[1], abajo - CRE_EXT_PIE)

    b = arriba + CRE_BASE_TITULO
    lz.texto(BLQ_X_ETIQ, b, "Información del crédito", F_NEGRITA, 7.5)
    lz.texto(CRE_DOSP_X, b, ":", F_NORMAL, 7.5)
    b += BLQ_INTERLINEA
    lz.texto(BLQ_X_ETIQ, b, "Monto neto pendiente de pago", F_NORMAL, 7.5)
    lz.texto(CRE_DOSP_X, b, ":", F_NORMAL, 7.5)
    lz.texto(CRE_VALOR_X, b, f"S/ {monto_miles(calc.monto_neto_pendiente)}", F_NORMAL, 7.5)
    b += BLQ_INTERLINEA
    lz.texto(BLQ_X_ETIQ, b, "Total de Cuotas", F_NORMAL, 7.5)
    lz.texto(CRE_DOSP_X, b, ":", F_NORMAL, 7.5)
    lz.texto(CRE_VALOR_X, b, str(len(calc.cuotas)), F_NORMAL, 7.5)

    # Tabla de cuotas (tres grupos).
    ancho_monto = _ancho("Monto", F_NEGRITA, 7.5)
    contenidos = []
    for grupo in plan.grupos_cuotas:
        anchos = [_ancho(monto_miles(calc.cuotas[i].monto), F_NORMAL, 7.5) for i in grupo]
        contenidos.append(CUO_BASE_GRUPO + max([ancho_monto, *anchos]))
    suma = sum(contenidos)
    x_col = CUO_X0
    b_enc = arriba + CRE_BASE_CUOTAS_ENC
    for g, grupo in enumerate(plan.grupos_cuotas):
        ancho_col = CUO_ANCHO * contenidos[g] / suma
        x0 = x_col + CUO_DESPLAZ[g]
        x1 = x0 + ancho_col * CUO_FRACCION[g]
        x_nro, x_fecha = x0 + CUO_X_NRO[g], x0 + CUO_X_FECHA[g]
        centro_nro = x_nro + _ancho("Nº Cuota", F_NEGRITA, 7.5) / 2
        lz.texto(x_nro, b_enc, "Nº Cuota", F_NEGRITA, 7.5)
        lz.texto(x_fecha, b_enc, "Fec. Venc.", F_NEGRITA, 7.5)
        lz.texto_der(x1 - CUO_PAD_DER, b_enc, "Monto", F_NEGRITA, 7.5)
        for fila, i in enumerate(grupo):
            cuota = calc.cuotas[i]
            bc = arriba + CRE_BASE_CUOTA1 + fila * BLQ_INTERLINEA
            lz.texto_centro(centro_nro, bc, str(cuota.numero), F_NORMAL, 7.5)
            lz.texto(x_fecha, bc, fecha_corta(cuota.fecha_vencimiento), F_NORMAL, 7.5)
            lz.texto_der(x1 - CUO_PAD_DER, bc, monto_miles(cuota.monto), F_NORMAL, 7.5)
        x_col += ancho_col
    return abajo


def _dibujar_pie(lz: _Lienzo, plan: _Plan, previo: float) -> float:
    arriba = previo + PIE_SEPARACION
    centro = (PIE_X[0] + PIE_X[1]) / 2
    for k, linea in enumerate(plan.pie):
        lz.texto_centro(centro, arriba + PIE_BASE + k * PIE_INTERLINEA, linea, F_CURSIVA, PIE_TAM)
    abajo = arriba + _alto_pie(plan)
    lz.recuadro(PIE_X[0], arriba, PIE_X[1], abajo)
    return abajo


# ───────────────────────────── API pública ─────────────────────────────


def _diagramar(
    doc: pymupdf.Document, entrada: PreliminarEntrada, calc: PreliminarCalculado
) -> tuple[_Plan, float, list[list[_LineaItem]]]:
    """Arma el plan y reparte los ítems en páginas (sin dibujar el PDF final)."""
    plan = _armar_plan(entrada, calc)
    # Primera pasada en una página de prueba para saber dónde empieza la tabla.
    prueba = doc.new_page(width=ANCHO_PAGINA, height=ALTO_PAGINA)
    tabla_y = _dibujar_cabecera(_Lienzo(prueba), plan)
    doc.delete_page(-1)
    return plan, tabla_y, _repartir_paginas(plan, tabla_y)


def _comprobar_factura_sunat(entrada: PreliminarEntrada, calc: PreliminarCalculado) -> int:
    doc = pymupdf.open()
    try:
        return len(_diagramar(doc, entrada, calc)[2])
    finally:
        doc.close()


def _renderizar_factura_sunat(entrada: PreliminarEntrada, calc: PreliminarCalculado) -> bytes:
    doc = pymupdf.open()
    try:
        plan, tabla_y, paginas = _diagramar(doc, entrada, calc)
    except ErrorDiagramacion:
        doc.close()
        raise

    total = len(paginas)
    for n, lineas in enumerate(paginas, start=1):
        pagina = doc.new_page(width=ANCHO_PAGINA, height=ALTO_PAGINA)
        lz = _Lienzo(pagina)
        ultima = n == total
        # Alto final del marco para centrar la marca de agua detrás del contenido.
        n_lineas = max(1, len(lineas))
        tabla_abajo = tabla_y + TABLA_BASE_PRIMERA + (n_lineas - 1) * TABLA_INTERLINEA + TABLA_PIE
        cola = _cola_final(plan) if ultima else _cola_intermedia(plan)
        marco_abajo = tabla_abajo + cola
        _dibujar_marca_de_agua(lz, (MARCO_Y0 + marco_abajo) / 2, marco_abajo - MARCO_Y0)

        _dibujar_cabecera(lz, plan)
        y = _dibujar_tabla(lz, plan, tabla_y, lineas)
        if ultima:
            y = _dibujar_totales(lz, plan, y)
            y = _dibujar_detraccion(lz, plan, y)
            y = _dibujar_credito(lz, plan, y)
        y = _dibujar_pie(lz, plan, y)
        lz.recuadro(MARCO_X0, MARCO_Y0, MARCO_X1, y + MARCO_PIE)
        if total > 1:
            lz.texto_centro(ANCHO_PAGINA / 2, y + MARCO_PIE + 12.0, f"Página {n} de {total}",
                            F_NORMAL, 7.5)

    ahora = datetime.now(UTC).strftime("D:%Y%m%d%H%M%SZ")
    doc.set_metadata({
        "title": f"{TITULO_DOCUMENTO} {calc.numero_texto}",
        "subject": f"{entrada.cliente.razon_social} - {fecha_corta(entrada.fecha_emision)}",
        "creator": "BovApp - generador de preliminares",
        "producer": "BovApp",
        "creationDate": ahora,
        "modDate": ahora,
    })
    datos = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return datos


def formato_de(entrada: PreliminarEntrada, formato: str | None = None) -> str:
    """Formato con que se dibuja: `formato` si se pasa; si no, el de la entrada.

    Si la entrada no trae el campo `formato`, se usa "preliminar_sunat".
    """
    elegido = formato or getattr(entrada, "formato", None) or FORMATO_DEFECTO
    if elegido not in FORMATOS_PDF:
        raise ValueError(
            f"formato de preliminar desconocido: {elegido!r} (usa {' o '.join(FORMATOS_PDF)})"
        )
    return elegido


def comprobar_diagramacion(
    entrada: PreliminarEntrada,
    calculado: PreliminarCalculado | None = None,
    formato: str | None = None,
) -> int:
    """Verifica que la preliminar entra en el formato y devuelve cuántas páginas tendrá.

    Lanza `ErrorDiagramacion` si no entra. Es mucho más rápido que dibujarla.
    `formato` reemplaza al de la entrada (ver `formato_de`).
    """
    calc = calculado or calcular(entrada)
    if formato_de(entrada, formato) == "factura_sunat":
        return _comprobar_factura_sunat(entrada, calc)
    return _comprobar_preliminar_sunat(entrada, calc)


def renderizar_pdf(
    entrada: PreliminarEntrada,
    calculado: PreliminarCalculado | None = None,
    formato: str | None = None,
) -> bytes:
    """Devuelve los bytes del PDF de la preliminar.

    Si no se pasa `calculado`, se calcula aquí (`calculo.calcular`). El dibujo
    sigue `entrada.formato` ("preliminar_sunat" por defecto); `formato` lo
    reemplaza. Lanza `ErrorDiagramacion` si el contenido no entra en el formato.
    """
    calc = calculado or calcular(entrada)
    if formato_de(entrada, formato) == "factura_sunat":
        return _renderizar_factura_sunat(entrada, calc)
    return _renderizar_preliminar_sunat(entrada, calc)
