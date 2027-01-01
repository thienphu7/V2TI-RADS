// Finalize confirmation, blocking errors, and the template editor.
import { useState } from "react";
import { Icon, Modal, Spinner } from "../components/common.jsx";
import ReportLines from "../report/ReportLines.jsx";

export function FinalizeDialog({ report, onClose }) {
  const warnings = report.issues.filter((i) => i.severity === "warning");
  const pendingSug = Object.values(report.fields).filter((f) => f.status === "suggested").length;
  const pendingDef = report.report.defaults_in_use.length;
  return (
    <Modal title="Hoàn tất báo cáo" onClose={onClose}
      footer={<><button className="btn" value="cancel">Quay lại bổ sung</button>
        <button className="btn primary" value="ok">Hoàn tất và xem bản in</button></>}>
      {(pendingSug > 0 || pendingDef > 0) && (
        <div>Khi hoàn tất, {pendingSug > 0 && <b>{pendingSug} thông tin từ giọng nói</b>}
          {pendingSug > 0 && pendingDef > 0 && " và "}{pendingDef > 0 && <b>{pendingDef} mô tả mặc định</b>} đang hiển thị sẽ được xác nhận.</div>
      )}
      {warnings.length ? (
        <div><b>Còn {warnings.length} cảnh báo:</b>
          {warnings.map((w, i) => <div key={i} className="rem warning"><i />{w.message}</div>)}</div>
      ) : <div>Không còn cảnh báo.</div>}
    </Modal>
  );
}

/** "Hoàn tất" while the AI is still reading: wait (the dialog moves on by itself), or sign without it. */
export function WaitSlmDialog({ report, onClose }) {
  const model = report.slm?.model;
  return (
    <Modal title="AI đang đọc lại lời đọc" onClose={onClose}
      footer={<><button className="btn" value="cancel">Quay lại</button>
        <button className="btn" value="skip">Hoàn tất không chờ AI</button></>}>
      <div className="wait-slm"><Spinner size={18} />
        <div>
          <div>AI{model ? ` (${model})` : ""} đang đọc lại toàn bộ lời đọc để kiểm tra số nốt và các đặc điểm.
            Thường mất 10–20 giây trên máy có GPU, lâu hơn trên máy chỉ có CPU.</div>
          <div className="muted small">Khi xong, bước hoàn tất tự mở.</div>
        </div>
      </div>
    </Modal>
  );
}

/**
 * Warning before a nodule leaves the report. Shows the nodule as the doctor knows it (name,
 * TI-RADS, location, size) so the right one goes; "Hủy" comes first and holds the focus, so Enter
 * or Esc never deletes by accident. Undo is offered by the toast after the delete.
 */
export function DeleteNoduleDialog({ facts, onClose }) {
  const noun = facts.nonMass ? "vùng" : "nốt";
  const tr = facts.tr ? `tr${facts.tr.replace(/\D/g, "")}` : "none";
  return (
    <Modal className="alert-dlg" onClose={onClose}
      footer={<><button className="btn" value="cancel">Hủy</button>
        <button className="btn danger-solid" value="ok">Xóa {noun}</button></>}>
      <span className="alert-icon" aria-hidden="true"><Icon name="trash" size={20} /></span>
      <div className="alert-text">
        <h2>Xóa {facts.name}?</h2>
        <p>{noun === "nốt" ? "Nốt" : "Vùng"} sẽ bị bỏ khỏi báo cáo. Lời đọc vẫn giữ nguyên.</p>
      </div>
      <div className="alert-item">
        <div className="alert-item-head">
          <b>{facts.name.charAt(0).toUpperCase() + facts.name.slice(1)}</b>
          {facts.tr && <span className={`cl-tr ${tr}`}>{facts.tr}</span>}
        </div>
        <div className="alert-item-meta">{facts.meta || "Chưa có vị trí và kích thước"}</div>
      </div>
    </Modal>
  );
}

/** A section saved on top of text that changed meanwhile: neither version is dropped unasked. */
export function SectionConflictDialog({ title, mine, theirs, onClose }) {
  return (
    <Modal wide title={`${title} vừa thay đổi trong lúc sửa`} onClose={onClose}
      footer={<><button className="btn" value="cancel">Dùng nội dung mới</button>
        <button className="btn primary" value="ok">Ghi bản tôi vừa sửa</button></>}>
      <div>Lời đọc, AI hoặc một màn hình khác đã đổi phần này sau khi mở để sửa. Bản vừa sửa chưa được lưu.</div>
      <div className="conflict">
        <div><b>Nội dung mới</b><div className="conflict-text"><ReportLines lines={theirs} /></div></div>
        <div><b>Bản vừa sửa</b><div className="conflict-text"><ReportLines lines={mine} /></div></div>
      </div>
    </Modal>
  );
}

