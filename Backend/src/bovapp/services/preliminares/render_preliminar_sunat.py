"""Formato "preliminar_sunat": la PRELIMINAR DE FACTURA ELECTRÓNICA de SUNAT SOL, en A4.

Es lo que los clientes reciben como preliminar: la pantalla de confirmación
del portal SUNAT SOL (antes de pulsar "Emitir"). Se respeta su estilo, medido
sobre preliminares reales del negocio: los mismos bloques en el mismo orden,
los colores, los bordes "inset", las fuentes, las cajas de totales tipo campo
de formulario, las tablas de cuotas en tres grupos, la barra de título y el
recuadro FACTURA ELECTRONICA / RUC. No se copia su tamaño: impresa con Ctrl+P,
Chrome la dejaba al 86 % (1 px CSS = 0.645 pt, letras de 6.45 pt) y ocupaba
solo la parte de arriba de la hoja. Aquí se ajusta a la hoja A4:

- Márgenes de 1 cm; el marco azul usa todo el ancho que queda.
- Lo vertical (letras, interlíneas, altos, rellenos y grosores) se escribe en
  px CSS del portal y se agranda por una escala: 1 px = PX = 0.645 * escala pt.
  Con ESCALA = 1.28 la letra base pasa de 6.45 a 8.26 pt y la preliminar
  habitual (un ítem, crédito con una cuota y detracción) llena la hoja en una
  página: el marco termina unos 50 pt antes del borde inferior.
- Si con ESCALA la preliminar ocupa más hojas que con la letra de la impresión
  original (escala 1.0), se dibuja con la mayor de las ESCALAS que no agrega
  hojas: con más contenido que lo habitual (varios ítems, una descripción o una
  observación largas, muchas cuotas) sigue en las mismas hojas que antes, con
  la letra algo más chica.
- Lo horizontal no se agranda igual (el ancho ya era casi el de la hoja): las
  posiciones x salen de los márgenes y del ancho real de los textos a la letra
  de la escala (columna de etiquetas, valores, columnas de ítems, cajas de
  totales, fila de la detracción y tablas de cuotas), para que nada choque.

Las medidas de una escala están en `Geometria` (ver `geometria`). Todas van en
puntos PDF con origen ARRIBA a la izquierda.

Fuentes (libres, nada propietario):

- Verdana -> Bitstream Vera Sans / Bold (empaquetadas en `fuentes/`, con su
  licencia; misma métrica que DejaVu Sans, un 1.6 % más angostas).
- Arial (tabla de ítems) -> Helvetica / Helvetica-Bold base 14 (mismas anchuras).
- Consolas-Bold (Señor(es)) -> Courier-Bold base 14 del mismo ancho.

Diferencias con la pantalla de SUNAT, a propósito:

- No se dibujan los botones Retroceder / Emitir / Cerrar y el marco azul
  cierra poco después de la última sección.
- El correlativo interno (P-0001) NO se imprime: va en los metadatos del PDF
  (título, asunto y palabras clave) y en el nombre del archivo.
- Lo que en la web queda oculto o con barra de desplazamiento aquí crece: la
  caja de ítems tiene un alto mínimo pero se agranda si los ítems no entran
  (y todo lo de abajo se desplaza); la razón social del cliente y la
  observación ocupan los renglones que hagan falta. Las columnas Cantidad y
  Valor Unitario se ensanchan si un número no entra: nunca se parte.
- En la última página, si los bloques del final no entran por poco, la caja
  de ítems cede su espacio vacío (hasta quedar justa a su contenido) antes
  de pasarlos a otra hoja.
- Contado: sin crédito ni cuotas. Sin detracción: sin ese bloque. Las
  secciones siguientes suben.
- Si los ítems no entran en la hoja, continúan en las páginas siguientes
  (cada una repite la barra de título y el emisor); los totales, la
  detracción y el crédito van al final.

No lleva "SON: ... SOLES", "Valor de Venta de Operaciones Gratuitas", marca de
agua ni pie de aviso: el título ya dice PRELIMINAR, igual que en SUNAT.
"""
from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import cache
from typing import NamedTuple

try:  # PyMuPDF >= 1.24 expone `pymupdf`; las versiones viejas solo `fitz`.
    import pymupdf
except ImportError:  # pragma: no cover
    import fitz as pymupdf  # type: ignore[no-redef]

from .formato import fecha_corta, monto_miles, monto_simple, numero_flexible
from .modelo import PreliminarCalculado, PreliminarEntrada
from .render_comun import (
    FUENTES_TTF,
    ErrorDiagramacion,
    ancho,
    bytes_fuente,
    partir_lineas,
    texto_pdf,
)

# ───────────────────────────── hoja, escala y fuentes ─────────────────────────────

ANCHO_PAGINA, ALTO_PAGINA = 595.0, 842.0  # A4
MARGEN = 28.35  # 1 cm a los lados, arriba y abajo
ESCALA = 1.28  # cuánto más grande que la impresión de Chrome al 86 %
# Escalas que se prueban, de mayor a menor; la última es la de la impresión de
# Chrome. Se usa la mayor con la que la preliminar ocupa el mínimo de hojas.
ESCALAS = (ESCALA, 1.24, 1.20, 1.16, 1.12, 1.08, 1.04, 1.0)

F_VERDANA = "vera"  # Bitstream Vera Sans
F_VERDANA_NEGRITA = "verabd"  # Bitstream Vera Sans Bold
F_ARIAL = "helv"  # Helvetica
F_ARIAL_NEGRITA = "hebo"  # Helvetica-Bold
F_MONO = "cobo"  # Courier-Bold


