"""Reglas de la integración de preliminares que no necesitan base de datos.

(services/preliminares_bovapp.py)

- `resolver_rango`: por fechas (tal cual), por semanas (ventana de lunes a
  domingo que luego se ajusta a los días trabajados) y por semanas con fechas
  fijadas a mano (el domingo que el cliente cobra con la semana siguiente).
- `ResultadoCalendario.usar_monto`: monto escrito a mano, con el del
  calendario conservado y un aviso con la diferencia.
- `dias_credito_de`: sin plazo (NULL) = el mismo día del mes siguiente.
- Argumentos de la herramienta de Sia: `monto` y `formato`.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from bovapp.services import preliminares_bovapp as svc


@pytest.fixture(autouse=True)
def hoy_congelado(monkeypatch):  # noqa: ANN001
    monkeypatch.setattr(svc, "today_lima", lambda: date(2026, 10, 7))


def test_rango_por_fechas_se_respeta_tal_cual():
    rango = svc.resolver_rango(date(2025, 12, 21), date(2025, 12, 27), None, None)
    assert (rango.desde, rango.hasta) == (date(2025, 12, 21), date(2025, 12, 27))
    assert not rango.por_semanas and rango.numeros_semana is None
    assert rango.desde_fijo and rango.hasta_fijo
    with pytest.raises(svc.ErrorPreliminar, match="Indica el rango"):
        svc.resolver_rango(date(2025, 12, 21), None, None, None)


def test_rango_por_semanas_es_la_ventana_de_lunes_a_domingo():
    rango = svc.resolver_rango(None, None, [30, 29], 2026)
    assert (rango.desde, rango.hasta) == (date(2026, 7, 13), date(2026, 7, 26))
    assert rango.semanas == ((2026, 29), (2026, 30))
    assert rango.numeros_semana == [29, 30]
    assert not rango.desde_fijo and not rango.hasta_fijo
    # Sin año: la aparición más reciente de la semana (hoy es 07/10/2026).
    assert svc.resolver_rango(None, None, [38], None).desde == date(2026, 9, 14)
    # Cruzando el año, en el orden del calendario.
    cruce = svc.resolver_rango(None, None, [1, 53], 2026)
    assert cruce.numeros_semana == [53, 1]
    assert (cruce.desde, cruce.hasta) == (date(2026, 12, 28), date(2027, 1, 10))


def test_rango_por_semanas_con_fechas_fijadas():
    # El domingo 21/12/2025 que el cliente cobra con la semana 52 (sin año: el de la fecha).
    rango = svc.resolver_rango(date(2025, 12, 21), None, [52], None)
    assert rango.semanas == ((2025, 52),)
    assert (rango.desde, rango.hasta) == (date(2025, 12, 21), date(2025, 12, 28))
    assert rango.desde_fijo and not rango.hasta_fijo
    # Solo el fin: el año sale de esa fecha.
    fin = svc.resolver_rango(None, date(2027, 1, 9), [53, 1], None)
    assert fin.semanas == ((2026, 53), (2027, 1))
    assert (fin.desde, fin.hasta) == (date(2026, 12, 28), date(2027, 1, 9))
    with pytest.raises(svc.ErrorPreliminar, match="posterior a las semanas pedidas"):
        svc.resolver_rango(date(2025, 12, 29), None, [51], 2025)
    with pytest.raises(svc.ErrorPreliminar, match="anterior a las semanas pedidas"):
        svc.resolver_rango(None, date(2025, 12, 13), [52], 2025)
    with pytest.raises(svc.ErrorPreliminar, match="falta la semana 29"):
        svc.resolver_rango(None, None, [28, 30], 2026)


@pytest.mark.parametrize(
    ("desde", "hasta", "mensaje"),
    [
        (date(2025, 12, 22), None, "La fecha 'desde' (22/12/2025) es de la semana 52 de 2025, "
         "pero se pidió la semana 52 de 2026 (del 21/12/2026 al 27/12/2026): revisa el año."),
        (date(2025, 12, 21), None, "La fecha 'desde' (21/12/2025) es el domingo anterior a la "
         "semana 52 de 2025, pero se pidió la semana 52 de 2026"),
        (None, date(2025, 12, 27), "La fecha 'hasta' (27/12/2025) es de la semana 52 de 2025"),
    ],
)
def test_anio_que_no_es_el_de_las_fechas_da_un_error_claro(desde, hasta, mensaje):
    """Antes la ventana abarcaba un año entero y el error decía que la semana 52 no
    estaba entre las semanas pedidas (SEMANA 52), sin decir el año."""
    with pytest.raises(svc.ErrorPreliminar) as exc:
        svc.resolver_rango(desde, hasta, [52], 2026)
    assert exc.value.mensaje.startswith(mensaje)
    assert "revisa el año" in exc.value.mensaje and exc.value.instruccion
    # Sin año, se toma el de la fecha; y cruzando el año, cada semana con el suyo.
    assert svc.resolver_rango(date(2025, 12, 21), None, [52], None).semanas == ((2025, 52),)
    cruce = svc.resolver_rango(date(2026, 12, 27), None, [53, 1], 2026)
    assert cruce.semanas == ((2026, 53), (2027, 1))
    with pytest.raises(svc.ErrorPreliminar, match="las semanas 53 de 2026 y 1 de 2027"):
        svc.resolver_rango(None, date(2028, 1, 9), [53, 1], 2026)


def _resultado(monto: str = "16380.00") -> svc.ResultadoCalendario:
    return svc.ResultadoCalendario(
        "principales", date(2026, 7, 13), date(2026, 7, 25), Decimal(monto), ["ABC-123"],
        semanas=[29, 30],
    )


def test_monto_a_mano_conserva_el_del_calendario():
    r = _resultado()
    assert r.monto_calendario == Decimal("16380.00") and not r.monto_manual
    r.usar_monto(Decimal("8640"))
    assert r.monto == Decimal("8640.00") and r.monto_calendario == Decimal("16380.00")
    assert r.monto_manual
    assert r.avisos == [
        "Se usó el monto indicado, S/ 8,640.00, en lugar del que da el calendario, "
        "S/ 16,380.00 (S/ 7,740.00 menos)."
    ]
    datos = r.como_dict()
    assert (datos["monto"], datos["monto_calendario"]) == ("8640.00", "16380.00")
    assert datos["semanas"] == [29, 30]
    item = svc.item_de_calendario(r)
    assert item.valor_unitario == Decimal("8640.00")
    assert item.descripcion.endswith("EN LA UNIDAD ABC-123 CORRESPONDIENTE AL SERVICIO "
                                     "PRINCIPAL POR S/8,640.00")
    assert "EN LA SEMANA 29 Y 30 (DESDE EL 13/07/2026 HASTA EL 25/07/2026)" in item.descripcion

    igual = _resultado()
    igual.usar_monto(Decimal("16380"))
    assert igual.avisos == []
    mas = _resultado()
    mas.usar_monto(Decimal("18000"))
    assert mas.avisos[0].endswith("(S/ 1,620.00 más).")


def test_sin_movimientos_no_hay_item_aunque_haya_monto_a_mano():
    r = _resultado("0")
    r.usar_monto(Decimal("1000"))
    with pytest.raises(svc.ErrorPreliminar, match="No hay días trabajados con tarifa"):
        svc.item_de_calendario(r)


def test_plazo_del_cliente():
    assert svc.dias_credito_de(None, "principales") is None
    sin_plazo = SimpleNamespace(dias_credito=None, dias_credito_internos=None)
    assert svc.dias_credito_de(sin_plazo, "principales") is None
    diez = SimpleNamespace(dias_credito=10, dias_credito_internos=14)
    assert svc.dias_credito_de(diez, "principales") == 10
    assert svc.dias_credito_de(diez, "internos") == 14


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [(8640, "8640"), ("8640.50", "8640.50"), ("S/ 8,640.00", "8640.00"), (8640.5, "8640.5"),
     ("s/3,520", "3520"), (None, None), ("", None)],
)
def test_argumento_monto_de_sia(valor, esperado):
    resultado = svc._monto_arg({"monto": valor}, "monto")
    assert resultado == (Decimal(esperado) if esperado else None)


@pytest.mark.parametrize(
    ("valor", "mensaje"),
    [(0, "mayor que 0"), ("-3", "mayor que 0"), (1.005, "2 decimales"),
     ("diez", "monto en soles"), (True, "monto en soles"), ("NaN", "mayor que 0")],
)
def test_argumento_monto_de_sia_invalido(valor, mensaje):
    with pytest.raises(svc.ErrorPreliminar, match=mensaje):
        svc._monto_arg({"monto": valor}, "monto")


@pytest.mark.parametrize("valor", ["8.640", "8.640,00", "2.730", "8,64", "1.005", "1,23,456"])
def test_argumento_monto_con_punto_de_miles_o_coma_decimal_no_se_adivina(valor):
    """Antes '8.640' se leía como S/ 8.64 y '8,64' como S/ 864.00, sin ningún error."""
    with pytest.raises(svc.ErrorPreliminar, match="no es claro") as exc:
        svc._monto_arg({"monto": valor}, "monto")
    assert "8640.00" in exc.value.mensaje and exc.value.instruccion


def test_argumento_formato_de_sia():
    opciones = ("preliminar_sunat", "factura_sunat")
    assert svc._opcion_arg({"formato": "Factura_SUNAT"}, "formato", opciones) == "factura_sunat"
    assert svc._opcion_arg({}, "formato", opciones) is None
    with pytest.raises(svc.ErrorPreliminar, match="'formato' debe ser"):
        svc._opcion_arg({"formato": "carta"}, "formato", opciones)
