"""Vietnamese presentation components for the isolated synthetic workflow."""

import streamlit as st

from ui.demo.fixtures import FIELD_LABELS, LABEL, REPLAY, SCENARIOS, fixture_transcript
from ui.demo.state import DemoState, Fact

STEPS = ("Tạo ca", "Đầu vào", "Transcript", "Dữ kiện", "Bản nháp", "Kiểm tra", "Xem lại", "Xuất")
STYLE = """
<style>
.stApp {background:#f3f5f8;color:#1e293b;color-scheme:light;
 font-family:"Segoe UI",system-ui,sans-serif}
.block-container {padding-top:3.5rem;max-width:1440px;padding-bottom:3rem}
h1,h2,h3 {color:#172b4d!important;letter-spacing:-.02em}
h1 {font-size:2rem!important} h3 {font-size:1.25rem!important;font-weight:700!important}
[data-testid="stSidebar"] {background:#fff;border-right:1px solid #dce2eb}
[data-testid="stMarkdownContainer"] p,
[data-testid="stWidgetLabel"] p {font-size:1rem;line-height:1.6}
[data-testid="stWidgetLabel"] p {font-weight:600;color:#334155}
[data-testid="stCaptionContainer"] p {font-size:.9375rem;color:#526176}
[data-testid="stTextInput"] input,[data-testid="stTextArea"] textarea,
[data-baseweb="select"] {font-size:1rem!important;color:#1e293b}
[data-baseweb="input"],[data-baseweb="textarea"],
[data-baseweb="select"] > div {background:#fff;border-color:#a9b6c8;border-radius:6px}
[data-baseweb="input"]:focus-within,[data-baseweb="textarea"]:focus-within {
 border-color:#1d4ed8;box-shadow:0 0 0 2px #1d4ed826}
input::placeholder,textarea::placeholder {color:#64748b;opacity:1}
.eyebrow {color:#1d4ed8;font-size:.9375rem;letter-spacing:.08em;font-weight:700}
.mode-label {color:#526176;font-size:.9375rem;margin:-.4rem 0 1rem}
.steps {display:flex;gap:8px;flex-wrap:wrap;margin:12px 0 20px}
.step {padding:8px 12px;border:1px solid #dce2eb;border-radius:6px;color:#475569;
 background:#fff;font-size:1rem}
.step.active {background:#1d4ed8;color:white;border-color:#1d4ed8;font-weight:600}
.step.done {background:#eaf4ef;color:#246347}
button[kind="primary"] {background:#1d4ed8;border-color:#1d4ed8;color:#fff}
button[kind="primary"]:hover {background:#1e40af;border-color:#1e40af;color:#fff}
button {min-height:46px;font-weight:600}
button:focus-visible {outline:3px solid #2563eb!important;outline-offset:3px}
[data-testid="stVerticalBlockBorderWrapper"] {background:white;border-radius:0}
[data-testid="stMetricValue"] {font-size:1.65rem}
[data-testid="stText"] {font-size:1rem;line-height:1.7}
@media(max-width:800px) {.block-container {padding:1rem}.step {padding:6px 8px}}
</style>
"""


def reset() -> None:
    """Clear all per-case data, including widget buffers and test envelopes."""
    for key in list(st.session_state):
        if key not in ("scenario", "guidance", "compact_ui_v1", "staged_mode"):
            del st.session_state[key]


