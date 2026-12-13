"""LLM post-correction of transcription using GPT-4o-mini."""

import re
from typing import Awaitable, Callable

import httpx
from loguru import logger

from backend.config import OPENAI_API_KEY, openai_headers

OPENAI_CHAT_URL = "https://api.openai.com/v1/chat/completions"
TIMEOUT = httpx.Timeout(timeout=120.0, connect=30.0)

CORRECTION_SYSTEM_PROMPT = """\
You are a transcription post-processor. Your job is to clean up and correct \
raw speech-to-text output while preserving the original language exactly.

Rules:
1. Fix obvious transcription errors, misheard words, and garbled text.
2. Fix spelling errors in whatever language the text is in.
3. For code-switched or multilingual text, ensure each language's words are \
   spelled correctly while keeping the natural mixed-language flow.
4. Add proper punctuation appropriate to the language.
5. Fix sentence boundaries — split run-on text into natural sentences.
6. Do NOT translate — keep the original language as-is.
7. Do NOT add, remove, or rephrase content — only correct errors.
8. Preserve the meaning exactly. When unsure, keep the original.
9. Return ONLY the corrected text, nothing else."""


async def _chat_completion(user_msg: str, context_hint: str, max_tokens: int) -> dict | None:
    """Send one correction request; return the first choice, or None on any failure."""
    if context_hint:
        user_msg = f"Context: {context_hint}\n\n{user_msg}"

    payload = {
        "model": "gpt-4o-mini",
        "messages": [
            {"role": "system", "content": CORRECTION_SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ],
        "temperature": 0.1,  # Low temp for faithful correction
        "max_completion_tokens": max_tokens,
    }

    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            response = await client.post(OPENAI_CHAT_URL, json=payload, headers=openai_headers())
    except httpx.HTTPError as e:
        logger.error(f"LLM post-processing request failed: {e}")
        return None

    if response.status_code != 200:
        logger.error(f"LLM post-processing failed ({response.status_code}): {response.text[:500]}")
        return None

    return response.json()["choices"][0]


async def postprocess_transcription(
    raw_text: str,
    language: str = "auto",
    context_hint: str = "",
    on_progress: Callable[[float, str], Awaitable[None]] | None = None,
) -> str:
    """
    Clean up raw transcription text using GPT-4o-mini.
    Returns corrected text.
    """
    if not OPENAI_API_KEY:
        logger.warning("OPENAI_API_KEY not set, skipping LLM post-processing.")
        return raw_text

    if not raw_text or len(raw_text.strip()) < 20:
        return raw_text

    if on_progress:
        await on_progress(0, "Cleaning up transcription with LLM...")

    choice = await _chat_completion(
        f"Correct this {language} transcription:\n\n{raw_text}",
        context_hint,
        max_tokens=16384,
    )
    if choice is None:
        return raw_text
    corrected = choice["message"]["content"].strip()

    if choice.get("finish_reason") == "length":
        logger.warning("LLM post-processing truncated (finish_reason=length), using raw text.")
        return raw_text

    if on_progress:
        await on_progress(100, "Transcription cleaned up.")

    logger.info(f"LLM post-processing done: {len(raw_text)} -> {len(corrected)} chars")
    return corrected


async def postprocess_segments(
    segments: list[dict],
    language: str = "auto",
    context_hint: str = "",
    on_progress: Callable[[float, str], Awaitable[None]] | None = None,
) -> list[dict]:
    """
    Clean up segment-level text using GPT-4o-mini.
    Processes in batches to stay within token limits.
    """
    if not OPENAI_API_KEY or not segments:
        return segments

    if on_progress:
        await on_progress(0, "Cleaning up segment text with LLM...")

    # Batch segments (roughly 50 at a time to fit in context)
    BATCH_SIZE = 50
    corrected_segments = []

    for batch_start in range(0, len(segments), BATCH_SIZE):
        batch = segments[batch_start : batch_start + BATCH_SIZE]
        pct = (batch_start / len(segments)) * 100

        if on_progress:
            await on_progress(pct, f"Cleaning segments {batch_start + 1}-{batch_start + len(batch)}...")

        batch_text = "\n".join(f"{i + 1}. {seg['text']}" for i, seg in enumerate(batch))
        choice = await _chat_completion(
            f"Correct each line of this {language} transcription. "
            f"Keep the numbering. Return ONLY the corrected numbered lines:\n\n{batch_text}",
            context_hint,
            max_tokens=8000,
        )
        if choice is None:
            corrected_segments.extend(batch)  # On error, keep originals
            continue

        # Parse numbered lines back, stripping the leading "N." / "N)"
        corrected_lines = []
        for line in choice["message"]["content"].strip().split("\n"):
            cleaned = re.sub(r"^\d+[\.\)]\s*", "", line.strip())
            if cleaned:
                corrected_lines.append(cleaned)

        # Only trust the mapping when line counts match; a merged or split line
        # would otherwise shift every following segment's text.
        if len(corrected_lines) != len(batch):
            logger.warning(f"LLM returned {len(corrected_lines)} lines for {len(batch)} segments; keeping originals.")
            corrected_segments.extend(batch)
            continue

        corrected_segments.extend({**seg, "text": text} for seg, text in zip(batch, corrected_lines))

    if on_progress:
        await on_progress(100, "Segment cleanup done.")

    return corrected_segments
