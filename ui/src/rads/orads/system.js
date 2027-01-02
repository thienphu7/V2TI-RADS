// O-RADS (ultrasound) as the shared UI uses it; everything a form pack shares is in ../pack.
import { packSystem } from "../pack/system.js";

export default packSystem({
  id: "orads", forms: ["orads-us-2022"], name: "O-RADS", standard: "ACR O-RADS", version: "v2022",
  modality: "Siêu âm", exam: "Buồng trứng, phần phụ", region: "Bụng – chậu",
  scores: "Từng tổn thương và cả lần khám: O-RADS 0–5 theo nguy cơ ác tính",
  example: "Buồng trứng phải có nang một thùy, thành nhẵn, 4 cm…",
  order: "Siêu âm phụ khoa", diagnosis: "VD: Theo dõi khối phần phụ",
  tones: { 0: "0", 1: "1", 2: "2", 3: "3", 4: "4", 5: "5" },
});
