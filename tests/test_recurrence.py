"""Unit tests for recurrence matching and Russian schedule formatting."""

from __future__ import annotations

import unittest
from datetime import date

from bot.models import Task
from bot.recurrence import format_schedule_ru, next_occurrence, task_occurs_on


def _make_task(**kwargs) -> Task:
    defaults = dict(
        id=1,
        user_id=100,
        title="Тестовая задача",
        recurrence_type="daily",
        weekdays=None,
        month_days=None,
        year_month=None,
        year_day=None,
        start_date=date(2026, 1, 1),
        end_date=None,
        remind_time=None,
        is_active=True,
    )
    defaults.update(kwargs)
    return Task(**defaults)


class RecurrenceTests(unittest.TestCase):
    def test_once_matches_exact_date_only(self) -> None:
        t = _make_task(recurrence_type="once", start_date=date(2027, 1, 5))
        self.assertTrue(task_occurs_on(t, date(2027, 1, 5)))
        self.assertFalse(task_occurs_on(t, date(2027, 1, 4)))
        self.assertFalse(task_occurs_on(t, date(2027, 1, 6)))
        self.assertEqual(next_occurrence(t, date(2026, 12, 22)), date(2027, 1, 5))
        self.assertIsNone(next_occurrence(t, date(2027, 1, 6)))

    def test_daily_respects_start_end_and_active(self) -> None:
        t = _make_task(
            recurrence_type="daily",
            start_date=date(2026, 12, 22),
            end_date=date(2026, 12, 25),
        )
        self.assertFalse(task_occurs_on(t, date(2026, 12, 21)))
        self.assertTrue(task_occurs_on(t, date(2026, 12, 22)))
        self.assertTrue(task_occurs_on(t, date(2026, 12, 25)))
        self.assertFalse(task_occurs_on(t, date(2026, 12, 26)))

        t.is_active = False
        self.assertFalse(task_occurs_on(t, date(2026, 12, 23)))

    def test_weekly_mon_wed_fri(self) -> None:
        # 2026-12-21 is Monday (1), 22 Tue (2), 23 Wed (3), 25 Fri (5)
        t = _make_task(
            recurrence_type="weekly",
            weekdays="1,3,5",
            start_date=date(2026, 12, 20),
        )
        self.assertTrue(task_occurs_on(t, date(2026, 12, 21)))
        self.assertFalse(task_occurs_on(t, date(2026, 12, 22)))
        self.assertTrue(task_occurs_on(t, date(2026, 12, 23)))
        self.assertTrue(task_occurs_on(t, date(2026, 12, 25)))
        self.assertFalse(task_occurs_on(t, date(2026, 12, 26)))
        self.assertIn("Пн, Ср, Пт", format_schedule_ru(t))

    def test_monthly_single_and_multiple_days(self) -> None:
        t = _make_task(
            recurrence_type="monthly",
            month_days="5,20",
            start_date=date(2026, 1, 1),
        )
        self.assertTrue(task_occurs_on(t, date(2026, 12, 5)))
        self.assertTrue(task_occurs_on(t, date(2026, 12, 20)))
        self.assertFalse(task_occurs_on(t, date(2026, 12, 6)))
        self.assertEqual(format_schedule_ru(t), "Каждый месяц: 5, 20 числа")

    def test_monthly_31st_clamps_to_last_day_of_short_months(self) -> None:
        t = _make_task(
            recurrence_type="monthly",
            month_days="31",
            start_date=date(2026, 1, 1),
        )
        # Non-leap Feb 2026 has 28 days
        self.assertTrue(task_occurs_on(t, date(2026, 2, 28)))
        self.assertFalse(task_occurs_on(t, date(2026, 2, 27)))
        # April has 30 days
        self.assertTrue(task_occurs_on(t, date(2026, 4, 30)))
        # Leap Feb 2028 has 29 days
        self.assertTrue(task_occurs_on(t, date(2028, 2, 29)))
        self.assertFalse(task_occurs_on(t, date(2028, 2, 28)))
        # May has 31 days
        self.assertFalse(task_occurs_on(t, date(2026, 5, 30)))
        self.assertTrue(task_occurs_on(t, date(2026, 5, 31)))

    def test_yearly_and_feb_29(self) -> None:
        t = _make_task(
            recurrence_type="yearly",
            year_month=2,
            year_day=29,
            start_date=date(2026, 1, 1),
        )
        self.assertTrue(task_occurs_on(t, date(2026, 2, 28)))
        self.assertTrue(task_occurs_on(t, date(2028, 2, 29)))
        self.assertFalse(task_occurs_on(t, date(2028, 2, 28)))
        self.assertEqual(format_schedule_ru(t), "Каждый год: 29 февраля")


if __name__ == "__main__":
    unittest.main()
