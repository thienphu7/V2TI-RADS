# Handover

State of the project on 2026-12-24: what works, what is undecided, what is known to be wrong. Update
this page when an item is settled; move the reason to an ADR if it binds others.

## State

| Part | State |
| --- | --- |
| TI-RADS (`tirads-acr-2017`) | Complete; the form the online demo offers by default |
| Lung-RADS (`lungrads-2022`) | Works end to end; its pack is `0.1-draft`, with questions open for the physicians |
| Lung-RADS v2026 (`lungrads-2026`) | Provisional draft, offered nowhere. Table, report and UI are built; the LLM has not been measured with it and no physician has seen it ([ADR 0015](adr/0015-two-lung-rads-versions-side-by-side.md)) |
| PI-RADS | Next. Waits for the department's complete report template ([ADR 0012](adr/0012-rads-form-packs-llm-only.md)); only its name is listed in the UI |
| BI-RADS, LI-RADS, O-RADS | Listed on the landing page, not started |
| Hospital use | Not started. See the lists in [operations](operations.md#deploying) and [security and privacy](security-and-privacy.md#before-real-patients) |
| HIS, RIS, PACS | Not connected; patients come from the app's own database ([ADR 0008](adr/0008-patient-directory-by-pid.md)) |

## People and access

| | |
| --- | --- |
| Write access and reviews | [@thienphu7](https://github.com/thienphu7) (admin), [@cuongwork](https://github.com/cuongwork), [@hoang9605-2](https://github.com/hoang9605-2) |
| Merging | Into `develop` with one approval and the CI job `check` green |

To hand over in person, never by git, chat or ticket. The repository does not say who holds these:

- [ ] The admin role of the GitHub repository
- [ ] The Google Cloud project, the Neon database and the secrets of the online demo
- [ ] The ElevenLabs and OpenAI accounts, with their billing; replace the keys when people leave
- [ ] The key file of `eval/real/cases.jsonl.gpg` (`%USERPROFILE%\.v2r\real-cases.key`)
- [ ] The recordings and models of the benchmarks, kept on team machines

## Open decisions

| Decision | Who | Where |
| --- | --- | --- |
| Approve the consent notice, and write one for hospital use with APIs | Legal | [ADR 0009](adr/0009-accounts-and-voice-consent.md) |
| Whether hospital audio and text may go to an API | Hospital | [ADR 0011](adr/0011-cloud-asr-and-slm-sole-source.md) |
| Answer the 14 Lung-RADS questions | Physicians | `open_questions` in `data/forms/lungrads-2022/ontology.yaml` |
| Whether and when to move to Lung-RADS v2026, how to round half a millimetre, and the 11 proposed rules of that pack | Physicians | P-1, P-2 in the [design](superpowers/specs/2026-12-24-lungrads-completion-design.md); `open_questions` (17) and `assessment.awaiting_review` in `data/forms/lungrads-2026/ontology.yaml` |
| Accept the additions proposed to the Lung-RADS ontology | Pack author, physicians | [forms/lungrads/](forms/lungrads/doi-chieu-ontology-pr90.md) |
| Confirm the department rules and dictation conventions, both "provisional" | Physicians | [ADR 0005](adr/0005-department-fna-rules.md), [ADR 0007](adr/0007-department-dictation-conventions.md) |
| Confirm the reading workflow | Physicians | [workflow.md](workflow.md) |
| How long data is kept, backups, roles | Hospital, project owner | [security and privacy](security-and-privacy.md) |

## Known problems

Found and left as they are, because fixing them changes results and needs a decision or a measurement.

| Problem | Effect | Where |
| --- | --- | --- |
| **The LLM can turn a negation around.** A denied finding is now left empty with a reminder, but not always: a Lung-RADS quote cut before "không", a TI-RADS nodule whose size the rules read differently, and TI-RADS features other than foci, capsule break and vertical shape are not caught. Every usual wording of a denial is recognized since 2026-12-26 ([result](../eval/results/2026-12-26-rule-fuzzing-and-mutation.md)) | Such a finding still reaches the draft as present ([result](../eval/results/2026-12-26-denied-findings.md)) | `domain/tirads/dictation/denial.py`, `domain/lungrads/negation.py` |
| TI-RADS reads "năm" (year) as 5: "sau 1 năm" becomes "sau 1 5"; every form reads "25/9/2026" as "25 phần 9 2026" | Kept for TI-RADS because its prompt and rules were measured with it; other forms tell the year from the 5 ([result](../eval/results/2026-12-25-lungrads-years.md)). The Lung-RADS prompt explains the dates | `domain/common/text.py`, `LlmReader.years` |
| "không giãn phế nang, không xơ hóa" can be read as both findings | The field is left empty and a reminder shows; the prompt is not fixed ([result](../eval/results/2026-12-26-denied-findings.md)) | `data/forms/lungrads-<version>/prompts/` |
| Nhanh mode expects the thyroid words in every form; the lung words of the cloud mode are not measured | Lung terms get no help in Nhanh, and may be pulled towards thyroid words | `adapters/asr/biasing.py`, `forms/keyterms.py` |
| The result of a new system is not in `GET /reports/{id}` | Its UI cannot show an exam category yet | [adding a RADS system](adding-a-rads-system.md#5-ui) |
| A case opened through the API without `order` gets the thyroid order name | The UI always sends one | `schemas/reports.py` |
| The active S button is dark on dark while the pointer is on it | Cosmetic | `workspace.css` |
| `V2R_ASR_ENGINE` and `V2R_ASR_MODEL` only fill `/version` | The model named there is not the one in use | `core/config.py` |
| The `ui` and `browser` jobs of CI are not required checks | A red UI or browser test does not block a merge until an admin adds them to branch protection | GitHub settings |

Limits of the product, rather than faults, are in the [README](../README.md#known-limitations).

## Old names you will meet

| Name | Is |
| --- | --- |
| Voice2TI-RADS, `V2T_*`, `v2t-*` | The project before 2026-12-09 |
| `V2TI-RADS` | This GitHub repository before 2027-01-01; old links redirect |
| `slm` | Any language model, also a large one behind an API |
| `lungrads`, `lungrads_extraction`, `lung_template_snapshot` | Keys inside saved reports: keep them |
| `cloud` speech mode | Now `accurate` |
| `data/ontology/tirads.yaml` | Moved into the form pack; the old value of `V2R_ONTOLOGY_PATH` still works |
