"""Pruebas del cliente HTTP de los LLM (services/llm_clients.py) sin salir a la red.

Se reemplaza `httpx.AsyncClient` por uno que usa `httpx.MockTransport` y responde
según un guion de pasos (códigos HTTP o excepciones de red), y el `asyncio` del
módulo por un espacio con un `sleep` falso que solo registra los segundos
pedidos: el backoff se verifica sin esperar de verdad.

Cubre:
- armado de la petición: URL, cabeceras, `temperature` frente a
  `reasoning_effort`, `max_tokens` frente a `max_completion_tokens`, tools;
- reintentos con backoff exponencial (0.5 s, 1 s, 2 s…) ante 429/5xx y errores
  de red, hasta agotar `max_retries`;
- que 400/401/403/404/422 no se reintentan;
- que un timeout se reintenta una sola vez;
- que sin API key no se hace ninguna petición;
- que toda falla sale como `LLMError` con mensaje en español;
- la configuración de los clientes singleton de OpenAI y DeepSeek.
"""
from __future__ import annotations

import json
from types import SimpleNamespace

import httpx
import pytest

import bovapp.services.llm_clients as llm_clients
from bovapp.config import get_settings
from bovapp.services.llm_clients import LLMClient, LLMError

_AsyncClientReal = httpx.AsyncClient

RESPUESTA_OK = {
    "choices": [{"message": {"role": "assistant", "content": "Listo."}}],
    "usage": {"prompt_tokens": 12, "completion_tokens": 3},
}
MENSAJES = [{"role": "user", "content": "¿Cuánto gané hoy?"}]


class Guion:
    """Transporte falso: cada petición consume el siguiente paso.

    Un paso es `(status, cuerpo)` (cuerpo dict → JSON, str → texto) o una clase
    de excepción de httpx, que se lanza como si fallara la red.
    """

    def __init__(self, *pasos):
        self.pasos = list(pasos)
        self.peticiones: list[httpx.Request] = []
        self.timeouts: list[object] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.peticiones.append(request)
        if not self.pasos:
            raise AssertionError("El cliente hizo más peticiones de las esperadas")
        paso = self.pasos.pop(0)
        if isinstance(paso, type) and issubclass(paso, Exception):
            raise paso("falla simulada", request=request)
        status, cuerpo = paso
        if isinstance(cuerpo, dict):
            return httpx.Response(status, json=cuerpo)
        return httpx.Response(status, text=cuerpo)

    def payload(self, i: int = 0) -> dict:
        return json.loads(self.peticiones[i].content)


@pytest.fixture
def esperas(monkeypatch) -> list[float]:
    """Sustituye `asyncio.sleep` del módulo: no espera, solo registra."""
    registro: list[float] = []

    async def espera_falsa(segundos):
        registro.append(segundos)

    monkeypatch.setattr(llm_clients, "asyncio", SimpleNamespace(sleep=espera_falsa))
    return registro


@pytest.fixture
def servidor(monkeypatch, esperas):
    """Devuelve `instalar(*pasos)`: conecta un Guion como transporte HTTP."""

    def instalar(*pasos) -> Guion:
        guion = Guion(*pasos)
        transporte = httpx.MockTransport(guion)

        def fabrica(*args, **kwargs):
            guion.timeouts.append(kwargs.get("timeout"))
            kwargs["transport"] = transporte
            return _AsyncClientReal(*args, **kwargs)

        monkeypatch.setattr(llm_clients.httpx, "AsyncClient", fabrica)
        return guion

    return instalar


def _cliente(**kw) -> LLMClient:
    config = {
        "base_url": "https://llm.prueba/v1/",
        "api_key": "sk-falsa",
        "default_model": "modelo-base",
        "provider_name": "deepseek",
    }
    config.update(kw)
    return LLMClient(**config)


# ─────────────────────────── Petición y respuesta ───────────────────────────

