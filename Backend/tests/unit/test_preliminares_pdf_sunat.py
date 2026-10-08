"""PDF en formato "preliminar_sunat" (render_preliminar_sunat.py).

Es el formato por defecto: la pantalla PRELIMINAR DE FACTURA ELECTRÓNICA del
portal SUNAT SOL, con su estilo, ajustada a la hoja A4. Verifica, abriendo el
PDF con PyMuPDF:

- A4 de una página, fuentes Bitstream Vera incrustadas como subconjunto (más
  Helvetica y Courier-Bold base 14) y los textos y montos esperados;
- que NO lleva el correlativo P-0001 (va en los metadatos), ni marca de agua,
  ni "SON: ... SOLES", ni operaciones gratuitas, ni pie, ni "Página n de m",
  ni los botones del portal;
- el ajuste a la hoja: márgenes de 1 cm, el marco usa casi todo el ancho, la
  preliminar habitual llena el alto en una sola página, letra base de 7.8 pt
  o más, y los altos y separaciones de las secciones son los del portal por un
  único factor;
- las columnas medidas a la letra nueva: etiquetas, ":" y valores del
  receptor, el emisor antes del recuadro del documento, las columnas de
  ítems, las cajas de totales, la fila de la cuenta de detracciones y las tres
  tablas de cuotas;
- variantes: contado, sin detracción, varias cuotas en tres grupos, la caja de
  ítems que cede su espacio vacío para no pasar a otra hoja, 200 ítems
  repartidos en páginas y una descripción más alta que una hoja;
- con más contenido que lo habitual (tres ítems, una descripción de 12
  renglones, una observación de 500 caracteres, 19 o 36 cuotas), la letra se
  achica en vez de pasar a otra hoja, nunca por debajo de la impresión original;
- los números largos de Cantidad y Valor Unitario no se parten: su columna crece;
- en todas, nada se dibuja fuera de los márgenes ni del marco, ningún texto se
  sale de su sección o columna y ninguno se monta sobre otro (se revisa cada
  palabra con `get_text("rawdict")`, con las medidas de la escala con que se
  dibujó cada página);
- que las fuentes vienen dentro del paquete, con su licencia.

Todos los datos son ficticios (el ejemplo del paquete).
"""
from __future__ import annotations

import json
import math
from decimal import Decimal
from importlib import resources
from pathlib import Path

import pymupdf
import pytest

from bovapp.services.preliminares import (
    PreliminarEntrada,
    calcular,
    comprobar_diagramacion,
    renderizar_pdf,
)
from bovapp.services.preliminares import render_preliminar_sunat as sunat
from bovapp.services.preliminares.formato import numero_flexible
from bovapp.services.preliminares.render_comun import (
    FUENTES_TTF,
    ancho,
    bytes_fuente,
    fuente,
    texto_pdf,
)

EJEMPLO = (
    Path(__file__).resolve().parents[2] / "src" / "bovapp" / "services" / "preliminares"
    / "ejemplo_entrada.json"
)
# Medidas con la escala habitual (la de la preliminar de ejemplo).
G = sunat.geometria(sunat.ESCALA)
PX = G.PX
CM = 28.35  # 1 cm en puntos

# Alto de cada sección y separación entre secciones en la impresión de Chrome
# (pt al 86 %), medidos en las preliminares reales: título, emisor, receptor,
# ítems, totales, detracción, crédito y cuotas.
ALTOS_PORTAL = (12.90, 49.02, 134.16, 86.43, 156.74, 55.47, 34.83, 29.68)
SEPARACIONES_PORTAL = (2.58, 2.58, 2.58, 2.58, 7.09, 9.67, 1.29)


def datos_ejemplo() -> dict:
    datos = json.loads(EJEMPLO.read_text(encoding="utf-8"))
    datos["formato"] = "preliminar_sunat"
    return datos


def abrir(datos: dict) -> pymupdf.Document:
    pdf = renderizar_pdf(PreliminarEntrada.model_validate(datos))
    assert pdf.startswith(b"%PDF")
    return pymupdf.open(stream=pdf, filetype="pdf")


def texto_plano(doc: pymupdf.Document) -> str:
    return "\n".join(p.get_text() for p in doc)


def texto_unido(doc: pymupdf.Document) -> str:
    """Todo el texto con los espacios normalizados (para buscar frases)."""
    return " ".join(texto_plano(doc).split())


def spans(pagina: pymupdf.Page) -> list[dict]:
    salida = []
    for bloque in pagina.get_text("dict")["blocks"]:
        for linea in bloque.get("lines", []):
            salida.extend(s for s in linea["spans"] if s["text"].strip())
    return salida


def span_de(pagina: pymupdf.Page, texto: str, dentro: pymupdf.Rect | None = None) -> dict:
    for s in spans(pagina):
        if s["text"].strip() == texto and (dentro is None or pymupdf.Rect(s["bbox"]) in dentro):
            return s
    raise AssertionError(f"no está el texto {texto!r}")


def spans_en(pagina: pymupdf.Page, seccion: pymupdf.Rect) -> list[dict]:
    return [s for s in spans(pagina) if pymupdf.Rect(s["bbox"]) in seccion]


def palabras(pagina: pymupdf.Page) -> list[tuple[str, pymupdf.Rect]]:
    """Cada tramo de texto sin espacios con su caja de tinta (sin el interlineado).

    La caja vertical va de 0.72 a 0.2 veces el tamaño alrededor de la base: así
    dos renglones seguidos no se tocan aunque las cajas de la fuente sí lo hagan.
    """
    salida = []
    for bloque in pagina.get_text("rawdict")["blocks"]:
        for linea in bloque.get("lines", []):
            for span in linea["spans"]:
                tam = span["size"]
                actual: list[dict] = []
                for c in [*span["chars"], None]:
                    if c is not None and c["c"].strip():
                        actual.append(c)
                        continue
                    if actual:
                        base = actual[0]["origin"][1]
                        caja = pymupdf.Rect(actual[0]["bbox"][0], base - 0.72 * tam,
                                            actual[-1]["bbox"][2], base + 0.2 * tam)
                        salida.append(("".join(x["c"] for x in actual), caja))
                        actual = []
    return salida


def geometria_de(pagina: pymupdf.Page) -> sunat.Geometria:
    """Las medidas con que se dibujó la página (el título es Verdana de 13 px)."""
    tam = span_de(pagina, sunat.TITULO_DOCUMENTO)["size"]
    escala = min(sunat.ESCALAS, key=lambda e: abs(sunat.geometria(e).T_TITULO - tam))
    g = sunat.geometria(escala)
    assert tam == pytest.approx(g.T_TITULO, abs=0.001)
    return g


def columnas_de(pagina: pymupdf.Page, g: sunat.Geometria) -> list[tuple[float, float]]:
    """Columnas de la tabla de ítems como se dibujaron (sin su borde punteado de 1 px).

    Los separadores punteados del encabezado van centrados en el último px de
    cada columna.
    """
    separadores = sorted({round(d["rect"].x0, 3) for d in pagina.get_drawings()
                          if d.get("color") == pytest.approx(sunat.C_ENC_SEPARADOR, abs=0.01)})
    assert len(separadores) == len(sunat.ENCABEZADOS_ITEMS)
    inicios = [g.ITEMS_LINEA_X[0]] + [x + g.PX / 2 for x in separadores[:-1]]
    return [(x0, x - g.PX / 2) for x0, x in zip(inicios, separadores, strict=True)]


