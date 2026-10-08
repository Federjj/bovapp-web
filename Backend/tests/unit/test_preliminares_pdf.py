"""PDF en formato "factura_sunat" y línea de comandos (render_pdf.py, cli.py).

El formato por defecto ("preliminar_sunat", la pantalla del portal SUNAT SOL)
se prueba en test_preliminares_pdf_sunat.py. Aquí todos los datos llevan
`formato="factura_sunat"` (la representación impresa de la factura, marcada
como preliminar). Verifica, abriendo el PDF generado con PyMuPDF:

- carta 612 x 792, solo las fuentes base 14 del original (Helvetica,
  Helvetica-Bold y Helvetica-Oblique) y los textos y montos esperados;
- que queda MARCADA como preliminar: "PRELIMINAR DE FACTURA", "N° P-0001",
  marca de agua y el aviso del pie, y que no aparecen "FACTURA ELECTRONICA"
  ni el pie de la representación impresa de SUNAT;
- la geometría de flujo del original (la tabla crece 9 pt por línea y el
  recuadro de totales empieza 3 pt debajo) y que ningún texto de la
  descripción se sale de su columna;
- el ajuste de línea (por palabras y después de un guion);
- variantes: contado, sin detracción, varias cuotas y muchos ítems (pasa a
  varias páginas sin romperse);
- que la marca de agua queda siempre dentro del marco (también en una
  preliminar corta) y que los signos tipográficos que no tiene la fuente
  (comillas curvas, rayas, "…") se dibujan con su equivalente y no como "·";
- que un contenido que no entra en la hoja da un error claro
  (`ErrorDiagramacion`) que se puede comprobar sin dibujar el PDF;
- que `renderizar_pdf` elige el dibujo según el formato (y que un formato
  desconocido es un error);
- la línea de comandos con el ejemplo ficticio incluido en el paquete.
"""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pymupdf
import pytest

from bovapp.services.preliminares import (
    ErrorDiagramacion,
    PreliminarEntrada,
    calcular,
    cli,
    comprobar_diagramacion,
    renderizar_pdf,
    texto_pdf,
)
from bovapp.services.preliminares.render_pdf import (
    COL_DESCRIPCION,
    DESC_ANCHO_MAX,
    F_NEGRITA,
    F_NORMAL,
    MARCA_TAM_MAX,
    VALOR_ANCHO_MAX,
    partir_lineas,
)

EJEMPLO = (
    Path(__file__).resolve().parents[2] / "src" / "bovapp" / "services" / "preliminares"
    / "ejemplo_entrada.json"
)


def datos_ejemplo(formato: str = "factura_sunat") -> dict:
    """El ejemplo del paquete, en el formato de este archivo (la factura impresa)."""
    datos = json.loads(EJEMPLO.read_text(encoding="utf-8"))
    datos["formato"] = formato
    return datos


def abrir(datos: dict) -> pymupdf.Document:
    pdf = renderizar_pdf(PreliminarEntrada.model_validate(datos))
    assert pdf.startswith(b"%PDF")
    return pymupdf.open(stream=pdf, filetype="pdf")


def textos(pagina: pymupdf.Page) -> list[dict]:
    salida = []
    for bloque in pagina.get_text("dict")["blocks"]:
        for linea in bloque.get("lines", []):
            for span in linea["spans"]:
                if span["text"].strip():
                    salida.append(span)
    return salida


def texto_plano(doc: pymupdf.Document) -> str:
    return "\n".join(p.get_text() for p in doc)


# ───────────────────────────── ejemplo completo ─────────────────────────────


