import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiohttp import web

from bot.config import load_config
from bot.converter import check_ffmpeg_available
from bot.handlers import create_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


async def _start_health_server(port: int) -> web.AppRunner:
    app = web.Application()

    async def health(_request: web.Request) -> web.Response:
        return web.Response(text="OK")

    app.router.add_get("/", health)
    app.router.add_get("/health", health)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host="0.0.0.0", port=port)
    await site.start()
    logger.info("Healthcheck server listening on 0.0.0.0:%s", port)
    return runner


async def main() -> None:
    config = load_config()

    if not await check_ffmpeg_available(config.ffmpeg_path):
        raise RuntimeError(
            f"FFmpeg binary not found or not executable: '{config.ffmpeg_path}'. "
            "Install FFmpeg or set FFMPEG_PATH."
        )

    semaphore = asyncio.Semaphore(config.max_concurrent_jobs)
    bot = Bot(token=config.bot_token)
    dp = Dispatcher()
    dp.include_router(create_router(config, semaphore))

    health_runner: web.AppRunner | None = None
    if config.port is not None:
        health_runner = await _start_health_server(config.port)

    logger.info("Bot started. Background image: %s", config.background_image)
    try:
        await dp.start_polling(bot)
    finally:
        if health_runner is not None:
            await health_runner.cleanup()
        await bot.session.close()

