// What an enrollment reading taught, and the learned list with "Bỏ" per item.

/** "nodule.lobe=left" -> "thùy trái", from the script's own phrases. */
export function phraseLabels(script) {
  const labels = {};
  for (const line of script?.lines || []) for (const p of line.phrases) labels[`${p.field_key}=${p.value}`] = p.text;
  return labels;
}

export function LearnedList({ variants, labels, onRemove }) {
  return (
    <ul className="enr-list">
      {variants.map((v) => (
        <li key={v.id}>
          <span>nghe ra “{v.heard}” → hiểu là <b>{labels[`${v.field_key}=${v.value}`] || v.value}</b></span>
          <button type="button" className="btn ghost sm" onClick={() => onRemove(v)}>Bỏ</button>
        </li>
      ))}
    </ul>
  );
}

export function EnrollmentResult({ result, labels, onRemove, onSaveAgain, onReadAgain, onDone }) {
  return (
    <>
      {!result.learnable
        ? <div className="rem warning"><i />Bản đọc chưa khớp đoạn mẫu (có thể đọc sót, đọc lặp hoặc đọc khác) nên chưa học gì. Hãy đọc lại.</div>
        : <div className="aud-hint">Nghe đúng {result.heard}/{result.total} cụm từ.</div>}
      {result.learnable && (result.learned.length
        ? <><div className="aud-hint">Đã học {result.learned.length} cách nghe riêng của bạn. Thấy dòng nào sai thì bấm “Bỏ”.</div><LearnedList variants={result.learned} labels={labels} onRemove={onRemove} /></>
        : !result.failed.length && <div className="aud-hint">Không có gì cần học thêm.</div>)}
      {result.failed.length > 0 && (
        <div className="rem warning"><i />Chưa lưu được {result.failed.length} cách nghe (mất kết nối với máy chủ hoặc hồ sơ giọng vừa thay đổi). Bản đọc vẫn còn, không cần đọc lại.
          <button type="button" className="btn sm" onClick={onSaveAgain}>Lưu lại</button>
        </div>
      )}
      <div className="aud-test">
        <button type="button" className="btn" onClick={onReadAgain}>Đọc lại</button>
        <button type="button" className="btn ghost" onClick={onDone}>Xong</button>
      </div>
    </>
  );
}
