"""Reply and inline keyboards with compact callback_data (always <= 64 bytes)."""

from __future__ import annotations

import calendar
from datetime import date, timedelta

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from bot.models import Task, User
from bot.recurrence import (
    MONTH_NOMINATIVE,
    WEEKDAY_SHORT,
    format_schedule_ru,
)

# ── Main persistent reply buttons (exact text matched in handlers) ───────────

BTN_TODAY = "📋 Сегодня"
BTN_ADD = "➕ Добавить"
BTN_CALENDAR = "📅 Календарь"
BTN_ALL_TASKS = "📝 Все задачи"
BTN_SETTINGS = "⚙️ Настройки"
BTN_CANCEL = "❌ Отмена"


def main_menu_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_TODAY), KeyboardButton(text=BTN_ADD)],
            [KeyboardButton(text=BTN_CALENDAR), KeyboardButton(text=BTN_ALL_TASKS)],
            [KeyboardButton(text=BTN_SETTINGS)],
        ],
        resize_keyboard=True,
        input_field_placeholder="Выберите действие кнопками ниже",
    )


def cancel_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=BTN_CANCEL)]],
        resize_keyboard=True,
        one_time_keyboard=False,
    )


# ── Helpers ──────────────────────────────────────────────────────────────────


def date_to_key(d: date) -> str:
    return d.strftime("%Y%m%d")


def key_to_date(raw: str) -> date:
    return date(int(raw[0:4]), int(raw[4:6]), int(raw[6:8]))


def _truncate(text: str, limit: int = 34) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


# ── Daily checklist keyboard ─────────────────────────────────────────────────


def checklist_kb(
    items: list[tuple[Task, bool]],
    target: date,
    *,
    show_back_to_calendar: bool = True,
) -> InlineKeyboardMarkup:
    dk = date_to_key(target)
    rows: list[list[InlineKeyboardButton]] = []

    for task, done in items:
        mark = "✅" if done else "⬜"
        time_prefix = f"{task.remind_time} " if task.remind_time else ""
        label = _truncate(f"{mark} {time_prefix}{task.title}", 40)
        rows.append(
            [InlineKeyboardButton(text=label, callback_data=f"tgl:{task.id}:{dk}")]
        )

    prev_dk = date_to_key(target - timedelta(days=1))
    next_dk = date_to_key(target + timedelta(days=1))
    nav_row = [
        InlineKeyboardButton(text="◀", callback_data=f"day:{prev_dk}"),
        InlineKeyboardButton(
            text="📅 Календарь" if show_back_to_calendar else "📋 Сегодня",
            callback_data=f"cal:{target.year}:{target.month}" if show_back_to_calendar else "go:today",
        ),
        InlineKeyboardButton(text="▶", callback_data=f"day:{next_dk}"),
    ]
    rows.append(nav_row)
    rows.append(
        [InlineKeyboardButton(text="➕ Добавить задачу на этот день", callback_data=f"addd:{dk}")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def reminder_done_kb(task_id: int, target: date) -> InlineKeyboardMarkup:
    dk = date_to_key(target)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Выполнено",
                    callback_data=f"rdone:{task_id}:{dk}",
                ),
                InlineKeyboardButton(
                    text="📋 Весь список",
                    callback_data=f"day:{dk}",
                ),
            ]
        ]
    )


# ── Interactive inline calendar ──────────────────────────────────────────────


def _shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    total = year * 12 + (month - 1) + delta
    return total // 12, (total % 12) + 1


