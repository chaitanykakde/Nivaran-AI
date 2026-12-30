# Nivaran Telegram bot

Telegram intake bot. It does not change or redeploy the live Nivaran API.

The bot:

1. Starts a voice conversation on `/start`, in Hindi unless the citizen picks Marathi or English
2. Speaks the same welcome as the app, then asks the citizen to talk
3. Converts each voice note to text through the Nivaran speech API and discards the recording
4. Sends that transcript to `POST /api/intake/chat/stream`, the same intake stream as the app
5. Shows the reply text at once, then sends it as a voice note with the woman voices Priya, Anjali, or Sneha
6. Explains the mic button once per chat, and accepts a location pin or photo when the agent asks. Each step is asked in one message, and the location button goes away once the pin is shared or the step is over
7. Confirms the draft and returns the GRV number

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

The adapter supplies `TELEGRAM` automatically. Deploy the source-channel API migration before restarting this adapter.