def secciones(pagina: pymupdf.Page) -> list[pymupdf.Rect]:
    """Rectángulos de las secciones (borde "inset": arriba gris oscuro, abajo claro)."""
    px = geometria_de(pagina).PX
    arribas, abajos = [], []
    for d in pagina.get_drawings():
        r, relleno = d["rect"], d.get("fill")
        if relleno is None or abs(r.height - px) > 0.01:
            continue
        if relleno == pytest.approx(sunat.C_INSET_OSCURO, abs=0.01):
            arribas.append(r)
        elif relleno == pytest.approx(sunat.C_INSET_CLARO, abs=0.01):
            abajos.append(r)
    assert len(arribas) == len(abajos)
    return [pymupdf.Rect(a.x0, a.y0, a.x1, b.y1) for a, b in zip(arribas, abajos, strict=True)]


def marco(pagina: pymupdf.Page) -> pymupdf.Rect:
    """Línea central del trazo del marco azul."""
    trazos = [d for d in pagina.get_drawings()
              if d.get("fill") is None
              and d.get("color") == pytest.approx(sunat.C_MARCO, abs=0.01)]
    assert len(trazos) == 1
    return trazos[0]["rect"]


def con_grosor(dibujo: dict) -> pymupdf.Rect:
    """Lo que ocupa un dibujo en la hoja: su rectángulo más medio trazo por lado."""
    medio = (dibujo.get("width") or 0) / 2 if dibujo.get("color") else 0
    return dibujo["rect"] + (-medio, -medio, medio, medio)


def dentro_de_los_margenes(pagina: pymupdf.Page) -> None:
    """Todo lo dibujado (con el grosor de los trazos) y todo el texto queda a 1 cm del borde."""
    util = pymupdf.Rect(CM, CM, 595 - CM, 842 - CM) + (-0.01, -0.01, 0.01, 0.01)
    for dibujo in pagina.get_drawings():
        assert con_grosor(dibujo) in util, dibujo["rect"]
    for texto, caja in palabras(pagina):
        assert caja in util, (texto, caja)


def revisar_diagramacion(doc: pymupdf.Document) -> None:
    """Nada fuera de los márgenes ni del marco; ningún texto se sale de su sección o
    de su columna, ni se monta sobre otro (con las medidas de su escala)."""
    for pagina in doc:
        assert (pagina.rect.width, pagina.rect.height) == (595, 842)
        g = geometria_de(pagina)
        dentro_de_los_margenes(pagina)
        cajas = secciones(pagina)
        borde = marco(pagina)
        assert borde.y1 <= g.LIMITE_INFERIOR + 0.01
        for seccion in cajas:
            assert seccion in borde, seccion
        lista = palabras(pagina)
        assert lista
        for texto, caja in lista:
            assert any(caja in s + (-0.3, -0.3, 0.3, 0.3) for s in cajas), (texto, caja)
        # Superposiciones: barrido por y.
        lista.sort(key=lambda p: p[1].y0)
        for i, (texto, caja) in enumerate(lista):
            for otro, caja_otra in lista[i + 1:]:
                if caja_otra.y0 >= caja.y1:
                    break
                interseccion = caja & caja_otra
                assert interseccion.is_empty or interseccion.get_area() < 0.01, (texto, otro)
        # En la tabla de ítems (la sección del encabezado "Unitario"), cada palabra
        # queda dentro de una columna, sin cruzar los separadores punteados.
        items = [s for s in cajas if any(t == "Unitario" and c in s for t, c in lista)]
        columnas = columnas_de(pagina, g) if items else []
        for seccion in items:
            for texto, caja in lista:
                if caja in seccion:
                    assert any(x0 - 0.3 <= caja.x0 and caja.x1 <= x1 + 0.3
                               for x0, x1 in columnas), (texto, caja)


def _cuotas(n: int, neto: Decimal) -> list[dict]:
    cada = (neto / n).quantize(Decimal("0.01"))
    cuotas = [
        {"fecha_vencimiento": f"{2026 + (9 + i) // 12}-{(9 + i) % 12 + 1:02d}-12",
         "monto": str(cada)}
        for i in range(n)
    ]
    cuotas[-1]["monto"] = str(neto - cada * (n - 1))
    return cuotas


# ───────────────────────────── ejemplo completo ─────────────────────────────


def test_a4_una_pagina_con_los_textos_de_sunat():
    doc = abrir(datos_ejemplo())
    assert doc.page_count == 1
    pagina = doc[0]
    assert (pagina.rect.width, pagina.rect.height) == (595, 842)
    texto = texto_unido(doc)
    for esperado in (
        "PRELIMINAR DE FACTURA ELECTRÓNICA",
        "TRANSPORTES EJEMPLO E.I.R.L.",
        "AV. LOS PINOS 123 URB. LAS FLORES SECTOR CENTRAL",
        "LA LIBERTAD - TRUJILLO - TRUJILLO",
        "FACTURA ELECTRONICA",
        "RUC: 20999999991",
        "Forma de pago : Crédito",
        "Fecha de Emisión", "12/09/2026",
        "Señor(es)", "AGRICOLA DE PRUEBA S.A.C.",
        "20888888882",
        "Dirección del Receptor de la factura",
        "Establecimiento del Emisor",
        "Tipo de Moneda", "SOLES", "Observación",
        "Cantidad", "Unidad Medida", "Descripción", "Valor Unitario", "ICBPER",
        "1.00", "UNIDAD", "16380.00",
        "Sub Total Ventas : S/ 16,380.00",
        "IGV : S/ 2,948.40",
        "Monto de Redondeo : S/ 0.00",
        "Importe Total : S/ 19,328.40",
        "Información de la detracción",
        "Operación sujeta al Sistema de Pago de Obligaciones Tributarias con el Gobierno Central",
        "Bien o Servicio:", "026 Servicio de transporte de personas",
        "Medio Pago:", "003 Transferencia de fondos",
        "Nro. Cta. Banco de la Nación:", "00000000000",
        "Porcentaje de detracción:", "10.00", "Monto detracción:", "S/ 1932.84",
        "Información del crédito", "Monto neto pendiente de pago", "S/ 17,395.56",
        "Total de Cuotas",
        "Nº Cuota", "Fec. Venc.", "Monto", "12/10/2026", "17,395.56",
    ):
        assert esperado in texto, esperado
    # El código y el texto de la detracción van separados por dos espacios, como SUNAT.
    assert "026  Servicio de transporte de personas" in pagina.get_text()
    assert " " not in pagina.get_text()


def test_sin_numero_marca_de_agua_letras_pie_ni_botones():
    doc = abrir(datos_ejemplo())
    texto = texto_plano(doc)
    for ausente in ("P-0001", "N°", "SON:", "DIECINUEVE MIL", "Operaciones Gratuitas",
                    "Documento preliminar", "validez tributaria", "Página", "Retroceder",
                    "Emitir", "Cerrar"):
        assert ausente not in texto, ausente
    # La palabra "PRELIMINAR" solo está en el título (sin marca de agua).
    assert [s["text"] for s in spans(doc[0]) if "PRELIMINAR" in s["text"]] == [
        "PRELIMINAR DE FACTURA ELECTRÓNICA"
    ]
    for bloque in doc[0].get_text("dict")["blocks"]:
        for linea in bloque.get("lines", []):
            assert linea["dir"] == (1.0, 0.0)  # todo el texto es horizontal


