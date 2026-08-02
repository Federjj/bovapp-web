from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class PayrollAdvance(BaseModel):
    """Un adelanto de sueldo (gasto categoría `adelanto_sueldo`) que se
    resta de la liquidación de la semana."""

    id: int
    fecha: date
    descripcion: str
    monto: Decimal


class PayrollWeek(BaseModel):
    """Liquidación semanal del chofer de un bus (lunes–sábado).

    a_pagar = dias_trabajados·sueldo_diario
            + viajes_internos·monto_por_viaje
            − total_adelantos
    """

    bus_id: int
    bus_alias: str
    # Semana lun–sáb que contiene el día consultado (puede cruzar meses).
    semana_inicio: date  # lunes
    semana_fin: date  # sábado

    # Tarifas efectivamente usadas (las del bus o el default si no se fijó).
    sueldo_diario: Decimal
    monto_por_viaje: Decimal
    usa_default: bool  # True si el bus no tenía tarifas fijadas

    dias_trabajados: int
    viajes_internos: int  # = cantidad de ingresos extra de la semana

    monto_dias: Decimal  # dias_trabajados · sueldo_diario
    monto_viajes: Decimal  # viajes_internos · monto_por_viaje
    bruto: Decimal  # monto_dias + monto_viajes

    adelantos: list[PayrollAdvance]
    total_adelantos: Decimal

    a_pagar: Decimal  # bruto − total_adelantos
