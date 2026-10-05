"""Contrato entre el esquema de herramientas de Sia y su implementación.

Verifica, sin base de datos ni LLM, que:

- cada herramienta declarada en `services/tool_schemas.TOOLS` tiene su ejecutor
  en `services/tool_executor.TOOL_EXECUTORS`, y no hay ejecutores sin declarar;
- los esquemas están bien formados (nombres únicos, `required` contenido en
  `properties`) y los ejecutores comparten la firma `(args, db, user_id)`;
- las categorías y alcances de gasto del esquema coinciden con los enums del
  modelo (`ExpenseCategory`, `ExpenseScope`, `DocumentScope`);
- el subconjunto de herramientas del modo voz (`agent._QUICK_MODE_TOOL_NAMES`)
  está contenido en el total y cubre todas las herramientas dry-run;
- `execute_tool` solo pasa `dry_run` a las herramientas que lo soportan,
  convierte errores en un resultado `{"error": ...}` y, sin usuario, usa el
  usuario por defecto;
- las herramientas dry-run del backend son exactamente las que la app Android
  confirma (constante `MUTATING_TOOLS` de VoiceRecorderViewModel.kt).
"""
from __future__ import annotations

import inspect
import re
from pathlib import Path

import pytest

import bovapp.services.agent as agent
from bovapp.models.document import DocumentScope
from bovapp.models.expense import ExpenseCategory, ExpenseScope
from bovapp.services.tool_executor import _DRY_RUN_AWARE_TOOLS, TOOL_EXECUTORS, execute_tool
from bovapp.services.tool_schemas import EXPENSE_CATEGORIES, TOOLS

_RAIZ_REPO = Path(__file__).resolve().parents[3]
_VIEWMODEL_VOZ = (
    _RAIZ_REPO / "Bovapp" / "app" / "src" / "main" / "java" / "com" / "bova" / "Bovapp"
    / "ui" / "voice" / "VoiceRecorderViewModel.kt"
)


def _declaradas() -> list[str]:
    return [t["function"]["name"] for t in TOOLS]


def _esquema(nombre: str) -> dict:
    for t in TOOLS:
        if t["function"]["name"] == nombre:
            return t["function"]
    raise AssertionError(f"La herramienta {nombre!r} no está declarada")


def _propiedades_con_nombre(nodo, clave: str):
    """Recorre un esquema JSON y devuelve cada propiedad llamada `clave`."""
    if isinstance(nodo, dict):
        props = nodo.get("properties")
        if isinstance(props, dict) and clave in props:
            yield props[clave]
        for valor in nodo.values():
            yield from _propiedades_con_nombre(valor, clave)
    elif isinstance(nodo, list):
        for valor in nodo:
            yield from _propiedades_con_nombre(valor, clave)


# ───────────────────────── Esquema ↔ ejecutores ─────────────────────────

def test_nombres_de_herramientas_unicos():
    nombres = _declaradas()
    repetidos = sorted({n for n in nombres if nombres.count(n) > 1})
    assert repetidos == []


def test_cada_herramienta_declarada_tiene_ejecutor():
    sin_ejecutor = sorted(set(_declaradas()) - set(TOOL_EXECUTORS))
    assert sin_ejecutor == [], f"Declaradas sin implementación: {sin_ejecutor}"


def test_no_hay_ejecutores_sin_declarar():
    """Un ejecutor que no está en TOOLS es inalcanzable para el modelo."""
    huerfanos = sorted(set(TOOL_EXECUTORS) - set(_declaradas()))
    assert huerfanos == [], f"Ejecutores sin esquema: {huerfanos}"


@pytest.mark.parametrize("herramienta", TOOLS, ids=lambda t: t["function"]["name"])
def test_esquema_bien_formado(herramienta):
    assert herramienta["type"] == "function"
    fn = herramienta["function"]
    assert re.fullmatch(r"[a-z][a-z0-9_]*", fn["name"])
    assert isinstance(fn.get("description"), str) and fn["description"].strip()
    params = fn["parameters"]
    assert params["type"] == "object"
    props = params.get("properties", {})
    assert isinstance(props, dict)
    faltantes = sorted(set(params.get("required", [])) - set(props))
    assert faltantes == [], f"`required` menciona campos inexistentes: {faltantes}"