def test_el_numero_interno_va_en_los_metadatos():
    meta = abrir(datos_ejemplo()).metadata
    assert meta["title"] == "Preliminar de factura P-0001"
    assert "P-0001" in meta["subject"] and "P-0001" in meta["keywords"]
    assert "AGRICOLA DE PRUEBA S.A.C." in meta["subject"]


def test_fuentes_vera_incrustadas_como_subconjunto():
    doc = abrir(datos_ejemplo())
    fuentes = {f[3]: f for f in doc[0].get_fonts()}
    nombres = set(fuentes)
    assert {"Helvetica", "Helvetica-Bold", "Courier-Bold"} <= nombres
    vera = [n for n in nombres if "Vera" in n]
    assert len(vera) == 2
    originales = {"Roman": bytes_fuente("vera"), "Bold": bytes_fuente("verabd")}
    for nombre in vera:
        prefijo, _, base = nombre.partition("+")
        assert len(prefijo) == 6 and prefijo.isupper()  # marca de subconjunto
        xref, ext = fuentes[nombre][0], fuentes[nombre][1]
        assert ext == "ttf"
        contenido = doc.extract_font(xref)[3]
        original = originales["Bold" if "Bold" in base else "Roman"]
        assert 0 < len(contenido) < len(original) / 2  # solo los caracteres usados
    # Sin fuentes del sistema: nada más que lo anterior.
    assert len(nombres) == 5


def test_fuentes_empaquetadas_con_su_licencia():
    carpeta = resources.files("bovapp.services.preliminares").joinpath("fuentes")
    archivos = {p.name for p in carpeta.iterdir()}
    assert {"Vera.ttf", "VeraBd.ttf", "bitstream-vera-license.txt"} <= archivos
    licencia = carpeta.joinpath("bitstream-vera-license.txt").read_text(encoding="utf-8")
    assert "Bitstream" in licencia
    for nombre in FUENTES_TTF:
        fuente = pymupdf.Font(fontbuffer=bytes_fuente(nombre))
        assert "Vera" in fuente.name
        assert fuente.has_glyph(ord("Ñ")) and fuente.has_glyph(ord("º"))


@pytest.mark.parametrize("nombre", ["vera", "verabd", "helv", "hebo", "cobo"])
def test_ancho_mide_exactamente_lo_mismo_que_pymupdf(nombre):
    """`ancho` suma avances guardados por carácter (es mucho más rápido) y da
    exactamente el mismo número que `Font.text_length`: el ajuste no cambia."""
    latin1 = "".join(map(chr, range(0x20, 0x7F))) + "".join(map(chr, range(0xA1, 0x100)))
    for texto in ("", "AGRICOLA DE PRUEBA S.A.C.", "ÑANDÚ «A» ° ¿?", "Nº Cuota",
                  "S/ 1,932.84", latin1):
        for tam in (6.45, G.T_TEXTO, G.T_MONO, G.T_TOTAL, G.T_TITULO):
            limpio = texto_pdf(texto)  # lo que medía `ancho` antes (sin el guion suave)
            assert ancho(texto, nombre, tam) == fuente(nombre).text_length(limpio, fontsize=tam)


# ───────────────────────────── ajuste a la hoja A4 ─────────────────────────────


def test_a4_con_margenes_de_un_centimetro_y_el_alto_aprovechado():
    """El marco usa casi todo el ancho entre márgenes de 1 cm y la preliminar habitual
    (un ítem, crédito con una cuota y detracción) llena el alto en una sola hoja."""
    doc = abrir(datos_ejemplo())
    assert doc.page_count == 1
    pagina = doc[0]
    ocupado = con_grosor({"rect": marco(pagina), "color": sunat.C_MARCO, "width": PX})
    assert ocupado.x0 == pytest.approx(CM, abs=0.01)
    assert ocupado.y0 == pytest.approx(CM, abs=0.01)
    assert ocupado.x1 == pytest.approx(595 - CM, abs=0.01)
    assert ocupado.x0 >= 28 and ocupado.y0 >= 28 and ocupado.x1 <= 595 - 28
    # Abajo queda al menos el margen y no un hueco grande.
    assert 28 <= 842 - ocupado.y1 <= 60
    dentro_de_los_margenes(pagina)


def test_letra_agrandada_por_un_factor_unico():
    """Texto base de 8 pt o más; título, totales y "Señor(es)" en la proporción del portal."""
    assert G.T_TEXTO >= 7.8
    assert math.isclose(G.PX, 0.645 * G.ESCALA)
    assert 1.22 <= G.ESCALA <= 1.30
    assert math.isclose(G.T_TITULO / G.T_TEXTO, 13 / 10)
    assert math.isclose(G.T_TOTAL / G.T_TEXTO, 12 / 10)
    pagina = abrir(datos_ejemplo())[0]
    tamanos = [s["size"] for s in spans(pagina)]
    assert min(tamanos) >= 7.8
    assert max(tamanos) == pytest.approx(G.T_TITULO)
    assert span_de(pagina, "PRELIMINAR DE FACTURA ELECTRÓNICA")["size"] == pytest.approx(
        G.T_TITULO)
    assert span_de(pagina, "Sub Total Ventas")["size"] == pytest.approx(G.T_TEXTO)
    assert span_de(pagina, "Cantidad")["size"] == pytest.approx(G.T_TEXTO)


def test_secciones_con_los_altos_del_portal_por_un_unico_factor():
    """Lo vertical es el portal agrandado por ESCALA: altos y separaciones de cada
    sección. Lo horizontal ocupa el ancho entre los márgenes."""
    pagina = abrir(datos_ejemplo())[0]
    secs = secciones(pagina)
    assert len(secs) == len(ALTOS_PORTAL)
    for r, alto in zip(secs, ALTOS_PORTAL, strict=True):
        assert r.height == pytest.approx(alto * G.ESCALA, abs=0.03)
    for a, b, separacion in zip(secs, secs[1:], SEPARACIONES_PORTAL, strict=False):
        assert b.y0 - a.y1 == pytest.approx(separacion * G.ESCALA, abs=0.03)
    borde = marco(pagina)
    for i, r in enumerate(secs):
        assert r in borde
        if i == 5:  # la detracción es algo más angosta, como en el portal
            assert secs[4].x0 < r.x0 and r.x1 < secs[4].x1
        else:
            assert (r.x0, r.x1) == pytest.approx(G.SEC_X, abs=0.01)
    # El marco va 5.5 px por fuera de las secciones, también abajo (sin botones).
    assert secs[0].x0 - borde.x0 == pytest.approx(5.5 * PX, abs=0.01)
    assert secs[0].y0 - borde.y0 == pytest.approx(5.5 * PX, abs=0.01)
    assert borde.y1 - secs[-1].y1 == pytest.approx(5.5 * PX, abs=0.01)


