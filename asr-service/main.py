"""
Local ASR microservice. Runs as a standalone Docker container.

Engines (chosen per request with the ``engine`` form field):
- ``whisper``: faster-whisper (CTranslate2), loaded at startup. Supports auto language detection.
- ``indic_conformer``: AI4Bharat IndicConformer-600M (MIT), the strongest open-source model for
  Hindi and other Indian languages. Loaded on first use; needs a Hugging Face token because the
  model repo is gated (accept its terms on huggingface.co first).
"""

import logging
import os
import tempfile
import threading
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from faster_whisper import WhisperModel
from faster_whisper.audio import decode_audio
from faster_whisper.vad import VadOptions, get_speech_timestamps

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

SAMPLE_RATE = 16000

# faster-whisper configuration
MODEL_SIZE = os.getenv("WHISPER_MODEL_SIZE", "base")  # tiny, base, small, medium, large-v3
DEVICE = os.getenv("WHISPER_DEVICE", "cpu")
COMPUTE_TYPE = os.getenv("WHISPER_COMPUTE_TYPE", "int8")  # int8 for CPU efficiency

# IndicConformer configuration. The model ships its own Python code (trust_remote_code), so the
# revision is pinned: a change upstream cannot run here until this commit hash is updated.
INDIC_MODEL_ID = "ai4bharat/indic-conformer-600m-multilingual"
INDIC_MODEL_REVISION = os.getenv("INDIC_MODEL_REVISION", "2a77d305038dfc502fd9464e7d028b90381976cb")
INDIC_DECODER = os.getenv("INDIC_DECODER", "rnnt")  # "rnnt" (more accurate) or "ctc" (faster)
INDIC_LANGUAGES = {
    "as", "bn", "brx", "doi", "gu", "hi", "kn", "kok", "ks", "mai", "ml",
    "mni", "mr", "ne", "or", "pa", "sa", "sat", "sd", "ta", "te", "ur",
}  # fmt: skip
INDIC_MAX_CHUNK_SECONDS = 30  # IndicConformer has no timestamps; VAD chunks become segments

app = FastAPI(title="ASR Service", version="1.1.0")

logger.info(f"Loading faster-whisper model: {MODEL_SIZE} (device={DEVICE}, compute={COMPUTE_TYPE})")
whisper_model = WhisperModel(MODEL_SIZE, device=DEVICE, compute_type=COMPUTE_TYPE)
logger.info("faster-whisper model loaded.")

_indic_model = None
_indic_lock = threading.Lock()


def _get_indic_model():
    """Load IndicConformer once, on first use (downloads ~2.5 GB into the HF cache)."""
    global _indic_model
    with _indic_lock:
        if _indic_model is None:
            from transformers import AutoModel

            logger.info(f"Loading {INDIC_MODEL_ID}@{INDIC_MODEL_REVISION[:8]} ...")
            _indic_model = AutoModel.from_pretrained(
                INDIC_MODEL_ID,
                revision=INDIC_MODEL_REVISION,
                trust_remote_code=True,
                token=os.getenv("HF_TOKEN") or None,
            )
            logger.info("IndicConformer loaded.")
    return _indic_model


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "engines": {
            "whisper": {"model": MODEL_SIZE, "device": DEVICE},
            "indic_conformer": {"model": INDIC_MODEL_ID, "loaded": _indic_model is not None},
        },
    }


def _transcribe_whisper(path: str, language: str) -> dict:
    lang = language if language and language != "auto" else None  # None = auto-detect
    segments_iter, info = whisper_model.transcribe(
        path,
        language=lang,
        beam_size=5,
        vad_filter=True,
        vad_parameters=dict(min_silence_duration_ms=500),
        word_timestamps=False,
        condition_on_previous_text=True,
    )
    segments = [{"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()} for s in segments_iter]
    logger.info(f"Whisper done: {len(segments)} segments, language={info.language} (p={info.language_probability:.2f})")
    return {
        "text": " ".join(s["text"] for s in segments),
        "segments": segments,
        "language": info.language,
        "duration": round(info.duration, 2),
    }


def _transcribe_indic(path: str, language: str) -> dict:
    if language not in INDIC_LANGUAGES:
        raise HTTPException(
            status_code=400,
            detail=f"IndicConformer needs an explicit Indian language; got '{language}'. "
            f"Supported: {', '.join(sorted(INDIC_LANGUAGES))}.",
        )
    import torch

    model = _get_indic_model()
    audio = decode_audio(path, sampling_rate=SAMPLE_RATE)
    duration = len(audio) / SAMPLE_RATE

    # Split on speech with the Silero VAD bundled in faster-whisper. This keeps each model call
    # short (bounded memory) and gives the segment timestamps IndicConformer doesn't produce.
    speech = get_speech_timestamps(
        audio,
        VadOptions(min_silence_duration_ms=500, max_speech_duration_s=INDIC_MAX_CHUNK_SECONDS),
    )

    segments = []
    for span in speech:
        chunk = torch.from_numpy(audio[span["start"] : span["end"]]).unsqueeze(0)
        with torch.inference_mode():
            text = model(chunk, language, INDIC_DECODER)
        if isinstance(text, (list, tuple)):  # batched API variants return a list
            text = text[0] if text else ""
        text = str(text).strip()
        if text:
            segments.append(
                {
                    "start": round(span["start"] / SAMPLE_RATE, 2),
                    "end": round(span["end"] / SAMPLE_RATE, 2),
                    "text": text,
                }
            )

    logger.info(f"IndicConformer done: {len(segments)} segments from {len(speech)} speech spans")
    return {
        "text": " ".join(s["text"] for s in segments),
        "segments": segments,
        "language": language,
        "duration": round(duration, 2),
    }


ENGINES = {"whisper": _transcribe_whisper, "indic_conformer": _transcribe_indic}


# Plain ``def`` so FastAPI runs it in a worker thread: inference is CPU-bound
# and would otherwise block the event loop (including /health).
@app.post("/transcribe")
def transcribe(
    file: UploadFile = File(...),
    language: str = Form(default="hi"),
    engine: str = Form(default="whisper"),
):
    """Transcribe an audio file. Returns text and timestamped segments."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")
    if engine not in ENGINES:
        raise HTTPException(status_code=400, detail=f"Unknown engine '{engine}'. Use one of: {', '.join(ENGINES)}")

    suffix = Path(file.filename).suffix or ".wav"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        content = file.file.read()
        tmp.write(content)
        tmp_path = tmp.name

    try:
        logger.info(f"Transcribing {file.filename} (engine={engine}, language={language}, {len(content)} bytes)")
        return ENGINES[engine](tmp_path, language)
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Transcription error")
        raise HTTPException(status_code=500, detail=f"Transcription failed ({engine}): {e}")
    finally:
        os.unlink(tmp_path)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8001)