async def test_respuesta_exitosa_devuelve_el_json_y_arma_la_peticion(servidor, esperas):
    guion = servidor((200, RESPUESTA_OK))

    res = await _cliente().chat(MENSAJES)

    assert res == RESPUESTA_OK
    assert len(guion.peticiones) == 1
    peticion = guion.peticiones[0]
    assert peticion.method == "POST"
    assert str(peticion.url) == "https://llm.prueba/v1/chat/completions"
    assert peticion.headers["Authorization"] == "Bearer sk-falsa"
    assert peticion.headers["Content-Type"] == "application/json"
    assert guion.payload() == {
        "model": "modelo-base", "messages": MENSAJES, "temperature": 0.7,
    }
    assert guion.timeouts == [60.0]
    assert esperas == []


async def test_payload_con_tools_y_reasoning_explicito(servidor):
    guion = servidor((200, RESPUESTA_OK))
    tools = [{"type": "function", "function": {"name": "register_expense"}}]

    await _cliente().chat(
        MENSAJES, model="gpt-5-mini", tools=tools, tool_choice="required",
        reasoning_effort="minimal", max_tokens=100,
    )

    payload = guion.payload()
    assert payload["model"] == "gpt-5-mini"
    assert payload["reasoning_effort"] == "minimal"
    assert "temperature" not in payload
    assert payload["tools"] == tools
    assert payload["tool_choice"] == "required"
    assert payload["max_completion_tokens"] == 100
    assert "max_tokens" not in payload


async def test_reasoning_por_defecto_solo_con_el_modelo_por_defecto(servidor):
    guion = servidor((200, RESPUESTA_OK), (200, RESPUESTA_OK))
    cliente = _cliente(default_reasoning_effort="low")

    await cliente.chat(MENSAJES)
    # Modelo distinto (ej. visión con gpt-4o): sin reasoning y con max_tokens clásico.
    await cliente.chat(MENSAJES, model="gpt-4o", max_tokens=50, temperature=0.2)

    con_defecto, con_override = guion.payload(0), guion.payload(1)
    assert con_defecto["reasoning_effort"] == "low"
    assert "temperature" not in con_defecto
    assert "reasoning_effort" not in con_override
    assert con_override["temperature"] == 0.2
    assert con_override["max_tokens"] == 50
    assert "max_completion_tokens" not in con_override


@pytest.mark.parametrize(
    ("modelo", "clave_esperada"),
    [
        # Modelos nuevos: `max_completion_tokens` aunque no se mande reasoning.
        ("gpt-5-mini", "max_completion_tokens"),
        ("GPT-5", "max_completion_tokens"),
        ("o1-preview", "max_completion_tokens"),
        ("o3-mini", "max_completion_tokens"),
        ("o4-mini", "max_completion_tokens"),
        # Modelos clásicos: `max_tokens`.
        ("gpt-4o", "max_tokens"),
        ("gpt-4o-mini", "max_tokens"),
        ("deepseek-chat", "max_tokens"),
    ],
)
async def test_clave_de_max_tokens_segun_el_modelo_sin_reasoning(servidor, modelo, clave_esperada):
    guion = servidor((200, RESPUESTA_OK))

    await _cliente().chat(MENSAJES, model=modelo, max_tokens=300, temperature=0.1)

    payload = guion.payload()
    otra = {"max_tokens", "max_completion_tokens"} - {clave_esperada}
    assert payload[clave_esperada] == 300
    assert otra.isdisjoint(payload)
    # Sin reasoning se manda la temperatura pedida.
    assert payload["temperature"] == 0.1
    assert "reasoning_effort" not in payload


async def test_modelo_igual_al_por_defecto_conserva_el_reasoning(servidor):
    guion = servidor((200, RESPUESTA_OK), (200, RESPUESTA_OK))
    cliente = _cliente(default_reasoning_effort="high")

    # Pasar explícitamente el modelo por defecto no cuenta como "override".
    await cliente.chat(MENSAJES, model="modelo-base", max_tokens=80)
    # Un reasoning_effort="" explícito apaga el razonamiento por defecto.
    await cliente.chat(MENSAJES, reasoning_effort="", max_tokens=80)

    con_defecto, apagado = guion.payload(0), guion.payload(1)
    assert con_defecto["reasoning_effort"] == "high"
    assert con_defecto["max_completion_tokens"] == 80
    assert "temperature" not in con_defecto
    assert "reasoning_effort" not in apagado
    assert apagado["temperature"] == 0.7
    assert apagado["max_tokens"] == 80


