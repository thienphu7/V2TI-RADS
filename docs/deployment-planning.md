# Deployment Planning for Hospital Integration

- Date: 2026-11-11
- Status: Proposal pending confirmation from Vinmec IT and the clinical department.
- Sources: [README](../README.md), [ASR benchmark](../eval/results/2026-11-03-asr-benchmark.md), and [SLM benchmark](../eval/results/2026-11-07-slm-benchmark.md).

## 1. Application resource requirements

| Component | Hardware | RAM | VRAM | Performance | Source |
| --- | --- | --- | --- | --- | --- |
| Zipformer-30M RNNT (Fast mode) | CPU, 4 threads | ~1.1 GB | 0 | RTF 0.031 | ASR benchmark |
| PhoWhisper-large `int8_float16` (Optimized mode) | CUDA GPU | ~3.4 GB | ~2.0 GB | RTF 0.253, about 15 seconds per minute of dictation. Initial load takes about 19 seconds. | ASR benchmark |
| `qwen3.5:4b` SLM via Ollama | GPU, with CPU offload when VRAM is insufficient | — | ~3.2 GB | p50 of about 8.5 seconds per case on a Tesla T4 | SLM benchmark |
| Both ASR engines loaded (default) | — | ~4.5 GB | ~2 GB | Immediate switching between Fast and Optimized modes | README |

- Plan for at least 6 GB of VRAM to run PhoWhisper and the SLM on the GPU together. The proposal recommends 8 GB or more for headroom.
- The 4 GB GTX 1650 used in benchmarking required partial SLM offload to the CPU, which slowed inference.
- Set `V2T_ASR_KEEP_LOADED=false` to keep only the selected ASR engine in memory on machines with less RAM.
- Manual transcript entry and demo cases can run without models if the GPU is unavailable.

## 2. Hardware options

| | A. In-room CPU workstation | B. In-room GPU workstation | C. Shared departmental GPU server |
| --- | --- | --- | --- |
| Example configuration | Core i5/i7 or Ryzen 5/7 mini PC, 16 GB RAM, SSD | 32 GB RAM and 8–12 GB VRAM, such as RTX 4060 8 GB or RTX 3060 12 GB | GPU with 16–24 GB VRAM or more, 64 GB RAM. Each room uses a thin client and browser. |
| Supported pipeline | Zipformer and rule-based extraction, with the SLM disabled | Full pipeline | Full pipeline across rooms, subject to multi-user support |
| Quality reference | TermER ~24.8%, TR accuracy 94.4% on synthetic data | TermER ~23.5%, TR accuracy 97.2% on synthetic data. SLM extraction is available to supplement the rules. | Same pipeline as option B |
| Benefits | Lower cost, compact, quiet, easy to place beside the ultrasound machine | Full model configuration with data processed in the room | Centralized administration and model updates |
| Limitations | Rule-based extraction only | One larger, louder workstation per room | Requires LAN connectivity, authentication, concurrent editing controls, and GPU job scheduling |
| Intended use | Rooms with limited space or budget | Single-room pilot | Department-wide rollout |

- The configurations are planning estimates. Vinmec IT should compare them with its approved equipment catalogue.
- The current React UI runs in a browser and is served by the API. That architecture can support centralized hosting once the application addresses the multi-user gaps in section 6. See [ADR 0002](adr/0002-browser-ui-served-by-the-api.md).
- Confirm whether Vinmec IT permits Docker Desktop, WSL2, and NVIDIA drivers on hospital Windows workstations.

## 3. Peripherals

| Device | Requirements | Pilot notes |
| --- | --- | --- |
| Microphone | Can be disinfected, leaves both hands free, and limits pickup of equipment noise and patient conversations | In-room microphone accuracy still needs validation. Compare two or three options, such as a wireless headset, a lapel microphone, and a directional desktop microphone. |
| USB HID foot pedal | Sends a key such as F9 to toggle the microphone hands-free | The `demo` branch contains a reference implementation. |
| Second display | Sits beside the ultrasound machine and is large enough to read the transcript and report | The application is designed for a secondary display. |
| Printer | Shared A4 printer for the room | Print from the browser. |

