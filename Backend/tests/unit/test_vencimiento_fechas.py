"""Pruebas de la auto-extracción de fechas de vencimiento
(services/document_expiry_extractor.py), sin llamar a ningún LLM.

Cubre:
  - `_validate_iso_date`: solo acepta YYYY-MM-DD reales entre el año 2000 y
    hoy + 50 años (descarta alucinaciones tipo 0001-01-01 o 9999-12-31).
  - `_try_parse_json`: tolera bloques ```json y texto alrededor del JSON.
  - `extract_expiry_from_text`: con un cliente LLM falso (texto vacío, recorte
    del texto largo, fallos del proveedor, respuesta ilegible).
  - `try_auto_set_expiry`: la regla de confianza (solo "high" y "medium"
    guardan la fecha; "low", "none" o fechas fuera de rango no tocan nada),
    el respeto de una fecha puesta por el usuario y el UPDATE condicional,
    con una sesión falsa en memoria.
  - El respaldo con OCR para PDF escaneados (sin texto o con menos de 25
    caracteres): la lectura del archivo y el OCR con visión se reemplazan
    por funciones en memoria, así que no sale nada a OpenAI.

"Hoy" se congela en 2026-09-28 reemplazando `today_lima` del módulo.
"""
from __future__ import annotations

from datetime import date
from uuid import UUID

import pytest

from bovapp.models import Document
from bovapp.services import document_expiry_extractor as extractor
from bovapp.services.llm_clients import LLMError

USUARIO = UUID("00000000-0000-4000-8000-0000000000dd")
HOY = date(2026, 9, 28)


@pytest.fixture(autouse=True)
def hoy_fijo(monkeypatch):
    monkeypatch.setattr(extractor, "today_lima", lambda: HOY)


# ─────────────────────────── _validate_iso_date ───────────────────────────


@pytest.mark.parametrize(
    "texto, esperada",
    [
        ("2026-12-31", date(2026, 12, 31)),
        ("2027-01-11", date(2027, 1, 11)),
        ("2000-01-01", date(2000, 1, 1)),  # límite inferior
        ("2076-12-31", date(2076, 12, 31)),  # hoy + 50 años (límite superior)
        ("2024-02-29", date(2024, 2, 29)),  # bisiesto
        ("2020-05-10", date(2020, 5, 10)),  # vencido: igual es una fecha válida
    ],
)
def test_fechas_iso_razonables_se_aceptan(texto, esperada):
    assert extractor._validate_iso_date(texto) == esperada


@pytest.mark.parametrize(
    "texto",
    [
        "1999-12-31",  # antes del 2000
        "0001-01-01",  # alucinación típica
        "2077-01-01",  # más de 50 años en el futuro
        "9999-12-31",
    ],
)
def test_anios_fuera_de_rango_se_descartan(texto):
    assert extractor._validate_iso_date(texto) is None


@pytest.mark.parametrize(
    "texto",
    [
        "11/01/2027",  # formato peruano sin convertir
        "2027/01/11",
        "11-01-2027",
        "2026-02-29",  # 2026 no es bisiesto
        "2026-13-01",
        "2026-04-31",
        "vence en enero",
        "2026-12-31T00:00:00",
    ],
)
def test_formatos_o_fechas_invalidas_se_descartan(texto):
    assert extractor._validate_iso_date(texto) is None


@pytest.mark.parametrize("valor", [None, "", 20261231])
def test_valores_vacios_o_no_texto_se_descartan(valor):
    assert extractor._validate_iso_date(valor) is None


def test_el_limite_superior_se_mueve_con_la_fecha_de_hoy(monkeypatch):
    assert extractor._validate_iso_date("2077-06-01") is None
    monkeypatch.setattr(extractor, "today_lima", lambda: date(2027, 1, 1))
    assert extractor._validate_iso_date("2077-06-01") == date(2077, 6, 1)


# ─────────────────────────── _try_parse_json ───────────────────────────


def test_json_directo():
    assert extractor._try_parse_json('{"fecha_vencimiento": "2027-01-11", "confidence": "high"}') == {
        "fecha_vencimiento": "2027-01-11",
        "confidence": "high",
    }


def test_json_dentro_de_bloque_markdown():
    texto = '```json\n{"fecha_vencimiento": null, "confidence": "none"}\n```'
    assert extractor._try_parse_json(texto) == {"fecha_vencimiento": None, "confidence": "none"}


