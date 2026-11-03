import { useEffect, useMemo, useState } from "react";
import {
  Search,
  Download,
  Trash2,
  RotateCcw,
  FolderCheck,
  FileText,
  Printer,
} from "lucide-react";
import { download, request } from "./api";
import Field from "./Field";
import ReportA4, { parseArchivedReport } from "./ReportA4";
import type { Archived } from "./types";
import { useEdits } from "./edits";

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
  return (
    <div className="archive">
      <div className="page-heading">
        <div>
          <span className="eyebrow">KHO BÁO CÁO</span>
          <h1>Báo cáo đã hoàn thành</h1>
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
            "Đã hoàn thành",
            records.filter((r) => r.deleted === "0").length,
          ],
          [
            FileText,
            "Ca thăm khám",
            new Set(
              records.filter((r) => r.deleted === "0").map((r) => r.case_id),
            ).size,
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
            Từ ngày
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
            Đến ngày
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
          <button onClick={() => quickDate(1)}>Hôm nay</button>
          <button onClick={() => quickDate(7)}>7 ngày</button>
          <button onClick={() => quickDate(30)}>30 ngày</button>
          <button onClick={() => quickDate(0)}>Tất cả ngày</button>
        </div>
        {from && to && from > to && (
          <div className="alert warning">
            Ngày kết thúc phải từ ngày bắt đầu trở đi.
          </div>
        )}
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>PID / Bệnh nhân</th>
                <th>Mã ca</th>
                <th>Hoàn thành</th>
                <th>Phiên bản</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {visible.map((r) => (
                <tr
                  key={r.key}
                  className={selected === r.key ? "active-row" : ""}
                >
                  <td>
                    <strong>{r.pid || "Chưa có PID"}</strong>
                    <small>{r.patient}</small>
                  </td>
                  <td>{r.case_id}</td>
                  <td>{r.time}</td>
                  <td>v{r.revision}</td>
                  <td>
                    <button
                      onClick={() =>
                        void transition(() => {
                          setSelected(r.key);
                        })
                      }
                    >
                      Xem báo cáo
                    </button>
                  </td>
                </tr>
              ))}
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
        <section className="panel archive-detail" key={item.key}>
          <div className="section-heading">
            <FileText size={21} />
            <h2>
              {item.case_id} · v{item.revision}
            </h2>
          </div>
          <p>
            PID: <strong>{item.pid || "Chưa có PID"}</strong> · {item.time}
          </p>
          <div className="action-row">
            <button
              className="print-btn"
              onClick={() => window.print()}
              title="In phiếu kết quả A4 hoặc lưu thành PDF"
            >
              <Printer size={16} /> In phiếu A4 (Print / PDF)
            </button>
            <button
              onClick={() =>
                download(item.text, `${item.case_id}-v${item.revision}.txt`)
              }
              title="Tải về file văn bản TXT"
            >
              <Download size={16} /> Tải TXT
            </button>
            <button
              onClick={() =>
                download(
                  item.json,
                  `${item.case_id}-v${item.revision}.json`,
                  true,
                )
              }
              title="Tải về dữ liệu cấu trúc JSON"
            >
              <Download size={16} /> Tải JSON
            </button>
          </div>
          <div className="a4-container">
            <ReportA4 data={parseArchivedReport(item)} />
          </div>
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
