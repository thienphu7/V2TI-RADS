// Lung-RADS as the shared UI uses it: names, the server forms, and how a category is shown.
// Two versions stand side by side (ADR 0015): a report keeps its own, a new case gets the one the server offers.

import { capitalize } from "../../util.js";

const BLOCKS = {
  comparison: "So sánh phim trước", lungs_airways: "Hai phổi, đường dẫn khí", pleura: "Màng phổi", lymph_nodes: "Hạch",
  heart: "Tim", great_vessels: "Mạch máu lớn", coronary: "Động mạch vành", esophagus: "Thực quản", bones: "Xương",
  soft_tissue: "Phần mềm", breast: "Tuyến vú", neck_base: "Nền cổ", adrenal: "Tuyến thượng thận",
  upper_abdomen: "Bụng trên", devices: "Thiết bị y khoa", custom: "Văn bản tự do",
};

export default {
  id: "lungrads", forms: ["lungrads-2022", "lungrads-2026"], name: "Lung-RADS", standard: "ACR Lung-RADS", version: "v2022",
  versions: { "lungrads-2022": "v2022", "lungrads-2026": "v2026" },
  modality: "CT liều thấp", exam: "Sàng lọc ung thư phổi", region: "Ngực", live: false, customTemplates: true,
  scores: "Cả lần chụp: mức 0–4X, so sánh với phim trước",
  example: "Nốt đặc thùy trên phổi phải, 7 mm…",
  order: "CT liều thấp sàng lọc ung thư phổi", diagnosis: "VD: Sàng lọc ung thư phổi ở người nguy cơ cao",
  // the whole exam has one category, shown in the lists (ReportSummary.category)
  examCategory: true,
  // categories on the colour scale of the TI-RADS levels (0: neutral … 4B/4X: highest)
  tones: { 0: "0", 1: "1", 2: "2", 3: "3", "4A": "4", "4B": "5", "4X": "5" },
  // the template editor (workspace/TemplateEditor.jsx); the server says which sentences may be reworded
  template: {
    heading: "label",
    hint: "Mục đã tắt vẫn được in khi có dấu hiệu được đọc hoặc nhập.",
    blockName: (block) => BLOCKS[block.type] ?? block.type,
    phraseLabels: (defs) => Object.fromEntries(Object.entries(defs.default_labels).map(([key, label]) => [key, capitalize(label)])),
    /** Empty labels and free-text blocks are none, and only the sentences that were reworded are sent. */
    toSave: (body, defs) => ({
      ...body,
      blocks: body.blocks.filter((b) => b.type !== "custom" || b.text?.trim()).map((b) => ({ ...b, label: b.label?.trim() || null })),
      phrases: Object.fromEntries(Object.entries(body.phrases).filter(([key, text]) => (
        key in defs.default_phrases && text.trim() && text.trim() !== defs.default_phrases[key]))),
    }),
  },
  /** The category of one lesion, or null for a lesion without one (not a lower bound, so never "≥"). */
  lesionLevel: (n) => (n.lungrads ? {
    tr: n.lungrads.category ?? null, provisional: false,
    label: n.lungrads.category ? `Lung-RADS ${n.lungrads.category}` : null,
  } : null),
};