def test_ejemplo_tiene_formato_carta_fuentes_y_textos():
    doc = abrir(datos_ejemplo())
    assert doc.page_count == 1
    pagina = doc[0]
    assert (pagina.rect.width, pagina.rect.height) == (612, 792)
    fuentes = {f[3] for f in pagina.get_fonts()}
    assert fuentes == {"Helvetica", "Helvetica-Bold", "Helvetica-Oblique"}

    texto = texto_plano(doc)
    for esperado in (
        "TRANSPORTES EJEMPLO E.I.R.L.",
        "PRELIMINAR DE FACTURA",
        "RUC: 20999999991",
        "N° P-0001",
        "Forma de pago: Crédito",
        "AGRICOLA DE PRUEBA S.A.C.",
        "20888888882",
        "12/09/2026",
        "SOLES",
        "S/ 16,380.00",
        "S/ 2,948.40",
        "S/ 19,328.40",
        "16380.00",
        "SON: DIECINUEVE MIL TRESCIENTOS VEINTIOCHO Y 40/100 SOLES",
        "Operación sujeta al Sistema de Pago de Obligaciones Tributarias con el Gobierno Central",
        "026  Servicio de transporte de personas",
        "003  Transferencia de fondos",
        "00000000000",
        "S/ 1932.84",
        "S/ 17,395.56",
        "12/10/2026",
        "17,395.56",
        "Documento preliminar para revisión y aprobación del cliente.",
        "No es un comprobante de pago ni tiene",
        "La factura electrónica se emitirá en el Sistema de SUNAT.",
    ):
        assert esperado in texto, esperado
    # No puede pasar por una factura real.
    assert "FACTURA ELECTRONICA" not in texto
    assert "representación impresa" not in texto
    assert "clave SOL" not in texto


def test_marca_de_agua_gris_y_debajo_del_contenido():
    doc = abrir(datos_ejemplo())
    spans = textos(doc[0])
    marcas = [s for s in spans if s["text"] == "PRELIMINAR"]
    assert len(marcas) == 1
    marca = marcas[0]
    assert marca["size"] > 60
    assert marca["color"] != 0  # gris, no negro
    # Es lo primero que se dibuja: queda detrás de todo el contenido.
    assert spans[0]["text"] == "PRELIMINAR"
    # Diagonal (sube de izquierda a derecha).
    dx, dy = textos_direccion(doc[0], "PRELIMINAR")
    assert dx > 0 and dy < 0


@pytest.fixture
def sin_suavizado():
    """Dibuja sin antialiasing: la marca de agua queda en su gris exacto."""
    antes = pymupdf.TOOLS.show_aa_level()
    pymupdf.TOOLS.set_aa_level(0)
    try:
        yield
    finally:
        pymupdf.TOOLS.set_aa_level(antes["graphics"])


def _filas_de_la_marca(pagina: pymupdf.Page) -> tuple[int, int]:
    """Primera y última fila (en pt) con píxeles del gris de la marca de agua."""
    pix = pagina.get_pixmap()  # 1 px = 1 pt
    filas = [
        y for y in range(pix.height)
        if any(212 <= pix.pixel(x, y)[0] <= 226 for x in range(0, pix.width, 2))
    ]
    assert filas, "no se encontró la marca de agua"
    return filas[0], filas[-1]


def _marco(pagina: pymupdf.Page) -> pymupdf.Rect:
    return max((d["rect"] for d in pagina.get_drawings()), key=lambda r: r.width * r.height)


@pytest.mark.parametrize("corta", [True, False])
def test_marca_de_agua_queda_dentro_del_marco(sin_suavizado, corta):
    datos = datos_ejemplo()
    if corta:  # contado y sin detracción: el marco es bajo
        datos["items"][0]["valor_unitario"] = "150"
        datos["items"][0]["descripcion"] = "VIAJE INTERNO DEL 20/07/2026"
        datos["forma_pago"] = "contado"
    doc = abrir(datos)
    marco = _marco(doc[0])
    arriba, abajo = _filas_de_la_marca(doc[0])
    assert marco.y0 < arriba and abajo < marco.y1
    marca = next(s for s in textos(doc[0]) if s["text"] == "PRELIMINAR")
    if corta:
        assert marca["size"] < MARCA_TAM_MAX  # se achicó para caber
    else:
        assert marca["size"] == pytest.approx(MARCA_TAM_MAX, abs=0.01)  # la normal no cambia


