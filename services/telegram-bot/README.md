# Nivaran Telegram bot

Telegram intake bot. It does not change or redeploy the live Nivaran API.

The bot:

1. Reads a typed complaint or a voice note from Telegram
2. Converts the voice note to text with Deepgram `nova-3` + `language=multi`
3. Feeds that transcript straight to the live intake API, so the AI answers the spoken complaint
4. Asks the API follow-up questions
5. Speaks the reply with the same Deepgram voices as the website
6. Confirms the draft
7. Returns the GRV number

## Run

```bash
cd services/telegram-bot
cp .env.example .env
# put TELEGRAM_BOT_TOKEN in .env
python3 bot.py
```

The bot uses long polling, so a public webhook is not required.

## Live API

Default API: `https://dq8boqvd8dkmu.cloudfront.net`

The live intake API now returns `citizen_message`, `detected_language`, and statuses such as `WAITING_ON_DEPT`. The bot shows `citizen_message` to the citizen.

The current API channel enum is `WEB | APP | WHATSAPP`, so this bot sends `APP` until `TELEGRAM` is added.
