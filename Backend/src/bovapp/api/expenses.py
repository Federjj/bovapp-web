from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from bovapp.db import get_db
from bovapp.models import Bus, Expense, ExpenseBus, ExpenseCategory, Invoice, User
from bovapp.models.expense import SHARED_SCOPES, ExpenseScope
from bovapp.schemas.expense import (
    ExpenseBusShare,
    ExpenseCreate,
    ExpenseListItem,
    ExpenseRead,
    ExpenseUpdate,
)
from bovapp.services.auth import get_current_user, require_csrf

router = APIRouter()


def _parse_bus_ids(raw: str | None) -> list[int] | None:
    if not raw or not raw.strip():
        return None
    try:
        return [int(x.strip()) for x in raw.split(",") if x.strip()]
    except ValueError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "bus_ids debe ser CSV de enteros"
        ) from exc


def _parse_categorias(raw: str | None) -> list[ExpenseCategory] | None:
    """Parsea CSV de categorías para el filtro multi-categoría (Fase 11).
    Cada item se valida contra el enum `ExpenseCategory`."""
    if not raw or not raw.strip():
        return None
    out: list[ExpenseCategory] = []
    for item in raw.split(","):
        v = item.strip()
        if not v:
            continue
        try:
            out.append(ExpenseCategory(v))
        except ValueError as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                f"Categoría inválida: {v!r}",
            ) from exc
    return out or None


@router.get("", response_model=list[ExpenseListItem])
async def list_expenses(
    current_user: Annotated[User, Depends(get_current_user)],
    scope: ExpenseScope | None = Query(None),
    bus_ids: str | None = Query(None, description="CSV de IDs; gastos que tocan esos buses"),
    categoria: ExpenseCategory | None = Query(None),
    categorias: str | None = Query(
        None,
        description=(
            "CSV de categorías para multi-select (drill-down del dashboard). "
            "Si se pasa, tiene prioridad sobre `categoria`."
        ),
    ),
    desde: date | None = Query(None),
    hasta: date | None = Query(None),
    monto_min: Decimal | None = Query(None, ge=0),
    monto_max: Decimal | None = Query(None, ge=0),
    con_factura: bool | None = Query(None, description="true=solo con factura, false=sin factura"),
    q: str | None = Query(None, description="buscar en la descripción"),
    db: AsyncSession = Depends(get_db),
) -> list[ExpenseListItem]:
    """Listado enriquecido de gastos para el módulo Gastos (Fase 9.2)."""
    parsed_bus_ids = _parse_bus_ids(bus_ids)
    parsed_categorias = _parse_categorias(categorias)

    stmt = (
        select(Expense)
        .where(Expense.user_id == current_user.id)
        .options(selectinload(Expense.bus_links))
        .order_by(Expense.fecha.desc(), Expense.id.desc())
    )
    if scope is not None:
        stmt = stmt.where(Expense.scope == scope)
    # Multi-categoría (drill-down del dashboard) tiene prioridad sobre el
    # single `categoria`. Si ambos vienen, ignoramos el single.
    if parsed_categorias is not None:
        stmt = stmt.where(Expense.categoria.in_(parsed_categorias))
    elif categoria is not None:
        stmt = stmt.where(Expense.categoria == categoria)
    if desde is not None:
        stmt = stmt.where(Expense.fecha >= desde)
    if hasta is not None:
        stmt = stmt.where(Expense.fecha <= hasta)
    if monto_min is not None:
        stmt = stmt.where(Expense.monto >= monto_min)
    if monto_max is not None:
        stmt = stmt.where(Expense.monto <= monto_max)
    if q and q.strip():
        stmt = stmt.where(Expense.descripcion.ilike(f"%{q.strip()}%"))
    if parsed_bus_ids is not None:
        # Gastos que tocan esos buses: UN_BUS con bus_id en la lista, o compartidos
        # con una parte en alguno de esos buses.
        shared_sub = select(ExpenseBus.expense_id).where(
            ExpenseBus.bus_id.in_(parsed_bus_ids)
        )
        stmt = stmt.where(
            or_(Expense.bus_id.in_(parsed_bus_ids), Expense.id.in_(shared_sub))
        )

    expenses = list((await db.execute(stmt)).scalars().all())

    # Mapa de alias de buses del usuario.
    bus_alias = {
        b.id: b.alias
        for b in (
            await db.execute(select(Bus).where(Bus.user_id == current_user.id))
        )
        .scalars()
        .all()
    }

    # Facturas vinculadas (un invoice por expense, vía invoice.expense_id).
    inv_map: dict[int, int] = {}
    exp_ids = [e.id for e in expenses]
    if exp_ids:
        inv_rows = (
            await db.execute(
                select(Invoice.id, Invoice.expense_id).where(
                    Invoice.expense_id.in_(exp_ids)
                )
            )
        ).all()
        for inv_id, eid in inv_rows:
            if eid is not None:
                inv_map[eid] = inv_id

    items: list[ExpenseListItem] = []
    for e in expenses:
        invoice_id = inv_map.get(e.id)
        if con_factura is True and invoice_id is None:
            continue
        if con_factura is False and invoice_id is not None:
            continue
        items.append(
            ExpenseListItem(
                id=e.id,
                fecha=e.fecha,
                descripcion=e.descripcion,
                monto=e.monto,
                categoria=e.categoria,
                scope=e.scope,
                created_by=e.created_by,
                bus_id=e.bus_id,
                bus_alias=bus_alias.get(e.bus_id) if e.bus_id is not None else None,
                buses=[
                    ExpenseBusShare(
                        bus_id=link.bus_id,
                        alias=bus_alias.get(link.bus_id),
                        monto_parte=link.monto_parte,
                    )
                    for link in e.bus_links
                ],
                invoice_id=invoice_id,
            )
        )
    return items


