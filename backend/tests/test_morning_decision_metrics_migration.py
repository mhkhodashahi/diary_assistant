from pathlib import Path


MIGRATION = Path("supabase/migrations/0006_morning_decision_metrics.sql")


def test_morning_decision_migration_adds_expected_milk_and_confidence_metrics() -> None:
    sql = MIGRATION.read_text()

    assert "expected_milk_kg" in sql
    assert "milk_gap_kg" in sql
    assert "milk_loss_kg" in sql
    assert "milk_loss_pct" in sql
    assert "revenue_loss_eur_per_day" in sql
    assert "recoverable_loss_estimate" in sql
    assert "confidence_level" in sql
    assert "model_name" in sql
    assert "model_version" in sql


def test_morning_decision_migration_adds_task_key_uniqueness() -> None:
    sql = MIGRATION.read_text()

    assert "idx_assistant_tasks_farm_title_code_unique" in sql
    assert "on public.assistant_tasks(farm_id, title_code)" in sql
