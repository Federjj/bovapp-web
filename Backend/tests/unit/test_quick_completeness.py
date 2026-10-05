"""Tests del verificador de completitud del asistente por voz.

Origen: "Apúntame 500 soles de combustible para el P2R y 62 soles de peajes"
registró solo el S/ 500 (bug 2026-09-27). Los casos trampa vienen de la
verificación adversarial del fix: fechas, placas, alias, cantidades, precios
por unidad, totales, céntimos, autocorrecciones y repeticiones NO deben contar
como montos nuevos (un falso positivo dispara una ronda extra al LLM).
"""
from decimal import Decimal

from bovapp.services.quick_completeness import (
    MoneyMention,
    consume_mention,
    covered_values,
    drop_fare_mentions,
    extract_money_mentions,
    format_soles,
    missing_mentions,
    should_skip_check,
)


def _vals(text: str) -> list[Decimal]:
    return [m.value for m in extract_money_mentions(text)]


D = Decimal


# ─────────────────────────── Extracción ───────────────────────────

def test_bug_original_detecta_los_dos_montos():
    assert _vals("Apúntame 500 soles de combustible para el P2R y 62 soles de peajes.") == [D(500), D(62)]


def test_itemizado_sin_la_palabra_soles():
    assert _vals("62 de peajes y 10 de cochera y 10 de cochera") == [D(62), D(10), D(10)]


def test_alias_y_placa_no_cuentan():
    assert _vals("anota 50 de combustible para el P2R-732") == [D(50)]
    assert _vals("placa P2R 732 y 62 soles de peaje") == [D(62)]
    assert _vals("P 2 R 50 soles de lavado") == [D(50)]


def test_fechas_no_cuentan():
    assert _vals("marca el 5 de agosto como no trabajado el K1R") == []
    assert _vals("del 5 al 10 de setiembre") == []
    assert _vals("el sábado 20 gasté 30 soles de cochera") == [D(30)]
    assert _vals("hoy 27 anota 40 de peaje") == [D(40)]
    assert _vals("a las 8 cargué 100 soles de combustible") == [D(100)]


def test_tarifa_solo_cuenta_con_soles():
    # Sin "soles" no hay contexto fuerte → no se verifica (comportamiento de siempre).
    assert _vals("cambia la tarifa del p2r a 130 desde el 15") == []
    assert _vals("cambia la tarifa del p2r a 130 soles") == [D(130)]


def test_cantidades_y_unidades_no_cuentan():
    assert _vals("20 galones por 300 soles") == [D(300)]
    assert _vals("para los 3 buses 90 soles de combustible") == [D(90)]
    assert _vals("cuota 3 de 12") == []
    assert _vals("el 10% de descuento") == []


def test_formatos_de_numero():
    assert _vals("S/ 45.50 de lavado") == [D("45.50")]
    assert _vals("S/500 de combustible") == [D(500)]
    assert _vals("S/.80 de peaje") == [D(80)]
    assert _vals("1,500 de llantas") == [D(1500)]
    assert _vals("2 mil soles de repuestos") == [D(2000)]
    assert _vals("3 mil 500 soles de llantas") == [D(3500)]
    assert _vals("mil 500 de combustible") == [D(1500)]


def test_precio_por_unidad_no_es_un_gasto_nuevo():
    assert _vals("300 soles de combustible, el galón estaba a 15 soles") == [D(300)]
    assert _vals("4 llantas a 300 soles cada una") == []
    assert _vals("compré 5 pernos a 8 soles c/u") == []


def test_totales_no_cuentan():
    assert _vals("500 de combustible y 62 de peajes, 562 soles en total") == [D(500), D(62)]
    assert _vals("50 en la mañana y 30 en la tarde, total 80 soles") == []


def test_centimos_no_cuentan():
    assert _vals("62 soles con 50 céntimos de peaje") == [D(62)]
    # "12 soles 50" = S/ 12.50 (forma peruana): el 50 no es otro gasto.
    assert _vals("anota 12 soles 50 de peaje para el P2R") == [D(12)]


def test_montos_con_su_propio_soles_siguen_siendo_dos():
    assert _vals("100 soles 30 soles de peaje") == [D(100), D(30)]
    assert _vals("500 soles y 62 de peaje") == [D(500), D(62)]


def test_repeticion_disfluente_cuenta_una_vez():
    assert _vals("50 soles, sí, 50 soles de combustible") == [D(50)]
    # Dos ítems con rubro y el mismo valor SÍ son dos gastos.
    assert _vals("30 soles de cochera y 30 soles de peaje") == [D(30), D(30)]


def test_snippet_para_el_aviso():
    ms = extract_money_mentions("Apúntame 500 soles de combustible para el P2R y 62 soles de peajes.")
    assert ms[1].snippet == "62 soles de peajes"
    assert ms[1].itemized is True


# ─────────────────────────── Omitir verificación ───────────────────────────

def test_autocorrecciones_omitidas():
    assert should_skip_check("no, eran 600 soles no 300 soles")
    assert should_skip_check("Apúntame 50 soles de combustible, no, perdón, 60 soles para el P2R")
    assert should_skip_check("borra el gasto de 500 soles")


def test_adjuntos_omitidos():
    assert should_skip_check("[factura: 42] registra esto como gasto de 80 soles")


def test_comando_normal_no_se_omite():
    assert not should_skip_check("Apúntame 500 soles de combustible para el P2R y 62 soles de peajes.")


# ─────────────────────────── Cobertura / multiconjunto ───────────────────────────

