import os
import json
from fastapi import FastAPI, Request
from telegram import Update
from telegram.ext import Application, MessageHandler, CommandHandler, filters, ContextTypes
import anthropic
from upstash_redis import Redis

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
ANTHROPIC_API_KEY = os.environ["ANTHROPIC_API_KEY"]
WEBHOOK_URL = os.environ["WEBHOOK_URL"]  # e.g. https://your-app.vercel.app/webhook

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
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
        "Hi! I'm connected to Claude. Just send me a message.\nUse /reset to clear our conversation history."
    )


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    redis.delete(f"history:{update.effective_chat.id}")
    await update.message.reply_text("Conversation cleared.")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user_text = update.message.text

    history = get_history(chat_id)
    history.append({"role": "user", "content": user_text})

    try:
        response = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1024,
            messages=history,
        )
        reply_text = response.content[0].text
    except Exception as e:
        reply_text = f"Sorry, something went wrong talking to Claude: {e}"
        await update.message.reply_text(reply_text)
        return

    history.append({"role": "assistant", "content": reply_text})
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
