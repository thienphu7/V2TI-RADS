"""Physician workspace templates, missing-data prompts and completed snapshots."""

import json
import sqlite3
from datetime import datetime, timedelta
from html import escape

import streamlit as st

from ui.demo.state import DemoState

TEMPLATES = {
    "Khảo sát tuyến giáp": ("right_lobe", "left_lobe", "isthmus", "lymph_nodes", "conclusion"),
    "Đánh giá nhân tuyến giáp": ("right_lobe", "left_lobe", "lymph_nodes", "conclusion"),
    "Theo dõi tuyến giáp": ("right_lobe", "left_lobe", "conclusion"),
}


def pending_checks(report: DemoState, template: str) -> list[str]:
    """Return only unfilled template fields; each recorded value dismisses its prompt."""
    paths = list(TEMPLATES[template])
    paths += sorted(path for path in report.fields if "." in path)
    return [path for path in paths if not report.fields.get(path) or not report.fields[path].value]


def template_selector(report: DemoState) -> None:
    """Choose the report structure at the head of the editable report column."""
    st.selectbox("Chọn mẫu báo cáo", list(TEMPLATES), key=f"{report.session_id}:template")


def template_panel(report: DemoState) -> None:
    """Show missing-data prompts for the selected report structure."""
    template = st.session_state.get(f"{report.session_id}:template", next(iter(TEMPLATES)))
    with st.container(border=True):
        st.subheader("Cần bổ sung")
        pending = pending_checks(report, template)
        if not pending:
            st.success("Đã đủ thông tin theo checklist của mẫu.")
        else:
            st.caption(f"Còn {len(pending)} mục")
            items = "".join(
                f'<li class="missing-item"><span aria-hidden="true">○</span>'
                f"<span>{escape(report.path_label(path))}</span></li>"
                for path in pending
            )
            st.html(
                """<style>
                .missing-grid {display:grid;
                  grid-template-columns:repeat(auto-fit,minmax(min(100%,160px),1fr));
                  gap:8px 12px;list-style:none;padding:0;margin:0;
                  max-height:240px;overflow-y:auto;scrollbar-gutter:stable;}
                .missing-item {display:flex;align-items:flex-start;gap:8px;
                  padding:8px 10px;border:1px solid #dce2eb;border-radius:0;
                  font-size:15px;line-height:1.5;color:#334155;overflow-wrap:anywhere;}
                .missing-item > span:first-child {color:#8a671d;flex-shrink:0;}
                </style>"""
                + f'<ul class="missing-grid" aria-label="Các thông tin cần bổ sung">{items}</ul>'
            )
        if report.proposals:
            st.warning(f"Có {len(report.proposals)} dữ kiện khác với sửa tay cần xem lại.")


def save_completed(report: DemoState, history: list[dict[str, str]], pid: str = "") -> None:
    """Freeze current-revision exports; later edits cannot change an archived snapshot."""
    key = f"{report.session_id}:{report.report_revision}"
    if any(item["key"] == key for item in history):
        return
    payload = json.loads(report.export_json())
    payload["patient_pid"] = pid.strip()
    history.append(
        {
            "key": key,
            "case_id": report.case_id,
            "revision": str(report.report_revision),
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "patient": "TRẦN THỊ MAI",
            "pid": pid.strip(),
            "physician": "BS. Nguyễn Văn A",
            "time": datetime.now().strftime("%H:%M · %d/%m/%Y"),
            "text": f"PID: {pid.strip() or 'Chưa có PID'}\n" + report.export_text(),
            "json": json.dumps(payload, ensure_ascii=False, indent=2),
        }
    )


