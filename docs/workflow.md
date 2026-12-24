# Clinical reading workflow

How a case goes through the app, and what still has to be confirmed about the department's own way of
working. Only what the app does and what an ADR records is stated as fact.

## In the app

1. The physician opens **Tạo ca mới** and types the PID. Name, sex and date of birth come from the
   patient directory ([ADR 0008](adr/0008-patient-directory-by-pid.md)).
2. They choose the RADS system and a template, and type the clinical diagnosis if there is one.
3. They dictate while looking at the images; the app is on a second screen.
4. The draft fills. Dashed blue values are suggestions, solid ones are the physician's.
5. The physician corrects what is wrong, on the findings column or on the report itself.
6. They look at **Đề xuất bổ sung**. Red items must be settled; yellow and grey ones may stay.
7. **Hoàn tất** confirms the remaining suggestions and default phrases and locks the report.
8. They check the print view and print. A finished report can be reopened.

The physician decides; the app only drafts. A TI-RADS level or Lung-RADS category that the physician
sets is the one printed, and the computed one stays visible.

## Recorded about the department

- FNA advice stricter than ACR for some TR5 and TR4 nodules
  ([ADR 0005](adr/0005-department-fna-rules.md), provisional).
- Dictation wording that differs from ACR terms
  ([ADR 0007](adr/0007-department-dictation-conventions.md), provisional).

## To be confirmed by a physician

No source in this repository answers these (**cần bác sĩ xác nhận**):

- [ ] Do physicians dictate during the scan, or after it?
- [ ] In which order do they describe gland, nodules and lymph nodes?
- [ ] Who types today, who checks the text, and who signs?
- [ ] Where does the printed report go, and how does it reach the hospital system?
- [ ] For low-dose CT: are earlier images always at hand, and who compares them?
- [ ] What happens when a signed report must be corrected?
