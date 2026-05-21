from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.db import get_db
from bovapp.models import Bus, Expense, ExpenseCategory, User
from bovapp.schemas.expense import ExpenseCreate, ExpenseRead, ExpenseUpdate
from bovapp.services.auth import get_current_user, require_csrf

router = APIRouter()


@router.get("", response_model=list[ExpenseRead])
async def list_expenses(
    current_user: Annotated[User, Depends(get_current_user)],
    bus_id: int | None = Query(None),
    categoria: ExpenseCategory | None = Query(None),
    desde: date | None = Query(None),
    hasta: date | None = Query(None),
    db: AsyncSession = Depends(get_db),
) -> list[Expense]:
    stmt = (
        select(Expense)
        .where(Expense.user_id == current_user.id)
        .order_by(Expense.fecha.desc(), Expense.id.desc())
    )
    if bus_id is not None:
        stmt = stmt.where(Expense.bus_id == bus_id)
    if categoria is not None:
        stmt = stmt.where(Expense.categoria == categoria)
    if desde is not None:
        stmt = stmt.where(Expense.fecha >= desde)
    if hasta is not None:
        stmt = stmt.where(Expense.fecha <= hasta)
    result = await db.execute(stmt)
    return list(result.scalars().all())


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
    db.add(expense)
    await db.commit()
    await db.refresh(expense)
    return expense


@router.get("/{expense_id}", response_model=ExpenseRead)
async def get_expense(
    expense_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Expense:
    expense = await db.get(Expense, expense_id)
    if expense is None or expense.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gasto no encontrado")
    return expense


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
) -> Expense:
    expense = await db.get(Expense, expense_id)
    if expense is None or expense.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gasto no encontrado")
    if payload.bus_id is not None:
        bus = await db.get(Bus, payload.bus_id)
        if bus is None or bus.user_id != current_user.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(expense, field, value)
    await db.commit()
    await db.refresh(expense)
    return expense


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
