"""Pruebas de los helpers del modo rápido por voz de Sia (services/agent.py).

Cubre, sin llamar a ningún LLM ni a la base de datos:

- `_model_question`: del texto del modelo solo se rescatan las preguntas por un
  MONTO (la única pregunta permitida en voz); el resto no se lee.
- `_missing_note`: aviso de montos dichos y no registrados, en singular y plural.
- `_soles`: formato de dinero sin el ".0" que trae el float del preview.
- `_confirmation_clause` y `_synthesize_quick_confirmation`: la frase hablada de
  confirmación para gasto, ingreso extra, día trabajado y cambio de tarifa.
- `_spoken_date`: fecha hablada ("hoy", "ayer", "el 5 de agosto") con `today` fijo.
- `_finalize_quick_mutations`: quita previews fallidos, deduplica re-emisiones
  entre rondas y respeta ítems idénticos dentro de la misma ronda.
- `_is_confirmable_round`: cuándo una ronda puede cerrarse sin re-llamar al LLM.

Se usan `ToolCallRecord` y `AgentResult` reales del módulo.
"""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal

import pytest

import bovapp.services.agent as agent
from bovapp.services.agent import AgentResult, ToolCallRecord
from bovapp.services.quick_completeness import MoneyMention

HOY = date(2026, 9, 27)
HOY_ISO = HOY.isoformat()


# ─────────────────────────── Constructores de registros ───────────────────────────

def _gasto(monto=500.0, categoria="combustible", *, alias="P2R", bus_id=1,
           fecha=HOY_ISO, scope="un_bus", **extra) -> ToolCallRecord:
    """Preview OK de `register_expense` tal como lo devuelve el dry_run."""
    result = {
        "ok": True, "preview": True, "scope": scope, "fecha": fecha,
        "monto": monto, "categoria": categoria, "descripcion": categoria,
        "bus_id": bus_id, "bus_alias": alias,
    }
    result.update(extra)
    return ToolCallRecord(
        name="register_expense",
        args={"monto": monto, "categoria": categoria, "fecha": fecha},
        result=result,
    )


def _ingreso(monto=150.0, *, alias="K1R", descripcion="ruta extra", fecha=HOY_ISO):
    return ToolCallRecord(
        name="register_extra_income",
        args={"monto": monto},
        result={
            "ok": True, "preview": True, "monto": monto, "fecha": fecha,
            "bus_id": 2, "bus_alias": alias, "descripcion": descripcion,
        },
    )


def _dia(trabajado=True, *, alias="P2R", fecha=HOY_ISO, bus_id=1):
    return ToolCallRecord(
        name="mark_day",
        args={"trabajado": trabajado, "fecha": fecha},
        result={
            "ok": True, "preview": True, "trabajado": trabajado, "fecha": fecha,
            "bus_id": bus_id, "bus_alias": alias,
            "monto": 350.0 if trabajado else None,
        },
    )


def _tarifa(nueva=350.0, *, alias="P2R", vigente_desde=HOY_ISO):
    return ToolCallRecord(
        name="change_tarifa",
        args={"nueva_tarifa": nueva},
        result={
            "ok": True, "preview": True, "nueva_tarifa": nueva, "bus_id": 1,
            "bus_alias": alias, "vigente_desde": vigente_desde,
        },
    )


def _lectura():
    return ToolCallRecord(name="query_calendar", args={}, result={"ok": True, "days": []})


def _mencion(valor: str) -> MoneyMention:
    return MoneyMention(value=Decimal(valor), snippet=f"{valor} soles", itemized=True, start=0)


def _por_rondas(*rondas: list[ToolCallRecord]) -> tuple[AgentResult, dict[int, int]]:
    """AgentResult con los registros en orden y el mapa id(registro) → ronda."""
    out = AgentResult(final_text="")
    record_round: dict[int, int] = {}
    for numero, registros in enumerate(rondas):
        for rec in registros:
            out.tool_calls.append(rec)
            record_round[id(rec)] = numero
    return out, record_round


def _ids(registros) -> list[int]:
    return [id(r) for r in registros]


# ─────────────────────────────── _model_question ───────────────────────────────

