export const DEFAULT_CLINICAL_IDENTITY = {
  patient: "TRẦN THỊ MAI",
  patientAge: 48,
  patientGender: "Nữ",
  physician: "BS. Nguyễn Văn A",
  clinicName: "SỞ Y TẾ TP. HỒ CHÍ MINH",
  facilityName: "PHÒNG KHÁM ĐA KHOA CHUYÊN KHOA",
  facilityAddress: "Địa chỉ: 123 Đường Y Dược, Quận 1, TP. Hồ Chí Minh",
  room: "Phòng siêu âm 03",
} as const;

export interface AcrOption {
  label: string;
  value: string;
  points?: string;
}

export const ACR_FEATURE_OPTIONS: Record<string, AcrOption[]> = {
  composition: [
    { label: "Đặc", value: "Đặc", points: "+2" },
    { label: "Hỗn hợp", value: "Hỗn hợp nang và đặc", points: "+1" },
    { label: "Nang", value: "Nang hoàn toàn", points: "0" },
    { label: "Bọt biển", value: "Dạng bọt biển", points: "0" },
  ],
  echogenicity: [
    { label: "Rất giảm âm", value: "Rất giảm âm", points: "+3" },
    { label: "Giảm âm", value: "Giảm âm", points: "+2" },
    { label: "Đồng âm", value: "Đồng âm", points: "+1" },
    { label: "Tăng âm", value: "Tăng âm", points: "+1" },
    { label: "Trống âm", value: "Trống âm", points: "0" },
  ],
  shape: [
    { label: "Rộng hơn cao", value: "Rộng hơn cao", points: "0" },
    { label: "Cao hơn rộng", value: "Cao hơn rộng", points: "+3" },
  ],
  margin: [
    { label: "Nhẵn / Đều", value: "Nhẵn", points: "0" },
    { label: "Không đều", value: "Không đều", points: "0" },
    { label: "Bờ gai / múi", value: "Bờ gai / thùy múi", points: "+2" },
    { label: "Xâm lấn", value: "Xâm lấn vỏ bao", points: "+3" },
  ],
  echogenic_foci: [
    { label: "Không có", value: "Không có ổ tăng âm", points: "0" },
    { label: "Vi vôi hóa", value: "Vi vôi hóa", points: "+3" },
    { label: "Vôi hóa thô", value: "Vôi hóa to / vôi hóa thô", points: "+1" },
    { label: "Vôi hóa viền", value: "Vôi hóa viền", points: "+2" },
  ],
  dictated_classification: [
    { label: "TR1", value: "TR1" },
    { label: "TR2", value: "TR2" },
    { label: "TR3", value: "TR3" },
    { label: "TR4", value: "TR4" },
    { label: "TR5", value: "TR5" },
  ],
};

export const COMPOSITION_OPTIONS = [
  "Đặc",
  "Hỗn hợp nang và đặc",
  "Nang hoàn toàn",
  "Dạng bọt biển",
];

export const ECHOGENICITY_OPTIONS = [
  "Giảm âm",
  "Đồng âm",
  "Tăng âm",
  "Rất giảm âm",
  "Trống âm",
];

export const SHAPE_OPTIONS = ["Rộng hơn cao", "Cao hơn rộng"];

export const MARGIN_OPTIONS = [
  "Nhẵn",
  "Đều",
  "Không đều",
  "Bờ gai / thùy múi",
  "Xâm lấn vỏ bao",
];

export const FOCI_OPTIONS = [
  "Không có",
  "Vi vôi hóa",
  "Vôi hóa to / vôi hóa thô",
  "Vôi hóa viền",
];

export const TIRADS_OPTIONS = ["TR1", "TR2", "TR3", "TR4", "TR5"];

export function getNoduleIds(fields?: Record<string, unknown> | null): string[] {
  if (!fields) return [];
  return [
    ...new Set(
      Object.keys(fields)
        .filter((p) => p.includes("."))
        .map((p) => p.split(".")[0]),
    ),
  ].sort();
}
