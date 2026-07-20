from pathlib import Path


MIGRATION = Path("supabase/migrations/0009_qwen_explanation_source.sql")


def test_qwen_source_migration_allows_qwen_explanation_source() -> None:
    sql = MIGRATION.read_text().lower()

    assert "assistant_briefings_source_check" in sql
    assert "source in ('openai', 'qwen', 'fallback')" in sql
    assert "assistant_cow_summaries_source_check" in sql
    assert "source in ('openai', 'qwen', 'fallback', 'cached')" in sql
