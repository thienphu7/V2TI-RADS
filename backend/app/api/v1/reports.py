"""Report case endpoints: CRUD, transcript, physician decisions, validation, finalization."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.deps import get_profile_user_id, get_reports, get_seen_version
from app.core.errors import ReportVersionRequiredError
from app.schemas.assessment import Issue
from app.schemas.reports import (
    ConfirmationCreate,
    OverrideWrite,
    ReportCreate,
    ReportEvent,
    ReportRead,
    ReportSummary,
    ReportUpdate,
    SectionEditWrite,
    SegmentCreate,
    SegmentSource,
    SegmentUpdate,
)
from app.services.reports import ReportService

router = APIRouter(prefix="/reports", tags=["reports"])
Service = Annotated[ReportService, Depends(get_reports)]
# the version the client made its change on (If-Match); None = it did not say
Seen = Annotated[int | None, Depends(get_seen_version)]


@router.get("")
async def list_reports(
    service: Service,
    form: Annotated[str | None, Query(description="Only this form's reports")] = None,
) -> list[ReportSummary]:
    """Case list, most recently updated first."""
    return service.list_reports(form)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_report(body: ReportCreate, service: Service) -> ReportRead:
    """Open a new draft case."""
    return service.create(body)


@router.get("/{report_id}")
async def get_report(report_id: str, service: Service) -> ReportRead:
    """Full case view with derived findings, assessment, issues and report text."""
    return service.get(report_id)


@router.patch("/{report_id}")
async def update_report(
    report_id: str, body: ReportUpdate, service: Service, seen: Seen
) -> ReportRead:
    """Change template, order details or signatories."""
    return service.update(report_id, body, seen)


@router.post("/{report_id}/transcript-segments", status_code=status.HTTP_201_CREATED)
async def create_segment(
    report_id: str, body: SegmentCreate, service: Service, request: Request
) -> ReportRead:
    """Append a typed transcript line; a `profile_id` must be the user's own (ADR 0009)."""
    return service.add_segment(
        report_id,
        body.text,
        SegmentSource.TYPED,
        profile_id=body.profile_id,
        user_id=get_profile_user_id(request, body.profile_id),
    )


@router.patch("/{report_id}/transcript-segments/{segment_id}")
async def update_segment(
    report_id: str,
    segment_id: str,
    body: SegmentUpdate,
    service: Service,
    request: Request,
    seen: Seen,
) -> ReportRead:
    """Correct a transcript line."""
    user_id = get_profile_user_id(request, body.profile_id)
    return service.edit_segment(report_id, segment_id, body.text, body.profile_id, user_id, seen)


@router.delete("/{report_id}/transcript-segments/{segment_id}")
async def delete_segment(
    report_id: str, segment_id: str, service: Service, seen: Seen
) -> ReportRead:
    """Remove a transcript line."""
    return service.delete_segment(report_id, segment_id, seen)


@router.post("/{report_id}/nodules", status_code=status.HTTP_201_CREATED)
async def create_nodule(report_id: str, service: Service) -> ReportRead:
    """Add a nodule by hand; the server allocates its id (never reused)."""
    return service.add_nodule(report_id)


@router.put("/{report_id}/overrides/{field_path}")
async def put_override(
    report_id: str, field_path: str, body: OverrideWrite, service: Service, seen: Seen
) -> ReportRead:
    """Physician value for one field."""
    return service.set_override(report_id, field_path, body, seen)


@router.delete("/{report_id}/overrides/{field_path}")
async def delete_override(
    report_id: str,
    field_path: str,
    service: Service,
    seen: Seen,
    nodule_anchor: Annotated[str | None, Query()] = None,
) -> ReportRead:
    """Let the field follow dictation again (409 NODULE_MOVED if the anchor no longer matches)."""
    return service.clear_override(report_id, field_path, nodule_anchor, seen)


@router.post("/{report_id}/confirmations")
async def create_confirmation(
    report_id: str, body: ConfirmationCreate, service: Service, seen: Seen
) -> ReportRead:
    """Accept all pending suggestions or default phrases."""
    return service.confirm(report_id, body.kind, seen)


@router.put("/{report_id}/section-edits/{section_key}")
async def put_section_edit(
    report_id: str, section_key: str, body: SectionEditWrite, service: Service, seen: Seen
) -> ReportRead:
    """Replace a section with the physician's text."""
    return service.set_section_edit(report_id, section_key, body.text, seen, body.lines)


@router.delete("/{report_id}/section-edits/{section_key}")
async def delete_section_edit(
    report_id: str, section_key: str, service: Service, seen: Seen
) -> ReportRead:
    """Return a section to the generated text."""
    return service.clear_section_edit(report_id, section_key, seen)


@router.post("/{report_id}/validation")
async def validate_report(report_id: str, service: Service) -> list[Issue]:
    """Re-run the rule engine and completeness checks."""
    return service.get(report_id).issues


@router.post("/{report_id}/finalization")
async def finalize_report(report_id: str, service: Service, seen: Seen) -> ReportRead:
    """Sign the version named in If-Match (409 FINALIZATION_BLOCKED while errors remain).

    409 REPORT_CHANGED when the case moved on since that version, 428 REPORT_VERSION_REQUIRED
    without the header.
    """
    if seen is None:
        raise ReportVersionRequiredError("If-Match must name the version that was read")
    return service.finalize(report_id, seen)


@router.delete("/{report_id}/finalization")
async def reopen_report(report_id: str, service: Service, seen: Seen) -> ReportRead:
    """Reopen a finalized report for editing."""
    return service.reopen(report_id, seen)


@router.post("/{report_id}/prints")
async def create_print(report_id: str, service: Service, seen: Seen) -> ReportRead:
    """Record a print of the completed report (409 REPORT_NOT_FINALIZED otherwise)."""
    return service.mark_printed(report_id, seen)


@router.get("/{report_id}/events")
async def list_events(report_id: str, service: Service) -> list[ReportEvent]:
    """Audit trail, newest first."""
    return service.events(report_id)
