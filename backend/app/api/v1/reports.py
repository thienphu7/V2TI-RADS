"""Report endpoints (full pipeline, retrieval, validation)."""

from fastapi import APIRouter

router = APIRouter(prefix="/reports", tags=["reports"])

# TODO(sv3, #4): POST /reports, GET /reports/{report_id}, POST /reports/{report_id}/validation.
