
import os
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, HTTPException
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

TOKEN = os.environ["BOT_TOKEN"]
BASE_URL = os.environ["RENDER_EXTERNAL_URL"]
SECRET = os.environ["WEBHOOK_SECRET"]

bot = Application.builder().token(TOKEN).build()


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Welcome to AI Forex Demo Bot!\n\n"
        "/signals - Demo signals\n"
        "/pairs - Forex pairs\n"
        "/status - Bot status"
    )


async def signals(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Forex Demo Mode\n"
        "Live market data is not connected yet.\n"
        "No real trading is enabled."
    )


async def pairs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "EUR/USD\nGBP/USD\nXAU/USD"
    )


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Bot is running!\nAccount: DEMO\nTrading: OFF"
    )


bot.add_handler(CommandHandler("start", start))
bot.add_handler(CommandHandler("signals", signals))
bot.add_handler(CommandHandler("pairs", pairs))
bot.add_handler(CommandHandler("status", status))


@asynccontextmanager
async def lifespan(app: FastAPI):
    await bot.initialize()
    await bot.start()
    await bot.bot.set_webhook(
        url=f"{BASE_URL}/telegram",
        secret_token=SECRET
    )
    yield
    await bot.bot.delete_webhook()
    await bot.stop()
    await bot.shutdown()


app = FastAPI(lifespan=lifespan)


@app.get("/")
async def home():
    return {"status": "Forex Demo Bot is running"}


@app.post("/telegram")
async def telegram_webhook(request: Request):
    if request.headers.get(
        "X-Telegram-Bot-Api-Secret-Token"
    ) != SECRET:
        raise HTTPException(status_code=403)

    data = await request.json()
    update = Update.de_json(data, bot.bot)
    await bot.process_update(update)

    return {"ok": True}
