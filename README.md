# EchoLaterBot

EchoLaterBot is a Telegram reminder bot that sends your messages back after a random delay.

The bot is live on Telegram at `@EchoLaterBot`.
Open it directly: [https://t.me/EchoLaterBot](https://t.me/EchoLaterBot)

## Features

- Supports text, photo, audio, video, voice, video note, sticker, GIF, document, and location messages.
- Random reminder delay between 1 and 48 hours, or pick 1 or 7 days.
- Reminder actions: cancel, snooze (random delay, 1 day, or 7 days), or mark as done.
- `/reset` command to remove all pending reminders for a user.
- Start links: `https://t.me/EchoLaterBot?start=s_<chat>_<message>` sets a reminder with a link to a supergroup message. `<chat>` is the supergroup ID without its `-100` prefix.

## Local Setup

1. Create and activate a virtual environment:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Create a `.env` file in the project root:
   ```env
   BOT_TOKEN=your_bot_token_here
   ```

4. Start the bot:
   ```bash
   python reminder_bot.py
   ```

## Configuration

- `BOT_TOKEN` (required): the bot token.
- `DATA_DIR`: folder for `reminders.db`. The default is the current folder; the Docker image uses `/app/data`. Mount a volume there to keep reminders across deploys.

Run the tests with `python -m unittest`.

## Deployment

See `DEPLOY.md` for VPS deployment instructions.
