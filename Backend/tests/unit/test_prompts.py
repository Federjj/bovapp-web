"""Pruebas del armado de los system prompts de Sia (services/prompts.py).

Cubre, siempre con fechas fijas y sin llamar a ningún LLM:

- que cada prompt (agente web, agente de voz, clasificador de intención y
  formateador) se arma sin errores ni marcadores `{...}` sin reemplazar;
- que incluye la fecha pedida (ISO y larga) y calcula bien "ayer" y los
  límites del mes en los bordes de mes, año y año bisiesto;
- las reglas clave del modo voz: una llamada por cada monto, la única
  excepción del monto faltante (sin inventar ni poner S/ 0), el cierre
  "Toca Listo para guardar" y la flota inyectada antes del apéndice; y que
  esas reglas exclusivas de voz no aparecen en el prompt del chat web;
- que las PRELIMINARES de factura (capacidad, reglas y herramienta) van solo
  en el chat completo y nunca en el prompt ni en las herramientas del modo voz
  (la app Android ya instalada usa la voz y no debe recibir ese texto);
- que el nombre del usuario reemplaza al respaldo "el usuario" y nada más;
- que las herramientas que los prompts ordenan llamar existen de verdad;
- que ningún texto que lee el modelo contiene voseo rioplatense (con un
  detector que respeta los falsos positivos: pretéritos como "anoté" o
  "salí", "estás", y los enclíticos con tilde de tú como "fíjate").
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date

import pytest

import bovapp.services.agent as agent
from bovapp.services import prompts
from bovapp.services.tool_schemas import TOOLS

FECHA = date(2026, 9, 28)  # lunes
FLOTA = (
    "FLOTA ACTUAL DEL USUARIO (dato de prueba):\n"
    '- alias "P2R" → bus_id 1\n- alias "K1R" → bus_id 2'
)
_CABECERA_VOZ = "MODO ASISTENTE RÁPIDO POR VOZ"
_PREFIJOS_DE_HERRAMIENTA = (
    "register_", "query_", "list_", "delete_", "set_", "generate_", "get_",
    "find_", "read_", "update_", "analyze_", "process_", "ask_", "confirm_",
    "mark_", "change_",
)


def _plano(texto: str) -> str:
    """Colapsa espacios y saltos de línea para buscar frases completas."""
    return " ".join(texto.split())


def _todos_los_prompts(fecha: date = FECHA) -> dict[str, str]:
    return {
        "agente_web": prompts.agent_prompt(fecha, user_name="Ramiro"),
        "agente_voz": prompts.agent_prompt(
            fecha, user_name="Ramiro", quick_mode=True, fleet_context=FLOTA
        ),
        "intencion": prompts.intent_prompt(fecha, user_name="Ramiro"),
        "formateador": prompts.formatter_prompt(user_name="Ramiro"),
    }


def _herramientas_nombradas(texto: str) -> set[str]:
    """Identificadores entre comillas invertidas con forma de herramienta."""
    return {
        n for n in re.findall(r"`([a-z][a-z0-9_]*)`", texto)
        if n.startswith(_PREFIJOS_DE_HERRAMIENTA)
    }


# ─────────────────────────── Armado y fecha ───────────────────────────

@pytest.mark.parametrize("nombre", ["agente_web", "agente_voz", "intencion", "formateador"])
def test_prompt_se_arma_sin_marcadores_pendientes(nombre):
    texto = _todos_los_prompts()[nombre]
    assert len(texto) > 1000
    assert re.findall(r"\{[a-z_]+\}", texto) == []


@pytest.mark.parametrize("quick_mode", [False, True], ids=["web", "voz"])
def test_prompt_del_agente_incluye_la_fecha(quick_mode):
    texto = prompts.agent_prompt(FECHA, quick_mode=quick_mode)
    assert "lunes 28 de setiembre de 2026 (ISO: 2026-09-28)" in texto


def test_prompt_del_agente_depende_solo_de_la_fecha_recibida():
    # Fecha que no aparece escrita a mano en ninguna plantilla (el apéndice de
    # voz sí trae "2026-01-15" como ejemplo de lo que NO se debe decir).
    otra = date(2027, 11, 4)
    texto = prompts.agent_prompt(otra, quick_mode=True)
    assert "jueves 4 de noviembre de 2027 (ISO: 2027-11-04)" in texto
    assert "2026-09-28" not in texto
    # Misma fecha → mismo prompt (determinista).
    assert texto == prompts.agent_prompt(otra, quick_mode=True)


@pytest.mark.parametrize(
    ("hoy", "ayer"),
    [
        (date(2026, 9, 28), "2026-09-27"),
        (date(2026, 3, 1), "2026-02-28"),
        (date(2028, 3, 1), "2028-02-29"),
        (date(2026, 1, 1), "2025-12-31"),
    ],
)
def test_prompt_de_intencion_calcula_ayer_en_los_bordes(hoy, ayer):
    texto = prompts.intent_prompt(hoy)
    assert f'- "hoy" → {hoy.isoformat()}' in texto
    assert f'- "ayer" → {ayer}' in texto


@pytest.mark.parametrize(
    ("hoy", "inicio", "fin"),
    [
        (date(2026, 2, 10), "2026-02-01", "2026-02-28"),
        (date(2028, 2, 10), "2028-02-01", "2028-02-29"),
        (date(2026, 12, 31), "2026-12-01", "2026-12-31"),
        (date(2026, 9, 1), "2026-09-01", "2026-09-30"),
    ],
)
def test_prompt_de_intencion_incluye_los_limites_del_mes(hoy, inicio, fin):
    assert f"(rango {inicio} a {fin})" in prompts.intent_prompt(hoy)


def test_nombre_de_usuario_y_respaldo_sin_nombre():
    """Sin nombre se usa "el usuario" en lugar del nombre (nunca queda vacío
    ni el marcador crudo). Se compara el prompt completo porque "el usuario"
    ya aparece muchas veces en el texto fijo de las plantillas, y se usa un
    nombre que no figura en ellas ("Ramiro" sí aparece en un ejemplo fijo)."""
    nombre = "Rosaura"
    for armar in (
        lambda n: prompts.agent_prompt(FECHA, user_name=n, quick_mode=True),
        lambda n: prompts.intent_prompt(FECHA, user_name=n),
        lambda n: prompts.formatter_prompt(user_name=n),
    ):
        con_nombre = armar(nombre)
        assert nombre in con_nombre
        sin_nombre = armar("")
        assert nombre not in sin_nombre
        assert "{user_name}" not in sin_nombre
        assert sin_nombre == armar("el usuario")
        # El nombre solo reemplaza al respaldo: mismo texto salvo el nombre.
        assert con_nombre.replace(nombre, "el usuario") == sin_nombre


# ─────────────────────────── Modo voz ───────────────────────────

def _sin_preliminares(web: str) -> str:
    """Prompt web sin las partes exclusivas del chat completo."""
    return web.replace(prompts._PRELIMINARES_CAPACIDAD, "").replace(
        prompts._PRELIMINARES_BLOQUE, ""
    )


def test_modo_voz_agrega_el_apendice_al_prompt_web():
    """La voz es el prompt web (sin las preliminares) más el apéndice."""
    web = prompts.agent_prompt(FECHA, user_name="Ramiro")
    voz = prompts.agent_prompt(FECHA, user_name="Ramiro", quick_mode=True)
    assert _CABECERA_VOZ not in web
    assert _CABECERA_VOZ in voz
    assert voz.startswith(_sin_preliminares(web))


def test_flota_inyectada_va_una_vez_y_antes_del_apendice():
    voz = prompts.agent_prompt(FECHA, quick_mode=True, fleet_context=FLOTA)
    assert voz.count(FLOTA) == 1
    assert voz.index(FLOTA) < voz.index(_CABECERA_VOZ)
    # Sin flota no aparece nada de la flota de prueba.
    assert "bus_id 2" not in prompts.agent_prompt(FECHA, quick_mode=True)


@pytest.mark.parametrize(
    "regla",
    [
        # Una llamada por cada monto, todas en la misma respuesta.
        "haces UNA tool call por CADA monto, TODAS en la MISMA respuesta",
        "EJECUTA LA TOOL — UNA POR CADA MONTO QUE DIJO EL USUARIO",
        # Prohibido preguntar...
        "LEY ABSOLUTA: PROHIBIDO PREGUNTAR",
        # ...salvo el monto faltante: sin inventarlo ni poner S/ 0.
        "ÚNICA EXCEPCIÓN: si falta el MONTO de un gasto o ingreso, NO lo inventes "
        "ni pongas S/ 0 (el sistema rechaza S/ 0)",
        "pregunta SOLO el monto que falta",
        "NUNCA registres un gasto sin monto",
        # Cierre obligatorio de cada acción.
        "Toca Listo para guardar",
        # Tuteo obligatorio.
        "TERMINANTEMENTE PROHIBIDO el voseo",
    ],
)
def test_modo_voz_incluye_las_reglas_clave(regla):
    voz = prompts.agent_prompt(FECHA, quick_mode=True, fleet_context=FLOTA)
    # Se busca en el apéndice de voz, no en todo el prompt: la regla debe
    # venir del modo voz y no sobrevivir por casualidad en el texto web.
    apendice = _plano(voz.split(_CABECERA_VOZ, 1)[1])
    assert regla in apendice


@pytest.mark.parametrize(
    "regla_solo_voz",
    ["Toca Listo para guardar", "PROHIBIDO PREGUNTAR", "UNA POR CADA MONTO"],
)
def test_reglas_de_voz_no_se_filtran_al_chat_web(regla_solo_voz):
    """En la web no hay botón "Listo" y el agente SÍ debe preguntar (bus
    ambiguo, datos faltantes): esas reglas son exclusivas del modo voz."""
    web = _plano(prompts.agent_prompt(FECHA, user_name="Rosaura"))
    assert regla_solo_voz not in web


def test_herramientas_nombradas_en_modo_voz_existen_en_el_subconjunto_de_voz():
    apendice = prompts.agent_prompt(FECHA, quick_mode=True).split(_CABECERA_VOZ, 1)[1]
    nombradas = _herramientas_nombradas(apendice)
    assert {"register_expense", "mark_day", "change_tarifa"} <= nombradas
    # `list_buses` solo aparece para decir que en voz no existe.
    assert re.search(r"en voz no existe `list_buses`", apendice, re.IGNORECASE)
    assert nombradas - {"list_buses"} <= agent._QUICK_MODE_TOOL_NAMES


@pytest.mark.xfail(
    strict=True,
    reason=(
        "BUG: el prompt del agente web ordena llamar `confirm_data_for_document` y "
        "`generate_document`, que se deprecaron (Fase 8.1) y ya no están declaradas "
        "en TOOLS; si el modelo obedece, execute_tool responde 'Tool desconocida'."
    ),
)
def test_prompt_web_solo_ordena_herramientas_declaradas():
    declaradas = {t["function"]["name"] for t in TOOLS}
    nombradas = _herramientas_nombradas(prompts.agent_prompt(FECHA))
    assert sorted(nombradas - declaradas) == []


# ─────────────────── Preliminares: solo en el chat completo ───────────────────
# La app Android ya instalada usa sobre todo el asistente rápido por voz
# (quick_mode). Las preliminares de factura son del chat completo: en voz no
# está la herramienta, y su texto (~4 600 caracteres) solo agregaría latencia
# y costo, y podría hacer que la voz intente algo que no tiene.

_HERRAMIENTA_PRELIMINAR = "generar_preliminar_factura"


@pytest.mark.parametrize("flota", ["", FLOTA], ids=["sin_flota", "con_flota"])
@pytest.mark.parametrize("nombre", ["Ramiro", ""], ids=["con_nombre", "sin_nombre"])
@pytest.mark.parametrize("fecha", [FECHA, date(2026, 12, 31), date(2028, 2, 29)])
def test_prompt_de_voz_no_menciona_preliminares(flota, nombre, fecha):
    voz = prompts.agent_prompt(fecha, user_name=nombre, quick_mode=True, fleet_context=flota)
    assert "PRELIMINAR" not in voz.upper()
    assert "pre-factura" not in voz.lower()
    assert _HERRAMIENTA_PRELIMINAR not in voz


def test_prompt_del_chat_completo_trae_las_preliminares():
    web = prompts.agent_prompt(FECHA, user_name="Ramiro")
    assert _HERRAMIENTA_PRELIMINAR in web
    assert "PRELIMINARES DE FACTURA" in web
    # Una sola vez y en su lugar: la capacidad en la lista de lo que Sia puede
    # hacer, y las reglas antes de la elección de herramienta de generación.
    assert web.count(prompts._PRELIMINARES_CAPACIDAD) == 1
    assert web.count(prompts._PRELIMINARES_BLOQUE) == 1
    assert prompts._PRELIMINARES_CAPACIDAD + "- **Leer archivos" in web
    assert prompts._PRELIMINARES_BLOQUE + "REGLA DE ELECCIÓN" in web
    # Sin marcadores de la plantilla sin reemplazar.
    assert "{capacidad_preliminares}" not in web
    assert "{bloque_preliminares}" not in web


def test_herramienta_de_preliminares_no_esta_en_el_modo_voz():
    declaradas = {t["function"]["name"] for t in TOOLS}
    assert _HERRAMIENTA_PRELIMINAR in declaradas
    assert _HERRAMIENTA_PRELIMINAR not in agent._QUICK_MODE_TOOL_NAMES
    assert _HERRAMIENTA_PRELIMINAR not in {
        t["function"]["name"] for t in agent._QUICK_MODE_TOOLS
    }


class _ClienteLLMFalso:
    """Guarda lo que recibe el modelo y cierra el turno con un texto."""

    def __init__(self):
        self.llamadas: list[dict] = []

    async def chat(self, messages, **kw):
        self.llamadas.append({"messages": list(messages), **kw})
        return {
            "choices": [{"message": {"content": "Listo.", "tool_calls": None}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1},
        }


async def test_agente_de_voz_envia_el_prompt_y_las_herramientas_sin_preliminares(monkeypatch):
    """De punta a punta en `run_agent`: lo que de verdad le llega al modelo de
    voz (system prompt real + herramientas) no trae las preliminares."""
    cliente = _ClienteLLMFalso()

    async def flota_falsa(db, user_id):
        return FLOTA

    monkeypatch.setattr(agent, "_fleet_context", flota_falsa)
    monkeypatch.setattr(agent, "openai_client", lambda: cliente)

    await agent.run_agent(
        "¿cuánto ganó el P2R este mes?", [], None, FECHA,
        quick_mode=True, user_name="Ramiro",
    )

    assert len(cliente.llamadas) == 1
    sistema = cliente.llamadas[0]["messages"][0]
    assert sistema["role"] == "system"
    assert sistema["content"] == prompts.agent_prompt(
        FECHA, user_name="Ramiro", quick_mode=True, fleet_context=FLOTA
    )
    assert "PRELIMINAR" not in sistema["content"].upper()
    enviadas = {t["function"]["name"] for t in cliente.llamadas[0]["tools"]}
    assert enviadas == set(agent._QUICK_MODE_TOOL_NAMES)
    assert _HERRAMIENTA_PRELIMINAR not in enviadas


class _ResultadoVacio:
    def scalars(self):
        return self

    def all(self):
        return []


class _SesionFalsa:
    """Lo mínimo de AsyncSession que usa `run_chat_turn` (sin BD)."""

    async def get(self, modelo, ident):
        return None

    def add(self, obj):
        pass

    async def flush(self):
        pass

    async def execute(self, consulta):
        return _ResultadoVacio()

    async def commit(self):
        pass

    async def refresh(self, obj):
        pass


async def test_modo_voz_no_usa_el_clasificador_de_intencion(monkeypatch):
    """El prompt del clasificador de intención también cambió con las
    preliminares, pero el modo voz no lo usa: va directo al agente."""
    from bovapp.services import pipeline

    async def clasificador_prohibido(*a, **k):
        raise AssertionError("el modo voz no debe llamar al clasificador de intención")

    recibido: dict = {}

    async def agente_falso(**kw):
        recibido.update(kw)
        return agent.AgentResult(final_text="Listo.")

    monkeypatch.setattr(pipeline, "classify_intent", clasificador_prohibido)
    monkeypatch.setattr(pipeline, "run_agent", agente_falso)

    resultado = await pipeline.run_chat_turn(
        db=_SesionFalsa(),
        conversation_id=None,
        user_message="anota 50 de peaje para el P2R",
        today=FECHA,
        quick_mode=True,
    )

    assert recibido["quick_mode"] is True
    assert recibido["instruction"] == "anota 50 de peaje para el P2R"
    assert resultado.final_text == "Listo."


# ─────────────────────────── Voseo ───────────────────────────

_FORMAS_DE_VOSEO = (
    # Presente con acento en la última sílaba (tú: tienes, puedes, quieres…).
    "tenés", "podés", "querés", "sabés", "ponés", "hacés", "decís", "elegís",
    "elegis", "necesitás", "preferís",
    # Imperativo con tilde final (tú: mira, anota, toca…). Se excluyen las
    # formas que coinciden con el pretérito de "yo" (pedí, salí, escribí).
    "mirá", "anotá", "tocá", "registrá", "marcá", "usá", "hacé", "poné", "decí",
    "tomá", "llamá", "recordá", "analizá", "ofrecé", "confirmá", "avisá",
    "esperá", "vení", "tené", "andá", "escuchá", "contá",
    # Imperativo + enclítico sin tilde (tú: dime, avísame, fíjate, regístralo…).
    "decime", "avisame", "fijate", "contame", "mandame", "pasame", "dejame",
    "acordate", "anotalo", "registralo", "pedilo", "decilo", "hacelo", "borrala",
    "decílo", "pedíselo",
    # Pronombre rioplatense.
    "vos",
)
_PATRON_VOSEO = re.compile(
    r"(?<!\w)(?:" + "|".join(map(re.escape, _FORMAS_DE_VOSEO)) + r")(?!\w)",
    re.IGNORECASE,
)


def _voseo_en(texto: str) -> list[str]:
    """Formas de voseo encontradas (en minúsculas, sin repetir)."""
    normal = unicodedata.normalize("NFC", texto)
    return sorted({m.group(0).lower() for m in _PATRON_VOSEO.finditer(normal)})


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("¿Querés que lo anote?", ["querés"]),
        ("Decime el monto.", ["decime"]),
        ("AVISAME si falta algo", ["avisame"]),
        ("SI ELEGIS MAL, BORRALA", ["borrala", "elegis"]),
        ("Mirá, vos tenés razón", ["mirá", "tenés", "vos"]),
        ("TOMÁ LA DECISIÓN y registralo", ["registralo", "tomá"]),
    ],
)
def test_detector_de_voseo_reconoce_formas_rioplatenses(texto, esperado):
    assert _voseo_en(texto) == esperado


def test_detector_de_voseo_no_marca_formas_de_tu_ni_preteritos():
    texto = (
        "Registré S/ 500 y anoté el ingreso. Ayer salí temprano y pedí la factura; "
        "escribí la nota. ¿Estás bien? Fíjate en el monto, mira el total, "
        "anótame el peaje, dímelo, regístralo, avísame, bórrala y usé 'otro'. "
        "Dale Listo. Mira, vas bien. Usa la voz."
    )
    assert _voseo_en(texto) == []


@pytest.mark.parametrize("nombre", ["agente_web", "agente_voz", "intencion", "formateador"])
def test_prompt_sin_voseo(nombre):
    assert _voseo_en(_todos_los_prompts()[nombre]) == []


def _textos(nodo):
    """Todas las cadenas de un esquema JSON (descripciones, enums, nombres)."""
    if isinstance(nodo, str):
        yield nodo
    elif isinstance(nodo, dict):
        for valor in nodo.values():
            yield from _textos(valor)
    elif isinstance(nodo, list):
        for valor in nodo:
            yield from _textos(valor)


def test_descripciones_de_herramientas_sin_voseo():
    """El modelo también lee (y copia el tono de) las descripciones de tools."""
    assert _voseo_en("\n".join(_textos(TOOLS))) == []
