from pathlib import Path


MIGRATION = Path("supabase/migrations/0002_phase0_5_persistence_architecture.sql")


def test_persistence_architecture_migration_defines_core_domain_tables() -> None:
    sql = MIGRATION.read_text()

    expected_tables = [
        "user_preferences",
        "farm_settings",
        "farm_rule_settings",
        "import_batches",
        "import_files",
        "cow_observations",
        "cow_observation_metrics",
        "import_warnings",
        "analysis_findings",
        "assistant_tasks",
        "task_events",
    ]

    for table in expected_tables:
        assert f"create table if not exists public.{table}" in sql
        assert f"'{table}'" in sql


def test_persistence_architecture_migration_keeps_import_deduplication_contract() -> None:
    sql = MIGRATION.read_text()

    assert "farm_id uuid not null references public.farms(id)" in sql
    assert "cow_id text not null" in sql
    assert "observation_date date not null" in sql
    assert "lactation_number integer not null" in sql
    assert "days_in_milk integer not null" in sql
    assert "unique (farm_id, cow_id, observation_date, lactation_number, days_in_milk)" in sql


def test_persistence_architecture_migration_enables_farm_scoped_rls() -> None:
    sql = MIGRATION.read_text()

    assert "create or replace function public.is_farm_owner" in sql
    assert "alter table public.%I enable row level security" in sql
    assert "farm members can view rows" in sql
    assert "farm owners can manage rows" in sql
