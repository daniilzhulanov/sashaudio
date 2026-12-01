import asyncio
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class ConversionError(RuntimeError):
    """Raised when FFmpeg fails to convert audio to MP4."""


async def check_ffmpeg_available(ffmpeg_path: str = "ffmpeg") -> bool:
    """Verify that ffmpeg binary is executable."""
    try:
        proc = await asyncio.create_subprocess_exec(
            ffmpeg_path,
            "-version",
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await proc.wait()
        return proc.returncode == 0
    except FileNotFoundError:
        return False


async def convert_audio_to_mp4(
    audio_path: Path,
    background_path: Path,
    output_path: Path,
    ffmpeg_path: str = "ffmpeg",
    timeout_seconds: int = 600,
) -> None:
    """Convert any FFmpeg-supported audio file into an MP4 video with a live waveform overlay."""
    filter_complex = (
        "[0:v]scale=720:720:force_original_aspect_ratio=decrease,"
        "pad=720:720:(ow-iw)/2:(oh-ih)/2,format=rgba[bg];"
        "[1:a]showwaves=s=720x140:mode=cline:rate=24:colors=white@0.85:scale=sqrt[wave];"
        "[bg][wave]overlay=0:H-h-30:shortest=1,format=yuv420p[v]"
    )

    cmd = [
        ffmpeg_path,
        "-y",
        "-loop",
        "1",
        "-framerate",
        "24",
        "-i",
        str(background_path),
        "-i",
        str(audio_path),
        "-filter_complex",
        filter_complex,
        "-map",
        "[v]",
        "-map",
        "1:a",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-shortest",
        "-movflags",
        "+faststart",
        str(output_path),
    ]

    logger.debug("Running FFmpeg command: %s", " ".join(cmd))

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout_seconds)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        raise ConversionError(f"FFmpeg timed out after {timeout_seconds}s")

    if proc.returncode != 0:
        err_text = stderr.decode("utf-8", errors="replace").strip()
        tail = "\n".join(err_text.splitlines()[-15:])
        logger.error("FFmpeg failed (code %s): %s", proc.returncode, tail)
        raise ConversionError(f"FFmpeg exited with code {proc.returncode}")

    if not output_path.is_file() or output_path.stat().st_size == 0:
        raise ConversionError("FFmpeg produced an empty or missing output file")

