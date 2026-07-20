from pathlib import Path


def test_settings_margin_migration_adds_ration_group_costs_column() -> None:
    sql = Path("supabase/migrations/0003_phase2_settings_and_margin.sql").read_text()

    assert "alter table public.farm_settings" in sql
    assert "add column if not exists ration_group_costs_json jsonb not null default" in sql
