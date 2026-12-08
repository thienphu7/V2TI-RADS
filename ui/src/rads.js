// The reporting systems the app knows. Only TI-RADS has rules, a template and a dictation model behind it
// today; the others are shown as "in development" and no case can be opened for them. Reports carry no
// system yet, so every report is TI-RADS until the backend stores one (form_id).

export const RADS_SYSTEMS = [
  {
    id: "tirads", name: "TI-RADS", standard: "ACR TI-RADS", version: "2017",
    modality: "Siêu âm", exam: "Tuyến giáp", live: true,
    scores: "Từng nốt: điểm 5 nhóm đặc điểm, mức TR1–TR5, chỉ định chọc hút hoặc theo dõi",
    example: "Nhân thùy phải, giảm âm…",
    order: "Siêu âm tuyến giáp và hạch vùng cổ", diagnosis: "VD: Theo dõi bướu nhân tuyến giáp",
  },
  {
    id: "pirads", name: "PI-RADS", standard: "ACR–ESUR PI-RADS", version: "v2.1",
    modality: "MRI", exam: "Tuyến tiền liệt", live: false,
    scores: "Từng tổn thương: PI-RADS 1–5 theo vùng ngoại vi hoặc vùng chuyển tiếp",
    example: "Vùng ngoại vi trái, hạn chế khuếch tán…",
  },
  {
    id: "lungrads", name: "Lung-RADS", standard: "ACR Lung-RADS", version: "v2022",
    modality: "CT liều thấp", exam: "Sàng lọc ung thư phổi", live: false,
    scores: "Cả lần chụp: mức 0–4X, so sánh với phim trước",
    example: "Nốt đặc thùy trên phổi phải, 7 mm…",
  },
];

/** Systems considered for later: shown on the landing page as planned, never offered for a case. */
export const PLANNED_SYSTEMS = [
  {
    id: "birads", name: "BI-RADS", standard: "ACR BI-RADS", version: "Atlas 2013",
    modality: "Nhũ ảnh, siêu âm, MRI", exam: "Vú", planned: true,
    scores: "Từng tổn thương và cả lần khám: BI-RADS 0–6, mức 4 chia 4A/4B/4C",
  },
  {
    id: "lirads", name: "LI-RADS", standard: "ACR LI-RADS", version: "CT/MRI v2018",
    modality: "CT, MRI, siêu âm", exam: "Gan", planned: true,
    scores: "Từng tổn thương ở người có nguy cơ ung thư gan: LR-1 đến LR-5, LR-M",
  },
  {
    id: "orads", name: "O-RADS", standard: "ACR O-RADS", version: "US v2022",
    modality: "Siêu âm, MRI", exam: "Buồng trứng, phần phụ", planned: true,
    scores: "Khối phần phụ: O-RADS 0–5 theo nguy cơ ác tính",
  },
];

export const DEFAULT_RADS = "tirads";

/** The system of a report (TI-RADS until reports store one), or of an id. */
export function radsOf(reportOrId) {
  const id = typeof reportOrId === "string" ? reportOrId : reportOrId?.form_id;
  return RADS_SYSTEMS.find((s) => s.id === id) || RADS_SYSTEMS.find((s) => s.id === DEFAULT_RADS);
}
