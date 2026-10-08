"""Descripción del servicio de transporte y semanas ISO.

Plantilla (en mayúsculas, igual a las preliminares que ya recibe el cliente):

    POR LA PRESTACIÓN DEL SERVICIO DE TRANSPORTE DE TRABAJADORES EN LA SEMANA
    40 (DESDE EL 28/09/2026 HASTA EL 03/10/2026), EN LAS UNIDADES
    K1R-417/G5S-685 CORRESPONDIENTE AL SERVICIO PRINCIPAL POR S/3,520.00

Viajes internos: "... CORRESPONDIENTE AL SERVICIO DE VIAJES INTERNOS POR
S/660.00". Con una sola placa: "EN LA UNIDAD K1R-417". El monto es el valor
de venta SIN IGV, con "S/" pegado y separador de miles.

Las semanas son semanas ISO (lunes a domingo, numeradas como en el
calendario ISO 8601); el servicio se presta de lunes a sábado. El texto de
semanas sigue la costumbre del cliente:

    una semana   -> "EN LA SEMANA 30"
    dos semanas  -> "EN LA SEMANA 29 Y 30"
    tres o más   -> "EN LAS SEMANAS 28, 29 Y 30"

Número de semana: si el pedido trae las semanas, el texto usa esas. Si solo
trae fechas, son las semanas ISO de los días que NO son domingo
(`semanas_del_servicio`): un domingo suelto al inicio se cobra con la semana
del lunes siguiente (21/12/2025-27/12/2025 es la SEMANA 52, no "51 Y 52") y
un domingo al final ya es de la misma semana ISO (03/11/2025-09/11/2025 es la
SEMANA 45).

Cuando el rango se pide por semanas, las semanas deben ser seguidas (como
mucho `MAX_SEMANAS`) y pueden cruzar el año: con `anio=2026`, `[53, 1]` es
la semana 53 de 2026 y la semana 1 de 2027 (`anio` es el año de la PRIMERA
semana). Así nunca se cobra una semana que no se pidió.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from .formato import fecha_corta, monto_miles

TipoServicio = Literal["principales", "internos"]

# Lo que sigue a "CORRESPONDIENTE AL" en la descripción (como en las
# preliminares reales: "SERVICIO PRINCIPAL" en todas las de viajes principales).
_NOMBRE_TIPO: dict[str, str] = {
    "principales": "SERVICIO PRINCIPAL",
    "internos": "SERVICIO DE VIAJES INTERNOS",
}
_DOMINGO = 6

# Rango de días que se recorre como máximo (evita bucles enormes por error).
_MAX_DIAS_RANGO = 400
# Semanas seguidas que se aceptan como máximo en un pedido por semanas
# (lo habitual son 1 o 2; un mes son 4 o 5). Para más, se usan fechas.
MAX_SEMANAS = 6


def _validar_rango(desde: date, hasta: date) -> None:
    if hasta < desde:
        raise ValueError("la fecha 'hasta' es anterior a 'desde'")
    if (hasta - desde).days > _MAX_DIAS_RANGO:
        raise ValueError(f"el rango no puede pasar de {_MAX_DIAS_RANGO} días")


def _dias(desde: date, hasta: date) -> Iterable[date]:
    dia = desde
    while dia <= hasta:
        yield dia
        dia += timedelta(days=1)


def _semana(dia: date) -> tuple[int, int]:
    anio, semana, _ = dia.isocalendar()
    return anio, semana


def semanas_iso(desde: date, hasta: date) -> list[tuple[int, int]]:
    """Semanas ISO `(año, semana)` que toca el rango, en orden y sin repetir."""
    _validar_rango(desde, hasta)
    vistas: list[tuple[int, int]] = []
    for dia in _dias(desde, hasta):
        if not vistas or vistas[-1] != _semana(dia):
            vistas.append(_semana(dia))
    return vistas


def semanas_del_servicio(desde: date, hasta: date) -> list[tuple[int, int]]:
    """Semanas `(año, semana)` que se cobran en el rango: las de los días que no son domingo.

    Así un domingo suelto al inicio no agrega la semana anterior:
    21/12/2025 (domingo) - 27/12/2025 es solo la semana 52, y 13/09/2026
    (domingo) - 19/09/2026 solo la 38. Un domingo al final ya es de la misma
    semana ISO (03/11/2025 - 09/11/2025 es la 45). Si el rango es un único
    domingo, es la semana ISO de ese domingo.
    """
    _validar_rango(desde, hasta)
    vistas: list[tuple[int, int]] = []
    for dia in _dias(desde, hasta):
        if dia.weekday() != _DOMINGO and (not vistas or vistas[-1] != _semana(dia)):
            vistas.append(_semana(dia))
    return vistas or [_semana(desde)]


def anio_del_rango(desde: date) -> int:
    """Año ISO de la primera semana que se cobra en un rango que empieza en `desde`.

    Si `desde` es domingo, el rango se cobra desde la semana del lunes siguiente.
    """
    efectivo = desde + timedelta(days=1) if desde.weekday() == _DOMINGO else desde
    return efectivo.isocalendar()[0]


def semanas_sin_tocar(
    desde: date, hasta: date, semanas: Sequence[tuple[int, int]]
) -> list[tuple[int, int]]:
    """Revisa que el rango corresponda a las semanas pedidas `(año, semana)`.

    - Lanza `ValueError` si el rango tiene un día de otra semana. El domingo
      con que EMPIEZA el rango puede cobrarse con la semana que cierra o con
      la del lunes siguiente (21/12/2025 con la semana 52); los demás días,
      con su semana ISO (el domingo final 09/11/2025, con la 45).
    - Devuelve las semanas pedidas que el rango no toca (quien llama decide si
      es un error o un aviso).
    """
    _validar_rango(desde, hasta)
    pedidas = list(dict.fromkeys(semanas))
    tocadas: set[tuple[int, int]] = set()
    for dia in _dias(desde, hasta):
        if dia == desde and dia.weekday() == _DOMINGO:
            posibles = {_semana(dia), _semana(dia + timedelta(days=1))} & set(pedidas)
            if not posibles:
                raise ValueError(
                    f"el domingo {fecha_corta(dia)} no es de las semanas pedidas "
                    f"({texto_semanas([n for _, n in pedidas])})"
                )
            tocadas |= posibles
        else:
            semana = _semana(dia)
            if semana not in pedidas:
                raise ValueError(
                    f"el rango del {fecha_corta(desde)} al {fecha_corta(hasta)} incluye días "
                    f"de la semana {semana[1]}, que no está entre las semanas pedidas "
                    f"({texto_semanas([n for _, n in pedidas])})"
                )
            tocadas.add(semana)
    return [s for s in pedidas if s not in tocadas]


def texto_semanas(numeros: Sequence[int]) -> str:
    """`[30]` -> "SEMANA 30"; `[29, 30]` -> "SEMANA 29 Y 30"; 3+ -> "SEMANAS 28, 29 Y 30"."""
    if not numeros:
        raise ValueError("no hay semanas")
    textos = [str(n) for n in numeros]
    if len(textos) == 1:
        return f"SEMANA {textos[0]}"
    if len(textos) == 2:
        return f"SEMANA {textos[0]} Y {textos[1]}"
    return f"SEMANAS {', '.join(textos[:-1])} Y {textos[-1]}"


def semanas_del_anio(anio: int) -> int:
    """Cuántas semanas ISO tiene el año (52 o 53)."""
    return date(anio, 12, 28).isocalendar()[1]


def _tramos(numeros: Sequence[int]) -> list[list[int]]:
    """`[1, 2, 52, 53]` -> `[[1, 2], [52, 53]]` (tramos de números seguidos)."""
    tramos: list[list[int]] = []
    for n in numeros:
        if tramos and n == tramos[-1][-1] + 1:
            tramos[-1].append(n)
        else:
            tramos.append([n])
    return tramos


def _numeros_validos(semanas: Iterable[int]) -> list[int]:
    numeros = sorted(set(semanas))
    if not numeros:
        raise ValueError("no hay semanas")
    for n in numeros:
        if not 1 <= n <= 53:
            raise ValueError(f"la semana {n} está fuera de rango (1 a 53)")
    return numeros


def _cruza_el_anio(tramos: list[list[int]]) -> bool:
    """Dos tramos, uno que empieza en la semana 1 y otro que llega a la 52 o 53."""
    return len(tramos) == 2 and tramos[0][0] == 1 and tramos[1][-1] >= 52


def primera_semana(semanas: Iterable[int]) -> int:
    """La primera semana del pedido: en `[53, 1]` es la 53 (el pedido cruza el año)."""
    tramos = _tramos(_numeros_validos(semanas))
    return tramos[1][0] if _cruza_el_anio(tramos) else tramos[0][0]


def ordenar_semanas(anio: int, semanas: Iterable[int]) -> list[tuple[int, int]]:
    """Semanas pedidas como `(año, semana)`, seguidas y en orden.

    - El orden en que vienen no importa: `[30, 29]` es lo mismo que `[29, 30]`.
    - `anio` es el año de la primera semana. Si el pedido cruza el año, las
      semanas del principio son del año siguiente: `ordenar_semanas(2026,
      [53, 1])` -> `[(2026, 53), (2027, 1)]`.
    - Deben ser seguidas: `[28, 30]` es un error (faltaría la 29), y también
      `[52, 1]` en un año de 53 semanas (faltaría la 53).
    - Como máximo `MAX_SEMANAS`.
    """
    numeros = _numeros_validos(semanas)
    tramos = _tramos(numeros)
    ultima = semanas_del_anio(anio)
    if len(tramos) == 1:
        if numeros[-1] > ultima:
            raise ValueError(f"el año {anio} no tiene la semana {numeros[-1]}")
        orden = [(anio, n) for n in numeros]
    elif _cruza_el_anio(tramos):
        bajo, alto = tramos
        if alto[-1] > ultima:
            raise ValueError(
                f"el año {anio} no tiene la semana {alto[-1]} (si las semanas cruzan el "
                "año, el año que se indica es el de la primera semana)"
            )
        if alto[-1] < ultima:
            raise ValueError(
                f"las semanas deben ser seguidas: entre la {alto[-1]} y la 1 está la "
                f"semana {ultima} de {anio}"
            )
        orden = [(anio, n) for n in alto] + [(anio + 1, n) for n in bajo]
    else:
        faltan = [n for n in range(numeros[0], numeros[-1] + 1) if n not in numeros]
        detalle = (
            f"falta la semana {faltan[0]}" if len(faltan) == 1
            else f"faltan las semanas {', '.join(map(str, faltan[:-1]))} y {faltan[-1]}"
            if len(faltan) <= 4
            else f"faltan {len(faltan)} semanas entre la {numeros[0]} y la {numeros[-1]}"
        )
        raise ValueError(
            f"las semanas deben ser seguidas (por ejemplo 29 y 30): {detalle}. Para "
            "semanas sueltas, haz una preliminar por cada tramo"
        )
    if len(orden) > MAX_SEMANAS:
        raise ValueError(
            f"como máximo {MAX_SEMANAS} semanas por preliminar; para un periodo más "
            "largo indica las fechas (desde y hasta)"
        )
    return orden


def anio_por_defecto(semanas: Iterable[int], hoy: date) -> int:
    """Año de la primera semana cuando no se indica: su aparición más reciente.

    Es el año cuya semana ya empezó (lunes <= hoy) más cercano a hoy. En enero
    de 2027, `[53, 1]` y `[52]` son de 2026; en octubre de 2026, `[29, 30]`
    es de 2026.
    """
    primera = primera_semana(semanas)
    anio_iso = hoy.isocalendar()[0]
    for anio in (anio_iso, anio_iso - 1):
        if primera <= semanas_del_anio(anio) and date.fromisocalendar(anio, primera, 1) <= hoy:
            return anio
    return anio_iso


def rango_de_semanas(anio: int, semanas: Iterable[int]) -> tuple[date, date]:
    """Del lunes de la primera semana ISO al sábado de la última.

    `rango_de_semanas(2026, [29, 30])` -> (2026-07-13, 2026-07-25).
    `rango_de_semanas(2026, [53, 1])` -> (2026-12-28, 2027-01-09).
    Las reglas de las semanas están en `ordenar_semanas`.
    """
    orden = ordenar_semanas(anio, semanas)
    desde = date.fromisocalendar(orden[0][0], orden[0][1], 1)
    hasta = date.fromisocalendar(orden[-1][0], orden[-1][1], 6)
    return desde, hasta


def lunes_a_domingo(orden: Sequence[tuple[int, int]]) -> tuple[date, date]:
    """Del lunes de la primera semana `(año, semana)` al domingo de la última."""
    if not orden:
        raise ValueError("no hay semanas")
    return (
        date.fromisocalendar(orden[0][0], orden[0][1], 1),
        date.fromisocalendar(orden[-1][0], orden[-1][1], 7),
    )


def unidades_texto(placas: Sequence[str]) -> str:
    """Placas unidas con "/" (como en el original: "K1R-417/P2R-732/G5S-685")."""
    limpias = [p.strip().upper() for p in placas if p and p.strip()]
    if not limpias:
        raise ValueError("no hay unidades (placas)")
    return "/".join(limpias)


def descripcion_servicio(
    desde: date,
    hasta: date,
    placas: Sequence[str],
    tipo: TipoServicio,
    monto: Decimal,
    semanas: Sequence[int] | None = None,
) -> str:
    """Arma la descripción estándar del servicio de transporte de trabajadores.

    - `placas`: en el orden en que se imprimen (el de la flota).
    - `monto`: el valor de venta del servicio SIN IGV (el que se imprime al
      final: "POR S/16,380.00").
    - `semanas`: los números de semana del pedido, en orden ([53, 1] si cruza
      el año). Si se omiten, se deducen de las fechas con
      `semanas_del_servicio` (sin contar los domingos).
    """
    if tipo not in _NOMBRE_TIPO:
        raise ValueError("tipo debe ser 'principales' o 'internos'")
    _validar_rango(desde, hasta)
    if semanas:
        numeros = list(dict.fromkeys(int(n) for n in semanas))
        for n in numeros:
            if not 1 <= n <= 53:
                raise ValueError(f"la semana {n} está fuera de rango (1 a 53)")
    else:
        numeros = [s for _, s in semanas_del_servicio(desde, hasta)]
    texto = texto_semanas(numeros)
    articulo = "LAS" if texto.startswith("SEMANAS") else "LA"
    unidades = unidades_texto(placas)
    plural = "LAS UNIDADES" if len(unidades.split("/")) > 1 else "LA UNIDAD"
    return (
        f"POR LA PRESTACIÓN DEL SERVICIO DE TRANSPORTE DE TRABAJADORES EN {articulo} "
        f"{texto} (DESDE EL {fecha_corta(desde)} HASTA EL "
        f"{fecha_corta(hasta)}), EN {plural} {unidades} CORRESPONDIENTE AL "
        f"{_NOMBRE_TIPO[tipo]} POR S/{monto_miles(monto)}"
    )
