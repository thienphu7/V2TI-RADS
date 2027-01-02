// A physician's own report template, made from the one in use. What its blocks and sentences are called
// comes from the system (`template` in rads/<system>/system.js).
import { useRef, useState } from "react";
import FormattedText from "../components/FormattedText.jsx";
import { MarkButtons, Modal } from "../components/common.jsx";
import { plainLines, splitFormat } from "../report/lines.js";
import { radsOf } from "../rads/index.js";

/** The lines to edit: the formatted ones, else the plain text. */
const linesOf = (text, format) => (format?.length ? format : plainLines(text || ""));

export default function TemplateEditor({ template, defs, onClose }) {
  const { heading, hint, blockName, newBlock, phraseLabels, phrasesOf, toSave } = radsOf(template).template;
  const [name, setName] = useState(template.builtin ? `${template.name} – của tôi` : template.name);
  const [technique, setTechnique] = useState({ text: template.technique, format: template.technique_format ?? [] });
  const nextKey = useRef(0);
  const keyed = (b) => ({ ...b, key: nextKey.current++ }); // a block keeps its text editor when it moves
  const [blocks, setBlocks] = useState(() => template.blocks.map(keyed));
  const [phrases, setPhrases] = useState(() => phrasesOf?.(template, defs) ?? { ...defs.default_phrases, ...template.phrases });
  const patchBlock = (key, patch) => setBlocks((all) => all.map((b) => (b.key === key ? { ...b, ...patch } : b)));
  const update = (i, patch) => setBlocks(blocks.map((b, j) => (j === i ? { ...b, ...patch } : b)));
  const move = (i, d) => {
    const j = i + d;
    if (j < 0 || j >= blocks.length) return;
    const next = [...blocks];
    [next[i], next[j]] = [next[j], next[i]];
    setBlocks(next);
  };
  const body = () => toSave({
    name: name.trim() || template.name, kind: template.kind, form_id: template.form_id,
    technique: technique.text, technique_format: technique.format,
    blocks: blocks.map(({ key: _, ...b }) => b), phrases,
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
      <div className="field"><span>Kỹ thuật</span>
        <FormattedText label="Kỹ thuật" autoFocus={false} lines={linesOf(technique.text, technique.format)}
          onChange={(lines) => setTechnique(splitFormat(lines))} /></div>
      <div className="field"><span>Các mục trong MÔ TẢ (bật/tắt, đổi tên, sắp xếp)</span>
        {hint && <div className="muted small">{hint}</div>}
        <div className="blocks">
          {blocks.map((b, i) => {
            const named = blockName?.(b); // a block whose heading may be empty is shown with a name of its own
            return (
              <div className={`block-row${named ? " named" : ""}`} key={b.key}>
                <input type="checkbox" checked={b.enabled} title="Hiển thị mục này" aria-label={`Hiển thị mục ${named ?? b[heading]}`}
                  onChange={(e) => update(i, { enabled: e.target.checked })} />
                {named && <span>{named}</span>}
                {named && b.type === "custom" ? <><span /><span /></> : <>
                  <input type="text" value={b[heading] || ""} aria-label={named ? `Nhãn in trước mục ${named}` : "Tiêu đề mục"}
                    placeholder={named ? "Không in nhãn" : undefined} onChange={(e) => update(i, { [heading]: e.target.value })} />
                  <MarkButtons of={named ?? b[heading]} marks={b.heading_marks ?? []} disabled={!b[heading]?.trim()}
                    onChange={(marks) => update(i, { heading_marks: marks })} />
                </>}
                <button type="button" className="btn ghost" title="Lên" onClick={() => move(i, -1)}>↑</button>
                <button type="button" className="btn ghost" title="Xuống" onClick={() => move(i, 1)}>↓</button>
                {b.type === "custom" ? <button type="button" className="btn ghost danger" title="Xóa"
                  onClick={() => setBlocks(blocks.filter((_, j) => j !== i))}>✕</button> : <span />}
                {b.type === "custom" && (
                  <div className="block-text">
                    <FormattedText label={`Nội dung mục ${named ?? b[heading]}`} autoFocus={false} lines={linesOf(b.text, b.text_format)}
                      onChange={(lines) => { const { text, format } = splitFormat(lines); patchBlock(b.key, { text, text_format: format }); }} />
                  </div>
                )}
              </div>
            );
          })}
        </div>
        <button type="button" className="link small" onClick={() => setBlocks([...blocks, keyed({ type: "custom", enabled: true, text: "", ...newBlock })])}>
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
