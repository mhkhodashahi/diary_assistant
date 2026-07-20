import asyncio
from typing import Callable

from backend.app.core.config import Settings
from backend.app.domain.explanations import ExplanationSource

try:
    from openai import OpenAI
except ImportError:  # pragma: no cover - exercised through fallback behavior
    OpenAI = None  # type: ignore[assignment]


PromptRunner = Callable[[str, str], str]


class BaseTextGenerator:
    source: ExplanationSource
    model: str

    async def generate(self, prompt: str, fallback_text: str) -> tuple[str, ExplanationSource, str | None]:
        try:
            text = await asyncio.to_thread(self._run_prompt, prompt)
        except Exception:
            return fallback_text, ExplanationSource.fallback, self.model
        cleaned = text.strip()
        if not cleaned:
            return fallback_text, ExplanationSource.fallback, self.model
        return cleaned, self.source, self.model

    def _run_prompt(self, prompt: str) -> str:
        raise NotImplementedError


class PromptRunnerTextGenerator(BaseTextGenerator):
    def __init__(self, *, source: ExplanationSource, model: str, prompt_runner: PromptRunner) -> None:
        self.source = source
        self.model = model
        self._prompt_runner = prompt_runner

    def _run_prompt(self, prompt: str) -> str:
        return self._prompt_runner(prompt, self.model)


class OpenAITextGenerator(BaseTextGenerator):
    source = ExplanationSource.openai

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self.model = settings.openai_model

    def _run_prompt(self, prompt: str) -> str:
        if OpenAI is None:
            raise RuntimeError("openai package is not installed.")
        client = OpenAI(api_key=self._settings.openai_api_key)
        response = client.responses.create(
            model=self.model,
            instructions=(
                "You explain deterministic dairy-farm findings. "
                "Use only the provided data. Do not invent diagnoses or new facts. "
                "Keep the answer short, practical, and evidence-grounded."
            ),
            input=prompt,
        )
        return response.output_text


class QwenTextGenerator(BaseTextGenerator):
    source = ExplanationSource.qwen

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self.model = settings.qwen_model

    def _run_prompt(self, prompt: str) -> str:
        if OpenAI is None:
            raise RuntimeError("openai package is not installed.")
        client = OpenAI(api_key=self._settings.qwen_api_key, base_url=self._settings.qwen_base_url)
        response = client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a dairy-farm morning planning agent. "
                        "Use only the deterministic findings, tasks, and evidence provided. "
                        "Do not create new findings, diagnose disease, or invent missing facts. "
                        "Write a practical plan that keeps the farmer as the approval checkpoint."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
        )
        return response.choices[0].message.content or ""


class TextGeneratorSelector:
    def __init__(self, settings: Settings, prompt_runner: PromptRunner | None = None) -> None:
        self._settings = settings
        self._prompt_runner = prompt_runner

    async def generate(self, prompt: str, fallback_text: str) -> tuple[str, ExplanationSource, str | None]:
        generator = self._generator()
        if generator is None:
            return fallback_text, ExplanationSource.fallback, None
        return await generator.generate(prompt, fallback_text)

    def _generator(self) -> BaseTextGenerator | None:
        if self._prompt_runner:
            model = self._settings.qwen_model if self._settings.qwen_api_key else self._settings.openai_model
            source = ExplanationSource.qwen if self._settings.qwen_api_key else ExplanationSource.openai
            return PromptRunnerTextGenerator(source=source, model=model, prompt_runner=self._prompt_runner)
        if self._settings.qwen_api_key:
            return QwenTextGenerator(self._settings)
        if self._settings.openai_api_key:
            return OpenAITextGenerator(self._settings)
        return None
