"""Seed de datos de prueba para BovApp.

Uso:
    docker compose exec api python scripts/seed.py

Borra todo lo existente y crea datos realistas para iterar el frontend.
"""
import asyncio
import random
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import delete

from bovapp.db import SessionLocal
from bovapp.models import Bus, DailyRecord, Expense, ExpenseCategory, Tarifa

random.seed(42)

HOY = date(2026, 5, 16)

BUSES = [
    {"placa": "K1R-417", "alias": "k1r", "modelo": "Mercedes Sprinter"},
    {"placa": "P2R-732", "alias": "p2r", "modelo": "Toyota Hiace"},
    {"placa": "G5S-685", "alias": "g5s", "modelo": "Hyundai H1"},
]

# Cambio de tarifa el 2025-07-01 para validar la regla de "no afecta retroactivamente"
TARIFAS = {
    "k1r": [
        (Decimal("180.00"), date(2025, 1, 1), date(2025, 6, 30)),
        (Decimal("200.00"), date(2025, 7, 1), None),
    ],
    "p2r": [
        (Decimal("220.00"), date(2025, 1, 1), date(2025, 6, 30)),
        (Decimal("250.00"), date(2025, 7, 1), None),
    ],
    "g5s": [
        (Decimal("150.00"), date(2025, 1, 1), date(2025, 6, 30)),
        (Decimal("180.00"), date(2025, 7, 1), None),
    ],
}

DESCRIPCIONES = {
    ExpenseCategory.COMBUSTIBLE: ["Combustible", "Gasolina", "Diesel"],
    ExpenseCategory.LLANTAS: ["Llantas nuevas", "Reparación llanta", "Parche"],
    ExpenseCategory.SUELDO: ["Sueldo operador", "Pago chofer", "Adelanto"],
    ExpenseCategory.MANTENIMIENTO: ["Servicio mecánico", "Cambio de aceite", "Alineamiento"],
    ExpenseCategory.REPUESTOS: ["Filtro de aire", "Bujías", "Pastillas de freno"],
    ExpenseCategory.SOAT_SEGURO: ["SOAT", "Seguro vehicular"],
    ExpenseCategory.PEAJE: ["Peaje"],
    ExpenseCategory.OTRO: ["Misceláneos", "Comisión cobrador", "Multa de tránsito"],
}

RANGOS_MONTO = {
    ExpenseCategory.COMBUSTIBLE: (80, 200),
    ExpenseCategory.LLANTAS: (300, 800),
    ExpenseCategory.SUELDO: (1000, 1500),
    ExpenseCategory.MANTENIMIENTO: (150, 600),
    ExpenseCategory.REPUESTOS: (30, 200),
    ExpenseCategory.SOAT_SEGURO: (200, 500),
    ExpenseCategory.PEAJE: (5, 20),
    ExpenseCategory.OTRO: (20, 100),
}


def _tarifa_vigente(tarifas: list[Tarifa], dia: date) -> Tarifa | None:
    for t in tarifas:
        if t.fecha_inicio <= dia and (t.fecha_fin is None or t.fecha_fin >= dia):
            return t
    return None


async def main() -> None:
    async with SessionLocal() as session:
        # Limpieza en orden inverso a las FK
        await session.execute(delete(Expense))
        await session.execute(delete(DailyRecord))
        await session.execute(delete(Tarifa))
        await session.execute(delete(Bus))
        await session.commit()

        buses = [Bus(**b) for b in BUSES]
        session.add_all(buses)
        await session.flush()

        tarifas_by_bus: dict[int, list[Tarifa]] = {}
        for bus in buses:
            tarifas_by_bus[bus.id] = []
            for valor, inicio, fin in TARIFAS[bus.alias]:
                t = Tarifa(bus_id=bus.id, valor=valor, fecha_inicio=inicio, fecha_fin=fin)
                session.add(t)
                tarifas_by_bus[bus.id].append(t)
        await session.flush()

        records_count = 0
        for bus in buses:
            tarifas = tarifas_by_bus[bus.id]
            for offset in range(90):
                fecha = HOY - timedelta(days=offset)
                r = random.random()
                if r < 0.10:
                    continue  # sin registro
                trabajado = r < 0.80
                tarifa = _tarifa_vigente(tarifas, fecha)
                session.add(
                    DailyRecord(
                        bus_id=bus.id,
                        fecha=fecha,
                        trabajado=trabajado,
                        tarifa_aplicada_id=tarifa.id if tarifa else None,
                        created_by="seed",
                    )
                )
                records_count += 1

        categorias = list(ExpenseCategory)
        for _ in range(30):
            cat = random.choice(categorias)
            dia = random.randint(1, 16)
            # 25% de los gastos son generales (sin bus_id)
            bus = random.choice([*buses, None, None, None])
            lo, hi = RANGOS_MONTO[cat]
            monto = Decimal(str(round(random.uniform(lo, hi), 2)))
            descr = random.choice(DESCRIPCIONES[cat])
            session.add(
                Expense(
                    bus_id=bus.id if bus else None,
                    fecha=date(2026, 5, dia),
                    descripcion=descr,
                    monto=monto,
                    categoria=cat,
                    created_by="seed",
                )
            )

        await session.commit()

        print(f"OK: {len(buses)} buses, "
              f"{sum(len(v) for v in tarifas_by_bus.values())} tarifas, "
              f"{records_count} records, 30 gastos")


if __name__ == "__main__":
    asyncio.run(main())
