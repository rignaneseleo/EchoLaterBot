"""
A Telegram bot that echoes messages back to users after a random delay.
It uses SQLite to store reminders and allows users to delete all their memos.
"""

import logging
import random
import sqlite3
import os
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
)
from telegram.ext import JobQueue
from dotenv import load_dotenv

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
                 (user_id INTEGER, message TEXT, scheduled_time REAL, message_id INTEGER)"""
    )
    conn.commit()
    conn.close()


async def echo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Echo the user message after a random delay and store it in the database.
    """
    user_id = update.effective_user.id
    message = update.message.text
    message_id = update.message.message_id
    delay_seconds = random.uniform(3600, 172800)  # Random delay between 1h and 48h
    delay_seconds = 5

    # Store the message in the database
    conn = sqlite3.connect("reminders.db")
    c = conn.cursor()
    c.execute(
        "INSERT INTO reminders VALUES (?, ?, ?, ?)",
        (user_id, message, delay_seconds, message_id),
    )
    conn.commit()
    conn.close()

    # Schedule the reminder
    if context.job_queue:
        context.job_queue.run_once(
            send_reminder, delay_seconds, data=(user_id, message, message_id)
        )
        await update.message.reply_text(
            f"I'll remind you about this in {delay_seconds} seconds 😘",
            reply_to_message_id=message_id,
        )
    else:
        await update.message.reply_text("Sorry, I can't schedule reminders right now.")


async def send_reminder(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send a reminder to the user and remove it from the database."""
    user_id, message, message_id = context.job.data
    await context.bot.send_message(
        user_id, "Here's your reminder:", reply_to_message_id=message_id
    )

    # Remove the reminder from the database
    conn = sqlite3.connect("reminders.db")
    c = conn.cursor()
    c.execute(
        "DELETE FROM reminders WHERE user_id = ? AND message = ? AND message_id = ?",
        (user_id, message, message_id),
    )
    conn.commit()
    conn.close()


async def delete_all_memos(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Delete all reminders for the user from both database and job queue."""
    user_id = update.effective_user.id

    # Remove all reminders for this user from the database
    conn = sqlite3.connect("reminders.db")
    c = conn.cursor()
    c.execute("DELETE FROM reminders WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()

    # Remove all scheduled jobs for this user
    if context.job_queue:
        current_jobs = context.job_queue.get_jobs_by_name(str(user_id))
        for job in current_jobs:
            job.schedule_removal()

    await update.message.reply_text("All your reminders have been deleted!")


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
    application.add_handler(CommandHandler("delete_all_memos", delete_all_memos))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, echo))

    # Start the Bot
    application.run_polling()


if __name__ == "__main__":
    main()
