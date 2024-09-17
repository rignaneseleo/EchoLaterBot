import logging
import sqlite3
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
)
import random
import asyncio
from telegram.ext import JobQueue

# Enable logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)


# Database setup
def setup_database():
    conn = sqlite3.connect("reminders.db")
    c = conn.cursor()
    c.execute(
        """CREATE TABLE IF NOT EXISTS reminders
                 (user_id INTEGER, message TEXT, scheduled_time REAL)"""
    )
    conn.commit()
    conn.close()


# Bot functionality
async def echo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    message = update.message.text
    delay = random.uniform(3600, 172800)  # Random delay between 1h and 48h

    # Store the message in the database
    conn = sqlite3.connect("reminders.db")
    c = conn.cursor()
    c.execute("INSERT INTO reminders VALUES (?, ?, ?)", (user_id, message, delay))
    conn.commit()
    conn.close()

    # Schedule the reminder
    if context.job_queue:
        context.job_queue.run_once(send_reminder, delay, data=(user_id, message))
        await update.message.reply_text(
            f"I'll remind you about that in {delay/3600:.1f} hours!"
        )
    else:
        await update.message.reply_text("Sorry, I can't schedule reminders right now.")


async def send_reminder(context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id, message = context.job.data
    await context.bot.send_message(user_id, f"Here's your reminder: {message}")

    # Remove the reminder from the database
    conn = sqlite3.connect("reminders.db")
    c = conn.cursor()
    c.execute(
        "DELETE FROM reminders WHERE user_id = ? AND message = ?", (user_id, message)
    )
    conn.commit()
    conn.close()


async def delete_all_memos(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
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
    # Set up the database
    setup_database()

    # Set up the application and pass it your bot's token
    application = (
        Application.builder()
        .token("7546263090:AAGv-hYxDLqpEXmEpYdkAvbuXCHGkk28i3c")
        .build()
    )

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
