from backend.app.domain.explanations import ExplanationLanguage
from backend.app.domain.tasks import AssistantTaskRecord
from backend.app.prompts.base import PromptTemplate, RenderedPrompt


class TaskExplanationPrompt(PromptTemplate):
    prompt_id = "task_explanation"
    version = "v1"
    prompt = """
Task: Explain this assistant task in 2 to 4 short sentences for a dairy farmer.
Constraints: Use only the provided evidence. Do not claim diagnosis. Mention uncertainty if data is incomplete.
"""

    def render(self, *, language: ExplanationLanguage, payload: AssistantTaskRecord) -> RenderedPrompt:
        return self._render_json_prompt(
            language=language,
            payload=payload.model_dump(mode="json"),
            payload_label="Task JSON",
        )
