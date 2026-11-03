"""Local-only HTTP bridge for the synthetic React workspace, not a clinical API."""

import json
import sqlite3
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from threading import RLock
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ui.benchmark import benchmark_segments, load_cases
from ui.demo.fixtures import EVIDENCE, FIELD_LABELS, NODULES, SCENARIOS
from ui.listening import ListeningSession
from ui.report_store import ReportStore

TEMPLATES = {
    "Khảo sát tuyến giáp": ["right_lobe", "left_lobe", "isthmus", "lymph_nodes", "conclusion"],
    "Đánh giá nhân tuyến giáp": ["right_lobe", "left_lobe", "lymph_nodes", "conclusion"],
    "Theo dõi tuyến giáp": ["right_lobe", "left_lobe", "conclusion"],
}


class NewSession(BaseModel):
    """Explicit simulation source for a new isolated case."""

    scenario: Literal["A", "B", "C", "D", "E"] = "A"
    benchmark_id: str | None = None


class Action(BaseModel):
    """Revision-bound UI command; no executable or clinical expressions."""

    kind: Literal[
        "event",
        "edit",
        "identity",
        "template",
        "transcript",
        "validate",
        "review",
        "resolve",
        "retry",
        "complete",
    ]
    revision: int = Field(ge=0)
    path: str = ""
    value: str = ""
    sequence: int = -1
    status: str = ""
    completed: list[str] = Field(default_factory=list)
    accept: bool = False


class ArchiveUpdate(BaseModel):
    """Only notes and recoverable deletion can change on archived reports."""

    note: str | None = None
    deleted: bool | None = None