def sidebar() -> DemoState | None:
    """Keep presentation controls out of the physician's primary workspace."""
    with st.sidebar:
        st.markdown('<div class="eyebrow">VOICE2TI-RADS</div>', unsafe_allow_html=True)
        st.subheader("Phiên thăm khám")
        st.divider()
        if not st.session_state.get("compact_ui_v1"):
            st.session_state["guidance"] = False
            st.session_state["compact_ui_v1"] = True
        with st.expander("Công cụ trình diễn"):
            scenario = st.selectbox(
                "Kịch bản cho ca mới", list(SCENARIOS), format_func=SCENARIOS.get, key="scenario"
            )
            st.toggle("Hướng dẫn trình diễn", value=False, key="guidance")
            if st.button("Đặt lại demo", use_container_width=True):
                reset()
                st.rerun()
            st.caption("Tạo ca mới áp dụng kịch bản đã chọn và xóa nội dung ca trước.")
        if st.button("Tạo ca demo", type="primary", use_container_width=True):
            late = st.session_state.get("late_response")
            reset()
            st.session_state["demo"] = DemoState.create(scenario)
            if late:
                st.session_state["late_response"] = late
            st.rerun()
        state: DemoState | None = st.session_state.get("demo")
        if state:
            st.divider()
            st.markdown(f"**{state.case_id}**")
            st.caption(f"{len(state.manual_fields)} trường bác sĩ sửa")
        with st.expander("Thông tin phiên & giới hạn"):
            if state:
                st.caption(SCENARIOS[state.selected_scenario])
                st.caption(f"Session · {state.session_id[:8]}")
                st.caption(state.notice)
            st.caption(
                "ASR / LLM: chưa kết nối. TI-RADS: fixture chưa thẩm định. "
                "Không dùng cho quyết định lâm sàng."
            )
    return state


def header(state: DemoState | None) -> None:
    """Render persistent simulation labeling and revision-aware progress."""
    st.title("Bản nháp siêu âm tuyến giáp")
    st.markdown(f'<div class="mode-label">{LABEL}</div>', unsafe_allow_html=True)
    if not state:
        return
    a, b, c, d = st.columns([2, 1, 2, 2])
    a.metric("Mã ca", state.case_id)
    b.metric("Phiên bản", state.report_revision)
    c.metric(
        "Trạng thái phiên",
        "Đã xem bản nháp" if state.reviewed_revision == state.report_revision else "Đang soạn nháp",
    )
    d.metric(
        "Kiểm tra",
        "Hiện tại"
        if state.validation_revision == state.report_revision
        else "Cần kiểm tra lại"
        if state.fields
        else "Chưa có bản nháp",
    )
    steps = []
    for index, title in enumerate(STEPS, start=1):
        status = (
            "active"
            if index == state.current_step
            else "done"
            if index < state.current_step
            else ""
        )
        steps.append(f'<span class="step {status}">{index:02d} · {title}</span>')
    st.markdown('<div class="steps">' + "".join(steps) + "</div>", unsafe_allow_html=True)


def run_operation(state: DemoState, kind: str) -> None:
    """Show actual processing state for a deterministic operation without sleeping."""
    operation = state.begin(kind)
    if operation:
        with st.spinner("Đang chạy mô phỏng…"):
            state.complete(operation)
    st.rerun()


def audio_input(state: DemoState) -> None:
    """Accept an input indicator while making the lack of real ASR explicit."""
    with st.container(border=True):
        st.subheader("01 / Đầu vào audio")
        st.caption(
            "Chỉ dùng audio tổng hợp hoặc đã được phép. Audio không được gửi đến provider; "
            "transcript luôn lấy từ mẫu."
        )
        if state.input_source:
            st.success(f"Đã nhận đầu vào · {state.input_source}", icon=":material/check_circle:")
        else:
            st.info("Sẵn sàng nhận đầu vào", icon=":material/info:")
        with st.expander("Thu âm hoặc tải audio", expanded=not bool(state.input_source)):
            recording, upload = st.tabs(["Thu âm", "Tải audio"])
            with recording:
                if hasattr(st, "audio_input"):
                    clip = st.audio_input(
                        "Thu âm dữ liệu tổng hợp", key=f"{state.session_id}:recording"
                    )
                    st.caption(
                        "Bấm micro để bắt đầu/dừng; chỉ báo đang thu nằm trong điều khiển micro."
                    )
                    if clip and st.button("Ghi nhận bản thu"):
                        state.receive_input("Thu âm")
                        st.rerun()
                else:
                    st.info(
                        "Phiên bản Streamlit này chưa hỗ trợ micro. "
                        "Hãy tải audio hoặc dùng đầu vào demo."
                    )
            with upload:
                uploaded = st.file_uploader(
                    "Chọn audio tổng hợp",
                    type=["wav", "mp3", "m4a", "ogg"],
                    key=f"{state.session_id}:upload",
                )
                if uploaded and st.button("Ghi nhận audio tải lên"):
                    state.receive_input("Tải audio")
                    st.rerun()
        a, b = st.columns(2)
        if a.button("Dùng đầu vào demo", disabled=bool(state.pending), use_container_width=True):
            state.receive_input("Đầu vào demo — không tạo audio")
            st.rerun()
        if not state.transcript:
            label = "Thử lại ASR mô phỏng" if state.error else "Chạy ASR mô phỏng"
            if b.button(
                label,
                type="primary",
                disabled=not state.input_source or bool(state.pending),
                use_container_width=True,
            ):
                run_operation(state, "asr")


