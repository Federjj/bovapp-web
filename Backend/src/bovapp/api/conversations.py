from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from bovapp.db import get_db
from bovapp.models import Conversation
from bovapp.schemas.conversation import (
    ConversationCreate,
    ConversationDetail,
    ConversationRead,
)

router = APIRouter()


@router.get("", response_model=list[ConversationRead])
async def list_conversations(db: AsyncSession = Depends(get_db)) -> list[Conversation]:
    """Lista conversaciones ordenadas por última actividad (más reciente primero)."""
    result = await db.execute(
        select(Conversation).order_by(
            Conversation.last_message_at.desc().nulls_last(),
            Conversation.id.desc(),
        )
    )
    return list(result.scalars().all())


@router.post("", response_model=ConversationRead, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: ConversationCreate, db: AsyncSession = Depends(get_db)
) -> Conversation:
    conv = Conversation(title=payload.title)
    db.add(conv)
    await db.commit()
    await db.refresh(conv)
    return conv


@router.get("/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(
    conversation_id: int, db: AsyncSession = Depends(get_db)
) -> Conversation:
    result = await db.execute(
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(Conversation.id == conversation_id)
    )
    conv = result.scalar_one_or_none()
    if conv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversación no encontrada")
    return conv


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: int, db: AsyncSession = Depends(get_db)
) -> None:
    conv = await db.get(Conversation, conversation_id)
    if conv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversación no encontrada")
    await db.delete(conv)
    await db.commit()