def history_panel() -> bool:
    """Search and manage durable completed snapshots without changing the active session."""
    from ui.report_store import ReportStore

    history = st.session_state.setdefault("completed_reports", [])
    with (
        st.container(key="feature_navigation"),
        st.popover("Chuyển trang", icon=":material/menu:", help="Mở danh sách trang chức năng"),
    ):
        mode = st.radio(
            "Không gian làm việc",
            ["Đang thăm khám", "Báo cáo đã hoàn thành"],
            key="feature_page",
        )
    if mode != "Báo cáo đã hoàn thành":
        return False
    st.title("Quản lý báo cáo")
    try:
        store = ReportStore()
        for item in history:
            store.save(item)
        records = store.all()
    except (OSError, sqlite3.Error):
        st.error("Không thể đọc kho báo cáo cục bộ. Kiểm tra quyền truy cập thư mục .local.")
        return True
    live = [item for item in records if item["deleted"] == "0"]
    a, b, c = st.columns(3)
    a.metric("Đã hoàn thành", len(live))
    b.metric("Ca thăm khám", len({item["case_id"] for item in live}))
    c.metric("Thùng rác", len(records) - len(live))
    pid_options = sorted({item.get("pid", "") for item in records})
    pid_filter = st.selectbox(
        "Mã PID",
        ["Tất cả PID", *pid_options],
        format_func=lambda value: value or "Chưa có PID",
        key="archive_pid_filter",
    )
    search = st.text_input("Tìm báo cáo", placeholder="PID, mã ca, bệnh nhân hoặc nội dung")
    a, b, c = st.columns(3)
    folder = a.selectbox("Danh sách", ["Đã hoàn thành", "Thùng rác"])
    period = b.selectbox(
        "Thời gian", ["Tất cả", "Hôm nay", "7 ngày qua", "30 ngày qua", "Khoảng ngày"]
    )
    ordering = c.selectbox("Sắp xếp", ["Mới nhất", "Cũ nhất", "Mã ca"])
    selected_records = [
        item for item in records if item["deleted"] == ("1" if folder == "Thùng rác" else "0")
    ]
    if pid_filter != "Tất cả PID":
        selected_records = [r for r in selected_records if r.get("pid", "") == pid_filter]
    if search.strip():
        terms = search.casefold().split()
        selected_records = [
            item
            for item in selected_records
            if all(term in " ".join(item.values()).casefold() for term in terms)
        ]
    if period == "Khoảng ngày":
        dates = st.date_input(
            "Ngày hoàn thành", value=(datetime.now().date(), datetime.now().date())
        )
        if not isinstance(dates, tuple) or len(dates) != 2:
            st.info("Chọn đủ ngày bắt đầu và ngày kết thúc.")
            return True
        selected_records = [
            r
            for r in selected_records
            if dates[0].isoformat() <= r.get("created_at", "")[:10] <= dates[1].isoformat()
        ]
    elif period != "Tất cả":
        days = {"Hôm nay": 0, "7 ngày qua": 6, "30 ngày qua": 29}[period]
        cutoff = (datetime.now() - timedelta(days=days)).date().isoformat()
        selected_records = [
            item for item in selected_records if item.get("created_at", "")[:10] >= cutoff
        ]
    selected_records.sort(
        key=lambda item: (
            item["case_id"] if ordering == "Mã ca" else item.get("created_at", item["time"])
        ),
        reverse=ordering == "Mới nhất",
    )
    st.caption(f"{len(selected_records)} báo cáo phù hợp")
    if not selected_records:
        st.info("Không có báo cáo phù hợp với bộ lọc.")
        return True
    page_count = (len(selected_records) + 9) // 10
    page = st.selectbox("Trang", range(1, page_count + 1))
    visible = selected_records[(page - 1) * 10 : page * 10]
    st.dataframe(
        [
            {
                "PID": item.get("pid") or "Chưa có PID",
                "Ngày": item.get("created_at", "")[:10] or "Chưa rõ",
                "Mã ca": item["case_id"],
                "Bệnh nhân": item.get("patient", "Hồ sơ mô phỏng"),
                "Phiên bản": item["revision"],
                "Hoàn thành": item["time"],
                "Bác sĩ": item.get("physician", "BS. Nguyễn Văn A"),
            }
            for item in visible
        ],
        hide_index=True,
        use_container_width=True,
    )
    by_key = {item["key"]: item for item in visible}
    key = st.selectbox(
        "Mở báo cáo",
        list(by_key),
        format_func=lambda value: (
            f"{by_key[value]['case_id']} · v{by_key[value]['revision']} · {by_key[value]['time']}"
        ),
    )
    item = by_key[key]
    st.subheader(f"{item['case_id']} · Phiên bản {item['revision']}")
    st.write(f"PID: {item.get('pid') or 'Chưa có PID'} · Hoàn thành: {item['time']}")
    report_tab, json_tab = st.tabs(["Báo cáo", "Dữ liệu JSON"])
    with report_tab:
        st.text(item["text"])
    with json_tab:
        st.code(item["json"], language="json")
    a, b = st.columns(2)
    prefix = f"{item['case_id']}-v{item['revision']}"
    a.download_button("Tải TXT", item["text"], file_name=prefix + ".txt", mime="text/plain")
    b.download_button("Tải JSON", item["json"], file_name=prefix + ".json", mime="application/json")
    note = st.text_area("Ghi chú nội bộ", value=item["note"], key=f"archive-note:{key}")
    if st.button("Lưu ghi chú"):
        store.set_note(key, note)
        st.success("Đã lưu ghi chú.")
    if folder == "Thùng rác":
        if st.button("Khôi phục báo cáo", type="primary"):
            store.set_deleted(key, False)
            st.rerun()
    elif st.button("Chuyển vào thùng rác"):
        store.set_deleted(key, True)
        st.rerun()
    return True