def test_json_con_texto_antes_y_despues():
    texto = 'Aquí está:\n{"confidence": "medium", "fecha_vencimiento": "2026-11-30"}\nSaludos.'
    assert extractor._try_parse_json(texto)["fecha_vencimiento"] == "2026-11-30"


@pytest.mark.parametrize("texto", ["", "sin json", "} al revés {", '{"a": }'])
def test_respuestas_sin_json_valido_devuelven_none(texto):
    assert extractor._try_parse_json(texto) is None


# ─────────────────────────── extract_expiry_from_text (LLM falso) ───────────────────────────


class _ClienteFalso:
    def __init__(self, contenido: str | None = None, error: Exception | None = None) -> None:
        self._contenido = contenido
        self._error = error
        self.llamadas: list[list[dict]] = []

    async def chat(self, messages, **_kwargs):
        self.llamadas.append(messages)
        if self._error is not None:
            raise self._error
        return {"choices": [{"message": {"content": self._contenido}}]}


def _usar_cliente(monkeypatch, cliente: _ClienteFalso) -> _ClienteFalso:
    monkeypatch.setattr(extractor, "deepseek_client", lambda: cliente)
    return cliente


@pytest.mark.parametrize("texto", ["", "   \n  "])
async def test_texto_vacio_no_llama_al_llm(monkeypatch, texto):
    cliente = _usar_cliente(monkeypatch, _ClienteFalso('{"confidence": "high"}'))
    assert await extractor.extract_expiry_from_text(texto) is None
    assert cliente.llamadas == []


async def test_respuesta_valida_se_devuelve_parseada(monkeypatch):
    cliente = _usar_cliente(
        monkeypatch,
        _ClienteFalso('```json\n{"fecha_vencimiento": "2027-01-11", "confidence": "high"}\n```'),
    )
    res = await extractor.extract_expiry_from_text("FECHA PROXIMA INSPECCION: 11/01/2027")
    assert res == {"fecha_vencimiento": "2027-01-11", "confidence": "high"}
    assert "11/01/2027" in cliente.llamadas[0][1]["content"]


async def test_texto_largo_se_recorta_a_6000_caracteres(monkeypatch):
    cliente = _usar_cliente(monkeypatch, _ClienteFalso('{"confidence": "none"}'))
    texto = "A" * 6000 + "B" * 500
    await extractor.extract_expiry_from_text(texto)
    enviado = cliente.llamadas[0][1]["content"]
    assert "A" * 6000 in enviado
    assert "B" not in enviado
    assert "[... texto truncado ...]" in enviado


async def test_texto_corto_no_lleva_marca_de_recorte(monkeypatch):
    cliente = _usar_cliente(monkeypatch, _ClienteFalso('{"confidence": "none"}'))
    await extractor.extract_expiry_from_text("SOAT vigencia hasta 30/11/2026")
    assert "truncado" not in cliente.llamadas[0][1]["content"]


async def test_fallo_del_proveedor_devuelve_none(monkeypatch):
    _usar_cliente(monkeypatch, _ClienteFalso(error=LLMError("timeout")))
    assert await extractor.extract_expiry_from_text("SOAT hasta 30/11/2026") is None


async def test_error_inesperado_del_cliente_devuelve_none(monkeypatch):
    _usar_cliente(monkeypatch, _ClienteFalso(error=RuntimeError("boom")))
    assert await extractor.extract_expiry_from_text("SOAT hasta 30/11/2026") is None


async def test_cliente_no_disponible_devuelve_none(monkeypatch):
    def _sin_cliente():
        raise LLMError("sin clave")

    monkeypatch.setattr(extractor, "deepseek_client", _sin_cliente)
    assert await extractor.extract_expiry_from_text("SOAT hasta 30/11/2026") is None


async def test_respuesta_ilegible_devuelve_none(monkeypatch):
    _usar_cliente(monkeypatch, _ClienteFalso("No encontré ninguna fecha."))
    assert await extractor.extract_expiry_from_text("SOAT") is None


# ─────────────────────────── try_auto_set_expiry (regla de confianza) ───────────────────────────


class _ResultadoUpdate:
    def __init__(self, rowcount: int) -> None:
        self.rowcount = rowcount


