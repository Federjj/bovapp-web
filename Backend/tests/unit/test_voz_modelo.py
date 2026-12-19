"""Modelo del asistente rápido por voz y su respaldo (services/agent._ClienteVoz).

El 11/12/2026 OpenAI retiró `gpt-5-mini`, que estaba fijo en el código, y la voz
quedó respondiendo "Tuve un problema técnico" a todo. Ahora el modelo sale de la
configuración y, si falla, la misma llamada se repite con el respaldo en
DeepSeek.
"""
from __future__ import annotations

import logging
from datetime import date

import pytest

from bovapp.config import get_settings
from bovapp.services import agent
from bovapp.services.llm_clients import LLMError

HOY = date(2026, 12, 16)
ERROR_VOZ = "Tuve un problema técnico. Inténtalo de nuevo en un momento."
RETIRADO = (
    'openai respondió HTTP 404: {"error": {"message": "The model `gpt-5-mini` has '
    'been deprecated", "code": "model_not_found"}}'
)


class _Cliente:
    """Cliente LLM falso: responde texto o lanza el error indicado."""

    def __init__(self, error: str | None = None) -> None:
        self.error = error
        self.llamadas: list[dict] = []

    async def chat(self, messages, **kw):
        self.llamadas.append(kw)
        if self.error:
            raise LLMError(self.error)
        return {
            "choices": [{"message": {"content": "Listo.", "tool_calls": None}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1},
        }


@pytest.fixture(autouse=True)
def aislar(monkeypatch):
    """Sin BD ni prompt real; y la pausa del modelo principal en cero."""

    async def flota(db, user_id):
        return ""

    monkeypatch.setattr(agent, "_fleet_context", flota)
    monkeypatch.setattr(agent, "agent_prompt", lambda *a, **k: "SYSTEM")
    monkeypatch.setattr(agent, "_principal_en_pausa_hasta", 0.0)


def _instalar(monkeypatch, openai: _Cliente, deepseek: _Cliente) -> None:
    monkeypatch.setattr(agent, "openai_client", lambda: openai)
    monkeypatch.setattr(agent, "deepseek_client", lambda: deepseek)


async def _turno_de_voz():
    return await agent.run_agent(
        "35 soles de soldadura para el K1R", [], db=None, today=HOY, quick_mode=True,
        user_name="Ramiro",
    )


async def test_la_voz_usa_el_modelo_configurado_sin_razonamiento(monkeypatch):
    openai, deepseek = _Cliente(), _Cliente()
    _instalar(monkeypatch, openai, deepseek)

    res = await _turno_de_voz()

    s = get_settings()
    assert openai.llamadas[0]["model"] == s.openai_voice_model == "gpt-5.4-mini"
    assert openai.llamadas[0]["reasoning_effort"] == s.openai_voice_reasoning_effort == "none"
    assert openai.llamadas[0]["tool_choice"] == "required"
    assert deepseek.llamadas == []
    assert res.model_used == "gpt-5.4-mini"
    assert res.final_text != ERROR_VOZ


async def test_el_modelo_se_cambia_por_configuracion(monkeypatch):
    openai, deepseek = _Cliente(), _Cliente()
    _instalar(monkeypatch, openai, deepseek)
    monkeypatch.setattr(get_settings(), "openai_voice_model", "gpt-4.1-mini")
    monkeypatch.setattr(get_settings(), "openai_voice_reasoning_effort", "")

    res = await _turno_de_voz()

    assert openai.llamadas[0]["model"] == "gpt-4.1-mini"
    assert openai.llamadas[0]["reasoning_effort"] == ""
    assert res.model_used == "gpt-4.1-mini"


async def test_si_openai_retira_el_modelo_responde_el_respaldo(monkeypatch, caplog):
    openai, deepseek = _Cliente(error=RETIRADO), _Cliente()
    _instalar(monkeypatch, openai, deepseek)

    with caplog.at_level(logging.ERROR, logger=agent.logger.name):
        res = await _turno_de_voz()

    assert res.final_text != ERROR_VOZ
    assert res.model_used == "deepseek-flash"
    assert deepseek.llamadas[0]["model"] == "deepseek-flash"
    # Sin razonamiento: "" hace que el cliente mande temperature y no reasoning_effort.
    assert deepseek.llamadas[0]["reasoning_effort"] == ""
    assert deepseek.llamadas[0]["tool_choice"] == "required"
    errores = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert any("OPENAI_VOICE_MODEL" in r.getMessage() for r in errores)


async def test_tras_un_error_definitivo_el_principal_se_salta_un_rato(monkeypatch):
    openai, deepseek = _Cliente(error=RETIRADO), _Cliente()
    _instalar(monkeypatch, openai, deepseek)

    await _turno_de_voz()
    llamadas_a_openai = len(openai.llamadas)
    await _turno_de_voz()

    # El segundo turno va directo al respaldo: no suma la llamada fallida.
    assert len(openai.llamadas) == llamadas_a_openai
    assert len(deepseek.llamadas) == 2


async def test_la_pausa_vence_y_se_vuelve_a_probar_el_principal(monkeypatch):
    openai, deepseek = _Cliente(error=RETIRADO), _Cliente()
    _instalar(monkeypatch, openai, deepseek)
    await _turno_de_voz()
    assert agent._principal_en_pausa_hasta > 0

    monkeypatch.setattr(agent, "_principal_en_pausa_hasta", 0.0)  # pasaron los 10 min
    openai.error = None
    res = await _turno_de_voz()

    assert res.model_used == "gpt-5.4-mini"


async def test_un_error_transitorio_usa_el_respaldo_sin_pausar_el_principal(monkeypatch):
    openai = _Cliente(error="Error de red llamando a openai: timeout tras 60s")
    deepseek = _Cliente()
    _instalar(monkeypatch, openai, deepseek)

    res = await _turno_de_voz()
    assert res.model_used == "deepseek-flash"
    assert agent._principal_en_pausa_hasta == 0.0

    await _turno_de_voz()
    assert len(openai.llamadas) == 2  # el principal se vuelve a intentar


async def test_sin_respaldo_el_fallo_se_avisa_como_antes(monkeypatch):
    openai, deepseek = _Cliente(error=RETIRADO), _Cliente()
    _instalar(monkeypatch, openai, deepseek)
    monkeypatch.setattr(get_settings(), "voice_fallback_model", "")

    res = await _turno_de_voz()

    assert res.final_text == ERROR_VOZ
    assert deepseek.llamadas == []


async def test_si_tambien_falla_el_respaldo_se_avisa_el_problema(monkeypatch):
    openai = _Cliente(error=RETIRADO)
    deepseek = _Cliente(error="deepseek respondió HTTP 503: caída")
    _instalar(monkeypatch, openai, deepseek)

    res = await _turno_de_voz()

    assert res.final_text == ERROR_VOZ


async def test_el_chat_web_sigue_con_deepseek(monkeypatch):
    openai, deepseek = _Cliente(), _Cliente()
    _instalar(monkeypatch, openai, deepseek)

    await agent.run_agent("hola", [], db=None, today=HOY, quick_mode=False)

    assert openai.llamadas == []
    assert deepseek.llamadas[0]["model"] is None
    assert deepseek.llamadas[0]["reasoning_effort"] is None


@pytest.mark.parametrize(
    ("mensaje", "definitivo"),
    [
        (RETIRADO, True),
        ("openai respondió HTTP 400: reasoning_effort no admitido", True),
        ("openai respondió HTTP 401: invalid_api_key", True),
        ("openai respondió HTTP 429: insufficient_quota", True),
        ("openai respondió HTTP 500: server error", False),
        ("Error de red llamando a openai: timeout tras 60s", False),
    ],
)
def test_que_errores_son_definitivos(mensaje, definitivo):
    assert agent._es_error_definitivo(LLMError(mensaje)) is definitivo
