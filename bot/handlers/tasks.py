"""Task creation wizard, full task list, detail card, editing, pause, and deletion."""

from __future__ import annotations

import html
from datetime import date

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot.handlers.common import parse_time_hhmm, safe_edit_text
from bot.keyboards import (
    BTN_ADD,
    BTN_ALL_TASKS,
    all_tasks_kb,
    calendar_kb,
    cancel_kb,
    confirm_delete_kb,
    key_to_date,
    main_menu_kb,
    month_days_picker_kb,
    recurrence_type_kb,
    remind_time_picker_kb,
    task_card_kb,
    weekdays_picker_kb,
    year_day_picker_kb,
    year_month_picker_kb,
)
from bot.models import Task, User
from bot.recurrence import MONTH_NOMINATIVE, format_date_short, format_schedule_ru
from bot.repository import Repository
from bot.states import AddTaskSG, EditTaskSG
from bot.texts import render_all_tasks_text, render_task_card, user_today

router = Router()


def _recurrence_with_preset_kb(preset_date: date | None) -> InlineKeyboardMarkup:
    kb = recurrence_type_kb(prefix="rt")
    if preset_date is None:
        return kb
    label = f"✅ Только на {format_date_short(preset_date)}"
    rows = [[InlineKeyboardButton(text=label, callback_data="rt:preset")]] + kb.inline_keyboard
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _show_task_card(
    message: Message, task: Task, *, edit: bool = False
) -> None:
    text = render_task_card(task)
    kb = task_card_kb(task)
    if edit:
        await safe_edit_text(message, text, reply_markup=kb)
    else:
        await message.answer(text, reply_markup=kb)


async def _show_all_tasks(
    message: Message, repo: Repository, user_id: int, *, edit: bool = False
) -> None:
    tasks = await repo.list_user_tasks(user_id, active_only=False)
    text = render_all_tasks_text(tasks)
    kb = all_tasks_kb(tasks)
    if edit:
        await safe_edit_text(message, text, reply_markup=kb)
    else:
        await message.answer(text, reply_markup=kb)


# ── Start adding task ────────────────────────────────────────────────────────


