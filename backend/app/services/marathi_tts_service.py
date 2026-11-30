import sys
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile

MODEL_DIR = Path(__file__).resolve().parents[2] / "models" / "indic-tiny-tts-marathi"
sys.path.insert(0, str(MODEL_DIR))

from indic_tiny_tts import TinyTTSOnnx


@lru_cache(maxsize=1)
def get_tts():
    return TinyTTSOnnx.from_pretrained(str(MODEL_DIR))


def generate_marathi_audio(text: str) -> str:
    if not text or len(text) > 2000:
        raise ValueError("Text must contain between 1 and 2000 characters.")

    tts = get_tts()
    audio = tts.synthesize(text, voice="female", speed=1.2)

    with NamedTemporaryFile(delete=False, suffix=".wav") as output:
        output_path = output.name

    try:
        tts.save_wav(audio, output_path)
        return output_path
    except Exception:
        Path(output_path).unlink(missing_ok=True)
        raise

