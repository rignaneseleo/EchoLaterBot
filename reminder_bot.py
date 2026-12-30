"""
A Telegram bot that echoes messages back to users after a random delay.
It uses SQLite to store reminders and allows users to delete all their memos.
Supports text, photo, audio, video, voice, video note, sticker, animated GIF, document, and location messages.
"""

import logging
import random
import re
import sqlite3
import os
import time
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import BadRequest, Forbidden, TelegramError
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
    ContextTypes,
    Defaults,
)
from dotenv import load_dotenv
import aiohttp
import json

# Enable logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

load_dotenv()  # This loads the variables from .env
BOT_TOKEN = os.getenv("BOT_TOKEN")

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN not found in environment variables")

DB_PATH = os.path.join(os.getenv("DATA_DIR") or ".", "reminders.db")
DELIVERY_INTERVAL = 60  # seconds between checks for due reminders
DAY = 86400  # seconds


def setup_database():
    """
    Set up the SQLite database for storing reminders.

    due_at is the Unix time of the next delivery. It is NULL once the reminder is
    delivered; the row stays until "Done" so that the user can snooze it.
    """
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        """CREATE TABLE IF NOT EXISTS reminders
                 (user_id INTEGER, message_type TEXT, content TEXT, scheduled_time REAL, message_id INTEGER, initial_message_ids TEXT, due_at REAL)"""
    )
    columns = [row[1] for row in c.execute("PRAGMA table_info(reminders)")]
    if "due_at" not in columns:
        c.execute("ALTER TABLE reminders ADD COLUMN due_at REAL")
    conn.commit()
    conn.close()


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle different types of messages (text, photo, audio, video, voice, video_note, sticker, animation, document, location)
    and store them in the database.
    """
    if update.message.text:
        message_type = "text"
        content = update.message.text
    elif update.message.photo:
        message_type = "photo"
        content = update.message.photo[-1].file_id
    elif update.message.audio:
        message_type = "audio"
        content = update.message.audio.file_id
    elif update.message.voice:
        message_type = "voice"
        content = update.message.voice.file_id
    elif update.message.video:
        message_type = "video"
        content = update.message.video.file_id
    elif update.message.video_note:
        message_type = "video_note"
        content = update.message.video_note.file_id
    elif update.message.sticker:
        message_type = "sticker"
        content = update.message.sticker.file_id
    elif update.message.animation:
        message_type = "animation"
        content = update.message.animation.file_id
    elif update.message.document:
        message_type = "document"
        content = update.message.document.file_id
    elif update.message.location:
        message_type = "location"
        content = (
            f"{update.message.location.latitude},{update.message.location.longitude}"
        )
    else:
        await update.message.reply_text("Sorry, I can't handle this type of message.")
        return

    await create_reminder(update, message_type, content, event=message_type)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Greet the user, or set a reminder about the message a start link points to."""
    link = message_link(context.args[0]) if context.args else None
    if link:
        if not await show_pending_link(update, link):
            await create_reminder(update, "link", link, event="start_link")
        # The chat shows only a bare "/start", which says nothing to the user
        try:
            await update.message.delete()
        except TelegramError as e:
            logger.warning(f"Could not delete the start message: {e}")
    else:
        await update.message.reply_text(
            "Send me anything and I'll send it back to you later ✨"
        )


def message_link(payload: str) -> str | None:
    """
    Turn a start payload "s_<chat>_<message>" into a link to that group message.
    <chat> is the supergroup ID without its -100 prefix.
    """
    match = re.fullmatch(r"s_([0-9]{1,16})_([0-9]{1,16})", payload)
    return f"https://t.me/c/{match[1]}/{match[2]}" if match else None


def confirmation_text(message_type: str, content: str, when: str = "later") -> str:
    """Text of the confirmation message, which stays in the chat until delivery."""
    # A start link shows up in the chat as a bare "/start", so spell out the target
    if message_type == "link":
        return f"I'll remind you about this message {when} ✨\n{content}"
    return f"I'll remind you about this {when} ✨"


