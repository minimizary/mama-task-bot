"""SQLAlchemy ORM models compatible with both SQLite and PostgreSQL (Supabase)."""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)  # Telegram user_id
    first_name: Mapped[str] = mapped_column(String(128), default="")
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Tashkent")
    morning_time: Mapped[str] = mapped_column(String(5), default="08:00")  # HH:MM
    morning_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    tasks: Mapped[list["Task"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)

    # Recurrence type: "once" | "daily" | "weekly" | "monthly" | "yearly"
    recurrence_type: Mapped[str] = mapped_column(String(16), nullable=False)

    # For "weekly": comma-separated ISO weekdays 1..7 (1=Пн .. 7=Вс), e.g. "1,3,5"
    weekdays: Mapped[str | None] = mapped_column(String(32), nullable=True)

    # For "monthly": comma-separated days 1..31, e.g. "5,20"
    month_days: Mapped[str | None] = mapped_column(String(128), nullable=True)

    # For "yearly": month 1..12 and day 1..31
    year_month: Mapped[int | None] = mapped_column(Integer, nullable=True)
    year_day: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Start date (for "once", this is the exact target date; for recurring, first eligible date)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    # Optional inclusive end date for recurring tasks
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    # Optional individual reminder time in HH:MM (user local timezone)
    remind_time: Mapped[str | None] = mapped_column(String(5), nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    user: Mapped["User"] = relationship(back_populates="tasks")
    completions: Mapped[list["TaskCompletion"]] = relationship(
        back_populates="task", cascade="all, delete-orphan"
    )


class TaskCompletion(Base):
    __tablename__ = "task_completions"
    __table_args__ = (
        UniqueConstraint("task_id", "target_date", name="uq_task_completion_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("tasks.id", ondelete="CASCADE"), index=True
    )
    target_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    task: Mapped["Task"] = relationship(back_populates="completions")


class SentNotification(Base):
    """Idempotency log so daily digests & timed reminders are never sent twice."""

    __tablename__ = "sent_notifications"
    __table_args__ = (
        UniqueConstraint("user_id", "notif_key", "target_date", name="uq_sent_notif"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # e.g. "morning" or "task:42:10:30"
    notif_key: Mapped[str] = mapped_column(String(64), nullable=False)
    target_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
