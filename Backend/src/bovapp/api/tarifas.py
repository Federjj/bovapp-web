import calendar as cal
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.db import get_db
from bovapp.models import Bus, DailyRecord, MonthlyRate, Tarifa, User
from bovapp.schemas.tarifa import (
    TarifaChangeRequest,
    TarifaChangeResponse,
    TarifaCreate,
    TarifaRead,
    TarifaUpdate,
)
from bovapp.services.auth import get_current_user, require_csrf
from bovapp.services.timezone import today_lima

INFINITY = date(2100, 12, 31)


def _months_fully_covered(inicio: date, fin_eff: date) -> list[tuple[int, int]]:
    """Devuelve la lista de (year, month) que están COMPLETAMENTE
    cubiertos por el rango [inicio, fin_eff].

    Un mes está "completo" si su primer día >= inicio y su último día
    <= fin_eff. Meses que caen parcialmente en el rango se excluyen.

    Cap: si fin_eff es lejano (rango indefinido → INFINITY), se
    limita a "hoy + 12 meses". Los meses más allá no se crean; el
    fallback del Excel/Sia devuelve el valor correcto de todas formas.
    """
    today = today_lima()
    # Cap: último día del mes que cae 12 meses en el futuro.
    cap_y, cap_m = today.year + 1, today.month
    cap_last = cal.monthrange(cap_y, cap_m)[1]
    cap_date = date(cap_y, cap_m, cap_last)
    if fin_eff > cap_date:
        fin_eff = cap_date

    if fin_eff < inicio:
        return []

    result: list[tuple[int, int]] = []
    y, m = inicio.year, inicio.month
    if inicio.day != 1:
        m += 1
        if m > 12:
            y += 1
            m = 1

    while True:
        if y > 2100:  # safety absoluto
            break
        last_day_num = cal.monthrange(y, m)[1]
        last_of_month = date(y, m, last_day_num)
        if last_of_month > fin_eff:
            break
        result.append((y, m))
        m += 1
        if m > 12:
            y += 1
            m = 1

    return result


async def _upsert_monthly_rates_for_covered_months(
    db: AsyncSession,
    user_id,
    bus_id: int,
    covered_months: list[tuple[int, int]],
    valor,
) -> int:
    """Upsertea MonthlyRate para cada (year, month) en `covered_months`.
    Devuelve la cantidad de rows afectadas (create + update).
    """
    if not covered_months:
        return 0
    affected = 0
    for (y, m) in covered_months:
        existing = (await db.execute(
            select(MonthlyRate)
            .where(MonthlyRate.user_id == user_id)
            .where(MonthlyRate.bus_id == bus_id)
            .where(MonthlyRate.year == y)
            .where(MonthlyRate.month == m)
        )).scalar_one_or_none()
        if existing is not None:
            existing.valor = valor
        else:
            db.add(MonthlyRate(
                user_id=user_id,
                bus_id=bus_id,
                year=y,
                month=m,
                valor=valor,
            ))
        affected += 1
    return affected

router = APIRouter()


async def _user_owns_bus(db: AsyncSession, user_id, bus_id: int) -> Bus | None:
    """Devuelve el Bus solo si pertenece al user, sino None."""
    bus = await db.get(Bus, bus_id)
    return bus if bus is not None and bus.user_id == user_id else None


@router.get("", response_model=list[TarifaRead])
async def list_tarifas(
    current_user: Annotated[User, Depends(get_current_user)],
    bus_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
) -> list[Tarifa]:
    stmt = (
        select(Tarifa)
        .where(Tarifa.user_id == current_user.id)
        .order_by(Tarifa.bus_id, Tarifa.fecha_inicio.desc())
    )
    if bus_id is not None:
        stmt = stmt.where(Tarifa.bus_id == bus_id)
    result = await db.execute(stmt)
    return list(result.scalars().all())


