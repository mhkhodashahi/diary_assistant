from pathlib import Path


def test_default_economic_settings_migration_sets_economic_defaults() -> None:
    sql = Path("supabase/migrations/0004_phase2_default_economic_settings.sql").read_text()

    assert "alter column milk_price_per_kg set default 0.47" in sql
    assert '"high_yield": 8.5' in sql
    assert '"mid_lactation": 7.2' in sql