@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        (None, ""),
        ("", ""),
        ("Registré S/ 500 en combustible.", ""),
        ("Registré el combustible. ¿Cuánto fue el peaje?", "¿Cuánto fue el peaje?"),
        ("¿Quieres que lo registre?", ""),
        ("¿Para qué bus es? ¿Cuánto costó el pasaje?", "¿Cuánto costó el pasaje?"),
        (
            "¿Cuánto fue el peaje? ¿Y el monto de la cochera?",
            "¿Cuánto fue el peaje? ¿Y el monto de la cochera?",
        ),
        ("¿CUÁNTO FUE EL PEAJE?", "¿CUÁNTO FUE EL PEAJE?"),
        ("¿Qué precio tenía la llanta?", "¿Qué precio tenía la llanta?"),
        (
            "Anoté el combustible, ¿cuánto fue el peaje? Toca Listo para guardar.",
            "¿cuánto fue el peaje?",
        ),
        # Sin "¿" de apertura: se toman las oraciones que terminan en "?".
        ("Listo. Cuanto fue el peaje?", "Cuanto fue el peaje?"),
        ("Listo. Te parece bien?", ""),
    ],
)
def test_model_question_solo_rescata_preguntas_de_monto(texto, esperado):
    assert agent._model_question(texto) == esperado


# ─────────────────────────────── _missing_note ───────────────────────────────

def test_missing_note_singular():
    assert agent._missing_note([_mencion("62")]) == (
        "Ojo: mencionaste S/ 62 y no lo anoté aparte; "
        "si era otro gasto, dímelo con su rubro."
    )


def test_missing_note_dos_montos_usa_plural_y_conjuncion():
    assert agent._missing_note([_mencion("62"), _mencion("10")]) == (
        "Ojo: mencionaste S/ 62 y S/ 10 y no los anoté aparte; "
        "si era otro gasto, dímelo con su rubro."
    )


def test_missing_note_tres_montos_separa_con_comas_y_formatea_decimales():
    nota = agent._missing_note([_mencion("62.5"), _mencion("10"), _mencion("1500.5")])
    assert nota == (
        "Ojo: mencionaste S/ 62.50, S/ 10 y S/ 1,500.50 y no los anoté aparte; "
        "si era otro gasto, dímelo con su rubro."
    )


# ─────────────────────────────────── _soles ───────────────────────────────────

@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        (500.0, "S/ 500"),
        (500, "S/ 500"),
        (62.5, "S/ 62.50"),
        (62.1, "S/ 62.10"),
        (0.5, "S/ 0.50"),
        (1500.0, "S/ 1,500"),
        (1234567.891, "S/ 1,234,567.89"),
        ("62.50", "S/ 62.50"),
        (Decimal("350.00"), "S/ 350"),
        (None, "S/"),
        ("abc", "S/ abc"),
    ],
)
def test_soles_formatea_sin_punto_cero(valor, esperado):
    assert agent._soles(valor) == esperado


# ──────────────────────────── _confirmation_clause ────────────────────────────

@pytest.mark.parametrize(
    ("registro", "esperado"),
    [
        (_gasto(500.0), "Registré S/ 500 en combustible para el P2R."),
        (_gasto(200.0, "adelanto_sueldo"), "Registré S/ 200 en adelanto de sueldo para el P2R."),
        (_gasto(1200.0, "soat_seguro"), "Registré S/ 1,200 en SOAT/seguro para el P2R."),
        (_gasto(45.5, "cambio_aceite"), "Registré S/ 45.50 en cambio aceite para el P2R."),
        (
            _gasto(90.0, "otro", alias=None, bus_id=None, scope="todos_los_buses"),
            "Registré S/ 90 en otro para toda la flota.",
        ),
        (
            _gasto(90.0, "otro", alias=None, bus_id=None, scope="varios_buses",
                   buses=[{"bus_id": 1}, {"bus_id": 2}, {"bus_id": 3}]),
            "Registré S/ 90 en otro repartido entre 3 buses.",
        ),
        (
            _gasto(90.0, "otro", alias=None, bus_id=None, scope="varios_buses"),
            "Registré S/ 90 en otro repartido entre varios buses.",
        ),
        (
            _gasto(30.0, "otro", alias=None, bus_id=None, scope="extracurricular"),
            "Registré S/ 30 en otro como gasto general.",
        ),
        (_gasto(30.0, "otro", alias=None, bus_id=None, scope=None), "Registré S/ 30 en otro."),
    ],
)
def test_confirmacion_de_gasto(registro, esperado):
    assert agent._confirmation_clause(registro, HOY) == esperado


def test_confirmacion_de_ingreso_con_bus_y_descripcion_recortada():
    rec = _ingreso(150.0, alias="K1R", descripcion="  ruta extra a Zona Norte  ")
    assert agent._confirmation_clause(rec, HOY) == (
        "Anoté un ingreso extra de S/ 150 para el K1R: ruta extra a Zona Norte."
    )