@pytest.mark.parametrize("nombre", sorted(TOOL_EXECUTORS))
def test_ejecutor_es_corrutina_con_firma_comun(nombre):
    fn = TOOL_EXECUTORS[nombre]
    assert inspect.iscoroutinefunction(fn)
    parametros = list(inspect.signature(fn).parameters.values())
    posicionales = [
        p.name for p in parametros
        if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)
    ]
    assert posicionales[:3] == ["args", "db", "user_id"]
    # execute_tool solo pasa (args, db, user_id) y, a veces, dry_run: cualquier
    # otro parámetro obligatorio haría fallar la herramienta con TypeError.
    extra_obligatorios = [
        p.name for p in parametros[3:]
        if p.default is p.empty and p.kind not in (p.VAR_POSITIONAL, p.VAR_KEYWORD)
    ]
    assert extra_obligatorios == []


# ───────────────────────── Esquema ↔ modelos ─────────────────────────

def test_categorias_de_gasto_coinciden_con_el_enum():
    assert len(EXPENSE_CATEGORIES) == len(set(EXPENSE_CATEGORIES))
    assert set(EXPENSE_CATEGORIES) == {c.value for c in ExpenseCategory}


def test_todo_enum_de_categoria_en_los_esquemas_usa_el_catalogo():
    enums = [p["enum"] for p in _propiedades_con_nombre(TOOLS, "categoria") if "enum" in p]
    # register_expense y register_invoice_expense como mínimo.
    assert len(enums) >= 2
    for enum in enums:
        assert set(enum) == {c.value for c in ExpenseCategory}


@pytest.mark.parametrize("nombre", ["register_expense", "register_invoice_expense"])
def test_alcance_de_gasto_coincide_con_expense_scope(nombre):
    scope = _esquema(nombre)["parameters"]["properties"]["scope"]
    assert set(scope["enum"]) == {s.value for s in ExpenseScope}


def test_alcance_de_documentos_coincide_con_document_scope():
    scope = _esquema("list_documents")["parameters"]["properties"]["scope"]
    assert set(scope["enum"]) == {s.value for s in DocumentScope}


# ───────────────────────── Subconjunto de voz y dry-run ─────────────────────────

def test_subconjunto_de_voz_contenido_en_el_total():
    assert set(_declaradas()) >= agent._QUICK_MODE_TOOL_NAMES
    # Cada nombre del subconjunto se resolvió a un esquema (sin nombres perdidos).
    nombres_resueltos = [t["function"]["name"] for t in agent._QUICK_MODE_TOOLS]
    assert sorted(nombres_resueltos) == sorted(agent._QUICK_MODE_TOOL_NAMES)


def test_voz_no_expone_list_buses():
    """La flota va inyectada en el prompt de voz; `list_buses` solo agregaría
    un round-trip."""
    assert "list_buses" not in agent._QUICK_MODE_TOOL_NAMES


def test_herramientas_dry_run_estan_en_el_modo_voz():
    assert _DRY_RUN_AWARE_TOOLS <= agent._QUICK_MODE_TOOL_NAMES
    assert set(TOOL_EXECUTORS) >= _DRY_RUN_AWARE_TOOLS


@pytest.mark.parametrize("nombre", sorted(_DRY_RUN_AWARE_TOOLS))
def test_herramienta_dry_run_acepta_el_parametro(nombre):
    param = inspect.signature(TOOL_EXECUTORS[nombre]).parameters.get("dry_run")
    assert param is not None, f"{nombre} no acepta dry_run"
    assert param.kind is param.KEYWORD_ONLY
    assert param.default is False


def test_recuperables_son_dry_run_y_no_borran():
    assert agent._RECOVERABLE_TOOLS <= _DRY_RUN_AWARE_TOOLS
    assert not any(n.startswith(("delete_", "set_")) for n in agent._RECOVERABLE_TOOLS)


def test_confirmacion_por_voz_usa_la_misma_lista_dry_run():
    from bovapp.api import voice

    assert voice._DRY_RUN_AWARE_TOOLS is _DRY_RUN_AWARE_TOOLS


# ───────────────────────── execute_tool ─────────────────────────

async def test_execute_tool_con_nombre_desconocido_devuelve_error():
    assert await execute_tool("herramienta_inexistente", {}, None) == {
        "error": "Tool 'herramienta_inexistente' desconocida"
    }


