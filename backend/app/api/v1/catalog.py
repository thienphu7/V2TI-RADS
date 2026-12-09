"""Reference data for the UI: forms, patients, templates, field definitions, report header."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.deps import get_app_settings, get_patients, get_reports
from app.core.errors import (
    FormNotReadyError,
    PatientNotFoundError,
    PatientRegistrationDisabledError,
)
from app.domain.findings.fields import GLAND_FIELDS, NODULE_FIELDS, OTHER_FIELDS
from app.domain.findings.layout import TIRADS_LAYOUT, unit_of
from app.domain.report.render import DEFAULT_LABELS, DEFAULT_PHRASES
from app.domain.tirads.rules import TiradsRules
from app.forms import TIRADS_FORM_ID
from app.messages.vi import ACR_REFERENCE, ACR_TERMS, FIELD_LABELS, OPTION_LABELS, PATH_LABELS
from app.ontology import get_ontology
from app.schemas.forms import FormSummary
from app.schemas.reports import (
    Patient,
    PatientCreate,
    PatientDirectoryInfo,
    PatientLookup,
    PatientStudy,
)
from app.schemas.templates import ReportTemplate, TemplateWrite
from app.services.interfaces import PatientDirectory
from app.services.reports import ReportService

router = APIRouter(tags=["catalog"])
Service = Annotated[ReportService, Depends(get_reports)]
Directory = Annotated[PatientDirectory, Depends(get_patients)]
FormQuery = Annotated[
    str | None, Query(description="A form id (V2T_FORMS); the default when absent")
]


@router.get("/forms")
async def list_forms(service: Service) -> list[FormSummary]:
    """The forms (RADS systems) a new report can be made with, the default first."""
    return service.list_forms()


@router.get("/patient-directory")
async def get_patient_directory(directory: Directory) -> PatientDirectoryInfo:
    """Where patients come from and whether the UI may list or register them."""
    return PatientDirectoryInfo(
        source=directory.source,
        can_list=directory.can_list,
        can_register=directory.can_register,
    )


@router.get("/patients")
async def list_patients(directory: Directory) -> list[Patient]:
    """Every patient (local directory only), for PID suggestions in the new-case dialog."""
    if not directory.can_list:
        raise PatientNotFoundError("This patient directory cannot be listed")
    return directory.list_patients()


@router.post("/patients/lookup")
async def lookup_patient(body: PatientLookup, directory: Directory) -> Patient:
    """The patient with this PID; the PID is in the body, never in the URL."""
    patient = directory.find_by_pid(body.pid)
    if patient is None:
        raise PatientNotFoundError("No patient with this PID")
    return patient


@router.post("/patients", status_code=status.HTTP_201_CREATED)
async def register_patient(body: PatientCreate, directory: Directory) -> Patient:
    """Add a patient to the local directory (V2T_PATIENT_REGISTRATION)."""
    if not directory.can_register:
        raise PatientRegistrationDisabledError("Patients come from the hospital system")
    return directory.register(body)


@router.get("/patients/{patient_id}")
async def get_patient(patient_id: str, request: Request) -> Patient:
    """One patient."""
    patient: Patient | None = request.app.state.store.get_patient(patient_id)
    if patient is None:
        raise PatientNotFoundError(f"Patient {patient_id} not found")
    return patient


@router.get("/patients/{patient_id}/reports")
async def list_patient_reports(patient_id: str, service: Service) -> list[PatientStudy]:
    """Ultrasound history of a patient, newest first."""
    return service.patient_studies(patient_id)


@router.get("/templates")
async def list_templates(service: Service, form: FormQuery = None) -> list[ReportTemplate]:
    """Built-in and custom report templates; only those of ``form`` when named."""
    return service.list_templates(form)


@router.post("/templates", status_code=status.HTTP_201_CREATED)
async def create_template(body: TemplateWrite, service: Service) -> ReportTemplate:
    """Save a custom template."""
    return service.save_template(body)


@router.put("/templates/{template_id}")
async def update_template(
    template_id: str, body: TemplateWrite, service: Service
) -> ReportTemplate:
    """Update a custom template."""
    return service.save_template(body, template_id)


@router.delete("/templates/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_template(template_id: str, service: Service) -> None:
    """Delete a custom template."""
    service.delete_template(template_id)


@router.get("/field-definitions")
async def list_field_definitions(
    request: Request, service: Service, form: FormQuery = None
) -> dict[str, Any]:
    """Fields, findings layout and scoring reference of one form (the default when not named)."""
    pack = service.form(form)
    build = FIELD_DEFINITIONS.get(pack.id)
    if build is None:
        raise FormNotReadyError(f"Form {pack.id} has no fields or layout yet", {"form_id": pack.id})
    return {"form_id": pack.id, "form_version": pack.version, **build(request.app.state.rules)}


def tirads_field_definitions(rules: TiradsRules) -> dict[str, Any]:
    """Labels, options, ACR terms, points and constraints of TI-RADS, all from the ontology."""
    onto = get_ontology()
    specs = {**GLAND_FIELDS, **{f"nodule.{k}": v for k, v in NODULE_FIELDS.items()}, **OTHER_FIELDS}
    out = {}
    for key, spec in specs.items():
        cat = spec.acr_category
        options = [
            {
                "value": value,
                "label": label,
                "acr_term": ACR_TERMS.get(cat, {}).get(value) if cat else None,
                "points": rules.points.get(cat, {}).get(value) if cat else None,
            }
            for value, label in OPTION_LABELS.get(spec.key, {}).items()
        ]
        out[key] = {
            "key": spec.key,
            "kind": spec.kind.value,
            "acr_category": cat,
            "label": PATH_LABELS.get(key) or FIELD_LABELS.get(spec.key, key),
            "options": options,
            "unit": unit_of(key, spec.kind.value),
        }
    return {
        "fields": out,
        # sections and rows of the findings column (domain/findings/layout.py)
        "layout": TIRADS_LAYOUT,
        "acr_reference": ACR_REFERENCE,
        "rules_version": rules.rules_version,
        "ontology_version": f"{onto.ontology_version}+{onto.content_hash()}",
        "constraints": [
            {"id": c.id, "severity": c.severity, "source": c.source} for c in onto.constraints
        ],
        "tr_levels": [r.model_dump() for r in rules.tr_levels],
        "thresholds_mm": {k: v.model_dump() for k, v in rules.recommendations_mm.items()},
        # department FNA rules in force (empty when V2T_DEPARTMENT_RULES=off)
        "department_rules": [r.model_dump() for r in rules.fna_always],
        "follow_up_schedule": rules.follow_up_schedule,
        "default_phrases": DEFAULT_PHRASES,
        "default_labels": DEFAULT_LABELS,
    }


# The fields and findings layout of each form; a form missing here is enabled but not built yet.
FIELD_DEFINITIONS: dict[str, Callable[[TiradsRules], dict[str, Any]]] = {
    TIRADS_FORM_ID: tirads_field_definitions,
}


@router.get("/report-header")
async def get_report_header(request: Request) -> dict[str, Any]:
    """Hospital header printed on the report (a neutral one in the online demo)."""
    settings = get_app_settings(request)
    name = "report_header.demo.json" if settings.demo_mode else "report_header.json"
    path = Path(settings.templates_dir) / name
    header: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return {k: v for k, v in header.items() if not k.startswith("_")}
