from pathlib import Path


MIGRATION = Path("supabase/migrations/0010_farm_memory_items.sql")


def test_farm_memory_items_migration_creates_scoped_memory_table() -> None:
    sql = MIGRATION.read_text().lower()

    assert "create table if not exists public.farm_memory_items" in sql
    assert "scope in ('farm', 'cow')" in sql
    assert "memory_type in ('farmer_decision', 'repeated_issue', 'recurring_bottleneck', 'preference')" in sql
    assert "source_type in ('task_event', 'task_history', 'analysis_pattern', 'briefing_history', 'manual')" in sql
    assert "unique (farm_id, stable_key)" in sql
    assert "farm_memory_items_scope_cow_check" in sql
    assert "alter table public.farm_memory_items enable row level security" in sql
    assert "public.is_farm_member(farm_id)" in sql
    assert "public.is_farm_owner(farm_id)" in sql