def test_confirmacion_de_ingreso_sin_bus_ni_descripcion():
    rec = _ingreso(80.5, alias="", descripcion=None)
    assert agent._confirmation_clause(rec, HOY) == "Anoté un ingreso extra de S/ 80.50."


@pytest.mark.parametrize(
    ("registro", "esperado"),
    [
        (_dia(True), "Marqué el P2R como trabajado hoy."),
        (_dia(False, fecha="2026-09-26"), "Marqué el P2R como no trabajado ayer."),
        (_dia(True, alias="", fecha="2026-08-05"), "Marqué como trabajado el 5 de agosto."),
    ],
)
def test_confirmacion_de_dia_trabajado(registro, esperado):
    assert agent._confirmation_clause(registro, HOY) == esperado


@pytest.mark.parametrize(
    ("registro", "esperado"),
    [
        (_tarifa(350.0), "Dejé la tarifa del P2R en S/ 350."),
        (_tarifa(62.5, alias=""), "Dejé la tarifa en S/ 62.50."),
    ],
)
def test_confirmacion_de_tarifa(registro, esperado):
    assert agent._confirmation_clause(registro, HOY) == esperado


def test_confirmacion_de_herramienta_no_mutante_es_vacia():
    assert agent._confirmation_clause(_lectura(), HOY) == ""


def test_ningun_monto_entero_se_lee_con_punto_cero():
    registros = [_gasto(500.0), _ingreso(120.0), _tarifa(300.0), _gasto(1000.0, "llantas")]
    for rec in registros:
        frase = agent._confirmation_clause(rec, HOY)
        assert not re.search(r"\d\.0\b", frase), frase


# ───────────────────────── _synthesize_quick_confirmation ─────────────────────────

def test_sintesis_une_las_frases_y_cierra_con_toca_listo():
    texto = agent._synthesize_quick_confirmation([_gasto(500.0), _gasto(62.0, "peaje")], HOY)
    assert texto == (
        "Registré S/ 500 en combustible para el P2R. "
        "Registré S/ 62 en peaje para el P2R. Toca Listo para guardar."
    )


def test_sintesis_pone_el_aviso_antes_del_cierre():
    texto = agent._synthesize_quick_confirmation(
        [_gasto(500.0)], HOY, note="¿Cuánto fue el peaje?"
    )
    assert texto == (
        "Registré S/ 500 en combustible para el P2R. ¿Cuánto fue el peaje? "
        "Toca Listo para guardar."
    )


def test_sintesis_sin_registros_mutantes_dice_listo():
    assert agent._synthesize_quick_confirmation([], HOY) == "Listo. Toca Listo para guardar."
    assert agent._synthesize_quick_confirmation([_lectura()], HOY) == (
        "Listo. Toca Listo para guardar."
    )


# ─────────────────────────────── _spoken_date ───────────────────────────────

@pytest.mark.parametrize(
    ("iso", "hoy", "esperado"),
    [
        ("2026-09-27", HOY, "hoy"),
        ("2026-09-26", HOY, "ayer"),
        ("2026-08-05", HOY, "el 5 de agosto"),
        ("2026-12-31", HOY, "el 31 de diciembre"),
        # "mañana" no es ni hoy ni ayer: se dice la fecha.
        ("2026-08-05", date(2026, 8, 4), "el 5 de agosto"),
        # Bordes de mes y año, y año bisiesto.
        ("2025-12-31", date(2026, 1, 1), "ayer"),
        ("2026-02-28", date(2026, 3, 1), "ayer"),
        ("2028-02-29", date(2028, 3, 1), "ayer"),
    ],
)
def test_fecha_hablada(iso, hoy, esperado):
    assert agent._spoken_date(iso, hoy) == esperado


@pytest.mark.parametrize(
    ("iso", "esperado"), [("no-es-fecha", "no-es-fecha"), ("", ""), (None, "")]
)
def test_fecha_hablada_invalida_se_devuelve_tal_cual(iso, esperado):
    assert agent._spoken_date(iso, HOY) == esperado


# ─────────────────────────── _finalize_quick_mutations ───────────────────────────

@pytest.mark.parametrize(
    "resultado_fallido",
    [
        {"error": "Falta el monto del gasto"},
        {"ok": True},
        {"ok": True, "preview": False},
        "respuesta que no es un diccionario",
    ],
)
def test_finalize_quita_previews_fallidos_y_conserva_lecturas(resultado_fallido):
    ok = _gasto(500.0)
    fallido = ToolCallRecord(name="register_expense", args={}, result=resultado_fallido)
    lectura = _lectura()
    out, rondas = _por_rondas([ok, fallido, lectura])

    finales = agent._finalize_quick_mutations(out, rondas)

    assert _ids(finales) == [id(ok)]
    assert _ids(out.tool_calls) == [id(ok), id(lectura)]


