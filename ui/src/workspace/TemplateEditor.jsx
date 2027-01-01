// A physician's own report template, made from the one in use. What its blocks and sentences are called
// comes from the system (`template` in rads/<system>/system.js).
import { useState } from "react";
import { Modal } from "../components/common.jsx";
import { radsOf } from "../rads/index.js";

export default function TemplateEditor({ template, defs, onClose }) {
  const { heading, hint, blockName, newBlock, phraseLabels, toSave } = radsOf(template).template;
  const [name, setName] = useState(template.builtin ? `${template.name} – của tôi` : template.name);
  const [technique, setTechnique] = useState(template.technique);
  const [blocks, setBlocks] = useState(template.blocks.map((b) => ({ ...b })));
  const [phrases, setPhrases] = useState({ ...defs.default_phrases, ...template.phrases });
  const update = (i, patch) => setBlocks(blocks.map((b, j) => (j === i ? { ...b, ...patch } : b)));
  const move = (i, d) => {
    const j = i + d;
    if (j < 0 || j >= blocks.length) return;
    const next = [...blocks];
    [next[i], next[j]] = [next[j], next[i]];
    setBlocks(next);
  };
  const body = () => toSave({
    name: name.trim() || template.name, kind: template.kind, form_id: template.form_id, technique, blocks, phrases,
  }, defs);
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
        {hint && <div className="muted small">{hint}</div>}
        <div className="blocks">
          {blocks.map((b, i) => {
            const named = blockName?.(b); // a block whose heading may be empty is shown with a name of its own
            return (
              <div className={`block-row${named ? " named" : ""}`} key={i}>
                <input type="checkbox" checked={b.enabled} title="Hiển thị mục này" aria-label={`Hiển thị mục ${named ?? b[heading]}`}
                  onChange={(e) => update(i, { enabled: e.target.checked })} />
                {named && <span>{named}</span>}
                {named && b.type === "custom" ? <span /> : (
                  <input type="text" value={b[heading] || ""} aria-label={named ? `Nhãn in trước mục ${named}` : "Tiêu đề mục"}
                    placeholder={named ? "Không in nhãn" : undefined} onChange={(e) => update(i, { [heading]: e.target.value })} />
                )}
                <button type="button" className="btn ghost" title="Lên" onClick={() => move(i, -1)}>↑</button>
                <button type="button" className="btn ghost" title="Xuống" onClick={() => move(i, 1)}>↓</button>
                {b.type === "custom" ? <button type="button" className="btn ghost danger" title="Xóa"
                  onClick={() => setBlocks(blocks.filter((_, j) => j !== i))}>✕</button> : <span />}
                {b.type === "custom" && <textarea value={b.text || ""} placeholder="Nội dung, mỗi dòng một ý" required={Boolean(named)}
                  onChange={(e) => update(i, { text: e.target.value })} />}
              </div>
            );
          })}
        </div>
        <button type="button" className="link small" onClick={() => setBlocks([...blocks, { type: "custom", enabled: true, text: "", ...newBlock }])}>
          + Thêm mục văn bản tự do</button>
      </div>
      <div className="field"><span>Câu mặc định (hiển thị là “mặc định chưa xác nhận” cho tới khi bác sĩ xác nhận)</span>
        {Object.entries(phraseLabels(defs)).map(([k, l]) => (
          <label className="field" key={k}><span>{l}</span>
            <input value={phrases[k] || ""} placeholder={defs.default_phrases[k]} onChange={(e) => setPhrases({ ...phrases, [k]: e.target.value })} /></label>
        ))}
      </div>
    </Modal>
  );
}
