"""Tests del cierre de turno por voz (quick_mode) en `run_agent`.

Reproduce el bug 2026-09-27 ("500 soles de combustible para el P2R y 62 soles
de peajes" → solo se registró el S/ 500) con un cliente LLM falso, y cubre los
bordes que encontró la verificación adversarial del fix: re-emisión del ítem ya
registrado, ítems idénticos repetidos, timeout de la recuperación, tools que no
deben ejecutarse (deletes), previews fallidos y autocorrecciones.
"""
import asyncio
import json
from datetime import date

import pytest

import bovapp.services.agent as agent

TODAY = date(2026, 9, 27)
BUG = "Apúntame 500 soles de combustible para el P2R y 62 soles de peajes."


def _tc(name: str, args: dict, idx: int = 0) -> dict:
    return {
        "id": f"call_{name}_{idx}",
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(args)},
    }


def _exp(monto, categoria="combustible", idx=0, bus="p2r") -> dict:
    return _tc(
        "register_expense",
        {"bus_alias": bus, "monto": monto, "categoria": categoria,
         "descripcion": categoria, "fecha": TODAY.isoformat()},
        idx,
    )


def _resp(tool_calls=None, content=None) -> dict:
    return {
        "choices": [{"message": {"content": content, "tool_calls": tool_calls}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    }


class FakeClient:
    """Devuelve respuestas guionadas en orden y registra cada llamada."""

    def __init__(self, *responses, delay_on: int | None = None, raise_on: int | None = None):
        self.responses = list(responses)
        self.calls: list[dict] = []
        self.delay_on = delay_on
        self.raise_on = raise_on

    async def chat(self, messages, **kw):
        n = len(self.calls)
        self.calls.append({"messages": list(messages), **kw})
        if self.raise_on == n:
            raise agent.LLMError("motor caído")
        if self.delay_on == n:
            await asyncio.sleep(5)
        return self.responses.pop(0)


@pytest.fixture
def executed():
    return []


@pytest.fixture
def setup(monkeypatch, executed):
    """Aísla run_agent: sin BD, sin prompt real, execute_tool simulado."""

    async def fake_fleet(db, user_id):
        return ""

    async def fake_execute(name, args, db, *, user_id=None, dry_run=False):
        executed.append((name, dry_run))
        if name == "register_expense":
            if not args.get("monto"):
                return {"error": "Falta el monto del gasto"}
            return {
                "ok": True, "preview": dry_run, "scope": "un_bus",
                "fecha": args.get("fecha"), "monto": float(args["monto"]),
                "categoria": args.get("categoria", "otro"),
                "descripcion": args.get("descripcion", ""),
                "bus_id": 1 if args.get("bus_alias") == "p2r" else 2,
                "bus_alias": args.get("bus_alias"),
            }
        if name == "query_calendar":
            return {"ok": True, "days": []}
        if name == "mark_day":
            trabajado = args.get("trabajado", True)
            return {
                "ok": True, "preview": dry_run, "trabajado": trabajado,
                "fecha": args.get("fecha"), "bus_id": 1, "bus_alias": "p2r",
                "monto": 350.0 if trabajado else None,   # tarifa vigente del bus
            }
        return {"ok": True}

    monkeypatch.setattr(agent, "_fleet_context", fake_fleet)
    monkeypatch.setattr(agent, "agent_prompt", lambda *a, **k: "SYSTEM")
    monkeypatch.setattr(agent, "execute_tool", fake_execute)

    def install(client):
        monkeypatch.setattr(agent, "openai_client", lambda: client)
        return client

    return install


async def _run(instruction, on_tool_call=None):
    return await agent.run_agent(
        instruction, [], None, TODAY,
        on_tool_call=on_tool_call, quick_mode=True, user_name="Ramiro",
    )


def _expenses(out):
    return [r for r in out.tool_calls if r.name == "register_expense"]


async def test_bug_original_recupera_el_segundo_gasto(setup):
    client = setup(FakeClient(
        _resp([_exp(500)]),
        _resp([_exp(62, "peaje")]),
    ))
    out = await _run(BUG)
    assert [r.result["monto"] for r in _expenses(out)] == [500.0, 62.0]
    assert len(client.calls) == 2
    recovery = client.calls[1]
    assert recovery["tool_choice"] == "auto"
    nudge = recovery["messages"][-1]
    assert nudge["role"] == "system" and "S/ 62" in nudge["content"]
    assert "Registré S/ 500 en" in out.final_text and "Registré S/ 62 en" in out.final_text
    assert "Ojo" not in out.final_text


async def test_sin_faltantes_no_hay_llamada_extra(setup):
    client = setup(FakeClient(_resp([_exp(500), _exp(62, "peaje", 1)])))
    out = await _run(BUG)
    assert len(client.calls) == 1
    assert len(_expenses(out)) == 2


async def test_recuperacion_reemite_el_500_y_se_descarta(setup):
    setup(FakeClient(
        _resp([_exp(500)]),
        _resp([_exp(500, idx=1), _exp(62, "peaje", 2)]),
    ))
    out = await _run(BUG)
    assert [r.result["monto"] for r in _expenses(out)] == [500.0, 62.0]


async def test_recuperacion_solo_texto_deja_aviso(setup):
    setup(FakeClient(_resp([_exp(500)]), _resp(content="ok")))
    out = await _run(BUG)
    assert len(_expenses(out)) == 1
    assert "mencionaste S/ 62 y no lo anoté aparte" in out.final_text
    assert out.final_text.endswith("Toca Listo para guardar.")


async def test_recuperacion_timeout_no_pierde_la_card(setup, monkeypatch):
    monkeypatch.setattr(agent, "_RECOVERY_TIMEOUT_S", 0.05)
    setup(FakeClient(_resp([_exp(500)]), _resp([_exp(62, "peaje")]), delay_on=1))
    out = await _run(BUG)
    assert [r.result["monto"] for r in _expenses(out)] == [500.0]
    assert "mencionaste S/ 62 y no lo anoté aparte" in out.final_text


async def test_recuperacion_error_del_motor_no_pierde_la_card(setup):
    setup(FakeClient(_resp([_exp(500)]), _resp([_exp(62)]), raise_on=1))
    out = await _run(BUG)
    assert [r.result["monto"] for r in _expenses(out)] == [500.0]
    assert "mencionaste S/ 62 y no lo anoté aparte" in out.final_text


async def test_recuperacion_nunca_ejecuta_deletes(setup, executed):
    setup(FakeClient(
        _resp([_exp(500)]),
        _resp([_tc("delete_expense", {"expense_id": 7}), _exp(62, "peaje", 1)]),
    ))
    out = await _run(BUG)
    assert ("delete_expense", False) not in executed
    assert all(name != "delete_expense" for name, _ in executed)
    assert [r.result["monto"] for r in _expenses(out)] == [500.0, 62.0]
    # Todo lo de voz corrió en dry_run.
    assert all(dry for name, dry in executed if name == "register_expense")


async def test_montos_repetidos_10_y_10(setup):
    setup(FakeClient(
        _resp([_exp(62, "peaje", bus="k1r"), _exp(10, "otro", 1, bus="k1r")]),
        _resp([_exp(10, "otro", 2, bus="k1r")]),
    ))
    out = await _run("62 de peajes y 10 de cochera y 10 de cochera para el K1R")
    assert sorted(r.result["monto"] for r in _expenses(out)) == [10.0, 10.0, 62.0]


async def test_preview_fallido_no_llega_al_cliente(setup):
    frames = []

    async def on_tool_call(name, args, result):
        frames.append((name, result))

    setup(FakeClient(
        _resp([_exp(None)]),                      # dry_run → error "Falta el monto"
        _resp(content="¿Cuánto fue el combustible?"),
    ))
    out = await _run("Apúntame combustible para el P2R", on_tool_call)
    assert frames == []
    assert _expenses(out) == []
    assert out.final_text == "¿Cuánto fue el combustible?"


async def test_reemision_en_ronda_posterior_se_deduplica(setup):
    setup(FakeClient(
        _resp([_exp(500), _tc("query_calendar", {"bus_alias": "p2r"}, 1)]),
        _resp([_exp(500, idx=2)]),
    ))
    out = await _run("Apúntame 500 soles de combustible para el P2R")
    assert [r.result["monto"] for r in _expenses(out)] == [500.0]
    assert out.final_text.count("Registré") == 1


async def test_autocorreccion_no_dispara_recuperacion(setup):
    client = setup(FakeClient(_resp([_exp(60)])))
    out = await _run("Apúntame 50 soles de combustible, no, perdón, 60 soles para el P2R")
    assert len(client.calls) == 1
    assert "Ojo" not in out.final_text


async def test_cierre_con_texto_avisa_lo_faltante(setup):
    setup(FakeClient(
        _resp([_exp(500), _tc("query_calendar", {"bus_alias": "p2r"}, 1)]),
        _resp(content="Listo, anoté el combustible."),
    ))
    out = await _run(BUG)
    assert [r.result["monto"] for r in _expenses(out)] == [500.0]
    assert "mencionaste S/ 62 y no lo anoté aparte" in out.final_text


async def test_tarifa_del_dia_no_dispara_recuperacion(setup):
    client = setup(FakeClient(_resp([_tc("mark_day", {
        "bus_alias": "p2r", "fecha": TODAY.isoformat(), "trabajado": True,
    })])))
    out = await _run("marca que el P2R trabajó hoy a 350 soles")
    assert len(client.calls) == 1          # sin ronda extra
    assert "Ojo" not in out.final_text      # sin aviso falso
    assert [r.name for r in out.tool_calls] == ["mark_day"]
