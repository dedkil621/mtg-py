# SONYA PET 🐾

Telegram-виртуальный питомец на Python, aiogram 3 и FastAPI. Работает через Telegram webhook на Render.

## Возможности первой версии
- создание питомца при первом запуске;
- просмотр состояния и уровня;
- кормление, игры и отдых;
- опыт и монеты;
- команды `/start`, `/pet`, `/help`.

## Переменные окружения
- `BOT_TOKEN` — токен Telegram-бота (добавить в Render Environment; не публиковать в GitHub);
- `WEBHOOK_SECRET` — необязательный секрет webhook;
- `DB_PATH` — путь к SQLite (по умолчанию `/tmp/sonya_pet.sqlite3`).

## Локальный запуск

```bash
pip install -r requirements.txt
export BOT_TOKEN="ваш_токен"
python main.py
```

Для локального запуска webhook также нужен публичный HTTPS URL в `RENDER_EXTERNAL_URL`; для локальной разработки удобнее использовать туннель.

## Render
- Runtime: Python
- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn main:app --host 0.0.0.0 --port $PORT`
- Health check: `/healthz`

Важно: SQLite в `/tmp` на бесплатном Render не является постоянным хранилищем. После перезапуска данные питомцев могут сброситься. Для постоянного сохранения нужно подключить постоянное хранилище или завершить интеграцию с Supabase.