@router.post(
    "",
    response_model=ExpenseRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def create_expense(
    payload: ExpenseCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Expense:
    if payload.bus_id is not None:
        bus = await db.get(Bus, payload.bus_id)
        if bus is None or bus.user_id != current_user.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")
    expense = Expense(user_id=current_user.id, **payload.model_dump())
    # Gasto creado por esta vía es de un bus o extracurricular (los compartidos
    # se crean por el flujo dedicado de Fase 9.4).
    expense.scope = (
        ExpenseScope.UN_BUS if expense.bus_id is not None else ExpenseScope.EXTRACURRICULAR
    )
    db.add(expense)
    await db.commit()
    await db.refresh(expense)
    return expense


async def _load_expense_with_links(
    expense_id: int, current_user: User, db: AsyncSession
) -> Expense:
    expense = (
        await db.execute(
            select(Expense)
            .where(Expense.id == expense_id)
            .options(selectinload(Expense.bus_links))
        )
    ).scalar_one_or_none()
    if expense is None or expense.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gasto no encontrado")
    return expense


async def _expense_to_read(
    db: AsyncSession, current_user: User, expense: Expense
) -> ExpenseRead:
    """Serializa un gasto incluyendo su reparto por bus (si es compartido)."""
    buses_out: list[ExpenseBusShare] = []
    if expense.bus_links:
        alias_map = {
            b.id: b.alias
            for b in (
                await db.execute(select(Bus).where(Bus.user_id == current_user.id))
            )
            .scalars()
            .all()
        }
        buses_out = [
            ExpenseBusShare(
                bus_id=link.bus_id,
                alias=alias_map.get(link.bus_id),
                monto_parte=link.monto_parte,
            )
            for link in expense.bus_links
        ]
    return ExpenseRead(
        id=expense.id,
        bus_id=expense.bus_id,
        fecha=expense.fecha,
        descripcion=expense.descripcion,
        monto=expense.monto,
        categoria=expense.categoria,
        created_by=expense.created_by,
        scope=expense.scope,
        monto_total_compartido=None,
        buses=buses_out,
    )


@router.get("/{expense_id}", response_model=ExpenseRead)
async def get_expense(
    expense_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> ExpenseRead:
    expense = await _load_expense_with_links(expense_id, current_user, db)
    return await _expense_to_read(db, current_user, expense)


@router.patch(
    "/{expense_id}",
    response_model=ExpenseRead,
    dependencies=[Depends(require_csrf)],
)
async def update_expense(
    expense_id: int,
    payload: ExpenseUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> ExpenseRead:
    expense = await _load_expense_with_links(expense_id, current_user, db)

    data = payload.model_dump(exclude_unset=True)
    new_scope: ExpenseScope | None = data.pop("scope", None)
    # model_dump serializa los buses anidados a dicts ({"bus_id", "monto_parte"}).
    new_buses: list[dict] | None = data.pop("buses", None)

    # Validar bus directo (un_bus / extracurricular) si viene.
    if data.get("bus_id") is not None:
        bus = await db.get(Bus, data["bus_id"])
        if bus is None or bus.user_id != current_user.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")

    # Aplicar campos simples (fecha, descripcion, monto, categoria, bus_id).
    for field, value in data.items():
        setattr(expense, field, value)

    effective_scope = new_scope if new_scope is not None else expense.scope
    shared = effective_scope in SHARED_SCOPES

    if shared:
        # Reparto: el del payload, o el existente si no se manda.
        if new_buses is not None:
            shares = [
                (b["bus_id"], Decimal(str(b["monto_parte"]))) for b in new_buses
            ]
        else:
            shares = [(link.bus_id, link.monto_parte) for link in expense.bus_links]
        if not shares:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "Un gasto compartido necesita el reparto entre buses.",
            )
        seen: set[int] = set()
        suma = Decimal("0")
        for b_id, parte in shares:
            if b_id in seen:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    f"Bus id={b_id} repetido en el reparto.",
                )
            seen.add(b_id)
            bus = await db.get(Bus, b_id)
            if bus is None or bus.user_id != current_user.id:
                raise HTTPException(
                    status.HTTP_404_NOT_FOUND, f"Bus id={b_id} no encontrado"
                )
            if parte <= 0:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    "Cada parte del reparto debe ser mayor a 0.",
                )
            suma += parte
        if suma != expense.monto:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                f"El reparto (S/ {suma}) no coincide con el monto del gasto "
                f"(S/ {expense.monto}).",
            )
        # Reconstruir los links + un gasto compartido no tiene bus directo.
        # Manipulamos la colección (delete-orphan) y forzamos el flush de los
        # DELETE antes de insertar para no chocar con la PK (expense_id, bus_id).
        expense.bus_links.clear()
        await db.flush()
        for b_id, parte in shares:
            expense.bus_links.append(ExpenseBus(bus_id=b_id, monto_parte=parte))
        expense.bus_id = None
        expense.scope = effective_scope
    else:
        # No compartido: limpiar cualquier reparto previo (ej. pasó de compartido
        # a un bus / extracurricular).
        if expense.bus_links:
            expense.bus_links.clear()
            await db.flush()
        if new_scope is not None:
            if effective_scope == ExpenseScope.UN_BUS and expense.bus_id is None:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    "Un gasto de un bus necesita el bus.",
                )
            if effective_scope == ExpenseScope.EXTRACURRICULAR:
                expense.bus_id = None
            expense.scope = effective_scope
        elif "bus_id" in data:
            # Sin scope explícito: ajustar por el bus (compat. con el flujo simple).
            expense.scope = (
                ExpenseScope.UN_BUS
                if expense.bus_id is not None
                else ExpenseScope.EXTRACURRICULAR
            )

    await db.commit()
    expense = await _load_expense_with_links(expense_id, current_user, db)
    return await _expense_to_read(db, current_user, expense)


@router.delete(
    "/{expense_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def delete_expense(
    expense_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> None:
    expense = await db.get(Expense, expense_id)
    if expense is None or expense.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gasto no encontrado")
    await db.delete(expense)
    await db.commit()
