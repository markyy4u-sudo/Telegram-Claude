# Telegram + Claude Bot (Serverless, Vercel + Upstash Redis)

A Telegram bot that forwards messages to Claude and replies with the answer,
with per-chat conversation memory stored in Redis so it survives serverless
cold starts and restarts.

## 1. Create your Telegram bot

1. Open Telegram, search for **@BotFather**, start a chat.
2. Send `/newbot` and follow the prompts (choose a name, then a username
   ending in `bot`).
3. BotFather will give you a token like `123456789:AAFf...`. Save it — this
   is your `TELEGRAM_TOKEN`.

## 2. Get an Anthropic API key

1. Go to https://console.anthropic.com
2. Sign in, go to **API Keys**, create a new key.
3. Save it — this is your `ANTHROPIC_API_KEY`. Note: this uses paid API
   credits, separate from any Claude.ai subscription.

## 3. Create a free Redis database (Upstash)

1. Go to https://upstash.com and sign up (free tier is enough for this).
2. Create a new **Redis** database (any region close to you is fine).
3. On the database page, find the **REST API** section and copy:
   - `UPSTASH_REDIS_REST_URL`
   - `UPSTASH_REDIS_REST_TOKEN`

## 4. Get the code onto your machine

Unzip/copy this project folder, then open a terminal in it. You should see:

```
telegram-claude-bot/
├── main.py
├── requirements.txt
├── vercel.json
├── .env.example
└── README.md
```

## 5. (Optional but recommended) Test locally first

Install dependencies:

```bash
pip install -r requirements.txt
```

Create a `.env` file (copy `.env.example` and fill in real values), then
load it and run locally with a tunnel so Telegram can reach your machine:

```bash
export $(cat .env | xargs)   # loads the env vars into your shell (macOS/Linux)
uvicorn main:app --reload --port 8000
```

In another terminal, expose it publicly (e.g. with ngrok):

```bash
ngrok http 8000
```

Take the `https://xxxx.ngrok.io` URL ngrok gives you, set
`WEBHOOK_URL=https://xxxx.ngrok.io/webhook` in your `.env`, restart
`uvicorn`, and message your bot on Telegram — it should reply.

This step is optional — you can skip straight to deploying on Vercel below.

## 6. Deploy to Vercel

1. Install the Vercel CLI if you don't have it:
   ```bash
   npm install -g vercel
   ```
2. From inside the project folder, run:
   ```bash
   vercel
   ```
   Follow the prompts (link/create a project, accept defaults).
3. Add your environment variables to the Vercel project. Either via the
   dashboard (Project → Settings → Environment Variables) or CLI:
   ```bash
   vercel env add TELEGRAM_TOKEN
   vercel env add ANTHROPIC_API_KEY
   vercel env add UPSTASH_REDIS_REST_URL
   vercel env add UPSTASH_REDIS_REST_TOKEN
   ```
   For `WEBHOOK_URL`, you need your Vercel URL first — deploy once, note
   the URL Vercel gives you (e.g. `https://telegram-claude-bot.vercel.app`),
   then add:
   ```bash
   vercel env add WEBHOOK_URL
   # enter: https://telegram-claude-bot.vercel.app/webhook
   ```
4. Redeploy so the env vars take effect:
   ```bash
   vercel --prod
   ```

On startup, the app automatically registers itself as the webhook with
Telegram (via `set_webhook`), so there's no separate manual step — as long
as `WEBHOOK_URL` is set correctly and the app has started at least once
since you set it.

## 7. Test it

Open Telegram, find your bot by the username you gave BotFather, send
`/start`, then send any message. You should get a Claude-generated reply.

Send `/reset` any time to clear that chat's conversation history.

## How it works

- Telegram sends an HTTP POST to `/webhook` every time someone messages
  your bot (instead of your code constantly polling Telegram for updates —
  this is what makes it serverless-friendly).
- Each incoming message is appended to that chat's history, stored in
  Upstash Redis (so it's not lost when the serverless function shuts down
  between messages).
- The full history is sent to Claude, and the reply is both sent back to
  the user and saved back to Redis.
- Histories auto-expire after 7 days of inactivity (configurable via
  `HISTORY_TTL_SECONDS` in `main.py`).

## Costs

- **Vercel**: free tier is generally enough for personal bot traffic.
- **Upstash**: free tier includes a daily request allowance, plenty for
  personal use.
- **Anthropic API**: pay-per-use, billed by tokens. Check current pricing
  at https://docs.claude.com

## Troubleshooting

- **Bot doesn't respond at all**: check Vercel's function logs (Vercel
  dashboard → your project → Logs) for errors, and confirm `WEBHOOK_URL`
  exactly matches your deployed URL + `/webhook`.
- **"Unauthorized" from Telegram**: double check `TELEGRAM_TOKEN` has no
  extra spaces/quotes.
- **Conversation doesn't persist / always starts fresh**: check your
  Upstash REST URL/token are correct and that the database region is
  active.
- **Want to change the model**: edit the `model="claude-sonnet-4-6"` line
  in `main.py`.
