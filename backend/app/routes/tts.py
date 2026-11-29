from pathlib import Path
from starlette.background import BackgroundTask
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.services.marathi_tts_service import generate_marathi_audio

router = APIRouter(prefix="/api/tts", tags=["Text to Speech"])


class MarathiSpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@router.post("/marathi")
def marathi_speech(payload: MarathiSpeechRequest):
    audio_path = None
    try:
        audio_path = generate_marathi_audio(payload.text)
        path = Path(audio_path)
        audio_data = path.read_bytes()
        path.unlink(missing_ok=True)
        return Response(content=audio_data, media_type="audio/wav", headers={"Content-Disposition": 'attachment; filename="marathi-speech.wav"'})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        if audio_path:
            Path(audio_path).unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"Marathi TTS failed: {exc}")
