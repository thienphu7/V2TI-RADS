"""What an LLM receives to read a dictation, the same for every form."""

import json
from dataclasses import dataclass
from typing import Any

# Decoding options of the SLM benchmark (eval/slm/prompt.py). The app sends the same ones so that
# a model's benchmark score holds in the app; changing them changes the request version.
SLM_OPTIONS: dict[str, int | float] = {
    "temperature": 0,
    "seed": 0,
    "num_ctx": 8192,
    "num_predict": 3072,
}
USER_PREFIX = "Lời bác sĩ:\n"


@dataclass(frozen=True)
class ExtractionRequest:
    """Everything an SLM receives besides the transcript, and the version that identifies it."""

    system: str
    few_shot: tuple[dict[str, str], ...]
    schema: dict[str, Any]
    options: dict[str, int | float]
    version: str

    def messages(self, transcript: str) -> list[dict[str, str]]:
        """Chat messages for one transcript (lines joined by newlines)."""
        return [
            {"role": "system", "content": self.system},
            *self.few_shot,
            {"role": "user", "content": USER_PREFIX + transcript},
        ]


def few_shot_turns(examples: list[dict[str, Any]]) -> tuple[dict[str, str], ...]:
    """Few-shot examples ({input, gold}) as user/assistant turns."""
    turns: list[dict[str, str]] = []
    for ex in examples:
        turns.append({"role": "user", "content": USER_PREFIX + ex["input"]})
        turns.append({"role": "assistant", "content": json.dumps(ex["gold"], ensure_ascii=False)})
    return tuple(turns)
