"""Cálculo de las preliminares (services/preliminares/calculo.py y modelo.py).

Los dos ejemplos reales del negocio se reproducen con datos ficticios
equivalentes (mismos plazos; montos, emisor y cliente inventados):

- Viajes principales: 16,380.00 -> IGV 2,948.40, total 19,328.40, detracción
  1,932.84, neto 17,395.56, una cuota que vence el mismo día del mes
  siguiente (12/09 -> 12/10).
- Viajes internos: 660.00 -> IGV 118.80, total 778.80, detracción 77.88, neto
  700.92, una cuota a 14 días.

También: la regla SPOT (detracción solo si el total SUPERA S/ 700, o forzada),
contado, varios ítems con redondeo HALF_UP, el vencimiento por defecto (mismo
día del mes siguiente con tope en el último día del mes), `dias_credito` y
`fecha_vencimiento` fijada a mano, cuotas escritas a mano (siempre DESPUÉS de
la fecha de emisión), el campo `formato`, el tope del importe total, la
cuenta de detracciones de 11 dígitos, la validación estricta de la entrada y
sus mensajes en español.
"""
from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from bovapp.services.preliminares import (
    MAX_IMPORTE,
    ErrorCalculo,
    PreliminarEntrada,
    calcular,
    errores_legibles,
    mismo_dia_mes_siguiente,
    normalizar_cuenta_detracciones,
    vencimiento_por_defecto,
)

EMISOR = {
    "razon_social": "TRANSPORTES EJEMPLO E.I.R.L.",
    "ruc": "20999999991",
    "direccion": "AV. LOS PINOS 123",
    "departamento": "LA LIBERTAD",
    "provincia": "TRUJILLO",
    "distrito": "TRUJILLO",
}
CLIENTE = {
    "ruc": "20888888882",
    "razon_social": "AGRICOLA DE PRUEBA S.A.C.",
    "direccion": "CAR. PANAMERICANA NORTE KM. 500 LA LIBERTAD TRUJILLO LAREDO",
}
CUENTA = "00000000000"


def entrada(**cambios) -> PreliminarEntrada:
    datos = {
        "numero_preliminar": 1,
        "emisor": EMISOR,
        "cliente": CLIENTE,
        "fecha_emision": "2026-09-12",
        "items": [{"descripcion": "SERVICIO DE TRANSPORTE", "valor_unitario": "16380.00"}],
        "detraccion": {"cuenta_banco_nacion": CUENTA},
    }
    datos.update(cambios)
    return PreliminarEntrada.model_validate(datos)


def D(texto: str) -> Decimal:  # noqa: N802
    return Decimal(texto)


# ───────────────────────────── ejemplos reales ─────────────────────────────


def test_ejemplo_viajes_principales():
    c = calcular(entrada())
    assert c.sub_total_ventas == c.valor_venta == D("16380.00")
    assert c.igv == D("2948.40")
    assert c.importe_total == D("19328.40")
    assert c.total_en_letras == "DIECINUEVE MIL TRESCIENTOS VEINTIOCHO Y 40/100 SOLES"
    assert c.detraccion is not None
    assert c.detraccion.porcentaje == D("10")
    assert c.detraccion.monto == D("1932.84")
    assert c.detraccion.codigo_bien_servicio == "026"
    assert c.detraccion.bien_servicio == "Servicio de transporte de personas"
    assert c.detraccion.codigo_medio_pago == "003"
    assert c.detraccion.medio_pago == "Transferencia de fondos"
    assert c.detraccion.cuenta_banco_nacion == CUENTA
    assert c.monto_neto_pendiente == D("17395.56")
    assert [(q.numero, q.fecha_vencimiento, q.monto) for q in c.cuotas] == [
        (1, date(2026, 10, 12), D("17395.56"))
    ]
    assert c.numero_texto == "P-0001"
    assert c.avisos == []
    # Los demás conceptos del recuadro de totales van en 0.00, como el original.
    for campo in ("anticipos", "descuentos", "isc", "icbper", "otros_cargos",
                  "otros_tributos", "monto_redondeo", "valor_venta_gratuitas"):
        assert getattr(c, campo) == D("0.00")


def test_ejemplo_viajes_internos():
    c = calcular(entrada(
        fecha_emision="2026-08-24",
        items=[{"descripcion": "VIAJES INTERNOS", "valor_unitario": 660}],
        dias_credito=14,
    ))
    assert c.valor_venta == D("660.00")
    assert c.igv == D("118.80")
    assert c.importe_total == D("778.80")
    assert c.total_en_letras == "SETECIENTOS SETENTA Y OCHO Y 80/100 SOLES"
    assert c.detraccion is not None and c.detraccion.monto == D("77.88")
    assert c.monto_neto_pendiente == D("700.92")
    assert [(q.fecha_vencimiento, q.monto) for q in c.cuotas] == [(date(2026, 9, 7), D("700.92"))]


