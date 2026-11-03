"""Session-bound events for a timed, entirely synthetic listening prototype."""

from dataclasses import dataclass, field

from ui.demo.fixtures import EVIDENCE, NODULES, fixture_values
from ui.demo.state import DemoState, Fact, Proposal


@dataclass
class ListeningSession:
    """Merge cumulative browser snapshots without overwriting physician edits."""

    report: DemoState
    scenario: str = "A"
    status: str = "idle"
    sequence: int = -1
    completed: list[str] = field(default_factory=list)
    pending_source_revision: int | None = None
    retry_attempted: bool = False
    benchmark_id: str | None = None

    @classmethod
    def create(cls, scenario: str = "A", benchmark_id: str | None = None) -> "ListeningSession":
        """Allocate a stable identity and selected synthetic scenario."""
        if scenario not in {"A", "B", "C", "D", "E"}:
            raise ValueError("Unknown listening scenario")
        return cls(DemoState.create(scenario), scenario=scenario, benchmark_id=benchmark_id)

    def receive(self, session_id: str, sequence: int, status: str, completed: list[str]) -> bool:
        """Apply a valid cumulative snapshot, rejecting foreign or reordered events."""
        if self.benchmark_id:
            return self.receive_benchmark(session_id, sequence, status, completed)
        if (
            session_id != self.report.session_id
            or sequence <= self.sequence
            or status not in {"recording", "paused", "stopped", "finished", "retry"}
            or completed not in ([], ["N1"], ["N1", "N2"])
            or completed[: len(self.completed)] != self.completed
        ):
            return False
        self.sequence = sequence
        self.status = status
        if (
            self.scenario == "C"
            and not self.retry_attempted
            and not self.report.fields
            and status == "recording"
        ):
            self.status = "error"
            self.report.error = (
                "Provider mô phỏng tạm thời không phản hồi. Bấm Thử lại để tiếp tục."
            )
            return True
        if status == "retry":
            self.retry_attempted = True
            self.status = "recording"
            self.report.error = ""
            return True
        if not self.report.fields:
            self.report.fields = {path: Fact(None) for path in fixture_values("A")}
            self.report.input_source = "Ghi âm mô phỏng"
            self.report.current_step = 2
            if self.scenario == "D":
                self.pending_source_revision = self.report.report_revision
                self.report.edit("N1.size_mm", "20")
        if self.scenario == "B" and "N2" in completed:
            self.report.error = "Kịch bản B dừng ở N1: N2 thiếu dữ kiện. Bổ sung trong bản nháp."
            completed = ["N1"]
            self.status = "stopped"
        if self.scenario == "D" and "N1" in completed and not self.completed:
            path = "N1.size_mm"
            if self.pending_source_revision != self.report.report_revision:
                self.report.notice = "Kết quả cũ bị từ chối: revision đã đổi. Giữ kích thước 20 mm."
                self.completed = ["N1"]
                self.report.transcript_status = "edited"
                self.report.validation_revision = None
                self.status = "stopped"
                return True
        for nodule_id in completed[len(self.completed) :]:
            quote = EVIDENCE[nodule_id]
            self.report.transcript = "\n".join(filter(None, [self.report.transcript, quote]))
            self.report.segments[nodule_id] = quote
            self.report.touch()
            for name, value in NODULES[nodule_id].items():
                path = f"{nodule_id}.{name}"
                previous = self.report.fields[path]
                if path in self.report.manual_fields:
                    if value is not None and value != previous.value:
                        self.report.proposals[path] = Proposal(path, value, quote)
                    continue
                self.report.fields[path] = Fact(value, "fixture", quote if value else "")
            self.completed.append(nodule_id)
        self.report.transcript_status = "ready" if completed else "processing"
        self.report.extraction_transcript = self.report.transcript
        self.report.validate()
        return True

    def receive_benchmark(
        self, session_id: str, sequence: int, status: str, completed: list[str]
    ) -> bool:
        """Merge evidence-backed benchmark segments without overwriting manual edits."""
        from ui.benchmark import benchmark_segments, load_cases

        assert self.benchmark_id is not None
        segments = benchmark_segments(load_cases()[self.benchmark_id])
        ids = [f"seg-{i}" for i in range(len(segments))]
        if (
            session_id != self.report.session_id
            or sequence <= self.sequence
            or completed != ids[: len(completed)]
            or completed[: len(self.completed)] != self.completed
            or status not in {"recording", "paused", "stopped", "finished", "retry"}
        ):
            return False
        self.sequence = sequence
        self.status = status
        if self.scenario == "C" and not self.retry_attempted and status == "recording":
            self.status = "error"
            self.report.error = "Lỗi mô phỏng. Bấm Thử lại để tiếp tục."
            return True
        if status == "retry":
            self.retry_attempted = True
            self.status = "recording"
            self.report.error = ""
            return True
        if not self.report.fields:
            self.report.fields = {k: Fact(None) for k in fixture_values("A") if "." not in k}
            for _, values in segments:
                for path in values:
                    if "." in path:
                        for name in NODULES["N1"]:
                            self.report.fields.setdefault(
                                f"{path.split('.')[0]}.{name}", Fact(None)
                            )
            self.report.input_source = f"Benchmark mô phỏng {self.benchmark_id}"
        for i in range(len(self.completed), len(completed)):
            quote, values = segments[i]
            self.report.transcript = "\n".join(filter(None, [self.report.transcript, quote]))
            self.report.segments[ids[i]] = quote
            self.report.touch()
            for path, value in values.items():
                if path in self.report.manual_fields:
                    if self.report.fields[path].value != value:
                        self.report.proposals[path] = Proposal(path, value, quote)
                else:
                    self.report.fields[path] = Fact(value, "benchmark", quote)
        self.completed = completed.copy()
        self.report.transcript_status = "ready" if completed else "processing"
        self.report.extraction_transcript = self.report.transcript
        self.report.validate()
        return True
