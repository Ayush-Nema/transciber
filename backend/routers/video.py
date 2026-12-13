"""Routes for serving video and audio files."""

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse

from backend.config import VIDEOS_DIR
from backend.services.video_service import convert_to_mp3

router = APIRouter(prefix="/api/video", tags=["video"])


@router.get("/{job_id}")
async def serve_video(job_id: str, request: Request, download: bool = False):
    """Serve a downloaded video file with range request support.

    Pass ``?download=1`` to receive a Content-Disposition attachment header
    so browsers save the file instead of streaming it inline.
    """
    # Find video file
    video_files = list(VIDEOS_DIR.glob(f"{job_id}.*"))
    if not video_files:
        raise HTTPException(status_code=404, detail="Video not found")

    video_path = video_files[0]
    file_size = video_path.stat().st_size
    content_type = _get_content_type(video_path.suffix)

    # Handle range requests for seeking (only for inline playback)
    range_header = request.headers.get("range")
    if range_header and not download:
        parsed = _parse_range(range_header, file_size)
        if parsed is None:
            raise HTTPException(
                status_code=416,
                detail="Requested range not satisfiable",
                headers={"Content-Range": f"bytes */{file_size}"},
            )
        start, end = parsed
        chunk_size = end - start + 1

        def iterfile():
            with open(video_path, "rb") as f:
                f.seek(start)
                remaining = chunk_size
                while remaining > 0:
                    read_size = min(remaining, 1024 * 1024)  # 1MB chunks
                    data = f.read(read_size)
                    if not data:
                        break
                    remaining -= len(data)
                    yield data

        return StreamingResponse(
            iterfile(),
            status_code=206,
            media_type=content_type,
            headers={
                "Content-Range": f"bytes {start}-{end}/{file_size}",
                "Accept-Ranges": "bytes",
                "Content-Length": str(chunk_size),
            },
        )

    headers = {"Accept-Ranges": "bytes"}
    filename = f"{job_id}{video_path.suffix}"
    if download:
        headers["Content-Disposition"] = f'attachment; filename="{filename}"'

    return FileResponse(
        video_path,
        media_type=content_type,
        filename=filename if download else None,
        headers=headers,
    )


@router.get("/{job_id}/mp3")
async def serve_mp3(job_id: str):
    """Convert video to MP3 and serve for download."""
    video_files = list(VIDEOS_DIR.glob(f"{job_id}.*"))
    if not video_files:
        raise HTTPException(status_code=404, detail="Video not found")
    mp3_path = await convert_to_mp3(video_files[0], job_id)  # returns cached MP3 if present

    return FileResponse(
        mp3_path,
        media_type="audio/mpeg",
        filename=f"{job_id}.mp3",
        headers={"Content-Disposition": f'attachment; filename="{job_id}.mp3"'},
    )


def _get_content_type(suffix: str) -> str:
    types = {
        ".mp4": "video/mp4",
        ".webm": "video/webm",
        ".mkv": "video/x-matroska",
        ".avi": "video/x-msvideo",
        ".mov": "video/quicktime",
    }
    return types.get(suffix.lower(), "video/mp4")


def _parse_range(range_header: str, file_size: int) -> tuple[int, int] | None:
    """Parse a single-range HTTP Range header (``bytes=a-b``, ``bytes=a-``, ``bytes=-n``).

    Returns ``(start, end)`` inclusive, or ``None`` if the range is unsatisfiable.
    """
    try:
        first, last = range_header.strip().removeprefix("bytes=").split(",")[0].split("-")
        if first:
            start = int(first)
            end = min(int(last), file_size - 1) if last else file_size - 1
        else:
            # Suffix range: the last N bytes
            start = max(file_size - int(last), 0)
            end = file_size - 1
    except ValueError:
        return 0, file_size - 1  # malformed header: serve the whole file
    if start > end or start >= file_size:
        return None
    return start, end
