"""Revision-safe state machine for a local, synthetic product demonstration."""

import json
from dataclasses import asdict, dataclass, field
from uuid import uuid4

from ui.demo.fixtures import (
    ASSESSMENTS,
    EVIDENCE,
    FIELD_LABELS,
    LABEL,
    MISSING_EVIDENCE,
    REPLAY,
    fixture_transcript,
    fixture_values,
)


@dataclass(frozen=True)
class Fact:
    """A value with explicit provenance and verbatim synthetic evidence."""

    value: str | None
    source: str = "fixture"
    evidence: str = ""


@dataclass(frozen=True)
class Operation:
    """An immutable response envelope bound to its originating report."""

    operation_id: str
    session_id: str
    revision: int
    kind: str
    transcript: str
    values: tuple[tuple[str, str | None], ...]
    should_fail: bool = False


@dataclass(frozen=True)
class Proposal:
    """An explicit replay conflict requiring a physician decision."""

    path: str
    value: str
    evidence: str


@dataclass
class DemoState:
    """All report and simulation state retained across Streamlit reruns."""

    case_id: str
    session_id: str
    selected_scenario: str
    report_revision: int = 0
    current_step: int = 1
    input_source: str | None = None
    transcript: str = ""
    transcript_status: str = "empty"
    extraction_transcript: str | None = None
    fields: dict[str, Fact] = field(default_factory=dict)
    manual_fields: set[str] = field(default_factory=set)
    validation_revision: int | None = None
    reviewed_revision: int | None = None
    pending: Operation | None = None
    fail_next: str | None = None
    error: str = ""
    notice: str = ""
    replay_cursor: int = 0
    paused: bool = False
    partial_transcript: str = ""
    segments: dict[str, str] = field(default_factory=dict)
    proposals: dict[str, Proposal] = field(default_factory=dict)
    consumed_operations: set[str] = field(default_factory=set)

    @classmethod
    def create(cls, scenario: str) -> "DemoState":
        """Create a fresh case without copying any old report buffers."""
        return cls(
            case_id=f"DEMO-{uuid4().hex[:8].upper()}",
            session_id=str(uuid4()),
            selected_scenario=scenario,
            fail_next="asr" if scenario == "C" else None,
        )

    @property
    def extraction_stale(self) -> bool:
        """Whether the draft extraction no longer matches the transcript."""
        return bool(self.fields) and self.extraction_transcript != self.transcript

    def touch(self) -> None:
        """Invalidate review whenever report content changes."""
        self.report_revision += 1
        self.reviewed_revision = None
        if self.fields:
            self.current_step = 5

    def receive_input(self, source: str) -> None:
        """Record an input type without storing audio or inferring its contents."""
        self.input_source = source
        self.current_step = 2
        self.notice = "Đã nhận đầu vào. Transcript tiếp theo vẫn là dữ liệu mô phỏng."

    def begin(self, kind: str) -> Operation | None:
        """Capture an operation only when its explicit prerequisites hold."""
        self.error = ""
        if self.pending:
            return None
        if kind == "asr" and not self.input_source:
            return None
        if kind == "extract" and self.transcript != fixture_transcript(self.selected_scenario):
            self.error = "Transcript đã sửa. Khôi phục transcript mẫu để trích xuất mô phỏng."
            return None
        if kind not in ("asr", "extract"):
            return None
        operation = Operation(
            str(uuid4()),
            self.session_id,
            self.report_revision,
            kind,
            fixture_transcript(self.selected_scenario),
            tuple(fixture_values(self.selected_scenario).items()),
            self.fail_next == kind,
        )
        if self.fail_next == kind:
            self.fail_next = None
        self.pending = operation
        self.transcript_status = "processing" if kind == "asr" else self.transcript_status
        return operation

    def complete(self, operation: Operation | None) -> bool:
        """Apply a matching response; reject stale, foreign or repeated responses."""
        if operation is None:
            return False
        if self.pending and self.pending.operation_id == operation.operation_id:
            self.pending = None
        if (
            operation.session_id != self.session_id
            or operation.revision != self.report_revision
            or operation.operation_id in self.consumed_operations
        ):
            self.notice = "Đã từ chối kết quả cũ: session/revision không còn phù hợp hoặc đã nhận."
            self.transcript_status = "edited" if self.transcript else "empty"
            return False
        self.consumed_operations.add(operation.operation_id)
        if operation.should_fail:
            self.error = "Provider mô phỏng không phản hồi. Dữ liệu được giữ nguyên; hãy thử lại."
            self.transcript_status = "ready" if self.transcript else "error"
            return False
        self.error = ""
        if operation.kind == "asr":
            if self.transcript != operation.transcript:
                self.transcript = operation.transcript
                self.touch()
            self.transcript_status = "ready"
            self.current_step = 3
        else:
            changed = False
            for path, value in operation.values:
                if path in self.manual_fields:
                    continue
                fact = Fact(value, "fixture", self.evidence_for(path) if value else "")
                if self.fields.get(path) != fact:
                    self.fields[path] = fact
                    changed = True
            if changed:
                self.touch()
            self.extraction_transcript = self.transcript
            self.current_step = 4
        self.notice = "Hoàn tất mô phỏng. Kết quả từ fixture, không xử lý audio thật."
        return True

    def evidence_for(self, path: str) -> str:
        """Find a synthetic nodule quote without inventing absent evidence."""
        nodule_id = path.split(".")[0]
        if nodule_id == "N2" and self.selected_scenario == "B":
            return MISSING_EVIDENCE
        return EVIDENCE.get(nodule_id, "")

    def edit_transcript(self, text: str) -> None:
        """Persist transcript edits and invalidate downstream extraction."""
        if text != self.transcript:
            self.transcript = text
            self.transcript_status = "edited"
            self.touch()
            self.current_step = 3

    def edit(self, path: str, value: str) -> None:
        """Persist a manual field edit without interpreting its clinical meaning."""
        normalized = value.strip() or None
        previous = self.fields.get(path, Fact(None))
        if previous.value != normalized:
            self.fields[path] = Fact(normalized, "physician")
            self.manual_fields.add(path)
            self.touch()

    def missing(self) -> list[str]:
        """List unrecorded fields, not a clinical completeness verdict."""
        return [path for path, fact in self.fields.items() if fact.value is None]

    def assessments(self) -> dict[str, str | None]:
        """Expose fixture labels only while all relevant fixture inputs match."""
        baseline = fixture_values(self.selected_scenario)
        assessments: dict[str, str | None] = {}
        for nodule_id in ("N1", "N2"):
            paths = [path for path in baseline if path.startswith(nodule_id + ".")]
            applicable = (
                bool(self.fields)
                and not self.extraction_stale
                and self.transcript == fixture_transcript(self.selected_scenario)
                and all(self.fields.get(path, Fact(None)).value == baseline[path] for path in paths)
                and all(
                    baseline[path] is not None
                    for path in paths
                    if not path.endswith("dictated_classification")
                )
            )
            assessments[nodule_id] = ASSESSMENTS[nodule_id] if applicable else None
        return assessments

    def validate(self) -> None:
        """Bind presentation checks to the current revision, without scoring rules."""
        if self.fields:
            self.validation_revision = self.report_revision
            self.current_step = 6

    def review(self) -> None:
        """Record viewing of this draft revision, never clinical approval."""
        if self.fields:
            self.reviewed_revision = self.report_revision
            self.current_step = 8

    def warnings(self) -> list[str]:
        """Build current warnings used by both preview and downloads."""
        warnings = []
        if self.validation_revision != self.report_revision:
            warnings.append("Cần kiểm tra lại: kết quả kiểm tra chưa có hoặc đã cũ.")
        if self.extraction_stale:
            warnings.append("Trích xuất đã cũ so với transcript.")
        if self.missing():
            warnings.append(
                "Chưa ghi nhận: " + ", ".join(self.path_label(path) for path in self.missing())
            )
        for nodule_id, assessment in self.assessments().items():
            if assessment is None:
                warnings.append(
                    f"{nodule_id}: đánh giá hệ thống mô phỏng không còn áp dụng / chưa đủ dữ kiện."
                )
        if self.proposals:
            warnings.append(f"Còn {len(self.proposals)} đề xuất replay chưa xử lý.")
        return warnings

    @staticmethod
    def path_label(path: str) -> str:
        """Translate a stable field path for physician-facing rendering."""
        parts = path.split(".")
        return (parts[0] + " · " if len(parts) > 1 else "") + FIELD_LABELS[parts[-1]]

    def export_json(self) -> str:
        """Serialize the current revision and validity metadata, never the original fixture."""
        payload = {
            "mode": LABEL,
            "document_type": "Bản nháp — không phải phê duyệt lâm sàng",
            "case_id": self.case_id,
            "session_id": self.session_id,
            "report_revision": self.report_revision,
            "reviewed_revision": self.reviewed_revision,
            "review_status": "Đã xem bản nháp"
            if self.reviewed_revision == self.report_revision
            else "Chưa xem lại",
            "validation_revision": self.validation_revision,
            "validation_current": self.validation_revision == self.report_revision,
            "transcript": self.transcript,
            "extraction_stale": self.extraction_stale,
            "fields": {path: asdict(fact) for path, fact in self.fields.items()},
            "simulated_assessments": self.assessments(),
            "warnings": self.warnings(),
            "segments": self.segments,
        }
        return json.dumps(payload, ensure_ascii=False, indent=2)

    def export_text(self) -> str:
        """Render the exact downloadable draft for on-screen preview."""
        payload = json.loads(self.export_json())
        lines = [
            LABEL,
            payload["document_type"],
            f"Mã ca: {self.case_id}",
            f"Revision: {self.report_revision}",
            f"Trạng thái: {payload['review_status']}",
            f"Revision kiểm tra: {self.validation_revision}",
            "",
            "NỘI DUNG BẢN NHÁP",
        ]
        for path, fact in self.fields.items():
            source = "Bác sĩ sửa" if fact.source == "physician" else "Dữ liệu mô phỏng"
            lines.append(f"{self.path_label(path)}: {fact.value or 'Chưa ghi nhận'} [{source}]")
        lines.extend(["", "ĐÁNH GIÁ HỆ THỐNG MÔ PHỎNG (không phải bộ luật lâm sàng)"])
        for nodule_id, assessment in self.assessments().items():
            lines.append(f"{nodule_id}: {assessment or 'Không còn áp dụng / chưa đủ dữ kiện'}")
        lines.extend(["", "CẢNH BÁO", *self.warnings(), "", "TRANSCRIPT", self.transcript])
        return "\n".join(lines)

    def replay_next(self) -> None:
        """Advance one deterministic event unless replay is paused or finished."""
        if self.paused or self.replay_cursor >= len(REPLAY) or not self.fields:
            return
        event = REPLAY[self.replay_cursor]
        self.replay_cursor += 1
        self.apply_segment(*event)

    def replay_duplicate(self) -> None:
        """Redeliver the last finalized segment to demonstrate idempotency."""
        for event in reversed(REPLAY[: self.replay_cursor]):
            if event[1]:
                self.apply_segment(*event)
                return

    def apply_segment(
        self, segment_id: str, final: bool, text: str, updates: dict[str, str]
    ) -> None:
        """Merge finalized synthetic evidence while protecting physician edits."""
        if segment_id in self.segments:
            self.notice = f"Đã bỏ qua đoạn trùng {segment_id}."
            return
        if not final:
            self.partial_transcript = text
            return
        self.segments[segment_id] = text
        self.partial_transcript = ""
        self.transcript += "\n" + text
        self.touch()
        for path, value in updates.items():
            if self.fields.get(path, Fact(None)).value == value:
                continue
            if path in self.manual_fields:
                self.proposals[f"{segment_id}:{path}"] = Proposal(path, value, text)
            else:
                self.fields[path] = Fact(value, "replay", text)
                self.touch()
        self.notice = f"Đã nhận đoạn chốt {segment_id}; giữ nguyên các trường bác sĩ sửa."

    def resolve_proposal(self, proposal_id: str, accept: bool) -> None:
        """Apply only an explicitly accepted conflict as a physician decision."""
        proposal = self.proposals.pop(proposal_id)
        revision = self.report_revision
        if accept:
            self.edit(proposal.path, proposal.value)
        else:
            self.notice = "Đã bỏ qua đề xuất; giữ nguyên dữ kiện hiện tại."
        if self.report_revision == revision:
            self.touch()
