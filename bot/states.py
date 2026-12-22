"""FSM states for adding/editing tasks and changing settings."""

from aiogram.fsm.state import State, StatesGroup


class AddTaskSG(StatesGroup):
    waiting_title = State()
    choosing_type = State()
    choosing_once_date = State()
    choosing_weekdays = State()
    choosing_month_days = State()
    choosing_year_month = State()
    choosing_year_day = State()
    choosing_time = State()
    waiting_custom_time = State()


class EditTaskSG(StatesGroup):
    waiting_title = State()
    waiting_custom_time = State()
    choosing_type = State()
    choosing_once_date = State()
    choosing_weekdays = State()
    choosing_month_days = State()
    choosing_year_month = State()
    choosing_year_day = State()


class SettingsSG(StatesGroup):
    waiting_morning_time = State()
    waiting_timezone = State()
