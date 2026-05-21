from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel, Field

from bovapp.models import User
from bovapp.services.auth import get_current_user, require_csrf
from bovapp.services.tts import TtsError, synthesize

router = APIRouter()

MAX_TEXT_LEN = 2000  # cap defensivo para no quemar créditos por accidente


class TtsRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=MAX_TEXT_LEN)
    voice_id: str | None = None
    model: str | None = None


@router.post("", dependencies=[Depends(require_csrf)])
async def synthesize_endpoint(
    payload: TtsRequest,
    _: Annotated[User, Depends(get_current_user)],
) -> Response:
    """Convierte texto a audio MP3 con ElevenLabs y lo devuelve como audio/mpeg."""
    try:
        audio = await synthesize(
            payload.text, voice_id=payload.voice_id, model=payload.model
        )
    except TtsError as exc:
        # 503 porque la causa típica es un upstream (API key, rate limit, etc.)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc

    return Response(
        content=audio,
        media_type="audio/mpeg",
        headers={
            "Cache-Control": "private, max-age=60",
        },
    )