## 4. Vinmec information systems

- A [July 1, 2015 press release](https://en.prnasia.com/releases/global/Vinmec_Hospital_Network_Partners_With_Orion_Health_To_Improve_Quality_Of_Healthcare_Services_In_Vietnam-125477.shtml) described Vinmec's selection of Orion Health Enterprise as its HIS for a network-wide rollout through 2020.
- The current HIS, RIS, and PACS products and versions require confirmation from Vinmec IT before integration design.

## 5. Integration roadmap

| Level | Workflow | Candidate standards | Effort | Prerequisites |
| --- | --- | --- | --- | --- |
| 0. Standalone (current) | Enter patient details manually, then print the report or copy it into the HIS | — | Available | — |
| 1. Retrieve the worklist | Import patient demographics, order identifiers, and accession numbers from the HIS or RIS to reduce manual entry errors | HL7 v2 ORM^O01, DICOM Modality Worklist, or FHIR `ServiceRequest` and `Patient` | Medium | Test environment and interface specifications from IT |
| 2. Return the report to the HIS | Send the signed report to the patient record | HL7 v2 ORU^R01 with a PDF or FHIR `DiagnosticReport` | Medium to high | Authentication, sign-off, and audit logging |
| 3. Link the report in PACS | Make the report available alongside the ultrasound images | DICOM Encapsulated PDF or DICOM SR, with IHE SWF or MRRT as applicable | High | Level 2 prerequisites and PACS connectivity |

Confirm whether interfaces must route through the hospital's integration engine.

## 6. Application gaps before integration

- [ ] Authentication and role-based access for physicians, secretaries, and administrators.
- [ ] Audit trail recording who changed what and when.
- [ ] Report sign-off and locking after signature.
- [ ] Mapping patient identifiers and accession numbers to the HIS.
- [ ] Concurrent editing controls for shared deployment.
- [ ] SQLite backup and recovery.
- [ ] Monitoring for GPU utilization, model readiness, and microphone failures.

## 7. Legal and security review

Ask Vinmec Legal and QA to confirm the applicable requirements. The source proposal identified these references for review:

- Personal data protection, including voice recordings and health information (Decree 13/2023/ND-CP).
- Electronic medical records (Circular 46/2018/TT-BYT).
- IT application criteria for healthcare facilities ([Circular 54/2017/TT-BYT](https://thuvienphapluat.vn/van-ban/Cong-nghe-thong-tin/Thong-tu-54-2017-TT-BYT-Bo-tieu-chi-ung-dung-cong-nghe-thong-tin-tai-cac-co-so-kham-benh-373292.aspx)).
- Potential medical device classification for AI-assisted diagnostic software (Decree 98/2021/ND-CP and its amendments).

In the proposed offline configuration, model inference runs locally and audio, transcripts, and reports stay on hospital-managed systems.

## 8. Pilot proposal and open questions

1. Pilot option B in one room at integration level 0. Compare two or three microphones and test a foot pedal. Measure accuracy and time per case in the clinical workflow.
2. Confirm the hospital systems and supported interfaces with Vinmec IT during the pilot.
3. After the pilot, implement level 1 first. Complete the prerequisites in section 6 before level 2.
4. Evaluate option C for a multi-room rollout.

Questions for Vinmec IT:

- [ ] Which HIS, RIS, and PACS products and versions are in use?
- [ ] Is there an integration engine, and does it support HL7 v2, FHIR, or DICOM Modality Worklist?
- [ ] Is a third-party integration sandbox available?
- [ ] Do approved workstations include GPUs, and are Docker and WSL2 permitted?
- [ ] Which software installation, update, and network access policies apply in ultrasound rooms?
