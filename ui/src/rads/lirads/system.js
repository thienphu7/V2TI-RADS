// LI-RADS (CT, MRI) as the shared UI uses it; everything a form pack shares is in ../pack.
// The standard gives a category to each observation only; a list row shows the one of most concern.
import { packSystem } from "../pack/system.js";

export default packSystem({
  id: "lirads", forms: ["lirads-ctmr-2018"], name: "LI-RADS", standard: "ACR LI-RADS", version: "v2018",
  modality: "CT, MRI", exam: "Gan", region: "Bụng – chậu",
  scores: "Từng tổn thương ở người có nguy cơ ung thư gan: LR-1 đến LR-5, LR-M, LR-TIV",
  example: "Hạ phân thùy 7 có khối 28 mm, ngấm thuốc mạnh thì động mạch…",
  order: "Chụp gan nhiều thì có tiêm thuốc", diagnosis: "VD: Xơ gan, theo dõi u gan",
  tones: {
    "LR-NC": "0", "LR-1": "1", "LR-2": "2", "LR-3": "3", "LR-4": "4", "LR-5": "5", "LR-M": "5", "LR-TIV": "5",
  },
});