/** Before a hand-edited section follows the findings again: the edit is not kept anywhere. */
export function RestoreSectionDialog({ title, onClose }) {
  return (
    <Modal title={`Đưa ${title} về nội dung tự động?`} onClose={onClose}
      footer={<><button className="btn" value="cancel">Giữ bản sửa</button>
        <button className="btn danger-solid" value="ok">Bỏ bản sửa tay</button></>}>
      <div>Nội dung đã sửa tay của mục này sẽ mất và không lấy lại được. Mục sẽ hiển thị nội dung tạo từ
        lời đọc và các thông tin của ca, và tiếp tục cập nhật theo lời đọc.</div>
    </Modal>
  );
}

export function BlockedDialog({ errors, onClose }) {
  return (
    <Modal title="Chưa thể hoàn tất báo cáo" onClose={onClose}
      footer={<button className="btn primary" value="ok">Đã hiểu</button>}>
      <div>Cần xử lý các mâu thuẫn sau:</div>
      {errors.map((e, i) => <div key={i} className="rem error"><i />{e.message}</div>)}
    </Modal>
  );
}

const PHRASE_LABELS = {
  mobility: "Câu di động", parenchyma: "Nhu mô mặc định", vascularity: "Tưới máu mặc định",
  lymph: "Hạch cổ mặc định", conclusion_normal: "Kết luận bình thường",
  conclusion_lymph: "Kết luận hạch bình thường", postop_bed: "Giường tuyến giáp mặc định",
};

export function TemplateEditor({ template, defaultPhrases, onClose }) {
  const [name, setName] = useState(template.builtin ? `${template.name} – của tôi` : template.name);
  const [technique, setTechnique] = useState(template.technique);
  const [blocks, setBlocks] = useState(template.blocks.map((b) => ({ ...b })));
  const [phrases, setPhrases] = useState({ ...defaultPhrases, ...template.phrases });
  const update = (i, patch) => setBlocks(blocks.map((b, j) => (j === i ? { ...b, ...patch } : b)));
  const move = (i, d) => {
    const j = i + d;
    if (j < 0 || j >= blocks.length) return;
    const next = [...blocks];
    [next[i], next[j]] = [next[j], next[i]];
    setBlocks(next);
  };
  const body = () => ({ name: name.trim() || template.name, kind: template.kind, technique, blocks, phrases });
  return (
    <Modal wide title="Tùy chỉnh mẫu báo cáo" onClose={(v) => onClose(v, body())}
      footer={<>
        {!template.builtin && <><button className="btn danger" value="delete" formNoValidate>Xóa mẫu</button><span className="spacer" /></>}
        <button className="btn" value="cancel" formNoValidate>Hủy</button>
        {!template.builtin && <button className="btn" value="update">Lưu mẫu này</button>}
        <button className="btn primary" value="new">Lưu thành mẫu mới</button>
      </>}>
      <label className="field"><span>Tên mẫu</span><input value={name} onChange={(e) => setName(e.target.value)} required /></label>
      <label className="field"><span>Kỹ thuật</span><input value={technique} onChange={(e) => setTechnique(e.target.value)} /></label>
      <div className="field"><span>Các mục trong MÔ TẢ (bật/tắt, đổi tên, sắp xếp)</span>
        <div className="blocks">
          {blocks.map((b, i) => (
            <div className="block-row" key={i}>
              <input type="checkbox" checked={b.enabled} title="Hiển thị mục này" onChange={(e) => update(i, { enabled: e.target.checked })} />
              <input type="text" value={b.title} aria-label="Tiêu đề mục" onChange={(e) => update(i, { title: e.target.value })} />
              <button type="button" className="btn ghost" title="Lên" onClick={() => move(i, -1)}>↑</button>
              <button type="button" className="btn ghost" title="Xuống" onClick={() => move(i, 1)}>↓</button>
              {b.type === "custom" ? <button type="button" className="btn ghost danger" title="Xóa"
                onClick={() => setBlocks(blocks.filter((_, j) => j !== i))}>✕</button> : <span />}
              {b.type === "custom" && <textarea value={b.text || ""} placeholder="Nội dung, mỗi dòng một ý"
                onChange={(e) => update(i, { text: e.target.value })} />}
            </div>
          ))}
        </div>
        <button type="button" className="link small" onClick={() => setBlocks([...blocks, { type: "custom", title: "Ghi chú", enabled: true, text: "" }])}>
          + Thêm mục văn bản tự do</button>
      </div>
      <div className="field"><span>Câu mặc định (hiển thị là “mặc định chưa xác nhận” cho tới khi bác sĩ xác nhận)</span>
        {Object.entries(PHRASE_LABELS).map(([k, l]) => (
          <label className="field" key={k}><span>{l}</span>
            <input value={phrases[k] || ""} onChange={(e) => setPhrases({ ...phrases, [k]: e.target.value })} /></label>
        ))}
      </div>
    </Modal>
  );
}