# ───────────────────────────── detracción ─────────────────────────────


def test_total_de_700_exacto_no_lleva_detraccion():
    # 593.22 + 18 % (106.78) = 700.00: la regla SPOT exige SUPERAR S/ 700.
    c = calcular(entrada(items=[{"descripcion": "X", "valor_unitario": "593.22"}]))
    assert c.importe_total == D("700.00")
    assert c.detraccion is None
    assert c.monto_neto_pendiente == D("700.00")
    assert c.cuotas[0].monto == D("700.00")


def test_total_apenas_mayor_a_700_lleva_detraccion():
    c = calcular(entrada(items=[{"descripcion": "X", "valor_unitario": "593.23"}]))
    assert c.importe_total == D("700.01")
    assert c.detraccion is not None
    assert c.detraccion.monto == D("70.00")
    assert c.monto_neto_pendiente == D("630.01")


def test_detraccion_forzada_si_y_no():
    chica = calcular(entrada(
        items=[{"descripcion": "X", "valor_unitario": "100"}],
        detraccion={"aplica": "si", "cuenta_banco_nacion": CUENTA},
    ))
    assert chica.importe_total == D("118.00")
    assert chica.detraccion is not None and chica.detraccion.monto == D("11.80")

    grande = calcular(entrada(detraccion={"aplica": "no"}))
    assert grande.detraccion is None
    assert grande.monto_neto_pendiente == grande.importe_total == D("19328.40")


def test_porcentaje_y_umbral_configurables():
    c = calcular(entrada(
        items=[{"descripcion": "X", "valor_unitario": "515"}],
        detraccion={"porcentaje": "12", "monto_minimo": "400", "cuenta_banco_nacion": CUENTA},
    ))
    assert c.importe_total == D("607.70")
    assert c.detraccion is not None and c.detraccion.monto == D("72.92")


@pytest.mark.parametrize("porcentaje", ["12.345", "10.001", "4.125"])
def test_porcentaje_de_detraccion_con_mas_de_dos_decimales_no_se_acepta(porcentaje):
    """La preliminar imprime el porcentaje con 2 decimales: con 12.345 % saldría
    "12.35" y un monto calculado con 12.345 % (2386.09 en vez de 2387.06)."""
    with pytest.raises(ValidationError) as exc:
        entrada(detraccion={"porcentaje": porcentaje, "cuenta_banco_nacion": CUENTA})
    assert errores_legibles(exc.value) == [
        "detraccion.porcentaje: admite como máximo 2 decimales"
    ]
    # Con dos decimales (o ceros de más) sí, y el monto sale del porcentaje impreso.
    c = calcular(entrada(detraccion={"porcentaje": "12.35", "cuenta_banco_nacion": CUENTA}))
    assert c.detraccion is not None and c.detraccion.monto == D("2387.06")
    assert calcular(entrada(detraccion={"porcentaje": "10.000"})).detraccion.monto == D("1932.84")


def test_falta_cuenta_de_detracciones_es_un_aviso():
    c = calcular(entrada(detraccion={}))
    assert c.detraccion is not None and c.detraccion.cuenta_banco_nacion is None
    assert any("cuenta de detracciones" in a for a in c.avisos)


# ───────────────────────────── forma de pago y cuotas ─────────────────────────────


def test_contado_no_tiene_cuotas():
    c = calcular(entrada(forma_pago="contado"))
    assert c.forma_pago == "contado"
    assert c.cuotas == []
    assert c.monto_neto_pendiente == D("17395.56")


def test_credito_con_cero_dias_es_error():
    """Al crédito, la cuota vence DESPUÉS de la emisión (si no, SUNAT la rechaza)."""
    with pytest.raises(ErrorCalculo, match="al menos 1 día"):
        calcular(entrada(dias_credito=0))
    # Al contado los días de crédito no se usan.
    assert calcular(entrada(forma_pago="contado", dias_credito=0)).cuotas == []
    assert calcular(entrada(dias_credito=1)).cuotas[0].fecha_vencimiento == date(2026, 9, 13)