@router.message(F.text == BTN_ADD)
@router.message(Command("add"))
async def cmd_add_task(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(AddTaskSG.waiting_title)
    await message.answer(
        "Напишите название дела, например:\n"
        "<i>«Выпить витамины»</i> или <i>«Оплатить интернет»</i>",
        reply_markup=cancel_kb(),
    )


@router.message(F.text == BTN_ALL_TASKS)
@router.message(Command("tasks"))
async def cmd_all_tasks(
    message: Message, state: FSMContext, repo: Repository, db_user: User
) -> None:
    await state.clear()
    await _show_all_tasks(message, repo, db_user.id, edit=False)


@router.callback_query(F.data == "add:start")
async def cb_add_start(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(AddTaskSG.waiting_title)
    if callback.message:
        await callback.message.answer(
            "Напишите название дела, например:\n"
            "<i>«Выпить витамины»</i> или <i>«Оплатить интернет»</i>",
            reply_markup=cancel_kb(),
        )
    await callback.answer()


@router.callback_query(F.data == "add:once")
async def cb_add_once(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await state.update_data(preset_type="once")
    await state.set_state(AddTaskSG.waiting_title)
    if callback.message:
        await callback.message.answer(
            "Напишите название дела, которое нужно запланировать на дату:",
            reply_markup=cancel_kb(),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("addd:"))
async def cb_add_on_date(callback: CallbackQuery, state: FSMContext) -> None:
    raw = callback.data.split(":", 1)[1]
    target = key_to_date(raw)
    await state.clear()
    await state.update_data(preset_date=target.isoformat())
    await state.set_state(AddTaskSG.waiting_title)
    if callback.message:
        await callback.message.answer(
            f"Добавляем задачу на <b>{format_date_short(target)}</b>.\n"
            "Напишите, что нужно сделать:",
            reply_markup=cancel_kb(),
        )
    await callback.answer()


@router.message(AddTaskSG.waiting_title)
async def msg_add_title(
    message: Message, state: FSMContext, db_user: User
) -> None:
    title = (message.text or "").strip()
    if not title or len(title) > 200:
        await message.answer("Пожалуйста, напишите короткое название задачи (до 200 символов).")
        return

    data = await state.get_data()
    await state.update_data(title=title)

    preset_type = data.get("preset_type")
    if preset_type == "once":
        today = user_today(db_user.timezone)
        await state.set_state(AddTaskSG.choosing_once_date)
        await message.answer(
            f"Задача: <b>{html.escape(title)}</b>\n\nВыберите дату в календаре:",
            reply_markup=calendar_kb(
                today.year,
                today.month,
                today,
                mode="pick",
                callback_prefix="pd",
                month_nav_prefix="pcal",
            ),
        )
        return

    preset_date_raw = data.get("preset_date")
    preset_date = date.fromisoformat(preset_date_raw) if preset_date_raw else None
    await state.set_state(AddTaskSG.choosing_type)
    await message.answer(
        f"Задача: <b>{html.escape(title)}</b>\n\nКак часто нужно напоминать?",
        reply_markup=_recurrence_with_preset_kb(preset_date),
    )


# ── Choose recurrence type (Add or Edit) ─────────────────────────────────────


@router.callback_query(AddTaskSG.choosing_type, F.data.startswith("rt:"))
async def cb_add_recurrence_type(
    callback: CallbackQuery, state: FSMContext, db_user: User
) -> None:
    choice = callback.data.split(":", 1)[1]
    today = user_today(db_user.timezone)
    data = await state.get_data()

    if choice == "preset" and data.get("preset_date"):
        chosen = date.fromisoformat(data["preset_date"])
        await state.update_data(recurrence_type="once", start_date=chosen.isoformat())
        await state.set_state(AddTaskSG.choosing_time)
        if callback.message:
            await safe_edit_text(
                callback.message,
                f"Дата: <b>{format_date_short(chosen)}</b>\n\nНужно ли отдельное напоминание по времени?",
                reply_markup=remind_time_picker_kb(),
            )
        await callback.answer()
        return

    if choice == "once":
        await state.set_state(AddTaskSG.choosing_once_date)
        if callback.message:
            await safe_edit_text(
                callback.message,
                "Выберите дату в календаре:",
                reply_markup=calendar_kb(
                    today.year,
                    today.month,
                    today,
                    mode="pick",
                    callback_prefix="pd",
                    month_nav_prefix="pcal",
                ),
            )
    elif choice == "daily":
        await state.update_data(recurrence_type="daily", start_date=today.isoformat())
        await state.set_state(AddTaskSG.choosing_time)
        if callback.message:
            await safe_edit_text(
                callback.message,
                "🔁 Буду напоминать <b>каждый день</b>.\n\nНужно ли отдельное напоминание по времени?",
                reply_markup=remind_time_picker_kb(),
            )
    elif choice == "weekly":
        await state.update_data(selected_weekdays=[], recurrence_type="weekly")
        await state.set_state(AddTaskSG.choosing_weekdays)
        if callback.message:
            await safe_edit_text(
                callback.message,
                "Отметьте нужные дни недели и нажмите <b>✅ Готово</b>:",
                reply_markup=weekdays_picker_kb(set()),
            )
    elif choice == "monthly":
        await state.update_data(selected_month_days=[], recurrence_type="monthly")
        await state.set_state(AddTaskSG.choosing_month_days)
        if callback.message:
            await safe_edit_text(
                callback.message,
                "Выберите число (или несколько чисел) месяца и нажмите <b>✅ Готово</b>:\n"
                "<i>Если выбрать 31-е, в коротких месяцах задача появится в последний день месяца.</i>",
                reply_markup=month_days_picker_kb(set()),
            )
    elif choice == "yearly":
        await state.update_data(recurrence_type="yearly")
        await state.set_state(AddTaskSG.choosing_year_month)
        if callback.message:
            await safe_edit_text(
                callback.message,
                "Выберите месяц:",
                reply_markup=year_month_picker_kb(),
            )
    await callback.answer()


# ── Calendar date pick (for both AddTaskSG and EditTaskSG) ───────────────────


@router.callback_query(AddTaskSG.choosing_once_date, F.data.startswith("pcal:"))
@router.callback_query(EditTaskSG.choosing_once_date, F.data.startswith("pcal:"))
async def cb_pick_calendar_nav(
    callback: CallbackQuery, db_user: User
) -> None:
    _, raw_y, raw_m = callback.data.split(":", 2)
    today = user_today(db_user.timezone)
    if callback.message:
        await safe_edit_text(
            callback.message,
            "Выберите дату в календаре:",
            reply_markup=calendar_kb(
                int(raw_y),
                int(raw_m),
                today,
                mode="pick",
                callback_prefix="pd",
                month_nav_prefix="pcal",
            ),
        )
    await callback.answer()


@router.callback_query(AddTaskSG.choosing_once_date, F.data.startswith("pd:"))
async def cb_add_once_date_picked(callback: CallbackQuery, state: FSMContext) -> None:
    chosen = key_to_date(callback.data.split(":", 1)[1])
    await state.update_data(recurrence_type="once", start_date=chosen.isoformat())
    await state.set_state(AddTaskSG.choosing_time)
    if callback.message:
        await safe_edit_text(
            callback.message,
            f"📅 Дата: <b>{format_date_short(chosen)} {chosen.year}</b>\n\n"
            "Нужно ли отдельное напоминание по времени?",
            reply_markup=remind_time_picker_kb(),
        )
    await callback.answer()


# ── Weekday multi-picker (Add & Edit) ────────────────────────────────────────


@router.callback_query(AddTaskSG.choosing_weekdays, F.data.startswith("wdp:"))
@router.callback_query(EditTaskSG.choosing_weekdays, F.data.startswith("wdp:"))
async def cb_weekday_preset(callback: CallbackQuery, state: FSMContext) -> None:
    preset = callback.data.split(":", 1)[1]
    selected = [1, 2, 3, 4, 5] if preset == "wk" else [6, 7]
    await state.update_data(selected_weekdays=selected)
    if callback.message:
        await callback.message.edit_reply_markup(
            reply_markup=weekdays_picker_kb(set(selected))
        )
    await callback.answer()


@router.callback_query(AddTaskSG.choosing_weekdays, F.data.startswith("wd:"))
@router.callback_query(EditTaskSG.choosing_weekdays, F.data.startswith("wd:"))
async def cb_weekday_toggle(
    callback: CallbackQuery, state: FSMContext, repo: Repository, db_user: User
) -> None:
    value = callback.data.split(":", 1)[1]
    data = await state.get_data()
    selected = set(data.get("selected_weekdays", []))

    if value == "done":
        if not selected:
            await callback.answer("Выберите хотя бы один день недели", show_alert=True)
            return
        cur_state = await state.get_state()
        if cur_state == EditTaskSG.choosing_weekdays.state:
            task_id = data["edit_task_id"]
            task = await repo.update_task(
                task_id,
                db_user.id,
                recurrence_type="weekly",
                weekdays=sorted(selected),
                month_days=None,
                year_month=None,
                year_day=None,
                start_date=user_today(db_user.timezone),
            )
            await state.clear()
            if task and callback.message:
                await _show_task_card(callback.message, task, edit=True)
            await callback.answer("Расписание обновлено ✅")
            return

        today = user_today(db_user.timezone)
        await state.update_data(weekdays=sorted(selected), start_date=today.isoformat())
        await state.set_state(AddTaskSG.choosing_time)
        if callback.message:
            await safe_edit_text(
                callback.message,
                "Нужно ли отдельное напоминание по времени?",
                reply_markup=remind_time_picker_kb(),
            )
        await callback.answer()
        return

    day_num = int(value)
    if day_num in selected:
        selected.remove(day_num)
    else:
        selected.add(day_num)
    await state.update_data(selected_weekdays=sorted(selected))
    if callback.message:
        await callback.message.edit_reply_markup(reply_markup=weekdays_picker_kb(selected))
    await callback.answer()


# ── Month-day multi-picker (Add & Edit) ──────────────────────────────────────


@router.callback_query(AddTaskSG.choosing_month_days, F.data.startswith("md:"))
@router.callback_query(EditTaskSG.choosing_month_days, F.data.startswith("md:"))
async def cb_month_day_toggle(
    callback: CallbackQuery, state: FSMContext, repo: Repository, db_user: User
) -> None:
    value = callback.data.split(":", 1)[1]
    data = await state.get_data()
    selected = set(data.get("selected_month_days", []))

    if value == "done":
        if not selected:
            await callback.answer("Выберите хотя бы одно число месяца", show_alert=True)
            return
        cur_state = await state.get_state()
        if cur_state == EditTaskSG.choosing_month_days.state:
            task_id = data["edit_task_id"]
            task = await repo.update_task(
                task_id,
                db_user.id,
                recurrence_type="monthly",
                weekdays=None,
                month_days=sorted(selected),
                year_month=None,
                year_day=None,
                start_date=user_today(db_user.timezone),
            )
            await state.clear()
            if task and callback.message:
                await _show_task_card(callback.message, task, edit=True)
            await callback.answer("Расписание обновлено ✅")
            return

        today = user_today(db_user.timezone)
        await state.update_data(month_days=sorted(selected), start_date=today.isoformat())
        await state.set_state(AddTaskSG.choosing_time)
        if callback.message:
            await safe_edit_text(
                callback.message,
                "Нужно ли отдельное напоминание по времени?",
                reply_markup=remind_time_picker_kb(),
            )
        await callback.answer()
        return

    day_num = int(value)
    if day_num in selected:
        selected.remove(day_num)
    else:
        selected.add(day_num)
    await state.update_data(selected_month_days=sorted(selected))
    if callback.message:
        await callback.message.edit_reply_markup(reply_markup=month_days_picker_kb(selected))
    await callback.answer()


# ── Yearly month + day picker (Add & Edit) ───────────────────────────────────


@router.callback_query(AddTaskSG.choosing_year_month, F.data.startswith("ym:"))
@router.callback_query(EditTaskSG.choosing_year_month, F.data.startswith("ym:"))
async def cb_year_month_picked(callback: CallbackQuery, state: FSMContext) -> None:
    month = int(callback.data.split(":", 1)[1])
    await state.update_data(year_month=month)
    cur_state = await state.get_state()
    next_state = (
        EditTaskSG.choosing_year_day
        if cur_state == EditTaskSG.choosing_year_month.state
        else AddTaskSG.choosing_year_day
    )
    await state.set_state(next_state)
    if callback.message:
        await safe_edit_text(
            callback.message,
            f"Месяц: <b>{MONTH_NOMINATIVE[month]}</b>\nТеперь выберите число:",
            reply_markup=year_day_picker_kb(month),
        )
    await callback.answer()


@router.callback_query(AddTaskSG.choosing_year_day, F.data.startswith("yd:"))
@router.callback_query(EditTaskSG.choosing_year_day, F.data.startswith("yd:"))
async def cb_year_day_picked(
    callback: CallbackQuery, state: FSMContext, repo: Repository, db_user: User
) -> None:
    day = int(callback.data.split(":", 1)[1])
    data = await state.get_data()
    month = int(data["year_month"])
    today = user_today(db_user.timezone)

    cur_state = await state.get_state()
    if cur_state == EditTaskSG.choosing_year_day.state:
        task_id = data["edit_task_id"]
        task = await repo.update_task(
            task_id,
            db_user.id,
            recurrence_type="yearly",
            weekdays=None,
            month_days=None,
            year_month=month,
            year_day=day,
            start_date=today,
        )
        await state.clear()
        if task and callback.message:
            await _show_task_card(callback.message, task, edit=True)
        await callback.answer("Расписание обновлено ✅")
        return

    await state.update_data(year_day=day, start_date=today.isoformat())
    await state.set_state(AddTaskSG.choosing_time)
    if callback.message:
        await safe_edit_text(
            callback.message,
            "Нужно ли отдельное напоминание по времени?",
            reply_markup=remind_time_picker_kb(),
        )
    await callback.answer()


# ── Choose reminder time & save new task ─────────────────────────────────────


async def _finalize_new_task(
    message: Message,
    state: FSMContext,
    repo: Repository,
    db_user: User,
    remind_time: str | None,
) -> None:
    data = await state.get_data()
    task = await repo.create_task(
        user_id=db_user.id,
        title=data["title"],
        recurrence_type=data["recurrence_type"],
        start_date=date.fromisoformat(data["start_date"]),
        weekdays=data.get("weekdays"),
        month_days=data.get("month_days"),
        year_month=data.get("year_month"),
        year_day=data.get("year_day"),
        remind_time=remind_time,
    )
    await state.clear()
    time_text = f"⏰ Напоминание: <b>в {remind_time}</b>\n" if remind_time else ""
    await message.answer(
        f"Готово! Задача сохранена ✅\n\n"
        f"<b>{html.escape(task.title)}</b>\n"
        f"🔁 {format_schedule_ru(task)}\n"
        f"{time_text}",
        reply_markup=main_menu_kb(),
    )


@router.callback_query(AddTaskSG.choosing_time, F.data.startswith("tm:"))
async def cb_add_time(
    callback: CallbackQuery, state: FSMContext, repo: Repository, db_user: User
) -> None:
    value = callback.data.split(":", 1)[1]
    if value == "custom":
        await state.set_state(AddTaskSG.waiting_custom_time)
        if callback.message:
            await callback.message.answer(
                "Напишите время в формате ЧЧ:ММ, например <b>10:30</b>:",
                reply_markup=cancel_kb(),
            )
        await callback.answer()
        return

    remind_time = None if value == "none" else value
    if callback.message:
        await safe_edit_text(callback.message, "Сохраняю задачу…")
        await _finalize_new_task(callback.message, state, repo, db_user, remind_time)
    await callback.answer("Сохранено ✅")


@router.message(AddTaskSG.waiting_custom_time)
async def msg_add_custom_time(
    message: Message, state: FSMContext, repo: Repository, db_user: User
) -> None:
    parsed = parse_time_hhmm(message.text or "")
    if parsed is None:
        await message.answer("Не получилось понять время. Напишите, например, <b>09:30</b> или <b>14:00</b>.")
        return
    await _finalize_new_task(message, state, repo, db_user, parsed)


# ── All tasks list & task card ───────────────────────────────────────────────


@router.callback_query(F.data == "go:tasks")
async def cb_go_tasks(
    callback: CallbackQuery, state: FSMContext, repo: Repository, db_user: User
) -> None:
    await state.clear()
    if callback.message:
        await _show_all_tasks(callback.message, repo, db_user.id, edit=True)
    await callback.answer()


@router.callback_query(F.data.startswith("tsk:"))
async def cb_show_task(
    callback: CallbackQuery, repo: Repository, db_user: User
) -> None:
    task_id = int(callback.data.split(":", 1)[1])
    task = await repo.get_task(task_id, db_user.id)
    if task is None:
        await callback.answer("Задача не найдена.", show_alert=True)
        return
    if callback.message:
        await _show_task_card(callback.message, task, edit=True)
    await callback.answer()


# ── Edit task fields ─────────────────────────────────────────────────────────


@router.callback_query(F.data.startswith("ep:"))
async def cb_toggle_pause(
    callback: CallbackQuery, repo: Repository, db_user: User
) -> None:
    task_id = int(callback.data.split(":", 1)[1])
    task = await repo.get_task(task_id, db_user.id)
    if task is None:
        await callback.answer("Задача не найдена.", show_alert=True)
        return
    updated = await repo.update_task(task_id, db_user.id, is_active=not task.is_active)
    if updated and callback.message:
        await _show_task_card(callback.message, updated, edit=True)
    await callback.answer("Включено ▶️" if updated and updated.is_active else "На паузе ⏸")


@router.callback_query(F.data.startswith("et:"))
async def cb_edit_title_start(callback: CallbackQuery, state: FSMContext) -> None:
    task_id = int(callback.data.split(":", 1)[1])
    await state.clear()
    await state.update_data(edit_task_id=task_id)
    await state.set_state(EditTaskSG.waiting_title)
    if callback.message:
        await callback.message.answer(
            "Напишите новое название для этой задачи:",
            reply_markup=cancel_kb(),
        )
    await callback.answer()


@router.message(EditTaskSG.waiting_title)
async def msg_edit_title(
    message: Message, state: FSMContext, repo: Repository, db_user: User
) -> None:
    title = (message.text or "").strip()
    if not title or len(title) > 200:
        await message.answer("Напишите название до 200 символов.")
        return
    data = await state.get_data()
    task = await repo.update_task(data["edit_task_id"], db_user.id, title=title)
    await state.clear()
    if task is None:
        await message.answer("Задача не найдена.", reply_markup=main_menu_kb())
        return
    await message.answer("Название обновлено ✅", reply_markup=main_menu_kb())
    await _show_task_card(message, task, edit=False)


@router.callback_query(F.data.startswith("em:"))
async def cb_edit_time_start(callback: CallbackQuery, state: FSMContext) -> None:
    task_id = int(callback.data.split(":", 1)[1])
    await state.clear()
    await state.update_data(edit_task_id=task_id)
    await state.set_state(EditTaskSG.waiting_custom_time)
    if callback.message:
        await callback.message.answer(
            "Напишите время напоминания (например <b>10:30</b>) или слово <b>нет</b>, "
            "чтобы убрать отдельное напоминание:",
            reply_markup=cancel_kb(),
        )
    await callback.answer()


@router.message(EditTaskSG.waiting_custom_time)
async def msg_edit_time(
    message: Message, state: FSMContext, repo: Repository, db_user: User
) -> None:
    raw = (message.text or "").strip().lower()
    if raw in ("нет", "без", "-", "убрать"):
        remind_time = None
    else:
        remind_time = parse_time_hhmm(raw)
        if remind_time is None:
            await message.answer("Не поняла время. Напишите, например, <b>09:30</b> или <b>нет</b>.")
            return
    data = await state.get_data()
    task = await repo.update_task(data["edit_task_id"], db_user.id, remind_time=remind_time)
    await state.clear()
    if task is None:
        await message.answer("Задача не найдена.", reply_markup=main_menu_kb())
        return
    await message.answer("Время напоминания обновлено ✅", reply_markup=main_menu_kb())
    await _show_task_card(message, task, edit=False)


@router.callback_query(F.data.startswith("es:"))
async def cb_edit_schedule_start(callback: CallbackQuery, state: FSMContext) -> None:
    task_id = int(callback.data.split(":", 1)[1])
    await state.clear()
    await state.update_data(edit_task_id=task_id)
    await state.set_state(EditTaskSG.choosing_type)
    if callback.message:
        await safe_edit_text(
            callback.message,
            "Выберите новое расписание для задачи:",
            reply_markup=recurrence_type_kb(prefix="ert"),
        )
    await callback.answer()


@router.callback_query(EditTaskSG.choosing_type, F.data.startswith("ert:"))
async def cb_edit_recurrence_type(
    callback: CallbackQuery, state: FSMContext, repo: Repository, db_user: User
) -> None:
    choice = callback.data.split(":", 1)[1]
    data = await state.get_data()
    task_id = data["edit_task_id"]
    today = user_today(db_user.timezone)

    if choice == "daily":
        task = await repo.update_task(
            task_id,
            db_user.id,
            recurrence_type="daily",
            weekdays=None,
            month_days=None,
            year_month=None,
            year_day=None,
            start_date=today,
        )
        await state.clear()
        if task and callback.message:
            await _show_task_card(callback.message, task, edit=True)
        await callback.answer("Расписание обновлено ✅")
        return

    if choice == "once":
        await state.set_state(EditTaskSG.choosing_once_date)
        if callback.message:
            await safe_edit_text(
                callback.message,
                "Выберите дату в календаре:",
                reply_markup=calendar_kb(
                    today.year,
                    today.month,
                    today,
                    mode="pick",
                    callback_prefix="pd",
                    month_nav_prefix="pcal",
                ),
            )
    elif choice == "weekly":
        await state.update_data(selected_weekdays=[])
        await state.set_state(EditTaskSG.choosing_weekdays)
        if callback.message:
            await safe_edit_text(
                callback.message,
                "Отметьте дни недели и нажмите <b>✅ Готово</b>:",
                reply_markup=weekdays_picker_kb(set()),
            )
    elif choice == "monthly":
        await state.update_data(selected_month_days=[])
        await state.set_state(EditTaskSG.choosing_month_days)
        if callback.message:
            await safe_edit_text(
                callback.message,
                "Выберите числа месяца и нажмите <b>✅ Готово</b>:",
                reply_markup=month_days_picker_kb(set()),
            )
    elif choice == "yearly":
        await state.set_state(EditTaskSG.choosing_year_month)
        if callback.message:
            await safe_edit_text(
                callback.message,
                "Выберите месяц:",
                reply_markup=year_month_picker_kb(),
            )
    await callback.answer()


@router.callback_query(EditTaskSG.choosing_once_date, F.data.startswith("pd:"))
async def cb_edit_once_date_picked(
    callback: CallbackQuery, state: FSMContext, repo: Repository, db_user: User
) -> None:
    chosen = key_to_date(callback.data.split(":", 1)[1])
    data = await state.get_data()
    task = await repo.update_task(
        data["edit_task_id"],
        db_user.id,
        recurrence_type="once",
        weekdays=None,
        month_days=None,
        year_month=None,
        year_day=None,
        start_date=chosen,
    )
    await state.clear()
    if task and callback.message:
        await _show_task_card(callback.message, task, edit=True)
    await callback.answer("Дата обновлена ✅")


# ── Delete task with confirmation ────────────────────────────────────────────


@router.callback_query(F.data.startswith("delc:"))
async def cb_delete_confirm(callback: CallbackQuery) -> None:
    task_id = int(callback.data.split(":", 1)[1])
    if callback.message:
        await safe_edit_text(
            callback.message,
            "Точно удалить эту задачу? Отменить это действие будет нельзя.",
            reply_markup=confirm_delete_kb(task_id),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("del:"))
async def cb_delete_task(
    callback: CallbackQuery, repo: Repository, db_user: User
) -> None:
    task_id = int(callback.data.split(":", 1)[1])
    deleted = await repo.delete_task(task_id, db_user.id)
    if callback.message:
        await _show_all_tasks(callback.message, repo, db_user.id, edit=True)
    await callback.answer("Задача удалена 🗑" if deleted else "Уже удалена")
