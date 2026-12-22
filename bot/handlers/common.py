"""Common middleware, /start, /help, cancel, and shared helpers."""

from __future__ import annotations

import re
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, TelegramObject

from bot.config import Settings
from bot.keyboards import BTN_CANCEL, main_menu_kb
from bot.repository import Repository
from bot.texts import help_text, welcome_text

router = Router()

_TIME_RE = re.compile(r"^\s*(\d{1,2})\s*[:.\-\s]\s*(\d{2})\s*$")


def parse_time_hhmm(raw: str) -> str | None:
    """Parse flexible time strings like '8:05', '08:05', '8.30' into 'HH:MM'."""
    match = _TIME_RE.match(raw)
    if not match:
        return None
    hour, minute = int(match.group(1)), int(match.group(2))
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return f"{hour:02d}:{minute:02d}"


async def safe_edit_text(message: Message, text: str, reply_markup: Any = None) -> None:
    try:
        await message.edit_text(text, reply_markup=reply_markup)
    except TelegramBadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            raise


class AccessAndUserMiddleware(BaseMiddleware):
    """Optionally restricts bot access to ALLOWED_USER_IDS and ensures user record exists."""

    def __init__(self, settings: Settings, repo: Repository) -> None:
        self._settings = settings
        self._repo = repo

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user = getattr(event, "from_user", None)
        if tg_user is not None:
            allowed = self._settings.allowed_user_ids
            if allowed and tg_user.id not in allowed:
                if isinstance(event, Message):
                    await event.answer("Извините, этот бот личный и настроен только для владельца.")
                elif isinstance(event, CallbackQuery):
                    await event.answer("Доступ ограничен.", show_alert=True)
                return None

            user = await self._repo.get_or_create_user(
                user_id=tg_user.id,
                first_name=tg_user.first_name or "",
                default_timezone=self._settings.default_timezone,
                default_morning_time=self._settings.default_morning_time,
            )
            data["db_user"] = user
            data["repo"] = self._repo
            data["settings"] = self._settings

        return await handler(event, data)


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    first_name = message.from_user.first_name if message.from_user else ""
    await message.answer(welcome_text(first_name), reply_markup=main_menu_kb())


@router.message(Command("help"))
async def cmd_help(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(help_text(), reply_markup=main_menu_kb())


@router.callback_query(F.data == "go:help")
async def cb_help(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    if callback.message:
        await callback.message.answer(help_text(), reply_markup=main_menu_kb())
    await callback.answer()


@router.message(F.text == BTN_CANCEL)
@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Отменено. Возвращаемся в главное меню.", reply_markup=main_menu_kb())


@router.callback_query(F.data == "cancel")
async def cb_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    if callback.message:
        await safe_edit_text(callback.message, "Отменено.")
        await callback.message.answer("Чем помочь дальше?", reply_markup=main_menu_kb())
    await callback.answer("Отменено")


@router.callback_query(F.data == "noop")
async def cb_noop(callback: CallbackQuery) -> None:
    await callback.answer()