def test_finalize_quita_dia_sin_preview():
    dia_fallido = ToolCallRecord(name="mark_day", args={}, result={"error": "Bus no encontrado"})
    out, rondas = _por_rondas([dia_fallido, _dia(True)])
    finales = agent._finalize_quick_mutations(out, rondas)
    assert [r.name for r in finales] == ["mark_day"]
    assert id(dia_fallido) not in _ids(out.tool_calls)


def test_finalize_reemision_en_ronda_posterior_deja_solo_la_mas_reciente():
    primera = _gasto(500.0)
    # Mismo gasto re-emitido en la ronda siguiente, con el monto en otra forma.
    reemitida = _gasto("500.00")
    out, rondas = _por_rondas([primera], [reemitida])

    finales = agent._finalize_quick_mutations(out, rondas)

    assert _ids(finales) == [id(reemitida)]
    assert _ids(out.tool_calls) == [id(reemitida)]


def test_finalize_respeta_items_identicos_en_la_misma_ronda():
    a = _gasto(10.0, "otro", descripcion="cochera")
    b = _gasto(10.0, "otro", descripcion="cochera")
    out, rondas = _por_rondas([a, b])

    finales = agent._finalize_quick_mutations(out, rondas)

    assert _ids(finales) == [id(a), id(b)]
    assert _ids(out.tool_calls) == [id(a), id(b)]


def test_finalize_deduplica_uno_a_uno():
    """Dos cocheras idénticas en la ronda 0 y una re-emisión en la ronda 1:
    la re-emisión reemplaza a UNA sola de las anteriores."""
    a = _gasto(10.0, "otro")
    b = _gasto(10.0, "otro")
    c = _gasto(10.0, "otro")
    out, rondas = _por_rondas([a, b], [c])

    finales = agent._finalize_quick_mutations(out, rondas)

    assert _ids(out.tool_calls) == [id(b), id(c)]
    assert _ids(finales) == [id(b), id(c)]


def test_finalize_conserva_items_distintos_de_rondas_distintas():
    combustible = _gasto(500.0)
    peaje = _gasto(62.0, "peaje")
    out, rondas = _por_rondas([combustible], [peaje])

    finales = agent._finalize_quick_mutations(out, rondas)

    assert _ids(finales) == [id(combustible), id(peaje)]
    assert _ids(out.tool_calls) == [id(combustible), id(peaje)]


@pytest.mark.parametrize(
    "cambio",
    [{"bus_id": 2, "alias": "K1R"}, {"fecha": "2026-09-26"}, {"categoria": "peaje"}],
)
def test_finalize_no_confunde_gastos_que_difieren_en_un_campo(cambio):
    campos = dict(cambio)
    categoria = campos.pop("categoria", "combustible")
    primera = _gasto(500.0)
    segunda = _gasto(500.0, categoria, **campos)
    out, rondas = _por_rondas([primera], [segunda])

    agent._finalize_quick_mutations(out, rondas)

    assert _ids(out.tool_calls) == [id(primera), id(segunda)]


def test_finalize_deduplica_dia_trabajado_reemitido():
    primera = _dia(True)
    reemitida = _dia(True)
    out, rondas = _por_rondas([primera], [reemitida])
    agent._finalize_quick_mutations(out, rondas)
    assert _ids(out.tool_calls) == [id(reemitida)]


def test_finalize_deduplica_tarifa_reemitida_con_la_misma_vigencia():
    primera = _tarifa(350.0)
    # El modelo re-emite la misma tarifa con el monto como texto.
    reemitida = _tarifa("350")
    out, rondas = _por_rondas([primera], [reemitida])

    finales = agent._finalize_quick_mutations(out, rondas)

    assert _ids(finales) == [id(reemitida)]
    assert _ids(out.tool_calls) == [id(reemitida)]


def test_finalize_deduplica_ingreso_extra_reemitido():
    primera = _ingreso(150.0)
    reemitida = _ingreso(150.0)
    out, rondas = _por_rondas([primera], [reemitida])
    agent._finalize_quick_mutations(out, rondas)
    assert _ids(out.tool_calls) == [id(reemitida)]