async def test_execute_tool_pasa_dry_run_solo_a_herramientas_que_lo_soportan(monkeypatch):
    llamadas: list[tuple[str, dict]] = []

    async def con_dry_run(args, db, user_id, *, dry_run=False):
        llamadas.append(("register_expense", {"dry_run": dry_run}))
        return {"ok": True, "preview": dry_run}

    async def sin_dry_run(args, db, user_id):
        llamadas.append(("query_calendar", {}))
        return {"ok": True}

    monkeypatch.setitem(TOOL_EXECUTORS, "register_expense", con_dry_run)
    monkeypatch.setitem(TOOL_EXECUTORS, "query_calendar", sin_dry_run)

    assert await execute_tool("register_expense", {}, None, dry_run=True) == {
        "ok": True, "preview": True,
    }
    # Una herramienta sin soporte no recibe el parámetro (no rompe con TypeError).
    assert await execute_tool("query_calendar", {}, None, dry_run=True) == {"ok": True}
    assert await execute_tool("register_expense", {}, None) == {"ok": True, "preview": False}
    assert llamadas == [
        ("register_expense", {"dry_run": True}),
        ("query_calendar", {}),
        ("register_expense", {"dry_run": False}),
    ]


async def test_execute_tool_convierte_excepciones_en_error(monkeypatch):
    async def explota(args, db, user_id):
        raise ValueError("bus inválido")

    monkeypatch.setitem(TOOL_EXECUTORS, "query_dashboard", explota)
    assert await execute_tool("query_dashboard", {}, None) == {
        "error": "Error ejecutando 'query_dashboard': bus inválido"
    }


async def test_execute_tool_usa_el_usuario_indicado(monkeypatch):
    from uuid import UUID

    vistos = []

    async def registra_usuario(args, db, user_id):
        vistos.append(user_id)
        return {"ok": True}

    monkeypatch.setitem(TOOL_EXECUTORS, "list_buses", registra_usuario)
    usuario = UUID("12345678-1234-5678-1234-567812345678")
    await execute_tool("list_buses", {}, None, user_id=usuario)
    assert vistos == [usuario]


async def test_execute_tool_sin_usuario_usa_el_usuario_por_defecto(monkeypatch):
    """Transición a multiusuario: sin user_id se cae al usuario por defecto,
    nunca se pasa None al ejecutor (que filtraría por user_id = NULL)."""
    from bovapp.services.auth import DEFAULT_USER_ID

    vistos = []

    async def registra_usuario(args, db, user_id, *, dry_run=False):
        vistos.append((user_id, dry_run))
        return {"ok": True, "preview": dry_run}

    monkeypatch.setitem(TOOL_EXECUTORS, "register_expense", registra_usuario)
    await execute_tool("register_expense", {}, None)
    await execute_tool("register_expense", {}, None, user_id=None, dry_run=True)
    assert DEFAULT_USER_ID is not None
    assert vistos == [(DEFAULT_USER_ID, False), (DEFAULT_USER_ID, True)]


# ───────────────────────── Backend ↔ app Android ─────────────────────────

def _mutating_tools_android() -> set[str]:
    if not _VIEWMODEL_VOZ.is_file():
        pytest.skip(f"No está la app Android en {_VIEWMODEL_VOZ}")
    texto = _VIEWMODEL_VOZ.read_text(encoding="utf-8")
    m = re.search(r"\bMUTATING_TOOLS\s*=\s*setOf\((?P<cuerpo>[^)]*)\)", texto)
    assert m, "No se encontró la constante MUTATING_TOOLS en VoiceRecorderViewModel.kt"
    nombres = set(re.findall(r'"([A-Za-z0-9_]+)"', m.group("cuerpo")))
    assert nombres, "MUTATING_TOOLS está vacía o no se pudo leer"
    return nombres


def test_android_confirma_exactamente_las_herramientas_dry_run():
    android = _mutating_tools_android()
    assert android == _DRY_RUN_AWARE_TOOLS, (
        f"Solo en Android: {sorted(android - _DRY_RUN_AWARE_TOOLS)}; "
        f"solo en backend: {sorted(_DRY_RUN_AWARE_TOOLS - android)}"
    )


def test_android_solo_confirma_herramientas_declaradas():
    assert _mutating_tools_android() <= set(_declaradas())