def test_receptor_etiquetas_dos_puntos_y_valores_no_chocan():
    """La columna de etiquetas mide la más ancha ("Establecimiento"), los ":" van
    alineados y los valores llegan hasta antes de "Forma de pago : ..."."""
    for datos in (datos_ejemplo(), _largos()):
        pagina = abrir(datos)[0]
        receptor = secciones(pagina)[2]
        lista = spans_en(pagina, receptor)
        forma = span_de(pagina, "Forma de pago : Crédito")
        assert forma["bbox"][2] == pytest.approx(G.FORMA_PAGO_FIN, abs=0.2)
        assert forma["bbox"][2] <= receptor.x1 - 4
        etiquetas = [s for s in lista if s["origin"][0] == pytest.approx(G.TEXTO_X)]
        dos_puntos = [s for s in lista if s["text"] == ":"]
        valores = [s for s in lista if s["origin"][0] in (pytest.approx(G.REC_VALOR_X),
                                                          pytest.approx(G.SENOR_X))]
        assert {s["text"] for s in etiquetas} >= {"Establecimiento", "Dirección del", "Emisión"}
        assert len(dos_puntos) == 7
        assert len(etiquetas) + len(dos_puntos) + len(valores) + 1 == len(lista)
        for s in etiquetas:
            assert s["bbox"][2] + 4 <= G.REC_DOSP_X
        for s in dos_puntos:
            assert s["origin"][0] == pytest.approx(G.REC_DOSP_X)
            assert s["bbox"][2] + 4 <= G.REC_VALOR_X
        fin_valores = G.REC_VALOR_X + G.REC_VALOR_ANCHO
        assert fin_valores + 10 <= forma["bbox"][0]
        for s in valores:
            assert s["bbox"][2] <= fin_valores + 0.01, s["text"]


def test_emisor_se_ajusta_antes_del_recuadro_del_documento():
    for datos in (datos_ejemplo(), _largos()):
        pagina = abrir(datos)[0]
        emisor = secciones(pagina)[1]
        x0, x1 = G.CAJA_DOC_X
        caja = [d["rect"] for d in pagina.get_drawings()
                if d.get("color") == pytest.approx(sunat.C_CAJA_DOC, abs=0.01)]
        assert len(caja) == 1 and caja[0] in emisor
        for s in spans_en(pagina, emisor):
            if s["origin"][0] == pytest.approx(G.TEXTO_X):
                assert s["bbox"][2] + 4 <= x0, s["text"]
            else:  # "FACTURA ELECTRONICA" y el RUC, centrados en el recuadro
                assert x0 + 4 <= s["bbox"][0] and s["bbox"][2] <= x1 - 4
                assert (s["bbox"][0] + s["bbox"][2]) / 2 == pytest.approx((x0 + x1) / 2, abs=0.2)
                assert pymupdf.Rect(s["bbox"]) in caja[0]
    # La dirección de un emisor largo ocupa varios renglones.
    pagina = abrir(_largos())[0]
    assert len([s for s in spans_en(pagina, secciones(pagina)[1])
                if s["text"].startswith(("AV. LOS PINOS", "FLORES", "PINOS"))]) >= 2


def _encabezados_items(pagina: pymupdf.Page) -> list[dict]:
    lista = [s for s in spans(pagina) if s["font"] == "Helvetica-Bold"]
    return sorted(lista, key=lambda s: s["origin"][0])


def test_columnas_de_items_llenan_el_ancho_y_sus_encabezados_entran():
    columnas = G.COLUMNAS
    assert columnas[0].x0 == pytest.approx(G.ITEMS_LINEA_X[0])
    assert columnas[-1].x1 == pytest.approx(G.ITEMS_LINEA_X[1])
    assert G.SEC_X[0] < G.ITEMS_LINEA_X[0] < G.ITEMS_LINEA_X[1] < G.SEC_X[1]
    for a, b in zip(columnas, columnas[1:], strict=False):
        assert a.x1 == pytest.approx(b.x0)
    # La descripción se lleva el ancho que dejan las demás.
    assert max(columnas, key=lambda c: c.x1 - c.x0) is columnas[2]
    pagina = abrir(datos_ejemplo())[0]
    encabezados = _encabezados_items(pagina)
    assert [s["text"] for s in encabezados] == list(sunat.ENCABEZADOS_ITEMS)
    for columna, s in zip(columnas, encabezados, strict=True):
        assert columna.x0 + 2 <= s["bbox"][0] and s["bbox"][2] <= columna.x1 - PX - 2


def test_celdas_de_items_centradas_como_chrome():
    """La descripción del ejemplo ocupa cuatro renglones, como en el portal; las
    otras celdas bajan media interlínea por renglón de más (17 px con cuatro)."""
    pagina = abrir(datos_ejemplo())[0]
    descripcion = G.COLUMNAS[2]
    lineas = [s for s in spans(pagina) if s["font"] == "Helvetica"
              and s["origin"][0] == pytest.approx(descripcion.ancla)]
    assert len(lineas) == 4
    primera = lineas[0]["origin"][1]
    for a, b in zip(lineas, lineas[1:], strict=False):
        assert b["origin"][1] - a["origin"][1] == pytest.approx(G.ITEM_LINEA, abs=0.01)
    for texto in ("1.00", "UNIDAD", "16380.00", "0.00"):
        s = span_de(pagina, texto, secciones(pagina)[3])
        assert s["origin"][1] == pytest.approx(primera + 17 * PX, abs=0.05), texto
    # Cantidad, unidad e ICBPER centradas; el valor unitario a la derecha.
    for indice, texto in ((0, "1.00"), (1, "UNIDAD"), (4, "0.00")):
        s = span_de(pagina, texto, secciones(pagina)[3])
        centro = (s["bbox"][0] + s["bbox"][2]) / 2
        assert centro == pytest.approx(G.COLUMNAS[indice].ancla, abs=0.2)
    assert span_de(pagina, "16380.00")["bbox"][2] == pytest.approx(G.COLUMNAS[3].ancla,
                                                                   abs=0.2)


@pytest.mark.parametrize(("cantidad", "valor"), [
    ("1", "123456789.1234"), ("1", "12345678.123456"), ("1234567.89", "1"),
    ("0.0001", "9999999999999.99"),
])
def test_cantidad_y_valor_unitario_largos_no_se_parten(cantidad, valor):
    """Antes "123456789.1234" salía como "123456789.123" y "4" en dos renglones (el
    primero se leía como otra cifra): la columna del número crece lo necesario y la
    descripción le cede ese ancho."""
    datos = datos_ejemplo()
    datos["items"][0].update(cantidad=cantidad, valor_unitario=valor)
    doc = abrir(datos)
    pagina = doc[0]
    g = geometria_de(pagina)
    textos = [s["text"] for s in spans_en(pagina, secciones(pagina)[3])]
    numeros = (numero_flexible(Decimal(cantidad)), numero_flexible(Decimal(valor)))
    for numero in numeros:
        assert numero in textos, numero
    columnas = columnas_de(pagina, g)
    normales = [(c.x0, c.x1 - g.PX) for c in g.COLUMNAS]
    anchos = [x1 - x0 for x0, x1 in columnas]
    normales_anchos = [x1 - x0 for x0, x1 in normales]
    for j, numero in zip((0, 3), numeros, strict=True):
        if ancho(numero, sunat.F_ARIAL, g.T_TEXTO) > g.COLUMNAS[j].ancho:
            assert anchos[j] > normales_anchos[j] + 0.01  # crece
        else:
            assert anchos[j] == pytest.approx(normales_anchos[j], abs=0.01)
    assert anchos[1] == pytest.approx(normales_anchos[1], abs=0.01)
    assert anchos[4] == pytest.approx(normales_anchos[4], abs=0.01)
    assert sum(anchos) == pytest.approx(sum(normales_anchos), abs=0.01)  # la descripción cede
    assert anchos[2] > 150
    revisar_diagramacion(doc)


