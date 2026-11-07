"""Reference data for the UI: patients, templates, field definitions, report header."""

import json
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, status

from app.api.deps import get_reports
from app.core.config import get_settings
from app.core.errors import PatientNotFoundError
from app.domain.findings.fields import GLAND_FIELDS, NODULE_FIELDS, OTHER_FIELDS
from app.domain.report.render import DEFAULT_LABELS, DEFAULT_PHRASES
from app.messages.vi import ACR_REFERENCE, ACR_TERMS, FIELD_LABELS, OPTION_LABELS
from app.ontology import get_ontology
from app.schemas.reports import Patient, PatientStudy
from app.schemas.templates import ReportTemplate, TemplateWrite
from app.services.reports import ReportService

router = APIRouter(tags=["catalog"])
Service = Annotated[ReportService, Depends(get_reports)]


@router.get("/patients")
async def list_patients(request: Request) -> list[Patient]:
    """Mock patient list."""
    patients: list[Patient] = request.app.state.store.list_patients()
    return patients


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
async def list_templates(service: Service) -> list[ReportTemplate]:
    """Built-in and custom report templates."""
    return service.list_templates()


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
async def list_field_definitions(request: Request) -> dict[str, Any]:
    """Labels, options, ACR terms, points and constraints, all from the ontology."""
    rules = request.app.state.rules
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
            "label": FIELD_LABELS.get(spec.key, key),
            "options": options,
        }
    return {
        "fields": out,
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


@router.get("/report-header")
async def get_report_header() -> dict[str, Any]:
    """Hospital header printed on the report."""
    path = Path(get_settings().templates_dir) / "report_header.json"
    header: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return {k: v for k, v in header.items() if not k.startswith("_")}