def clinical_header(report: DemoState, status: str) -> None:
    """Show synthetic identity with live, session-bound revision and save metadata."""
    pid_label = st.session_state.get(f"{report.session_id}:patient_pid", "") or "Chưa có PID"
    start_key = f"{report.session_id}:started_at"
    if status != "idle" and start_key not in st.session_state:
        st.session_state[start_key] = datetime.now().strftime("%H:%M")
    start = st.session_state.get(start_key, "Chưa bắt đầu")
    saved = any(
        item["key"] == f"{report.session_id}:{report.report_revision}"
        for item in st.session_state.get("completed_reports", [])
    )
    alerts = len(report.proposals) + bool(report.error) + bool(report.extraction_stale)
    if report.validation_revision != report.report_revision and report.fields:
        alerts += 1
    label = (
        "Đã hoàn thành"
        if saved
        else {
            "idle": "Sẵn sàng",
            "recording": "Đang ghi nhận",
            "paused": "Tạm dừng",
            "error": "Cần xử lý lỗi",
        }.get(status, "Đang soạn nháp")
    )
    tone = "complete" if saved else "attention" if alerts else "active"
    save_label = "Đã lưu báo cáo" if saved else "Tự lưu trong phiên"
    st.html(
        f"""<style>
        .clinical-shell {{background:#fff;border:0;border-radius:0;
          overflow:hidden;margin:0 0 16px;box-shadow:0 3px 16px #172b4d07}}
        .clinical-brand {{display:flex;justify-content:space-between;align-items:center;
          gap:12px;padding:11px 16px;background:#172b4d;color:#fff;flex-wrap:wrap}}
        .clinical-brand strong {{font-size:18px;letter-spacing:.02em}}
        .clinical-room {{font-size:15px;letter-spacing:.1em;color:#d8e3f3;
          margin-left:14px;padding-left:14px;border-left:1px solid #78979f}}
        .clinical-doctor {{font-size:16px}}
        .clinical-patient {{display:flex;align-items:center;gap:20px;flex-wrap:wrap;
          padding:11px 16px;color:#334155;font-size:16px}}
        .clinical-name {{font-size:16px;font-weight:700;color:#172b4d}}
        .clinical-muted {{color:#526176;font-size:15px}}
        .clinical-meta {{display:flex;justify-content:space-between;align-items:center;
          gap:10px;flex-wrap:wrap;padding:8px 16px;background:#f8fafc;
          border-top:1px solid #e2e8f0;font-size:15px}}
        .clinical-status {{padding:4px 9px;border-radius:6px;font-weight:600}}
        .clinical-status.active {{background:#e3f3f0;color:#176457}}
        .clinical-status.attention {{background:#fff1d6;color:#805207}}
        .clinical-status.complete {{background:#e2f2e9;color:#22623f}}
        .clinical-alert {{margin-left:8px;color:#805207;font-size:15px}}
        @media(max-width:700px) {{.clinical-room {{
          display:inline-block;margin-left:10px;padding-left:10px}}
          .clinical-brand,.clinical-patient,.clinical-meta {{padding:10px 12px;gap:10px}}}}
        </style>
        <section class="clinical-shell" aria-label="Thông tin bệnh nhân và phiên thăm khám">
          <div class="clinical-brand"><div><strong>VOICE2TI-RADS</strong>
          <span class="clinical-room">PHÒNG SIÊU ÂM 03</span></div>
          <span class="clinical-doctor">BS. Nguyễn Văn A</span></div>
          <div class="clinical-patient"><div><span class="clinical-muted">BN: </span>
          <span class="clinical-name">TRẦN THỊ MAI</span> <span>(48T · Nữ)</span></div>
          <div><span class="clinical-muted">PID: </span>
          <b>{escape(pid_label)}</b></div>
          <div><span class="clinical-muted">Mã ca: </span><b>#{escape(report.case_id)}</b></div>
          <div><span class="clinical-muted">Chỉ định: </span>Siêu âm Doppler tuyến giáp</div>
          </div>
          <div class="clinical-meta"><span>Bắt đầu: <b>{escape(start)}</b>
          &nbsp; · &nbsp; Phiên: <b>v{report.report_revision}</b> · {save_label}</span>
          <span>Trạng thái: <span class="clinical-status {tone}">● {label}</span>
          <span class="clinical-alert">{f"{alerts} cảnh báo" if alerts else ""}</span></span>
          </div>
        </section>""",
    )