def test_texto_pdf_cambia_lo_que_la_fuente_no_tiene():
    assert texto_pdf("\u201cHOLA\u201d \u2018A\u2019 \u2013 B \u2014 C\u2026") == (
        '"HOLA" \'A\' - B - C...'
    )
    assert texto_pdf("PERU\u0301 \u20ac 5 \u2022 X") == "PERÚ EUR 5 - X"
    assert texto_pdf("A\u00a0B\u00adC\u200b") == "A BC"
    assert texto_pdf("\u0151 \u4e2d") == "o ?"
    # Lo de Latin-1 queda igual.
    assert texto_pdf("ÑANDÚ «A» ° ¿?") == "ÑANDÚ «A» ° ¿?"


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        (chr(0x1F68C), "?"),  # bus
        (chr(0x2764) + chr(0xFE0F), "?"),  # corazón con selector de variante
        (chr(0x1F44D) + chr(0x1F3FD), "?"),  # pulgar con tono de piel
        (chr(0x200D).join(map(chr, (0x1F468, 0x1F469, 0x1F467))), "?"),  # familia (ZWJ)
        (chr(0x1F1F5) + chr(0x1F1EA), "?"),  # bandera (dos letras regionales)
        ("1" + chr(0xFE0F) + chr(0x20E3), "1"),  # tecla 1: el recuadro no se ve
        ("PIURA ÑAÑA " + chr(0x1F44D) + chr(0x1F3FD) + " " + chr(0x2764) + chr(0xFE0F),
         "PIURA ÑAÑA ? ?"),
    ],
)
def test_texto_pdf_cada_emoji_es_un_solo_signo(texto, esperado):
    """Los modificadores invisibles de un emoji no se convierten en otro "?"."""
    assert texto_pdf(texto) == esperado


def test_signos_tipograficos_no_salen_como_punto_medio():
    datos = datos_ejemplo()
    datos["cliente"]["razon_social"] = "AGRÍCOLA \u201cLOS ÁNDES\u201d S.A.C. \u2013 SUCURSAL"
    datos["items"][0]["descripcion"] = "SERVICIO \u201cESPECIAL\u201d \u2013 RUTA PERU\u0301 \u2026"
    texto = " ".join(texto_plano(abrir(datos)).split())
    assert 'AGRÍCOLA "LOS ÁNDES" S.A.C. - SUCURSAL' in texto
    assert 'SERVICIO "ESPECIAL" - RUTA PERÚ ...' in texto
    assert "\u00b7" not in texto


def textos_direccion(pagina: pymupdf.Page, texto: str) -> tuple[float, float]:
    for bloque in pagina.get_text("dict")["blocks"]:
        for linea in bloque.get("lines", []):
            if any(s["text"] == texto for s in linea["spans"]):
                return linea["dir"]
    raise AssertionError(texto)


def _rect_tabla_y_totales(pagina: pymupdf.Page) -> tuple[pymupdf.Rect, pymupdf.Rect]:
    rects = [d["rect"] for d in pagina.get_drawings()]
    tabla = [r for r in rects if abs(r.x0 - 14.1) < 0.2 and abs(r.x1 - 597.9) < 0.2
             and r.height > 12]
    totales = [r for r in rects if abs(r.x0 - 330.1) < 0.2 and abs(r.x1 - 595.6) < 0.2]
    assert tabla and totales
    return tabla[0], totales[0]


def test_geometria_de_flujo_como_el_original():
    """Con N líneas de descripción la tabla mide 13.8 + 9 N (como el original:
    234.7 -> 302.5 con 6 líneas) y los totales empiezan 3 pt debajo."""
    for n_lineas, descripcion in (
        (1, "SERVICIO DE TRANSPORTE"),
        (6, " ".join(["SERVICIO DE TRANSPORTE DE TRABAJADORES"] * 6)),
    ):
        datos = datos_ejemplo()
        datos["items"][0]["descripcion"] = descripcion
        assert len(partir_lineas(descripcion, F_NORMAL, 7.5, DESC_ANCHO_MAX)) == n_lineas
        tabla, totales = _rect_tabla_y_totales(abrir(datos)[0])
        assert abs(tabla.height - (13.8 + 9 * n_lineas)) < 0.2
        assert abs(totales.y0 - (tabla.y1 + 3.0)) < 0.2
        assert abs(totales.height - 130.9) < 0.2


