"""Tests for inline keyboards, callback_data byte limits, time parsing, and scheduler."""

from __future__ import annotations

import unittest
from datetime import date, datetime
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

from bot.db import create_engine_and_sessionmaker, init_db
from bot.handlers.common import parse_time_hhmm
from bot.keyboards import (
    all_tasks_kb,
    calendar_kb,
    checklist_kb,
    month_days_picker_kb,
    recurrence_type_kb,
    settings_kb,
    task_card_kb,
    timezone_kb,
    weekdays_picker_kb,
    year_day_picker_kb,
    year_month_picker_kb,
)
from bot.models import Task, User
from bot.repository import Repository
from bot.scheduler import _is_within_window, run_due_notifications


def _collect_callbacks(markup) -> list[str]:
    callbacks: list[str] = []
    for row in markup.inline_keyboard:
        for btn in row:
            if btn.callback_data is not None:
                callbacks.append(btn.callback_data)
    return callbacks


class KeyboardsAndSchedulerTests(unittest.IsolatedAsyncioTestCase):
    def test_all_callback_data_under_64_bytes(self) -> None:
        task = Task(
            id=999999,
            user_id=1234567890,
            title="Очень длинное название задачи для проверки обрезки текста кнопки",
            recurrence_type="monthly",
            month_days="5,15,25",
            start_date=date(2026, 12, 22),
            remind_time="10:30",
            is_active=True,
        )
        user = User(id=1234567890, timezone="Asia/Tashkent", morning_time="08:00", morning_enabled=True)
        markups = [
            checklist_kb([(task, False)], date(2026, 12, 22)),
            calendar_kb(2026, 12, date(2026, 12, 22), {22: (2, 1), 5: (1, 1)}),
            calendar_kb(2026, 12, date(2026, 12, 22), mode="pick", callback_prefix="pd", month_nav_prefix="pcal"),
            recurrence_type_kb(),
            weekdays_picker_kb({1, 3, 5}),
            month_days_picker_kb({5, 20, 31}),
            year_month_picker_kb(),
            year_day_picker_kb(2),
            all_tasks_kb([task]),
            task_card_kb(task),
            settings_kb(user),
            timezone_kb(),
        ]
        for markup in markups:
            for cb in _collect_callbacks(markup):
                self.assertLessEqual(len(cb.encode("utf-8")), 64, f"Callback too long: {cb}")

    def test_time_parser(self) -> None:
        self.assertEqual(parse_time_hhmm("8:30"), "08:30")
        self.assertEqual(parse_time_hhmm("09.05"), "09:05")
        self.assertEqual(parse_time_hhmm(" 18 45 "), "18:45")
        self.assertIsNone(parse_time_hhmm("25:00"))
        self.assertIsNone(parse_time_hhmm("привет"))

    def test_window_helper(self) -> None:
        now = datetime(2026, 12, 22, 8, 12, tzinfo=ZoneInfo("Asia/Tashkent"))
        self.assertTrue(_is_within_window(now, "08:00", 120))
        self.assertTrue(_is_within_window(now, "08:00", 15))
        self.assertFalse(_is_within_window(now, "08:00", 5))
        self.assertFalse(_is_within_window(now, "08:30", 120))

    async def test_scheduler_sends_once_without_duplicates(self) -> None:
        engine, sf = create_engine_and_sessionmaker("sqlite+aiosqlite:///:memory:")
        await init_db(engine)
        repo = Repository(sf)

        now_tashkent = datetime.now(ZoneInfo("Asia/Tashkent"))
        hhmm = now_tashkent.strftime("%H:%M")

        await repo.get_or_create_user(
            77, first_name="Мама", default_timezone="Asia/Tashkent", default_morning_time=hhmm
        )
        await repo.create_task(
            user_id=77,
            title="Таблетки",
            recurrence_type="daily",
            start_date=now_tashkent.date(),
            remind_time=hhmm,
        )

        mock_bot = AsyncMock()
        stats1 = await run_due_notifications(mock_bot, repo)
        self.assertEqual(stats1["morning_sent"], 1)
        self.assertEqual(stats1["task_sent"], 1)
        self.assertEqual(mock_bot.send_message.call_count, 2)

        # Second invocation immediately after must send ZERO duplicates
        stats2 = await run_due_notifications(mock_bot, repo)
        self.assertEqual(stats2["morning_sent"], 0)
        self.assertEqual(stats2["task_sent"], 0)
        self.assertEqual(mock_bot.send_message.call_count, 2)

        await engine.dispose()


if __name__ == "__main__":
    unittest.main()
