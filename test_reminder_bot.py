"""Run with: python -m unittest"""

import os
import sqlite3
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

os.environ.setdefault("BOT_TOKEN", "123:test-token")

import reminder_bot  # noqa: E402


class StartTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)
        reminder_bot.setup_database()
        patcher = patch("aiohttp.ClientSession.post", AsyncMock())
        patcher.start()
        self.addCleanup(patcher.stop)

        reply = AsyncMock(return_value=SimpleNamespace(message_id=8))
        self.update = SimpleNamespace(
            effective_user=SimpleNamespace(id=5),
            message=SimpleNamespace(message_id=7, reply_text=reply),
        )

    def rows(self):
        conn = sqlite3.connect("reminders.db")
        try:
            return conn.execute(
                "SELECT user_id, message_type, content, message_id FROM reminders"
            ).fetchall()
        finally:
            conn.close()

    async def test_message_payload_schedules_a_reminder(self):
        context = SimpleNamespace(args=["s_1234567890_42"], job_queue=MagicMock())
        await reminder_bot.start(self.update, context)
        link = "https://t.me/c/1234567890/42"
        self.assertEqual(self.rows(), [(5, "text", link, 7)])
        job = context.job_queue.run_once.call_args
        self.assertTrue(3600 <= job.args[1] <= 172800)
        self.assertEqual(job.kwargs["data"], (5, "text", link, 7, [8]))

    async def test_other_payloads_only_greet(self):
        for args in ([], ["hello"], ["s_1_2_3"], ["s_1/../x_2"], ["s_12_"]):
            context = SimpleNamespace(args=args, job_queue=MagicMock())
            await reminder_bot.start(self.update, context)
            context.job_queue.run_once.assert_not_called()
        self.assertEqual(self.rows(), [])


if __name__ == "__main__":
    unittest.main()
