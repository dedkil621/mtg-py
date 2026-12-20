import asyncio
import logging
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery, Update
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("sonya-pet")

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()
BASE_URL = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")
DB_PATH = os.getenv("DB_PATH", "/tmp/sonya_pet.sqlite3")
WEBHOOK_PATH = "/telegram/webhook"

bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML)) if BOT_TOKEN else None
dp = Dispatcher()
app = FastAPI(title="SONYA PET")


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with closing(db()) as conn:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS pets (
            user_id INTEGER PRIMARY KEY,
            pet_name TEXT NOT NULL DEFAULT 'Соня',
            level INTEGER NOT NULL DEFAULT 1,
            xp INTEGER NOT NULL DEFAULT 0,
            hunger INTEGER NOT NULL DEFAULT 25,
            happiness INTEGER NOT NULL DEFAULT 80,
            energy INTEGER NOT NULL DEFAULT 80,
            coins INTEGER NOT NULL DEFAULT 20
        )
        """)
        conn.commit()


def get_pet(user_id: int):
    with closing(db()) as conn:
        row = conn.execute("SELECT * FROM pets WHERE user_id=?", (user_id,)).fetchone()
        if row is None:
            conn.execute("INSERT INTO pets(user_id) VALUES(?)", (user_id,))
            conn.commit()
            row = conn.execute("SELECT * FROM pets WHERE user_id=?", (user_id,)).fetchone()
        return dict(row)


def update_pet(user_id: int, **values):
    allowed = {"pet_name", "level", "xp", "hunger", "happiness", "energy", "coins"}
    values = {k: max(0, min(100, v)) if k in {"hunger", "happiness", "energy"} else v
              for k, v in values.items() if k in allowed}
    if not values:
        return
    assignments = ", ".join(f"{key}=?" for key in values)
    with closing(db()) as conn:
        conn.execute(f"UPDATE pets SET {assignments} WHERE user_id=?",
                     (*values.values(), user_id))
        conn.commit()


def pet_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🍎 Покормить", callback_data="feed"),
         InlineKeyboardButton(text="🎾 Поиграть", callback_data="play")],
        [InlineKeyboardButton(text="😴 Уложить спать", callback_data="sleep"),
         InlineKeyboardButton(text="📊 Состояние", callback_data="status")]
    ])


def pet_text(p):
    return (
        f"🐾 <b>{p['pet_name']} — твой питомец</b>\n"
        f"⭐ Уровень: {p['level']} · Опыт: {p['xp']}\n"
        f"🍎 Сытость: {p['hunger']}/100\n"
        f"💖 Настроение: {p['happiness']}/100\n"
        f"⚡ Энергия: {p['energy']}/100\n"
        f"🪙 Монеты: {p['coins']}\n\n"
        "Заботься о Соне каждый день!"
    )


@dp.message(CommandStart())
async def start(message: Message):
    p = get_pet(message.from_user.id)
    await message.answer(
        "Привет! Я <b>SONYA PET</b> 🐾\n\n"
        "Это твой виртуальный питомец. Корми его, играй с ним и помогай ему отдыхать!\n\n"
        + pet_text(p),
        reply_markup=pet_keyboard()
    )


@dp.message(Command("pet"))
async def pet_command(message: Message):
    await message.answer(pet_text(get_pet(message.from_user.id)), reply_markup=pet_keyboard())


@dp.message(Command("help"))
async def help_command(message: Message):
    await message.answer(
        "<b>Команды SONYA PET</b>\n/start — начать\n/pet — состояние питомца\n/help — помощь",
        reply_markup=pet_keyboard()
    )


@dp.callback_query(F.data.in_({"feed", "play", "sleep", "status"}))
async def pet_action(call: CallbackQuery):
    p = get_pet(call.from_user.id)
    if call.data == "feed":
        if p["coins"] < 3:
            await call.answer("Не хватает монет на еду.", show_alert=True)
            return
        update_pet(call.from_user.id, hunger=p["hunger"] + 25,
                   happiness=p["happiness"] + 3, coins=p["coins"] - 3,
                   xp=p["xp"] + 2)
        answer = "🍎 Соня поела и стала чуточку счастливее!"
    elif call.data == "play":
        if p["energy"] < 10:
            await call.answer("Соня устала. Дай ей отдохнуть.", show_alert=True)
            return
        update_pet(call.from_user.id, happiness=p["happiness"] + 15,
                   energy=p["energy"] - 10, hunger=p["hunger"] - 5,
                   coins=p["coins"] + 2, xp=p["xp"] + 5)
        answer = "🎾 Вы отлично поиграли! Соня получила опыт и 2 монеты."
    elif call.data == "sleep":
        update_pet(call.from_user.id, energy=p["energy"] + 30,
                   happiness=p["happiness"] + 2, xp=p["xp"] + 1)
        answer = "😴 Соня отдохнула и восстановила энергию."
    else:
        answer = "📊 Вот как сейчас чувствует себя Соня."
    new_pet = get_pet(call.from_user.id)
    await call.answer()
    await call.message.edit_text(answer + "\n\n" + pet_text(new_pet), reply_markup=pet_keyboard())


@app.get("/")
async def home():
    return {"app": "SONYA PET", "status": "ok"}


@app.get("/healthz")
async def health():
    return {"status": "ok", "bot_token_configured": bool(BOT_TOKEN)}


@app.post(WEBHOOK_PATH)
async def telegram_webhook(request: Request):
    if not bot:
        raise HTTPException(status_code=503, detail="BOT_TOKEN is not configured")
    if WEBHOOK_SECRET and request.headers.get("X-Telegram-Bot-Api-Secret-Token") != WEBHOOK_SECRET:
        raise HTTPException(status_code=403, detail="Forbidden")
    try:
        update = Update.model_validate(await request.json(), context={"bot": bot})
        await dp.feed_update(bot, update)
    except Exception:
        log.exception("Webhook update failed")
        raise HTTPException(status_code=400, detail="Bad update")
    return JSONResponse({"ok": True})


@app.on_event("startup")
async def on_startup():
    init_db()
    if bot and BASE_URL:
        await bot.set_webhook(
            BASE_URL + WEBHOOK_PATH,
            secret_token=WEBHOOK_SECRET or None,
            drop_pending_updates=False
        )
        log.info("SONYA PET webhook configured")
    elif not BOT_TOKEN:
        log.warning("BOT_TOKEN is missing; add it in Render environment variables")


@app.on_event("shutdown")
async def on_shutdown():
    if bot:
        await bot.session.close()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=int(os.getenv("PORT", "10000")))
