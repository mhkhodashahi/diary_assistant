from abc import ABC, abstractmethod
from dataclasses import dataclass
import json
from textwrap import dedent
from typing import Any

from backend.app.domain.explanations import ExplanationLanguage


@dataclass(frozen=True)
class RenderedPrompt:
    prompt_id: str
    version: str
    text: str


class PromptTemplate(ABC):
    prompt_id: str
    version: str
    prompt: str

    @abstractmethod
    def render(self, *, language: ExplanationLanguage, payload: Any) -> RenderedPrompt:
        raise NotImplementedError

    def _rendered(self, text: str) -> RenderedPrompt:
        return RenderedPrompt(prompt_id=self.prompt_id, version=self.version, text=text)

    def _render_json_prompt(
        self,
        *,
        language: ExplanationLanguage,
        payload: Any,
        payload_label: str,
    ) -> RenderedPrompt:
        prompt_body = dedent(self.prompt).strip()
        payload_json = json.dumps(payload, default=str)
        return self._rendered(
            f"Language: {language.value}\n"
            f"{prompt_body}\n"
            f"{payload_label}:\n{payload_json}"
        )