async def test_sin_tools_no_se_mandan_claves_vacias(servidor):
    guion = servidor((200, RESPUESTA_OK))
    await _cliente().chat(MENSAJES, tools=[], tool_choice=None)
    payload = guion.payload()
    assert "tools" not in payload and "tool_choice" not in payload


async def test_sin_api_key_no_hace_ninguna_peticion(servidor):
    guion = servidor((200, RESPUESTA_OK))

    with pytest.raises(LLMError) as exc:
        await _cliente(api_key="").chat(MENSAJES)

    assert "Falta API key de deepseek" in str(exc.value)
    assert "Configúrala" in str(exc.value)
    assert guion.peticiones == []


# ─────────────────────────── Reintentos por estado HTTP ───────────────────────────

@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
async def test_estado_transitorio_se_reintenta_y_luego_responde(servidor, esperas, status):
    guion = servidor((status, "servidor ocupado"), (200, RESPUESTA_OK))

    assert await _cliente().chat(MENSAJES) == RESPUESTA_OK
    assert len(guion.peticiones) == 2
    assert esperas == [0.5]
    # El reintento manda exactamente la misma petición.
    assert guion.payload(0) == guion.payload(1)


async def test_backoff_exponencial_hasta_agotar_reintentos(servidor, esperas):
    guion = servidor((503, "caido"), (503, "caido"), (503, "sigue caido"))

    with pytest.raises(LLMError) as exc:
        await _cliente().chat(MENSAJES)

    assert len(guion.peticiones) == 3  # 1 intento + max_retries=2
    assert esperas == [0.5, 1.0]
    assert str(exc.value) == "deepseek respondió HTTP 503: sigue caido"


async def test_backoff_con_mas_reintentos_configurados(servidor, esperas):
    guion = servidor(*[(500, "error")] * 4, (200, RESPUESTA_OK))

    assert await _cliente(max_retries=4).chat(MENSAJES) == RESPUESTA_OK
    assert len(guion.peticiones) == 5
    assert esperas == [0.5, 1.0, 2.0, 4.0]


async def test_rate_limit_persistente_lanza_llmerror(servidor, esperas):
    servidor((429, "rate limit"), (429, "rate limit"), (429, "rate limit"))

    with pytest.raises(LLMError, match=r"^deepseek respondió HTTP 429"):
        await _cliente().chat(MENSAJES)
    assert esperas == [0.5, 1.0]


async def test_sin_reintentos_configurados_falla_al_primer_5xx(servidor, esperas):
    guion = servidor((503, "caido"))

    with pytest.raises(LLMError, match="HTTP 503"):
        await _cliente(max_retries=0).chat(MENSAJES)
    assert len(guion.peticiones) == 1
    assert esperas == []


@pytest.mark.parametrize("status", [400, 401, 403, 404, 422])
async def test_error_de_cliente_no_se_reintenta(servidor, esperas, status):
    guion = servidor((status, '{"error": "solicitud invalida"}'), (200, RESPUESTA_OK))

    with pytest.raises(LLMError) as exc:
        await _cliente().chat(MENSAJES)

    assert len(guion.peticiones) == 1
    assert esperas == []
    assert str(exc.value) == (
        f'deepseek respondió HTTP {status}: {{"error": "solicitud invalida"}}'
    )


async def test_mensaje_de_error_recorta_el_cuerpo_a_500_caracteres(servidor):
    servidor((400, "x" * 2000))

    with pytest.raises(LLMError) as exc:
        await _cliente().chat(MENSAJES)

    assert str(exc.value) == "deepseek respondió HTTP 400: " + "x" * 500


# ─────────────────────────── Errores de red y timeouts ───────────────────────────

async def test_error_de_red_se_reintenta_con_backoff(servidor, esperas):
    guion = servidor(httpx.ConnectError, httpx.ConnectError, (200, RESPUESTA_OK))

    assert await _cliente().chat(MENSAJES) == RESPUESTA_OK
    assert len(guion.peticiones) == 3
    assert esperas == [0.5, 1.0]


