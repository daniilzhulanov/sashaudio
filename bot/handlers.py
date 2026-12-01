import asyncio
import logging
from pathlib import Path
import re
import tempfile

from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware, F, Router
from aiogram.enums import ChatAction
from aiogram.filters import Command, CommandStart
from aiogram.types import FSInputFile, Message, TelegramObject

from bot.config import Config
from bot.converter import ConversionError, convert_audio_to_mp4

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {
    ".mp3",
    ".wav",
    ".ogg",
    ".oga",
    ".opus",
    ".flac",
    ".m4a",
    ".aac",
    ".wma",
    ".aiff",
    ".aif",
    ".alac",
    ".amr",
    ".mka",
    ".webm",
}


def _sanitize_stem(filename: str | None, fallback: str = "track") -> str:
    if not filename:
        return fallback
    stem = Path(filename).stem
    cleaned = re.sub(r"[^\w\-. ]+", "_", stem, flags=re.UNICODE).strip(" .")
    return cleaned[:64] or fallback


def _is_audio_document(message: Message) -> bool:
    doc = message.document
    if not doc:
        return False
    if doc.mime_type and doc.mime_type.lower().startswith("audio/"):
        return True
    if doc.file_name:
        return Path(doc.file_name).suffix.lower() in SUPPORTED_EXTENSIONS
    return False


class AccessControlMiddleware(BaseMiddleware):
    """Allow only configured Telegram user IDs to interact with the bot."""

    def __init__(self, allowed_users: frozenset[int]) -> None:
        self._allowed_users = allowed_users

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if isinstance(event, Message):
            user = event.from_user
            if user is None or user.id not in self._allowed_users:
                logger.warning(
                    "Unauthorized access attempt from user_id=%s",
                    user.id if user else None,
                )
                await event.answer("Доступ к этому боту ограничен.")
                return None
        return await handler(event, data)


def create_router(config: Config, semaphore: asyncio.Semaphore) -> Router:
    router = Router(name="audio_to_mp4")
    router.message.middleware(AccessControlMiddleware(config.allowed_users))

    @router.message(CommandStart())
    async def cmd_start(message: Message) -> None:
        await message.answer(
            "Привет! Отправь мне аудиофайл или голосовое сообщение "
            "(MP3, WAV, OGG, FLAC, M4A, AAC, OPUS и другие форматы), "
            "и я конвертирую его в MP4-видео с фирменным фоном.\n\n"
            f"Максимальный размер входящего файла: {config.max_input_bytes // (1024 * 1024)} МБ."
        )

    @router.message(Command("help"))
    async def cmd_help(message: Message) -> None:
        exts = ", ".join(sorted(e.lstrip(".").upper() for e in SUPPORTED_EXTENSIONS))
        await message.answer(
            "Как пользоваться ботом:\n"
            "1. Просто пришли музыку как аудио, голосовое или файл.\n"
            "2. Подожди несколько секунд — бот соберёт MP4.\n\n"
            f"Поддерживаемые форматы: {exts}.\n"
            f"Лимит входящего файла: {config.max_input_bytes // (1024 * 1024)} МБ."
        )

    async def process_media(
        message: Message,
        file_id: str,
        file_size: int | None,
        original_name: str | None,
        default_ext: str,
        duration: int | None = None,
    ) -> None:
        if file_size and file_size > config.max_input_bytes:
            limit_mb = config.max_input_bytes // (1024 * 1024)
            await message.answer(
                f"Файл слишком большой ({file_size / (1024 * 1024):.1f} МБ). "
                f"Стандартный Telegram Bot API позволяет скачивать файлы до {limit_mb} МБ."
            )
            return

        status_msg = await message.answer("Скачиваю и конвертирую в MP4...")
        bot = message.bot
        assert bot is not None

        try:
            async with semaphore:
                with tempfile.TemporaryDirectory(prefix="tg_mp4_") as tmp_dir:
                    tmp_path = Path(tmp_dir)
                    ext = Path(original_name).suffix.lower() if original_name else ""
                    if not ext:
                        ext = default_ext

                    input_path = tmp_path / f"input{ext}"
                    stem = _sanitize_stem(original_name)
                    output_path = tmp_path / f"{stem}.mp4"

                    await bot.download(file=file_id, destination=input_path)

                    await convert_audio_to_mp4(
                        audio_path=input_path,
                        background_path=config.background_image,
                        output_path=output_path,
                        ffmpeg_path=config.ffmpeg_path,
                        background_frames_dir=config.background_frames_dir,
                    )

                    out_size = output_path.stat().st_size
                    if out_size > config.max_output_bytes:
                        out_mb = config.max_output_bytes // (1024 * 1024)
                        await status_msg.edit_text(
                            f"Готовое видео получилось слишком большим ({out_size / (1024 * 1024):.1f} МБ), "
                            f"лимит отправки Telegram — {out_mb} МБ."
                        )
                        return

                    await bot.send_chat_action(
                        chat_id=message.chat.id,
                        action=ChatAction.UPLOAD_VIDEO,
                    )

                    video_file = FSInputFile(output_path, filename=f"{stem}.mp4")
                    await message.answer_video(
                        video=video_file,
                        duration=duration,
                        supports_streaming=True,
                    )

            await status_msg.delete()
        except ConversionError:
            await status_msg.edit_text(
                "Не удалось конвертировать этот файл. Убедись, что это корректное аудио."
            )
        except Exception:
            logger.exception("Unexpected error while processing audio")
            await status_msg.edit_text(
                "Произошла ошибка при обработке файла. Попробуй ещё раз."
            )

    @router.message(F.audio)
    async def handle_audio(message: Message) -> None:
        audio = message.audio
        assert audio is not None
        fallback_name = None
        if audio.performer or audio.title:
            parts = [p for p in (audio.performer, audio.title) if p]
            fallback_name = " - ".join(parts) + ".mp3"
        await process_media(
            message=message,
            file_id=audio.file_id,
            file_size=audio.file_size,
            original_name=audio.file_name or fallback_name,
            default_ext=".mp3",
            duration=audio.duration,
        )

    @router.message(F.voice)
    async def handle_voice(message: Message) -> None:
        voice = message.voice
        assert voice is not None
        await process_media(
            message=message,
            file_id=voice.file_id,
            file_size=voice.file_size,
            original_name="voice.ogg",
            default_ext=".ogg",
            duration=voice.duration,
        )

    @router.message(F.document)
    async def handle_document(message: Message) -> None:
        if not _is_audio_document(message):
            await message.answer(
                "Это не похоже на аудиофайл. Пришли музыку в MP3, WAV, OGG, FLAC, M4A, AAC или другом аудиоформате."
            )
            return

        doc = message.document
        assert doc is not None
        await process_media(
            message=message,
            file_id=doc.file_id,
            file_size=doc.file_size,
            original_name=doc.file_name,
            default_ext=".mp3",
        )

    @router.message()
    async def handle_other(message: Message) -> None:
        await message.answer(
            "Пришли мне аудиофайл или голосовое сообщение, и я сделаю из него MP4 с фоном."
        )

    return router