def edit_field(state: DemoState, path: str, multiline: bool = False) -> None:
    """Save edits on widget change; rehydrate hidden nodule widgets from report state."""
    state.fields.setdefault(path, Fact(None))
    key = f"{state.session_id}:field:{path}"
    st.session_state[key] = state.fields[path].value or ""

    def save() -> None:
        state.edit(path, st.session_state[key])

    label = FIELD_LABELS[path.split(".")[-1]]
    if multiline:
        st.text_area(label, key=key, on_change=save, placeholder="Chưa ghi nhận", height=85)
    else:
        st.text_input(label, key=key, on_change=save, placeholder="Chưa ghi nhận")
    if path in state.manual_fields:
        st.caption("✎ Bác sĩ sửa · Đã lưu")


def draft_editor(state: DemoState, show_heading: bool = True) -> None:
    """Render the existing structured sections with durable multi-nodule editing."""
    if show_heading:
        st.subheader("Bản nháp có cấu trúc")
    if not state.fields:
        with st.container(border=True):
            st.info("Chưa có bản nháp. Nhận đầu vào, chạy ASR mô phỏng rồi trích xuất dữ kiện.")
            st.markdown("**Nội dung sẽ được ghi nhận**")
            st.write("Thông tin thăm khám · Khảo sát tuyến giáp · Hai nhân · Hạch cổ · Kết luận")
        return
    with st.expander("Thông tin thăm khám & khảo sát tuyến giáp", expanded=False):
        for path in ("technique", "right_lobe", "left_lobe", "isthmus"):
            edit_field(state, path)
    with st.container(border=True):
        st.subheader("Nhân tuyến giáp")
        nodule = st.radio(
            "Chọn nhân",
            sorted({p.split(".")[0] for p in state.fields if "." in p}) or ["N1"],
            horizontal=True,
            key=f"{state.session_id}:selected_nodule",
        )
        feature_pairs = (
            ("location", "size_mm"),
            ("composition", "echogenicity"),
            ("shape", "margin"),
            ("echogenic_foci", "dictated_classification"),
        )
        for row, names in enumerate(feature_pairs):
            with st.container(key=f"feature_row_{row}"):
                columns = st.columns(2, gap="small")
                for column, name in zip(columns, names, strict=True):
                    with column:
                        edit_field(state, f"{nodule}.{name}")
        if state.assessments().get(nodule):
            st.caption(f"Đánh giá hệ thống mô phỏng: {state.assessments().get(nodule)}")
        else:
            st.warning(
                "Đánh giá hệ thống mô phỏng không còn áp dụng / chưa đủ dữ kiện. "
                "Không tự tính lại TI-RADS."
            )
    with st.expander("Hạch cổ & kết luận bản nháp", expanded=False):
        edit_field(state, "lymph_nodes", multiline=True)
        edit_field(state, "conclusion", multiline=True)


