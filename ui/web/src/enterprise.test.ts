import { describe, expect, it } from "vitest";
import {
  generateHl7V2OruR01,
  generateFhirDiagnosticReport,
} from "./enterprise";

describe("Enterprise Orion Health EMR Connector", () => {
  const sampleData = {
    case_id: "DEMO-CASE-99",
    revision: 3,
    pid: "PID-9999",
    patient: "NGUYỄN VĂN B",
    physician: "ThS. BS. Lê Văn C",
    fields: {
      right_lobe: { value: "Kích thước bình thường, nhu mô đều" },
      left_lobe: { value: "Không thấy bất thường khu trú" },
      isthmus: { value: "Eo tuyến bình thường" },
      "N1.location": { value: "Thùy phải 1/3 dưới" },
      "N1.size_mm": { value: "14" },
      "N1.composition": { value: "Đặc" },
      "N1.echogenicity": { value: "Giảm âm" },
      "N1.shape": { value: "Song song" },
      "N1.margin": { value: "Bờ gai / thùy múi" },
      "N1.echogenic_foci": { value: "Vi vôi hóa" },
      "N1.dictated_classification": { value: "TR5" },
      lymph_nodes: { value: "Không thấy hạch bệnh lý" },
      conclusion: { value: "Nhân thùy phải ACR TI-RADS 5. Chỉ định FNA." },
    },
    assessments: {
      N1: "7 điểm · TR5",
    },
  };

  it("generates valid HL7 v2.5.1 ORU^R01 message for Orion Health EMR", () => {
    const hl7 = generateHl7V2OruR01(sampleData);

    expect(hl7).toContain("MSH|^~\\&|Voice2TI-RADS|ROOM_03|OrionHealth_CDR");
    expect(hl7).toContain("PID|1||PID-9999^^^MRN||NGUYỄN VĂN B");
    expect(hl7).toContain("OBR|1||SR-DEMO-CASE-99-v3");
    expect(hl7).toContain("OBX|1|TX|RIGHT_LOBE^Thùy phải tuyến giáp||Kích thước bình thường");
    expect(hl7).toContain("OBX|4|NM|N1_SIZE^Kích thước N1||14|mm");
    expect(hl7).toContain("OBX|5|ST|N1_TIRADS^Phân loại TI-RADS N1||TR5");
    expect(hl7).toContain("OBX|6|TX|N1_CHARACTERISTICS^Đặc tính siêu âm N1");
    expect(hl7).toContain("CONCLUSION^Kết luận & Khuyến nghị lâm sàng||Nhân thùy phải ACR TI-RADS 5. Chỉ định FNA.");
  });

  it("generates valid FHIR R4 DiagnosticReport resource", () => {
    const fhir = generateFhirDiagnosticReport(sampleData) as any;

    expect(fhir.resourceType).toBe("DiagnosticReport");
    expect(fhir.id).toBe("us-thyroid-demo-case-99-v3");
    expect(fhir.status).toBe("final");
    expect(fhir.subject.reference).toBe("Patient/PID-9999");
    expect(fhir.subject.display).toBe("NGUYỄN VĂN B");
    expect(fhir.performer[0].display).toBe("ThS. BS. Lê Văn C");
    expect(fhir.conclusion).toBe("Nhân thùy phải ACR TI-RADS 5. Chỉ định FNA.");

    // Contained observations for nodules
    expect(fhir.contained).toHaveLength(1);
    const obs = fhir.contained[0];
    expect(obs.resourceType).toBe("Observation");
    expect(obs.valueCodeableConcept.text).toBe("TR5");
    expect(obs.component[0].valueQuantity.value).toBe(14);
    expect(obs.component[0].valueQuantity.unit).toBe("mm");
  });
});
