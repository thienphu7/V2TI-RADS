import ReportViewport from "./ReportViewport";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  Search,
  Download,
  Trash2,
  RotateCcw,
  FolderCheck,
  FileText,
  Printer,
  AlertTriangle,
  X,
} from "lucide-react";
import { request, triggerPdfDownload } from "./api";
import Field from "./Field";
import ReportA4, { parseArchivedReport } from "./ReportA4";
import type { Archived } from "./types";
import { useEdits } from "./edits";
import { getNoduleIds } from "./constants";

function getReportMeta(jsonStr?: string) {
  let highestTR = "Chưa rõ";
  let noduleCount = 0;
  if (!jsonStr) return { highestTR, noduleCount };
  try {
    const data = JSON.parse(jsonStr);
    const fields = data.fields || {};
    const noduleIds = new Set(getNoduleIds(fields));
    noduleCount = noduleIds.size;
    const assessments = data.simulated_assessments || data.assessments || {};
    for (const level of ["TR5", "TR4", "TR3", "TR2", "TR1"]) {
      if (
        Object.values(assessments).some((v) => String(v).includes(level)) ||
        Object.keys(fields).some(
          (k) =>
            k.endsWith("dictated_classification") &&
            String(fields[k]?.value).includes(level),
        )
      ) {
        highestTR = level;
        break;
      }
    }
  } catch {
    // fallback
  }
  return { highestTR, noduleCount };
}

