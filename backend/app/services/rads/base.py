"""What shared code asks of a RADS system, without knowing which one it is."""

from dataclasses import dataclass
from typing import Any, Literal, Protocol

from pydantic import BaseModel

from app.ontology.prompt import ExtractionRequest


@dataclass(frozen=True)
class LlmReader:
    """How the LLM reads one form: what it is asked, what it answers, where that is kept."""

    request: ExtractionRequest
    answer_model: type[BaseModel]
    # the ``SlmRecord`` field that holds the answer; stored with the report, so never renamed
    answer_key: Literal["extraction", "lungrads_extraction"]


class RadsSystem(Protocol):
    """One RADS system. ``registry.FACTORIES`` lists the implementations."""

    @property
    def form_id(self) -> str:
        """Id of its form pack, stored with every report made with it."""
        ...

    def reader(self) -> LlmReader:
        """The LLM request and answer model of the form."""
        ...

    def field_definitions(self) -> dict[str, Any]:
        """Labels, options, findings layout and scoring reference, as the UI reads them."""
        ...
