"""Run with: python -m unittest"""

import os
import sqlite3
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

os.environ.setdefault("BOT_TOKEN", "123:test-token")

from telegram.error import BadRequest, Forbidden, TimedOut  # noqa: E402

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
            message=SimpleNamespace(
                message_id=7, reply_text=self.reply, delete=AsyncMock()
            ),
        )
        self.bot = AsyncMock()

    async def start(self, *args):
        await reminder_bot.start(self.update, SimpleNamespace(args=list(args)))

    async def deliver(self):
        await reminder_bot.deliver_due_reminders(SimpleNamespace(bot=self.bot))

    async def tap(self, handler, data, text="reminder"):
        self.update.callback_query = AsyncMock(data=data)
        self.update.callback_query.message.text = text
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
        self.assertEqual(sql("SELECT * FROM reminders"), [])

    async def test_two_instances_send_a_reminder_once(self):
        await self.start("s_1234567890_42")
        self.make_due()
        other = []
        real = reminder_bot.set_due_at

        def claim(rowid, old, new):
            # A second instance that read the same due row claims it first
            if not other:
                other.append(real(rowid, old, new))
            return real(rowid, old, new)

        with patch.object(reminder_bot, "set_due_at", claim):
            await self.deliver()
        self.assertEqual(other, [True])
        self.bot.send_message.assert_not_awaited()

    async def test_start_message_is_deleted_only_for_links(self):
        await self.start()
        self.update.message.delete.assert_not_awaited()
        self.update.message.delete.side_effect = Forbidden("no")
        await self.start("s_1234567890_42")
        self.update.message.delete.assert_awaited_once()
        self.assertEqual(sql("SELECT COUNT(*) FROM reminders"), [(1,)])

    async def test_second_tap_shows_the_pending_reminder(self):
        await self.start("s_1234567890_42")
        self.update.message.message_id = 9
        self.reply.return_value = SimpleNamespace(message_id=10)
        await self.start("s_1234567890_42")
        self.assertIn("already have a reminder", self.reply.call_args.args[0])
        markup = self.reply.call_args.kwargs["reply_markup"]
        self.assertEqual(markup.inline_keyboard[1][0].callback_data, "cancel_7")
        self.assertEqual(
            sql("SELECT message_id, initial_message_ids FROM reminders"),
            [(7, "[8,10]")],
        )

        await self.start("s_1234567890_43")  # another message
        self.update.effective_user.id = 6  # another user
        await self.start("s_1234567890_42")
        self.assertEqual(sql("SELECT COUNT(*) FROM reminders"), [(3,)])

    async def test_link_can_be_set_again_after_delivery(self):
        await self.start("s_1234567890_42")
        self.make_due()
        await self.deliver()
        self.update.message.message_id = 9
        await self.start("s_1234567890_42")
        self.assertEqual(
            sql("SELECT message_id FROM reminders WHERE due_at IS NOT NULL"), [(9,)]
        )

    async def test_pick_the_time_in_the_confirmation(self):
        await self.start("s_1234567890_42")
        await self.tap(reminder_bot.set_reminder_time, "set_7_604800")
        edit = self.update.callback_query.edit_message_text
        self.assertIn("in 7 days", edit.call_args.args[0])
        self.assertIn(LINK, edit.call_args.args[0])
        self.assertIsNotNone(edit.call_args.kwargs["reply_markup"])
        [(due_at, ids)] = sql("SELECT due_at, initial_message_ids FROM reminders")
        self.assertAlmostEqual(due_at, time.time() + 604800, delta=10)
        self.assertEqual(ids, "[8]")

    async def test_random_does_not_send_an_unchanged_edit(self):
        await self.start("s_1234567890_42")
        text = self.reply.call_args.args[0]
        await self.tap(reminder_bot.set_reminder_time, "set_7_random", text=text)
        self.update.callback_query.edit_message_text.assert_not_awaited()
        self.update.callback_query.answer.assert_awaited_once()

    async def test_time_buttons_do_not_revive_a_delivered_reminder(self):
        await self.start("s_1234567890_42")
        self.make_due()
        await self.deliver()
        await self.tap(reminder_bot.set_reminder_time, "set_7_86400")
        self.assertEqual(sql("SELECT due_at FROM reminders"), [(None,)])

    async def test_old_confirmation_loses_its_buttons_on_delivery(self):
        await self.start("s_1234567890_42")
        self.make_due()
        self.bot.delete_message.side_effect = BadRequest("can't be deleted")
        self.bot.edit_message_reply_markup.side_effect = BadRequest("gone")
        await self.deliver()
        self.bot.edit_message_reply_markup.assert_awaited_once_with(
            chat_id=5, message_id=8
        )
        self.assertEqual(sql("SELECT due_at FROM reminders"), [(None,)])

    async def test_reminder_buttons(self):
        await self.start("s_1234567890_42")
        self.make_due()
        await self.deliver()
        markup = self.bot.send_message.call_args.kwargs["reply_markup"]
        self.assertEqual(
            [[b.callback_data for b in row] for row in markup.inline_keyboard],
            [["snooze_7_random", "snooze_7_86400", "snooze_7_604800"], ["done_7"]],
        )

    async def test_snooze_by_days_on_a_photo_removes_the_buttons(self):
        await self.start("s_1234567890_42")
        await self.tap(reminder_bot.snooze_reminder, "snooze_7_604800", text=None)
        query = self.update.callback_query
        query.answer.assert_awaited_once_with("Reminder snoozed for 7 day(s).")
        query.edit_message_text.assert_not_awaited()
        query.edit_message_reply_markup.assert_awaited_once_with(reply_markup=None)
        [(due_at,)] = sql("SELECT due_at FROM reminders")
        self.assertAlmostEqual(due_at, time.time() + 604800, delta=10)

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