def test_finalize_deduplica_aunque_haya_una_ronda_de_por_medio():
    """Ronda 0: gasto; ronda 1: una consulta; ronda 2: el mismo gasto otra vez."""
    primera = _gasto(500.0)
    consulta = _lectura()
    reemitida = _gasto(500.0)
    out, rondas = _por_rondas([primera], [consulta], [reemitida])

    finales = agent._finalize_quick_mutations(out, rondas)

    assert _ids(finales) == [id(reemitida)]
    assert _ids(out.tool_calls) == [id(consulta), id(reemitida)]


def test_texto_hablado_coincide_con_las_cards_tras_deduplicar():
    """El S/ 500 re-emitido junto al peaje nuevo no se lee dos veces: la frase
    se arma con el mismo conjunto final que recibe el cliente."""
    combustible = _gasto(500.0)
    reemitido = _gasto(500.0)
    peaje = _gasto(62.0, "peaje")
    out, rondas = _por_rondas([combustible], [reemitido, peaje])

    finales = agent._finalize_quick_mutations(out, rondas)
    texto = agent._synthesize_quick_confirmation(finales, HOY)

    assert _ids(out.tool_calls) == [id(reemitido), id(peaje)]
    assert texto == (
        "Registré S/ 500 en combustible para el P2R. "
        "Registré S/ 62 en peaje para el P2R. Toca Listo para guardar."
    )


def test_finalize_tarifas_con_distinta_vigencia_no_se_deduplican():
    hoy = _tarifa(350.0)
    otra = _tarifa(350.0, vigente_desde="2026-10-01")
    out, rondas = _por_rondas([hoy], [otra])
    agent._finalize_quick_mutations(out, rondas)
    assert _ids(out.tool_calls) == [id(hoy), id(otra)]


def test_finalize_registro_sin_ronda_conocida_cuenta_como_ronda_cero():
    sin_ronda = _gasto(500.0)
    posterior = _gasto(500.0)
    out = AgentResult(final_text="", tool_calls=[sin_ronda, posterior])

    agent._finalize_quick_mutations(out, {id(posterior): 1})

    assert _ids(out.tool_calls) == [id(posterior)]


def test_finalize_sin_mutaciones_no_toca_las_lecturas():
    lecturas = [_lectura(), _lectura()]
    out, rondas = _por_rondas(lecturas)
    assert agent._finalize_quick_mutations(out, rondas) == []
    assert _ids(out.tool_calls) == _ids(lecturas)


# ─────────────────────────────── _is_confirmable_round ───────────────────────────────

def test_ronda_vacia_no_es_confirmable():
    assert agent._is_confirmable_round([]) is False


def test_ronda_solo_con_previews_ok_es_confirmable():
    ronda = [_gasto(500.0), _ingreso(), _dia(True), _tarifa()]
    assert agent._is_confirmable_round(ronda) is True


@pytest.mark.parametrize(
    "intruso",
    [
        _lectura(),
        ToolCallRecord(name="register_expense", args={}, result={"error": "Falta el monto"}),
        ToolCallRecord(name="register_expense", args={}, result={"ok": True}),
        ToolCallRecord(name="mark_day", args={}, result={"ok": True, "preview": False}),
        # Mutantes sin soporte dry_run: nunca se cierran como confirmables.
        ToolCallRecord(name="delete_expense", args={}, result={"ok": True, "preview": True}),
        ToolCallRecord(name="set_day_note", args={}, result={"ok": True, "preview": True}),
    ],
    ids=["lectura", "error", "sin_preview", "preview_false", "delete", "nota"],
)
def test_ronda_con_un_registro_no_confirmable(intruso):
    assert agent._is_confirmable_round([_gasto(500.0), intruso]) is False


# ─── Errores del motor de IA en el chat completo ───

@pytest.mark.parametrize(
    ("error", "esperado"),
    [
        ("Error de red llamando a deepseek: timeout tras 120s", "tardó demasiado"),
        ("Error de red llamando a deepseek: All connection attempts failed", "No pude conectarme"),
        ('deepseek respondió HTTP 401: {"error":{"message":"Authentication Fails"}}', "configuración del servidor"),
        ("openai respondió HTTP 429: rate limit", "mucha demanda"),
        ("deepseek respondió HTTP 503: <html>", "no está disponible ahora"),
        ("openai respondió HTTP 400: bad request", "decirlo de otra forma"),
        ("algo raro", "problema técnico"),
    ],
)
def test_error_del_motor_se_muestra_en_espanol_sin_detalle_tecnico(error, esperado):
    from bovapp.services.agent import _friendly_llm_error

    texto = _friendly_llm_error(Exception(error))
    assert esperado in texto
    for crudo in ("HTTP", "{", "deepseek", "openai", "Authentication"):
        assert crudo not in texto
