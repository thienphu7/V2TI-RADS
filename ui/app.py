"""Streamlit entrypoint for the physician's one-click listening prototype."""

import importlib
import sys
from pathlib import Path

import streamlit as st

from ui.demo.fixtures import SCENARIOS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ui.benchmark as benchmark_ui
import ui.prototype as prototype_ui

# Streamlit reruns this script but can retain imported modules with old call signatures.
# Refresh the local presentation dependency chain before binding any render functions.
for module_name in (
    "ui.benchmark",
    "ui.listening",
    "ui.demo.views",
    "ui.workspace_tools",
    "ui.prototype",
):
    importlib.reload(importlib.import_module(module_name))

st.set_page_config(
    page_title="Voice2TI-RADS · Siêu âm tuyến giáp",
    layout="wide",
    initial_sidebar_state="collapsed",
)
with st.sidebar.expander("Công cụ trình diễn"):
    benchmark = st.toggle("Dùng mẫu lời đọc benchmark", value=False)
    if benchmark:
        cases = benchmark_ui.load_cases()
        case_id = st.selectbox(
            "Mẫu bác sĩ đọc",
            list(cases),
            format_func=lambda key: f"{key} · {cases[key].category}",
        )
    staged = st.toggle("Kiểm thử từng bước", value=False, key="staged_mode")
    if staged:
        scenario = st.selectbox(
            "Kịch bản",
            ["A", "B", "C", "D", "E"],
            format_func=SCENARIOS.get,
            key="listening_scenario",
        )
        st.caption("A: luồng bình thường · B: thiếu dữ kiện · C: lỗi/thử lại")
        st.caption("D: từ chối kết quả cũ · E: xem từng đoạn")
    else:
        scenario = "A"
if benchmark:
    benchmark_ui.render_case(cases[case_id], scenario=scenario, staged=staged)
else:
    prototype_ui.render(scenario=scenario, staged=staged)
