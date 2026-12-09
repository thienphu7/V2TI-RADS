// The AI (SLM) status next to "Hoàn tất", shown only when it failed: the draft then comes from
// the rules, which the physician must know before signing. While it reads, the dictation
// control says so; a finished reading needs no badge (owner, 2026-12-09).

/** Badge when the AI could not read the dictation, else null. */
export function slmBadge(slm) {
  if (slm?.state !== "error") return null;
  return {
    tone: "err", busy: false, label: "AI lỗi",
    title: `AI không đọc được lời đọc (${slm.error_code || "lỗi"}); báo cáo dùng kết quả của bộ quy tắc`,
  };
}