def transcript_panel(state: DemoState) -> None:
    """Allow transcript edits and explicitly block extraction of modified text."""
    st.subheader("Transcript & bằng chứng")
    if not state.transcript:
        st.info("Chưa có transcript. Chạy ASR mô phỏng từ khu vực đầu vào.")
        return
    key = f"{state.session_id}:transcript"
    st.session_state[key] = state.transcript

    def save() -> None:
        state.edit_transcript(st.session_state[key])

    st.text_area("Transcript mô phỏng — có thể sửa", height=200, key=key, on_change=save)
    matches = state.transcript == fixture_transcript(state.selected_scenario)
    if not matches:
        st.warning("Transcript đã thay đổi. Kết quả mẫu không được suy ra từ bản sửa.")
        if st.button("Khôi phục transcript mẫu"):
            state.edit_transcript(fixture_transcript(state.selected_scenario))
            st.rerun()
    if state.extraction_stale:
        st.warning("Trích xuất đã cũ · Bản nháp được giữ nguyên để bác sĩ đối chiếu.")
    if not state.fields or state.extraction_stale or state.error:
        label = (
            "Thử lại trích xuất mô phỏng" if state.error and state.fields else "Trích xuất mô phỏng"
        )
        if st.button(
            label,
            disabled=not matches or bool(state.pending),
            type="primary",
            use_container_width=True,
        ):
            run_operation(state, "extract")
    if state.fields:
        with st.expander("Dữ kiện & nguồn theo từng nhân"):
            for nodule_id in ("N1", "N2"):
                st.markdown(f"**{nodule_id}**")
                for path, fact in state.fields.items():
                    if not path.startswith(nodule_id + "."):
                        continue
                    source = (
                        "Bác sĩ sửa"
                        if fact.source == "physician"
                        else "Replay mô phỏng"
                        if fact.source == "replay"
                        else "Dữ liệu mô phỏng"
                    )
                    st.write(f"{state.path_label(path)}: {fact.value or 'Chưa ghi nhận'}")
                    st.caption(
                        source
                        + (
                            " · Bằng chứng: " + fact.evidence
                            if fact.evidence
                            else " · Không có bằng chứng trích dẫn"
                        )
                    )


def checks_panel(state: DemoState) -> None:
    """Show current missing fields and fixture-only assessment validity."""
    if not state.fields:
        return
    st.subheader("Kiểm tra & đối chiếu")
    if state.validation_revision != state.report_revision:
        st.warning(
            "Cần kiểm tra lại"
            + (
                f" · Kết quả cũ ở revision {state.validation_revision}"
                if state.validation_revision is not None
                else " · Chưa chạy kiểm tra"
            )
        )
    else:
        st.success(
            f"Đã kiểm tra revision {state.report_revision} · Mô phỏng",
            icon=":material/check_circle:",
        )
    if st.button("Kiểm tra bản nháp", type="primary", use_container_width=True):
        state.validate()
        st.rerun()
    st.markdown(f"**Thiếu dữ kiện · {len(state.missing())} mục chưa ghi nhận**")
    with st.expander("Xem các mục chưa ghi nhận"):
        for path in state.missing():
            st.write("• " + state.path_label(path))
    st.markdown("**Mâu thuẫn**")
    if state.extraction_stale:
        st.warning("Transcript và dữ kiện trích xuất không còn cùng phiên bản.")
    for proposal_id, proposal in list(state.proposals.items()):
        st.warning(
            f"{state.path_label(proposal.path)}: đang là {state.fields[proposal.path].value}; "
            f"replay đề xuất {proposal.value}."
        )
        st.caption("Bằng chứng mô phỏng: " + proposal.evidence)
        a, b = st.columns(2)
        if a.button("Chấp nhận", key="accept:" + proposal_id):
            state.resolve_proposal(proposal_id, True)
            st.rerun()
        if b.button("Bỏ qua", key="reject:" + proposal_id):
            state.resolve_proposal(proposal_id, False)
            st.rerun()
    with st.expander("Thông tin · Đối chiếu phân loại"):
        for nodule_id, assessment in state.assessments().items():
            dictated = state.fields[f"{nodule_id}.dictated_classification"].value or "Chưa ghi nhận"
            st.write(f"{nodule_id} · Phân loại bác sĩ đọc: {dictated}")
            st.caption(
                "Đánh giá hệ thống mô phỏng: "
                + (assessment or "Không còn áp dụng / chưa đủ dữ kiện")
            )
        st.caption(
            "Điểm/phân loại chỉ là kết quả mô phỏng dựng sẵn, "
            "không phải bộ luật TI-RADS đã được duyệt."
        )


