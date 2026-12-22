"""Bot entrypoint supporting both local polling and free webhook + cron hosting."""

from __future__ import annotations

import hmac
import logging
import sys

from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application

from bot.config import Settings, load_settings
from bot.db import create_engine_and_sessionmaker, init_db
from bot.handlers import calendar_ui, common, settings as settings_handlers, tasks, today
from bot.repository import Repository
from bot.scheduler import run_due_notifications, start_polling_scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)


def build_dispatcher(settings: Settings, repo: Repository) -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())

    middleware = common.AccessAndUserMiddleware(settings, repo)
    dp.message.middleware(middleware)
    dp.callback_query.middleware(middleware)

    # Order matters: common (/start, cancel) and top-level navigation before FSM states
    dp.include_router(common.router)
    dp.include_router(today.router)
    dp.include_router(calendar_ui.router)
    dp.include_router(settings_handlers.router)
    dp.include_router(tasks.router)
    return dp


async def set_bot_commands(bot: Bot) -> None:
    await bot.set_my_commands(
        [
            BotCommand(command="today", description="Задачи на сегодня"),
            BotCommand(command="add", description="Добавить задачу"),
            BotCommand(command="calendar", description="Открыть календарь"),
            BotCommand(command="tasks", description="Все задачи"),
            BotCommand(command="settings", description="Настройки и время утра"),
            BotCommand(command="help", description="Как пользоваться"),
        ]
    )


def _check_cron_secret(request: web.Request, expected: str) -> bool:
    if not expected:
        return True
    auth = request.headers.get("Authorization", "")
    bearer = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
    header_secret = request.headers.get("X-Cron-Secret", "").strip()
    query_secret = request.query.get("secret", "").strip()
    candidate = bearer or header_secret or query_secret
    return hmac.compare_digest(candidate, expected)


async def run_polling(settings: Settings, bot: Bot, dp: Dispatcher, repo: Repository) -> None:
    await bot.delete_webhook(drop_pending_updates=False)
    await set_bot_commands(bot)
    scheduler = start_polling_scheduler(bot, repo)
    logger.info("Bot started in POLLING mode (DB: %s)", settings.database_url.split("@")[-1])
    try:
        # Run one check immediately on startup in case morning digest was missed
        await run_due_notifications(bot, repo)
        await dp.start_polling(bot)
    finally:
        scheduler.shutdown(wait=False)


def create_webhook_app(
    settings: Settings, bot: Bot, dp: Dispatcher, repo: Repository
) -> web.Application:
    app = web.Application()

    async def health(_request: web.Request) -> web.Response:
        return web.json_response({"status": "ok"})

    async def cron_send_reminders(request: web.Request) -> web.Response:
        if not _check_cron_secret(request, settings.cron_secret):
            return web.json_response({"error": "unauthorized"}, status=401)
        stats = await run_due_notifications(bot, repo)
        return web.json_response({"ok": True, **stats})

    async def on_startup(_app: web.Application) -> None:
        if settings.webhook_base_url:
            webhook_url = f"{settings.webhook_base_url}{settings.webhook_path}"
            await bot.set_webhook(
                url=webhook_url,
                secret_token=settings.webhook_secret or None,
                drop_pending_updates=False,
            )
            logger.info("Webhook registered: %s", webhook_url)
        await set_bot_commands(bot)

    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    app.router.add_get("/api/send-reminders", cron_send_reminders)
    app.router.add_post("/api/send-reminders", cron_send_reminders)
    app.on_startup.append(on_startup)

    webhook_handler = SimpleRequestHandler(
        dispatcher=dp,
        bot=bot,
        secret_token=settings.webhook_secret or None,
    )
    webhook_handler.register(app, path=settings.webhook_path)
    setup_application(app, dp, bot=bot)
    return app


async def async_main() -> None:
    settings = load_settings()
    engine, session_factory = create_engine_and_sessionmaker(settings.database_url)
    await init_db(engine)

    repo = Repository(session_factory)
    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = build_dispatcher(settings, repo)

    if settings.run_mode == "webhook":
        app = create_webhook_app(settings, bot, dp, repo)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, host=settings.host, port=settings.port)
        logger.info("Starting WEBHOOK server on %s:%s", settings.host, settings.port)
        await site.start()
        try:
            import asyncio

            await asyncio.Event().wait()
        finally:
            await runner.cleanup()
            await bot.session.close()
            await engine.dispose()
    else:
        try:
            await run_polling(settings, bot, dp, repo)
        finally:
            await bot.session.close()
            await engine.dispose()


if __name__ == "__main__":
    import asyncio

    asyncio.run(async_main())
