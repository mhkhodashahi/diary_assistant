from pathlib import Path


MIGRATION = Path("supabase/migrations/0005_phase6_assistant_briefing_history.sql")


def test_assistant_briefing_history_migration_defines_storage_table() -> None:
    sql = MIGRATION.read_text()

    assert "create table if not exists public.assistant_briefings" in sql
    assert "farm_id uuid not null references public.farms(id)" in sql
    assert "language text not null check (language in ('en', 'de'))" in sql
    assert "source text not null check (source in ('openai', 'fallback'))" in sql
    assert "context_json jsonb not null default '{}'::jsonb" in sql
    assert "idx_assistant_briefings_farm_language_created_at" in sql
    assert "alter table public.assistant_briefings enable row level security" in sql
    assert "farm members can view rows" in sql
    assert "farm owners can manage rows" in sql