def test_cabecera_con_las_filas_del_original_deja_la_tabla_en_234_7():
    """Cliente con dirección de 4 líneas y establecimiento de 5 (como el original):
    la tabla de ítems empieza en y = 234.7."""
    datos = datos_ejemplo()
    datos["cliente"]["direccion"] = (
        "CAR. NORTE KM. 100 LOTE 5 ACCESO KM 102 FUNDO EJEMPLO 2KM DER. LA LIBERTAD "
        "TRUJILLO TRUJILLO"
    )
    datos["emisor"]["establecimiento"] = "\n".join([
        "AV. LOS ALAMOS 999 URB.",
        "LAS FLORES POR LA AV. LOS",
        "SAUCES-SECTOR",
        "TRUJILLO-TRUJILLO-",
        "TRUJILLO",
    ])
    assert len(partir_lineas(datos["cliente"]["direccion"], F_NEGRITA, 7.5,
                             VALOR_ANCHO_MAX)) == 4
    assert len(partir_lineas(datos["emisor"]["establecimiento"], F_NEGRITA, 7.5,
                             VALOR_ANCHO_MAX)) == 5
    tabla, _ = _rect_tabla_y_totales(abrir(datos)[0])
    assert abs(tabla.y0 - 234.7) < 0.1


def test_la_descripcion_no_se_sale_de_su_columna():
    datos = datos_ejemplo()
    datos["items"][0]["descripcion"] = (
        "SERVICIO ESPECIAL " * 20 + "PALABRAMUYLARGASINESPACIOSQUENOENTRAENUNALINEA" * 3
    )
    pagina = abrir(datos)[0]
    for s in textos(pagina):
        if s["bbox"][0] > COL_DESCRIPCION[0] and s["bbox"][0] < COL_DESCRIPCION[1] - 100 \
                and s["size"] == 7.5 and s["bbox"][1] > 240 and s["bbox"][1] < 600:
            assert s["bbox"][2] <= COL_DESCRIPCION[1], s["text"]


# ───────────────────────────── ajuste de línea ─────────────────────────────


def test_ajuste_por_palabras_y_tras_guion():
    lineas = partir_lineas(
        "AV. LOS ALAMOS 999 URB. LAS FLORES POR LA AV. LOS SAUCES-SECTOR "
        "TRUJILLO-TRUJILLO-TRUJILLO",
        F_NEGRITA, 7.5, VALOR_ANCHO_MAX,
    )
    assert lineas == [
        "AV. LOS ALAMOS 999 URB. LAS",
        "FLORES POR LA AV. LOS SAUCES-",
        "SECTOR TRUJILLO-TRUJILLO-",
        "TRUJILLO",
    ]


def test_ajuste_de_la_descripcion_estandar():
    assert partir_lineas(
        "POR LA PRESTACIÓN DEL SERVICIO DE TRANSPORTE DE TRABAJADORES EN LA SEMANA 29 Y 30 "
        "(DESDE EL 13/07/2026 HASTA EL 25/07/2026), EN LAS UNIDADES ABC-123/DEF-456/GHI-789 "
        "CORRESPONDIENTE AL SERVICIO DE VIAJES PRINCIPALES POR S/16,380.00",
        F_NORMAL, 7.5, DESC_ANCHO_MAX,
    ) == [
        "POR LA PRESTACIÓN DEL SERVICIO DE TRANSPORTE",
        "DE TRABAJADORES EN LA SEMANA 29 Y 30 (DESDE EL",
        "13/07/2026 HASTA EL 25/07/2026), EN LAS UNIDADES",
        "ABC-123/DEF-456/GHI-789 CORRESPONDIENTE AL",
        "SERVICIO DE VIAJES PRINCIPALES POR S/16,380.00",
    ]


