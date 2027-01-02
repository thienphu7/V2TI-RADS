// PI-RADS as the shared UI uses it; everything a form pack shares is in ../pack.
import { packSystem } from "../pack/system.js";

export default packSystem({
  id: "pirads", forms: ["pirads-2-1"], name: "PI-RADS", standard: "ACR–ESUR PI-RADS", version: "v2.1",
  modality: "MRI", exam: "Tuyến tiền liệt", region: "Bụng – chậu",
  scores: "Từng tổn thương: PI-RADS 1–5 theo vùng ngoại vi hoặc vùng chuyển tiếp",
  example: "Vùng ngoại vi trái 1/3 giữa có ổ 9 x 7 mm, khuếch tán 4 điểm…",
  order: "Cộng hưởng từ tuyến tiền liệt", diagnosis: "VD: PSA tăng, theo dõi ung thư tiền liệt tuyến",
  tones: { 1: "1", 2: "2", 3: "3", 4: "4", 5: "5" },
});
