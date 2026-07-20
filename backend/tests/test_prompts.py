from datetime import date
from uuid import uuid4

from backend.app.domain.explanations import ExplanationLanguage
from backend.app.domain.tasks import AssistantTaskRecord
from backend.app.prompts import PromptFactory, PromptPurpose


def test_prompt_factory_fetches_versioned_farm_briefing_prompt() -> None:
    prompt = PromptFactory().get(PromptPurpose.farm_briefing).render(
        language=ExplanationLanguage.en,
        payload={
            "summary": {"cows_analyzed": 10},
            "bottleneck": {"rule_id": "low_margin"},
            "attention_cows": [{"cow_id": "test_105717"}],
            "open_tasks": [],
            "pattern_matches": [{"match_type": "same_cow_alert"}],
        },
    )

    assert prompt.prompt_id == "farm_briefing"
    assert prompt.version == "v4"
    assert "Language: en" in prompt.text
    assert "Farm morning plan memory" in prompt.text
    assert "The farmer is the human checkpoint" in prompt.text
    assert "Use \"cows needing attention\"" in prompt.text
    assert "scannable morning action plan" in prompt.text
    assert "Do not create new tasks" in prompt.text
    assert "Morning focus" in prompt.text
    assert "Top checks" in prompt.text
    assert "Other notes" in prompt.text
    assert "Farmer decision" in prompt.text
    assert "Do not write one dense paragraph" in prompt.text
    assert "pattern_matches" in prompt.text
    assert "human checkpoint" in prompt.text
    assert "Context JSON" in prompt.text
    assert "test_105717" in prompt.text


def test_task_explanation_prompt_keeps_evidence_and_diagnosis_guardrails() -> None:
    task = AssistantTaskRecord(
        farm_id=uuid4(),
        cow_id="test_105717",
        created_for_date=date(2026, 6, 28),
        priority="urgent",
        title="Udder-health alert",
        recommended_action="Review cow evidence.",
        reason="SCC above threshold",
        evidence="SCC 450",
    )

    prompt = PromptFactory().get(PromptPurpose.task_explanation).render(
        language=ExplanationLanguage.de,
        payload=task,
    )

    assert prompt.prompt_id == "task_explanation"
    assert prompt.version == "v1"
    assert "Language: de" in prompt.text
    assert "Task JSON" in prompt.text
    assert "Use only the provided evidence" in prompt.text
    assert "Do not claim diagnosis" in prompt.text
    assert "test_105717" in prompt.text


def test_cow_summary_prompt_keeps_four_sentence_margin_contract() -> None:
    prompt = PromptFactory().get(PromptPurpose.cow_summary).render(
        language=ExplanationLanguage.en,
        payload={
            "cow_id": "test_105717",
            "latest_metric": {
                "actual_milk_kg": 20,
                "expected_milk_kg": 30,
                "milk_gap_kg": 10,
                "estimated_daily_margin": -2.5,
            },
            "latest_findings": [],
            "open_tasks": [],
        },
    )

    assert prompt.prompt_id == "cow_summary"
    assert prompt.version == "v1"
    assert "Write exactly 4 short farmer-facing sentences" in prompt.text
    assert "actual milk versus expected milk" in prompt.text
    assert "using only estimated_daily_margin" in prompt.text
    assert "Do not invent treatment, pregnancy, ration, or missing facts" in prompt.text
    assert "Use estimated daily margin, not true profit" in prompt.text
    assert "Context JSON" in prompt.text
