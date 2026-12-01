from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_ALLOWED_USERS = "639361228,813405454"


def _parse_allowed_users(raw: str) -> frozenset[int]:
    users: set[int] = set()
    for part in raw.split(","):
        item = part.strip()
        if not item:
            continue
        if not item.isdigit():
            raise ValueError(f"Invalid Telegram user ID in ALLOWED_USERS: {item!r}")
        users.add(int(item))
    return frozenset(users)


@dataclass(frozen=True)
class Config:
    bot_token: str
    background_image: Path
    background_frames_dir: Path | None
    ffmpeg_path: str
    max_concurrent_jobs: int
    max_input_bytes: int
    max_output_bytes: int
    allowed_users: frozenset[int]
    port: int | None


def load_config() -> Config:
    bot_token = os.getenv("BOT_TOKEN", "").strip()
    if not bot_token:
        raise ValueError(
            "BOT_TOKEN is not set. Create a .env file or set the BOT_TOKEN environment variable."
        )

    bg_raw = os.getenv("BACKGROUND_IMAGE", "assets/background.jpg").strip()
    bg_path = Path(bg_raw)
    if not bg_path.is_absolute():
        bg_path = BASE_DIR / bg_path

    if not bg_path.is_file():
        raise FileNotFoundError(f"Background image not found: {bg_path}")

    frames_dir = BASE_DIR / "assets" / "frames"
    background_frames_dir = frames_dir if (frames_dir / "frame_00.png").is_file() else None

    ffmpeg_path = os.getenv("FFMPEG_PATH", "ffmpeg").strip() or "ffmpeg"
    max_concurrent_jobs = max(1, int(os.getenv("MAX_CONCURRENT_JOBS", "2")))
    max_input_mb = max(1, int(os.getenv("MAX_INPUT_MB", "20")))
    max_output_mb = max(1, int(os.getenv("MAX_OUTPUT_MB", "50")))

    allowed_raw = os.getenv("ALLOWED_USERS", DEFAULT_ALLOWED_USERS).strip()
    allowed_users = _parse_allowed_users(allowed_raw or DEFAULT_ALLOWED_USERS)

    port_raw = os.getenv("PORT", "").strip()
    port = int(port_raw) if port_raw.isdigit() else None

    return Config(
        bot_token=bot_token,
        background_image=bg_path,
        background_frames_dir=background_frames_dir,
        ffmpeg_path=ffmpeg_path,
        max_concurrent_jobs=max_concurrent_jobs,
        max_input_bytes=max_input_mb * 1024 * 1024,
        max_output_bytes=max_output_mb * 1024 * 1024,
        allowed_users=allowed_users,
        port=port,
    )

