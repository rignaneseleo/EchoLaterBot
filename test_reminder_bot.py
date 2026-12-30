"""Run with: python -m unittest"""

import os
import sqlite3
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

os.environ.setdefault("BOT_TOKEN", "123:test-token")

from telegram.error import Forbidden, TimedOut  # noqa: E402

import reminder_bot  # noqa: E402

LINK = "https://t.me/c/1234567890/42"


def sql(query, *params):
    conn = sqlite3.connect(reminder_bot.DB_PATH)
    try:
        with conn:
            return conn.execute(query, params).fetchall()
    finally:
        conn.close()


class ReminderTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = os.path.join(folder.name, "data", "reminders.db")
        for patcher in (
            patch.object(reminder_bot, "DB_PATH", path),
            patch("aiohttp.ClientSession.post", AsyncMock()),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        reminder_bot.setup_database()

        self.reply = AsyncMock(return_value=SimpleNamespace(message_id=8))
        self.update = SimpleNamespace(
            effective_user=SimpleNamespace(id=5),
            message=SimpleNamespace(message_id=7, reply_text=self.reply),
        )
        self.bot = AsyncMock()

    async def start(self, *args):
        await reminder_bot.start(self.update, SimpleNamespace(args=list(args)))

    async def deliver(self):
        await reminder_bot.deliver_due_reminders(SimpleNamespace(bot=self.bot))

    async def tap(self, handler, data):
        self.update.callback_query = AsyncMock(data=data)
        await handler(self.update, SimpleNamespace())

    def make_due(self):
        sql("UPDATE reminders SET due_at = ?", time.time() - 1)

    async def test_start_link_names_the_message_and_stores_it(self):
        await self.start("s_1234567890_42")
        self.assertIn(LINK, self.reply.call_args.args[0])
        [(kind, content, due_at)] = sql(
            "SELECT message_type, content, due_at FROM reminders"
        )
        self.assertEqual((kind, content), ("link", LINK))
        self.assertTrue(3590 <= due_at - time.time() <= 172800)

    async def test_other_payloads_only_greet(self):
        for args in ([], ["hello"], ["s_1_2_3"], ["s_1/../x_2"], ["s_12_"]):
            await self.start(*args)
            self.assertIn("Send me anything", self.reply.call_args.args[0])
        self.assertEqual(sql("SELECT * FROM reminders"), [])

    async def test_due_reminder_is_delivered_once_after_a_restart(self):
        await self.start("s_1234567890_42")
        await self.deliver()
        self.bot.send_message.assert_not_awaited()

        self.make_due()
        reminder_bot.setup_database()
        await self.deliver()
        await self.deliver()
        self.bot.send_message.assert_awaited_once()
        self.assertIn(LINK, self.bot.send_message.call_args.args[1])
        self.bot.delete_message.assert_awaited_once_with(chat_id=5, message_id=8)

    async def test_network_error_is_retried_and_blocked_bot_is_not(self):
        await self.start("s_1234567890_42")
        self.make_due()
        self.bot.send_message.side_effect = TimedOut()
        await self.deliver()
        self.bot.send_message.side_effect = Forbidden("blocked")
        await self.deliver()
        await self.deliver()
        self.assertEqual(self.bot.send_message.await_count, 2)

    async def test_snooze_then_done(self):
        await self.start("s_1234567890_42")
        self.make_due()
        await self.deliver()

        await self.tap(reminder_bot.snooze_reminder, "snooze_7_3600")
        self.update.callback_query.message.delete.assert_not_awaited()
        [(due_at,)] = sql("SELECT due_at FROM reminders")
        self.assertAlmostEqual(due_at, time.time() + 3600, delta=10)

        self.make_due()
        await self.deliver()
        self.assertEqual(self.bot.send_message.await_count, 2)
        await self.tap(reminder_bot.done_reminder, "done_7")
        self.assertEqual(sql("SELECT * FROM reminders"), [])

    async def test_cancelled_reminder_is_not_delivered(self):
        await self.start("s_1234567890_42")
        self.make_due()
        await self.tap(reminder_bot.cancel_reminder, "cancel_7")
        await self.deliver()
        self.bot.send_message.assert_not_awaited()

    async def test_old_database_gets_the_new_column(self):
        sql("DROP TABLE reminders")
        sql(
            "CREATE TABLE reminders (user_id INTEGER, message_type TEXT, content TEXT,"
            " scheduled_time REAL, message_id INTEGER, initial_message_ids TEXT)"
        )
        sql("INSERT INTO reminders VALUES (5, 'text', 'hi', 3600, 7, '[8]')")
        reminder_bot.setup_database()
        self.assertEqual(sql("SELECT content, due_at FROM reminders"), [("hi", None)])


if __name__ == "__main__":
    unittest.main()
