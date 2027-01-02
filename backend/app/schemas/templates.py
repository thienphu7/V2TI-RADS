"""Structured report templates (built-in ones live in the form packs)."""

from enum import StrEnum
from typing import Annotated, Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Discriminator,
    Field,
    Tag,
    TypeAdapter,
    model_validator,
)

from app.domain.common.formatting import text_and_format
from app.domain.lungrads.template import (
    LungReportTemplate,
    LungTemplateBlock,
    LungTemplateKind,
)
from app.schemas.formatting import FormattedText, OwnMarks
from app.schemas.forms import LUNGRADS_2026_FORM_ID, LUNGRADS_FORM_ID, TIRADS_FORM_ID


class BlockType(StrEnum):
    """Building blocks of the MÔ TẢ section."""

    HISTORY = "history"
    LOBE = "lobe"
    ISTHMUS = "isthmus"
    UNLOCATED_NODULES = "unlocated_nodules"
    LYMPH_NODES = "lymph_nodes"
    COMPARISON = "comparison"
    POSTOP = "postop"
    CUSTOM = "custom"
    # an organ section: a default phrase that the dictated fields replace (any form)
    SECTION = "section"
    # every lesion, one after the other (form packs with a `report` block)
    LESIONS = "lesions"


class TemplateKind(StrEnum):
    """What kind of case a template is meant for."""

    NORMAL = "normal"
    NODULE = "nodule"
    FOLLOW_UP = "follow_up"
    POSTOP = "postop"
    CUSTOM = "custom"


class TemplateBlock(BaseModel):
    """One block of the description, in print order."""

    model_config = ConfigDict(frozen=True)

    type: BlockType
    title: str
    enabled: bool = True
    side: str | None = None
    text: str | None = None
    # section blocks only: a stable id (its default is "section.<id>"), the phrase printed while
    # nothing is dictated, and the fields whose dictated text replaces it, in print order
    id: str | None = Field(default=None, pattern=r"^[a-z0-9_]+$")
    default_phrase: str | None = None
    fields: tuple[str, ...] = ()
    heading_marks: OwnMarks = ()
    text_format: FormattedText = []

    @model_validator(mode="after")
    def _text_of_format(self) -> "TemplateBlock":
        """The text is made from its formatting, so the two cannot differ."""
        if self.text_format:
            text, kept = text_and_format(self.text or "", self.text_format)
            object.__setattr__(self, "text", text)
            object.__setattr__(self, "text_format", kept)
        return self

    @model_validator(mode="after")
    def _section_has_id(self) -> "TemplateBlock":
        if self.type is BlockType.SECTION and self.id is None:
            raise ValueError("a section block needs an id")
        return self


class ReportTemplate(BaseModel):
    """Report structure and default phrases a physician can customise."""

    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    kind: TemplateKind
    builtin: bool = False
    form_id: str = TIRADS_FORM_ID  # the form (RADS system) it reports; older templates are TI-RADS
    technique: str
    technique_format: FormattedText = []
    blocks: list[TemplateBlock]
    phrases: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _technique_of_format(self) -> "ReportTemplate":
        """The text is made from its formatting, so the two cannot differ."""
        technique, kept = text_and_format(self.technique, self.technique_format)
        object.__setattr__(self, "technique", technique)
        object.__setattr__(self, "technique_format", kept)
        return self


class TemplateWrite(BaseModel):
    """Create or update a custom template."""

    name: str = Field(min_length=1, max_length=120)
    kind: TemplateKind = TemplateKind.CUSTOM
    form_id: str = TIRADS_FORM_ID
    technique: str
    technique_format: FormattedText = []
    blocks: list[TemplateBlock]
    phrases: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _technique_of_format(self) -> "TemplateWrite":
        """The text is made from its formatting, so the two cannot differ."""
        technique, kept = text_and_format(self.technique, self.technique_format)
        object.__setattr__(self, "technique", technique)
        object.__setattr__(self, "technique_format", kept)
        return self


class LungTemplateWrite(BaseModel):
    """Create or update a custom Lung-RADS template."""

    name: str = Field(min_length=1, max_length=120)
    kind: LungTemplateKind = LungTemplateKind.CUSTOM
    form_id: str
    technique: str
    technique_format: FormattedText = []
    blocks: list[LungTemplateBlock]
    phrases: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _technique_of_format(self) -> "LungTemplateWrite":
        """The text is made from its formatting, so the two cannot differ."""
        technique, kept = text_and_format(self.technique, self.technique_format)
        object.__setattr__(self, "technique", technique)
        object.__setattr__(self, "technique_format", kept)
        return self


def _shape(value: Any) -> str:
    """Which of the two template shapes a stored or sent template has: its form says.

    A body that is no object has no form; validation then refuses it.
    """
    form_id = value.get("form_id") if isinstance(value, dict) else getattr(value, "form_id", None)
    return "lung" if form_id in (LUNGRADS_FORM_ID, LUNGRADS_2026_FORM_ID) else "blocks"


# what GET /templates lists: TI-RADS-style templates, and Lung-RADS ones (PR #92)
AnyTemplate = ReportTemplate | LungReportTemplate
AnyTemplateWrite = Annotated[
    Annotated[TemplateWrite, Tag("blocks")] | Annotated[LungTemplateWrite, Tag("lung")],
    Discriminator(_shape),
]
_STORED: TypeAdapter[AnyTemplate] = TypeAdapter(
    Annotated[
        Annotated[ReportTemplate, Tag("blocks")] | Annotated[LungReportTemplate, Tag("lung")],
        Discriminator(_shape),
    ]
)


def stored_template(body: dict[str, Any]) -> AnyTemplate:
    """A template as it was saved."""
    return _STORED.validate_python(body)
