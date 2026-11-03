"""One-click, entirely simulated physician listening workspace."""

import sqlite3
from dataclasses import fields
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from ui.demo.fixtures import EVIDENCE
from ui.demo.views import STYLE, checks_panel, draft_editor, preview_panel
from ui.listening import ListeningSession
from ui.report_store import ReportStore
from ui.workspace_tools import (
    clinical_header,
    history_panel,
    responsive_layout,
    save_completed,
    template_panel,
    template_selector,
)

LISTENER = components.declare_component(
    "synthetic_listening", path=str(Path(__file__).parent / "listening_component")
)


def render(scenario: str = "A", staged: bool = False, benchmark_id: str | None = None) -> None:
    """Start a report from the recording control and apply finalized sample events."""
    st.markdown(STYLE, unsafe_allow_html=True)
    responsive_layout()
    if "listening" not in st.session_state:
        st.session_state["listening"] = ListeningSession.create(scenario, benchmark_id)
    session: ListeningSession = st.session_state["listening"]
    if not isinstance(session, ListeningSession):
        # Preserve report edits and event cursors while adopting the refreshed class methods.
        session = ListeningSession(
            **{
                item.name: getattr(session, item.name)
                for item in fields(ListeningSession)
                if hasattr(session, item.name)
            }
        )
        st.session_state["listening"] = session
    if (
        getattr(session, "scenario", None) != scenario
        or getattr(session, "benchmark_id", None) != benchmark_id
        or not hasattr(session, "retry_attempted")
    ):
        session = ListeningSession.create(scenario, benchmark_id)
        st.session_state["listening"] = session
    report = session.report
    if history_panel():
        return
    samples = [{"id": k, "text": v} for k, v in EVIDENCE.items()]
    if benchmark_id:
        from ui.benchmark import benchmark_segments, load_cases

        case = load_cases()[benchmark_id]
        samples = [
            {"id": f"seg-{i}", "text": text} for i, (text, _) in enumerate(benchmark_segments(case))
        ]
    if scenario == "B":
        samples = samples[: max(1, len(samples) // 2)]
    with st.sidebar:
        st.markdown("### Voice2TI-RADS")

        def update_pid() -> None:
            st.session_state[f"{report.session_id}:patient_pid"] = (
                st.session_state[f"{report.session_id}:pid"].strip()
            )
            report.touch()

        st.session_state.setdefault(
            f"{report.session_id}:pid",
            st.session_state.get(f"{report.session_id}:patient_pid", ""),
        )
        st.text_input(
            "Mã PID",
            key=f"{report.session_id}:pid",
            on_change=update_pid,
            placeholder="Nhập mã bệnh nhân",
        )
        if staged:
            st.caption(f"Kịch bản {scenario} · Ghi âm → transcript → bản nháp")
            if scenario == "B":
                st.caption("Kịch bản thiếu dữ kiện: chỉ phát N1; N2 để trống chờ bác sĩ bổ sung.")
        if st.button("Phiên mới", use_container_width=True):
            st.session_state["listening"] = ListeningSession.create(scenario, benchmark_id)
            st.session_state.pop("show_preview", None)
            st.rerun()
        if session.status != "idle":
            st.caption(f"{report.case_id} · Phiên bản {report.report_revision}")
        if staged:
            st.caption(
                {
                    "A": "Hoàn tất tự động",
                    "B": "Dữ kiện N2 còn thiếu",
                    "C": "Lỗi mô phỏng · có thể thử lại",
                    "D": "Kết quả cũ bị chặn",
                    "E": "Mỗi đoạn được chốt riêng",
                }[scenario]
            )
    clinical_header(report, session.status)
    with st.container(key="physician_workspace"):
        left, right = st.columns([1.8, 1], gap="small")
    with right:
        st.subheader("Ghi nhận lời đọc")
        event = LISTENER(
            session_id=report.session_id,
            samples=samples,
            scenario=scenario,
            segment_duration_ms=3000 if scenario in {"B", "C", "D", "E"} else 4500,
            completed=session.completed,
            sequence=session.sequence,
            started=session.status != "idle",
            status=session.status,
            retry_token=session.sequence if session.status == "idle" and scenario == "C" else -1,
            key=f"listener:{report.session_id}",
            default=None,
        )
        if (
            isinstance(event, dict)
            and isinstance(event.get("session_id"), str)
            and type(event.get("sequence")) is int
            and isinstance(event.get("status"), str)
            and isinstance(event.get("completed"), list)
            and all(isinstance(item, str) for item in event["completed"])
            and session.receive(
                event["session_id"], event["sequence"], event["status"], event["completed"]
            )
        ):
            st.rerun()
        template_panel(report)
        if report.fields:
            with st.expander("Kiểm tra & đề xuất", expanded=bool(report.proposals)):
                checks_panel(report)
            if report.transcript:
                with st.expander("Chỉnh sửa bản chép lời"):
                    key = f"{report.session_id}:editable_transcript"
                    st.session_state[key] = report.transcript

                    def save_transcript() -> None:
                        report.edit_transcript(st.session_state[key])

                    st.text_area("Bản chép lời đã chốt", key=key, on_change=save_transcript)
        if report.error:
            st.error(report.error)
            if scenario == "C" and st.button("Thử lại", type="primary"):
                session.status = "idle"
                session.sequence += 1
                report.error = ""
                st.rerun()
        if scenario == "D" and report.notice:
            st.warning(report.notice)
    with left:
        template_selector(report)
        if report.fields:
            draft_editor(report, show_heading=False)
            if report.validation_revision != report.report_revision:
                st.caption("Nội dung đã thay đổi · Cần kiểm tra lại trước khi xuất.")
        else:
            with st.container(border=True):
                st.markdown("**Sẵn sàng ghi nhận**")
                st.markdown(
                    "Thông tin thăm khám\n\nKhảo sát tuyến giáp\n\n"
                    "Nhân tuyến giáp\n\nHạch cổ & kết luận"
                )
    if session.completed:
        with left:
            preview_panel(report)
            if st.button("Hoàn thành & lưu báo cáo", type="primary"):
                pid = st.session_state.get(f"{report.session_id}:patient_pid", "").strip()
                if not pid:
                    st.error("Nhập mã PID trong thanh công cụ trước khi lưu báo cáo.")
                    return
                report.review()
                save_completed(report, st.session_state["completed_reports"], pid=pid)
                try:
                    snapshot = next(
                        item
                        for item in st.session_state["completed_reports"]
                        if item["key"] == f"{report.session_id}:{report.report_revision}"
                    )
                    ReportStore().save(snapshot)
                except (OSError, sqlite3.Error):
                    st.error("Không thể lưu báo cáo vào kho cục bộ. Hãy tải bản xuất và thử lại.")
                    return
                if session.status != "finished":
                    session.status = "stopped"
                st.rerun()

    if benchmark_id and session.status == "finished":
        with st.expander("Báo cáo tham chiếu benchmark"):
            st.text(case.reference)