def test_cuotas_escritas_a_mano_se_ordenan_por_fecha():
    c = calcular(entrada(cuotas=[
        {"fecha_vencimiento": "2026-11-12", "monto": "7395.56"},
        {"fecha_vencimiento": "2026-10-12", "monto": "10000"},
    ]))
    assert [(q.numero, q.fecha_vencimiento, q.monto) for q in c.cuotas] == [
        (1, date(2026, 10, 12), D("10000.00")),
        (2, date(2026, 11, 12), D("7395.56")),
    ]


def test_cuotas_que_no_suman_el_neto_son_error():
    with pytest.raises(ErrorCalculo, match="suman"):
        calcular(entrada(cuotas=[{"fecha_vencimiento": "2026-10-12", "monto": "17395.55"}]))


@pytest.mark.parametrize(
    "montos",
    [["350.465", "350.455"], ["233.645", "233.645", "233.63"], ["100.131429"] * 7],
)
def test_cuotas_con_mas_de_dos_decimales_no_se_aceptan(montos):
    """Antes 350.465 + 350.455 (= 700.92, el neto) se imprimían 350.47 + 350.46, que
    suman 700.93: lo impreso no cuadraba con el neto."""
    cuotas = [{"fecha_vencimiento": f"2026-{10 + i}-12", "monto": m}
              for i, m in enumerate(montos)]
    with pytest.raises(ValidationError) as exc:
        entrada(items=[{"descripcion": "SERVICIO", "valor_unitario": "660"}], cuotas=cuotas)
    assert "cuotas[1].monto: admite como máximo 2 decimales" in errores_legibles(exc.value)


def test_cuotas_con_dos_decimales_suman_el_neto_al_centimo():
    c = calcular(entrada(items=[{"descripcion": "SERVICIO", "valor_unitario": "660"}],
                         cuotas=[{"fecha_vencimiento": "2026-10-12", "monto": "350.46"},
                                 {"fecha_vencimiento": "2026-11-12", "monto": 350.46}]))
    assert c.monto_neto_pendiente == D("700.92")
    assert [q.monto for q in c.cuotas] == [D("350.46"), D("350.46")]
    assert sum(q.monto for q in c.cuotas) == c.monto_neto_pendiente


@pytest.mark.parametrize("vence", ["2026-09-11", "2026-09-12"])
def test_cuota_que_no_vence_despues_de_la_emision_es_error(vence):
    with pytest.raises(ErrorCalculo, match="después de la fecha de emisión"):
        calcular(entrada(cuotas=[{"fecha_vencimiento": vence, "monto": "17395.56"}]))


def test_cuotas_con_contado_no_es_valido():
    with pytest.raises(ValidationError):
        entrada(forma_pago="contado",
                cuotas=[{"fecha_vencimiento": "2026-10-12", "monto": "17395.56"}])


# ───────────────────────────── ítems y redondeo ─────────────────────────────


def test_varios_items_con_redondeo_half_up():
    c = calcular(entrada(items=[
        {"cantidad": 2, "unidad": "VIAJE", "descripcion": "A", "valor_unitario": "10.125"},
        # 3 x 0.335 = 1.005 -> 1.01 con HALF_UP (con redondeo bancario sería 1.00).
        {"cantidad": 3, "descripcion": "B", "valor_unitario": "0.335"},
    ]))
    assert [i.valor_venta for i in c.items] == [D("20.25"), D("1.01")]
    assert [i.numero for i in c.items] == [1, 2]
    assert c.items[0].unidad == "VIAJE" and c.items[1].unidad == "UNIDAD"
    assert c.valor_venta == D("21.26")
    assert c.igv == D("3.83")  # 3.8268
    assert c.importe_total == D("25.09")
    assert c.total_en_letras == "VEINTICINCO Y 09/100 SOLES"


def test_igv_configurable():
    c = calcular(entrada(igv_porcentaje="10", detraccion={"aplica": "no"}))
    assert c.igv == D("1638.00")
    assert c.importe_total == D("18018.00")


def test_importe_total_con_tope():
    """Un monto con ceros de más es un error claro, no una excepción sin control."""
    with pytest.raises(ErrorCalculo, match="máximo"):
        calcular(entrada(items=[{"descripcion": "X", "valor_unitario": "900000000000"}]))
    # Justo en el tope sí se calcula (y el monto en letras funciona).
    valor = (MAX_IMPORTE / Decimal("1.18")).quantize(Decimal("0.01"))
    c = calcular(entrada(items=[{"descripcion": "X", "valor_unitario": str(valor)}]))
    assert c.importe_total <= MAX_IMPORTE
    assert c.total_en_letras.startswith("NUEVE MIL NOVECIENTOS")


