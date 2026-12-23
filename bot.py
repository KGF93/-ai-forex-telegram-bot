
import os
import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, HTTPException
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

TOKEN = os.environ["BOT_TOKEN"]
BASE_URL = os.environ["RENDER_EXTERNAL_URL"]
SECRET = os.environ["WEBHOOK_SECRET"]
API_KEY = os.environ["TWELVE_DATA_API_KEY"]

PAIRS = {
    "EUR/USD": "EUR/USD",
    "GBP/USD": "GBP/USD",
    "XAU/USD": "XAU/USD",
}

bot = Application.builder().token(TOKEN).build()


async def get_signal(symbol):
    url = "https://api.twelvedata.com/time_series"

    params = {
        "symbol": symbol,
        "interval": "1h",
        "outputsize": 50,
        "apikey": API_KEY,
    }

    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get(url, params=params)
        response.raise_for_status()
        data = response.json()

    if "values" not in data:
        logger.warning("Market data unavailable for %s: %s", symbol, data)
        return None

    values = data["values"]
    if len(values) < 30:
        return None

    closes = [float(item["close"]) for item in reversed(values)]
    current = closes[-1]

    ema_fast = sum(closes[-12:]) / 12
    ema_slow = sum(closes[-26:]) / 26

    changes = [
        closes[i] - closes[i - 1]
        for i in range(1, len(closes))
    ]

    gains = [max(change, 0) for change in changes[-14:]]
    losses = [abs(min(change, 0)) for change in changes[-14:]]

    avg_gain = sum(gains) / 14
    avg_loss = sum(losses) / 14

    if avg_loss == 0:
        rsi = 100
    else:
        rsi = 100 - (100 / (1 + avg_gain / avg_loss))

    if ema_fast > ema_slow and rsi > 55:
        direction = "BUY"
    elif ema_fast < ema_slow and rsi < 45:
        direction = "SELL"
    else:
        return {
            "symbol": symbol,
            "direction": "NO SIGNAL",
            "price": current,
        }

    distance = current * 0.005

    if direction == "BUY":
        sl = current - distance
        tp = current + (distance * 2)
    else:
        sl = current + distance
        tp = current - (distance * 2)

    return {
        "symbol": symbol,
        "direction": direction,
        "price": current,
        "sl": sl,
        "tp": tp,
        "rsi": rsi,
    }


async def make_signals():
    messages = ["📊 FOREX DEMO SIGNALS\n"]

    for name, symbol in PAIRS.items():
        try:
            result = await get_signal(symbol)

            if result is None:
                messages.append(f"{name}: Data unavailable")
                continue

            direction = result["direction"]

            if direction == "NO SIGNAL":
                messages.append(
                    f"\n{name}\nNo clear signal\n"
                    f"Price: {result['price']}"
                )
            else:
                messages.append(
                    f"\n{name}\n"
                    f"Signal: {direction}\n"
                    f"Entry: {result['price']:.5f}\n"
                    f"Stop Loss: {result['sl']:.5f}\n"
                    f"Take Profit: {result['tp']:.5f}\n"
                    f"RSI: {result['rsi']:.2f}"
                )

        except Exception:
            logger.exception("Signal error for %s", symbol)
            messages.append(f"\n{name}: Data error")

    messages.append(
        "\n\n⚠️ DEMO ONLY - Not financial advice."
        "\nNo real trades are placed."
    )

    return "\n".join(messages)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Welcome to AI Forex Demo Bot!\n\n"
        "/signals - Get demo signals\n"
        "/pairs - Forex pairs\n"
        "/status - Bot status"
    )


async def signals(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Checking market data. Please wait..."
    )
    message = await make_signals()
    await update.message.reply_text(message)


async def pairs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "EUR/USD\nGBP/USD\nXAU/USD"
    )


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Bot is running!\nAccount: DEMO\nTrading: OFF"
    )


async def hourly_signals(context: ContextTypes.DEFAULT_TYPE):
    message = await make_signals()

    for chat_id in context.application.bot_data.get("subscribers", set()):
        try:
            await context.bot.send_message(
                chat_id=chat_id,
                text=message
            )
        except Exception:
            logger.exception("Hourly message failed for %s", chat_id)


async def subscribe(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    subscribers = context.application.bot_data.setdefault(
        "subscribers", set()
    )
    subscribers.add(chat_id)

    await update.message.reply_text(
        "Hourly demo signals enabled. Use /stop to unsubscribe."
    )


async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    subscribers = context.application.bot_data.setdefault(
        "subscribers", set()
    )
    subscribers.discard(update.effective_chat.id)

    await update.message.reply_text(
        "Hourly signals disabled."
    )


bot.add_handler(CommandHandler("start", start))
bot.add_handler(CommandHandler("signals", signals))
bot.add_handler(CommandHandler("pairs", pairs))
bot.add_handler(CommandHandler("status", status))
bot.add_handler(CommandHandler("subscribe", subscribe))
bot.add_handler(CommandHandler("stop", stop))


@asynccontextmanager
async def lifespan(app: FastAPI):
    await bot.initialize()
    await bot.start()

    bot.job_queue.run_repeating(
        hourly_signals,
        interval=3600,
        first=3600,
    )

    await bot.bot.set_webhook(
        url=f"{BASE_URL}/telegram",
        secret_token=SECRET,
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
    
