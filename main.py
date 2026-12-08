import os
import json
from fastapi import FastAPI, Request
from telegram import Update
from telegram.ext import Application, MessageHandler, CommandHandler, filters, ContextTypes
import google.generativeai as genai
from upstash_redis import Redis

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
WEBHOOK_URL = os.environ["WEBHOOK_URL"]  # e.g. https://your-app.vercel.app/webhook

genai.configure(api_key=GEMINI_API_KEY)
model = genai.GenerativeModel("gemini-2.0-flash")
redis = Redis.from_env()  # reads UPSTASH_REDIS_REST_URL + UPSTASH_REDIS_REST_TOKEN

HISTORY_LIMIT = 20
HISTORY_TTL_SECONDS = 60 * 60 * 24 * 7  # expire old chats after 7 days of inactivity

telegram_app = Application.builder().token(TELEGRAM_TOKEN).build()


def get_history(chat_id: int) -> list:
    raw = redis.get(f"history:{chat_id}")
    return json.loads(raw) if raw else []


def save_history(chat_id: int, history: list):
    history = history[-HISTORY_LIMIT:]
    redis.set(f"history:{chat_id}", json.dumps(history), ex=HISTORY_TTL_SECONDS)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Hi! I'm connected to Gemini. Just send me a message.\nUse /reset to clear our conversation history."
    )


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    redis.delete(f"history:{update.effective_chat.id}")
    await update.message.reply_text("Conversation cleared.")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user_text = update.message.text

    history = get_history(chat_id)
    history.append({"role": "user", "parts": [user_text]})

    try:
        chat = model.start_chat(history=history[:-1])
        response = chat.send_message(user_text)
        reply_text = response.text
    except Exception as e:
        reply_text = f"Sorry, something went wrong talking to Gemini: {e}"
        await update.message.reply_text(reply_text)
        return

    history.append({"role": "model", "parts": [reply_text]})
    save_history(chat_id, history)

    await update.message.reply_text(reply_text)


telegram_app.add_handler(CommandHandler("start", start))
telegram_app.add_handler(CommandHandler("reset", reset))
telegram_app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

app = FastAPI()


@app.on_event("startup")
async def startup():
    await telegram_app.initialize()
    await telegram_app.bot.set_webhook(url=WEBHOOK_URL)


@app.get("/")
async def health():
    return {"status": "ok"}


@app.post("/webhook")
async def webhook(request: Request):
    data = await request.json()
    update = Update.de_json(data, telegram_app.bot)
    await telegram_app.process_update(update)
    return {"ok": True}