def test_montos_como_numero_o_texto_dan_lo_mismo():
    a = calcular(entrada(items=[{"descripcion": "X", "valor_unitario": 16380}]))
    b = calcular(entrada(items=[{"descripcion": "X", "valor_unitario": "16380.00"}]))
    assert a.importe_total == b.importe_total == D("19328.40")


# ───────────────────────────── número y validación ─────────────────────────────


@pytest.mark.parametrize(("numero", "texto"), [(7, "P-0007"), (1234, "P-1234"), (None, "P-S/N")])
def test_numero_preliminar(numero, texto):
    assert calcular(entrada(numero_preliminar=numero)).numero_texto == texto


@pytest.mark.parametrize(
    "cambio",
    [
        {"emisor": {**EMISOR, "ruc": "2099999999"}},  # 10 dígitos
        {"cliente": {**CLIENTE, "ruc": "2088888888A"}},
        {"items": []},
        {"items": [{"descripcion": "X", "valor_unitario": 0}]},
        {"items": [{"descripcion": "X", "valor_unitario": "1.1234567"}]},  # 7 decimales
        {"items": [{"descripcion": "", "valor_unitario": 1}]},
        {"moneda": "USD"},
        {"dias_credito": 400},
        {"numero_preliminar": 10000},
        {"forma_pago": "letra"},
        {"detraccion": {"aplica": "talvez"}},
        # Campo mal escrito: se rechaza en vez de ignorarse en silencio.
        {"dias_de_credito": 15},
        {"items": [{"descripcion": "X", "valor_unitario": 1, "igv": 0.18}]},
        # La cuenta de detracciones tiene 11 dígitos (no el CCI de 20).
        {"detraccion": {"cuenta_banco_nacion": "002-123-000000000001-99"}},
        {"detraccion": {"cuenta_banco_nacion": "0000000000A"}},
    ],
)
def test_entrada_invalida(cambio):
    with pytest.raises(ValidationError):
        entrada(**cambio)


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("00000000000", "00000000000"),
        ("00-123-456789", "00-123-456789"),
        (" 00 123 456789 ", "00123456789"),
        ("", None),
        (None, None),
    ],
)
def test_cuenta_de_detracciones_valida(texto, esperado):
    assert normalizar_cuenta_detracciones(texto) == esperado


@pytest.mark.parametrize("texto", ["1234567890", "123456789012", "00--123-456789", "-00123456789"])
def test_cuenta_de_detracciones_invalida(texto):
    with pytest.raises(ValueError, match="11 dígitos"):
        normalizar_cuenta_detracciones(texto)


def test_errores_de_validacion_en_espanol():
    with pytest.raises(ValidationError) as exc:
        entrada(
            emisor={**EMISOR, "ruc": "123"},
            items=[{"descripcion": "X" * 2001, "valor_unitario": 0}],
            dias_de_credito=15,
        )
    lineas = errores_legibles(exc.value)
    assert "emisor.ruc: debe tener 11 dígitos" in lineas
    assert "items[1].descripcion: es demasiado largo (máximo 2000 caracteres)" in lineas
    assert "items[1].valor_unitario: debe ser mayor que 0" in lineas
    assert "dias_de_credito: campo no reconocido (revisa cómo está escrito)" in lineas
    assert not any("should" in linea or "pydantic.dev" in linea for linea in lineas)


def test_textos_del_emisor():
    e = entrada(emisor={**EMISOR, "urbanizacion": "SECTOR CENTRAL"}).emisor
    assert e.linea_direccion() == "AV. LOS PINOS 123 SECTOR CENTRAL"
    assert e.ubicacion(" - ") == "LA LIBERTAD - TRUJILLO - TRUJILLO"
    assert e.texto_establecimiento() == (
        "AV. LOS PINOS 123-SECTOR CENTRAL LA LIBERTAD-TRUJILLO-TRUJILLO"
    )
    otro = entrada(emisor={**EMISOR, "establecimiento": "JR. OTRO 1"}).emisor
    assert otro.texto_establecimiento() == "JR. OTRO 1"


# ───────────────────────────── vencimiento ─────────────────────────────


