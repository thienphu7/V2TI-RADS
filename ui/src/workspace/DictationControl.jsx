// One control for dictation: microphone state, live level, elapsed time and the two modes.
// Model names stay out of sight; the physician only chooses "Nhanh" or "Tối ưu".
import { Icon, Spinner } from "../components/common.jsx";
import { fmtDuration } from "../util.js";

const MODES = {
  fast: { label: "Nhanh", hint: "Hiện chữ gần như tức thì", icon: "bolt", loadSeconds: 3 },
  // ADR 0011: the pass is sent whole to the ASR API after "Kết thúc đọc", so no words show while reading
  accurate: { label: "Tối ưu", hint: "Chính xác nhất, có chữ sau khi dừng", icon: "target", loadSeconds: 1 },
};

function modeNote(engine) {
  if (!engine) return "";
  if (engine.state === "loading") return "Đang chuẩn bị…";
  if (engine.state === "unavailable") return "Chưa cài đặt trên máy";
  if (engine.state === "error") return "Không khởi động được";
  return MODES[engine.mode].hint;
}

export default function DictationControl({
  dictState, level, engines, readonly, elapsed, error, switching, loadingFor, onToggle, onMode, caption, live, commands, wake,
  onEnd, slm, phase, offline,
}) {
  const active = engines?.engines.find((e) => e.mode === engines.active);
  const ready = active?.state === "ready";
  const loading = active?.state === "loading";
  const label = MODES[engines?.active]?.label || "";

  let status;
  let sub;
  if (readonly) {
    status = "Báo cáo đã hoàn tất";
    sub = "Mở lại báo cáo để đọc tiếp";
  } else if (error) {
    status = "Không dùng được micro";
    sub = error;
  } else if (offline) {
    const reading = dictState === "listening";
    status = reading ? `Mất kết nối, vẫn đang ghi · ${fmtDuration(elapsed)}` : "Mất kết nối, đang thử lại…";
    sub = reading ? "Cứ đọc tiếp: lời đọc được giữ lại và tự gửi khi có mạng" : "Lời đọc được giữ lại và tự gửi khi có mạng. Đừng đóng trang này.";
  } else if (phase === "transcribing") {
    status = "Đang chuyển giọng nói…";
    sub = "Lời đọc đã gửi đi, chữ và các mục sẽ hiện sau vài giây";
  } else if (phase === "fallback") {
    status = "Đang chuyển giọng nói trên máy…";
    sub = "Dịch vụ đám mây không phản hồi, máy chủ tự nhận diện thay";
  } else if (dictState === "listening") {
    status = `Đang nghe · ${fmtDuration(elapsed)}`;
    sub = engines?.active === "accurate" ? "Chữ hiện sau khi bấm Kết thúc đọc" : "F9 hoặc bấm micro để tạm dừng";
  } else if (dictState === "muted") {
    status = "Đã dừng ghi theo lệnh";
    sub = `Nói “${wake}, tiếp tục ghi” hoặc bấm micro`;
  } else if (dictState === "paused") {
    status = `Tạm dừng · ${fmtDuration(elapsed)}`;
    sub = "Bấm micro để đọc tiếp, hoặc Kết thúc đọc để AI đọc lại";
  } else if (dictState === "starting") {
    status = "Đang mở micro…";
    sub = "Trình duyệt có thể hỏi quyền dùng micro";
  } else if (loading) {
    const total = MODES[engines.active].loadSeconds;
    status = `Đang chuẩn bị chế độ ${label}…`;
    sub = switching ? "Micro sẽ tự bật lại khi xong" : `Khoảng ${Math.max(1, total - loadingFor)} giây`;
  } else if (slm === "queued" || slm === "running") {
    status = "AI đang đọc lại toàn bộ lời đọc…";
    sub = "Kết quả sẽ tự cập nhật vào các mục";
  } else if (!ready) {
    status = "Chưa nhận được giọng nói";
    sub = active?.state === "unavailable" ? `Chế độ ${label} chưa được cài đặt trên máy này`
      : `Chế độ ${label} không khởi động được, hãy thử chế độ còn lại`;
  } else {
    status = "Sẵn sàng";
    sub = "Bấm micro hoặc F9 để bắt đầu đọc";
  }

  const micClass = dictState === "listening" ? "listening" : dictState === "paused" || dictState === "muted" ? "paused"
    : loading || dictState === "starting" ? "busy" : "";
  const micDisabled = readonly || (dictState === "off" && (!ready || offline || Boolean(phase)));
  const ring = dictState === "listening" ? 1 + Math.min(1, level * 6) * 0.45 : 1;

  return (
    <div className={`dictate ${error ? "has-error" : ""}`}>
      <button className={`mic-btn ${micClass}`} onClick={onToggle} disabled={micDisabled}
        aria-label={dictState === "listening" ? "Tạm dừng" : "Bắt đầu đọc"}
        title={micDisabled && !readonly ? active?.message || "Chưa sẵn sàng" : "F9"}>
        <span className="mic-ring" style={{ transform: `scale(${ring})` }} />
        {loading || dictState === "starting" ? <Spinner size={18} />
          : <Icon name={dictState === "listening" ? "pause" : "mic"} size={20} strokeWidth={2.2} />}
      </button>
      {/* the one clear "I am done" signal: closes the session, so the AI reads the whole dictation once */}
      {!readonly && dictState !== "off" && dictState !== "starting" && (
        <button type="button" className="btn end-btn" onClick={onEnd} title="Kết thúc phiên đọc; AI đọc lại toàn bộ lời đọc">
          <Icon name="stop" size={16} />Kết thúc đọc
        </button>
      )}
      <div className="dictate-text" aria-live="polite">
        <div className="dictate-status">{status}
          {/* voice commands act in this session: the wake word will be taken as one */}
          {commands === "on" && (dictState === "listening" || dictState === "muted")
            && <span className="wake-badge" title={`Lệnh giọng nói đang bật: nói “${wake}” rồi đọc lệnh`}>{wake}</span>}
        </div>
        {/* what the recogniser just heard, readable from the probe side of the room */}
        {caption && !error && !readonly && !offline
          ? <div className={`dictate-caption ${live ? "live" : ""}`} title={sub}>{caption}</div>
          : <div className="dictate-sub" title={error || active?.message || ""}>{sub}</div>}
      </div>
      <div className="mode-switch" role="radiogroup" aria-label="Chế độ nhận diện">
        {(engines?.engines || []).map((e) => {
          const m = MODES[e.mode];
          const on = e.mode === engines.active;
          return (
            <button key={e.mode} type="button" role="radio" aria-checked={on} disabled={readonly}
              className={`mode ${on ? "on" : ""} st-${e.state}`} onClick={() => onMode(e.mode)}
              title={e.message || m.hint}>
              <span className="mode-top"><Icon name={m.icon} size={14} />{m.label}
                {e.state === "loading" && <Spinner size={11} />}</span>
              <span className="mode-note">{modeNote(e)}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
