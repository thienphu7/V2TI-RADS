"""Forms (RADS systems, ``data/forms/<id>/pack.yaml``) as the API and stored data name them."""

from pydantic import BaseModel

# The form of every report and template made before forms could be chosen: TI-RADS was the only one.
TIRADS_FORM_ID = "tirads-acr-2017"
TIRADS_FORM_VERSION = "1.0"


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