def calendar_kb(
    year: int,
    month: int,
    today: date,
    overview: dict[int, tuple[int, int]] | None = None,
    *,
    mode: str = "view",  # "view" | "pick"
    callback_prefix: str = "day",
    month_nav_prefix: str = "cal",
) -> InlineKeyboardMarkup:
    """Build a Russian Mon-Sun month calendar inline keyboard."""
    overview = overview or {}
    rows: list[list[InlineKeyboardButton]] = []

    py, pm = _shift_month(year, month, -1)
    ny, nm = _shift_month(year, month, 1)
    rows.append(
        [
            InlineKeyboardButton(text="◀", callback_data=f"{month_nav_prefix}:{py}:{pm}"),
            InlineKeyboardButton(
                text=f"{MONTH_NOMINATIVE[month]} {year}",
                callback_data="noop",
            ),
            InlineKeyboardButton(text="▶", callback_data=f"{month_nav_prefix}:{ny}:{nm}"),
        ]
    )

    rows.append(
        [InlineKeyboardButton(text=WEEKDAY_SHORT[d], callback_data="noop") for d in range(1, 8)]
    )

    cal = calendar.Calendar(firstweekday=0)  # Monday
    for week in cal.monthdayscalendar(year, month):
        week_row: list[InlineKeyboardButton] = []
        for day_num in week:
            if day_num == 0:
                week_row.append(InlineKeyboardButton(text=" ", callback_data="noop"))
                continue

            d = date(year, month, day_num)
            dk = date_to_key(d)
            label = str(day_num)

            if mode == "view":
                info = overview.get(day_num)
                if info:
                    total, done = info
                    marker = "✓" if done >= total else "•"
                    label = f"{day_num}{marker}"
                if d == today:
                    label = f"[{label}]"
            else:
                if d == today:
                    label = f"[{day_num}]"

            week_row.append(
                InlineKeyboardButton(text=label, callback_data=f"{callback_prefix}:{dk}")
            )
        rows.append(week_row)

    if mode == "view":
        rows.append(
            [
                InlineKeyboardButton(text="📍 Сегодня", callback_data="go:today"),
                InlineKeyboardButton(text="➕ На дату", callback_data="add:once"),
            ]
        )
    else:
        rows.append([InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")])

    return InlineKeyboardMarkup(inline_keyboard=rows)


# ── Recurrence pickers ───────────────────────────────────────────────────────


def recurrence_type_kb(*, prefix: str = "rt") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📅 Один раз (выбрать дату)", callback_data=f"{prefix}:once")],
            [InlineKeyboardButton(text="🔁 Каждый день", callback_data=f"{prefix}:daily")],
            [InlineKeyboardButton(text="📆 По дням недели (Пн, Ср, Пт…)", callback_data=f"{prefix}:weekly")],
            [InlineKeyboardButton(text="🗓 Каждый месяц (число)", callback_data=f"{prefix}:monthly")],
            [InlineKeyboardButton(text="🎂 Раз в год (дата)", callback_data=f"{prefix}:yearly")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")],
        ]
    )


def weekdays_picker_kb(selected: set[int]) -> InlineKeyboardMarkup:
    row1 = []
    for d in (1, 2, 3, 4):
        mark = "✅ " if d in selected else ""
        row1.append(InlineKeyboardButton(text=f"{mark}{WEEKDAY_SHORT[d]}", callback_data=f"wd:{d}"))
    row2 = []
    for d in (5, 6, 7):
        mark = "✅ " if d in selected else ""
        row2.append(InlineKeyboardButton(text=f"{mark}{WEEKDAY_SHORT[d]}", callback_data=f"wd:{d}"))

    return InlineKeyboardMarkup(
        inline_keyboard=[
            row1,
            row2,
            [
                InlineKeyboardButton(text="Будни (Пн–Пт)", callback_data="wdp:wk"),
                InlineKeyboardButton(text="Выходные", callback_data="wdp:we"),
            ],
            [
                InlineKeyboardButton(text="✅ Готово", callback_data="wd:done"),
                InlineKeyboardButton(text="❌ Отмена", callback_data="cancel"),
            ],
        ]
    )


def month_days_picker_kb(selected: set[int]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    day = 1
    for _ in range(5):
        row: list[InlineKeyboardButton] = []
        for _ in range(7):
            if day <= 31:
                label = f"✅{day}" if day in selected else str(day)
                row.append(InlineKeyboardButton(text=label, callback_data=f"md:{day}"))
                day += 1
            else:
                row.append(InlineKeyboardButton(text=" ", callback_data="noop"))
        rows.append(row)

    rows.append(
        [
            InlineKeyboardButton(text="✅ Готово", callback_data="md:done"),
            InlineKeyboardButton(text="❌ Отмена", callback_data="cancel"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def year_month_picker_kb() -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for start in range(1, 13, 3):
        row = [
            InlineKeyboardButton(text=MONTH_NOMINATIVE[m], callback_data=f"ym:{m}")
            for m in range(start, start + 3)
        ]
        rows.append(row)
    rows.append([InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def year_day_picker_kb(month: int) -> InlineKeyboardMarkup:
    # Allow 1..29 for February so birthdays on Feb 29 work too
    max_day = 29 if month == 2 else calendar.monthrange(2026, month)[1]
    rows: list[list[InlineKeyboardButton]] = []
    day = 1
    while day <= max_day:
        row: list[InlineKeyboardButton] = []
        for _ in range(7):
            if day <= max_day:
                row.append(InlineKeyboardButton(text=str(day), callback_data=f"yd:{day}"))
                day += 1
            else:
                row.append(InlineKeyboardButton(text=" ", callback_data="noop"))
        rows.append(row)
    rows.append([InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def remind_time_picker_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Без отдельного времени (в утреннем списке)", callback_data="tm:none")],
            [
                InlineKeyboardButton(text="09:00", callback_data="tm:09:00"),
                InlineKeyboardButton(text="12:00", callback_data="tm:12:00"),
                InlineKeyboardButton(text="15:00", callback_data="tm:15:00"),
            ],
            [
                InlineKeyboardButton(text="18:00", callback_data="tm:18:00"),
                InlineKeyboardButton(text="20:00", callback_data="tm:20:00"),
                InlineKeyboardButton(text="Другое…", callback_data="tm:custom"),
            ],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")],
        ]
    )


# ── Task list & task detail card ─────────────────────────────────────────────


def all_tasks_kb(tasks: list[Task]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for task in tasks:
        icon = "⏸" if not task.is_active else {
            "once": "📅",
            "daily": "🔁",
            "weekly": "📆",
            "monthly": "🗓",
            "yearly": "🎂",
        }.get(task.recurrence_type, "•")
        short_sched = format_schedule_ru(task).replace("По дням недели: ", "").replace("Каждый месяц: ", "").replace("Один раз: ", "")
        label = _truncate(f"{icon} {task.title} ({short_sched})", 42)
        rows.append([InlineKeyboardButton(text=label, callback_data=f"tsk:{task.id}")])
    rows.append([InlineKeyboardButton(text="➕ Добавить задачу", callback_data="add:start")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def task_card_kb(task: Task) -> InlineKeyboardMarkup:
    toggle_text = "⏸ Поставить на паузу" if task.is_active else "▶️ Включить обратно"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✏️ Название", callback_data=f"et:{task.id}"),
                InlineKeyboardButton(text="🔁 Расписание", callback_data=f"es:{task.id}"),
            ],
            [
                InlineKeyboardButton(text="⏰ Время", callback_data=f"em:{task.id}"),
                InlineKeyboardButton(text=toggle_text, callback_data=f"ep:{task.id}"),
            ],
            [
                InlineKeyboardButton(text="🗑 Удалить", callback_data=f"delc:{task.id}"),
                InlineKeyboardButton(text="◀ К списку", callback_data="go:tasks"),
            ],
        ]
    )


def confirm_delete_kb(task_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🗑 Да, удалить", callback_data=f"del:{task_id}"),
                InlineKeyboardButton(text="Нет, оставить", callback_data=f"tsk:{task_id}"),
            ]
        ]
    )


# ── Settings keyboard ────────────────────────────────────────────────────────


def settings_kb(user: User) -> InlineKeyboardMarkup:
    toggle_label = "Выключить утренний список" if user.morning_enabled else "Включить утренний список"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="07:00", callback_data="sm:07:00"),
                InlineKeyboardButton(text="08:00", callback_data="sm:08:00"),
                InlineKeyboardButton(text="09:00", callback_data="sm:09:00"),
                InlineKeyboardButton(text="10:00", callback_data="sm:10:00"),
            ],
            [InlineKeyboardButton(text="🕒 Другое время утра…", callback_data="sm:custom")],
            [InlineKeyboardButton(text=f"🔔 {toggle_label}", callback_data="stog")],
            [InlineKeyboardButton(text="🌍 Сменить часовой пояс", callback_data="stz:menu")],
            [InlineKeyboardButton(text="❓ Помощь", callback_data="go:help")],
        ]
    )


def timezone_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Ташкент (UTC+5)", callback_data="tz:Asia/Tashkent")],
            [InlineKeyboardButton(text="Алматы (UTC+5)", callback_data="tz:Asia/Almaty")],
            [InlineKeyboardButton(text="Москва (UTC+3)", callback_data="tz:Europe/Moscow")],
            [InlineKeyboardButton(text="Киев (UTC+2)", callback_data="tz:Europe/Kiev")],
            [InlineKeyboardButton(text="Екатеринбург (UTC+5)", callback_data="tz:Asia/Yekaterinburg")],
            [InlineKeyboardButton(text="Новосибирск (UTC+7)", callback_data="tz:Asia/Novosibirsk")],
            [InlineKeyboardButton(text="Другой пояс…", callback_data="tz:custom")],
            [InlineKeyboardButton(text="◀ Назад", callback_data="go:settings")],
        ]
    )
