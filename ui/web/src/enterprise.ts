export interface EnterpriseExportData {
  case_id: string;
  revision: number | string;
  pid: string;
  patient: string;
  physician: string;
  dateStr?: string;
  fields: Record<string, { value: string | null; source?: string } | undefined>;
  assessments: Record<string, string | null | undefined>;
  conclusion?: string;
}

export function generateHl7V2OruR01(data: EnterpriseExportData): string {
  const now = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  const ts = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`;
  const msgId = `MSG-${data.case_id}-${data.revision}-${ts.slice(8)}`;

  const fields = data.fields || {};
  const assessments = data.assessments || {};
  const getVal = (path: string) => fields[path]?.value || "";

  // Extract nodules
  const noduleIds = [
    ...new Set(
      Object.keys(fields)
        .filter((k) => k.includes("."))
        .map((k) => k.split(".")[0]),
    ),
  ].sort();

  const lines: string[] = [
    `MSH|^~\\&|Voice2TI-RADS|ROOM_03|OrionHealth_CDR|CENTRAL_HOSPITAL|${ts}||ORU^R01|${msgId}|P|2.5.1`,
    `PID|1||${data.pid || "NO-PID"}^^^MRN||${data.patient || "TRẦN THỊ MAI"}||19780512|F|||123 Đường Y Dược^^TP HCM|||||||||||||||||`,
    `OBR|1||SR-${data.case_id}-v${data.revision}|72170-4^Thyroid ultrasound report^LN|||${ts}|||||||||${data.physician || "BS. Nguyễn Văn A"}|||||||||F`,
  ];

  let obxSeq = 1;
  const rightLobe = getVal("right_lobe");
  if (rightLobe) {
    lines.push(`OBX|${obxSeq++}|TX|RIGHT_LOBE^Thùy phải tuyến giáp||${rightLobe}||||||F`);
  }
  const leftLobe = getVal("left_lobe");
  if (leftLobe) {
    lines.push(`OBX|${obxSeq++}|TX|LEFT_LOBE^Thùy trái tuyến giáp||${leftLobe}||||||F`);
  }
  const isthmus = getVal("isthmus");
  if (isthmus) {
    lines.push(`OBX|${obxSeq++}|TX|ISTHMUS^Eo tuyến giáp||${isthmus}||||||F`);
  }

  noduleIds.forEach((id) => {
    const loc = getVal(`${id}.location`) || "Tuyến giáp";
    const size = getVal(`${id}.size_mm`);
    const comp = getVal(`${id}.composition`);
    const echo = getVal(`${id}.echogenicity`);
    const shape = getVal(`${id}.shape`);
    const margin = getVal(`${id}.margin`);
    const foci = getVal(`${id}.echogenic_foci`);
    const tirads = getVal(`${id}.dictated_classification`) || data.assessments[id] || "Chưa rõ";

    if (size) {
      lines.push(`OBX|${obxSeq++}|NM|${id}_SIZE^Kích thước ${id}||${size}|mm||||F`);
    }
    lines.push(`OBX|${obxSeq++}|ST|${id}_TIRADS^Phân loại TI-RADS ${id}||${tirads}|||||F`);
    lines.push(
      `OBX|${obxSeq++}|TX|${id}_CHARACTERISTICS^Đặc tính siêu âm ${id}||Vị trí: ${loc}; Thành phần: ${comp || "-"}; Hồi âm: ${echo || "-"}; Hình dạng: ${shape || "-"}; Bờ: ${margin || "-"}; Ổ tăng âm: ${foci || "-"}||||||F`,
    );
  });

  const lymph = getVal("lymph_nodes");
  if (lymph) {
    lines.push(`OBX|${obxSeq++}|TX|LYMPH_NODES^Hạch cổ||${lymph}||||||F`);
  }

  const conclusion = getVal("conclusion") || data.conclusion || "Theo dõi định kỳ bằng siêu âm tuyến giáp.";
  lines.push(`OBX|${obxSeq++}|TX|CONCLUSION^Kết luận & Khuyến nghị lâm sàng||${conclusion}||||||F`);

  return lines.join("\r\n");
}

export function generateFhirDiagnosticReport(data: EnterpriseExportData): object {
  const fields = data.fields || {};
  const assessments = data.assessments || {};
  const getVal = (path: string) => fields[path]?.value || "";
  const noduleIds = [
    ...new Set(
      Object.keys(fields)
        .filter((k) => k.includes("."))
        .map((k) => k.split(".")[0]),
    ),
  ].sort();

  const observations = noduleIds.map((id) => {
    const tirads = getVal(`${id}.dictated_classification`) || assessments[id] || "Chưa rõ";
    const size = getVal(`${id}.size_mm`);
    return {
      resourceType: "Observation",
      id: `obs-${id.toLowerCase()}`,
      status: "final",
      code: {
        coding: [{ system: "http://loinc.org", code: "100063-7", display: "Thyroid nodule ACR TI-RADS category" }],
        text: `Đánh giá tổn thương ${id}`,
      },
      valueCodeableConcept: {
        coding: [{ system: "http://acr.org/ti-rads", code: tirads, display: `ACR ${tirads}` }],
        text: tirads,
      },
      component: size
        ? [
            {
              code: { text: "Kích thước lớn nhất" },
              valueQuantity: { value: Number(size) || 0, unit: "mm", system: "http://unitsofmeasure.org", code: "mm" },
            },
          ]
        : [],
    };
  });

  return {
    resourceType: "DiagnosticReport",
    id: `us-thyroid-${(data.case_id || "case").toLowerCase()}-v${data.revision || 1}`,
    meta: {
      profile: ["http://hl7.org/fhir/StructureDefinition/DiagnosticReport"],
    },
    status: "final",
    category: [
      {
        coding: [{ system: "http://terminology.hl7.org/CodeSystem/v2-0074", code: "RAD", display: "Radiology" }],
      },
    ],
    code: {
      coding: [{ system: "http://loinc.org", code: "72170-4", display: "Ultrasound thyroid gland study" }],
      text: "Phiếu kết quả siêu âm tuyến giáp theo chuẩn ACR TI-RADS",
    },
    subject: {
      reference: `Patient/${data.pid || "UNKNOWN"}`,
      display: data.patient || "TRẦN THỊ MAI",
    },
    effectiveDateTime: new Date().toISOString(),
    performer: [
      {
        display: data.physician || "BS. Nguyễn Văn A",
      },
    ],
    conclusion: getVal("conclusion") || data.conclusion || "Theo dõi định kỳ bằng siêu âm tuyến giáp.",
    contained: observations,
    result: observations.map((o) => ({ reference: `#${o.id}`, display: o.code.text })),
  };
}
