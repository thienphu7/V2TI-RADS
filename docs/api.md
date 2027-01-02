# API Contract

REST/JSON under `/api/v1`; the generated OpenAPI spec is at `/docs`. Errors use the format in
CONVENTIONS.md §6. A "report" is one case: patient, order, transcript, physician
decisions, and everything derived from them.

## Data model in one paragraph

Only physician input is stored: transcript segments (ASR, typed or seed), overrides (the
physician's value for a field), hand-edited sections and confirmed default phrases. Every
read rebuilds the rest. By default (`V2R_SLM_SOLE_SOURCE=true`, ADR 0011) every suggested value is the
SLM's once it has answered; the rules pair nodules, quote evidence and fill a TI-RADS draft only when
the SLM is off or failed, and `alternative` stays empty. With `false`, the rules read first and, once
the SLM has answered for the current transcript, it decides the nodules and their values, size and features
included (a nodule the rules did not read only when it carries a finding and is neither its
lobe's size nor a repeat), except a nodule's margin, shape and echogenic foci, where the rules'
reading is kept; the rules fill what it left empty, and the reading not shown is returned as the
field's `alternative` → merge with overrides → ACR TI-RADS scoring → report rendering →
completeness checks. Each field in
`fields` has a `status`: `confirmed`, `suggested` (from dictation, not yet confirmed),
`missing` (never mentioned) or `unknown` (marked not determinable). Report spans carry the
same provenance plus `default` for normal phrases the physician has not confirmed.

`evidence.source` is `rules` or `slm`. `slm` in the case view gives the SLM state for the
current transcript: `off`, `idle`, `queued`, `running`, `ready` (with `filled`, the number of
findings it set) or `error` (`error_code`: `SLM_UNAVAILABLE`, `SLM_MODEL_MISSING`,
`SLM_TIMEOUT`, `SLM_INVALID_OUTPUT`), plus `model` and `request_version`. The SLM reads the
transcript once, when the case's dictation session ends (`queued` until then); a change made
outside dictation is read `V2R_SLM_DEBOUNCE_S` after the last such change. Clients poll
`GET /reports/{id}` while it is `queued` or `running`. Each finished run is logged as the
event `slm_extracted`.

A case on a normal template moves to the `nodule` template when the rules hear its first
nodule, if the patient has no earlier completed study and the physician has not picked a
template since. `template_switch` (`from_template_id`, `to_template_id`, `at`) is then set
and the event `template_switched` is logged; `PATCH /reports/{id}` with the old
`template_id` undoes it. Any template the physician picks clears `template_switch` and ends
automatic switching for that case.

Every report records the form it was made with: `form_id` and `form_version` (a RADS system,
`data/forms/<form_id>/pack.yaml`; reports made before forms existed read `tirads-acr-2017`,
`1.0`). `V2R_FORMS` lists the forms offered, the first being the default; `GET /forms` returns
them. A finalized report shows what was signed: its fields, nodules and levels, issues,
checklist, report text, extraction and `rules_version` are kept at Hoàn tất and read back
unchanged, in the case view, the case list and the patient history, whatever the rules or
templates become. Reopening drops the kept copy. Reports finalized before copies were kept get
one at startup, built with the rules of that day (event `view_frozen`).

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/reports` | Case list (summary rows); `?form=<form_id>` keeps one form's reports. Rows carry `category` (Lung-RADS printed category, without S) and `s`, both null on TI-RADS rows |
| `POST` | `/reports` | Open a draft case `{patient_id, template_id, form_id?, order?}`; `form_id` defaults to the first form of `V2R_FORMS`, any form not offered is 422 `FORM_NOT_ENABLED`; a template of another form is 404 `TEMPLATE_NOT_FOUND` |
| `GET` | `/reports/{report_id}` | Full case view (`ReportRead`) |
| `PATCH` | `/reports/{report_id}` | Template, order, doctor / typist names, history answered for this case (`history`, replaces the patient record in this report) |
| `POST` | `/reports/{report_id}/transcript-segments` | Typed line `{text, profile_id?}` (voice profiles below) |
| `PATCH` / `DELETE` | `/reports/{report_id}/transcript-segments/{segment_id}` | Correct `{text, profile_id?}` / remove a line (ASR original kept) |
| `PUT` / `DELETE` | `/reports/{report_id}/overrides/{field_path}` | Physician value `{value}` or `{unknown: true}` / follow dictation again (422 `INVALID_FIELD` for a nodule id that does not exist, 409 `NODULE_MOVED` when `nodule_anchor` no longer matches) |
| `POST` | `/reports/{report_id}/nodules` | Add a nodule by hand (201); the server allocates its id |
| `POST` | `/reports/{report_id}/confirmations` | `{kind: "suggestions" \| "defaults"}` accept all |
| `PUT` / `DELETE` | `/reports/{report_id}/section-edits/{section_key}` | Free-text section (`diagnosis`, `technique`, `description`, `conclusion`) `{text, lines?}` / restore; `lines` carries formatting (see "Formatted sections") |
| `POST` | `/reports/{report_id}/validation` | Re-run checks, returns issues |
| `POST` / `DELETE` | `/reports/{report_id}/finalization` | Complete (409 `FINALIZATION_BLOCKED` while errors remain) / reopen (clears the print mark) |
| `POST` | `/reports/{report_id}/prints` | Record a print of the completed report (409 `REPORT_NOT_FINALIZED` otherwise) |
| `GET` | `/reports/{report_id}/events` | Audit trail |
| `WS` | `/reports/{report_id}/dictation?profile_id=` | Microphone stream (below); `profile_id` optional |
| `GET` / `POST` | `/voice-profiles` | The signed-in user's profiles at their latest version / create `{name}` (201, version 1, no variants, owned by the user; 403 `VOICE_CONSENT_REQUIRED`) |
| `GET` | `/voice-profiles/{profile_id}` | One profile at its latest version (404 `VOICE_PROFILE_NOT_FOUND`, also for a profile of another user) |
| `POST` | `/voice-profiles/{profile_id}/variants` | Turn a variant on `{field_key, value, heard}` (201, new version; an identical variant already on returns the profile unchanged); 400 `VOICE_VARIANT_REJECTED` with `details.reason`, 409 `VOICE_PROFILE_CHANGED` on a concurrent change, 403 `VOICE_CONSENT_REQUIRED` |
| `DELETE` | `/voice-profiles/{profile_id}/variants/{variant_id}` | Turn a variant off (new version) |
| `GET` | `/voice-enrollment/script` | The enrollment reading `{version, word_count, max_seconds, lines: [{text, chunks, phrases: [{field_key, value, text}]}]}`; `chunks` are the line's reading groups (same words as `text`); `max_seconds` is the longest reading the analysis accepts |
| `POST` | `/voice-enrollment/analysis?script_version=` | Body: one reading as 16 kHz mono PCM16 (`application/octet-stream`). Needs the user's consent to the `voice_profile` purpose (403 `VOICE_CONSENT_REQUIRED`, before any audio is read). Returns `{script_version, engine, heard_text, reading_match, learnable, heard_count, total, phrases: [{field_key, value, expected, heard, status, problem}]}`; saves nothing. `learnable` is false when the reading does not match the script (nothing proposed; read again). 400 `EMPTY_AUDIO`, 413 `AUDIO_TOO_LONG` (over `V2R_ENROLLMENT_MAX_AUDIO_SECONDS`), 409 `ENROLLMENT_SCRIPT_CHANGED`, 503 `MODEL_NOT_READY` when no engine is loaded (never loads one), 502 `ASR_FAILED` |
| `GET` | `/forms` | The forms a new report can be made with: `[{id, version, title, classification, standard: {name, version, release, reference}, modality, default, ready}]`, default first; `ready` is true when the form has field definitions and a layout |
| `GET` | `/patient-directory` | Where patients come from: `{source, can_list, can_register}` (ADR 0008) |
| `POST` | `/patients/lookup` | `{pid}` → the patient with this PID; 404 `PATIENT_NOT_FOUND` (the PID is not echoed). The PID is in the body so it stays out of URLs and access logs; every lookup is written to `patient_access_log` |
| `POST` | `/patients` | Register `{pid, full_name, gender, date_of_birth}` (201); 409 `PATIENT_EXISTS`, 403 `PATIENT_REGISTRATION_DISABLED` when `V2R_PATIENT_REGISTRATION=false` |
| `GET` | `/patients`, `/patients/{patient_id}` | All patients, for PID suggestions (404 when the directory cannot be listed) / one patient |
| `GET` | `/patients/{patient_id}/reports` | The patient's ultrasound history (newest first, with conclusion lines; `category` and `s` as in the case list; `form_id` says which system the category belongs to) |
| `GET` / `POST` | `/templates` | Built-in + custom templates / save custom; `?form=<form_id>` keeps one form's templates, also of a form no longer offered; without it, templates of forms not in `V2R_FORMS` are left out. Every template names its `form_id` (templates made before forms are `tirads-acr-2017`). A block of type `section` (`{type: "section", id, title, default_phrase?, fields: [path…]}`) prints the dictated text of its fields, else its default phrase (span `default`, key `section.<id>`, confirmable like the others; `phrases["section.<id>"]` rewords it); with neither, a missing span. With a Lung-RADS `form_id`, the body and the answer are a `LungReportTemplate` instead (`docs/lungrads-report.md`, "Templates physicians make"); 422 `TEMPLATE_INVALID` when a block is missing or a phrase is not a template's to change |
| `PUT` / `DELETE` | `/templates/{template_id}` | Update / delete custom (built-ins: 409 `TEMPLATE_READ_ONLY`). A template stays with its form (another `form_id`: 422 `TEMPLATE_INVALID`). A finalized report keeps the template version it was finalized with; drafts follow the current version and keep their last copy if the template is deleted. Reports finalized before copies were kept get the current template once, at startup (event `template_frozen`); one whose template is already gone stays in `GET /reports` and the patient history, but `GET /reports/{id}` returns 409 `REPORT_TEMPLATE_MISSING` |
| `GET` | `/field-definitions` | One form's fields and findings layout: `?form=<form_id>`, the default form when absent; `form_id` and `form_version` say which. A form with an implementation answers even when it is no longer offered, so its reports can still be opened; any other form not offered is 422 `FORM_NOT_ENABLED`; a form offered whose fields and layout are not built yet is 422 `FORM_NOT_READY`. Lung-RADS (`?form=lungrads-2022`): see "Lung-RADS reports" below. Labels, options, ACR terms and points, thresholds, constraints, `ontology_version` and the department FNA rules in force, `department_rules` (empty when `V2R_DEPARTMENT_RULES=off`; all generated from `data/forms/tirads-acr-2017/ontology.yaml`); each field's `unit` (`mm`, `ml` or `null`); `layout`, the findings column the UI draws: `sections` in order (`id`, `tab`, `short`, `title`, `prefixes`, `rows` of `{path, show_if?}`; the lesion section has `repeat: "nodules"`, `def_prefix` and a `non_mass` variant; `show_if` holds `has_value`, `template_kind` or `equals` conditions, any of which shows the row) and `score_categories` (see `backend/app/domain/tirads/layout.py`) |
| `GET` | `/report-header` | Hospital header for the printout |
| `GET` | `/asr/engines` | Engine states (`unavailable`, `idle`, `loading`, `ready`, `error`) |
| `PUT` | `/asr/active-engine` | `{mode: "fast" \| "accurate"}`; instant when the engine is loaded, otherwise loads in the background (202) |
| `GET` | `/health`, `/version` | Liveness, versions (no sign-in needed) |
| `GET` | `/auth/policy` | `{signup_open, signup_code_required, password_min_length}` (no sign-in needed) |
| `POST` | `/auth/users` | Sign up `{username, full_name, password, signup_code?}` (201, signs in); 409 `USERNAME_TAKEN`, 422 `INVALID_PASSWORD`, 403 `SIGNUP_CLOSED` / `SIGNUP_CODE_INVALID` |
| `POST` / `GET` / `DELETE` | `/auth/session` | Sign in `{username, password}` (401 `INVALID_CREDENTIALS`, 429 `LOGIN_THROTTLED` with `details.retry_after_s`) / who is signed in `{user, consent_pending}` / sign out (204) |
| `GET` | `/consents/voice` | The notice in force (`notice`, with `sha256` and `purposes`), `status` per purpose (`pending`, `granted`, `declined`, `withdrawn`), `pending`, and the user's own `history` |
| `POST` | `/consents/voice` | `{notice_sha256, decisions: {purpose_id: "granted" \| "declined"}}` for every purpose; declining a granted purpose records `withdrawn`. 409 `CONSENT_NOTICE_OUTDATED`, 422 `INVALID_CONSENT` |

Every endpoint except `/health`, `/version` and `/auth/*` answers 401 `NOT_AUTHENTICATED`
without the `v2r_session` cookie that sign-in sets (HttpOnly, `SameSite=Strict`); the dictation
WebSocket sends `{type: "error", code: "NOT_AUTHENTICATED"}` and closes. See
[ADR 0009](adr/0009-accounts-and-voice-consent.md).

Field paths: `gland.right_lobe`, `gland.echotexture`, `nodules.{id}.echogenicity`,
`nodules.{id}.size`, `lymph.right.status`, `comparison`, `postop.procedure`, …
(`backend/app/domain/common/fields.py`). `nodules.{id}._removed` removes a nodule;
`POST /reports/{id}/nodules` adds one (`PUT nodules.{id}._added` with `true` is still accepted
from older clients and does the same, ignoring the id it was sent).

Volumes (`gland.right_lobe_volume`, `gland.left_lobe_volume`, `nodules.{id}.volume`, in ml) are
read as the physician dictates them, from the ultrasound machine: "thể tích 4.7 ml", or a
decimal (or a number said in ml) read right after three sizes. The app never computes a volume.
A report finalized before dictated volumes (`volumes_dictated` false in its stored state) keeps
printing the volume computed from its sizes, as it was signed.

### Nodule ids and physician values

Dictated nodules are numbered 1, 2, … in dictation order and renumbered on every read, so
`nodules.{id}` is a display position, not an identity. Nodules added by hand get ids from 1000,
allocated by the server and never reused. A physician value on a nodule is stored with the
nodule's anchor (the transcript segment that introduced it; for a segment that introduces
several nodules, also its exact text) and follows that nodule when its number changes. When no
current nodule has the anchor (its sentence was edited or deleted), the value is kept but used
for no nodule, and the warning `OVERRIDE_ORPHANED` (with the stored path in `field`) is listed
in `issues`; it does not block finalization. Values saved before anchors existed are bound to
their current nodule only when no segment was edited or deleted after they were set;
otherwise they are treated as orphaned. Finalized reports are not re-bound.

Each nodule in `nodules` carries its `anchor`. A client sends it back with an edit on that
nodule (`nodule_anchor` in the `PUT` body, `?nodule_anchor=` on `DELETE`); if the path now
names another nodule, or none, the request fails with 409 `NODULE_MOVED` and nothing changes,
so a screen drawn before a sentence was edited or deleted cannot edit the wrong nodule. Without
`nodule_anchor` the path is taken as it is now. An orphaned value is never overwritten or
cleared by an edit on the nodule that now has its number.

### Lung-RADS reports

Offered only when `V2R_FORMS` lists `lungrads-2022` (ACR v2022) or `lungrads-2026` (ACR v2026, provisional;
[ADR 0015](adr/0015-two-lung-rads-versions-side-by-side.md)). Both have the shape below; what
`lungrads-2026` adds is listed last. A Lung-RADS report is read by ASR + LLM
only: no rule reads its transcript. Every addition below is absent or null on TI-RADS reports,
so their responses are unchanged.

- **Templates and report text:** the pack's templates (`data/forms/lungrads-2022/templates/`,
  PR #92): `lungrads-normal` and `lungrads-nodule`, listed by `GET /templates` as
  `LungReportTemplate` (`id`, `name`, `form_id`, `kind`, `builtin: true`, `technique`, `blocks`
  of the MÔ TẢ section, `phrases`; see docs/lungrads-report.md). They are read-only. The report
  body is written by the pack's renderer (`domain/lungrads/render.py`, PR #97) from the field
  values and the ontology wording, in the same `ReportDocument` shape as TI-RADS. The printed
  category is the one in `impression.category` (dictated: `suggested`; set by hand: `confirmed`),
  else the computed one once the exam is `complete` (span `suggested`), else a missing span; S
  is printed only when `incidental.significant` is `true`. A case on `lungrads-normal` moves to
  `lungrads-nodule` once it has a nodule (read by the LLM or added by hand), with the same
  `template_switch` and `template_switched` event as TI-RADS and the same conditions (first
  examination, no template picked by the physician). A report keeps a copy of its Lung-RADS
  template like TI-RADS reports do.

- **Field definitions** (`?form=lungrads-2022`): the TI-RADS keys (`form_id`, `form_version`,
  `rules_version` = `ACR-LungRADS-v2022`, `ontology_version`, `fields`, `layout`,
  `constraints`, empty `default_phrases` / `default_labels`), built from
  `data/forms/lungrads-2022/ontology.yaml`. Exam paths are the ontology keys (`exam.*`,
  `lungs.*`, `airway.*`, `cyst.*`, `incidental.*`, `impression.*`, organ groups); nodule fields
  are defined as `nodule.<key>` and used as `nodules.<id>.<key>`. A `dims` field carries
  `axes: [{key: "long_mm", label}, {key: "short_mm", label}]`. `layout.score_categories` is
  `[]`; the layout has no `non_mass` variant. The new key `lungrads` gives
  `{category_path: "impression.category", s_path: "incidental.significant", categories:
  [{code, label, management}], texts: {notices, zero_reasons, awaiting_review}}`; `texts` gives the
  Vietnamese text of each code of the result. The codes themselves stay as they are.
- **Case view:** `lungrads` (`LungRadsView`): `applicable` (false for a known lung cancer),
  `category` (printed: the physician's when set, else the computed one), `computed_category`,
  `category_source` (`computed` / `physician`), `s`, `complete`, `recommendation` (ontology key)
  and `recommendation_text`, `follow_up` (`months_min`, `months_max`, `earliest`, `latest`),
  `suggest_0` / `zero_reasons`, `suggest_s` / `s_reasons`, `suggest_4x`, `consider_pet_ct`,
  `missing` (field paths the table still needs), `notices`, `rules`, `rules_version`.
  `category` and `recommendation` are null while nodules were said but none is described
  (`notices`: `NODULES_NOT_DESCRIBED`). `follow_up_type` is the kind of exam (`baseline`,
  `annual`, `fu_6m`, `fu_3m`, `fu_1_3m`), with `follow_up_type_derived` when it comes from the two
  dates and not from the physician. `awaiting_review` lists the proposed rules (`P1`–`P7`,
  `assessment.awaiting_review` of the pack) the result rests on; a category the physician set
  rests on none. Each
  `nodules[i].lungrads` gives `{category, mean_diameter_mm, complete, rules, missing,
  suggest_4x}`; `nodules[i].assessment` is a "not scored" TI-RADS assessment.
- **Physician category and S** are plain overrides: `PUT /reports/{id}/overrides/impression.category`
  with a category code (`DELETE` goes back to the computed one), `PUT …/incidental.significant`
  with `true` / `false`. A category heard in dictation that differs from a complete computed
  one is the only Lung-RADS error (`LUNGRADS_MISMATCH`, blocks Hoàn tất until the physician
  sets the category); 0 for infection, 4X, S and the pack's constraints are reminders.
  `LUNGRADS_NOT_PRINTED` names the values the report text does not say. Measured growth that the
  dictation does not agree with (`LUNGRADS_GROWTH_*`), a step down at an unknown or another
  interval (`LUNGRADS_STEP_*`), a prior date that cannot be used (`LUNGRADS_COMPARISON_DATE`) and
  a category that waits for a physician's review (`LUNGRADS_AWAITING_REVIEW`) are reminders too:
  none of them changes the category.
- **LLM:** the same model and runner as TI-RADS, with the pack's own request (ADR 0013).
  `slm.request_version` starts with `lungrads-2022-`. Values read by the LLM are `suggested`
  with `evidence.source = "slm"` and the LLM's quote; without an answer for the current
  transcript (off, error, queued, stale) the fields stay empty for the physician to fill.
  A value whose quote denies it is left out too: the field is `missing` and the warning
  `LUNGRADS_NEGATED_QUOTE` quotes it until the physician sets the field. TI-RADS does the same with
  `DENIED_FINDING`, which replaces `MISSING_FEATURE` for that field.
- **`lungrads-2026`:** `rules_version` is `ACR-LungRADS-v2026`, templates are `lungrads-2026-normal` and
  `lungrads-2026-nodule`, `slm.request_version` starts with `lungrads-2026-`. More fields:
  `exam.prior_category_0`, `lungs.consolidation`, `lungs.chronic_nodular_disease`,
  `cyst.component`, `cyst.component_change`, and on a nodule `pleural_contact`, `pleural_tenting`,
  `pet_ct_negative`, `resolved`. A flag whose "no" is a finding (`pleural_contact`,
  `pleural_tenting`) has `yes_no: true` in its definition. More codes: `zero_reasons` may hold
  `consolidation`; `notices` may hold `JUXTAPLEURAL_UNCONFIRMED`, `CYST_COMPONENT_SEPARATE`,
  `ZERO_NOT_REPEATED`, `CHRONIC_NODULAR_DISEASE`, each with a reminder `LUNGRADS_<code>`;
  `awaiting_review` holds `P1`, `P4`, `P6`–`P14`. The additional `follow_up_type` value
  `fu_3m_instead_of_workup` records an explicit three-month repeat in place of diagnostic workup
  after 4B. The dates alone never select it. `recommendation_text` follows `recommendation`, which
  also accepts `annual_ldct_referral`, `multidisciplinary`, `referral_multidisciplinary` and
  `diagnostic_workup_multidisciplinary`. `mean_diameter_mm` is in whole millimetres.
- **Draft pack:** while the pack version ends in `draft` (`0.1-draft`), Hoàn tất is blocked by
  `FORM_DRAFT` unless `V2R_ENV=dev` or `V2R_DEMO_MODE=true`.

### Reports of later systems

No such system is offered yet. Every one added after Lung-RADS returns its result in one shape, so a client
needs no new keys per system. TI-RADS and Lung-RADS reports never carry these keys.

- **`result` of the case** (`ExamResult`): `applicable` (false when the standard does not cover the exam),
  `category` (printed: the physician's when set, else the computed one), `computed_category` (null when the
  standard has no decision table), `category_source` (`computed` / `physician`), `complete`, `label`,
  `management` (null when the standard gives none), `missing` (field paths), `notices`, `rules`, `measures`
  (values computed for the exam, by the path of the empty field each stands in for),
  `awaiting_review` and `rules_version`.
- **`nodules[i].result`** (`LesionResult`): `category`, `complete`, `missing`, `rules`, `notices`, and `measures` (values
  computed from the findings, by name).

`notices`, `rules` and `awaiting_review` are stable codes; their Vietnamese texts come with
`GET /field-definitions`.

`GET /field-definitions?form=` has a `result` block for such a form: `name`, `exam_category` (false when only lesions
get a category), `category_path`, `categories` (`code`, `label`, `management`) and `texts` (`notices`,
`awaiting_review`). `default_phrases` and `default_labels` are keyed by section, and `conclusion_none`.

### Voice profiles

A voice profile holds one physician's ASR confusions: a variant says that where ASR wrote
`heard`, the physician said `value` of `field_key` (e.g. `heard` "từ trái" → `nodule.lobe`
`left`). Variants are added to the dictation rules only for a report read with that profile,
after the standard phrases, and their matches carry `evidence.fuzzy: true` and a rule id
starting with `voice:`. Only closed-value nodule features are allowed (`nodule.lobe`,
`segment`, `composition`, `echogenicity`, `shape`, `margin`, `definition`, `echogenic_foci`).
`details.reason` of a refused variant: `field_not_allowed`, `unknown_value`, `no_words`,
`standard_phrase` (the phrase already means something in the shared vocabulary) or
`side_mismatch` (a lobe variant must contain the side it means and not the other one).

Every change to a profile inserts a new version; versions are never edited. A report records
the version it is read with in `voice_profile` (`{id, version}`, `null` without a profile):
a segment added or corrected with `profile_id` moves a draft to that profile's latest
version (event `voice_profile`), and the report is read with the recorded version until then.
A finalized report keeps its version. An unknown `profile_id` is a 404, never a silent
fallback; without `profile_id` a report keeps the profile it has.

A profile belongs to the account that created it (`user_id`) and is a 404 for every other
user, on these endpoints and as a `profile_id` on a segment or the dictation socket.
Creating a profile, turning a variant on and dictating with a `profile_id` need the user's
consent to the `voice_profile` purpose (`GET /consents/voice`); otherwise 403
`VOICE_CONSENT_REQUIRED` with `details.purpose`. Reading a profile and turning a variant off
work without it. A draft already read with a profile keeps its recorded version after a
withdrawal. See [ADR 0009](adr/0009-accounts-and-voice-consent.md).

### Enrollment reading

Before using voice profiles a physician reads the enrollment script once (about 60 s). The
script is built from the dictation rules' own words: the `say` phrases of the closed-value
nodule fields a profile may learn, values with known ASR confusions read twice, long or rare
values left out, at most one value per field per sentence, thirds only after the right or
left lobe. The recording is decoded like live dictation (same VAD, same engine) but only with
the engine already loaded: it never loads a model or switches the active engine. The audio is
kept in memory for the request only. Each phrase gets a `status`: `heard`, `known` (misheard,
the shared rules already read it right), `proposed` (a variant `heard` → `value` would fix it;
turn it on with `POST /voice-profiles/{id}/variants`), `refused` (`problem` as for variants)
or `missed`.

## Formatted sections

`PUT /reports/{id}/section-edits/{key}` takes `lines` beside `text` ([ADR 0016](adr/0016-formatting-stored-as-data.md)):

```json
{"text": "", "lines": [
  {"spans": [{"text": "Nhân giáp ", "marks": ["bold"]}, {"text": "thùy phải"}]},
  {"spans": [{"text": "Theo dõi sau 6 tháng"}], "list_kind": "number", "indent": 0}
]}
```

- `marks`: `bold`, `italic`, `underline`. `list_kind`: `bullet`, `number`. `indent`: 0 to 4. Other keys or values
  are 422, as are more than 1000 lines, 500 spans in a line or 10 000 characters of text.
- With `lines`, the server makes the text from them (two spaces per indent, list markers written out) and ignores
  `text`. With `text` alone, earlier formatting of the section is dropped.
- The diagnosis is always plain: only the text of its lines is kept.
- In `report.sections[].lines`, a formatted line has `list_kind` and the `marker` to print before it ("•", "2."),
  and a span has `marks`. These keys are absent when there is no formatting.

Templates take the same lines, for every system: `technique_format` beside `technique`, and in a block
`text_format` beside `text` and `heading_marks` for its `title` or `label`. With a `*_format`, the server makes
the text from it. All three are absent when there is no formatting. A report prints them, and its sections stay
automatic.

## Two screens on one case

`ReportRead.version` grows with every change of the case. A client sends the version it shows as
`If-Match: "<version>"` with each change; if the case has moved on, the answer is 409
`REPORT_CHANGED` and nothing is saved. The client then shows the case again. `POST
/reports/{id}/finalization` needs the header (428 `REPORT_VERSION_REQUIRED` without it), because what is
signed must be what was read. For other changes it is optional. A change and its audit events are saved
together or not at all.

## Dictation WebSocket

Client → server: binary frames of 16 kHz mono PCM16 (the UI sends 100 ms chunks), and JSON
`{"type": "pause" | "resume" | "stop"}`. With `?profile_id=`, every final utterance is
stored as if posted with that `profile_id`; an unknown id, or one of another user, sends `error`
`VOICE_PROFILE_NOT_FOUND` and closes the socket (`VOICE_CONSENT_REQUIRED` without consent).

Server → client:

```json
{"type": "state", "state": "listening", "engine": "gipformer1.5-68m", "commands": "on", "wake_word": "trợ lý ơi"}
{"type": "partial", "utterance": 3, "text": "thùy phải một phần ba dưới có nhân"}
{"type": "final", "utterance": 3, "segment": {"id": "…", "text": "…", "source": "asr", "…": "…"}}
{"type": "report", "report": {"…": "full ReportRead after re-extraction"}}
{"type": "command", "utterance": 4, "name": "next_nodule", "heard": "trợ lý ơi nhân tiếp theo", "waiting": false, "waiting_s": 0}
{"type": "error", "code": "MODEL_NOT_READY", "message": "…"}
```

**A lost connection.** A client that wants its dictation to survive one adds to the URL:

| Parameter | Meaning |
| --- | --- |
| `session` | A name of its own for this dictation, 1-64 letters, digits, `_` or `-` |
| `offset` | The last `stored` it received (bytes); 0 at first |
| `captured` | The bytes recorded so far |
| `muted` | `true` if the voice command had stopped the recording |

Messages then carry `stored`: audio before this position is in the report, or needs no text, and the
client may let go of it. `{"type": "ack"}` carries it when nothing else is sent. After a drop the client
connects again with the same `session`; the first `state` message answers with `received`, the position to
send from. The server holds the dictation for `V2R_DICTATION_RESUME_S` (30 s). After that, or after a
restart, it starts again from `offset`: each line stores the position where it ended, so no line is
written twice. The UI retries for 10 minutes, then says how many seconds are missing.

**Voice commands.** What follows the wake word (`V2R_VOICE_WAKE_WORD`, default "trợ lý ơi"; sent as `wake_word` in `state` for the UI to show) in an
utterance is a command and is never stored; text before the wake word and after the command is
stored as usual. `name` is one of `next_nodule`, `previous_nodule`, `pause_recording`,
`resume_recording`, `undo`, `preview`, `finish`, or `null` when the wake word was heard without a
known phrase (the UI shows `heard` and offers to add it to the report). `waiting: true` means the
wake word ended the utterance: the next utterance is a command if it starts within
`V2R_VOICE_COMMAND_WINDOW_S` and is exactly one phrase, otherwise it is content; `waiting_s` is
what is left of that window when the message is sent. `commands` in `state` is `on`, `shadow` or
`off`. With
`V2R_VOICE_COMMANDS_SHADOW=true` commands are only logged and every line is stored. The UI carries the
command out; only `pause_recording` / `resume_recording` change the server: state `muted` means
audio is still decoded for commands but no content is stored, until the command or a client
`resume`. Without the wake word nothing is ever a command. `V2R_VOICE_COMMANDS=false` turns the
routing off.

The active engine is read for every utterance, so switching modes during dictation takes effect
from the next sentence without reconnecting. An utterance ends after 400 ms of silence or at 12 s (cut at the quietest point). Partials
are re-decoded every 0.6 s (Zipformer); only finals are stored and
extracted.
