// BI-RADS, ultrasound and mammography, as the shared UI uses it; everything a form pack shares is in ../pack.
// The physician chooses the category; the app computes none.
import { packSystem } from "../pack/system.js";

export default packSystem({
  id: "birads", forms: ["birads-us-2025", "birads-mg-2025"], name: "BI-RADS", standard: "ACR BI-RADS", version: "v2025",
  modality: "Siêu âm, nhũ ảnh", exam: "Vú", region: "Vú",
  scores: "Từng bên vú và cả lần khám: BI-RADS 0–6, mức 4 chia 4A/4B/4C, do bác sĩ chọn",
  example: "Vú phải vị trí 10 giờ có khối giảm âm, bờ tua gai…",
  order: "Siêu âm tuyến vú",
  orders: { "birads-us-2025": "Siêu âm tuyến vú", "birads-mg-2025": "Chụp nhũ ảnh" },
  diagnosis: "VD: Tầm soát ung thư vú",
  tones: { 0: "0", 1: "1", 2: "2", 3: "3", 4: "4", "4A": "4", "4B": "4", "4C": "5", 5: "5", 6: "5" },
});
