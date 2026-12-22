"""Daily checklist display, checkbox toggling, and day navigation."""

from __future__ import annotations

from datetime import date

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.handlers.common import safe_edit_text
from bot.keyboards import BTN_TODAY, checklist_kb, key_to_date
from bot.models import User
from bot.repository import Repository
from bot.texts import render_checklist_text, user_today

router = Router()


async def send_day_checklist(
    message: Message,
    repo: Repository,
    db_user: User,
    target: date,
    *,
    edit: bool = False,
) -> None:
    today = user_today(db_user.timezone)
    items = await repo.get_tasks_for_date(db_user.id, target)
    text = render_checklist_text(items, target, today)
    kb = checklist_kb(items, target, show_back_to_calendar=True)
    if edit:
        await safe_edit_text(message, text, reply_markup=kb)
    else:
        await message.answer(text, reply_markup=kb)


@router.message(F.text == BTN_TODAY)
@router.message(Command("today"))
async def cmd_today(
    message: Message, state: FSMContext, repo: Repository, db_user: User
) -> None:
    await state.clear()
    today = user_today(db_user.timezone)
    await send_day_checklist(message, repo, db_user, today, edit=False)


@router.callback_query(F.data == "go:today")
async def cb_go_today(
    callback: CallbackQuery, state: FSMContext, repo: Repository, db_user: User
) -> None:
    await state.clear()
    if callback.message:
        today = user_today(db_user.timezone)
        await send_day_checklist(callback.message, repo, db_user, today, edit=True)
    await callback.answer()


@router.callback_query(F.data.startswith("day:"))
async def cb_show_day(
    callback: CallbackQuery, repo: Repository, db_user: User
) -> None:
    raw_date = callback.data.split(":", 1)[1]
    target = key_to_date(raw_date)
    if callback.message:
        await send_day_checklist(callback.message, repo, db_user, target, edit=True)
    await callback.answer()


@router.callback_query(F.data.startswith("tgl:"))
async def cb_toggle_task(
    callback: CallbackQuery, repo: Repository, db_user: User
) -> None:
    _, raw_task_id, raw_date = callback.data.split(":", 2)
    task_id = int(raw_task_id)
    target = key_to_date(raw_date)

    new_state = await repo.toggle_completion(task_id, db_user.id, target)
    if new_state is None:
        await callback.answer("Эта задача уже удалена.", show_alert=True)
        return

    if callback.message:
        await send_day_checklist(callback.message, repo, db_user, target, edit=True)

    await callback.answer("Готово! ✅" if new_state else "Галочка снята")


@router.callback_query(F.data.startswith("rdone:"))
async def cb_reminder_done(
    callback: CallbackQuery, repo: Repository, db_user: User
) -> None:
    _, raw_task_id, raw_date = callback.data.split(":", 2)
    task_id = int(raw_task_id)
    target = key_to_date(raw_date)

    ok = await repo.mark_completed(task_id, db_user.id, target)
    if not ok:
        await callback.answer("Задача не найдена.", show_alert=True)
        return

    if callback.message:
        original = callback.message.html_text or ""
        if "Выполнено!" not in original:
            await safe_edit_text(
                callback.message,
                f"{original}\n\n✅ <b>Отмечено как выполненное!</b>",
                reply_markup=None,
            )
    await callback.answer("Отлично! Выполнено ✅")
