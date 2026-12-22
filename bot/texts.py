"""Warm, clear Russian message templates for the bot."""

from __future__ import annotations

import html
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from bot.models import Task, User
from bot.recurrence import (
    MONTH_GENITIVE,
    MONTH_NOMINATIVE,
    format_date_ru,
    format_schedule_ru,
)

TIMEZONE_LABELS = {
    "Asia/Tashkent": "Ташкент (UTC+5)",
    "Asia/Almaty": "Алматы (UTC+5)",
    "Europe/Moscow": "Москва (UTC+3)",
    "Europe/Kiev": "Киев (UTC+2)",
    "Europe/Minsk": "Минск (UTC+3)",
    "Asia/Yekaterinburg": "Екатеринбург (UTC+5)",
    "Asia/Novosibirsk": "Новосибирск (UTC+7)",
}


def user_now(tz_name: str) -> datetime:
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("Asia/Tashkent")
    return datetime.now(tz)


def user_today(tz_name: str) -> date:
    return user_now(tz_name).date()


def format_tz_label(tz_name: str) -> str:
    return TIMEZONE_LABELS.get(tz_name, tz_name)


def welcome_text(first_name: str) -> str:
    name = html.escape(first_name) if first_name else "друг"
    return (
        f"Привет, <b>{name}</b>! 🌷\n\n"
        "Я помогу помнить обо всех важных делах на каждый день.\n\n"
        "• <b>📋 Сегодня</b> — список дел на сегодня с галочками\n"
        "• <b>➕ Добавить</b> — новая задача (на дату, каждый день, по дням недели или по числам месяца)\n"
        "• <b>📅 Календарь</b> — выбрать любой день и посмотреть или запланировать дела\n"
        "• <b>📝 Все задачи</b> — просмотреть, изменить или удалить задачи\n"
        "• <b>⚙️ Настройки</b> — время утреннего напоминания и часовой пояс\n\n"
        "Каждое утро я буду присылать аккуратный список задач, где можно отмечать выполненное прямо нажатием на кнопку ✅"
    )


def help_text() -> str:
    return (
        "<b>Как пользоваться ботом:</b>\n\n"
        "1. Нажмите <b>➕ Добавить</b>, напишите дело и выберите, когда о нём напоминать.\n"
        "2. В разделе <b>📋 Сегодня</b> нажимайте на задачу, чтобы поставить или снять галочку ✅.\n"
        "3. В разделе <b>📅 Календарь</b> выберите любую дату, чтобы посмотреть планы или добавить новое дело на этот день.\n"
        "4. В разделе <b>📝 Все задачи</b> любую задачу можно поправить, поставить на паузу или удалить.\n\n"
        "Если запутались в шаге — просто нажмите <b>❌ Отмена</b>."
    )


def day_heading_label(target: date, today: date) -> str:
    if target == today:
        return f"Сегодня · {format_date_ru(target)}"
    if target == today + timedelta(days=1):
        return f"Завтра · {format_date_ru(target)}"
    if target == today - timedelta(days=1):
        return f"Вчера · {format_date_ru(target)}"
    return format_date_ru(target)


def render_checklist_text(
    items: list[tuple[Task, bool]],
    target: date,
    today: date,
    *,
    is_morning_digest: bool = False,
) -> str:
    header_icon = "☀️" if is_morning_digest else "📋"
    greeting = "Доброе утро! Вот дела на сегодня:\n" if is_morning_digest else ""
    heading = day_heading_label(target, today)

    if not items:
        return (
            f"{greeting}{header_icon} <b>{heading}</b>\n\n"
            "На этот день задач пока нет — можно спокойно отдохнуть или добавить новое дело 🌿"
        )

    done_count = sum(1 for _, done in items if done)
    total = len(items)

    lines = [f"{greeting}{header_icon} <b>{heading}</b>"]
    if done_count == total:
        lines.append(f"🎉 <b>Все дела выполнены ({done_count} из {total})! Молодец!</b>")
    else:
        lines.append(f"Выполнено: <b>{done_count} из {total}</b>")

    lines.append("")
    lines.append("Нажимайте на кнопки ниже, чтобы отмечать галочками:")

    return "\n".join(lines)


def render_calendar_text(year: int, month: int) -> str:
    return (
        f"📅 <b>{MONTH_NOMINATIVE[month]} {year}</b>\n\n"
        "• Точка (<code>5•</code>) — на этот день есть задачи\n"
        "• Галочка (<code>5✓</code>) — все задачи выполнены\n"
        "• Скобки (<code>[22]</code>) — сегодня\n\n"
        "Нажмите на любое число, чтобы открыть список или добавить дело:"
    )


def render_task_card(task: Task) -> str:
    status = "Активна ✅" if task.is_active else "На паузе ⏸"
    time_line = f"⏰ Напоминание: <b>в {task.remind_time}</b>" if task.remind_time else "⏰ Время: только в утреннем списке"
    return (
        f"<b>{html.escape(task.title)}</b>\n\n"
        f"🔁 {format_schedule_ru(task)}\n"
        f"{time_line}\n"
        f"Состояние: {status}"
    )


def render_all_tasks_text(tasks: list[Task]) -> str:
    if not tasks:
        return (
            "📝 <b>Все задачи</b>\n\n"
            "У вас пока нет ни одной задачи. Нажмите <b>➕ Добавить</b>, чтобы создать первую!"
        )
    active = sum(1 for t in tasks if t.is_active)
    paused = len(tasks) - active
    summary = f"Всего задач: <b>{len(tasks)}</b> (активных: {active}"
    if paused:
        summary += f", на паузе: {paused}"
    summary += ")"
    return (
        f"📝 <b>Все задачи</b>\n{summary}\n\n"
        "Нажмите на задачу, чтобы посмотреть подробности, изменить или удалить:"
    )


def render_settings_text(user: User) -> str:
    now_local = user_now(user.timezone)
    morning_state = f"Включено ({user.morning_time})" if user.morning_enabled else "Выключено ⏸"
    return (
        "⚙️ <b>Настройки</b>\n\n"
        f"☀️ Утренний список: <b>{morning_state}</b>\n"
        f"🌍 Часовой пояс: <b>{html.escape(format_tz_label(user.timezone))}</b>\n"
        f"🕒 Сейчас у вас: <b>{now_local.strftime('%H:%M')}</b> ({now_local.day} {MONTH_GENITIVE[now_local.month]})"
    )
