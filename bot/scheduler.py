"""Idempotent reminder dispatcher for both APScheduler (polling) and HTTP cron (webhook)."""

from __future__ import annotations

import html
import logging
from datetime import datetime

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from bot.keyboards import checklist_kb, reminder_done_kb
from bot.repository import Repository
from bot.texts import render_checklist_text, user_now

logger = logging.getLogger(__name__)


def _minutes_since_midnight(hhmm: str) -> int | None:
    try:
        h, m = hhmm.strip().split(":", 1)
        hour, minute = int(h), int(m)
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return hour * 60 + minute
    except Exception:
        return None
    return None


def _is_within_window(now_local: datetime, target_hhmm: str, window_minutes: int) -> bool:
    target_min = _minutes_since_midnight(target_hhmm)
    if target_min is None:
        return False
    now_min = now_local.hour * 60 + now_local.minute
    diff = now_min - target_min
    return 0 <= diff <= window_minutes


async def run_due_notifications(
    bot: Bot,
    repo: Repository,
    *,
    morning_window_minutes: int = 120,
    task_window_minutes: int = 15,
) -> dict[str, int]:
    """Check all users and send any due morning checklists and timed task reminders.

    Uses SentNotification unique constraints so repeated invocations (cron retries,
    server restarts) never send duplicate messages.
    """
    stats = {"morning_sent": 0, "task_sent": 0, "errors": 0}
    users = await repo.list_users()

    for user in users:
        now_local = user_now(user.timezone)
        today = now_local.date()

        # 1. Daily morning digest
        if user.morning_enabled and _is_within_window(
            now_local, user.morning_time, morning_window_minutes
        ):
            items = await repo.get_tasks_for_date(user.id, today)
            if items:
                claimed = await repo.claim_notification(user.id, "morning", today)
                if claimed:
                    text = render_checklist_text(
                        items, today, today, is_morning_digest=True
                    )
                    kb = checklist_kb(items, today, show_back_to_calendar=True)
                    try:
                        await bot.send_message(user.id, text, reply_markup=kb)
                        stats["morning_sent"] += 1
                    except TelegramForbiddenError:
                        logger.info("User %s blocked the bot; skipping morning digest", user.id)
                    except TelegramRetryAfter as exc:
                        logger.warning("Rate limited sending morning digest: %s", exc)
                        stats["errors"] += 1
                    except Exception:
                        logger.exception("Failed sending morning digest to %s", user.id)
                        stats["errors"] += 1

        # 2. Individual timed task reminders
        items = await repo.get_tasks_for_date(user.id, today)
        for task, done in items:
            if done or not task.remind_time:
                continue
            if not _is_within_window(now_local, task.remind_time, task_window_minutes):
                continue

            notif_key = f"task:{task.id}:{task.remind_time}"
            claimed = await repo.claim_notification(user.id, notif_key, today)
            if not claimed:
                continue

            text = (
                f"⏰ <b>Напоминание ({task.remind_time})</b>\n\n"
                f"{html.escape(task.title)}"
            )
            kb = reminder_done_kb(task.id, today)
            try:
                await bot.send_message(user.id, text, reply_markup=kb)
                stats["task_sent"] += 1
            except TelegramForbiddenError:
                logger.info("User %s blocked the bot; skipping reminder %s", user.id, task.id)
            except Exception:
                logger.exception("Failed sending reminder %s to %s", task.id, user.id)
                stats["errors"] += 1

    return stats


def start_polling_scheduler(bot: Bot, repo: Repository) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        run_due_notifications,
        trigger="interval",
        seconds=60,
        kwargs={"bot": bot, "repo": repo},
        id="due_notifications",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    return scheduler
