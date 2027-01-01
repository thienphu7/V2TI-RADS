// TI-RADS as the shared UI uses it: names, the server form, and how a level is shown.

export default {
  id: "tirads", forms: ["tirads-acr-2017"], name: "TI-RADS", standard: "ACR TI-RADS", version: "2017",
  modality: "Siêu âm", exam: "Tuyến giáp", region: "Đầu cổ", live: true, customTemplates: true,
  scores: "Từng nốt: điểm 5 nhóm đặc điểm, mức TR1–TR5, chỉ định chọc hút hoặc theo dõi",
  example: "Nhân thùy phải, giảm âm…",
  order: "Siêu âm tuyến giáp và hạch vùng cổ", diagnosis: "VD: Theo dõi bướu nhân tuyến giáp",
  // a report whose own template is deleted moves to this one
  defaultTemplate: "nodule",
  // the template editor (workspace/TemplateEditor.jsx)
  template: {
    heading: "title",
    newBlock: { title: "Ghi chú" },
    phraseLabels: () => ({
      mobility: "Câu di động", parenchyma: "Nhu mô mặc định", vascularity: "Tưới máu mặc định",
      lymph: "Hạch cổ mặc định", conclusion_normal: "Kết luận bình thường",
      conclusion_lymph: "Kết luận hạch bình thường", postop_bed: "Giường tuyến giáp mặc định",
    }),
    toSave: (body) => body,
  },
  /** The level of one lesion on its tab and in messages. */
  lesionLevel: (n) => ({
    tr: n.assessment?.tr_level, provisional: n.assessment?.tr_status !== "complete", label: n.assessment?.tr_level,
  }),
};