@router.post(
    "",
    response_model=TarifaRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def create_tarifa(
    payload: TarifaCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Tarifa:
    if not await _user_owns_bus(db, current_user.id, payload.bus_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")
    if payload.fecha_fin and payload.fecha_fin < payload.fecha_inicio:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "fecha_fin no puede ser anterior a fecha_inicio",
        )
    tarifa = Tarifa(user_id=current_user.id, **payload.model_dump())
    db.add(tarifa)
    await db.commit()
    await db.refresh(tarifa)
    return tarifa


@router.get("/{tarifa_id}", response_model=TarifaRead)
async def get_tarifa(
    tarifa_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Tarifa:
    tarifa = await db.get(Tarifa, tarifa_id)
    if tarifa is None or tarifa.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tarifa no encontrada")
    return tarifa


@router.patch(
    "/{tarifa_id}",
    response_model=TarifaRead,
    dependencies=[Depends(require_csrf)],
)
async def update_tarifa(
    tarifa_id: int,
    payload: TarifaUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Tarifa:
    tarifa = await db.get(Tarifa, tarifa_id)
    if tarifa is None or tarifa.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tarifa no encontrada")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(tarifa, field, value)
    if tarifa.fecha_fin and tarifa.fecha_fin < tarifa.fecha_inicio:
        await db.rollback()
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "fecha_fin no puede ser anterior a fecha_inicio",
        )
    await db.commit()
    await db.refresh(tarifa)
    return tarifa


@router.delete(
    "/{tarifa_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def delete_tarifa(
    tarifa_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> None:
    tarifa = await db.get(Tarifa, tarifa_id)
    if tarifa is None or tarifa.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tarifa no encontrada")
    await db.delete(tarifa)
    await db.commit()


@router.post(
    "/change",
    response_model=TarifaChangeResponse,
    dependencies=[Depends(require_csrf)],
)
async def change_tarifa(
    payload: TarifaChangeRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> TarifaChangeResponse:
    """Aplica una nueva tarifa al rango [fecha_inicio, fecha_fin or indefinido]."""
    if not await _user_owns_bus(db, current_user.id, payload.bus_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")

    n_inicio = payload.fecha_inicio
    n_fin = payload.fecha_fin
    if n_fin is not None and n_fin < n_inicio:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "fecha_fin no puede ser anterior a fecha_inicio",
        )
    n_fin_eff = n_fin if n_fin is not None else INFINITY

    stmt = (
        select(Tarifa)
        .where(Tarifa.user_id == current_user.id)
        .where(Tarifa.bus_id == payload.bus_id)
        .where(or_(Tarifa.fecha_fin.is_(None), Tarifa.fecha_fin >= n_inicio))
    )
    if n_fin is not None:
        stmt = stmt.where(Tarifa.fecha_inicio <= n_fin)
    overlapping = list((await db.execute(stmt)).scalars().all())

    modified = 0
    deleted = 0
    to_add: list[Tarifa] = []
    # Un "override de día individual" es una tarifa con fecha_inicio ==
    # fecha_fin — la crea el DayDetail al editar la tarifa de UN día.
    # Si el user pidió preservarlos, no los tocamos ni al partir/borrar
    # las tarifas overlapping, ni al reasignar records de esas fechas.
    preserved_dates: set[date] = set()

    # ¿El cambio apunta a UN solo día? (edición de un día desde el DayDetail).
    is_single_day_change = n_fin is not None and n_inicio == n_fin

    for t in overlapping:
        is_day_override = (
            t.fecha_fin is not None and t.fecha_inicio == t.fecha_fin
        )
        # Preservamos overrides de día individual SALVO cuando el cambio es
        # justamente la edición de ESE mismo día: ahí el user quiere
        # REEMPLAZAR el override viejo, no duplicarlo. Sin esto quedaban dos
        # tarifas solapadas para el día y el calendario seguía mostrando la
        # vieja (bug: cambiar 530→640 en un día que ya tenía override no
        # surtía efecto). Nota: re-editar un día con duplicados los limpia
        # a ambos porque los dos caen en este caso.
        editing_this_exact_day = (
            is_single_day_change and t.fecha_inicio == n_inicio
        )
        if (
            payload.preserve_day_overrides
            and is_day_override
            and not editing_this_exact_day
        ):
            preserved_dates.add(t.fecha_inicio)
            continue

        t_inicio = t.fecha_inicio
        t_fin_eff = t.fecha_fin if t.fecha_fin is not None else INFINITY

        starts_inside = t_inicio >= n_inicio
        ends_inside = t_fin_eff <= n_fin_eff

        if starts_inside and ends_inside:
            await db.delete(t)
            deleted += 1
        elif not starts_inside and ends_inside:
            t.fecha_fin = n_inicio - timedelta(days=1)
            modified += 1
        elif starts_inside and not ends_inside:
            assert n_fin is not None
            t.fecha_inicio = n_fin + timedelta(days=1)
            modified += 1
        else:
            assert n_fin is not None
            original_fin = t.fecha_fin
            t.fecha_fin = n_inicio - timedelta(days=1)
            modified += 1
            to_add.append(
                Tarifa(
                    user_id=current_user.id,
                    bus_id=t.bus_id,
                    valor=t.valor,
                    fecha_inicio=n_fin + timedelta(days=1),
                    fecha_fin=original_fin,
                )
            )

    new_tarifa = Tarifa(
        user_id=current_user.id,
        bus_id=payload.bus_id,
        valor=payload.nuevo_valor,
        fecha_inicio=n_inicio,
        fecha_fin=n_fin,
    )
    db.add(new_tarifa)
    for t in to_add:
        db.add(t)
    await db.flush()

    records_stmt = (
        select(DailyRecord)
        .where(DailyRecord.user_id == current_user.id)
        .where(DailyRecord.bus_id == payload.bus_id)
        .where(DailyRecord.fecha >= n_inicio)
    )
    if n_fin is not None:
        records_stmt = records_stmt.where(DailyRecord.fecha <= n_fin)
    records = list((await db.execute(records_stmt)).scalars().all())
    affected = 0
    for r in records:
        if r.fecha in preserved_dates:
            # Este día tiene override manual que estamos preservando →
            # su tarifa_aplicada_id sigue apuntando al override intacto.
            continue
        r.tarifa_aplicada_id = new_tarifa.id
        affected += 1

    # Propagar a MonthlyRate para los meses COMPLETAMENTE cubiertos por
    # el rango del cambio. Ejemplo: si el user pone "desde 1 ene hasta 12
    # jul" con valor 515, la tarifa del mes de ene..jun (completos) pasa
    # a 515. Julio no porque el rango no llega al 31 de julio.
    covered_months = _months_fully_covered(n_inicio, n_fin_eff)
    await _upsert_monthly_rates_for_covered_months(
        db,
        user_id=current_user.id,
        bus_id=payload.bus_id,
        covered_months=covered_months,
        valor=payload.nuevo_valor,
    )

    await db.commit()
    await db.refresh(new_tarifa)

    return TarifaChangeResponse(
        tarifa=TarifaRead.model_validate(new_tarifa),
        affected_records=affected,
        modified_tarifas=modified,
        deleted_tarifas=deleted,
    )
