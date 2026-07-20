from pathlib import Path


MIGRATION = Path("supabase/migrations/0012_assistant_task_generated_key.sql")


def test_assistant_task_generated_key_migration_adds_unique_generated_key() -> None:
    sql = MIGRATION.read_text().lower()

    assert "alter table public.assistant_tasks" in sql
    assert "add column if not exists generated_task_key text" in sql
    assert "evidence_json->>'task_key'" in sql
    assert "title_code" in sql
    assert "idx_assistant_tasks_farm_generated_key_unique" in sql
    assert "on public.assistant_tasks(farm_id, generated_task_key)" in sql
    assert "where generated_task_key is not null" in sql