def test_ajuste_corta_palabras_imposibles_y_respeta_saltos():
    lineas = partir_lineas("X" * 120, F_NORMAL, 7.5, 100)
    assert "".join(lineas) == "X" * 120 and len(lineas) > 1
    assert partir_lineas("A\nB C", F_NORMAL, 7.5, 100) == ["A", "B C"]
    assert partir_lineas("", F_NORMAL, 7.5, 100) == [""]


def test_acentos_y_enie_se_miden_bien():
    """`pymupdf.get_text_length` mide de menos con "Ñ"/"ó" en medio de un texto;
    el ajuste usa las métricas de la fuente y no deja textos fuera de su caja."""
    datos = datos_ejemplo()
    datos["observacion"] = "AÑO ÚNICO " * 12
    pagina = abrir(datos)[0]
    for s in textos(pagina):
        if s["text"].startswith("AÑO"):
            assert s["bbox"][2] <= 159.24 + VALOR_ANCHO_MAX + 0.5


# ───────────────────────────── variantes ─────────────────────────────


def test_contado_sin_bloque_de_credito():
    datos = datos_ejemplo()
    datos["forma_pago"] = "contado"
    texto = texto_plano(abrir(datos))
    assert "Forma de pago: Contado" in texto
    assert "Información del crédito" not in texto
    assert "Información de la detracción" in texto


def test_sin_detraccion_debajo_del_umbral():
    datos = datos_ejemplo()
    datos["items"][0]["valor_unitario"] = "500"
    texto = texto_plano(abrir(datos))
    assert "Información de la detracción" not in texto
    assert "S/ 590.00" in texto
    assert "SON: QUINIENTOS NOVENTA Y 00/100 SOLES" in texto
    assert "Información del crédito" in texto


def test_varias_cuotas_en_tres_grupos():
    datos = datos_ejemplo()
    datos["items"][0]["valor_unitario"] = "1000"
    datos["cuotas"] = [
        {"fecha_vencimiento": f"2026-{mes:02d}-12", "monto": monto}
        for mes, monto in ((10, "300"), (11, "300"), (12, "300"))
    ] + [{"fecha_vencimiento": "2026-12-30", "monto": "162"}]
    entrada = PreliminarEntrada.model_validate(datos)
    assert calcular(entrada).monto_neto_pendiente == Decimal("1062.00")
    texto = texto_plano(abrir(datos))
    assert texto.count("Nº Cuota") == 3
    for valor in ("12/10/2026", "12/11/2026", "12/12/2026", "30/12/2026", "162.00"):
        assert valor in texto


def test_muchos_items_pasan_a_varias_paginas():
    datos = datos_ejemplo()
    datos["items"] = [
        {"cantidad": i + 1, "unidad": "VIAJE",
         "descripcion": f"ITEM {i + 1}: " + "TRASLADO DE PERSONAL A FUNDO CON RETORNO " * 3,
         "valor_unitario": "100"}
        for i in range(60)
    ]
    doc = abrir(datos)
    assert doc.page_count > 1
    paginas = [p.get_text() for p in doc]
    for n, texto in enumerate(paginas, start=1):
        assert "PRELIMINAR DE FACTURA" in texto
        assert "Documento preliminar para revisión" in texto
        assert f"Página {n} de {doc.page_count}" in texto
    # Los totales solo en la última página; todos los ítems aparecen una vez.
    assert all("Importe Total" not in t for t in paginas[:-1])
    assert "Importe Total" in paginas[-1]
    todo = "\n".join(paginas)
    for i in range(1, 61):
        assert todo.count(f"ITEM {i}:") == 1
    # Nada se dibuja fuera de la hoja.
    for p in doc:
        for s in textos(p):
            assert s["bbox"][3] <= 792