def test_receptor_y_totales_con_sus_fuentes_y_colores():
    pagina = abrir(datos_ejemplo())[0]
    senor = span_de(pagina, "AGRICOLA DE PRUEBA S.A.C.")
    assert senor["font"] == "Courier-Bold" and senor["size"] == pytest.approx(G.T_MONO)
    assert senor["color"] == 0x2C2C2C
    total = span_de(pagina, "S/ 19,328.40")
    assert "Vera" in total["font"] and total["size"] == pytest.approx(G.T_TOTAL)
    assert total["color"] == 0x676767
    assert "Bold" in span_de(pagina, "20888888882")["font"]
    assert "Bold" not in span_de(pagina, "Sub Total Ventas")["font"]
    assert span_de(pagina, "Descripción")["font"] == "Helvetica-Bold"


def test_totales_en_cajas_con_etiqueta_y_dos_puntos_alineados():
    datos = datos_ejemplo()
    datos["items"][0]["valor_unitario"] = "9999999.99"
    pagina = abrir(datos)[0]
    seccion = secciones(pagina)[4]
    lista = spans_en(pagina, seccion)
    cajas = sorted((d["rect"] for d in pagina.get_drawings()
                    if d.get("fill") == pytest.approx(sunat.C_INPUT_BORDE_INF, abs=0.01)),
                   key=lambda r: r.y0)
    assert len(cajas) == len(sunat.ETIQUETAS_TOTALES)
    for etiqueta, borde_inferior in zip(sunat.ETIQUETAS_TOTALES, cajas, strict=True):
        caja = pymupdf.Rect(G.TOT_CAJA_X[0], borde_inferior.y1 - G.TOT_CAJA_ALTO,
                            G.TOT_CAJA_X[1], borde_inferior.y1)
        assert caja in seccion
        fila = sorted((s for s in lista if caja.y0 < s["origin"][1] < caja.y1),
                      key=lambda s: s["origin"][0])
        assert [s["text"] for s in fila][:2] == [etiqueta, ":"]
        nombre, dos_puntos, valor = fila
        assert nombre["bbox"][2] == pytest.approx(G.TOT_ETIQ_FIN, abs=0.2)
        assert nombre["bbox"][2] < dos_puntos["bbox"][0]
        assert dos_puntos["bbox"][2] < caja.x0
        assert valor["text"].startswith("S/ ")
        assert valor["origin"][0] == pytest.approx(G.TOT_VALOR_X)
        assert valor["bbox"][2] <= caja.x1 - 10  # el monto más largo entra con aire
        base = valor["origin"][1]
        assert caja.y0 < base - 0.72 * valor["size"] and base + 0.2 * valor["size"] < caja.y1
    revisar_diagramacion(pagina.parent)


def test_diagramacion_del_ejemplo_sin_solapes():
    revisar_diagramacion(abrir(datos_ejemplo()))


# ───────────────────────────── variantes ─────────────────────────────


def test_contado_sin_credito_ni_cuotas():
    datos = datos_ejemplo()
    datos["forma_pago"] = "contado"
    doc = abrir(datos)
    texto = texto_plano(doc)
    assert "Forma de pago : Contado" in texto
    assert "Información del crédito" not in texto and "Nº Cuota" not in texto
    assert "Información de la detracción" in texto
    pagina = doc[0]
    secs = secciones(pagina)
    assert len(secs) == 6
    # El marco cierra debajo de la detracción.
    assert marco(pagina).y1 == pytest.approx(secs[-1].y1 + G.MARCO_HOLGURA, abs=0.01)
    # "Contado" termina donde termina "Crédito": alineada a la derecha.
    assert span_de(pagina, "Forma de pago : Contado")["bbox"][2] == pytest.approx(
        G.FORMA_PAGO_FIN, abs=0.2)
    revisar_diagramacion(doc)


def test_sin_detraccion_el_credito_sube():
    datos = datos_ejemplo()
    datos["detraccion"]["aplica"] = "no"
    doc = abrir(datos)
    texto = texto_plano(doc)
    assert "Información de la detracción" not in texto and "Nro. Cta." not in texto
    assert "S/ 19,328.40" in texto and "Información del crédito" in texto
    secs = secciones(doc[0])
    assert len(secs) == 7
    totales, credito = secs[4], secs[5]
    assert credito.y0 == pytest.approx(totales.y1 + G.SEP_TRAS_TOTALES, abs=0.01)
    revisar_diagramacion(doc)


def test_contado_y_sin_detraccion_solo_totales():
    datos = datos_ejemplo()
    datos["forma_pago"] = "contado"
    datos["detraccion"]["aplica"] = "no"
    doc = abrir(datos)
    secs = secciones(doc[0])
    assert len(secs) == 5
    assert marco(doc[0]).y1 == pytest.approx(secs[-1].y1 + G.MARCO_HOLGURA, abs=0.01)
    revisar_diagramacion(doc)


def test_varias_cuotas_repartidas_en_tres_grupos():
    datos = datos_ejemplo()
    datos["cuotas"] = _cuotas(7, Decimal("17395.56"))
    doc = abrir(datos)
    assert doc.page_count == 1
    pagina = doc[0]
    texto = texto_plano(doc)
    assert texto.count("Nº Cuota") == 3
    for cuota in datos["cuotas"]:
        anio, mes, dia = cuota["fecha_vencimiento"].split("-")
        assert f"{dia}/{mes}/{anio}" in texto
    seccion = secciones(pagina)[-1]
    # 1, 2 y 3 en la primera fila; 4 en la segunda fila del grupo 1, bajo la 1.
    numeros = {s["text"].strip(): s for s in spans_en(pagina, seccion)
               if s["text"].strip().isdigit()}
    for n in ("1", "2", "3", "4", "5", "6", "7"):
        assert n in numeros, n
    uno, cuatro, siete = numeros["1"], numeros["4"], numeros["7"]
    assert cuatro["origin"][1] == pytest.approx(uno["origin"][1] + G.CUO_PASO, abs=0.05)
    assert siete["origin"][1] == pytest.approx(uno["origin"][1] + 2 * G.CUO_PASO, abs=0.05)
    centro = (uno["bbox"][0] + uno["bbox"][2]) / 2
    assert (cuatro["bbox"][0] + cuatro["bbox"][2]) / 2 == pytest.approx(centro, abs=0.05)
    negros = _recuadros_cuotas(pagina, seccion)
    for numero, recuadro in zip(("1", "2", "3"), negros, strict=True):
        assert recuadro.x0 < numeros[numero]["bbox"][0] < recuadro.x1
    # La sección de cuotas crece dos filas.
    assert seccion.height == pytest.approx(G.CUO_ALTO + 2 * G.CUO_PASO, abs=0.02)
    total = [s for s in spans(pagina) if s["text"].strip() == "7"
             and s["origin"][0] == pytest.approx(G.CRE_VALOR_X, abs=0.01)]
    assert len(total) == 1  # "Total de Cuotas : 7"
    revisar_diagramacion(doc)


