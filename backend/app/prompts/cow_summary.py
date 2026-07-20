from typing import Any

from backend.app.domain.explanations import ExplanationLanguage
from backend.app.prompts.base import PromptTemplate, RenderedPrompt


class CowSummaryPrompt(PromptTemplate):
    prompt_id = "cow_summary"
    version = "v1"
    prompt = """
Task: Write exactly 4 short farmer-facing sentences about this cow.
Sentence 1: state actual milk versus expected milk and the milk gap.
Sentence 2: state whether the cow is making money or losing money using only estimated_daily_margin.
Sentence 3: mention the main evidence and confidence level.
Sentence 4: state the deterministic next action from the finding or task.
Constraints: Use only the JSON data provided. Do not diagnose disease. Do not invent treatment, pregnancy, ration, or missing facts. Use estimated daily margin, not true profit. Do not create a new priority decision.
"""

    def render(self, *, language: ExplanationLanguage, payload: dict[str, Any]) -> RenderedPrompt:
        return self._render_json_prompt(language=language, payload=payload, payload_label="Context JSON")