def _rgb(hexa: str) -> tuple[float, float, float]:
    hexa = hexa.lstrip("#")
    r, g, b = (int(hexa[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return (r, g, b)


NEGRO = (0.0, 0.0, 0.0)
BLANCO = (1.0, 1.0, 1.0)
C_MARCO = _rgb("#4682B4")
C_INSET_OSCURO = _rgb("#9A9A9A")  # borde de sección, arriba e izquierda
C_INSET_CLARO = _rgb("#EEEEEE")  # borde de sección, abajo y derecha
C_CAJA_DOC = _rgb("#99BBE8")
C_INPUT_BORDE = _rgb("#D5D5D5")
C_INPUT_BORDE_INF = _rgb("#BDBDBD")
C_INPUT_TEXTO = _rgb("#676767")
C_MONO_TEXTO = _rgb("#2C2C2C")
C_ENC_SEPARADOR = _rgb("#ACA899")
C_ENC_LINEA = _rgb("#919191")
C_FILA_PUNTEADA = _rgb("#D5CDB5")

TITULO_DOCUMENTO = "PRELIMINAR DE FACTURA ELECTRÓNICA"
TITULO_METADATOS = "Preliminar de factura"

# Textos fijos de los bloques (no dependen de la escala).
ETIQUETAS_RECEPTOR = (
    ("Fecha de", "Emisión"),
    ("Señor(es)",),
    ("RUC",),
    ("Dirección del", "Receptor de la", "factura"),
    ("Establecimiento", "del Emisor"),
    ("Tipo de", "Moneda"),
    ("Observación",),
)
NOMBRE_MONEDA = {"PEN": "SOLES"}
FORMAS_PAGO = {True: "Forma de pago : Crédito", False: "Forma de pago : Contado"}
ENCABEZADOS_ITEMS = ("Cantidad", "Unidad Medida", "Descripción", "Valor Unitario", "ICBPER")
ALINEACION_ITEMS = ("c", "c", "i", "d", "c")  # centrada, izquierda o derecha
ITEM_CENTRADO_PX = 5.5  # media interlínea en px para centrar las celdas
ETIQUETAS_TOTALES = (
    "Sub Total Ventas", "Anticipos", "Descuentos", "Valor Venta", "ISC", "IGV",
    "ICBPER", "Otros Cargos", "Otros Tributos", "Monto de Redondeo", "Importe Total",
)
ETIQUETAS_DETRACCION = ("Leyenda:", "Bien o Servicio:", "Medio Pago:",
                        "Nro. Cta. Banco de la Nación:")
ENCABEZADOS_CUOTAS = ("Nº Cuota", "Fec. Venc.", "Monto")
CUO_HOLGURA = 0.15  # cuánto se agranda cada tabla de cuotas (ver Geometria)


def _ancho_max(textos: Iterable[str], tam: float, fuente: str = F_VERDANA) -> float:
    return max(ancho(t, fuente, tam) for t in textos)


class Columna(NamedTuple):
    x0: float
    x1: float  # incluye el borde punteado derecho (el último px)
    alineacion: str  # "c" centrada, "i" izquierda, "d" derecha
    ancla: float  # x del centro, del inicio o del fin del texto
    ancho: float  # ancho de ajuste de línea


# ───────────────────────────── geometría ─────────────────────────────


class Geometria:
    """Las medidas del formato con una escala (ver ESCALA y ESCALAS), en puntos.

    Altos, rellenos y separaciones van en px del portal (n * PX); las x salen
    de los márgenes y del ancho de los textos a la letra de esa escala. Se
    obtiene con `geometria(escala)`.
    """

    def __init__(self, escala: float) -> None:
        self.ESCALA = escala
        px = self.PX = 0.645 * escala  # 1 px CSS del portal, en puntos

        self.T_TEXTO = 10 * px  # Verdana de 10 px (8.26 pt con ESCALA)
        self.T_TITULO = 13 * px
        self.T_TOTAL = 12 * px
        # Consolas-Bold de 11 px (0.55 em por carácter) -> Courier-Bold (0.6 em) del mismo
        # ancho.
        self.T_MONO = 11 * px * 0.55 / 0.6

        # Marco azul (trazo de 1 px; se da su línea central) y ancho común de las secciones.
        self.MARCO_X = (MARGEN + px / 2, ANCHO_PAGINA - MARGEN - px / 2)
        self.MARCO_Y0 = MARGEN + px / 2
        self.LIMITE_INFERIOR = ALTO_PAGINA - self.MARCO_Y0  # el marco nunca baja de aquí
        # De la línea del marco a las secciones (arriba, a los lados y abajo).
        self.MARCO_HOLGURA = 5.5 * px
        self.SEC_X = (self.MARCO_X[0] + self.MARCO_HOLGURA, self.MARCO_X[1] - self.MARCO_HOLGURA)
        self.TEXTO_X = self.SEC_X[0] + 7.5 * px  # sangría del emisor, el receptor y la detracción

        self.SEP_SECCIONES = 4 * px  # entre título, emisor, receptor, ítems y totales
        self.SEP_TRAS_TOTALES = 11 * px
        self.SEP_ENTRE_BLOQUES = 15 * px  # de la detracción al crédito
        self.SEP_CUOTAS = 2 * px  # del crédito a las cuotas

        # Filas de texto Verdana de 10 px: línea de 12 px y 2 px arriba y abajo.
        self.LINEA = 12 * px
        self.PAD_FILA = 2 * px
        self.ASCENSO = 9.975 * px  # del borde superior de la línea a la base
        # Del borde de la sección a la primera fila y de la última al borde.
        self.PAD_SECCION = 6 * px

        # 1) Barra de título
        arriba = self.MARCO_Y0 + self.MARCO_HOLGURA
        self.TITULO_Y = (arriba, arriba + 20 * px)
        self.TITULO_BASE = arriba + 15 * px
        self.TITULO_CENTRO = (self.SEC_X[0] + self.SEC_X[1]) / 2

        # 2) Emisor y recuadro del documento (a 5 px del borde derecho; en el portal
        # medía 209 px, aquí 200 px para dejarle algo más de ancho a la dirección).
        self.EMISOR_Y0 = self.TITULO_Y[1] + self.SEP_SECCIONES
        self.CAJA_DOC_X = (self.SEC_X[1] - 205 * px, self.SEC_X[1] - 5 * px)
        self.CAJA_DOC_ALTO = 46 * px
        self.CAJA_DOC_GROSOR = 2 * px
        self.CAJA_DOC_CENTRO = (self.CAJA_DOC_X[0] + self.CAJA_DOC_X[1]) / 2
        self.CAJA_DOC_BASES = (18 * px, 38 * px)  # desde el borde superior del recuadro
        # El emisor se ajusta antes del recuadro.
        self.EMISOR_ANCHO = self.CAJA_DOC_X[0] - 10 * px - self.TEXTO_X

        # 3) Receptor: etiquetas, ":" y valores; a la derecha, "Forma de pago : ...".
        self.FORMA_PAGO_FIN = self.SEC_X[1] - 8.5 * px  # alineada a la derecha
        etiquetas = (e for fila in ETIQUETAS_RECEPTOR for e in fila)
        self.REC_DOSP_X = self.TEXTO_X + _ancho_max(etiquetas, self.T_TEXTO) + 8 * px
        self.REC_VALOR_X = self.REC_DOSP_X + 8.5 * px
        # Los valores llegan hasta un poco antes de "Forma de pago : ..." (la más larga).
        self.REC_VALOR_ANCHO = (self.FORMA_PAGO_FIN - _ancho_max(FORMAS_PAGO.values(), self.T_TEXTO)
                                - 16 * px - self.REC_VALOR_X)
        # Señor(es): "textarea" de dos renglones sin borde, del ancho de los valores.
        self.SENOR_X = self.REC_VALOR_X + 3 * px
        self.SENOR_ANCHO = self.REC_VALOR_X + self.REC_VALOR_ANCHO - self.SENOR_X
        self.SENOR_LINEA = 13 * px
        self.SENOR_ALTO_MIN = 36 * px  # dos renglones
        self.SENOR_BASE = 13 * px  # del borde superior del textarea a la primera base

        # 4) Ítems: sección de alto mínimo que crece si el contenido no entra.
        self.ITEMS_PAD = 2 * px  # del borde de la sección al contenedor blanco
        self.ITEMS_CONTENEDOR_MIN = 130 * px
        self.ITEMS_HOLGURA = 4 * px  # bajo la última fila cuando la caja crece
        self.ITEMS_ENC_ALTO = 16 * px
        self.ITEMS_ENC_BASE = 13 * px
        self.ITEM_LINEA = 11 * px  # Arial de 10 px con línea de 11 px
        self.ITEM_PAD = 8 * px  # alto de fila = n * ITEM_LINEA + ITEM_PAD
        self.ITEM_BASE = 13 * px
        self.COL_PAD = 3.5 * px
        # La tabla ocupa el ancho de la sección menos 3 px por lado (en el portal
        # dejaba a la derecha el lugar de la barra de desplazamiento, que aquí no
        # hace falta).
        self.ITEMS_LINEA_X = (self.SEC_X[0] + 3 * px, self.SEC_X[1] - 3 * px)
        # Las columnas angostas miden su encabezado, su relleno y su borde más
        # COL_AIRE; la descripción se lleva el resto (así, con la letra de ESCALA,
        # la descripción habitual ocupa cuatro renglones, como en el portal).
        self.COL_AIRE = 6 * px
        # Columnas con números que entran bajo su encabezado (ver `_columnas_items`).
        self.COLUMNAS = _columnas_items(self)

        # 5) Totales: cajas tipo campo de formulario de 172 px, a 8 px del borde derecho.
        self.TOT_ALTO = 243 * px
        self.TOT_CAJA_Y0 = 8 * px
        self.TOT_PASO = 21 * px
        self.TOT_CAJA_ALTO = 17 * px
        self.TOT_CAJA_X = (self.SEC_X[1] - 180 * px, self.SEC_X[1] - 8 * px)
        self.TOT_VALOR_X = self.TOT_CAJA_X[0] + 0.5 * px
        self.TOT_BASE = 13 * px  # desde el borde superior de la caja
        self.TOT_ETIQ_FIN = self.TOT_CAJA_X[0] - 13 * px
        self.TOT_DOSP_X = self.TOT_CAJA_X[0] - 9 * px

        # 6) Detracción (sección algo más angosta)
        self.DET_X = (self.SEC_X[0] + 3 * px, self.SEC_X[1] - 3 * px)
        self.DET_FILA0 = 3 * px  # del borde superior de la sección a la fila del título
        self.DET_PIE = 3 * px
        self.DET_ETIQ_X = self.TEXTO_X
        self.DET_VALOR_X = (self.DET_ETIQ_X + _ancho_max(ETIQUETAS_DETRACCION, self.T_TEXTO)
                            + 12 * px)
        self.DET_VALOR_FIN = self.DET_X[1] - 7.5 * px
        self.DET_VALOR_ANCHO = self.DET_VALOR_FIN - self.DET_VALOR_X
        # Fila de la cuenta: "<cuenta>  Porcentaje de detracción:  10.00  Monto
        # detracción:  S/ 1932.84", uno detrás de otro con estas separaciones (las
        # del portal, algo más juntas). Si no entran hasta el borde, se achican por
        # igual, sin bajar de DET_SEPARACION_MIN.
        self.DET_SEPARACIONES = (16 * px, 24 * px, 10 * px, 20 * px)
        self.DET_SEPARACION_MIN = 4 * px

        # 7) Crédito
        self.CRE_ALTO = 54 * px
        self.CRE_BASES = (15 * px, 31 * px, 47 * px)
        self.CRE_ETIQ_X = self.SEC_X[0] + 4.5 * px
        self.CRE_DOSP_X = self.CRE_ETIQ_X + 247.5 * px
        self.CRE_VALOR_X = self.CRE_DOSP_X + 25.75 * px

        # 8) Cuotas: tres tablas lado a lado ("Nº Cuota / Fec. Venc. / Monto").
        self.CUO_ALTO = 46 * px  # con una fila
        self.CUO_ENC_Y = (7.5 * px, 22.5 * px)  # recuadro negro del encabezado
        self.CUO_BASE_ENC = 19 * px
        self.CUO_BASE_FILA = 35 * px
        self.CUO_PASO = 16 * px
        # Como la tabla automática del portal: cada columna mide su texto más ancho
        # con 1 px de relleno por lado; cada tabla, sus columnas más 1 px de borde y
        # 2 px entre celdas, agrandada en CUO_HOLGURA (repartida entre sus columnas
        # en proporción a su ancho) mientras le queden al menos CUO_AIRE_MIN libres
        # en su celda. Las tres se reparten CUO_X en celdas proporcionales a su
        # contenido, separadas por CUO_SEPARACION, y cada una va centrada en la suya.
        # El recuadro negro del encabezado va 2.5 px adentro de la tabla.
        self.CUO_X = (self.SEC_X[0] + 4.5 * px, self.SEC_X[1] - 4.5 * px)
        self.CUO_SEPARACION = 4 * px
        self.CUO_BORDE = px
        self.CUO_ESPACIO = 2 * px
        self.CUO_PAD = px
        self.CUO_FIJO = 2 * self.CUO_BORDE + 4 * self.CUO_ESPACIO  # bordes y espacios
        self.CUO_AIRE_MIN = 12 * px
        self.CUO_RECUADRO = 2.5 * px


@cache
def geometria(escala: float = ESCALA) -> Geometria:
    """Las medidas del formato con esa escala (se calculan una sola vez)."""
    return Geometria(escala)


def _columnas_items(g: Geometria,
                    numeros: Iterable[tuple[str, str]] = ()) -> tuple[Columna, ...]:
    """Columnas de la tabla de ítems.

    Las angostas miden su encabezado, su relleno y su borde más COL_AIRE; la
    descripción se lleva el resto. Cantidad y Valor Unitario se ensanchan si el
    número más ancho de `numeros` (pares cantidad, valor unitario) no entra
    bajo el encabezado: un número no se parte en renglones (la mitad se leería
    como otra cifra).
    """
    contenido = [ancho(t, F_ARIAL_NEGRITA, g.T_TEXTO) for t in ENCABEZADOS_ITEMS]
    for cantidad, valor in numeros:
        contenido[0] = max(contenido[0], ancho(cantidad, F_ARIAL, g.T_TEXTO))
        contenido[3] = max(contenido[3], ancho(valor, F_ARIAL, g.T_TEXTO))
    anchos = [c + 2 * g.COL_PAD + g.PX + g.COL_AIRE for c in contenido]
    anchos[2] = g.ITEMS_LINEA_X[1] - g.ITEMS_LINEA_X[0] - (sum(anchos) - anchos[2])
    columnas = []
    x0 = g.ITEMS_LINEA_X[0]
    for ancho_columna, alineacion in zip(anchos, ALINEACION_ITEMS, strict=True):
        x1 = x0 + ancho_columna
        inicio, fin = x0 + g.COL_PAD, x1 - g.PX - g.COL_PAD  # sin el borde ni el relleno
        ancla = {"c": (inicio + fin) / 2, "i": inicio, "d": fin}[alineacion]
        columnas.append(Columna(x0, x1, alineacion, ancla, fin - inicio))
        x0 = x1
    return tuple(columnas)


# ───────────────────────────── dibujo ─────────────────────────────


class _Lienzo:
    """Atajos de dibujo sobre una página de PyMuPDF, con las medidas de `g`.

    Todo se acumula en una sola `Shape` y se escribe con `terminar()`: con un
    `insert_text` o `draw_rect` sueltos por cada elemento, PyMuPDF reescribe el
    contenido de la página cientos de veces (y tarda 10 veces más).
    """

    def __init__(self, pagina: pymupdf.Page, g: Geometria) -> None:
        self.p = pagina
        self.g = g
        for nombre in FUENTES_TTF:
            pagina.insert_font(fontname=nombre, fontbuffer=bytes_fuente(nombre))
        self.forma = pagina.new_shape()

    def terminar(self) -> None:
        """Escribe en la página lo dibujado (los textos quedan encima de los trazos)."""
        self.forma.commit()

    def texto(self, x: float, base: float, s: str, fuente: str = F_VERDANA,
              tam: float | None = None, color: tuple[float, float, float] = NEGRO) -> None:
        if s and s.strip():
            self.forma.insert_text((x, base), texto_pdf(s), fontname=fuente,
                                   fontsize=self.g.T_TEXTO if tam is None else tam, color=color)

    def texto_der(self, x_fin: float, base: float, s: str, fuente: str = F_VERDANA,
                  tam: float | None = None) -> None:
        tam = self.g.T_TEXTO if tam is None else tam
        self.texto(x_fin - ancho(s, fuente, tam), base, s, fuente, tam)

    def texto_centro(self, x_centro: float, base: float, s: str, fuente: str = F_VERDANA,
                     tam: float | None = None) -> None:
        tam = self.g.T_TEXTO if tam is None else tam
        self.texto(x_centro - ancho(s, fuente, tam) / 2, base, s, fuente, tam)

    def texto_alineado(self, columna: Columna, base: float, s: str, fuente: str) -> None:
        if columna.alineacion == "c":
            self.texto_centro(columna.ancla, base, s, fuente)
        elif columna.alineacion == "d":
            self.texto_der(columna.ancla, base, s, fuente)
        else:
            self.texto(columna.ancla, base, s, fuente)

    def relleno(self, x0: float, y0: float, x1: float, y1: float,
                color: tuple[float, float, float]) -> None:
        self.forma.draw_rect(pymupdf.Rect(x0, y0, x1, y1))
        self.forma.finish(color=None, fill=color, width=0)

    def trazo(self, x0: float, y0: float, x1: float, y1: float,
              color: tuple[float, float, float], grosor: float | None = None) -> None:
        self.forma.draw_rect(pymupdf.Rect(x0, y0, x1, y1))
        self.forma.finish(color=color, fill=None, width=self.g.PX if grosor is None else grosor)

    def inset(self, x0: float, y0: float, x1: float, y1: float) -> None:
        """Borde "inset" de 1 px: arriba e izquierda oscuro, abajo y derecha claro."""
        px = self.g.PX
        self.relleno(x0, y0, x1, y0 + px, C_INSET_OSCURO)
        self.relleno(x0, y0, x0 + px, y1, C_INSET_OSCURO)
        self.relleno(x0, y1 - px, x1, y1, C_INSET_CLARO)
        self.relleno(x1 - px, y0 + px, x1, y1, C_INSET_CLARO)

    def caja_input(self, x0: float, y0: float, x1: float, y1: float) -> None:
        """Caja de texto de los totales: bordes gris claro y el inferior algo más oscuro."""
        px = self.g.PX
        self.relleno(x0, y0, x1, y0 + px, C_INPUT_BORDE)
        self.relleno(x0, y0, x0 + px, y1, C_INPUT_BORDE)
        self.relleno(x1 - px, y0, x1, y1, C_INPUT_BORDE)
        self.relleno(x0, y1 - px, x1, y1, C_INPUT_BORDE_INF)

    def punteada_h(self, x0: float, x1: float, y_arriba: float,
                   color: tuple[float, float, float]) -> None:
        """Línea punteada de 1 px (cuadros de 1 px cada 2 px, como Chrome)."""
        y = y_arriba + self.g.PX / 2
        self._punteada((x0, y), (x1, y), color)

    def _punteada(self, p0: tuple[float, float], p1: tuple[float, float],
                  color: tuple[float, float, float]) -> None:
        px = self.g.PX
        self.forma.draw_line(p0, p1)
        self.forma.finish(color=color, width=px, dashes=f"[{px} {px}] 0", closePath=False)

    def punteada_v(self, x_izq: float, y0: float, y1: float,
                   color: tuple[float, float, float]) -> None:
        x = x_izq + self.g.PX / 2
        self._punteada((x, y0), (x, y1), color)


def _bases_bloque(g: Geometria, arriba: float, n: int, k: int) -> list[float]:
    """Bases de un bloque de k líneas Verdana centrado en una fila de n líneas."""
    inicio = arriba + g.PAD_FILA + (n - k) * g.LINEA / 2
    return [inicio + g.ASCENSO + i * g.LINEA for i in range(k)]


def _base_centro(g: Geometria, arriba: float, alto: float) -> float:
    """Base de una línea Verdana centrada verticalmente en una fila de ese alto."""
    return arriba + alto / 2 - g.LINEA / 2 + g.ASCENSO


def _px_redondo(g: Geometria, px: float) -> float:
    """Redondea a píxeles enteros (como Chrome) y lo pasa a puntos."""
    return math.floor(px + 0.5) * g.PX


# ───────────────────────────── plan ─────────────────────────────


@dataclass
class _FilaReceptor:
    etiqueta: tuple[str, ...]
    valor: list[str]
    fuente: str = F_VERDANA_NEGRITA
    textarea: bool = False  # Señor(es): monoespaciada en un cuadro de 2 renglones

    def alto(self, g: Geometria) -> float:
        if self.textarea:
            extra = max(0, len(self.valor) - 2) * g.SENOR_LINEA
            return g.SENOR_ALTO_MIN + extra + 2 * g.PAD_FILA
        return max(len(self.etiqueta), len(self.valor), 1) * g.LINEA + 2 * g.PAD_FILA


@dataclass
class _FilaItem:
    """Una fila de la tabla de ítems: las líneas de cada columna."""

    celdas: list[list[str]]

    @property
    def n(self) -> int:
        return max(1, *(len(c) for c in self.celdas))

    def alto(self, g: Geometria) -> float:
        return self.n * g.ITEM_LINEA + g.ITEM_PAD

    def partir(self, max_lineas: int) -> tuple[_FilaItem, _FilaItem] | None:
        """Corta la descripción para que la primera parte tenga a lo sumo `max_lineas`.

        Las demás celdas (cantidad, unidad, valor) van en la primera parte.
        Devuelve None si no se puede cortar.
        """
        desc = self.celdas[2]
        otras = max((len(c) for i, c in enumerate(self.celdas) if i != 2), default=1)
        k = min(max_lineas, len(desc) - 1)
        if k < 1 or k < otras:
            return None
        primera = [list(c) for c in self.celdas]
        primera[2] = desc[:k]
        resto = [[] for _ in self.celdas]
        resto[2] = desc[k:]
        return _FilaItem(primera), _FilaItem(resto)


@dataclass
class _FilaDetraccion:
    etiqueta: str
    lineas: list[str]

    def alto(self, g: Geometria) -> float:
        return max(1, len(self.lineas)) * g.LINEA + 2 * g.PAD_FILA


@dataclass
class _Pagina:
    """Las filas de ítems de una página y el alto de su caja (0 si no lleva ítems)."""

    filas: list[_FilaItem]
    alto_items: float


@dataclass
class _Plan:
    """Todo lo que se dibuja, ya partido en líneas y con alturas conocidas."""

    g: Geometria
    entrada: PreliminarEntrada
    calc: PreliminarCalculado
    emisor: list[tuple[list[str], str]]  # (líneas, fuente) de cada fila
    receptor: list[_FilaReceptor]
    columnas: tuple[Columna, ...]  # de la tabla de ítems
    filas: list[_FilaItem]
    detraccion: list[_FilaDetraccion]
    grupos_cuotas: list[list[int]] = field(default_factory=list)

    # ─── alturas ───

    @property
    def emisor_abajo(self) -> float:
        g = self.g
        filas = sum(max(1, len(lineas)) * g.LINEA + 2 * g.PAD_FILA for lineas, _ in self.emisor)
        return g.EMISOR_Y0 + 2 * g.PAD_SECCION + filas

    @property
    def receptor_arriba(self) -> float:
        return self.emisor_abajo + self.g.SEP_SECCIONES

    @property
    def receptor_abajo(self) -> float:
        g = self.g
        return self.receptor_arriba + 2 * g.PAD_SECCION + sum(f.alto(g) for f in self.receptor)

    def items_arriba(self, primera: bool) -> float:
        return (self.receptor_abajo if primera else self.emisor_abajo) + self.g.SEP_SECCIONES

    @property
    def alto_detraccion(self) -> float:
        if self.calc.detraccion is None:
            return 0.0
        g = self.g
        return g.DET_FILA0 + sum(f.alto(g) for f in self.detraccion) + g.DET_PIE

    @property
    def filas_cuotas(self) -> int:
        return max(1, max((len(grupo) for grupo in self.grupos_cuotas), default=0))

    @property
    def alto_cuotas(self) -> float:
        return self.g.CUO_ALTO + (self.filas_cuotas - 1) * self.g.CUO_PASO

    @property
    def credito(self) -> bool:
        return self.calc.forma_pago == "credito"

    @property
    def cola_final(self) -> float:
        """Alto de todo lo que va debajo de los ítems en la última página (con el marco)."""
        g = self.g
        alto = g.SEP_SECCIONES + g.TOT_ALTO
        if self.calc.detraccion is not None:
            alto += g.SEP_TRAS_TOTALES + self.alto_detraccion
        if self.credito:
            alto += g.SEP_ENTRE_BLOQUES if self.calc.detraccion is not None else g.SEP_TRAS_TOTALES
            alto += g.CRE_ALTO + g.SEP_CUOTAS + self.alto_cuotas
        return alto + g.MARCO_HOLGURA


def _alto_items(g: Geometria, filas: list[_FilaItem], minimo: float | None = None) -> float:
    """Alto de la sección de ítems: el mínimo, salvo que el contenido no entre.

    Con `minimo=0`, la caja justa a su contenido.
    """
    minimo = g.ITEMS_CONTENEDOR_MIN if minimo is None else minimo
    contenido = g.ITEMS_ENC_ALTO + sum(f.alto(g) for f in filas)
    if contenido > minimo:
        contenido += g.ITEMS_HOLGURA
    return max(minimo, contenido) + 2 * g.ITEMS_PAD


def _armar_plan(g: Geometria, entrada: PreliminarEntrada, calc: PreliminarCalculado) -> _Plan:
    emisor, cliente = entrada.emisor, entrada.cliente

    def valor(s: str, fuente: str = F_VERDANA_NEGRITA) -> list[str]:
        return partir_lineas(s, fuente, g.T_TEXTO, g.REC_VALOR_ANCHO)

    filas_emisor = [
        ([""], F_VERDANA),  # SUNAT deja una línea en blanco arriba
        (partir_lineas(emisor.razon_social, F_VERDANA_NEGRITA, g.T_TEXTO, g.EMISOR_ANCHO),
         F_VERDANA_NEGRITA),
        (partir_lineas(emisor.linea_direccion(), F_VERDANA, g.T_TEXTO, g.EMISOR_ANCHO),
         F_VERDANA),
        (partir_lineas(emisor.ubicacion(" - "), F_VERDANA, g.T_TEXTO, g.EMISOR_ANCHO),
         F_VERDANA),
    ]

    observacion = (entrada.observacion or "").strip()
    e = ETIQUETAS_RECEPTOR
    receptor = [
        _FilaReceptor(e[0], [fecha_corta(entrada.fecha_emision)]),
        _FilaReceptor(e[1], partir_lineas(cliente.razon_social, F_MONO, g.T_MONO, g.SENOR_ANCHO),
                      F_MONO, textarea=True),
        _FilaReceptor(e[2], [cliente.ruc]),
        _FilaReceptor(e[3], valor(cliente.direccion)),
        _FilaReceptor(e[4], valor(emisor.texto_establecimiento())),
        _FilaReceptor(e[5], [NOMBRE_MONEDA.get(calc.moneda, calc.moneda)]),
        _FilaReceptor(e[6], valor(observacion, F_VERDANA) if observacion else [], F_VERDANA),
    ]

    textos = [(numero_flexible(it.cantidad), it.unidad, it.descripcion,
               numero_flexible(it.valor_unitario), "0.00") for it in calc.items]
    columnas = _columnas_items(g, ((t[0], t[3]) for t in textos))
    filas = [
        _FilaItem([partir_lineas(t, F_ARIAL, g.T_TEXTO, columna.ancho)
                   for t, columna in zip(fila, columnas, strict=True)])
        for fila in textos
    ]

    detraccion: list[_FilaDetraccion] = []
    if calc.detraccion is not None:
        det = calc.detraccion

        def det_valor(s: str) -> list[str]:
            # Si entra en una línea va tal cual: conserva los dos espacios entre el
            # código y el texto ("026  Servicio..."), que el ajuste uniría.
            limpio = texto_pdf(s)
            if "\n" not in limpio and ancho(limpio, F_VERDANA, g.T_TEXTO) <= g.DET_VALOR_ANCHO:
                return [limpio]
            return partir_lineas(s, F_VERDANA, g.T_TEXTO, g.DET_VALOR_ANCHO)

        leyenda, bien, medio, cuenta = ETIQUETAS_DETRACCION
        detraccion = [
            _FilaDetraccion("", ["Información de la detracción"]),
            _FilaDetraccion(leyenda, det_valor(det.leyenda)),
            _FilaDetraccion(bien, det_valor(f"{det.codigo_bien_servicio}  {det.bien_servicio}")),
            _FilaDetraccion(medio, det_valor(f"{det.codigo_medio_pago}  {det.medio_pago}")),
            _FilaDetraccion(cuenta, [det.cuenta_banco_nacion or ""]),
        ]

    # Cuotas repartidas en los tres grupos por filas: 1, 2, 3 en la primera fila.
    grupos: list[list[int]] = [[], [], []]
    for i in range(len(calc.cuotas)):
        grupos[i % 3].append(i)

    return _Plan(g, entrada, calc, filas_emisor, receptor, columnas, filas, detraccion, grupos)


# ───────────────────────────── paginación ─────────────────────────────


def _alto_items_final(g: Geometria, filas: list[_FilaItem], disponible: float) -> float | None:
    """Alto de la caja de ítems de la última página, o None si no entra.

    El alto normal si entra; si no, la caja cede su espacio vacío y ocupa todo
    lo disponible, siempre que el contenido quepa.
    """
    normal = _alto_items(g, filas)
    if normal <= disponible:
        return normal
    if _alto_items(g, filas, minimo=0) <= disponible:
        return disponible
    return None


def _paginar(plan: _Plan) -> list[_Pagina]:
    """Reparte las filas de ítems en páginas; la última lleva totales, detracción y crédito.

    Una sola página en el caso normal (en la última, la caja de ítems puede
    achicarse hasta su contenido para que entren los bloques del final). Si
    los ítems no entran, siguen en las páginas siguientes (las filas enteras
    si se puede; una descripción que no entra en el espacio libre se corta
    entre páginas). La última página puede quedar sin ítems si solo los
    totales no entraban en la anterior, y la primera también, si el receptor
    deja menos espacio que la caja mínima de ítems (o que la primera fila,
    cuando no se puede cortar).
    """
    g = plan.g
    pendientes = list(plan.filas)
    paginas: list[_Pagina] = []
    alto_minimo = g.ITEMS_CONTENEDOR_MIN + 2 * g.ITEMS_PAD
    while True:
        arriba = plan.items_arriba(primera=not paginas)
        disponible_final = g.LIMITE_INFERIOR - plan.cola_final - arriba
        if pendientes:
            alto = _alto_items_final(g, pendientes, disponible_final)
            if alto is not None:
                paginas.append(_Pagina(pendientes, alto))
                return paginas
        elif disponible_final >= -g.SEP_SECCIONES:
            paginas.append(_Pagina([], 0.0))
            return paginas
        else:
            raise ErrorDiagramacion(
                "el contenido no entra en la hoja: acorta la observación, las direcciones o "
                "la leyenda de la detracción, o usa menos cuotas"
            )

        disponible = g.LIMITE_INFERIOR - g.MARCO_HOLGURA - arriba
        pagina: list[_FilaItem] = []
        while pendientes and _alto_items(g, [*pagina, pendientes[0]]) <= disponible:
            pagina.append(pendientes.pop(0))
        if not pendientes and len(pagina) > 1:
            # Entraban todas pero no los totales: la última fila va con ellos.
            pendientes.insert(0, pagina.pop())
        if not pagina:
            # La primera fila pendiente no entra entera: se corta su descripción,
            # siempre que quepa al menos la caja de ítems de alto mínimo (con
            # ella, la parte cortada nunca pasa de `disponible`).
            partes = None
            if disponible >= alto_minimo:
                libre = (disponible - 2 * g.ITEMS_PAD - g.ITEMS_ENC_ALTO - g.ITEMS_HOLGURA
                         - g.ITEM_PAD)
                partes = pendientes[0].partir(math.floor(libre / g.ITEM_LINEA))
            if partes is None:
                if not paginas and plan.receptor_abajo + g.MARCO_HOLGURA <= g.LIMITE_INFERIOR:
                    # El receptor llena la primera hoja: los ítems empiezan en la siguiente.
                    paginas.append(_Pagina([], 0.0))
                    continue
                raise ErrorDiagramacion(
                    "el contenido no entra en la hoja: acorta la observación o las direcciones"
                )
            pagina.append(partes[0])
            pendientes[0] = partes[1]
        paginas.append(_Pagina(pagina, _alto_items(g, pagina)))


# ───────────────────────────── secciones ─────────────────────────────


def _dibujar_titulo(lz: _Lienzo) -> None:
    g = lz.g
    lz.inset(g.SEC_X[0], g.TITULO_Y[0], g.SEC_X[1], g.TITULO_Y[1])
    lz.texto_centro(g.TITULO_CENTRO, g.TITULO_BASE, TITULO_DOCUMENTO, F_VERDANA_NEGRITA,
                    g.T_TITULO)


def _dibujar_emisor(lz: _Lienzo, plan: _Plan) -> float:
    g = plan.g
    abajo = plan.emisor_abajo
    lz.inset(g.SEC_X[0], g.EMISOR_Y0, g.SEC_X[1], abajo)
    arriba_filas = g.EMISOR_Y0 + g.PAD_SECCION
    y = arriba_filas
    for lineas, fuente in plan.emisor:
        n = max(1, len(lineas))
        for base, linea in zip(_bases_bloque(g, y, n, len(lineas)), lineas, strict=True):
            lz.texto(g.TEXTO_X, base, linea, fuente)
        y += n * g.LINEA + 2 * g.PAD_FILA

    # Recuadro del documento, centrado en el alto de las filas del emisor.
    caja_arriba = (arriba_filas + y) / 2 - g.CAJA_DOC_ALTO / 2
    x0, x1 = g.CAJA_DOC_X
    medio = g.CAJA_DOC_GROSOR / 2
    lz.trazo(x0 + medio, caja_arriba + medio, x1 - medio, caja_arriba + g.CAJA_DOC_ALTO - medio,
             C_CAJA_DOC, g.CAJA_DOC_GROSOR)
    for base, texto in zip(g.CAJA_DOC_BASES,
                           ("FACTURA ELECTRONICA", f"RUC: {plan.entrada.emisor.ruc}"),
                           strict=True):
        lz.texto_centro(g.CAJA_DOC_CENTRO, caja_arriba + base, texto, F_VERDANA_NEGRITA,
                        g.T_TITULO)
    return abajo


def _dibujar_receptor(lz: _Lienzo, plan: _Plan) -> float:
    g = plan.g
    arriba, abajo = plan.receptor_arriba, plan.receptor_abajo
    lz.inset(g.SEC_X[0], arriba, g.SEC_X[1], abajo)
    y = arriba + g.PAD_SECCION
    lz.texto_der(g.FORMA_PAGO_FIN, y + g.PAD_FILA + g.ASCENSO, FORMAS_PAGO[plan.credito])

    for fila in plan.receptor:
        alto = fila.alto(g)
        if fila.textarea:
            lz.texto(g.TEXTO_X, _base_centro(g, y, alto), fila.etiqueta[0])
            primera = y + g.PAD_FILA + g.SENOR_BASE
            for i, linea in enumerate(fila.valor):
                lz.texto(g.SENOR_X, primera + i * g.SENOR_LINEA, linea, F_MONO, g.T_MONO,
                         C_MONO_TEXTO)
        else:
            n = max(len(fila.etiqueta), len(fila.valor), 1)
            for base, linea in zip(_bases_bloque(g, y, n, len(fila.etiqueta)), fila.etiqueta,
                                   strict=True):
                lz.texto(g.TEXTO_X, base, linea)
            for base, linea in zip(_bases_bloque(g, y, n, len(fila.valor)), fila.valor,
                                   strict=True):
                lz.texto(g.REC_VALOR_X, base, linea, fila.fuente)
        lz.texto(g.REC_DOSP_X, _base_centro(g, y, alto), ":")
        y += alto
    return abajo


def _dibujar_items(lz: _Lienzo, plan: _Plan, arriba: float, pagina: _Pagina) -> float:
    g = plan.g
    abajo = arriba + pagina.alto_items
    lz.inset(g.SEC_X[0], arriba, g.SEC_X[1], abajo)
    y = arriba + g.ITEMS_PAD

    base_enc = y + g.ITEMS_ENC_BASE
    for columna, titulo in zip(plan.columnas, ENCABEZADOS_ITEMS, strict=True):
        lz.texto_alineado(columna, base_enc, titulo, F_ARIAL_NEGRITA)
        lz.punteada_v(columna.x1 - g.PX, y, y + g.ITEMS_ENC_ALTO, C_ENC_SEPARADOR)
    lz.punteada_h(g.ITEMS_LINEA_X[0], g.ITEMS_LINEA_X[1], y + g.ITEMS_ENC_ALTO - g.PX,
                  C_ENC_LINEA)
    y += g.ITEMS_ENC_ALTO

    for fila in pagina.filas:
        n, alto = fila.n, fila.alto(g)
        for columna, lineas in zip(plan.columnas, fila.celdas, strict=True):
            # Cada celda se centra verticalmente en la fila (en px enteros).
            desplazamiento = _px_redondo(g, (n - len(lineas)) * ITEM_CENTRADO_PX)
            for i, linea in enumerate(lineas):
                lz.texto_alineado(columna, y + g.ITEM_BASE + desplazamiento + i * g.ITEM_LINEA,
                                  linea, F_ARIAL)
            lz.punteada_v(columna.x1 - g.PX, y, y + alto, C_FILA_PUNTEADA)
        lz.punteada_h(g.ITEMS_LINEA_X[0], g.ITEMS_LINEA_X[1], y + alto - g.PX, C_FILA_PUNTEADA)
        y += alto
    return abajo


def _dibujar_totales(lz: _Lienzo, plan: _Plan, arriba: float) -> float:
    g, calc = plan.g, plan.calc
    abajo = arriba + g.TOT_ALTO
    lz.inset(g.SEC_X[0], arriba, g.SEC_X[1], abajo)
    valores = (
        calc.sub_total_ventas, calc.anticipos, calc.descuentos, calc.valor_venta, calc.isc,
        calc.igv, calc.icbper, calc.otros_cargos, calc.otros_tributos, calc.monto_redondeo,
        calc.importe_total,
    )
    for i, (etiqueta, valor) in enumerate(zip(ETIQUETAS_TOTALES, valores, strict=True)):
        caja = arriba + g.TOT_CAJA_Y0 + i * g.TOT_PASO
        base = caja + g.TOT_BASE
        lz.texto_der(g.TOT_ETIQ_FIN, base, etiqueta)
        lz.texto(g.TOT_DOSP_X, base, ":")
        lz.caja_input(g.TOT_CAJA_X[0], caja, g.TOT_CAJA_X[1], caja + g.TOT_CAJA_ALTO)
        lz.texto(g.TOT_VALOR_X, base, f"S/ {monto_miles(valor)}", F_VERDANA, g.T_TOTAL,
                 C_INPUT_TEXTO)
    return abajo


def _x_ultima_fila_detraccion(g: Geometria, cuenta: str, textos: tuple[str, ...]) -> list[float]:
    """x de los cuatro textos que siguen a la cuenta, uno detrás de otro.

    Van con DET_SEPARACIONES; si así no entran antes de DET_VALOR_FIN (montos
    de muchas cifras), las separaciones se achican en la misma proporción, sin
    bajar de DET_SEPARACION_MIN.
    """
    anchos = [ancho(t, F_VERDANA, g.T_TEXTO) for t in textos]
    x = g.DET_VALOR_X + ancho(cuenta, F_VERDANA, g.T_TEXTO)
    libre = g.DET_VALOR_FIN - x - sum(anchos)
    factor = min(1.0, max(0.0, libre) / sum(g.DET_SEPARACIONES))
    xs = []
    for separacion, ancho_texto in zip(g.DET_SEPARACIONES, anchos, strict=True):
        x += max(separacion * factor, g.DET_SEPARACION_MIN)
        xs.append(x)
        x += ancho_texto
    return xs


def _dibujar_detraccion(lz: _Lienzo, plan: _Plan, arriba: float) -> float:
    g, det = plan.g, plan.calc.detraccion
    assert det is not None
    abajo = arriba + plan.alto_detraccion
    lz.inset(g.DET_X[0], arriba, g.DET_X[1], abajo)
    y = arriba + g.DET_FILA0
    for i, fila in enumerate(plan.detraccion):
        alto, n = fila.alto(g), max(1, len(fila.lineas))
        if i == 0:  # título
            lz.texto(g.DET_ETIQ_X, _base_centro(g, y, alto), fila.lineas[0], F_VERDANA_NEGRITA)
        else:
            lz.texto(g.DET_ETIQ_X, _base_centro(g, y, alto), fila.etiqueta)
            for base, linea in zip(_bases_bloque(g, y, n, len(fila.lineas)), fila.lineas,
                                   strict=True):
                lz.texto(g.DET_VALOR_X, base, linea)
        if i == len(plan.detraccion) - 1:
            textos = ("Porcentaje de detracción:", monto_simple(det.porcentaje),
                      "Monto detracción:", f"S/ {monto_simple(det.monto)}")
            base = _base_centro(g, y, alto)
            for x, texto in zip(_x_ultima_fila_detraccion(g, fila.lineas[0], textos), textos,
                                strict=True):
                lz.texto(x, base, texto)
        y += alto
    return abajo


def _dibujar_credito(lz: _Lienzo, plan: _Plan, arriba: float) -> float:
    g, calc = plan.g, plan.calc
    abajo = arriba + g.CRE_ALTO
    lz.inset(g.SEC_X[0], arriba, g.SEC_X[1], abajo)
    filas = (
        ("Información del crédito", "", F_VERDANA_NEGRITA),
        ("Monto neto pendiente de pago", f"S/ {monto_miles(calc.monto_neto_pendiente)}",
         F_VERDANA),
        ("Total de Cuotas", str(len(calc.cuotas)), F_VERDANA),
    )
    for (etiqueta, valor, fuente), base in zip(filas, g.CRE_BASES, strict=True):
        lz.texto(g.CRE_ETIQ_X, arriba + base, etiqueta, fuente)
        lz.texto(g.CRE_DOSP_X, arriba + base, ":")
        lz.texto(g.CRE_VALOR_X, arriba + base, valor)
    return abajo


@dataclass
class _TablaCuotas:
    x0: float  # recuadro negro del encabezado (línea central del trazo)
    x1: float
    centro_numero: float  # centro de la columna "Nº Cuota" (encabezado y números)
    x_fecha: float  # x de "Fec. Venc." y de las fechas
    x_fin_monto: float  # fin de "Monto" y de los montos (alineados a la derecha)
    cuotas: list[int] = field(default_factory=list)


def _tablas_cuotas(plan: _Plan) -> list[_TablaCuotas]:
    """Posición de las tres tablas de cuotas (tabla automática, ver CUO_* en Geometria)."""
    g, calc = plan.g, plan.calc
    fuentes = (F_VERDANA_NEGRITA, F_VERDANA)  # encabezado y filas
    columnas = []
    for grupo in plan.grupos_cuotas:
        textos = [ENCABEZADOS_CUOTAS] + [
            (str(c.numero), fecha_corta(c.fecha_vencimiento), monto_miles(c.monto))
            for c in (calc.cuotas[i] for i in grupo)
        ]
        columnas.append([
            max(ancho(fila[j], fuentes[k > 0], g.T_TEXTO) for k, fila in enumerate(textos))
            + 2 * g.CUO_PAD
            for j in range(3)
        ])
    contenidos = [sum(c) + g.CUO_FIJO for c in columnas]
    total = sum(contenidos)
    disponible = g.CUO_X[1] - g.CUO_X[0] - 2 * g.CUO_SEPARACION
    if total <= disponible:
        celdas = [disponible * c / total for c in contenidos]
        separacion, x_celda = g.CUO_SEPARACION, g.CUO_X[0]
    else:
        # Montos de miles de millones en las tres tablas: van pegadas y centradas
        # (sus bordes son invisibles; lo que se ve queda dentro de la sección).
        celdas, separacion, x_celda = contenidos, 0.0, g.TITULO_CENTRO - total / 2
    # Cada tabla, con su holgura, dejando aire en su celda (nunca más angosta que
    # su contenido).
    agrandar = min(1 + CUO_HOLGURA, max(1.0, (disponible - 3 * g.CUO_AIRE_MIN) / total))

    tablas = []
    for grupo, cols, contenido, celda in zip(plan.grupos_cuotas, columnas, contenidos, celdas,
                                             strict=True):
        ancho_tabla = contenido * agrandar
        factor = (ancho_tabla - g.CUO_FIJO) / sum(cols)  # la holgura, en proporción a cada columna
        x0 = x_celda + (celda - ancho_tabla) / 2
        x1 = x0 + ancho_tabla
        inicio = x0 + g.CUO_BORDE + g.CUO_ESPACIO
        col_numero = cols[0] * factor
        tablas.append(_TablaCuotas(
            x0=x0 + g.CUO_RECUADRO, x1=x1 - g.CUO_RECUADRO,
            centro_numero=inicio + col_numero / 2,
            x_fecha=inicio + col_numero + g.CUO_ESPACIO + g.CUO_PAD,
            x_fin_monto=x1 - g.CUO_BORDE - g.CUO_ESPACIO - g.CUO_PAD,
            cuotas=list(grupo),
        ))
        x_celda += celda + separacion
    return tablas


def _dibujar_cuotas(lz: _Lienzo, plan: _Plan, arriba: float) -> float:
    g, calc = plan.g, plan.calc
    abajo = arriba + plan.alto_cuotas
    lz.inset(g.SEC_X[0], arriba, g.SEC_X[1], abajo)
    numero, fecha, monto = ENCABEZADOS_CUOTAS
    for tabla in _tablas_cuotas(plan):
        lz.trazo(tabla.x0, arriba + g.CUO_ENC_Y[0], tabla.x1, arriba + g.CUO_ENC_Y[1], NEGRO)
        base = arriba + g.CUO_BASE_ENC
        lz.texto_centro(tabla.centro_numero, base, numero, F_VERDANA_NEGRITA)
        lz.texto(tabla.x_fecha, base, fecha, F_VERDANA_NEGRITA)
        lz.texto_der(tabla.x_fin_monto, base, monto, F_VERDANA_NEGRITA)
        for fila, i in enumerate(tabla.cuotas):
            cuota = calc.cuotas[i]
            base = arriba + g.CUO_BASE_FILA + fila * g.CUO_PASO
            lz.texto_centro(tabla.centro_numero, base, str(cuota.numero))
            lz.texto(tabla.x_fecha, base, fecha_corta(cuota.fecha_vencimiento))
            lz.texto_der(tabla.x_fin_monto, base, monto_miles(cuota.monto))
    return abajo


# ───────────────────────────── API ─────────────────────────────


def _diagramar_con(escala: float, entrada: PreliminarEntrada,
                   calc: PreliminarCalculado) -> tuple[_Plan, list[_Pagina]]:
    plan = _armar_plan(geometria(escala), entrada, calc)
    return plan, _paginar(plan)


def _diagramar(entrada: PreliminarEntrada,
               calc: PreliminarCalculado) -> tuple[_Plan, list[_Pagina]]:
    """Plan y páginas con la mayor de las ESCALAS que da el mínimo de hojas.

    Lo habitual entra en una hoja con ESCALA y no se prueba nada más. Si no,
    el mínimo es el de la escala más chica (la letra de la impresión original),
    y se usa la mayor escala que lo alcanza. Como al achicar la letra las hojas
    no aumentan, las escalas intermedias se prueban por búsqueda binaria (con
    muchos ítems largos, cada intento mide miles de textos). Lanza
    `ErrorDiagramacion` si el contenido no entra ni con la escala más chica.
    """
    try:
        plan, paginas = _diagramar_con(ESCALAS[0], entrada, calc)
    except ErrorDiagramacion:
        paginas = None
    if paginas is not None and len(paginas) == 1:
        return plan, paginas
    elegido = _diagramar_con(ESCALAS[-1], entrada, calc)
    minimo = len(elegido[1])
    if paginas is not None and len(paginas) <= minimo:
        return plan, paginas
    # La mayor intermedia que alcanza el mínimo (índice más chico: escala más grande).
    bajo, alto = 1, len(ESCALAS) - 2
    while bajo <= alto:
        medio = (bajo + alto) // 2
        try:
            plan, paginas = _diagramar_con(ESCALAS[medio], entrada, calc)
        except ErrorDiagramacion:
            paginas = None
        if paginas is not None and len(paginas) <= minimo:
            elegido = (plan, paginas)
            alto = medio - 1
        else:
            bajo = medio + 1
    return elegido


def comprobar(entrada: PreliminarEntrada, calc: PreliminarCalculado) -> int:
    """Verifica que la preliminar entra y devuelve cuántas páginas tendrá."""
    return len(_diagramar(entrada, calc)[1])


def escala_usada(entrada: PreliminarEntrada, calc: PreliminarCalculado) -> float:
    """La escala con la que se dibuja esta preliminar (una de ESCALAS)."""
    return _diagramar(entrada, calc)[0].g.ESCALA


def renderizar(entrada: PreliminarEntrada, calc: PreliminarCalculado) -> bytes:
    """Devuelve los bytes del PDF con el estilo de la pantalla de SUNAT SOL, en A4."""
    plan, paginas = _diagramar(entrada, calc)
    g = plan.g
    doc = pymupdf.open()
    try:
        for n, pagina in enumerate(paginas):
            primera, ultima = n == 0, n == len(paginas) - 1
            lz = _Lienzo(doc.new_page(width=ANCHO_PAGINA, height=ALTO_PAGINA), g)
            _dibujar_titulo(lz)
            y = _dibujar_emisor(lz, plan)
            if primera:
                y = _dibujar_receptor(lz, plan)
            if pagina.filas:
                y = _dibujar_items(lz, plan, y + g.SEP_SECCIONES, pagina)
            if ultima:
                y = _dibujar_totales(lz, plan, y + g.SEP_SECCIONES)
                if calc.detraccion is not None:
                    y = _dibujar_detraccion(lz, plan, y + g.SEP_TRAS_TOTALES)
                if plan.credito:
                    separacion = (g.SEP_ENTRE_BLOQUES if calc.detraccion is not None
                                  else g.SEP_TRAS_TOTALES)
                    y = _dibujar_credito(lz, plan, y + separacion)
                    y = _dibujar_cuotas(lz, plan, y + g.SEP_CUOTAS)
            lz.trazo(g.MARCO_X[0], g.MARCO_Y0, g.MARCO_X[1], y + g.MARCO_HOLGURA, C_MARCO)
            lz.terminar()

        ahora = datetime.now(UTC).strftime("D:%Y%m%d%H%M%SZ")
        cliente = entrada.cliente
        doc.set_metadata({
            "title": f"{TITULO_METADATOS} {calc.numero_texto}",
            "subject": (f"{TITULO_METADATOS} {calc.numero_texto} - {cliente.razon_social} - "
                        f"{fecha_corta(entrada.fecha_emision)}"),
            "keywords": f"{calc.numero_texto}, preliminar de factura, RUC {cliente.ruc}",
            "creator": "BovApp - generador de preliminares",
            "producer": "BovApp",
            "creationDate": ahora,
            "modDate": ahora,
        })
        doc.subset_fonts()
        # `clean` une los trozos de contenido de cada página: el PDF pesa ~10 veces menos.
        return doc.tobytes(garbage=3, deflate=True, clean=True)
    finally:
        doc.close()
