"""Pruebas unitarias de `bovapp.api.http_utils.content_disposition`.

El header `Content-Disposition` se usa al descargar o previsualizar documentos,
facturas, reportes y slides. Cubre:
- Nombres ASCII simples y el modo `inline` (vista previa) frente a `attachment`.
- Nombres con tildes y eñes (NFC y NFD): fallback ASCII en `filename` y el
  nombre real percent-encoded en `filename*=UTF-8''...` (RFC 6266 / 5987).
- Comillas y barras invertidas que romperían el valor entre comillas.
- Nombres vacíos o sin ningún carácter ASCII: se usa "archivo".
- Que el header resultante siempre sea ASCII puro y codificable en latin-1, y
  que una respuesta de Starlette lo acepte tal como lo usan los endpoints.
"""
from __future__ import annotations

import re
import unicodedata
from urllib.parse import unquote

import pytest
from starlette.responses import Response

from bovapp.api.http_utils import content_disposition


def _partes(header: str) -> tuple[str, str, str]:
    """Separa el header en (disposición, filename, filename*) para verificarlo."""
    m = re.fullmatch(r'(inline|attachment); filename="([^"]*)"; filename\*=UTF-8\'\'(\S*)', header)
    assert m, f"Header con formato inesperado: {header!r}"
    return m.group(1), m.group(2), m.group(3)


def test_nombre_ascii_simple_como_adjunto():
    assert (
        content_disposition("reporte_mensual.xlsx")
        == "attachment; filename=\"reporte_mensual.xlsx\"; filename*=UTF-8''reporte_mensual.xlsx"
    )


def test_inline_para_vista_previa():
    disp, nombre, codificado = _partes(content_disposition("soat.pdf", inline=True))
    assert disp == "inline"
    assert nombre == "soat.pdf"
    assert codificado == "soat.pdf"


def test_por_defecto_es_attachment():
    assert content_disposition("soat.pdf").startswith("attachment;")


def test_tildes_usan_fallback_ascii_y_filename_estrella_utf8():
    header = content_disposition("Revisión Técnica.pdf")
    assert header == (
        "attachment; filename=\"Revision Tecnica.pdf\"; "
        "filename*=UTF-8''Revisi%C3%B3n%20T%C3%A9cnica.pdf"
    )


def test_enie_se_convierte_a_n_en_el_fallback_y_se_conserva_en_utf8():
    _, nombre, codificado = _partes(content_disposition("Año 2026 - Mañana.xlsx"))
    assert nombre == "Ano 2026 - Manana.xlsx"
    assert unquote(codificado) == "Año 2026 - Mañana.xlsx"


def test_tildes_en_forma_nfd_no_rompen_el_header():
    """Caso real: 'Revisión' con tilde combinante (U+0301) daba 500 en la vista previa."""
    nfd = unicodedata.normalize("NFD", "Revisión Técnica.pdf")
    assert nfd != "Revisión Técnica.pdf"

    header = content_disposition(nfd, inline=True)
    header.encode("latin-1")  # no debe lanzar UnicodeEncodeError
    _, nombre, codificado = _partes(header)
    assert nombre == "Revision Tecnica.pdf"
    assert unquote(codificado) == nfd


def test_comillas_se_quitan_del_fallback_y_se_codifican_en_utf8():
    _, nombre, codificado = _partes(content_disposition('factura "urgente".pdf'))
    assert nombre == "factura urgente.pdf"
    assert "%22" in codificado
    assert unquote(codificado) == 'factura "urgente".pdf'


def test_barra_invertida_se_quita_del_fallback():
    _, nombre, codificado = _partes(content_disposition("carpeta\\archivo.pdf"))
    assert nombre == "carpetaarchivo.pdf"
    assert unquote(codificado) == "carpeta\\archivo.pdf"


def test_punto_y_coma_y_espacios_quedan_codificados_en_filename_estrella():
    _, nombre, codificado = _partes(content_disposition("bus K1R; enero.pdf"))
    assert nombre == "bus K1R; enero.pdf"
    assert codificado == "bus%20K1R%3B%20enero.pdf"


@pytest.mark.parametrize("vacio", ["", "   ", None])
def test_nombre_vacio_usa_archivo(vacio):
    assert (
        content_disposition(vacio)
        == "attachment; filename=\"archivo\"; filename*=UTF-8''archivo"
    )


def test_espacios_alrededor_del_nombre_se_recortan():
    _, nombre, codificado = _partes(content_disposition("  soat.pdf  "))
    assert nombre == "soat.pdf"
    assert codificado == "soat.pdf"


@pytest.mark.parametrize("sin_ascii", ["日本語", "📄", '"\\"'])
def test_nombre_sin_caracteres_ascii_utiles_usa_archivo_en_el_fallback(sin_ascii):
    _, nombre, codificado = _partes(content_disposition(sin_ascii))
    assert nombre == "archivo"
    assert unquote(codificado) == sin_ascii


def test_emoji_con_extension_conserva_la_extension_en_el_fallback():
    _, nombre, codificado = _partes(content_disposition("📄 Factura.pdf"))
    assert nombre == "Factura.pdf"
    assert unquote(codificado) == "📄 Factura.pdf"


@pytest.mark.parametrize(
    "nombre",
    [
        "Revisión Técnica.pdf",
        "Año ñandú ÁÉÍÓÚ üÜ.docx",
        "日本語.pdf",
        "📄📄.pdf",
        'comillas "dobles" y \\barras\\.pdf',
        "ligadura ﬁ y ½ medio.txt",
    ],
)
def test_el_header_siempre_es_ascii_puro(nombre):
    for inline in (False, True):
        header = content_disposition(nombre, inline=inline)
        header.encode("ascii")  # no debe lanzar
        _partes(header)


def test_respuesta_de_starlette_acepta_el_header_con_nombre_nfd():
    """Regresión del 500 en la vista previa: se arma la respuesta como en los
    endpoints (`Response(headers={"Content-Disposition": ...})`) con un nombre en
    NFD y el header queda en los bytes de la respuesta, con ambos nombres."""
    nfd = unicodedata.normalize("NFD", "Revisión Técnica.pdf")
    respuesta = Response(
        content=b"%PDF",
        media_type="application/pdf",
        headers={"Content-Disposition": content_disposition(nfd, inline=True)},
    )
    (valor,) = [v for k, v in respuesta.raw_headers if k == b"content-disposition"]
    assert valor.startswith(b'inline; filename="Revision Tecnica.pdf"; ')
    assert unquote(valor.decode("ascii").split("''", 1)[1]) == nfd


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason=(
        "BUG: content_disposition no elimina caracteres de control (CR/LF/NUL) del "
        "fallback ASCII; el header resultante es inválido (RFC 7230) y el servidor "
        "ASGI lo rechaza al enviar la respuesta."
    ),
)
@pytest.mark.parametrize(
    "nombre", ["linea1\r\nX-Inyectado: si.pdf", "salto\nde linea.pdf", "nulo\x00.pdf"]
)
def test_el_header_no_contiene_caracteres_de_control(nombre):
    header = content_disposition(nombre)
    # El tabulador es válido dentro de un valor de header; el resto de controles no.
    assert not re.search(r"[\x00-\x08\x0a-\x1f\x7f]", header)