async def test_error_de_red_persistente_lanza_llmerror_en_espanol(servidor, esperas):
    guion = servidor(httpx.ConnectError, httpx.ReadError, httpx.ConnectError)

    with pytest.raises(LLMError) as exc:
        await _cliente().chat(MENSAJES)

    assert len(guion.peticiones) == 3
    assert esperas == [0.5, 1.0]
    assert str(exc.value).startswith("Error de red llamando a deepseek:")
    assert isinstance(exc.value.__cause__, httpx.ConnectError)


async def test_mezcla_de_429_y_error_de_red_termina_bien(servidor, esperas):
    guion = servidor((429, "espera"), httpx.ConnectError, (200, RESPUESTA_OK))

    assert await _cliente().chat(MENSAJES) == RESPUESTA_OK
    assert len(guion.peticiones) == 3
    assert esperas == [0.5, 1.0]


@pytest.mark.parametrize("timeout", [httpx.ReadTimeout, httpx.ConnectTimeout])
async def test_timeout_se_reintenta_una_vez(servidor, esperas, timeout):
    guion = servidor(timeout, (200, RESPUESTA_OK))

    assert await _cliente().chat(MENSAJES) == RESPUESTA_OK
    assert len(guion.peticiones) == 2
    assert esperas == [0.5]


async def test_timeout_repetido_no_se_reintenta_mas_de_una_vez(servidor, esperas):
    # Queda un 200 en el guion para demostrar que NO hay tercer intento aunque
    # max_retries permitiría más.
    guion = servidor(httpx.ReadTimeout, httpx.ReadTimeout, (200, RESPUESTA_OK))

    with pytest.raises(LLMError) as exc:
        await _cliente(timeout=120.0, max_retries=5).chat(MENSAJES)

    assert len(guion.peticiones) == 2
    assert esperas == [0.5]
    assert str(exc.value) == "Error de red llamando a deepseek: timeout tras 120s"
    assert isinstance(exc.value.__cause__, httpx.TimeoutException)
    assert guion.timeouts == [120.0, 120.0]


@pytest.mark.xfail(
    strict=True,
    reason=(
        "BUG: un 200 con cuerpo que no es JSON (página HTML de un proxy, cuerpo "
        "vacío) escapa como json.JSONDecodeError en vez de LLMError, así que se "
        "saltan los `except LLMError` del agente, el clasificador y el formateador."
    ),
)
@pytest.mark.parametrize("cuerpo", ["<html>502 Bad Gateway</html>", ""])
async def test_respuesta_200_que_no_es_json_lanza_llmerror(servidor, cuerpo):
    servidor((200, cuerpo))
    with pytest.raises(LLMError):
        await _cliente().chat(MENSAJES)


# ─────────────────────────── Clientes singleton ───────────────────────────

def test_cliente_deepseek_singleton_con_timeout_largo(monkeypatch):
    monkeypatch.setattr(llm_clients, "_deepseek", None)
    ajustes = get_settings()

    cliente = llm_clients.deepseek_client()

    assert llm_clients.deepseek_client() is cliente
    assert cliente.base_url == "https://api.deepseek.com/v1"
    assert cliente.provider_name == "deepseek"
    assert cliente.timeout == 120.0
    assert cliente.max_retries == 2
    # Toma la clave y el modelo de la configuración (en pruebas, la clave falsa).
    assert cliente.api_key == ajustes.deepseek_api_key == "sk-prueba-sin-red"
    assert cliente.default_model == ajustes.deepseek_model
    # DeepSeek no recibe `reasoning_effort`: sin valor por defecto.
    assert cliente.default_reasoning_effort == ""


def test_cliente_openai_singleton(monkeypatch):
    monkeypatch.setattr(llm_clients, "_openai", None)
    ajustes = get_settings()

    cliente = llm_clients.openai_client()

    assert llm_clients.openai_client() is cliente
    assert cliente.base_url == "https://api.openai.com/v1"
    assert cliente.provider_name == "openai"
    assert cliente.timeout == 60.0
    assert cliente.max_retries == 2
    assert cliente.api_key == ajustes.openai_api_key == "sk-prueba-sin-red"
    assert cliente.default_model == ajustes.openai_model
    assert cliente.default_reasoning_effort == ajustes.openai_reasoning_effort
