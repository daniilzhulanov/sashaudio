# Telegram Audio-to-MP4 Bot

Telegram-бот на `aiogram 3` + `FFmpeg`: принимает музыку (`MP3`, `WAV`, `OGG`, `FLAC`, `M4A`, `AAC`, `OPUS`, голосовые сообщения и аудио-документы) и конвертирует её в `MP4`-видео со статичным фоном (`assets/background.jpg`).

## Возможности

- Принимает обычные аудиофайлы, голосовые сообщения и аудиофайлы, отправленные как документ.
- Кодирует видео с `-framerate 1 -tune stillimage -movflags +faststart` — конвертация проходит быстро и с минимальной нагрузкой на CPU, а видео сразу воспроизводится в Telegram.
- Ограничивает число одновременных конвертаций (`MAX_CONCURRENT_JOBS`), чтобы не перегрузить сервер.
- Автоматически удаляет временные файлы после отправки результата.
- Поддерживает опциональный HTTP healthcheck на `PORT` для PaaS-хостингов (Render, Koyeb, Railway и др.).

## Подготовка

1. Создай бота в [@BotFather](https://t.me/BotFather) и получи `BOT_TOKEN`.
2. Скопируй `.env.example` в `.env` и впиши токен:
   ```bash
   cp .env.example .env
   ```

## Запуск в Docker (рекомендуется для хостинга)

`Dockerfile` уже включает Python 3.12 и `ffmpeg`.

```bash
docker compose up -d --build
```

## Деплой на PaaS (Railway / Render / Koyeb / Amvera)

1. Залей репозиторий на GitHub (файл `.env` уже добавлен в `.gitignore` и не попадёт в репозиторий).
2. Подключи репозиторий на выбранном хостинге как **Docker**-проект (используется `Dockerfile`).
3. Добавь переменную окружения `BOT_TOKEN` в настройках сервиса.

## Локальный запуск (без Docker)

Требуется Python 3.11+ и установленный `ffmpeg` в `PATH`.

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## Загрузка на GitHub

```bash
git init
git add .
git commit -m "Initial commit: Telegram audio to MP4 bot"
git branch -M main
git remote add origin https://github.com/<username>/<repo>.git
git push -u origin main
```

