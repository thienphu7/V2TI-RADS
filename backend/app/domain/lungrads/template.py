"""Report templates of the Lung-RADS form pack (ADR 0012), separate from the TI-RADS ones.

A lung screening report is one exam: the lungs and airways (where the nodules are written)
followed by the other organs seen on a low-dose chest CT, in the order of the department's
sample reports (docs/lungrads-report.md). A template picks which of these blocks print, the
label in front of each, the technique line and phrase overrides. The TI-RADS block types
(lobe, isthmus, ...) mean nothing here, so the two template models are kept apart; the
TI-RADS loader reads only its own pack's folder and never sees these files.

Keys these models do not know are ignored, so that a template saved by a later version can still
be read after a rollback; the pack loader refuses them, where they are typing mistakes.
"""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

LUNGRADS_FORM_ID = "lungrads-2022"


class LungBlockType(StrEnum):
    """Building blocks of the MÔ TẢ section of a lung screening report, in print order."""

    COMPARISON = "comparison"
    LUNGS_AIRWAYS = "lungs_airways"
    PLEURA = "pleura"
    LYMPH_NODES = "lymph_nodes"
    HEART = "heart"
    GREAT_VESSELS = "great_vessels"
    CORONARY = "coronary"
    ESOPHAGUS = "esophagus"
    BONES = "bones"
    SOFT_TISSUE = "soft_tissue"
    BREAST = "breast"
    NECK_BASE = "neck_base"
    ADRENAL = "adrenal"
    UPPER_ABDOMEN = "upper_abdomen"
    DEVICES = "devices"
    CUSTOM = "custom"


class LungTemplateKind(StrEnum):
    """What kind of case a lung template is meant for."""

    NORMAL = "normal"
    NODULE = "nodule"
    CUSTOM = "custom"


class LungTemplateBlock(BaseModel):
    """One block of the description.

    ``label`` is printed before the block's sentence ("Màng phổi: ..."); blocks whose sample
    sentence carries no label ("Không thấy hạch bất thường ...") leave it out. ``text`` is the
    fixed sentence of a custom block.
    """

    model_config = ConfigDict(frozen=True)

    type: LungBlockType
    enabled: bool = True
    label: str | None = None
    text: str | None = None

    @model_validator(mode="after")
    def _custom_has_text(self) -> "LungTemplateBlock":
        if self.type is LungBlockType.CUSTOM and not (self.text and self.text.strip()):
            raise ValueError("a custom block needs its text")
        return self


class LungReportTemplate(BaseModel):
    """Report structure and phrase overrides of a lung screening template."""

    model_config = ConfigDict(frozen=True)

    id: str
    form_id: str = LUNGRADS_FORM_ID
    name: str
    kind: LungTemplateKind
    builtin: bool = False
    technique: str
    blocks: list[LungTemplateBlock]
    phrases: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _blocks_once(self) -> "LungReportTemplate":
        seen = [b.type for b in self.blocks if b.type is not LungBlockType.CUSTOM]
        repeated = sorted({t.value for t in seen if seen.count(t) > 1})
        if repeated:
            raise ValueError(f"blocks listed more than once: {repeated}")
        return self
