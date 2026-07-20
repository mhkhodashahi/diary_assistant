from pathlib import Path


MIGRATION = Path("supabase/migrations/0011_structured_farm_memory_patterns.sql")


def test_structured_farm_memory_patterns_migration_adds_pattern_columns() -> None:
    sql = MIGRATION.read_text().lower()

    assert "alter table public.farm_memory_items" in sql
    assert "add column if not exists alert_type text" in sql
    assert "add column if not exists decision_type text" in sql
    assert "decision_type in ('completed', 'dismissed', 'repeated_issue')" in sql
    assert "add column if not exists decision_reason text" in sql
    assert "resolved_on_own" in sql
    assert "add column if not exists outcome_status text not null default 'unknown'" in sql
    assert "add column if not exists pattern_key text" in sql
    assert "add column if not exists lactation_stage text" in sql
    assert "idx_farm_memory_items_pattern_recent" in sql
    assert "idx_farm_memory_items_alert_recent" in sql
