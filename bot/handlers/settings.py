"""User settings handlers (morning reminder time, on/off toggle, timezone)."""

from __future__ import annotations

from zoneinfo import ZoneInfo

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.handlers.common import parse_time_hhmm, safe_edit_text
from bot.keyboards import (
    BTN_SETTINGS,
    cancel_kb,
    main_menu_kb,
    settings_kb,
    timezone_kb,
)
from bot.models import User
from bot.repository import Repository
from bot.states import SettingsSG
from bot.texts import render_settings_text

router = Router()


async def _show_settings(message: Message, user: User, *, edit: bool = False) -> None:
    text = render_settings_text(user)
    kb = settings_kb(user)
    if edit:
        await safe_edit_text(message, text, reply_markup=kb)
    else:
        await message.answer(text, reply_markup=kb)


@router.message(F.text == BTN_SETTINGS)
@router.message(Command("settings"))
async def cmd_settings(
    message: Message, state: FSMContext, db_user: User
) -> None:
    await state.clear()
    await _show_settings(message, db_user, edit=False)


@router.callback_query(F.data == "go:settings")
async def cb_go_settings(
    callback: CallbackQuery, state: FSMContext, db_user: User
) -> None:
    await state.clear()
    if callback.message:
        await _show_settings(callback.message, db_user, edit=True)
    await callback.answer()


@router.callback_query(F.data == "stog")
async def cb_toggle_morning(
    callback: CallbackQuery, repo: Repository, db_user: User
) -> None:
    updated = await repo.update_user_settings(
        db_user.id, morning_enabled=not db_user.morning_enabled
    )
    if updated and callback.message:
        await _show_settings(callback.message, updated, edit=True)
    await callback.answer(
        "Утренний список включён ✅" if updated and updated.morning_enabled else "Выключено ⏸"
    )


@router.callback_query(F.data.startswith("sm:"))
async def cb_set_morning_time(
    callback: CallbackQuery, state: FSMContext, repo: Repository, db_user: User
) -> None:
    value = callback.data.split(":", 1)[1]
    if value == "custom":
        await state.set_state(SettingsSG.waiting_morning_time)
        if callback.message:
            await callback.message.answer(
                "Напишите время утреннего списка, например <b>08:30</b>:",
                reply_markup=cancel_kb(),
            )
        await callback.answer()
        return

    updated = await repo.update_user_settings(
        db_user.id, morning_time=value, morning_enabled=True
    )
    if updated and callback.message:
        await _show_settings(callback.message, updated, edit=True)
    await callback.answer(f"Утренний список в {value} ✅")


@router.message(SettingsSG.waiting_morning_time)
async def msg_custom_morning_time(
    message: Message, state: FSMContext, repo: Repository, db_user: User
) -> None:
    parsed = parse_time_hhmm(message.text or "")
    if parsed is None:
        await message.answer("Не получилось понять время. Напишите, например, <b>08:30</b>.")
        return
    updated = await repo.update_user_settings(
        db_user.id, morning_time=parsed, morning_enabled=True
    )
    await state.clear()
    await message.answer(f"Готово! Утренний список будет приходить в <b>{parsed}</b> ✅", reply_markup=main_menu_kb())
    if updated:
        await _show_settings(message, updated, edit=False)


@router.callback_query(F.data == "stz:menu")
async def cb_tz_menu(callback: CallbackQuery) -> None:
    if callback.message:
        await safe_edit_text(
            callback.message,
            "Выберите ваш часовой пояс:",
            reply_markup=timezone_kb(),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("tz:"))
async def cb_set_tz(
    callback: CallbackQuery, state: FSMContext, repo: Repository, db_user: User
) -> None:
    tz_name = callback.data.split(":", 1)[1]
    if tz_name == "custom":
        await state.set_state(SettingsSG.waiting_timezone)
        if callback.message:
            await callback.message.answer(
                "Напишите название часового пояса, например <code>Asia/Samarkand</code> или <code>Europe/Berlin</code>:",
                reply_markup=cancel_kb(),
            )
        await callback.answer()
        return

    updated = await repo.update_user_settings(db_user.id, timezone=tz_name)
    if updated and callback.message:
        await _show_settings(callback.message, updated, edit=True)
    await callback.answer("Часовой пояс сохранён ✅")


@router.message(SettingsSG.waiting_timezone)
async def msg_custom_tz(
    message: Message, state: FSMContext, repo: Repository, db_user: User
) -> None:
    tz_name = (message.text or "").strip()
    try:
        ZoneInfo(tz_name)
    except Exception:
        await message.answer(
            "Такой часовой пояс не найден. Попробуйте, например, <code>Asia/Tashkent</code> или <code>Europe/Moscow</code>."
        )
        return
    updated = await repo.update_user_settings(db_user.id, timezone=tz_name)
    await state.clear()
    await message.answer("Часовой пояс обновлён ✅", reply_markup=main_menu_kb())
    if updated:
        await _show_settings(message, updated, edit=False)
