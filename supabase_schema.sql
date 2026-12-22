-- Необязательно: бот сам создаёт таблицы при первом запуске.
-- Но вы можете выполнить этот SQL вручную в Supabase -> SQL Editor, если хотите создать их заранее.

CREATE TABLE IF NOT EXISTS users (
    id BIGINT PRIMARY KEY,
    first_name VARCHAR(128) NOT NULL DEFAULT '',
    timezone VARCHAR(64) NOT NULL DEFAULT 'Asia/Tashkent',
    morning_time VARCHAR(5) NOT NULL DEFAULT '08:00',
    morning_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS tasks (
    id SERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    recurrence_type VARCHAR(16) NOT NULL,
    weekdays VARCHAR(32),
    month_days VARCHAR(128),
    year_month INTEGER,
    year_day INTEGER,
    start_date DATE NOT NULL,
    end_date DATE,
    remind_time VARCHAR(5),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_tasks_user_id ON tasks(user_id);

CREATE TABLE IF NOT EXISTS task_completions (
    id SERIAL PRIMARY KEY,
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    target_date DATE NOT NULL,
    completed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_task_completion_date UNIQUE (task_id, target_date)
);

CREATE INDEX IF NOT EXISTS ix_task_completions_task_id ON task_completions(task_id);
CREATE INDEX IF NOT EXISTS ix_task_completions_target_date ON task_completions(target_date);

CREATE TABLE IF NOT EXISTS sent_notifications (
    id SERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    notif_key VARCHAR(64) NOT NULL,
    target_date DATE NOT NULL,
    sent_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_sent_notif UNIQUE (user_id, notif_key, target_date)
);

CREATE INDEX IF NOT EXISTS ix_sent_notifications_user_id ON sent_notifications(user_id);
CREATE INDEX IF NOT EXISTS ix_sent_notifications_target_date ON sent_notifications(target_date);
