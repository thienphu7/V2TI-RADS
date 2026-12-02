// What the AI (SLM) is doing with this case, shown next to "Hoàn tất" so the physician knows
// whether its reading is in before signing. Pure: the report's slm status and the dictation state.

const seconds = (s) => `${Number(s).toFixed(1).replace(".", ",")} giây`;

/** Badge for the SLM status, or null when the AI is off or has nothing to read. */
export function slmBadge(slm, dictState) {
  const state = slm?.state;
  if (!state || state === "off" || state === "idle") return null;
  if ((state === "queued" || state === "running") && dictState && dictState !== "off") {
    return {
      tone: "wait", busy: false, label: "AI chờ kết thúc đọc",
      title: "AI đọc lại toàn bộ lời đọc khi anh/chị bấm Kết thúc đọc hoặc Hoàn tất",
    };
  }
  if (state === "queued" || state === "running") {
    return {
      tone: "busy", busy: true, label: "AI đang đọc…",
      title: "AI đang đọc lại toàn bộ lời đọc; kết quả sẽ tự cập nhật vào các mục",
    };
  }
  if (state === "ready") {
    const took = slm.duration_s != null ? ` sau ${seconds(slm.duration_s)}` : "";
    return {
      tone: "ok", busy: false, label: "AI đã đọc xong",
      title: `AI đã đọc xong toàn bộ lời đọc${took}; các mục đã được cập nhật`,
    };
  }
  return {
    tone: "err", busy: false, label: "AI lỗi",
    title: `AI không đọc được lời đọc (${slm.error_code || "lỗi"}); báo cáo dùng kết quả của bộ quy tắc`,
  };
}