def replay_panel(state: DemoState) -> None:
    """Step through partial/final replay events and exercise duplicate delivery."""
    st.info("Replay mô phỏng · Không phải streaming ASR thật", icon=":material/info:")
    st.caption("Tạo bản nháp trước, sửa kích thước N1 rồi bấm hai đoạn để thấy đề xuất xung đột.")
    a, b = st.columns(2)
    if a.button("Tiếp tục" if state.paused else "Tạm dừng", disabled=not state.fields):
        state.paused = not state.paused
        st.rerun()
    if b.button(
        "Đoạn tiếp theo",
        disabled=not state.fields or state.paused or state.replay_cursor >= len(REPLAY),
        type="primary",
    ):
        state.replay_next()
        st.rerun()
    st.caption(
        f"{'Đã tạm dừng' if state.paused else 'Sẵn sàng'} · "
        f"Sự kiện {state.replay_cursor}/{len(REPLAY)}"
    )
    st.markdown("**Transcript tạm**")
    st.write(state.partial_transcript or "Chưa có đoạn tạm")
    st.markdown("**Transcript đã chốt**")
    for segment_id, text in state.segments.items():
        st.write(f"{segment_id} · {text}")
    if not state.segments:
        st.caption("Chưa có đoạn chốt")
    if st.button("Nhận lại đoạn đã chốt", disabled=not state.segments):
        state.replay_duplicate()
        st.rerun()


def recovery_panel(state: DemoState) -> None:
    """Expose explicit failure and delayed-response controls for scenarios C/D."""
    with st.expander("Mô phỏng lỗi & kết quả đến muộn", expanded=False):
        st.caption("Các thao tác kiểm thử có chủ đích; không gọi provider thật.")
        if state.fields and st.button(
            "Mô phỏng lỗi trích xuất",
            disabled=bool(state.pending)
            or state.transcript != fixture_transcript(state.selected_scenario),
        ):
            state.fail_next = "extract"
            run_operation(state, "extract")
        if st.button(
            "Giữ kết quả để nhận muộn",
            disabled=not state.fields
            or bool(state.pending)
            or state.transcript != fixture_transcript(state.selected_scenario),
        ):
            operation = state.begin("extract")
            st.session_state["late_response"] = operation
            state.notice = (
                "Đã giữ kết quả. Hãy sửa một trường hoặc tạo ca mới, rồi nhận kết quả cũ."
            )
            st.rerun()
        late = st.session_state.get("late_response")
        if late:
            st.caption(
                f"Kết quả đang chờ · session {late.session_id[:8]} · revision {late.revision}"
            )
            if st.button("Nhận kết quả cũ"):
                state.complete(late)
                del st.session_state["late_response"]
                st.rerun()


def preview_panel(state: DemoState) -> None:
    """Use the same current-state strings for exact preview and downloads."""
    if not state.fields:
        return
    st.divider()
    st.subheader("Xem lại & xuất bản nháp")
    if st.button("Xem trước bản nháp", use_container_width=True):
        st.session_state["show_preview"] = True
        state.current_step = 7
        st.rerun()
    if not st.session_state.get("show_preview"):
        return
    for warning in state.warnings():
        st.warning(warning)
    if state.reviewed_revision != state.report_revision:
        if st.button("Xác nhận đã xem bản nháp", type="primary"):
            state.review()
            st.rerun()
    else:
        st.success(f"Đã xem bản nháp revision {state.report_revision}")
    text = state.export_text()
    json_text = state.export_json()
    plain, structured = st.tabs(["Bản nháp TXT", "Bản nháp JSON"])
    with plain:
        st.code(text, language=None, wrap_lines=True)
    with structured:
        st.code(json_text, language="json", wrap_lines=True)
    a, b = st.columns(2)
    prefix = f"{state.case_id}-r{state.report_revision}"
    a.download_button(
        "Tải bản nháp .txt",
        text,
        file_name=prefix + ".txt",
        mime="text/plain; charset=utf-8",
        use_container_width=True,
    )
    b.download_button(
        "Tải bản nháp .json",
        json_text,
        file_name=prefix + ".json",
        mime="application/json",
        use_container_width=True,
    )
