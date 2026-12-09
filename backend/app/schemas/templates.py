"""Structured report templates (built-in ones live in data/templates/)."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.report.lungrads_template import LungReportTemplate
from app.schemas.forms import TIRADS_FORM_ID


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
    blocks: list[TemplateBlock]
    phrases: dict[str, str] = Field(default_factory=dict)


class TemplateWrite(BaseModel):
    """Create or update a custom template."""

    name: str = Field(min_length=1, max_length=120)
    kind: TemplateKind = TemplateKind.CUSTOM
    form_id: str = TIRADS_FORM_ID
    technique: str
    blocks: list[TemplateBlock]
    phrases: dict[str, str] = Field(default_factory=dict)


# what GET /templates lists: TI-RADS-style templates, and the Lung-RADS pack's own (PR #92)
AnyTemplate = ReportTemplate | LungReportTemplate
