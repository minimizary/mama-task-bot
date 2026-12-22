"""Pure recurrence matching logic and human-friendly Russian schedule formatting."""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from typing import Iterable

from bot.models import Task

WEEKDAY_SHORT = {
    1: "Пн",
    2: "Вт",
    3: "Ср",
    4: "Чт",
    5: "Пт",
    6: "Сб",
    7: "Вс",
}

WEEKDAY_FULL = {
    1: "Понедельник",
    2: "Вторник",
    3: "Среда",
    4: "Четверг",
    5: "Пятница",
    6: "Суббота",
    7: "Воскресенье",
}

MONTH_NOMINATIVE = {
    1: "Январь",
    2: "Февраль",
    3: "Март",
    4: "Апрель",
    5: "Май",
    6: "Июнь",
    7: "Июль",
    8: "Август",
    9: "Сентябрь",
    10: "Октябрь",
    11: "Ноябрь",
    12: "Декабрь",
}

MONTH_GENITIVE = {
    1: "января",
    2: "февраля",
    3: "марта",
    4: "апреля",
    5: "мая",
    6: "июня",
    7: "июля",
    8: "августа",
    9: "сентября",
    10: "октября",
    11: "ноября",
    12: "декабря",
}


def parse_int_list(raw: str | None) -> list[int]:
    if not raw:
        return []
    values: list[int] = []
    for part in raw.split(","):
        cleaned = part.strip()
        if cleaned.isdigit():
            values.append(int(cleaned))
    return sorted(set(values))


def format_int_list(values: Iterable[int]) -> str:
    return ",".join(str(v) for v in sorted(set(values)))


def last_day_of_month(year: int, month: int) -> int:
    return calendar.monthrange(year, month)[1]


def task_occurs_on(task: Task, target: date) -> bool:
    """Return True if an active task is scheduled for the given calendar date."""
    if not task.is_active:
        return False

    if task.recurrence_type == "once":
        return target == task.start_date

    if target < task.start_date:
        return False

    if task.end_date is not None and target > task.end_date:
        return False

    if task.recurrence_type == "daily":
        return True

    if task.recurrence_type == "weekly":
        allowed = parse_int_list(task.weekdays)
        return target.isoweekday() in allowed

    if task.recurrence_type == "monthly":
        days = parse_int_list(task.month_days)
        if not days:
            return False
        dim = last_day_of_month(target.year, target.month)
        # If user picked 31st and month only has 30 (or 28/29 in Feb), fire on the last day.
        effective_days = {min(d, dim) for d in days}
        return target.day in effective_days

    if task.recurrence_type == "yearly":
        if task.year_month is None or task.year_day is None:
            return False
        if target.month != task.year_month:
            return False
        dim = last_day_of_month(target.year, target.month)
        return target.day == min(task.year_day, dim)

    return False


def format_date_ru(d: date, include_weekday: bool = True, include_year: bool = True) -> str:
    parts: list[str] = []
    if include_weekday:
        parts.append(f"{WEEKDAY_FULL[d.isoweekday()]},")
    parts.append(f"{d.day} {MONTH_GENITIVE[d.month]}")
    if include_year:
        parts.append(str(d.year))
    return " ".join(parts)


def format_date_short(d: date) -> str:
    return f"{d.day} {MONTH_GENITIVE[d.month]}"


def format_schedule_ru(task: Task) -> str:
    rt = task.recurrence_type
    if rt == "once":
        return f"Один раз: {format_date_ru(task.start_date, include_weekday=False)}"
    if rt == "daily":
        return "Каждый день"
    if rt == "weekly":
        days = parse_int_list(task.weekdays)
        if len(days) == 7:
            return "Каждый день"
        if days == [1, 2, 3, 4, 5]:
            return "По будням (Пн–Пт)"
        if days == [6, 7]:
            return "По выходным (Сб, Вс)"
        labels = ", ".join(WEEKDAY_SHORT[d] for d in days if d in WEEKDAY_SHORT)
        return f"По дням недели: {labels}" if labels else "По дням недели"
    if rt == "monthly":
        days = parse_int_list(task.month_days)
        if len(days) == 1:
            return f"Каждый месяц: {days[0]}-го числа"
        labels = ", ".join(str(d) for d in days)
        return f"Каждый месяц: {labels} числа"
    if rt == "yearly":
        if task.year_month and task.year_day:
            return f"Каждый год: {task.year_day} {MONTH_GENITIVE[task.year_month]}"
        return "Каждый год"
    return "По расписанию"


def next_occurrence(task: Task, from_date: date, max_days: int = 400) -> date | None:
    """Find the nearest occurrence on or after from_date."""
    if not task.is_active:
        return None
    if task.recurrence_type == "once":
        return task.start_date if task.start_date >= from_date else None
    cursor = max(from_date, task.start_date)
    for _ in range(max_days):
        if task.end_date is not None and cursor > task.end_date:
            return None
        if task_occurs_on(task, cursor):
            return cursor
        cursor += timedelta(days=1)
    return None
