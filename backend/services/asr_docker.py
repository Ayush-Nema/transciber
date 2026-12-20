"""ASR client for the local Docker ASR service (faster-whisper or IndicConformer)."""

from pathlib import Path
from typing import Awaitable, Callable

import httpx

from backend.config import ASR_DOCKER_URL
from backend.services.asr_utils import transcribe_chunked

# IndicConformer on CPU is slower than Whisper; long unsplit files need the headroom.
TIMEOUT = httpx.Timeout(timeout=1800.0, connect=30.0)

ENGINE_LABELS = {"whisper": "faster-whisper", "indic_conformer": "IndicConformer"}

# Languages IndicConformer-600M has decoders for. It cannot auto-detect.
INDIC_LANGUAGES = {
    "as", "bn", "brx", "doi", "gu", "hi", "kn", "kok", "ks", "mai", "ml",
    "mni", "mr", "ne", "or", "pa", "sa", "sat", "sd", "ta", "te", "ur",
}  # fmt: skip


async def transcribe_audio(
    audio_path: Path,
    language: str = "auto",
    engine: str = "whisper",
    on_progress: Callable[[float, str], Awaitable[None]] | None = None,
) -> dict:
    """
    Send audio to the Docker ASR service and get transcription.
    ``engine`` is "whisper" (faster-whisper) or "indic_conformer".
    Returns: {"text": str, "segments": [{"start": float, "end": float, "text": str}], "language": str}
    """
    if on_progress:
        await on_progress(0, f"Sending audio to ASR service ({ENGINE_LABELS[engine]})...")

    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            with open(audio_path, "rb") as f:
                files = {"file": (audio_path.name, f, "audio/wav")}
                data = {"language": language, "engine": engine}

                response = await client.post(
                    f"{ASR_DOCKER_URL}/transcribe",
                    files=files,
                    data=data,
                )
    except httpx.ConnectError:
        raise RuntimeError(f"Cannot connect to ASR service at {ASR_DOCKER_URL}. Start it with: make up-asr")

    if response.status_code != 200:
        raise RuntimeError(f"ASR service error ({response.status_code}): {response.text}")

    result = response.json()

    if on_progress:
        await on_progress(100, f"Transcription complete ({ENGINE_LABELS[engine]}).")

    return result


async def transcribe_audio_chunked(
    audio_chunks: list[Path],
    language: str = "auto",
    engine: str = "whisper",
    on_progress: Callable[[float, str], Awaitable[None]] | None = None,
) -> dict:
    """Transcribe multiple audio chunks and merge results."""
    return await transcribe_chunked(
        transcribe_audio,
        audio_chunks,
        ENGINE_LABELS[engine],
        language=language,
        on_progress=on_progress,
        engine=engine,
    )