class _SesionDocumento:
    """Sesión falsa con un solo documento. `filas_actualizadas` simula lo que
    devuelve el UPDATE condicional (0 si el usuario puso la fecha mientras
    tanto)."""

    def __init__(self, doc: Document | None, filas_actualizadas: int = 1) -> None:
        self._doc = doc
        self._filas = filas_actualizadas
        self.updates: list = []
        self.commits = 0

    async def get(self, _modelo, _id):
        return self._doc

    async def execute(self, stmt):
        self.updates.append(stmt)
        return _ResultadoUpdate(self._filas)

    async def commit(self):
        self.commits += 1

    async def refresh(self, _obj):
        return None


def _documento(fecha=None, texto="SOAT K1R. Vigencia hasta 30/11/2026. Placa K1R-101.", ext="docx") -> Document:
    return Document(
        id=5,
        user_id=USUARIO,
        name="SOAT K1R",
        fecha_vencimiento=fecha,
        extracted_text=texto,
        file_extension=ext,
        file_path=f"{USUARIO}/5.{ext}",
    )


def _respuesta_llm(monkeypatch, respuesta):
    llamadas: list[str] = []

    async def _falso(texto: str):
        llamadas.append(texto)
        return respuesta

    monkeypatch.setattr(extractor, "extract_expiry_from_text", _falso)
    return llamadas


@pytest.mark.parametrize("confianza", ["high", "medium", "HIGH", "Medium"])
async def test_confianza_alta_o_media_guarda_la_fecha(monkeypatch, confianza):
    _respuesta_llm(monkeypatch, {"fecha_vencimiento": "2026-11-30", "confidence": confianza, "evidence": "hasta 30/11/2026"})
    db = _SesionDocumento(_documento())
    res = await extractor.try_auto_set_expiry(db, 5)
    assert res["status"] == "set"
    assert res["fecha"] == "2026-11-30"
    assert res["confidence"] == confianza.lower()
    assert len(db.updates) == 1
    sentencia = db.updates[0].compile()
    assert sentencia.params["fecha_vencimiento"] == date(2026, 11, 30)
    # UPDATE condicional: solo ese documento y solo si la fecha sigue vacía,
    # para no pisar una fecha que el usuario ponga mientras responde el LLM.
    assert 5 in sentencia.params.values()
    assert "documents.fecha_vencimiento IS NULL" in str(sentencia)
    assert db.commits == 1


@pytest.mark.parametrize("confianza", ["low", "none", "", None, "alta"])
async def test_confianza_insuficiente_no_toca_la_fecha(monkeypatch, confianza):
    _respuesta_llm(monkeypatch, {"fecha_vencimiento": "2026-11-30", "confidence": confianza})
    db = _SesionDocumento(_documento())
    res = await extractor.try_auto_set_expiry(db, 5)
    assert res["status"] == "no_confidence"
    assert res["fecha_raw"] == "2026-11-30"
    assert db.updates == []


@pytest.mark.parametrize("fecha", [None, "", "0001-01-01", "30/11/2026", "2026-02-30"])
async def test_fecha_ausente_o_invalida_no_se_guarda_aunque_la_confianza_sea_alta(monkeypatch, fecha):
    _respuesta_llm(monkeypatch, {"fecha_vencimiento": fecha, "confidence": "high"})
    db = _SesionDocumento(_documento())
    res = await extractor.try_auto_set_expiry(db, 5)
    assert res["status"] == "no_confidence"
    assert db.updates == []


async def test_documento_con_fecha_puesta_por_el_usuario_no_consulta_al_llm(monkeypatch):
    llamadas = _respuesta_llm(monkeypatch, {"fecha_vencimiento": "2026-11-30", "confidence": "high"})
    db = _SesionDocumento(_documento(fecha=date(2027, 3, 1)))
    assert await extractor.try_auto_set_expiry(db, 5) == {"status": "skipped_already_set"}
    assert llamadas == []
    assert db.updates == []


async def test_si_el_usuario_pone_la_fecha_mientras_responde_el_llm_no_se_pisa(monkeypatch):
    _respuesta_llm(monkeypatch, {"fecha_vencimiento": "2026-11-30", "confidence": "high"})
    db = _SesionDocumento(_documento(), filas_actualizadas=0)
    assert await extractor.try_auto_set_expiry(db, 5) == {"status": "skipped_already_set"}


async def test_documento_inexistente(monkeypatch):
    llamadas = _respuesta_llm(monkeypatch, None)
    assert await extractor.try_auto_set_expiry(_SesionDocumento(None), 5) == {"status": "not_found"}
    assert llamadas == []


