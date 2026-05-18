from fastapi import APIRouter, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel, Field

from bovapp.services.tts import TtsError, synthesize

router = APIRouter()

MAX_TEXT_LEN = 2000  # cap defensivo para no quemar créditos por accidente


class TtsRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=MAX_TEXT_LEN)
    voice_id: str | None = None
    model: str | None = None


@router.post("")
async def synthesize_endpoint(payload: TtsRequest) -> Response:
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
            # Cache: el cliente puede cachear este audio brevemente si pide lo mismo
            "Cache-Control": "private, max-age=60",
        },
    )
