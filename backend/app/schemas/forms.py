"""Forms (RADS systems, ``data/forms/<id>/pack.yaml``) as the API and stored data name them."""

from pydantic import BaseModel

# The form of every report and template made before forms could be chosen: TI-RADS was the only one.
TIRADS_FORM_ID = "tirads-acr-2017"
TIRADS_FORM_VERSION = "1.0"
# ACR Lung-RADS v2022 (ADR 0012 §4); offered only where V2R_FORMS lists it
LUNGRADS_FORM_ID = "lungrads-2022"
# ACR Lung-RADS v2026 (ADR 0015): a provisional draft, offered nowhere until physicians confirm it
LUNGRADS_2026_FORM_ID = "lungrads-2026"


class FormStandard(BaseModel):
    """The published standard a form follows."""

    name: str
    version: str
    release: str | None = None
    reference: str | None = None


class FormSummary(BaseModel):
    """A form (RADS system) this deployment offers."""

    id: str
    version: str
    title: str
    classification: str
    standard: FormStandard
    modality: str
    default: bool
    # the form has field definitions and a findings layout (GET /field-definitions?form=)
    ready: bool = False