def _recuadros_cuotas(pagina: pymupdf.Page, seccion: pymupdf.Rect) -> list[pymupdf.Rect]:
    return sorted(
        (d["rect"] for d in pagina.get_drawings()
         if d.get("fill") is None and d.get("color") == pytest.approx(sunat.NEGRO)
         and d["rect"] in seccion),
        key=lambda r: r.x0,
    )


@pytest.mark.parametrize("valor", ["900", "3520", "16380", "9999999.99", "8000000000"])
def test_tres_tablas_de_cuotas_repartidas_en_el_ancho(valor):
    """Las tres tablas quedan en orden, separadas y repartidas en la sección; en
    cada una, el número va centrado bajo "Nº Cuota", la fecha bajo "Fec. Venc." y
    el monto termina donde termina "Monto"."""
    datos = datos_ejemplo()
    datos["items"][0]["valor_unitario"] = valor
    datos["detraccion"]["aplica"] = "si"
    pagina = abrir(datos)[0]
    seccion = secciones(pagina)[-1]
    negros = _recuadros_cuotas(pagina, seccion)
    assert len(negros) == 3
    for a, b in zip(negros, negros[1:], strict=False):
        assert b.x0 - a.x1 >= 8  # separadas
    # Repartidas: la del medio cruza el centro y los costados quedan parejos.
    assert negros[1].x0 < (seccion.x0 + seccion.x1) / 2 < negros[1].x1
    izquierda, derecha = negros[0].x0 - seccion.x0, seccion.x1 - negros[2].x1
    assert izquierda > 4 and derecha > 4 and abs(izquierda - derecha) < 15
    enc = sorted((s for s in spans_en(pagina, seccion)
                  if s["origin"][1] == pytest.approx(seccion.y0 + G.CUO_BASE_ENC)),
                 key=lambda s: s["origin"][0])
    assert [s["text"] for s in enc] == list(sunat.ENCABEZADOS_CUOTAS) * 3
    for i, recuadro in enumerate(negros):
        numero, fecha, monto = enc[3 * i: 3 * i + 3]
        for s in (numero, fecha, monto):
            assert recuadro.x0 + PX <= s["bbox"][0] and s["bbox"][2] <= recuadro.x1
        assert numero["bbox"][2] + 3 <= fecha["bbox"][0]
        assert fecha["bbox"][2] + 3 <= monto["bbox"][0]
    fila = {s["text"]: s for s in spans_en(pagina, seccion)
            if s["origin"][1] == pytest.approx(seccion.y0 + G.CUO_BASE_FILA)}
    numero, fecha, monto = enc[:3]
    cuota = next(t for t in fila if "," in t or "." in t)
    centro = (numero["bbox"][0] + numero["bbox"][2]) / 2
    assert (fila["1"]["bbox"][0] + fila["1"]["bbox"][2]) / 2 == pytest.approx(centro, abs=0.1)
    assert fila["12/10/2026"]["origin"][0] == pytest.approx(fecha["origin"][0], abs=0.01)
    assert fila[cuota]["bbox"][2] == pytest.approx(monto["bbox"][2], abs=0.05)
    revisar_diagramacion(pagina.parent)


def test_36_cuotas_con_montos_grandes_no_se_montan():
    datos = datos_ejemplo()
    datos["items"][0]["valor_unitario"] = "9999999.99"
    entrada = PreliminarEntrada.model_validate(datos)
    calc = calcular(entrada)
    datos["cuotas"] = _cuotas(36, calc.monto_neto_pendiente)
    doc = abrir(datos)
    assert doc.page_count == comprobar_diagramacion(PreliminarEntrada.model_validate(datos))
    assert texto_plano(doc).count("12/09/2029") == 1
    assert texto_plano(doc).count("Nº Cuota") == 3
    revisar_diagramacion(doc)


def test_cuotas_de_miles_de_millones_en_las_tres_tablas():
    """Si ni el contenido de las tres tablas entra (montos de miles de millones),
    van pegadas y centradas, sin montarse ni salirse de la sección."""
    datos = datos_ejemplo()
    datos["items"][0]["valor_unitario"] = "8000000000"
    calc = calcular(PreliminarEntrada.model_validate(datos))
    datos["cuotas"] = _cuotas(3, calc.monto_neto_pendiente)
    doc = abrir(datos)
    assert doc.page_count == 1
    assert texto_plano(doc).count("2,832,000,000.00") == 3
    revisar_diagramacion(doc)


@pytest.mark.parametrize(
    ("monto", "esperado", "comprimida"),
    [("330", "S/ 38.94", False), ("16380", "S/ 1932.84", False),
     ("9999999.99", "S/ 1180000.00", False), ("8000000000", "S/ 944000000.00", True)],
)
def test_fila_de_la_cuenta_de_detracciones(monto, esperado, comprimida):
    """La cuenta, el porcentaje y el monto van uno tras otro con las separaciones
    medidas; con montos de muchas cifras se achican, sin salirse ni montarse."""
    datos = datos_ejemplo()
    datos["items"][0]["valor_unitario"] = monto
    datos["detraccion"]["aplica"] = "si"
    pagina = abrir(datos)[0]
    seccion = secciones(pagina)[5]
    cuenta = span_de(pagina, "00000000000", seccion)
    assert cuenta["origin"][0] == pytest.approx(G.DET_VALOR_X)
    fila = sorted((s for s in spans_en(pagina, seccion)
                   if s["origin"][1] == pytest.approx(cuenta["origin"][1])
                   and s["origin"][0] >= cuenta["origin"][0]),
                  key=lambda s: s["origin"][0])
    assert [s["text"] for s in fila] == ["00000000000", "Porcentaje de detracción:", "10.00",
                                         "Monto detracción:", esperado]
    for a, b, separacion in zip(fila[:-1], fila[1:], G.DET_SEPARACIONES, strict=True):
        hueco = b["origin"][0] - (a["origin"][0] + ancho(a["text"], sunat.F_VERDANA,
                                                         G.T_TEXTO))
        assert hueco >= G.DET_SEPARACION_MIN - 0.01
        if not comprimida:
            assert hueco == pytest.approx(separacion, abs=0.01)
    assert fila[-1]["bbox"][2] <= G.DET_VALOR_FIN + 0.2
    revisar_diagramacion(pagina.parent)


def test_la_caja_de_items_cede_su_espacio_para_no_pasar_a_otra_hoja():
    """Una observación de cuatro renglones y nueve cuotas no entran con la caja de
    ítems de alto normal: la caja se achica (sin bajar de su contenido) y todo va
    en una hoja, con el marco hasta el margen inferior."""
    datos = datos_ejemplo()
    datos["observacion"] = "\n".join(f"RENGLON {i}" for i in range(1, 5))
    datos["cuotas"] = _cuotas(9, Decimal("17395.56"))
    entrada = PreliminarEntrada.model_validate(datos)
    doc = abrir(datos)
    assert doc.page_count == 1 == comprobar_diagramacion(entrada)
    pagina = doc[0]
    items = secciones(pagina)[3]
    normal = G.ITEMS_CONTENEDOR_MIN + 2 * G.ITEMS_PAD
    assert items.height < normal - 1
    assert marco(pagina).y1 == pytest.approx(G.LIMITE_INFERIOR, abs=0.01)
    assert "12/06/2027" in texto_plano(doc)  # la novena cuota
    revisar_diagramacion(doc)


