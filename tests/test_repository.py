"""Async integration tests for SQLAlchemy repository and Supabase URL normalization."""

from __future__ import annotations

import unittest
from datetime import date

from bot.db import create_engine_and_sessionmaker, init_db, normalize_database_url
from bot.repository import Repository


class DbNormalizationTests(unittest.TestCase):
    def test_supabase_pooler_url_normalization(self) -> None:
        raw = "postgresql://postgres.abc:pass@aws-0-eu-central-1.pooler.supabase.com:6543/postgres?sslmode=require&pgbouncer=true"
        url, args = normalize_database_url(raw)
        self.assertTrue(url.startswith("postgresql+asyncpg://"))
        self.assertNotIn("pgbouncer=", url)
        self.assertNotIn("sslmode=", url)
        self.assertEqual(args.get("statement_cache_size"), 0)
        self.assertIn("ssl", args)

    def test_postgres_prefix_converted(self) -> None:
        url, _ = normalize_database_url("postgres://u:p@host:5432/db")
        self.assertTrue(url.startswith("postgresql+asyncpg://"))


class RepositoryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine, sf = create_engine_and_sessionmaker("sqlite+aiosqlite:///:memory:")
        await init_db(self.engine)
        self.repo = Repository(sf)
        self.user = await self.repo.get_or_create_user(42, first_name="Мама")

    async def asyncTearDown(self) -> None:
        await self.engine.dispose()

    async def test_checklist_toggle_and_month_overview(self) -> None:
        daily = await self.repo.create_task(
            user_id=42,
            title="Выпить витамины",
            recurrence_type="daily",
            start_date=date(2026, 12, 20),
            remind_time="09:00",
        )
        monthly = await self.repo.create_task(
            user_id=42,
            title="Оплатить газ",
            recurrence_type="monthly",
            month_days=[22],
            start_date=date(2026, 12, 1),
        )
        target = date(2026, 12, 22)

        items = await self.repo.get_tasks_for_date(42, target)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0][0].id, daily.id)  # timed task sorted first
        self.assertFalse(items[0][1])

        # Toggle daily done
        state1 = await self.repo.toggle_completion(daily.id, 42, target)
        self.assertTrue(state1)

        # Month overview reflects 1/2 done on the 22nd, 0/1 on the 23rd
        overview = await self.repo.get_month_overview(42, 2026, 12)
        self.assertEqual(overview[22], (2, 1))
        self.assertEqual(overview[23], (1, 0))
        self.assertNotIn(19, overview)

        # Toggle daily back off
        state2 = await self.repo.toggle_completion(daily.id, 42, target)
        self.assertFalse(state2)

        # Mark monthly done idempotently
        self.assertTrue(await self.repo.mark_completed(monthly.id, 42, target))
        self.assertTrue(await self.repo.mark_completed(monthly.id, 42, target))
        items_after = await self.repo.get_tasks_for_date(42, target)
        done_map = {t.id: done for t, done in items_after}
        self.assertTrue(done_map[monthly.id])
        self.assertFalse(done_map[daily.id])

    async def test_notification_idempotency(self) -> None:
        target = date(2026, 12, 22)
        self.assertTrue(await self.repo.claim_notification(42, "morning", target))
        self.assertFalse(await self.repo.claim_notification(42, "morning", target))
        # Different key or different day succeeds
        self.assertTrue(await self.repo.claim_notification(42, "task:1:09:00", target))
        self.assertTrue(await self.repo.claim_notification(42, "morning", date(2026, 12, 23)))

    async def test_update_pause_and_delete(self) -> None:
        t = await self.repo.create_task(
            user_id=42,
            title="Полить цветы",
            recurrence_type="weekly",
            weekdays=[1, 4],
            start_date=date(2026, 12, 1),
        )
        updated = await self.repo.update_task(
            t.id, 42, title="Полить все цветы", is_active=False
        )
        self.assertIsNotNone(updated)
        assert updated is not None
        self.assertEqual(updated.title, "Полить все цветы")
        self.assertFalse(updated.is_active)

        # Paused task does not appear in checklist
        items = await self.repo.get_tasks_for_date(42, date(2026, 12, 21))
        self.assertEqual(items, [])

        # Wrong user cannot delete
        self.assertFalse(await self.repo.delete_task(t.id, 999))
        self.assertTrue(await self.repo.delete_task(t.id, 42))
        self.assertIsNone(await self.repo.get_task(t.id, 42))


if __name__ == "__main__":
    unittest.main()
