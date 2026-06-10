"""Endpoints específicos del **asistente rápido por voz** de la app móvil.

Estos endpoints existen para soportar el flujo de "preview + confirmación" del
asistente rápido:

  1. El user habla → Sia interpreta vía `/api/chat/ws` con `quick_mode=true`
     → las tools mutating corren en `dry_run` → devuelven preview sin tocar BD.
  2. La app muestra la card de preview con los datos parseados.
  3. El user da "Listo" → la app llama `POST /api/voice/confirm` con
     `tool_name` y `args` del preview.
  4. Este endpoint ejecuta la tool de verdad (sin LLM) y persiste en BD.

Ventajas:
  - Latencia mínima en el confirm (~50ms) — no pasa por el LLM.
  - El user puede cancelar tocando "Repetir" sin dejar registros basura en BD.
  - El user puede editar el transcript y regenerar el preview tantas veces
    como quiera, sin costo de "rollback" en BD.
"""
from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from bovapp.db import get_db
from bovapp.models import User
from bovapp.services.auth import get_current_user
from bovapp.services.tool_executor import _DRY_RUN_AWARE_TOOLS, execute_tool
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter()


class ConfirmRequest(BaseModel):
    """Payload para `POST /api/voice/confirm`.

    `tool_name` y `args` son EXACTAMENTE los mismos que vinieron en el
    `tool_call` del preview. La app no debe modificarlos — si el user quiere
    cambiar algo, edita el transcript y regenera el preview con Sia.
    """
    tool_name: str = Field(
        ..., min_length=1, max_length=64,
        description="Nombre de la tool del preview (ej. 'register_expense')",
    )
    args: dict[str, Any] = Field(
        default_factory=dict,
        description="Args de la tool que vinieron en el preview",
    )


class ConfirmResponse(BaseModel):
    """Resultado de la ejecución real de la tool."""
    ok: bool
    result: dict[str, Any]


@router.post("/confirm", response_model=ConfirmResponse)
async def confirm_voice_action(
    body: ConfirmRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> ConfirmResponse:
    """Ejecuta la tool del preview SIN pasar por el LLM.

    Solo aceptamos tools que sepan dry_run — son las tools mutating que la
    app móvil muestra como card de preview. Esto evita que el cliente abuse
    del endpoint para ejecutar tools arbitrarias.

    Errores:
      - 400 si la tool no está en la whitelist.
      - 422 si la tool devuelve `error` en el result (validación falló).
      - 500 si execute_tool lanza excepción inesperada.
    """
    if body.tool_name not in _DRY_RUN_AWARE_TOOLS:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Tool '{body.tool_name}' no soportada en /api/voice/confirm. "
            f"Solo: {sorted(_DRY_RUN_AWARE_TOOLS)}",
        )

    # Ejecutar SIN dry_run → persiste en BD.
    result = await execute_tool(
        body.tool_name, body.args, db,
        user_id=current_user.id,
        dry_run=False,
    )

    if "error" in result:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            result["error"],
        )

    return ConfirmResponse(ok=True, result=result)