# ───────────────────────────── escala según el contenido ─────────────────────────────


def _paginas_con(escala: float, datos: dict) -> int | None:
    """Hojas que ocupa la preliminar con esa escala (None si no entra)."""
    entrada = PreliminarEntrada.model_validate(datos)
    try:
        return len(sunat._diagramar_con(escala, entrada, calcular(entrada))[1])
    except ValueError:
        return None


def _tres_items() -> dict:
    datos = datos_ejemplo()
    item = datos["items"][0]
    datos["items"] = [{**item, "descripcion": item["descripcion"].replace("29 Y 30", semanas)}
                      for semanas in ("29 Y 30", "31 Y 32", "33 Y 34")]
    return datos


def _descripcion_de_12_renglones() -> dict:
    datos = datos_ejemplo()
    datos["items"][0]["descripcion"] = "\n".join(f"RENGLON {i}" for i in range(1, 13))
    return datos


def _observacion_de_500_caracteres() -> dict:
    datos = datos_ejemplo()
    datos["observacion"] = ("PAGO SUJETO A LA CONFORMIDAD DEL AREA DE RECURSOS HUMANOS. " * 9)[:500]
    return datos


def _con_cuotas(cantidad: int) -> dict:
    datos = datos_ejemplo()
    datos["cuotas"] = _cuotas(cantidad, Decimal("17395.56"))
    return datos


def test_la_preliminar_habitual_usa_la_escala_completa():
    entrada = PreliminarEntrada.model_validate(datos_ejemplo())
    assert sunat.escala_usada(entrada, calcular(entrada)) == sunat.ESCALA == sunat.ESCALAS[0]
    assert tuple(sorted(sunat.ESCALAS, reverse=True)) == sunat.ESCALAS
    assert sunat.ESCALAS[-1] == 1.0  # la letra de la impresión original (6.45 pt)


@pytest.mark.parametrize("armar", [_tres_items, _descripcion_de_12_renglones,
                                   _observacion_de_500_caracteres, lambda: _con_cuotas(19),
                                   lambda: _con_cuotas(36)],
                         ids=["tres_items", "descripcion_12", "observacion_500", "cuotas_19",
                              "cuotas_36"])
def test_con_mas_contenido_la_letra_se_achica_en_vez_de_pasar_a_otra_hoja(armar):
    """Antes del ajuste a A4 entraban en una hoja; con ESCALA pasan a dos (la primera
    medio vacía y la segunda casi solo con los totales). Van en una hoja con la mayor
    escala que lo permite, nunca más chica que la de la impresión original."""
    datos = armar()
    assert _paginas_con(sunat.ESCALA, datos) == 2
    assert _paginas_con(sunat.ESCALAS[-1], datos) == 1
    entrada = PreliminarEntrada.model_validate(datos)
    escala = sunat.escala_usada(entrada, calcular(entrada))
    assert sunat.ESCALAS[-1] <= escala < sunat.ESCALA
    # Es la mayor: con la siguiente más grande no entraba en una hoja.
    assert _paginas_con(sunat.ESCALAS[sunat.ESCALAS.index(escala) - 1], datos) != 1
    doc = abrir(datos)
    assert doc.page_count == 1 == comprobar_diagramacion(entrada)
    pagina = doc[0]
    g = geometria_de(pagina)
    assert escala == g.ESCALA
    assert span_de(pagina, "Sub Total Ventas")["size"] == pytest.approx(g.T_TEXTO)
    assert 842 - marco(pagina).y1 <= 60  # la hoja queda aprovechada
    revisar_diagramacion(doc)


@pytest.mark.parametrize("cuotas", [24, 36])
def test_emisor_y_detraccion_al_maximo_con_muchas_cuotas_entran_en_dos_hojas(cuotas):
    """El emisor (que se repite en cada hoja) y la detracción con todos sus campos al
    máximo en letras anchas, con 24 o 36 cuotas: con ESCALA los bloques del final no
    caben en una hoja; con una escala menor van en dos, como antes del ajuste a A4."""
    datos = datos_ejemplo()
    datos["emisor"].update({
        "razon_social": ("WWWWWWW MMMMMMMM " * 20)[:200],
        "direccion": ("AV. MMMMMMMMMM WWWWWWWWW 123 " * 10)[:250],
        "urbanizacion": ("MMMMMMM WWWWWW " * 10)[:120],
        "departamento": ("MMMMMMM WWWW " * 10)[:80],
        "provincia": ("MMMMMMM WWWW " * 10)[:80],
        "distrito": ("MMMMMMM WWWW " * 10)[:80],
    })
    datos["detraccion"].update({
        "aplica": "si", "cuenta_banco_nacion": "00-123-456789",
        "leyenda": ("MMMMMMM WWWWWWW " * 20)[:200],
        "bien_servicio": ("MMMMMMM WWWWWWW " * 10)[:120],
        "medio_pago": ("MMMMMMM WWWWWWW " * 10)[:120],
    })
    calc = calcular(PreliminarEntrada.model_validate(datos))
    datos["cuotas"] = _cuotas(cuotas, calc.monto_neto_pendiente)
    assert _paginas_con(sunat.ESCALA, datos) is None
    doc = abrir(datos)
    assert doc.page_count == 2
    assert texto_plano(doc).count("Nº Cuota") == 3
    revisar_diagramacion(doc)


# ───────────────────────────── muchos ítems y textos largos ─────────────────────────────


def test_200_items_se_reparten_en_paginas():
    datos = datos_ejemplo()
    datos["items"] = [
        {"cantidad": i + 1, "unidad": "VIAJE",
         "descripcion": f"ITEM {i + 1}: " + "TRASLADO DE PERSONAL A FUNDO " * (1 + i % 4),
         "valor_unitario": "100"}
        for i in range(200)
    ]
    entrada = PreliminarEntrada.model_validate(datos)
    pdf = renderizar_pdf(entrada)
    doc = pymupdf.open(stream=pdf, filetype="pdf")
    assert doc.page_count > 1
    assert comprobar_diagramacion(entrada) == doc.page_count
    # Nunca más hojas que con la letra de la impresión original (con ESCALA serían más).
    assert doc.page_count == _paginas_con(sunat.ESCALAS[-1], datos) < _paginas_con(sunat.ESCALA,
                                                                                   datos)
    assert len(pdf) < 200_000  # el contenido de cada página va en un solo flujo
    paginas = [p.get_text() for p in doc]
    for n, texto in enumerate(paginas):
        assert doc[n].rect.width == 595 and doc[n].rect.height == 842
        assert "PRELIMINAR DE FACTURA ELECTRÓNICA" in texto
        assert "RUC: 20999999991" in texto  # el emisor se repite en cada página
        assert "Página" not in texto
        assert ("Importe Total" in texto) == (n == doc.page_count - 1)
    # El receptor solo va en la primera página.
    assert sum("Señor(es)" in t for t in paginas) == 1
    todo = " ".join(" ".join(paginas).split())
    for i in range(1, 201):
        assert todo.count(f"ITEM {i}:") == 1, i
    revisar_diagramacion(doc)