def confirmation_keyboard(message_id: int) -> InlineKeyboardMarkup:
    """Buttons to pick the time of a pending reminder, or cancel it."""
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "🎲 Random", callback_data=f"set_{message_id}_random"
                ),
                InlineKeyboardButton("+1d", callback_data=f"set_{message_id}_{DAY}"),
                InlineKeyboardButton(
                    "+7d", callback_data=f"set_{message_id}_{7 * DAY}"
                ),
            ],
            [
                InlineKeyboardButton(
                    "Cancel Reminder", callback_data=f"cancel_{message_id}"
                )
            ],
        ]
    )


async def show_pending_link(update: Update, link: str) -> bool:
    """If the user already has a pending reminder for this link, show that one."""
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute(
        "SELECT rowid, message_id FROM reminders WHERE user_id = ?"
        " AND message_type = 'link' AND content = ? AND due_at IS NOT NULL",
        (update.effective_user.id, link),
    ).fetchone()
    conn.close()
    if row is None:
        return False

    rowid, message_id = row
    sent = await update.message.reply_text(
        f"You already have a reminder for this message ✨\n{link}",
        reply_markup=confirmation_keyboard(message_id),
    )
    # Remove this message too when the reminder is delivered
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "UPDATE reminders SET initial_message_ids ="
        " json_insert(initial_message_ids, '$[#]', ?) WHERE rowid = ?",
        (sent.message_id, rowid),
    )
    conn.commit()
    conn.close()
    return True


async def create_reminder(
    update: Update,
    message_type: str,
    content: str,
    event: str,
) -> None:
    """Confirm, store and schedule a reminder with a random delay."""
    user_id = update.effective_user.id
    message_id = update.message.message_id
    delay_seconds = random.randint(3600, 172800)  # Random delay between 1h and 48h

    # Track the event with Simple Analytics
    # Track the event with Simple Analytics server-side
    async with aiohttp.ClientSession() as session:
        await session.post(
            "https://queue.simpleanalyticscdn.com/events",
            json={
                "type": "event",
                "event": event,
                "hostname": "echolaterbot.com",
                "ua": "TelegramBot/1.0 (+https://echolaterbot.com/)",
                "unique": str(user_id),
                "data": {
                    "user_id": user_id,
                    "message_id": message_id,
                },
            },
            headers={
                "Content-Type": "application/json",
                "User-Agent": "TelegramBot/1.0 (+https://echolaterbot.com/)",
            },
        )

    # Send the initial message and get its message_id
    initial_message = await update.message.reply_text(
        confirmation_text(message_type, content),
        reply_to_message_id=None if message_type == "link" else message_id,
        reply_markup=confirmation_keyboard(message_id),
    )
    initial_message_ids = [initial_message.message_id]

    # Store the message in the database
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "INSERT INTO reminders (user_id, message_type, content, message_id,"
        " initial_message_ids, due_at) VALUES (?, ?, ?, ?, ?, ?)",
        (
            user_id,
            message_type,
            content,
            message_id,
            json.dumps(initial_message_ids),
            time.time() + delay_seconds,
        ),
    )
    conn.commit()
    conn.close()


def set_due_at(rowid: int, old: float | None, new: float | None) -> bool:
    """Change a reminder's due time, unless it changed or was deleted meanwhile."""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "UPDATE reminders SET due_at = ? WHERE rowid = ? AND due_at IS ?",
        (new, rowid, old),
    )
    conn.commit()
    conn.close()
    return c.rowcount == 1


def delete_undelivered(rowid: int) -> None:
    """Delete a claimed reminder that Telegram refused to deliver."""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM reminders WHERE rowid = ? AND due_at IS NULL", (rowid,))
    conn.commit()
    conn.close()


