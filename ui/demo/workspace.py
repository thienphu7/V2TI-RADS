"""Optional staged workspace retained for deterministic integration checks."""

import streamlit as st

from ui.demo.views import (
    STYLE,
    audio_input,
    checks_panel,
    draft_editor,
    header,
    preview_panel,
    recovery_panel,
    replay_panel,
    sidebar,
    transcript_panel,
)


def render() -> None:
    """Render the advanced, step-by-step demo workspace."""
    st.markdown(STYLE, unsafe_allow_html=True)
    state = sidebar()
    header(state)
    if state is None:
        with st.container(border=True):
            st.subheader("Một luồng làm việc, từ đầu vào đến bản nháp")
            st.write(
                "Tạo ca → nhận đầu vào → transcript → dữ kiện → bản nháp → "
                "kiểm tra → xem lại → xuất."
            )
            st.info("Chọn kịch bản ở thanh bên và bấm “Tạo ca demo” để bắt đầu.")
        st.stop()

    assert state is not None

    if st.session_state["guidance"]:
        st.info(
            "Lộ trình: Dùng đầu vào demo → Chạy ASR mô phỏng → Trích xuất mô phỏng → "
            "sửa từng nhân → Kiểm tra bản nháp → Xem trước và xuất.",
            icon=":material/info:",
        )
    if state.error:
        st.error(state.error, icon=":material/warning:")
    if "từ chối" in state.notice:
        st.warning(state.notice, icon=":material/shield:")
    if state.transcript:
        with st.expander(f"Đầu vào đã nhận · {state.input_source}"):
            audio_input(state)
    else:
        audio_input(state)
    report, assistant = st.columns([1.45, 1], gap="large")
    with report:
        draft_editor(state)
    with assistant:
        batch, replay = st.tabs(["Transcript & kiểm tra", "Replay nghe liên tục"])
        with batch:
            with st.container(border=True):
                transcript_panel(state)
            with st.container(border=True):
                checks_panel(state)
        with replay:
            replay_panel(state)
        recovery_panel(state)
    preview_panel(state)