def test_cabecera_larga_desplaza_el_contenido_sin_romperse():
    datos = datos_ejemplo()
    datos["emisor"]["razon_social"] = "EMPRESA DE TRANSPORTES " * 8
    datos["cliente"]["direccion"] = "CALLE LARGA " * 20
    doc = abrir(datos)
    assert doc.page_count == 1
    assert "Importe Total" in doc[0].get_text()


def _no_entra() -> dict:
    """Datos válidos que no entran en la hoja: 36 cuotas, observación y dirección largas."""
    datos = datos_ejemplo()
    neto = Decimal("17395.56")
    cada = (neto / 36).quantize(Decimal("0.01"))
    cuotas = [
        {"fecha_vencimiento": f"{2026 + (9 + i) // 12}-{(9 + i) % 12 + 1:02d}-12",
         "monto": str(cada)}
        for i in range(36)
    ]
    cuotas[-1]["monto"] = str(neto - cada * 35)
    datos["cuotas"] = cuotas
    datos["cliente"]["direccion"] = "CAR. PANAMERICANA NORTE KM. 500 FUNDO EL EJEMPLO " * 5
    datos["observacion"] = "PAGO SUJETO A LA CONFORMIDAD DEL AREA DE RECURSOS HUMANOS. " * 6
    return datos


def test_contenido_que_no_entra_da_un_error_claro(tmp_path, capsys):
    entrada = PreliminarEntrada.model_validate(_no_entra())
    with pytest.raises(ErrorDiagramacion, match="no entra en la hoja"):
        comprobar_diagramacion(entrada)
    with pytest.raises(ErrorDiagramacion):
        renderizar_pdf(entrada)
    # La línea de comandos lo explica y no escribe el PDF.
    archivo = tmp_path / "larga.json"
    archivo.write_text(json.dumps(_no_entra()), encoding="utf-8")
    assert cli.main([str(archivo)]) == 1
    assert "no entra en la hoja" in capsys.readouterr().err
    assert not (tmp_path / "larga.pdf").exists()


def test_comprobar_diagramacion_cuenta_las_paginas():
    assert comprobar_diagramacion(PreliminarEntrada.model_validate(datos_ejemplo())) == 1
    datos = datos_ejemplo()
    datos["items"] = [
        {"descripcion": f"ITEM {i}: " + "SERVICIO DE TRANSPORTE " * 6, "valor_unitario": "10"}
        for i in range(1, 61)
    ]
    entrada = PreliminarEntrada.model_validate(datos)
    paginas = comprobar_diagramacion(entrada)
    assert paginas > 1
    assert pymupdf.open(stream=renderizar_pdf(entrada), filetype="pdf").page_count == paginas


def test_el_pdf_es_determinista_salvo_fechas():
    entrada = PreliminarEntrada.model_validate(datos_ejemplo())
    a = pymupdf.open(stream=renderizar_pdf(entrada), filetype="pdf")[0].get_text()
    b = pymupdf.open(stream=renderizar_pdf(entrada), filetype="pdf")[0].get_text()
    assert a == b


# ───────────────────────────── elección del formato ─────────────────────────────


def test_el_formato_elige_el_dibujo():
    """factura_sunat: carta y "N° P-0001"; preliminar_sunat (por defecto): A4 sin número."""
    factura = abrir(datos_ejemplo())
    assert (factura[0].rect.width, factura[0].rect.height) == (612, 792)
    assert "N° P-0001" in texto_plano(factura)

    datos = datos_ejemplo()
    del datos["formato"]
    sunat = abrir(datos)
    assert (sunat[0].rect.width, sunat[0].rect.height) == (595, 842)
    assert "PRELIMINAR DE FACTURA ELECTRÓNICA" in texto_plano(sunat)
    assert "P-0001" not in texto_plano(sunat)

    # El argumento `formato` reemplaza al de la entrada.
    entrada = PreliminarEntrada.model_validate(datos_ejemplo())
    pdf = renderizar_pdf(entrada, formato="preliminar_sunat")
    assert pymupdf.open(stream=pdf, filetype="pdf")[0].rect.width == 595
    assert comprobar_diagramacion(entrada, formato="preliminar_sunat") == 1