@pytest.mark.parametrize(
    ("emision", "vence"),
    [
        (date(2026, 10, 5), date(2026, 11, 5)),  # 31 días
        (date(2026, 9, 12), date(2026, 10, 12)),  # 30 días
        (date(2026, 8, 31), date(2026, 9, 30)),  # el 31/09 no existe
        (date(2025, 8, 31), date(2025, 9, 30)),
        (date(2026, 1, 31), date(2026, 2, 28)),
        (date(2025, 1, 30), date(2025, 2, 28)),
        (date(2028, 1, 31), date(2028, 2, 29)),  # bisiesto
        (date(2028, 1, 29), date(2028, 2, 29)),
        (date(2026, 12, 15), date(2027, 1, 15)),  # cambia de año
        (date(2026, 12, 31), date(2027, 1, 31)),
        (date(2026, 2, 28), date(2026, 3, 28)),
    ],
)
def test_vencimiento_por_defecto_mismo_dia_del_mes_siguiente(emision, vence):
    assert mismo_dia_mes_siguiente(emision) == vence
    assert vencimiento_por_defecto(emision, None) == vence
    c = calcular(entrada(fecha_emision=emision.isoformat()))
    assert [(q.numero, q.fecha_vencimiento, q.monto) for q in c.cuotas] == [
        (1, vence, D("17395.56"))
    ]


@pytest.mark.parametrize(
    ("dias", "vence"),
    [(10, date(2026, 9, 22)), (7, date(2026, 9, 19)), (30, date(2026, 10, 12)),
     (1, date(2026, 9, 13))],
)
def test_dias_credito_suma_n_dias(dias, vence):
    assert vencimiento_por_defecto(date(2026, 9, 12), dias) == vence
    assert calcular(entrada(dias_credito=dias)).cuotas[0].fecha_vencimiento == vence


def test_dias_credito_sin_valor_es_el_mes_siguiente():
    e = entrada()
    assert e.dias_credito is None and e.fecha_vencimiento is None
    explicito = entrada(fecha_emision="2026-08-31", dias_credito=None)
    assert calcular(explicito).cuotas[0].fecha_vencimiento == date(2026, 9, 30)


def test_fecha_de_vencimiento_a_mano():
    c = calcular(entrada(fecha_emision="2026-09-28", fecha_vencimiento="2026-10-09"))
    assert [(q.numero, q.fecha_vencimiento, q.monto) for q in c.cuotas] == [
        (1, date(2026, 10, 9), D("17395.56"))
    ]


@pytest.mark.parametrize("vence", ["2026-09-11", "2026-09-12"])
def test_fecha_de_vencimiento_debe_ser_posterior_a_la_emision(vence):
    with pytest.raises(ErrorCalculo, match="debe ser posterior a la fecha de emisión"):
        calcular(entrada(fecha_vencimiento=vence))


@pytest.mark.parametrize(
    ("cambio", "mensaje"),
    [
        ({"dias_credito": 10}, "no los dos"),
        ({"cuotas": [{"fecha_vencimiento": "2026-10-12", "monto": "17395.56"}]},
         "con cuotas cada una lleva su fecha"),
        ({"forma_pago": "contado"}, "solo se usa con forma_pago='credito'"),
    ],
)
def test_fecha_de_vencimiento_no_se_combina(cambio, mensaje):
    with pytest.raises(ValidationError) as exc:
        entrada(fecha_vencimiento="2026-10-09", **cambio)
    assert any(mensaje in linea for linea in errores_legibles(exc.value))


# ───────────────────────────── formato ─────────────────────────────


def test_formato_por_defecto_y_valores_validos():
    assert entrada().formato == "preliminar_sunat"
    assert entrada(formato="factura_sunat").formato == "factura_sunat"
    # El formato no cambia ninguna cuenta.
    a = calcular(entrada())
    b = calcular(entrada(formato="factura_sunat"))
    assert a == b
    with pytest.raises(ValidationError) as exc:
        entrada(formato="representacion")
    assert any(linea.startswith("formato: debe ser uno de estos valores")
               for linea in errores_legibles(exc.value))
    # Se guarda en el JSON de la entrada (el historial lo usa para re-dibujar).
    assert entrada(formato="factura_sunat").model_dump(mode="json")["formato"] == "factura_sunat"


def test_ejemplo_de_entrada_del_paquete():
    ruta = (Path(__file__).resolve().parents[2] / "src" / "bovapp" / "services"
            / "preliminares" / "ejemplo_entrada.json")
    datos = PreliminarEntrada.model_validate(json.loads(ruta.read_text(encoding="utf-8")))
    assert datos.formato == "preliminar_sunat"
    assert "CORRESPONDIENTE AL SERVICIO PRINCIPAL POR S/16,380.00" in datos.items[0].descripcion
    c = calcular(datos)
    assert c.importe_total == D("19328.40")
    assert c.cuotas[0].fecha_vencimiento == date(2026, 10, 12)