@pytest.mark.parametrize("texto", [None, "", "   "])
async def test_documento_sin_texto_que_no_es_pdf_se_omite(monkeypatch, texto):
    llamadas = _respuesta_llm(monkeypatch, {"fecha_vencimiento": "2026-11-30", "confidence": "high"})
    db = _SesionDocumento(_documento(texto=texto, ext="jpg"))
    assert await extractor.try_auto_set_expiry(db, 5) == {"status": "skipped_no_text"}
    assert llamadas == []


async def test_fallo_del_llm_se_reporta_como_error(monkeypatch):
    _respuesta_llm(monkeypatch, None)
    db = _SesionDocumento(_documento())
    assert await extractor.try_auto_set_expiry(db, 5) == {"status": "error"}
    assert db.updates == []


# ─────────────────────────── PDF escaneado: respaldo con OCR ───────────────────────────


def _ocr_falso(monkeypatch, *, texto_ocr: str | None, archivo_existe: bool = True) -> list[bytes]:
    """Reemplaza la lectura del archivo y el OCR con visión (que llamaría a
    OpenAI) por versiones en memoria. Devuelve la lista de PDFs enviados al OCR."""
    from bovapp.services import documents_storage

    enviados: list[bytes] = []

    async def _leer(_ruta: str) -> bytes:
        if not archivo_existe:
            raise FileNotFoundError(_ruta)
        return b"%PDF-1.4 escaneado"

    async def _ocr(contenido: bytes) -> str | None:
        enviados.append(contenido)
        return texto_ocr

    monkeypatch.setattr(documents_storage, "read_document_bytes", _leer)
    monkeypatch.setattr(documents_storage, "ocr_pdf_with_vision", _ocr)
    return enviados


@pytest.mark.parametrize("capa_de_texto", [None, "", "Página 1 de 1"])
async def test_pdf_escaneado_usa_el_texto_del_ocr_y_lo_guarda(monkeypatch, capa_de_texto):
    # Un PDF sin texto o con una capa de basura (menos de 25 caracteres) se
    # manda al OCR; el texto del OCR es el que ve el LLM y queda guardado.
    texto_ocr = "CERTIFICADO DE INSPECCION. FECHA PROXIMA INSPECCION: 11/01/2027"
    enviados = _ocr_falso(monkeypatch, texto_ocr=texto_ocr)
    llamadas = _respuesta_llm(monkeypatch, {"fecha_vencimiento": "2027-01-11", "confidence": "high"})
    doc = _documento(texto=capa_de_texto, ext="pdf")
    db = _SesionDocumento(doc)

    res = await extractor.try_auto_set_expiry(db, 5)

    assert enviados == [b"%PDF-1.4 escaneado"]
    assert llamadas == [texto_ocr]
    assert doc.extracted_text == texto_ocr
    assert res["status"] == "set"
    assert res["fecha"] == "2027-01-11"


async def test_pdf_con_texto_suficiente_no_pasa_por_el_ocr(monkeypatch):
    enviados = _ocr_falso(monkeypatch, texto_ocr="no debería usarse")
    texto = "SOAT K1R. Vigencia hasta 30/11/2026."
    llamadas = _respuesta_llm(monkeypatch, {"fecha_vencimiento": "2026-11-30", "confidence": "high"})
    db = _SesionDocumento(_documento(texto=texto, ext="PDF"))

    res = await extractor.try_auto_set_expiry(db, 5)

    assert enviados == []
    assert llamadas == [texto]
    assert res["status"] == "set"


@pytest.mark.parametrize("archivo_existe, texto_ocr", [(False, "no se llega a usar"), (True, None)])
async def test_pdf_escaneado_sin_archivo_o_sin_texto_de_ocr_se_omite(monkeypatch, archivo_existe, texto_ocr):
    _ocr_falso(monkeypatch, texto_ocr=texto_ocr, archivo_existe=archivo_existe)
    llamadas = _respuesta_llm(monkeypatch, {"fecha_vencimiento": "2026-11-30", "confidence": "high"})
    db = _SesionDocumento(_documento(texto=None, ext="pdf"))

    assert await extractor.try_auto_set_expiry(db, 5) == {"status": "skipped_no_text"}
    assert llamadas == []
    assert db.updates == []