def test_formato_desconocido_es_un_error():
    entrada = PreliminarEntrada.model_validate(datos_ejemplo())
    with pytest.raises(ValueError, match="formato de preliminar desconocido"):
        renderizar_pdf(entrada, formato="ticket")
    with pytest.raises(ValueError, match="formato de preliminar desconocido"):
        comprobar_diagramacion(entrada, formato="ticket")


# ───────────────────────────── línea de comandos ─────────────────────────────


def test_ejemplo_del_paquete_es_ficticio_y_valido():
    datos = json.loads(EJEMPLO.read_text(encoding="utf-8"))
    entrada = PreliminarEntrada.model_validate(datos)
    assert entrada.formato == "preliminar_sunat"
    assert entrada.emisor.ruc == "20999999991"
    assert entrada.cliente.ruc == "20888888882"
    assert entrada.detraccion.cuenta_banco_nacion == "00000000000"


def test_cli_genera_pdf_e_imprime_el_calculo(tmp_path, capsys):
    salida = tmp_path / "preliminar.pdf"
    assert cli.main([str(EJEMPLO), "-o", str(salida)]) == 0
    resultado = json.loads(capsys.readouterr().out)
    assert resultado["pdf"] == str(salida)
    assert resultado["calculo"]["importe_total"] == "19328.40"
    assert resultado["calculo"]["monto_neto_pendiente"] == "17395.56"
    assert "PRELIMINAR DE FACTURA" in pymupdf.open(salida)[0].get_text()


def test_cli_solo_calculo_no_escribe_pdf(tmp_path, capsys):
    copia = tmp_path / "entrada.json"
    copia.write_text(EJEMPLO.read_text(encoding="utf-8"), encoding="utf-8")
    assert cli.main([str(copia), "--solo-calculo"]) == 0
    resultado = json.loads(capsys.readouterr().out)
    assert "pdf" not in resultado
    assert resultado["calculo"]["total_en_letras"] == (
        "DIECINUEVE MIL TRESCIENTOS VEINTIOCHO Y 40/100 SOLES"
    )
    assert not (tmp_path / "entrada.pdf").exists()


def test_cli_sin_salida_guarda_junto_al_json(tmp_path, capsys):
    copia = tmp_path / "mi_preliminar.json"
    copia.write_text(EJEMPLO.read_text(encoding="utf-8"), encoding="utf-8")
    assert cli.main([str(copia)]) == 0
    assert (tmp_path / "mi_preliminar.pdf").exists()


@pytest.mark.parametrize(
    ("contenido", "mensaje"),
    [
        ("{no es json", "El JSON no es válido"),
        (json.dumps({"emisor": {}}), "La entrada no es válida"),
    ],
)
def test_cli_entrada_invalida(tmp_path, capsys, contenido, mensaje):
    archivo = tmp_path / "mala.json"
    archivo.write_text(contenido, encoding="utf-8")
    assert cli.main([str(archivo), "--solo-calculo"]) == 1
    assert mensaje in capsys.readouterr().err


def test_cli_cuotas_que_no_cuadran(tmp_path, capsys):
    datos = datos_ejemplo()
    datos["cuotas"] = [{"fecha_vencimiento": "2026-10-12", "monto": "1"}]
    archivo = tmp_path / "cuotas.json"
    archivo.write_text(json.dumps(datos), encoding="utf-8")
    assert cli.main([str(archivo), "--solo-calculo"]) == 1
    assert "no cuadra" in capsys.readouterr().err


def test_cli_archivo_inexistente(tmp_path, capsys):
    assert cli.main([str(tmp_path / "no_existe.json")]) == 2
    assert "No existe" in capsys.readouterr().err
