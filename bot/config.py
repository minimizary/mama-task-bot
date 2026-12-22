"""Configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _parse_int_set(raw: str | None) -> frozenset[int]:
    if not raw:
        return frozenset()
    result: set[int] = set()
    for part in raw.split(","):
        cleaned = part.strip()
        if cleaned:
            result.add(int(cleaned))
    return frozenset(result)


@dataclass(frozen=True)
class Settings:
    bot_token: str
    database_url: str
    default_timezone: str
    default_morning_time: str
    allowed_user_ids: frozenset[int] = field(default_factory=frozenset)
    run_mode: str = "polling"  # "polling" or "webhook"
    webhook_base_url: str = ""
    webhook_path: str = "/webhook"
    webhook_secret: str = ""
    cron_secret: str = ""
    host: str = "0.0.0.0"
    port: int = 8080


def load_settings() -> Settings:
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError(
            "Не задан BOT_TOKEN. Скопируйте .env.example в .env и укажите токен от @BotFather."
        )

    default_db = f"sqlite+aiosqlite:///{Path('data/bot.db').as_posix()}"
    database_url = os.getenv("DATABASE_URL", "").strip() or default_db

    return Settings(
        bot_token=token,
        database_url=database_url,
        default_timezone=os.getenv("DEFAULT_TIMEZONE", "Asia/Tashkent").strip(),
        default_morning_time=os.getenv("DEFAULT_MORNING_TIME", "08:00").strip(),
        allowed_user_ids=_parse_int_set(os.getenv("ALLOWED_USER_IDS")),
        run_mode=os.getenv("RUN_MODE", "polling").strip().lower(),
        webhook_base_url=os.getenv("WEBHOOK_BASE_URL", "").strip().rstrip("/"),
        webhook_path=os.getenv("WEBHOOK_PATH", "/webhook").strip() or "/webhook",
        webhook_secret=os.getenv("WEBHOOK_SECRET", "").strip(),
        cron_secret=os.getenv("CRON_SECRET", "").strip(),
        host=os.getenv("HOST", "0.0.0.0").strip(),
        port=int(os.getenv("PORT", "8080")),
    )