def _m(v) -> MoneyMention:
    return MoneyMention(value=D(str(v)), snippet=str(v), itemized=True, start=0)


def _exp(monto, **extra):
    return ("register_expense", {"ok": True, "preview": True, "monto": monto, **extra})


def test_falta_el_segundo_gasto():
    cov = covered_values([_exp(500.0)])
    assert [m.value for m in missing_mentions([_m(500), _m(62)], cov)] == [D(62)]


def test_multiconjunto_montos_repetidos():
    cov = covered_values([_exp(10.0)])
    assert [m.value for m in missing_mentions([_m(10), _m(10)], cov)] == [D(10)]
    cov2 = covered_values([_exp(10.0), _exp(10.0)])
    assert missing_mentions([_m(10), _m(10)], cov2) == []


def test_tolerancia_con_centimos():
    assert missing_mentions([_m(62)], covered_values([_exp(62.5)])) == []


def test_partes_de_gasto_compartido():
    shared = _exp(100.0, buses=[{"bus_id": 1, "monto_parte": 50.0}, {"bus_id": 2, "monto_parte": 50.0}])
    assert missing_mentions([_m(100)], covered_values([shared])) == []
    assert missing_mentions([_m(50)], covered_values([shared])) == []


def test_mark_day_no_tapa_un_gasto_perdido():
    md = ("mark_day", {"ok": True, "preview": True, "monto": 530.0, "trabajado": True})
    assert covered_values([md]) == []
    assert [m.value for m in missing_mentions([_m(530)], covered_values([md]))] == [D(530)]


def test_tarifa_del_dia_trabajado_cubre_el_monto_dicho():
    md = ("mark_day", {"ok": True, "preview": True, "trabajado": True, "monto": 350.0})
    solo_dinero = extract_money_mentions("el P2R trabajó hoy a 350 soles")
    assert drop_fare_mentions(solo_dinero, [md]) == []
    # Un gasto con rubro NO lo tapa la tarifa: sigue faltando.
    con_rubro = extract_money_mentions("530 de combustible")
    md580 = ("mark_day", {"ok": True, "preview": True, "trabajado": True, "monto": 530.0})
    assert [m.value for m in drop_fare_mentions(con_rubro, [md580])] == [D(530)]
    # Día NO trabajado: no hay tarifa que cubra nada.
    nt = ("mark_day", {"ok": True, "preview": True, "trabajado": False, "monto": None})
    assert [m.value for m in drop_fare_mentions(solo_dinero, [nt])] == [D(350)]


def test_tarifa_cubre_su_monto():
    ct = ("change_tarifa", {"ok": True, "preview": True, "nueva_tarifa": 130.0})
    assert missing_mentions([_m(130)], covered_values([ct])) == []


def test_previews_con_error_no_cubren_nada():
    assert covered_values([("register_expense", {"error": "Falta el monto"})]) == []
    assert covered_values([("register_expense", {"ok": True, "monto": 5.0})]) == []  # sin preview


def test_consume_mention():
    pending = [_m(62), _m(10)]
    assert consume_mention(pending, "register_expense", {"ok": True, "preview": True, "monto": 10.0}) == 1
    assert consume_mention(pending, "register_expense", {"ok": True, "preview": True, "monto": 999.0}) is None


def test_format_soles():
    assert format_soles(D(62)) == "S/ 62"
    assert format_soles(D("62.5")) == "S/ 62.50"
    assert format_soles(D(1500)) == "S/ 1,500"


# ─────────────────── Falsos positivos por aritmética ───────────────────

def test_total_anunciado_no_falta():
    ms = extract_money_mentions("Gasté 100 soles: 60 de combustible y 40 de peaje")
    assert [m.value for m in ms] == [D(100), D(60), D(40)]
    cov = covered_values([_exp(60.0), _exp(40.0)])
    assert missing_mentions(ms, cov) == []
    # Si el modelo se olvidó del peaje, el 40 SIGUE faltando (el 100 no).
    assert [m.value for m in missing_mentions(ms, covered_values([_exp(60.0)]))] == [D(40)]


def test_precio_por_cantidad_no_falta():
    ms = extract_money_mentions("Compré 2 llantas de 600 soles para el P2R")
    cov = covered_values([_exp(1200.0)])
    assert missing_mentions(ms, cov) == []


def test_montos_fusionados_en_un_registro_no_faltan():
    ms = extract_money_mentions("200 de combustible y 10 de peaje")
    cov = covered_values([_exp(210.0)])
    assert missing_mentions(ms, cov) == []


def test_aritmetica_no_tapa_un_gasto_perdido_de_verdad():
    # 500 + 250: el 500 ya se usó para cubrir su propia mención, así que no
    # puede "explicar" el 250 como precio x2.
    ms = extract_money_mentions("500 de combustible y 250 de peaje")
    cov = covered_values([_exp(500.0)])
    assert [m.value for m in missing_mentions(ms, cov)] == [D(250)]


def test_fusion_antes_que_precio_por_cantidad():
    # "60 de combustible y 30 de peaje" fusionados en UN gasto de S/ 90: el 30
    # no debe "explicarse" como 90 = 30 x 3 dejando el 60 como faltante.
    ms = extract_money_mentions("60 de combustible y 30 de peaje")
    assert missing_mentions(ms, covered_values([_exp(90.0)])) == []


def test_autocorrecciones_peruanas():
    assert should_skip_check("anota 50 de peaje, más bien 60")
    assert should_skip_check("50 de combustible, me confundí, 60")
    assert should_skip_check("mejor pon 60 de peaje")
    assert not should_skip_check("apúntame 500 de combustible y 62 de peaje")
