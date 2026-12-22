"""Async data access helpers."""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bot.models import SentNotification, Task, TaskCompletion, User
from bot.recurrence import format_int_list, task_occurs_on


class Repository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._sf = session_factory

    # ── Users ────────────────────────────────────────────────────────────────

    async def get_or_create_user(
        self,
        user_id: int,
        first_name: str = "",
        default_timezone: str = "Asia/Tashkent",
        default_morning_time: str = "08:00",
    ) -> User:
        async with self._sf() as session:
            user = await session.get(User, user_id)
            if user is None:
                user = User(
                    id=user_id,
                    first_name=first_name or "",
                    timezone=default_timezone,
                    morning_time=default_morning_time,
                    morning_enabled=True,
                )
                session.add(user)
                await session.commit()
                await session.refresh(user)
            elif first_name and user.first_name != first_name:
                user.first_name = first_name
                await session.commit()
            return user

    async def get_user(self, user_id: int) -> User | None:
        async with self._sf() as session:
            return await session.get(User, user_id)

    async def list_users(self) -> list[User]:
        async with self._sf() as session:
            result = await session.execute(select(User))
            return list(result.scalars().all())

    async def update_user_settings(
        self,
        user_id: int,
        *,
        timezone: str | None = None,
        morning_time: str | None = None,
        morning_enabled: bool | None = None,
    ) -> User | None:
        async with self._sf() as session:
            user = await session.get(User, user_id)
            if user is None:
                return None
            if timezone is not None:
                user.timezone = timezone
            if morning_time is not None:
                user.morning_time = morning_time
            if morning_enabled is not None:
                user.morning_enabled = morning_enabled
            await session.commit()
            await session.refresh(user)
            return user

    # ── Tasks ────────────────────────────────────────────────────────────────

    async def create_task(
        self,
        *,
        user_id: int,
        title: str,
        recurrence_type: str,
        start_date: date,
        weekdays: list[int] | None = None,
        month_days: list[int] | None = None,
        year_month: int | None = None,
        year_day: int | None = None,
        remind_time: str | None = None,
    ) -> Task:
        async with self._sf() as session:
            task = Task(
                user_id=user_id,
                title=title.strip(),
                recurrence_type=recurrence_type,
                weekdays=format_int_list(weekdays) if weekdays else None,
                month_days=format_int_list(month_days) if month_days else None,
                year_month=year_month,
                year_day=year_day,
                start_date=start_date,
                remind_time=remind_time,
                is_active=True,
            )
            session.add(task)
            await session.commit()
            await session.refresh(task)
            return task

    async def get_task(self, task_id: int, user_id: int) -> Task | None:
        async with self._sf() as session:
            stmt = select(Task).where(Task.id == task_id, Task.user_id == user_id)
            result = await session.execute(stmt)
            return result.scalar_one_or_none()

    async def list_user_tasks(self, user_id: int, active_only: bool = False) -> list[Task]:
        async with self._sf() as session:
            stmt = select(Task).where(Task.user_id == user_id)
            if active_only:
                stmt = stmt.where(Task.is_active.is_(True))
            stmt = stmt.order_by(Task.remind_time.is_(None), Task.remind_time, Task.id)
            result = await session.execute(stmt)
            return list(result.scalars().all())

    async def update_task(
        self,
        task_id: int,
        user_id: int,
        **fields: object,
    ) -> Task | None:
        allowed_fields = {
            "title",
            "recurrence_type",
            "weekdays",
            "month_days",
            "year_month",
            "year_day",
            "start_date",
            "end_date",
            "remind_time",
            "is_active",
        }
        async with self._sf() as session:
            stmt = select(Task).where(Task.id == task_id, Task.user_id == user_id)
            task = (await session.execute(stmt)).scalar_one_or_none()
            if task is None:
                return None
            for key, value in fields.items():
                if key not in allowed_fields:
                    raise ValueError(f"Unsupported task field: {key}")
                if key == "weekdays" and isinstance(value, list):
                    value = format_int_list(value)
                elif key == "month_days" and isinstance(value, list):
                    value = format_int_list(value)
                setattr(task, key, value)
            await session.commit()
            await session.refresh(task)
            return task

    async def delete_task(self, task_id: int, user_id: int) -> bool:
        async with self._sf() as session:
            stmt = select(Task).where(Task.id == task_id, Task.user_id == user_id)
            task = (await session.execute(stmt)).scalar_one_or_none()
            if task is None:
                return False
            await session.delete(task)
            await session.commit()
            return True

    # ── Daily checklist & completions ────────────────────────────────────────

    async def get_tasks_for_date(
        self, user_id: int, target: date
    ) -> list[tuple[Task, bool]]:
        """Return (task, is_completed) tuples sorted by remind_time then id."""
        async with self._sf() as session:
            tasks_stmt = (
                select(Task)
                .where(Task.user_id == user_id, Task.is_active.is_(True))
                .order_by(Task.remind_time.is_(None), Task.remind_time, Task.id)
            )
            tasks = list((await session.execute(tasks_stmt)).scalars().all())
            due_tasks = [t for t in tasks if task_occurs_on(t, target)]
            if not due_tasks:
                return []

            due_ids = [t.id for t in due_tasks]
            comp_stmt = select(TaskCompletion.task_id).where(
                TaskCompletion.target_date == target,
                TaskCompletion.task_id.in_(due_ids),
            )
            done_ids = set((await session.execute(comp_stmt)).scalars().all())
            return [(t, t.id in done_ids) for t in due_tasks]

    async def get_month_overview(
        self, user_id: int, year: int, month: int
    ) -> dict[int, tuple[int, int]]:
        """Return mapping {day_num: (total_tasks, completed_tasks)} for the month."""
        import calendar as cal

        num_days = cal.monthrange(year, month)[1]
        first = date(year, month, 1)
        last = date(year, month, num_days)

        async with self._sf() as session:
            tasks_stmt = select(Task).where(
                Task.user_id == user_id, Task.is_active.is_(True)
            )
            tasks = list((await session.execute(tasks_stmt)).scalars().all())
            if not tasks:
                return {}

            task_ids = [t.id for t in tasks]
            comp_stmt = select(
                TaskCompletion.task_id, TaskCompletion.target_date
            ).where(
                TaskCompletion.task_id.in_(task_ids),
                TaskCompletion.target_date >= first,
                TaskCompletion.target_date <= last,
            )
            done_pairs = set((await session.execute(comp_stmt)).all())

        overview: dict[int, tuple[int, int]] = {}
        for day_num in range(1, num_days + 1):
            d = date(year, month, day_num)
            due = [t for t in tasks if task_occurs_on(t, d)]
            if due:
                done = sum(1 for t in due if (t.id, d) in done_pairs)
                overview[day_num] = (len(due), done)
        return overview

    async def toggle_completion(
        self, task_id: int, user_id: int, target: date
    ) -> bool | None:
        """Toggle task completion for target date. Returns new state (True=done), or None if not found."""
        async with self._sf() as session:
            stmt = select(Task).where(Task.id == task_id, Task.user_id == user_id)
            task = (await session.execute(stmt)).scalar_one_or_none()
            if task is None:
                return None

            comp_stmt = select(TaskCompletion).where(
                TaskCompletion.task_id == task_id,
                TaskCompletion.target_date == target,
            )
            existing = (await session.execute(comp_stmt)).scalar_one_or_none()
            if existing is not None:
                await session.delete(existing)
                await session.commit()
                return False

            session.add(TaskCompletion(task_id=task_id, target_date=target))
            await session.commit()
            return True

    async def mark_completed(
        self, task_id: int, user_id: int, target: date
    ) -> bool:
        """Idempotently mark a task as completed for target date."""
        async with self._sf() as session:
            stmt = select(Task).where(Task.id == task_id, Task.user_id == user_id)
            if (await session.execute(stmt)).scalar_one_or_none() is None:
                return False

            comp_stmt = select(TaskCompletion).where(
                TaskCompletion.task_id == task_id,
                TaskCompletion.target_date == target,
            )
            if (await session.execute(comp_stmt)).scalar_one_or_none() is not None:
                return True

            session.add(TaskCompletion(task_id=task_id, target_date=target))
            await session.commit()
            return True

    # ── Notification idempotency ─────────────────────────────────────────────

    async def claim_notification(
        self, user_id: int, notif_key: str, target: date
    ) -> bool:
        """Atomically record that a notification is being sent. Returns True if newly claimed."""
        async with self._sf() as session:
            session.add(
                SentNotification(
                    user_id=user_id,
                    notif_key=notif_key,
                    target_date=target,
                )
            )
            try:
                await session.commit()
                return True
            except IntegrityError:
                await session.rollback()
                return False
