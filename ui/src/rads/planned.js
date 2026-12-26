// Systems without an implementation: texts only, for the landing page and the case dialog.

/** The next system: listed as "in development", no case can be opened for it. */
export const PIRADS = {
  id: "pirads", forms: [], name: "PI-RADS", standard: "ACR–ESUR PI-RADS", version: "v2.1",
  modality: "MRI", exam: "Tuyến tiền liệt", region: "Bụng – chậu", live: false,
  scores: "Từng tổn thương: PI-RADS 1–5 theo vùng ngoại vi hoặc vùng chuyển tiếp",
  example: "Vùng ngoại vi trái, hạn chế khuếch tán…",
};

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