export default function Archive() {
  const edits = useEdits();
  const transition = async (change: () => void) => {
    if (await edits.flush()) change();
  };
  const [records, setRecords] = useState<Archived[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [pid, setPid] = useState("all");
  const [folder, setFolder] = useState("0");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [sort, setSort] = useState("newest");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState("");
  const detailRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (selected && detailRef.current) {
      detailRef.current.scrollIntoView?.({
        behavior: "smooth",
        block: "start",
      });
    }
  }, [selected]);
  async function load() {
    setLoading(true);
    try {
      setRecords(await request<Archived[]>("/reports"));
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể tải báo cáo.");
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => {
    void load();
  }, []);
  useEffect(() => {
    setPage(1);
    setSelected("");
  }, [search, pid, folder, from, to, sort]);
  const filtered = useMemo(
    () =>
      records
        .filter((r) => {
          const date = (r.created_at || "").slice(0, 10);
          return (
            r.deleted === folder &&
            (pid === "all" || (r.pid || "") === pid) &&
            (!from || date >= from) &&
            (!to || date <= to) &&
            `${r.case_id} ${r.pid} ${r.patient} ${r.physician} ${r.text}`
              .toLocaleLowerCase("vi")
              .includes(search.toLocaleLowerCase("vi"))
          );
        })
        .sort((a, b) =>
          sort === "case"
            ? a.case_id.localeCompare(b.case_id)
            : sort === "oldest"
              ? a.created_at.localeCompare(b.created_at)
              : b.created_at.localeCompare(a.created_at),
        ),
    [records, search, pid, folder, from, to, sort],
  );
  const pages = Math.max(1, Math.ceil(filtered.length / 10));
  const currentPage = Math.min(page, pages);
  const visible = filtered.slice((currentPage - 1) * 10, currentPage * 10);
  const item = filtered.find((r) => r.key === selected);
  async function update(
    key: string,
    body: { note?: string; deleted?: boolean },
  ) {
    try {
      await request(`/reports/${encodeURIComponent(key)}`, "PATCH", body);
      await load();
      return true;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể lưu thay đổi.");
      return false;
    }
  }
  function quickDate(days: number) {
    const end = new Date(),
      start = new Date();
    start.setDate(start.getDate() - days + 1);
    const local = (d: Date) =>
      `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    void transition(() => {
      setFrom(days ? local(start) : "");
      setTo(days ? local(end) : "");
    });
  }
  const downloadReportPdf = (r: Archived) => {
    void transition(() => {
      if (selected === r.key) {
        triggerPdfDownload(r.case_id, r.revision);
      } else {
        setSelected(r.key);
        setTimeout(() => {
          triggerPdfDownload(r.case_id, r.revision);
        }, 150);
      }
    });
  };

  return (
    <div className="archive">
      <div className="page-heading">
        <div>
          <span className="eyebrow">KHO BÁO CÁO</span>
          <h1>Lưu trữ</h1>
        </div>
        <button
          onClick={() =>
            void transition(() => {
              void load();
            })
          }
        >
          <RotateCcw size={18} /> Làm mới
        </button>
      </div>
      <div className="metrics">
        {[
          [
            FolderCheck,
            "Tổng số ca lưu trữ",
            records.filter((r) => r.deleted === "0").length,
          ],
          [
            AlertTriangle,
            "Nghi ngờ cao (TR4 - TR5)",
            records.filter((r) => {
              if (r.deleted !== "0") return false;
              const { highestTR } = getReportMeta(r.json);
              return highestTR === "TR4" || highestTR === "TR5";
            }).length,
          ],
          [
            Trash2,
            "Thùng rác",
            records.filter((r) => r.deleted === "1").length,
          ],
        ].map(([Icon, title, value]) => {
          const Symbol = Icon as typeof FolderCheck;
          return (
            <div className="panel metric" key={String(title)}>
              <Symbol size={25} />
              <div>
                <span>{String(title)}</span>
                <strong>{String(value)}</strong>
              </div>
            </div>
          );
        })}
      </div>
      {error && (
        <div className="alert error" role="alert">
          {error}
        </div>
      )}
      <section className="panel">
        <div className="archive-filters">
          <label className="search-field">
            Tìm báo cáo
            <div>
              <Search size={18} />
              <input
                value={search}
                onChange={(e) => {
                  const value = e.target.value;
                  void transition(() => setSearch(value));
                }}
                placeholder="PID, mã ca, nội dung…"
              />
            </div>
          </label>
          <label>
            PID
            <select
              value={pid}
              onChange={(e) => {
                const value = e.target.value;
                void transition(() => setPid(value));
              }}
            >
              <option value="all">Tất cả bệnh nhân</option>
              <option value="">Chưa có PID</option>
              {[...new Set(records.map((r) => r.pid).filter(Boolean))].map(
                (p) => (
                  <option key={p}>{p}</option>
                ),
              )}
            </select>
          </label>
          <label>
            Thư mục
            <select
              value={folder}
              onChange={(e) => {
                const value = e.target.value;
                void transition(() => setFolder(value));
              }}
            >
              <option value="0">Đã hoàn thành</option>
              <option value="1">Thùng rác</option>
            </select>
          </label>
        </div>
        <div className="archive-filters dates">
          <label>
            Từ ngày (dd/mm/yyyy)
            <input
              type="date"
              value={from}
              onChange={(e) => {
                const value = e.target.value;
                void transition(() => setFrom(value));
              }}
            />
          </label>
          <label>
            Đến ngày (dd/mm/yyyy)
            <input
              type="date"
              value={to}
              min={from}
              onChange={(e) => {
                const value = e.target.value;
                void transition(() => setTo(value));
              }}
            />
          </label>
          <label>
            Sắp xếp
            <select
              value={sort}
              onChange={(e) => {
                const value = e.target.value;
                void transition(() => setSort(value));
              }}
            >
              <option value="newest">Mới nhất</option>
              <option value="oldest">Cũ nhất</option>
              <option value="case">Mã ca</option>
            </select>
          </label>
        </div>
        <div className="action-row date-shortcuts">
          <span className="shortcut-label">Lọc nhanh:</span>
          <button
            className={!from && !to ? "active" : ""}
            onClick={() => quickDate(0)}
          >
            Tất cả
          </button>
          <button onClick={() => quickDate(1)}>Hôm nay</button>
          <button onClick={() => quickDate(7)}>7 ngày qua</button>
          <button onClick={() => quickDate(30)}>30 ngày qua</button>
        </div>
        {from && to && from > to && (
          <div className="alert warning">
            Ngày kết thúc phải từ ngày bắt đầu trở đi.
          </div>
        )}
        <div className="table-scroll">
          <table className="archive-table">
            <thead>
              <tr>
                <th>PID / Bệnh nhân</th>
                <th>Mã ca</th>
                <th>Phân loại TI-RADS</th>
                <th>Số nhân</th>
                <th>Hoàn thành</th>
                <th>Phiên bản</th>
                <th>Thao tác</th>
              </tr>
            </thead>
            <tbody>
              {visible.map((r) => {
                const { highestTR, noduleCount } = getReportMeta(r.json);
                return (
                  <tr
                    key={r.key}
                    className={selected === r.key ? "active-row" : ""}
                  >
                    <td>
                      <strong>{r.pid || "Chưa có PID"}</strong>
                      <small>{r.patient}</small>
                    </td>
                    <td>
                      <span className="case-id-badge">{r.case_id}</span>
                    </td>
                    <td>
                      <span
                        className={`tirads-badge ${highestTR !== "Chưa rõ" ? highestTR.toLowerCase() : "unknown"}`}
                      >
                        {highestTR}
                      </span>
                    </td>
                    <td>
                      {noduleCount > 0 ? (
                        <span className="nodule-count-tag">
                          {noduleCount} nhân
                        </span>
                      ) : (
                        <span className="muted">0 nhân</span>
                      )}
                    </td>
                    <td>
                      <span className="date-text">{r.time}</span>
                    </td>
                    <td>v{r.revision}</td>
                    <td>
                      <div className="table-action-cell">
                        <button
                          className="table-view-btn"
                          onClick={() =>
                            void transition(() => {
                              setSelected(r.key);
                            })
                          }
                        >
                          Xem báo cáo
                        </button>
                        <button
                          className="table-pdf-btn"
                          onClick={() => downloadReportPdf(r)}
                          title="Tải PDF nhanh"
                        >
                          <Download size={14} />
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {!visible.length && (
          <div className="empty-archive">
            {loading ? "Đang tải báo cáo…" : "Không có báo cáo phù hợp."}
          </div>
        )}
        <div className="pagination">
          <span>
            {filtered.length} báo cáo · Trang {currentPage}/{pages}
          </span>
          <div>
            <button
              disabled={currentPage <= 1}
              onClick={() => setPage((p) => p - 1)}
            >
              Trước
            </button>
            <button
              disabled={currentPage >= pages}
              onClick={() => setPage((p) => p + 1)}
            >
              Sau
            </button>
          </div>
        </div>
      </section>
      {item && (
        <section
          className="panel archive-detail"
          ref={detailRef}
          key={item.key}
        >
          <div className="section-heading archive-detail-header">
            <div className="archive-detail-title">
              <FileText size={21} />
              <h2>
                {item.case_id} · v{item.revision}
              </h2>
            </div>
            <button
              type="button"
              className="archive-close-btn"
              onClick={() => setSelected("")}
              title="Đóng bản xem trước"
            >
              <X size={18} /> Đóng
            </button>
          </div>
          <p>
            PID: <strong>{item.pid || "Chưa có PID"}</strong> · {item.time}
          </p>
          <div className="action-row">
            <button
              className="print-btn"
              onClick={() => triggerPdfDownload(item.case_id, item.revision)}
              title="In phiếu kết quả A4 hoặc lưu thành PDF"
            >
              <Printer size={16} /> In phiếu A4
            </button>
            <button
              onClick={() => triggerPdfDownload(item.case_id, item.revision)}
              title="Tải về phiếu siêu âm định dạng PDF chuẩn A4"
            >
              <Download size={16} /> Tải PDF
            </button>
          </div>
          <ReportViewport>
            <ReportA4 data={parseArchivedReport(item)} />
          </ReportViewport>
          <Field
            label="Ghi chú nội bộ"
            value={item.note}
            multiline
            save={(note) => update(item.key, { note })}
          />
          <button
            className={folder === "1" ? "primary" : "danger-button"}
            onClick={() =>
              void transition(() => {
                void update(item.key, { deleted: folder !== "1" });
              })
            }
          >
            {folder === "1" ? <RotateCcw size={17} /> : <Trash2 size={17} />}{" "}
            {folder === "1" ? "Khôi phục báo cáo" : "Chuyển vào thùng rác"}
          </button>
        </section>
      )}
    </div>
  );
}
