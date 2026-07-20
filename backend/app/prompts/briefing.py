from typing import Any

from backend.app.domain.explanations import ExplanationLanguage
from backend.app.prompts.base import PromptTemplate, RenderedPrompt
from backend.app.prompts.farm_morning_plan_memory import FARM_MORNING_PLAN_MEMORY


class FarmBriefingPrompt(PromptTemplate):
    prompt_id = "farm_briefing"
    version = "v4"
    prompt = (
        FARM_MORNING_PLAN_MEMORY
        + """
Task: Write a scannable morning action plan for a dairy farmer.
Role: You are explaining an autopilot workflow. The rules engine already decided findings and tasks.
Constraints:
- Use only deterministic findings, tasks, metrics, and evidence in the JSON.
- Do not invent cows, diagnoses, treatments, causes, or missing facts.
- Do not create new tasks. You may only order and explain the provided open_tasks and attention_cows.
- If pattern_matches are provided, use them as historical context only. Mention prior farmer decisions or outcomes cautiously.
- Do not say a prior treatment "worked" unless outcome_status is improved or resolved.
- Start with the first 1-3 cows/actions to check this morning.
- Limit cow lists to the top 3 unless a count is enough.
- Put detailed evidence after the action, not before it.
- Separate urgent/high-confidence actions from low-confidence review items.
- If evidence is sparse or confidence is low, say this item is a review item, not the first action.
- Include a human checkpoint: say the farmer should review, complete, or dismiss tasks before action is considered done.
Output format:
Morning focus
One short sentence naming the first 1-3 cows/actions.

Top checks
1. cow_id - short reason with one evidence point and economic/operational impact when available.
2. cow_id - short reason with one evidence point and economic/operational impact when available.
3. cow_id - short reason with one evidence point and economic/operational impact when available.

Other notes
One short sentence for lower-priority, repeated, or low-confidence patterns.

Farmer decision
One short sentence telling the farmer to review the tasks and complete or dismiss them with a reason.

Maximum 170 words. Use plain farmer language. Do not write one dense paragraph.
"""
    )

    def render(self, *, language: ExplanationLanguage, payload: dict[str, Any]) -> RenderedPrompt:
        return self._render_json_prompt(language=language, payload=payload, payload_label="Context JSON")
