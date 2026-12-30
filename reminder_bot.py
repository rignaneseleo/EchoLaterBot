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
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
    ContextTypes,
)
from telegram.ext import JobQueue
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


def setup_database():
    """Set up the SQLite database for storing reminders."""
    conn = sqlite3.connect("reminders.db")
    c = conn.cursor()
    c.execute(
        """CREATE TABLE IF NOT EXISTS reminders
                 (user_id INTEGER, message_type TEXT, content TEXT, scheduled_time REAL, message_id INTEGER, initial_message_ids TEXT)"""
    )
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

    await create_reminder(update, context, message_type, content, event=message_type)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Greet the user, or set a reminder about the message a start link points to."""
    link = message_link(context.args[0]) if context.args else None
    if link:
        await create_reminder(update, context, "text", link, event="start_link")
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


async def create_reminder(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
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

    # Create an inline keyboard with a cancel button
    keyboard = [
        [InlineKeyboardButton("Cancel Reminder", callback_data=f"cancel_{message_id}")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    # Send the initial message and get its message_id
    initial_message = await update.message.reply_text(
        f"I'll remind you about this later ✨",
        reply_to_message_id=message_id,
        reply_markup=reply_markup,
    )
    initial_message_ids = [initial_message.message_id]

    # Store the message in the database
    conn = sqlite3.connect("reminders.db")
    c = conn.cursor()
    c.execute(
        "INSERT INTO reminders VALUES (?, ?, ?, ?, ?, ?)",
        (
            user_id,
            message_type,
            content,
            delay_seconds,
            message_id,
            json.dumps(initial_message_ids),
        ),
    )
    conn.commit()
    conn.close()

    # Schedule the reminder
    if context.job_queue:
        job = context.job_queue.run_once(
            send_reminder,
            delay_seconds,
            data=(user_id, message_type, content, message_id, initial_message_ids),
            name=str(user_id),
        )
    else:
        await update.message.reply_text("Sorry, I can't schedule reminders right now.")


async def send_reminder(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send a reminder to the user and remove it from the database."""
    user_id, message_type, content, message_id, initial_message_ids = context.job.data

    # Create an inline keyboard with a snooze button and a done button
    keyboard = [
        [
            InlineKeyboardButton(
                "Snooze for 1 hour", callback_data=f"snooze_{message_id}_3600"
            ),
            InlineKeyboardButton(
                "Random snooze", callback_data=f"snooze_{message_id}_random"
            ),
            InlineKeyboardButton("Done", callback_data=f"done_{message_id}"),
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    if message_type == "text":
        await context.bot.send_message(
            user_id, content, reply_to_message_id=message_id, reply_markup=reply_markup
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

    # Remove the reminder from the database
    conn = sqlite3.connect("reminders.db")
    c = conn.cursor()
    c.execute(
        "DELETE FROM reminders WHERE user_id = ? AND content = ? AND message_id = ?",
        (user_id, content, message_id),
    )
    conn.commit()
    conn.close()

    # Delete the initial messages
    for initial_message_id in initial_message_ids:
        try:
            await context.bot.delete_message(
                chat_id=user_id, message_id=initial_message_id
            )
        except Exception as e:
            logger.error(f"Failed to delete initial message: {e}")


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Delete all reminders for the user from both database and job queue."""
    user_id = update.effective_user.id

    # Remove all reminders for this user from the database
    conn = sqlite3.connect("reminders.db")
    c = conn.cursor()
    c.execute("DELETE FROM reminders WHERE user_id = ?", (user_id,))
    deleted_count = c.rowcount
    conn.commit()
    conn.close()

    # Remove all scheduled jobs for this user
    if context.job_queue:
        current_jobs = context.job_queue.get_jobs_by_name(str(user_id))
        for job in current_jobs:
            job.schedule_removal()

    if deleted_count > 0 or len(current_jobs) > 0:
        await update.message.reply_text(f"All your reminders have been deleted!")
    else:
        await update.message.reply_text("You don't have any reminders to delete.")


async def cancel_reminder(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Cancel a specific reminder."""
    query = update.callback_query
    await query.answer()

    user_id = update.effective_user.id
    message_id = int(query.data.split("_")[1])

    # Remove the scheduled job first
    if context.job_queue:
        current_jobs = context.job_queue.get_jobs_by_name(str(user_id))
        for job in current_jobs:
            if job.data[3] == message_id:
                job.schedule_removal()
                break

    # Remove the reminder from the database
    conn = sqlite3.connect("reminders.db")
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


async def snooze_reminder(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Snooze a reminder for a specified duration."""
    query = update.callback_query
    await query.answer()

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
        snooze_message = f"Reminder snoozed for {snooze_duration // 3600} hour(s)."

    # Retrieve the reminder details from the database
    conn = sqlite3.connect("reminders.db")
    c = conn.cursor()
    c.execute(
        "SELECT message_type, content FROM reminders WHERE user_id = ? AND message_id = ?",
        (user_id, message_id),
    )
    result = c.fetchone()
    conn.close()

    if result:
        message_type, content = result
        # Schedule a new reminder
        context.job_queue.run_once(
            send_reminder,
            snooze_duration,
            data=(user_id, message_type, content, message_id, []),
            name=str(user_id),
        )
        await query.edit_message_text(snooze_message)
    else:
        await query.message.delete()


async def done_reminder(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Mark a reminder as done, remove the buttons, and delete from the database."""
    query = update.callback_query
    await query.answer()

    user_id = update.effective_user.id
    message_id = int(query.data.split("_")[1])

    # Remove the reminder from the database
    conn = sqlite3.connect("reminders.db")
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
    application = Application.builder().token(BOT_TOKEN).build()

    # Set up JobQueue
    job_queue = JobQueue()
    job_queue.set_application(application)

    # Add handlers
    application.add_handler(CommandHandler("start", start, filters.ChatType.PRIVATE))
    application.add_handler(CommandHandler("reset", reset))
    application.add_handler(
        MessageHandler(filters.ALL & ~filters.COMMAND, handle_message)
    )
    application.add_handler(CallbackQueryHandler(cancel_reminder, pattern="^cancel_"))
    application.add_handler(CallbackQueryHandler(snooze_reminder, pattern="^snooze_"))
    application.add_handler(CallbackQueryHandler(done_reminder, pattern="^done_"))

    # Start the Bot
    application.run_polling()


if __name__ == "__main__":
    main()
