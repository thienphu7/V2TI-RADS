"""Reference data for the UI: forms, patients, templates, field definitions, report header."""

import json
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.deps import get_app_settings, get_patients, get_reports
from app.core.errors import (
    FormNotReadyError,
    PatientNotFoundError,
    PatientRegistrationDisabledError,
)
from app.schemas.forms import FormSummary
from app.schemas.reports import (
    Patient,
    PatientCreate,
    PatientDirectoryInfo,
    PatientLookup,
    PatientStudy,
)
from app.schemas.templates import AnyTemplate, ReportTemplate, TemplateWrite
from app.services.interfaces import PatientDirectory
from app.services.reports import ReportService

router = APIRouter(tags=["catalog"])
Service = Annotated[ReportService, Depends(get_reports)]
Directory = Annotated[PatientDirectory, Depends(get_patients)]
FormQuery = Annotated[
    str | None, Query(description="A form id (V2R_FORMS); the default when absent")
]


@router.get("/forms")
async def list_forms(service: Service) -> list[FormSummary]:
    """The forms (RADS systems) a new report can be made with, the default first.

    ``ready``: the form has field definitions and a layout, so the UI can offer it.
    """
    return [f.model_copy(update={"ready": f.id in service.systems}) for f in service.list_forms()]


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
    """Add a patient to the local directory (V2R_PATIENT_REGISTRATION)."""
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
async def list_templates(service: Service, form: FormQuery = None) -> list[AnyTemplate]:
    """Built-in and custom report templates; only those of ``form`` when named.

    Lung-RADS templates are the pack's (``LungReportTemplate``): read-only, other blocks.
    """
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
async def list_field_definitions(service: Service, form: FormQuery = None) -> dict[str, Any]:
    """Fields, findings layout and scoring reference of one form (the default when not named).

    Also those of a form no longer offered: its reports are still opened with them.
    """
    pack = service.readable_form(form)
    system = service.systems.get(pack.id)
    if system is None:
        raise FormNotReadyError(f"Form {pack.id} has no fields or layout yet", {"form_id": pack.id})
    return {"form_id": pack.id, "form_version": pack.version, **system.field_definitions()}


@router.get("/report-header")
async def get_report_header(request: Request) -> dict[str, Any]:
    """Hospital header printed on the report (a neutral one in the online demo)."""
    settings = get_app_settings(request)
    name = "report_header.demo.json" if settings.demo_mode else "report_header.json"
    path = Path(settings.templates_dir) / name
    header: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return {k: v for k, v in header.items() if not k.startswith("_")}
