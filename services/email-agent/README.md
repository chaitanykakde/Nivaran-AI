# Nivaran email agent

Takes complaints by email and replies in the same thread until the complaint is complete.

1. Reads new mail sent to `EMAIL_INTAKE_ADDRESS` (by default `name+nivaran@gmail.com`, which reaches the `name@gmail.com` inbox)
2. Sends the text to the Nivaran intake API, without quoted text or signatures
3. Replies with the next question, such as the taluka or a landmark. A Google Maps link and up to 3 photos are also accepted
4. Sends a summary, and submits only after the citizen replies YES
5. Replies with the GRV number and the tracking link

Replies are in Hindi, Marathi, or English, matching the citizen.

## Setup

1. Turn on 2-Step Verification for the Gmail account, then create an App password at https://myaccount.google.com/apppasswords
2. Copy `.env.example` to `.env` and fill in `EMAIL_ADDRESS` and `EMAIL_APP_PASSWORD`
3. Check the login. This reads and sends nothing: `python3 agent.py --check`
4. Start it: `python3 agent.py`

Test from a different email account. Mail from the agent's own address is ignored. Run only one copy at a time.

## Safety

- Other mail in the inbox is not downloaded or answered. Only its address lines are checked. The mailbox is opened read-only.
- Mail that arrived before the first run is left alone.
- Auto-replies, newsletters, bounces, and senders that Gmail could not verify get no answer. One sender gets at most 15 replies a day.
- Tokens stay in memory. `state.json` holds the mailbox position, hashed thread IDs, and GRV numbers.
- After a restart or an expired draft, the complaint is rebuilt from the email thread, and the summary is sent again before submitting.
- The API's spam limit is per IP address, so an agent on the same server as the Telegram bot shares that limit with it.

## Tests

`python3 -m unittest test_agent`
