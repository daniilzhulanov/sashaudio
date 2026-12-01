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
    background_frames_dir: Path | None = None,
) -> None:
    """Convert any FFmpeg-supported audio file into an MP4 video with an animated or static background."""
    if background_frames_dir is not None:
        video_input = [
            "-stream_loop",
            "-1",
            "-framerate",
            "24",
            "-i",
            str(background_frames_dir / "frame_%02d.png"),
        ]
        video_opts = []
    else:
        video_input = [
            "-loop",
            "1",
            "-framerate",
            "1",
            "-i",
            str(background_path),
        ]
        video_opts = ["-tune", "stillimage"]

    cmd = [
        ffmpeg_path,
        "-y",
        *video_input,
        "-i",
        str(audio_path),
        "-c:v",
        "libx264",
        *video_opts,
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-vf",
        "scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "-pix_fmt",
        "yuv420p",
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