def test_descripcion_mas_alta_que_una_hoja_se_corta_entre_paginas():
    datos = datos_ejemplo()
    # 160 renglones (1,900 caracteres) miden más de 1,400 pt: no caben en una hoja.
    datos["items"][0]["descripcion"] = "\n".join(f"RENGLON {i:03d}" for i in range(1, 161))
    datos["items"][0]["cantidad"] = 3
    doc = abrir(datos)
    assert doc.page_count >= 2
    todo = texto_plano(doc)
    for i in range(1, 161):
        assert todo.count(f"RENGLON {i:03d}") == 1, i
    assert todo.count("3.00") == 1  # la cantidad va solo con el primer tramo
    revisar_diagramacion(doc)


@pytest.mark.parametrize("descripcion", ["SERVICIO DE TRANSPORTE",
                                         "\n".join(f"LINEA {i}" for i in range(6))])
@pytest.mark.parametrize(("renglones", "escala"), [(44, 1.28), (52, 1.28), (60, 1.16),
                                                   (74, 1.0)])
def test_receptor_que_llena_la_primera_hoja_pasa_los_items_a_la_siguiente(renglones, escala,
                                                                          descripcion):
    """Una observación con muchos saltos deja menos espacio que la caja mínima de
    ítems: la primera hoja va sin ítems (nada se dibuja fuera de la hoja) y no hay
    error aunque la descripción tenga una sola línea. Desde unos 54 renglones el
    receptor ya no entra en una hoja con ESCALA y la letra se achica (hasta 75
    renglones, con la de la impresión original)."""
    datos = datos_ejemplo()
    datos["observacion"] = "\n".join(f"L{i}" for i in range(renglones))
    datos["items"][0]["descripcion"] = descripcion
    entrada = PreliminarEntrada.model_validate(datos)
    assert sunat.escala_usada(entrada, calcular(entrada)) == escala
    doc = abrir(datos)
    assert doc.page_count == 2 == comprobar_diagramacion(entrada)
    for pagina in doc:
        limite = geometria_de(pagina).LIMITE_INFERIOR
        for dibujo in pagina.get_drawings():
            assert dibujo["rect"].y1 <= limite + 0.01, dibujo["rect"]
    primera, segunda = (p.get_text() for p in doc)
    assert "Señor(es)" in primera and "Cantidad" not in primera
    assert "Cantidad" in segunda and "Importe Total" in segunda
    revisar_diagramacion(doc)


@pytest.mark.parametrize("renglones", [76, 110])
def test_receptor_mas_alto_que_la_hoja_da_un_error_claro(renglones):
    """Ni con la letra de la impresión original entran más de 75 renglones de
    observación (antes del ajuste a A4 eran 77: los márgenes de 1 cm quitan dos)."""
    datos = datos_ejemplo()
    datos["observacion"] = "\n".join(f"L{i}" for i in range(renglones))  # 110: 439 caracteres
    with pytest.raises(ValueError, match="acorta la observación"):
        comprobar_diagramacion(PreliminarEntrada.model_validate(datos))


def _largos() -> dict:
    datos = datos_ejemplo()
    datos["emisor"]["razon_social"] = ("EMPRESA DE TRANSPORTES TURISTICOS Y DE PERSONAL " * 5)[:200]
    datos["emisor"]["direccion"] = ("AV. LOS PINOS 123 URB. LAS FLORES MZ. A LOTE 5 " * 6)[:250]
    datos["emisor"]["urbanizacion"] = ("SECTOR CENTRAL ESPECIAL " * 6)[:120]
    datos["emisor"]["establecimiento"] = ("AV. LOS PINOS 123-SECTOR CENTRAL TRUJILLO " * 8)[:300]
    datos["cliente"]["razon_social"] = (
        "AGRICOLA INDUSTRIAL DE PRUEBA Y EXPORTACIONES DEL NORTE " * 4)[:200]
    datos["cliente"]["direccion"] = (
        "CAR. PANAMERICANA NORTE KM. 500 FUNDO EL EJEMPLO LA LIBERTAD " * 5)[:300]
    datos["observacion"] = ("PAGO SUJETO A LA CONFORMIDAD DEL AREA DE RECURSOS HUMANOS. " * 9)[:500]
    datos["items"] = [
        {"cantidad": "1234567.123456", "unidad": "WWWWWWWWWWWWWWWWWWWW",
         "descripcion": ("SERVICIO DE TRANSPORTE DE PERSONAL "
                         "PALABRAMUYLARGASINESPACIOSQUENOENTRAENUNALINEADELACOLUMNA ") * 20,
         "valor_unitario": "3.123456"},
        {"descripcion": "SERVICIO “ESPECIAL” – RUTA PERÚ …",
         "valor_unitario": "10"},
    ]
    datos["detraccion"].update({
        "aplica": "si", "cuenta_banco_nacion": "00-123-456789",
        "leyenda": ("Operación sujeta al Sistema de Pago de Obligaciones Tributarias con el "
                    "Gobierno Central y otras disposiciones complementarias de la SUNAT ")[:200],
        "bien_servicio": ("Servicio de transporte de personas por vía terrestre con unidades "
                          "propias y de terceros contratados ")[:120],
        "medio_pago": "Transferencia de fondos " * 5,
    })
    return datos


def test_textos_largos_no_se_salen_ni_se_montan():
    doc = abrir(_largos())
    revisar_diagramacion(doc)
    texto = texto_unido(doc)
    # Nada se oculta: la razón social del cliente ocupa los renglones que necesite.
    assert texto.count("AGRICOLA INDUSTRIAL DE PRUEBA Y EXPORTACIONES DEL NORTE") == 3
    assert "PALABRAMUYLARGA" in texto
    assert 'SERVICIO "ESPECIAL" - RUTA PERÚ ...' in texto
    pagina = doc[0]
    # La observación va en Verdana normal.
    for s in spans(pagina):
        if s["text"].startswith("PAGO SUJETO"):
            assert "Bold" not in s["font"]
    # Señor(es) de 4 renglones del ancho de los valores: la fila crece.
    renglones = [s for s in spans(pagina) if s["font"] == "Courier-Bold"]
    assert len(renglones) == 4
    for s in renglones:
        assert s["origin"][0] == pytest.approx(G.SENOR_X)
        assert s["bbox"][2] <= G.SENOR_X + G.SENOR_ANCHO + 0.01
    # Las filas de la detracción con textos largos se ajustan al ancho de los valores.
    ultima = doc[-1]
    for s in spans_en(ultima, secciones(ultima)[-3]):
        assert s["bbox"][2] <= G.DET_VALOR_FIN + 0.2, s["text"]


def test_el_pdf_es_determinista_salvo_fechas():
    entrada = PreliminarEntrada.model_validate(datos_ejemplo())
    a = pymupdf.open(stream=renderizar_pdf(entrada), filetype="pdf")[0].get_text()
    b = pymupdf.open(stream=renderizar_pdf(entrada), filetype="pdf")[0].get_text()
    assert a == b
