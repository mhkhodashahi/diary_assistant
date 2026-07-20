from pathlib import Path


MIGRATION = Path("supabase/migrations/0008_prefix_test_cow_ids.sql")


def test_demo_cow_id_prefix_migration_updates_all_cow_id_columns() -> None:
    sql = MIGRATION.read_text()

    assert "test_" in sql
    assert "cow_id::bigint + 10000" in sql
    assert "public.import_files" in sql
    assert "detected_cow_id" in sql
    assert "public.cow_observations" in sql
    assert "source_record_key" in sql
    assert "public.cow_observation_metrics" in sql
    assert "public.analysis_findings" in sql
    assert "public.assistant_tasks" in sql
    assert "title_code" in sql
    assert "public.assistant_cow_summaries" in sql


def test_demo_cow_id_prefix_migration_is_guarded_against_existing_targets() -> None:
    sql = MIGRATION.read_text()

    assert "Cow ID rename target already exists" in sql
    assert "cow_id not like 'test\\_%' escape '\\'" in sql