@dataclass
class Workspace:
    """Session metadata independent of presentation widgets."""

    listening: ListeningSession
    pid: str = ""
    template: str = next(iter(TEMPLATES))
    saved_revision: int | None = None

    def snapshot(self) -> dict[str, Any]:
        """Return current state and current-revision exports to the client."""
        session = self.listening
        report = session.report
        samples = [{"id": key, "text": text} for key, text in EVIDENCE.items()]
        reference = ""
        if session.benchmark_id:
            case = load_cases()[session.benchmark_id]
            samples = [
                {"id": f"seg-{i}", "text": text}
                for i, (text, _) in enumerate(benchmark_segments(case))
            ]
            if session.status == "finished":
                reference = case.reference
        if session.scenario == "B":
            samples = samples[: max(1, len(samples) // 2)]
        payload = json.loads(report.export_json())
        payload["patient_pid"] = self.pid
        pending = list(TEMPLATES[self.template]) + sorted(p for p in report.fields if "." in p)
        return {
            "session_id": report.session_id,
            "case_id": report.case_id,
            "revision": report.report_revision,
            "status": session.status,
            "sequence": session.sequence,
            "completed": session.completed,
            "scenario": session.scenario,
            "benchmark_id": session.benchmark_id,
            "pid": self.pid,
            "template": self.template,
            "saved_revision": self.saved_revision,
            "fields": {key: asdict(value) for key, value in report.fields.items()},
            "proposals": {key: asdict(value) for key, value in report.proposals.items()},
            "transcript": report.transcript,
            "extraction_stale": report.extraction_stale,
            "validation_revision": report.validation_revision,
            "reviewed_revision": report.reviewed_revision,
            "warnings": report.warnings(),
            "error": report.error,
            "notice": report.notice,
            "assessments": report.assessments(),
            "samples": samples,
            "reference": reference,
            "pending": [
                p for p in pending if not report.fields.get(p) or not report.fields[p].value
            ],
            "text": f"PID: {self.pid or 'Chưa có PID'}\n" + report.export_text(),
            "json": json.dumps(payload, ensure_ascii=False, indent=2),
        }


def create_app(database: Path | None = None) -> FastAPI:
    """Build a single-process localhost demo API and optionally serve the React build."""
    app = FastAPI(title="Voice2TI-RADS local synthetic workspace")
    sessions: dict[str, Workspace] = {}
    lock = RLock()

    def store() -> ReportStore:
        return ReportStore(database)

    def workspace(session_id: str) -> Workspace:
        if session_id not in sessions:
            raise HTTPException(404, "Phiên không còn trên máy chủ. Hãy tạo phiên mới.")
        return sessions[session_id]

    @app.exception_handler(sqlite3.Error)
    @app.exception_handler(OSError)
    async def storage_error(_request: Request, _error: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={
                "detail": (
                    "Không thể truy cập kho báo cáo. Dữ liệu phiên vẫn được giữ; "
                    "hãy thử lại hoặc tải bản xuất."
                )
            },
        )

    @app.get("/api/demo/config")
    def config() -> dict[str, Any]:
        return {
            "labels": FIELD_LABELS,
            "features": list(NODULES["N1"]),
            "templates": list(TEMPLATES),
            "scenarios": SCENARIOS,
            "benchmarks": [
                {"id": c.case_id, "category": c.category} for c in load_cases().values()
            ],
        }

    @app.post("/api/demo/sessions")
    def create(body: NewSession) -> dict[str, Any]:
        if body.benchmark_id and body.benchmark_id not in load_cases():
            raise HTTPException(422, "Mẫu benchmark không tồn tại.")
        with lock:
            item = Workspace(ListeningSession.create(body.scenario, body.benchmark_id))
            sessions[item.listening.report.session_id] = item
            return item.snapshot()

    @app.get("/api/demo/sessions/{session_id}")
    def read(session_id: str) -> dict[str, Any]:
        with lock:
            return workspace(session_id).snapshot()

    @app.post("/api/demo/sessions/{session_id}/actions")
    def mutate(session_id: str, body: Action) -> dict[str, Any]:
        with lock:
            item = workspace(session_id)
            session = item.listening
            report = session.report
            if body.revision != report.report_revision:
                raise HTTPException(
                    409, "Bản nháp đã thay đổi. Đã tải phiên bản mới; hãy thử lại thao tác."
                )
            if body.kind == "event":
                allowed = [sample["id"] for sample in item.snapshot()["samples"]]
                if body.completed != allowed[: len(body.completed)] or not session.receive(
                    session_id, body.sequence, body.status, body.completed
                ):
                    raise HTTPException(409, "Sự kiện ghi âm đã cũ hoặc không đúng phiên.")
            elif body.kind == "edit":
                if body.path not in report.fields:
                    raise HTTPException(422, "Trường không thuộc bản nháp hiện tại.")
                report.edit(body.path, body.value)
            elif body.kind == "identity":
                if item.pid != body.value.strip():
                    item.pid = body.value.strip()
                    report.touch()
            elif body.kind == "template":
                if body.value not in TEMPLATES:
                    raise HTTPException(422, "Mẫu báo cáo không tồn tại.")
                item.template = body.value
            elif body.kind == "transcript":
                report.edit_transcript(body.value)
            elif body.kind == "validate":
                report.validate()
            elif body.kind == "review":
                report.review()
            elif body.kind == "resolve":
                if body.path not in report.proposals:
                    raise HTTPException(409, "Đề xuất đã được xử lý.")
                report.resolve_proposal(body.path, body.accept)
            elif body.kind == "retry":
                if session.status != "error":
                    raise HTTPException(409, "Phiên không ở trạng thái cần thử lại.")
                session.receive(session_id, session.sequence + 1, "retry", session.completed)
            elif body.kind == "complete":
                if not item.pid or not session.completed:
                    raise HTTPException(422, "Nhập PID và ghi nhận lời đọc trước khi lưu báo cáo.")
                report.review()
                snapshot = item.snapshot()
                now = datetime.now()
                store().save(
                    {
                        "key": f"{session_id}:{report.report_revision}",
                        "case_id": report.case_id,
                        "revision": str(report.report_revision),
                        "created_at": now.isoformat(timespec="seconds"),
                        "time": now.strftime("%H:%M · %d/%m/%Y"),
                        "patient": "TRẦN THỊ MAI",
                        "physician": "BS. Nguyễn Văn A",
                        "pid": item.pid,
                        "text": snapshot["text"],
                        "json": snapshot["json"],
                    }
                )
                item.saved_revision = report.report_revision
                # Invalidate timer events queued before completion reached the server.
                session.sequence += 1
                if session.status != "finished":
                    session.status = "stopped"
            return item.snapshot()

    @app.get("/api/demo/reports")
    def reports() -> list[dict[str, str]]:
        return store().all()

    @app.patch("/api/demo/reports/{key}")
    def update_report(key: str, body: ArchiveUpdate) -> dict[str, bool]:
        with lock:
            archive = store()
            if not any(item["key"] == key for item in archive.all()):
                raise HTTPException(404, "Không tìm thấy báo cáo.")
            if body.note is not None:
                archive.set_note(key, body.note)
            if body.deleted is not None:
                archive.set_deleted(key, body.deleted)
            return {"ok": True}

    build = Path(__file__).parent / "web" / "dist"
    if build.exists():
        app.mount("/", StaticFiles(directory=build, html=True), name="react")
    return app


app = create_app()
