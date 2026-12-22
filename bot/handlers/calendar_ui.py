"""Interactive inline calendar view."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.handlers.common import safe_edit_text
from bot.keyboards import BTN_CALENDAR, calendar_kb
from bot.models import User
from bot.repository import Repository
from bot.texts import render_calendar_text, user_today

router = Router()


async def send_calendar(
    message: Message,
    repo: Repository,
    db_user: User,
    year: int,
    month: int,
    *,
    edit: bool = False,
) -> None:
    today = user_today(db_user.timezone)
    overview = await repo.get_month_overview(db_user.id, year, month)
    text = render_calendar_text(year, month)
    kb = calendar_kb(year, month, today, overview, mode="view")
    if edit:
        await safe_edit_text(message, text, reply_markup=kb)
    else:
        await message.answer(text, reply_markup=kb)


@router.message(F.text == BTN_CALENDAR)
@router.message(Command("calendar"))
async def cmd_calendar(
    message: Message, state: FSMContext, repo: Repository, db_user: User
) -> None:
    await state.clear()
    today = user_today(db_user.timezone)
    await send_calendar(message, repo, db_user, today.year, today.month, edit=False)


@router.callback_query(F.data.startswith("cal:"))
async def cb_calendar_month(
    callback: CallbackQuery, repo: Repository, db_user: User
) -> None:
    _, raw_y, raw_m = callback.data.split(":", 2)
    year, month = int(raw_y), int(raw_m)
    if callback.message:
        await send_calendar(callback.message, repo, db_user, year, month, edit=True)
    await callback.answer()