def responsive_layout() -> None:
    """Use available viewport width with scoped, content-responsive workspace columns."""
    st.markdown(
        """<style>
        [data-testid="stMainBlockContainer"] {
          max-width:none!important;padding:1rem 20px 1rem!important;
        }
        [data-testid="stHeader"] {height:0!important;background:transparent!important;}
        [data-testid="stToolbar"] {display:none!important;}
        [data-testid="stSidebar"][aria-expanded="false"] {
          min-width:0!important;width:0!important;
        }
        [data-testid="stSidebarCollapsedControl"] {
          position:fixed!important;top:auto!important;bottom:12px;left:12px;
          background:#fff;border:1px solid #cbd5e1;border-radius:8px;z-index:999;
        }
        .st-key-feature_navigation {
          position:fixed;right:16px;bottom:14px;width:max-content!important;
          z-index:1000;background:white;box-shadow:0 3px 16px #172b4d22;
        }
        .st-key-feature_navigation button {
          min-height:44px;border:1px solid #a9b6c8;color:#243b60;background:#fff;
        }
        [data-testid="stMainBlockContainer"] {padding-bottom:4.5rem!important;}
        [data-testid="stVerticalBlock"] {gap:.9rem;}
        [data-testid="stVerticalBlockBorderWrapper"] {border-radius:0!important;}
        [data-testid="stHeadingWithActionElements"] h3 {padding:.1rem 0 .35rem;}
        .st-key-physician_workspace {container-type:inline-size;}
        .st-key-physician_workspace > [data-testid="stLayoutWrapper"]
          > [data-testid="stHorizontalBlock"] {
          gap:clamp(12px,1.5vw,24px);align-items:flex-start;
        }
        .st-key-physician_workspace > [data-testid="stLayoutWrapper"]
          > [data-testid="stHorizontalBlock"]
          > [data-testid="stColumn"] {min-width:0;}
        .clinical-shell {margin-bottom:8px!important;box-shadow:none!important;}
        .st-key-physician_workspace [data-testid="stExpander"] {
          border:0!important;border-bottom:1px solid #dce2eb!important;
          border-radius:0!important;background:#f8fafc;
        }
        .st-key-physician_workspace [data-testid="stExpander"] summary {
          color:#243b60;font-weight:650;
        }
        .st-key-physician_workspace [data-testid="stVerticalBlockBorderWrapper"] {
          border:0!important;border-radius:0!important;
        }
        [class*="st-key-feature_row_"] {
          border:1px solid #dce2eb;border-radius:0;padding:12px 14px;
        }
        .st-key-feature_row_0,.st-key-feature_row_2 {background:#fff;}
        .st-key-feature_row_1,.st-key-feature_row_3 {background:#f8fafc;}
        [class*="st-key-feature_row_"] [data-testid="stColumn"] + [data-testid="stColumn"] {
          border-left:1px solid #dce2eb;padding-left:10px;
        }
        [class*="st-key-feature_row_"] [data-testid="stWidgetLabel"] {
          color:#334155;font-weight:650;
        }
        [class*="st-key-feature_row_"] [data-baseweb="input"] {
          background:#fff;border:1px solid #a9b6c8;border-radius:6px;
        }
        [class*="st-key-feature_row_"] [data-baseweb="input"]:focus-within {
          border-color:#1d4ed8;box-shadow:0 0 0 2px #1d4ed833;
        }
        .missing-item {background:#f8fafc;border-color:#dce2eb!important;color:#334155;}
        @media(max-width:640px) {
          [class*="st-key-feature_row_"] [data-testid="stColumn"] + [data-testid="stColumn"] {
            border-left:0;padding-left:0;border-top:1px solid #dce2eb;padding-top:8px;
          }
        }

        @container (max-width:850px) {
          .st-key-physician_workspace > [data-testid="stLayoutWrapper"]
          > [data-testid="stHorizontalBlock"] {
            flex-direction:column;
          }
          .st-key-physician_workspace > [data-testid="stLayoutWrapper"]
          > [data-testid="stHorizontalBlock"]
            > [data-testid="stColumn"] {width:100%!important;flex:1 1 auto!important;}
          .st-key-physician_workspace > [data-testid="stLayoutWrapper"]
            > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-child {order:-1;}
        }
        @media(max-width:700px) {
          [data-testid="stMainBlockContainer"] {padding:.75rem 10px 5rem!important;}
        }
        </style>""",
        unsafe_allow_html=True,
    )