async def deliver_due_reminders(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send every reminder that is due, including those missed while offline."""
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT rowid, due_at, user_id, message_type, content, message_id,"
        " initial_message_ids FROM reminders WHERE due_at <= ? ORDER BY due_at",
        (time.time(),),
    ).fetchall()
    conn.close()

    for rowid, due_at, *reminder, initial_message_ids in rows:
        # Claim it first, so that two instances (during a deploy) don't both send it
        if not set_due_at(rowid, due_at, None):
            continue
        try:
            await send_reminder(context, *reminder, json.loads(initial_message_ids))
        except (BadRequest, Forbidden) as e:
            logger.error(f"Dropped reminder {rowid}: {e}")
            delete_undelivered(rowid)
        except TelegramError as e:
            logger.warning(f"Will retry reminder {rowid}: {e}")
            set_due_at(rowid, None, due_at)


async def send_reminder(
    context: ContextTypes.DEFAULT_TYPE,
    user_id: int,
    message_type: str,
    content: str,
    message_id: int,
    initial_message_ids: list[int],
) -> None:
    """Send a reminder to the user."""

    keyboard = [
        [
            InlineKeyboardButton(
                "💤 Snooze", callback_data=f"snooze_{message_id}_random"
            ),
            InlineKeyboardButton("+1d", callback_data=f"snooze_{message_id}_{DAY}"),
            InlineKeyboardButton("+7d", callback_data=f"snooze_{message_id}_{7 * DAY}"),
        ],
        [InlineKeyboardButton("✅ Done", callback_data=f"done_{message_id}")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    if message_type == "text":
        await context.bot.send_message(
            user_id, content, reply_to_message_id=message_id, reply_markup=reply_markup
        )
    elif message_type == "link":
        await context.bot.send_message(
            user_id, f"Here's your reminder ✨\n{content}", reply_markup=reply_markup
        )
    elif message_type == "photo":
        await context.bot.send_photo(
            user_id, content, reply_to_message_id=message_id, reply_markup=reply_markup
        )
    elif message_type == "audio":
        await context.bot.send_audio(
            user_id, content, reply_to_message_id=message_id, reply_markup=reply_markup
        )
    elif message_type == "voice":
        await context.bot.send_voice(
            user_id, content, reply_to_message_id=message_id, reply_markup=reply_markup
        )
    elif message_type == "video":
        await context.bot.send_video(
            user_id, content, reply_to_message_id=message_id, reply_markup=reply_markup
        )
    elif message_type == "video_note":
        await context.bot.send_video_note(
            user_id, content, reply_to_message_id=message_id, reply_markup=reply_markup
        )
    elif message_type == "sticker":
        await context.bot.send_sticker(
            user_id, content, reply_to_message_id=message_id, reply_markup=reply_markup
        )
    elif message_type == "animation":
        await context.bot.send_animation(
            user_id, content, reply_to_message_id=message_id, reply_markup=reply_markup
        )
    elif message_type == "document":
        await context.bot.send_document(
            user_id, content, reply_to_message_id=message_id, reply_markup=reply_markup
        )
    elif message_type == "location":
        latitude, longitude = map(float, content.split(","))
        await context.bot.send_location(
            user_id,
            latitude,
            longitude,
            reply_to_message_id=message_id,
            reply_markup=reply_markup,
        )

    # Delete the initial messages
    for initial_message_id in initial_message_ids:
        try:
            await context.bot.delete_message(
                chat_id=user_id, message_id=initial_message_id
            )
        except TelegramError:
            # Telegram refuses to delete messages older than 48 hours, so at least
            # remove the buttons, which no longer apply
            try:
                await context.bot.edit_message_reply_markup(
                    chat_id=user_id, message_id=initial_message_id
                )
            except TelegramError as e:
                logger.warning(f"Could not clean up a confirmation: {e}")


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Delete all reminders for the user."""
    user_id = update.effective_user.id

    # Remove all reminders for this user from the database
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM reminders WHERE user_id = ?", (user_id,))
    deleted_count = c.rowcount
    conn.commit()
    conn.close()

    if deleted_count > 0:
        await update.message.reply_text(f"All your reminders have been deleted!")
    else:
        await update.message.reply_text("You don't have any reminders to delete.")


async def cancel_reminder(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Cancel a specific reminder."""
    query = update.callback_query
    await query.answer()

    user_id = update.effective_user.id
    message_id = int(query.data.split("_")[1])

    # Remove the reminder from the database
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    try:
        c.execute(
            "DELETE FROM reminders WHERE user_id = ? AND message_id = ?",
            (user_id, message_id),
        )
        deleted_count = c.rowcount
        conn.commit()

        if deleted_count > 0:
            await query.edit_message_text("Reminder cancelled successfully!")
        else:
            await query.edit_message_text(
                "This reminder has already been sent or cancelled."
            )
    finally:
        conn.close()


async def set_reminder_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Change the time of a pending reminder from its confirmation message."""
    query = update.callback_query
    user_id = update.effective_user.id
    _, message_id, value = query.data.split("_")
    if value == "random":
        delay, when = random.randint(3600, 172800), "later"  # 1h to 48h
    else:
        delay = int(value)
        days = delay // DAY
        when = f"in {days} day{'s' if days > 1 else ''}"

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "UPDATE reminders SET due_at = ?"
        " WHERE user_id = ? AND message_id = ? AND due_at IS NOT NULL",
        (time.time() + delay, user_id, int(message_id)),
    )
    conn.commit()
    row = c.execute(
        "SELECT message_type, content FROM reminders"
        " WHERE user_id = ? AND message_id = ? AND due_at IS NOT NULL",
        (user_id, int(message_id)),
    ).fetchone()
    conn.close()

    if row is None:
        await query.answer()
        await query.edit_message_text(
            "This reminder has already been sent or cancelled."
        )
        return

    await query.answer(f"I'll remind you {when} ✨")
    text = confirmation_text(*row, when)
    if query.message.text != text:  # Telegram rejects an edit that changes nothing
        await query.edit_message_text(
            text, reply_markup=confirmation_keyboard(int(message_id))
        )


async def snooze_reminder(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Snooze a reminder for a specified duration."""
    query = update.callback_query

    user_id = update.effective_user.id
    _, message_id_str, snooze_value = query.data.split("_")
    message_id = int(message_id_str)
    if snooze_value == "random":
        snooze_duration = random.randint(3600, 172800)  # 1h to 48h
        snooze_message = (
            f"Reminder snoozed for a random delay: {snooze_duration // 3600} hour(s)."
        )
    else:
        snooze_duration = int(snooze_value)
        if snooze_duration >= DAY:
            snooze_message = f"Reminder snoozed for {snooze_duration // DAY} day(s)."
        else:
            snooze_message = f"Reminder snoozed for {snooze_duration // 3600} hour(s)."

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "UPDATE reminders SET due_at = ?, initial_message_ids = '[]'"
        " WHERE user_id = ? AND message_id = ?",
        (time.time() + snooze_duration, user_id, message_id),
    )
    conn.commit()
    conn.close()

    if c.rowcount > 0:
        await query.answer(snooze_message)
        if query.message.text:
            await query.edit_message_text(snooze_message)
        else:  # media has no text to edit
            await query.edit_message_reply_markup(reply_markup=None)
    else:
        await query.answer()
        await query.message.delete()


async def done_reminder(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Mark a reminder as done, remove the buttons, and delete from the database."""
    query = update.callback_query
    await query.answer()

    user_id = update.effective_user.id
    message_id = int(query.data.split("_")[1])

    # Remove the reminder from the database
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "DELETE FROM reminders WHERE user_id = ? AND message_id = ?",
        (user_id, message_id),
    )
    deleted_count = c.rowcount
    conn.commit()
    conn.close()

    # Remove the buttons
    await query.edit_message_reply_markup(reply_markup=None)
    if deleted_count > 0:
        await query.message.delete()
    else:
        await query.message.delete()


def main() -> None:
    """Set up and run the bot."""
    # Set up the database
    setup_database()

    # Set up the application and pass it your bot's token
    # Deliver a reminder even if the user deleted the message it replies to
    defaults = Defaults(allow_sending_without_reply=True)
    application = Application.builder().token(BOT_TOKEN).defaults(defaults).build()

    application.job_queue.run_repeating(
        deliver_due_reminders, interval=DELIVERY_INTERVAL, first=5
    )

    # Add handlers
    application.add_handler(
        CommandHandler(
            "start", start, filters.ChatType.PRIVATE & filters.UpdateType.MESSAGE
        )
    )
    application.add_handler(CommandHandler("reset", reset))
    application.add_handler(
        MessageHandler(filters.ALL & ~filters.COMMAND, handle_message)
    )
    application.add_handler(CallbackQueryHandler(cancel_reminder, pattern="^cancel_"))
    application.add_handler(CallbackQueryHandler(set_reminder_time, pattern="^set_"))
    application.add_handler(CallbackQueryHandler(snooze_reminder, pattern="^snooze_"))
    application.add_handler(CallbackQueryHandler(done_reminder, pattern="^done_"))

    # Start the Bot
    application.run_polling()


if __name__ == "__main__":
    main()
