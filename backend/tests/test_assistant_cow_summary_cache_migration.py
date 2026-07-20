from pathlib import Path


MIGRATION = Path("supabase/migrations/0007_assistant_cow_summaries.sql")


def test_cow_summary_migration_adds_farm_scoped_summary_cache() -> None:
    sql = MIGRATION.read_text()

    assert "create table if not exists public.assistant_cow_summaries" in sql
    assert "farm_id uuid not null references public.farms(id)" in sql
    assert "cow_id text not null" in sql
    assert "evidence_hash text not null" in sql
    assert "idx_assistant_cow_summaries_unique_evidence" in sql
    assert "enable row level security" in sql
    assert "public.is_farm_member(farm_id)" in sql
